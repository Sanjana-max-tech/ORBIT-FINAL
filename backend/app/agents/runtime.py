"""Persistent, project-aware planning agent runtime with human approval checkpoints.

This module provides the execution runtime for ORBIT's AI agents.
It ensures that agents follow a clear, safe, student-explainable lifecycle:
  1. Check input & verify project existence
  2. Retrieve persisted project context (requirements, clarifications)
  3. Send request to Ollama LLM or produce deterministic brief
  4. Validate response strictly against schemas
  5. Stop and wait for human review (Human-in-the-Loop)
  6. Finalize execution upon user approval
"""
from __future__ import annotations

from datetime import datetime
import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.agent_definition import AgentDefinition
from app.models.agent_execution import AgentExecution
from app.models.agent_task import AgentTask
from app.models.project import Project
from app.services.architecture_workflow import approved_planning_design, approved_requirements, planning_receipt
from app.services.requirements_engineering import lock_project
from app.services.audit import record_event
from app.services.trace_context import ensure_context
from app.services.project_context import project_context_manager
from app.llm.ollama_client import (
    OllamaClient,
    OllamaInvalidResponse,
    OllamaModelNotFound,
    OllamaRequestTimeout,
    OllamaResourceError,
    OllamaUnavailable,
)
from app.schemas.agent_planning import LLMPlanningBrief
from app.llm.provider import get_provider, cloud_json
from app.llm.gemini_client import GeminiError
from app.services.observability import new_execution_id, save_execution

# Terminal states where execution cannot proceed further
TERMINAL_STATUSES = {"completed", "failed", "cancelled"}

# Allowed tools for the agent (strictly read-only project context)
ALLOWED_TOOLS = {"project_context"}


