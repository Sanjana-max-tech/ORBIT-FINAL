"""All three modes through real ORBIT APIs with mocked model transports."""
import json
from datetime import date
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select

from app.llm.gemini_client import GeminiClient
from app.llm.hybrid_intelligence import RequirementsReview
from app.llm.ollama_client import OllamaClient
from app.llm.provider import DraftReview
from app.main import app
from app.models import (
    AIExecutionTrace, AgentExecution, AgentTask, ArchitectureDesign, Clarification,
    ImplementationPlan, ImplementationTask, Project, ProjectAnalysis, Requirement,
)
from app.models.workforce import WorkforceEmployee, WorkforceAssignment, WorkforceActiveAssignment, WorkforceMember
from app.database.session import Base
from app.schemas.agent_planning import LLMPlanningBrief
from app.schemas.architecture import ArchitectureDocument
from app.services.architecture_generation import _ArchitectureGenerationOutput
from app.schemas.llm import ProjectSemanticAnalysis
from app.schemas.ollama import OllamaSemanticAnalysis
from test_ai_provider_system import isolated
from test_architecture_engine import valid_architecture

BRIEF = "Patients must create appointment bookings."


def analysis_output():
    return ProjectSemanticAnalysis.model_validate({
        "project_type": "web application", "objectives": ["Manage clinic bookings"], "objective_clarity": "clear",
        "problem_statement": "Patients need a consistent way to book clinic appointments.",
        "proposed_solution": "A clinic booking application.",
        "intended_users": ["Patients"], "expected_outcomes": ["Patients can book appointments."],
        "requirements": [{"title": "Create appointment bookings", "description": "Patients must create appointment bookings.",
            "source_text": "Patients must create appointment bookings.", "evidence": "explicit",
            "evidence_assessment": "supported", "requirement_kind": "FR", "category": "functional",
            "priority": "low", "acceptance_criteria": []}],
    })


def seed_workforce(factory):
    with factory() as db:
        project = Project(name="Existing workforce project", description="Unrelated approved project")
        employee = WorkforceEmployee(name="PRIVATE_EMPLOYEE", email="private@example.test",
            skills=["python"], skill_proficiency={"python": 4}, weekly_capacity=35, active=True)
        db.add_all([project, employee])
        db.flush()
        analysis = ProjectAnalysis(project_id=project.id, analysis_version=1,
            original_input="Unrelated fixture", analysis_result={})
        db.add(analysis)
        db.flush()
        plan = ImplementationPlan(public_id="workforce-sentinel", project_id=project.id,
            analysis_id=analysis.id, revision=1, status="approved", complexity={})
        db.add(plan)
        db.flush()
        task = ImplementationTask(plan_id=plan.id, task_code="SENTINEL", title="Existing approved task",
            description="Keep this assignment", execution_order=1)
        db.add(task)
        db.flush()
        assignment = WorkforceAssignment(task_id=task.id, employee_id=employee.id,
            start_date=date(2026, 11, 23), end_date=date(2026, 11, 27), estimated_hours=8, status="assigned")
        db.add(assignment)
        db.add(WorkforceMember(project_id=project.id, employee_id=employee.id))
        db.flush()
        db.add(WorkforceActiveAssignment(task_id=task.id, assignment_id=assignment.id))
        db.commit()


def workforce_snapshot(factory):
    with factory() as db:
        return {table.name: [dict(row) for row in db.execute(select(table)).mappings()]
                for table in Base.metadata.sorted_tables if table.name.startswith("workforce_")}


@pytest.mark.asyncio
async def test_all_modes_intake_specification_architecture_planning_and_workforce(isolated, monkeypatch):
    seed_workforce(isolated)
    before = workforce_snapshot(isolated)
    calls = []
    planning = LLMPlanningBrief(summary="Implement the approved booking workflow", human_review_required=False, work_items=[{
        "title": "Implement booking", "rationale": "Satisfy the approved requirement",
        "related_requirement_codes": ["FR-001"],
    }])

    async def local(self, messages, response_format=None, options=None):
        properties = response_format.get("properties", {}) if isinstance(response_format, dict) else {}
        if "system" in properties:
            payload = valid_architecture().model_dump_json()
        elif "work_items" in properties:
            payload = planning.model_dump_json()
        else:
            payload = analysis_output().model_dump_json()
        calls.append("ollama")
        return payload, {"prompt_eval_count": 10, "eval_count": 8}

    async def cloud(self, **kwargs):
        assert "PRIVATE_EMPLOYEE" not in kwargs["prompt"]
        assert "private@example.test" not in kwargs["prompt"]
        assert "PRIVATE_CLARIFICATION" not in kwargs["prompt"]
        calls.append("gemini")
        schema = kwargs["schema"]
        if schema is OllamaSemanticAnalysis:
            return OllamaSemanticAnalysis.model_validate(analysis_output().model_dump())
        if schema is RequirementsReview:
            return RequirementsReview(review_status="ready_for_review", quality_score=90,
                recommendations=["Consider a booking reminder"])
        if schema is _ArchitectureGenerationOutput:
            return _ArchitectureGenerationOutput.model_validate(valid_architecture().model_dump())
        if schema is DraftReview:
            return DraftReview(recommendations=["Review implementation risks"])
        assert schema is LLMPlanningBrief
        return planning

    monkeypatch.setattr(OllamaClient, "chat_with_metrics", local)
    monkeypatch.setattr(OllamaClient, "list_models", AsyncMock(return_value=[]))
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                headers={"x-orbit-api-key": "admin"}) as api:
        revision = 0

        async def choose(mode):
            nonlocal revision
            saved = await api.put("/api/v1/ai/settings", json={"mode": mode,
                "cloud_enabled": mode != "local", "cloud_consent": mode != "local", "revision": revision})
            assert saved.status_code == 200, saved.text
            revision = saved.json()["revision"]

        await choose("local")
        created = await api.post("/api/v1/projects/intake", json={"name": "Disposable provider E2E", "description": BRIEF})
        assert created.status_code == 201, created.text
        project_id = created.json()["project_id"]
        requirement_code = created.json()["requirements"][0]["requirement_id"]
        assert requirement_code == "FR-001"
        assert created.json()["ai_processing"]["selected_mode"] == "local"
        assert calls == ["ollama"]

        await choose("gemini")
        generated = await api.post(f"/api/v1/projects/{project_id}/analyze", json={})
        assert generated.status_code == 201, generated.text
        assert generated.json()["ai_processing"]["provider"] == "gemini"
        clarification = await api.post(f"/api/v1/projects/{project_id}/clarifications", json={"question": "Which clinic?"})
        assert clarification.status_code == 201, clarification.text
        answered = await api.post(f"/api/v1/clarifications/{clarification.json()['id']}/answer",
                                  json={"answer": "PRIVATE_CLARIFICATION"})
        assert answered.status_code == 200

        await choose("hybrid")
        start = len(calls)
        generated = await api.post(f"/api/v1/projects/{project_id}/specifications/generate", json={})
        assert generated.status_code == 409, generated.text
        assert "acceptance criteria" in generated.text
        assert calls[start:] == ["ollama", "gemini"]
        latest = await api.get(f"/api/v1/projects/{project_id}/specifications/latest")
        assert latest.status_code == 200
        version = latest.json()
        assert version["status"] == "draft"
        assert version["analysis"]["ai_processing"]["review_status"] == "reviewed"
        assert version["analysis"]["requirements"][0]["requirement_id"] == requirement_code
        blocked = await api.post(f"/api/v1/projects/{project_id}/architectures/generate")
        assert blocked.status_code == 409

        # This is an authorized human review of disposable data, through the existing public API.
        reviewed = version["analysis"]
        reviewed["requirements"][0]["priority"] = "high"
        reviewed["requirements"][0]["acceptance_criteria"] = [{
            "description": "A patient can create a booking and retrieve its confirmation.",
            "basis": "Patients must create appointment bookings.",
        }]
        decisions = [{"suggestion_id": item["suggestion_id"], "decision": "rejected"}
                     for item in reviewed["recommendations"] + reviewed["inferred_requirements"]]
        revised = await api.put(f"/api/v1/projects/{project_id}/specifications/{version['specification_id']}",
            json={"analysis": reviewed, "decisions": decisions,
                  "review_notes": "Disposable QA human review confirms high priority and measurable booking criteria."})
        assert revised.status_code == 201, revised.text
        regenerated = await api.post(f"/api/v1/projects/{project_id}/specifications/generate", json={})
        assert regenerated.status_code == 201, regenerated.text
        assert regenerated.json()["analysis"]["requirements"][0]["priority"] == "high"
        assert regenerated.json()["analysis"]["requirements"][0]["acceptance_criteria"] == reviewed["requirements"][0]["acceptance_criteria"]
        assert regenerated.json()["analysis"]["requirements"][0]["origin"] == "confirmed_after_clarification"
        # Regeneration produces a fresh advisory suggestion, which the human explicitly rejects.
        regenerated_version = regenerated.json()
        suggestion_decisions = [{"suggestion_id": item["suggestion_id"], "decision": "rejected"}
                                for item in regenerated_version["analysis"]["recommendations"]]
        reviewed_again = await api.put(f"/api/v1/projects/{project_id}/specifications/{regenerated_version['specification_id']}",
            json={"analysis": regenerated_version["analysis"], "decisions": suggestion_decisions,
                  "review_notes": "Disposable QA confirms the regenerated scope."})
        assert reviewed_again.status_code == 201, reviewed_again.text
        specification_id = reviewed_again.json()["specification_id"]
        submitted = await api.post(f"/api/v1/projects/{project_id}/specifications/{specification_id}/submit")
        assert submitted.status_code == 200, submitted.text
        approved = await api.post(f"/api/v1/projects/{project_id}/specifications/{specification_id}/approve")
        assert approved.status_code == 200, approved.text

        for mode in ("local", "gemini", "hybrid"):
            await choose(mode)
            architecture = await api.post(f"/api/v1/projects/{project_id}/architectures/generate")
            assert architecture.status_code == 201, architecture.text
            assert architecture.json()["status"] == "draft"
            assert architecture.json()["validation"]["ready_for_review"]
            assert all(item["status"] == "proposed" for item in architecture.json()["decisions"])
        architecture_id = architecture.json()["id"]
        assert (await api.post(f"/api/v1/architectures/{architecture_id}/submit")).status_code == 200
        approved = await api.post(f"/api/v1/architectures/{architecture_id}/approve",
                                  json={"review_note": "Disposable QA human architecture approval"})
        assert approved.status_code == 200, approved.text

        plan = await api.post(f"/api/v1/projects/{project_id}/allocation-plan")
        assert plan.status_code == 200, plan.text
        assert plan.json()["tasks"]
        for mode in ("local", "gemini", "hybrid"):
            await choose(mode)
            execution = await api.post(f"/api/v1/projects/{project_id}/agents/project-planner/executions",
                                       json={"mode": "llm"})
            assert execution.status_code == 201, execution.text
            assert execution.json()["status"] == "waiting_for_approval"
        traces = await api.get(f"/api/v1/projects/{project_id}/ai-executions")
        assert traces.status_code == 200
        assert {row["provider"] for row in traces.json()} == {"ollama", "gemini"}
        assert all(row["metadata"]["human_review_required"] for row in traces.json())
        summary = await api.get("/api/v1/ai/executions/summary")
        assert summary.status_code == 200 and summary.json()

    assert workforce_snapshot(isolated) == before
    with isolated() as db:
        assert db.query(Clarification).filter_by(project_id=project_id, answer="PRIVATE_CLARIFICATION").count() == 1
        assert db.query(Requirement).filter_by(project_id=project_id).count() == 1
        assert db.query(ArchitectureDesign).filter_by(project_id=project_id).count() == 3
        assert db.query(AgentExecution).filter_by(project_id=project_id, status="completed").count() == 0
        execution_ids = [row.id for row in db.query(AgentExecution).filter_by(project_id=project_id)]
        reviews = db.query(AgentTask).filter(AgentTask.execution_id.in_(execution_ids), AgentTask.sequence == 2).all()
        assert len(reviews) == 3 and all(row.tool_output["human_review_required"] for row in reviews)
        assert db.query(ProjectAnalysis).filter_by(project_id=project_id).count() >= 4