class ProjectAwareAgent:
    """Creates a reviewable project brief from current persisted project context.

    The runtime's only tool is read-only project-context retrieval. It has no
    shell, filesystem-write, network, or code-execution capability.
    """

    slug = "project-planner"

    def ensure_definition(self, db: Session, project_id: int) -> AgentDefinition:
        """Ensure an AgentDefinition record exists for this project in the database."""
        project = db.get(Project, project_id)
        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        definition = db.query(AgentDefinition).filter_by(
            project_id=project_id,
            slug=self.slug
        ).first()

        if definition is None:
            definition = AgentDefinition(
                project_id=project_id,
                slug=self.slug,
                name="Project Planner",
                description="Builds a reviewable planning brief from persisted project context.",
                provider="deterministic",
                allowed_tools=["project_context"],
                approval_policy={"checkpoint": "review_generated_brief", "required": True},
            )
            db.add(definition)
            db.flush()

        return definition

    def start(
        self,
        db: Session,
        project_id: int,
        *,
        requested_by: str | None = None,
        input_json: dict[str, Any] | None = None
    ) -> AgentExecution:
        """Start deterministic project planning without invoking an external LLM."""
        definition = self.ensure_definition(db, project_id)
        if not definition.is_active:
            raise HTTPException(
                status_code=409,
                detail="Agent definition is inactive"
            )

        allowed_tools = set(definition.allowed_tools or [])
        if not allowed_tools <= ALLOWED_TOOLS or "project_context" not in allowed_tools:
            raise HTTPException(
                status_code=409,
                detail="Agent definition contains unsupported tools"
            )

        project = db.get(Project, project_id)
        if project.intake_revision is not None:
            specification, architecture = approved_planning_design(db, project)
            if architecture is None:
                raise HTTPException(409, "Planning requires a current approved architecture.")
            approved_context = planning_receipt(architecture, include_design=True)
            approved_context["requirement_codes"] = sorted(approved_requirements(specification))
        else:
            approved_context = None

        # 1. Create agent execution in 'queued' state
        correlation_id, trace_id = ensure_context()
        execution = AgentExecution(
            project_id=project_id,
            definition_id=definition.id,
            status="queued",
            correlation_id=correlation_id,
            trace_id=trace_id,
            requested_by=requested_by,
            input_json=input_json or {}
        )
        db.add(execution)
        db.flush()

        record_event(
            db,
            project_id=project_id,
            action="agent.execution.created",
            entity_type="agent_execution",
            entity_id=execution.id,
            category="agent",
            actor_type="user" if requested_by else "system",
            actor_id=requested_by,
            metadata={"agent": definition.slug}
        )

        # 2. Run steps to checkpoint and pause for human review
        self._run_to_checkpoint(db, execution, definition, approved_context)
        db.commit()
        db.refresh(execution)
        return execution

    async def start_llm(
        self,
        db: Session,
        project_id: int,
        *,
        requested_by: str | None = None,
        input_json: dict[str, Any] | None = None,
        client: OllamaClient | None = None
    ) -> AgentExecution:
        """Run LLM-assisted planner only from approved persisted design inputs.

        The model returns a plan for human review. It cannot invoke tools beyond
        project-context retrieval and it never applies a generated change.
        """
        definition = self.ensure_definition(db, project_id)

        project = db.get(Project, project_id)
        managed = project.intake_revision is not None
        specification, architecture = approved_planning_design(db, project)

        if specification is None or architecture is None:
            raise HTTPException(
                status_code=409,
                detail="LLM planning requires an approved specification and architecture"
            )

        # 1. Initialize execution record
        correlation_id, trace_id = ensure_context()
        execution = AgentExecution(
            project_id=project_id,
            definition_id=definition.id,
            status="queued",
            correlation_id=correlation_id,
            trace_id=trace_id,
            requested_by=requested_by,
            input_json={**(input_json or {}), "mode": "llm"}
        )
        db.add(execution)
        db.flush()

        record_event(
            db,
            project_id=project_id,
            action="agent.execution.created",
            entity_type="agent_execution",
            entity_id=execution.id,
            category="agent",
            actor_type="user" if requested_by else "system",
            actor_id=requested_by,
            metadata={"agent": definition.slug, "mode": "llm"}
        )

        execution.status = "running"
        execution.started_at = datetime.utcnow()

        # 2. Context preparation
        context_data = ({"project": {"id": project_id, "name": project.name}}
                        if managed else project_context_manager.get_context(db, project_id).model_dump(mode="json"))
        context_data["architecture_source"] = planning_receipt(architecture)
        execution.context_snapshot = context_data

        context_task = AgentTask(
            execution_id=execution.id,
            sequence=1,
            task_type="context_retrieval",
            status="completed",
            tool_name="project_context",
            tool_input={"project_id": project_id},
            tool_output={
                "approved_specification_id": specification.id,
                "approved_architecture_id": architecture.id
            }
        )
        db.add(context_task)

        # 3. Request LLM generation
        started_time = datetime.utcnow()
        trace_id = new_execution_id()
        model_client = client or OllamaClient()
        provider = get_provider(client=model_client)
        provider_used, model_used = provider.provider, provider.model
        processing = {}

        architecture_id = architecture.id
        specification_id = specification.id
        try:
            prompt_content = json.dumps(
                {
                    "project_context": context_data,
                    "specification": specification.analysis_result,
                    "architecture": architecture.architecture_content,
                    "instruction": "Return a reviewable implementation planning brief only. Do not produce code, commands, or deployment actions."
                },
                ensure_ascii=False,
                separators=(",", ":")
            )

            # Cloud input includes approved design facts only. Employee and saved agent context stay local.
            approved_requirements = [
                {"code": item.get("requirement_id"), "title": item.get("title"), "description": item.get("description")}
                for item in specification.analysis_result.get("requirements", [])
                if isinstance(item, dict)
            ]
            approved_components = architecture.architecture_content.get("system", {}).get("components", [])
            # Publish running state and release FK/row locks before remote
            # inference. Other project actions and cancellation must stay usable.
            db.commit()
            generation = await provider.generate_structured(
                prompt=prompt_content, schema=LLMPlanningBrief, operation="planning_generation",
                project_id=project_id, trace_local=False,
                system="Create a reviewable planning brief using approved design inputs. Never assign employees or approve changes.",
                cloud_prompt=cloud_json({
                    "instruction": "Suggest tasks, dependencies, risks and sequencing for these approved requirements and components. Describe relative task complexity in each work item's rationale. Never assign employees or approve work.",
                    "requirements": approved_requirements,
                    "components": [{"name": item.get("name"), "related_requirement_ids": item.get("related_requirement_ids", [])}
                                   for item in approved_components if isinstance(item, dict)],
                    "architecture_source": context_data["architecture_source"],
                }) if provider.policy.mode != "local" and provider.policy.cloud_enabled else None,
            )
            provider_used, model_used = generation.provider, generation.model
            if managed:
                project = lock_project(db, project_id)
                _, current = approved_planning_design(db, project, specification_id=specification_id)
                if current is None or current.id != architecture_id:
                    raise ValueError("The approved architecture changed during planning")
            db.refresh(execution)
            if execution.status == "cancelled":
                return execution
            processing = generation.metadata
            metrics = generation.metrics
            validated_brief = generation.value
            # AI suggestions are stored only at the existing human review checkpoint.
            validated_brief = validated_brief.model_copy(update={
                "human_review_required": True,
                "risks": (validated_brief.risks + generation.suggestions)[:20],
            })
            brief_dict = validated_brief.model_dump(mode="json")
            brief_dict["ai_processing"] = processing

            # 5. Stop and pause at checkpoint for human review
            review_task = AgentTask(
                execution_id=execution.id,
                sequence=2,
                task_type="review_generated_brief",
                status="waiting_for_approval",
                tool_output=brief_dict,
                requires_approval=True
            )
            db.add(review_task)
            execution.status = "waiting_for_approval"

            record_event(
                db,
                project_id=project_id,
                action="agent.execution.waiting_for_approval",
                entity_type="agent_execution",
                entity_id=execution.id,
                category="agent",
                metadata={"task_sequence": 2, "agent": definition.slug, "mode": "llm"}
            )
            db.commit()
            db.refresh(execution)

            save_execution(
                execution_id=trace_id,
                operation="agent_planning",
                provider=provider_used,
                model_name=model_used,
                started_at=started_time,
                ended_at=datetime.utcnow(),
                status="success",
                project_id=project_id,
                analysis_id=specification.id,
                validation_status="valid_local_unreviewed" if processing.get("processing_status") == "degraded" else "valid",
                prompt_template="agent_planning",
                prompt_version="1",
                input_tokens=metrics.get("prompt_eval_count"),
                output_tokens=metrics.get("eval_count"),
                metadata={"agent_execution_id": execution.id, "architecture_id": architecture.id, **processing}
            )
            return execution

        except (
            OllamaRequestTimeout,
            OllamaResourceError,
            OllamaUnavailable,
            OllamaModelNotFound,
            OllamaInvalidResponse,
            GeminiError,
            ValueError
        ) as error:
            # Handle and persist execution failure
            db.refresh(execution)
            if execution.status == "cancelled":
                return execution
            execution.status = "failed"
            execution.failure_code = error.category if isinstance(error, GeminiError) else type(error).__name__
            execution.failure_message = "LLM planning failed"
            execution.finished_at = datetime.utcnow()

            record_event(
                db,
                project_id=project_id,
                action="agent.execution.failed",
                entity_type="agent_execution",
                entity_id=execution.id,
                category="agent",
                metadata={"failure_code": execution.failure_code, "mode": "llm"}
            )
            db.commit()
            db.refresh(execution)

            save_execution(
                execution_id=trace_id,
                operation="agent_planning",
                provider=provider_used,
                model_name=model_used,
                started_at=started_time,
                ended_at=datetime.utcnow(),
                status="error",
                project_id=project_id,
                analysis_id=specification.id,
                error_category=type(error).__name__,
                error_message="LLM planning failed",
                prompt_template="agent_planning",
                prompt_version="1",
                metadata={"agent_execution_id": execution.id}
            )
            return execution

    def _run_to_checkpoint(
        self,
        db: Session,
        execution: AgentExecution,
        definition: AgentDefinition,
        approved_context=None,
    ) -> None:
        """Run deterministic execution until it hits the review checkpoint."""
        if execution.status == "cancelled":
            return

        execution.status = "running"
        execution.started_at = execution.started_at or datetime.utcnow()

        try:
            # Step 1: Retrieve context snapshot
            if approved_context is not None:
                snapshot = approved_context
                brief = {
                    "project_id": execution.project_id,
                    "architecture_id": snapshot["architecture_id"],
                    "architecture_version": snapshot["architecture_version"],
                    "source_specification_id": snapshot["source_specification_id"],
                    "requirement_codes": snapshot["requirement_codes"],
                    "recommended_next_step": "Review the approved architecture mappings before assigning implementation work.",
                }
                tool_summary = {key: brief[key] for key in ("architecture_id", "source_specification_id")}
            else:
                context = project_context_manager.get_context(db, execution.project_id)
                snapshot = context.model_dump(mode="json")
                brief = self._planning_brief(snapshot)
                tool_summary = {"requirements": len(brief["requirement_codes"]), "clarifications": len(snapshot["clarifications"])}
            execution.context_snapshot = snapshot

            tool_task = AgentTask(
                execution_id=execution.id,
                sequence=1,
                task_type="context_retrieval",
                status="completed",
                tool_name="project_context",
                tool_input={"project_id": execution.project_id},
                tool_output=tool_summary,
            )
            db.add(tool_task)

            # Step 3: Create human review task
            review = AgentTask(
                execution_id=execution.id,
                sequence=2,
                task_type="review_generated_brief",
                status="waiting_for_approval",
                tool_output=brief,
                requires_approval=True
            )
            db.add(review)
            execution.status = "waiting_for_approval"

            record_event(
                db,
                project_id=execution.project_id,
                action="agent.execution.waiting_for_approval",
                entity_type="agent_execution",
                entity_id=execution.id,
                category="agent",
                metadata={"task_sequence": 2, "agent": definition.slug}
            )
        except Exception as error:
            execution.status = "failed"
            execution.failure_code = type(error).__name__
            execution.failure_message = "Project context retrieval failed"
            execution.finished_at = datetime.utcnow()
            record_event(
                db,
                project_id=execution.project_id,
                action="agent.execution.failed",
                entity_type="agent_execution",
                entity_id=execution.id,
                category="agent",
                metadata={"failure_code": execution.failure_code}
            )

    @staticmethod
    def _planning_brief(context: dict[str, Any]) -> dict[str, Any]:
        """Produce a clean summary brief from the project context."""
        project = context["project"]
        all_requirements = [
            *context["functional_requirements"],
            *context["non_functional_requirements"],
            *context["technical_requirements"]
        ]
        
        requirement_codes = []
        for item in all_requirements:
            code = item.get("code")
            if code:
                requirement_codes.append(code)

        unanswered_clarifications = []
        for item in context["clarifications"]:
            if item.get("status") != "answered":
                unanswered_clarifications.append(item["question"])

        return {
            "project_id": project["id"],
            "project_name": project["name"],
            "goal": project["description"],
            "requirement_codes": requirement_codes,
            "open_clarifications": unanswered_clarifications,
            "recommended_next_step": "Review this brief before any implementation action.",
        }

    def approve_checkpoint(
        self,
        db: Session,
        execution_id: int,
        *,
        approved_by: str
    ) -> AgentExecution:
        """Approve an execution waiting at a checkpoint, transitioning it to completed."""
        execution = db.get(AgentExecution, execution_id)
        if execution is None:
            raise HTTPException(
                status_code=404,
                detail="Agent execution not found"
            )

        if execution.status != "waiting_for_approval":
            raise HTTPException(
                status_code=409,
                detail="Execution is not waiting for approval"
            )

        task = db.query(AgentTask).filter_by(
            execution_id=execution.id,
            sequence=2,
            status="waiting_for_approval"
        ).first()

        if task is None:
            raise HTTPException(
                status_code=409,
                detail="Approval checkpoint is unavailable"
            )

        task.status = "completed"
        task.approved_by = approved_by
        task.approved_at = datetime.utcnow()

        execution.status = "completed"
        execution.result_json = task.tool_output
        execution.finished_at = datetime.utcnow()

        record_event(
            db,
            project_id=execution.project_id,
            action="agent.execution.completed",
            entity_type="agent_execution",
            entity_id=execution.id,
            category="agent",
            actor_type="user",
            actor_id=approved_by
        )
        db.commit()
        db.refresh(execution)
        return execution

    def cancel(
        self,
        db: Session,
        execution_id: int,
        *,
        cancelled_by: str | None = None,
        reason: str | None = None
    ) -> AgentExecution:
        """Cancel an execution and any associated unfinished tasks."""
        execution = db.get(AgentExecution, execution_id)
        if execution is None:
            raise HTTPException(
                status_code=404,
                detail="Agent execution not found"
            )

        if execution.status in TERMINAL_STATUSES:
            raise HTTPException(
                status_code=409,
                detail="Execution is already terminal"
            )

        execution.status = "cancelled"
        execution.cancellation_reason = reason
        execution.finished_at = datetime.utcnow()

        # Update remaining non-finished tasks to cancelled
        db.query(AgentTask).filter(
            AgentTask.execution_id == execution.id,
            AgentTask.status.in_(["queued", "running", "waiting_for_approval"])
        ).update({AgentTask.status: "cancelled"}, synchronize_session=False)

        record_event(
            db,
            project_id=execution.project_id,
            action="agent.execution.cancelled",
            entity_type="agent_execution",
            entity_id=execution.id,
            category="agent",
            actor_type="user" if cancelled_by else "system",
            actor_id=cancelled_by
        )
        db.commit()
        db.refresh(execution)
        return execution

    def list_executions(
        self,
        db: Session,
        project_id: int,
        limit: int = 100
    ) -> list[AgentExecution]:
        """List execution history for a given project."""
        project = db.get(Project, project_id)
        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        clamped_limit = min(max(limit, 1), 500)
        return db.query(AgentExecution).filter_by(
            project_id=project_id
        ).order_by(
            AgentExecution.created_at.desc(),
            AgentExecution.id.desc()
        ).limit(clamped_limit).all()


agent_runtime = ProjectAwareAgent()

