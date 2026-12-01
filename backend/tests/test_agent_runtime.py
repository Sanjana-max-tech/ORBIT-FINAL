from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest

from app.database.session import Base
from app.models import AuditEvent, Clarification, Project, Requirement
from app.models.agent_definition import AgentDefinition
from app.models.agent_execution import AgentExecution
from app.models.agent_task import AgentTask
from app.models.project_analysis import ProjectAnalysis
from app.models.architecture_design import ArchitectureDesign
from app.agents.runtime import agent_runtime


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    first = Project(id=10, name="Planner", description="Plan a secure customer portal")
    second = Project(id=20, name="Separate", description="Separate project")
    session.add_all([first, second])
    session.flush()
    session.add(Requirement(project_id=10, requirement_code="FR-001", requirement_kind="FR",
                            title="Sign in", description="Users can sign in.", category="functional",
                            priority="high", status="identified", origin="user_text", acceptance_criteria=[]))
    session.add(Clarification(project_id=10, question="Which identity provider?", status="open"))
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_project_aware_agent_reads_current_context_and_waits_for_review(db):
    execution = agent_runtime.start(db, 10, requested_by="editor")
    assert execution.status == "waiting_for_approval"
    from app.api.routes.agents import _out
    assert _out(execution).result["project_id"] == 10
    assert execution.result_json is None  # A visible proposal is not approval.
    assert execution.context_snapshot["project"]["name"] == "Planner"
    tasks = db.query(AgentTask).filter_by(execution_id=execution.id).order_by(AgentTask.sequence).all()
    assert [(item.task_type, item.status) for item in tasks] == [
        ("context_retrieval", "completed"), ("review_generated_brief", "waiting_for_approval"),
    ]
    assert tasks[1].tool_output["requirement_codes"] == ["FR-001"]
    assert db.query(AuditEvent).filter_by(project_id=10, action="agent.execution.waiting_for_approval").count() == 1


def test_approval_completes_persisted_execution(db):
    execution = agent_runtime.start(db, 10)
    completed = agent_runtime.approve_checkpoint(db, execution.id, approved_by="approver")
    assert completed.status == "completed"
    assert completed.result_json["project_id"] == 10
    checkpoint = db.query(AgentTask).filter_by(execution_id=execution.id, sequence=2).one()
    assert checkpoint.approved_by == "approver"
    assert db.query(AuditEvent).filter_by(project_id=10, action="agent.execution.completed").count() == 1


def test_cancel_blocks_approval_and_does_not_cross_project_boundaries(db):
    execution = agent_runtime.start(db, 10)
    cancelled = agent_runtime.cancel(db, execution.id, cancelled_by="approver", reason="Scope changed")
    assert cancelled.status == "cancelled"
    with pytest.raises(Exception) as error:
        agent_runtime.approve_checkpoint(db, execution.id, approved_by="approver")
    assert getattr(error.value, "status_code", None) == 409
    assert agent_runtime.list_executions(db, 20) == []
    assert db.query(AgentExecution).filter_by(project_id=20).count() == 0


def test_unsupported_tool_declaration_fails_before_execution(db):
    definition = agent_runtime.ensure_definition(db, 10)
    definition.allowed_tools = ["project_context", "shell"]
    db.commit()
    with pytest.raises(Exception) as error:
        agent_runtime.start(db, 10)
    assert getattr(error.value, "status_code", None) == 409
    assert db.query(AgentExecution).count() == 0


def test_missing_project_fails_without_creating_agent_state(db):
    with pytest.raises(Exception) as error:
        agent_runtime.start(db, 999)
    assert getattr(error.value, "status_code", None) == 404
    assert db.query(AgentDefinition).count() == 0


def test_llm_planner_requires_approved_specification_and_architecture(db):
    import asyncio
    with pytest.raises(Exception) as error:
        asyncio.run(agent_runtime.start_llm(db, 10))
    assert getattr(error.value, "status_code", None) == 409


@pytest.mark.parametrize("cancel_during_inference", [False, True])
def test_llm_planner_publishes_running_state_and_preserves_cancellation(db, monkeypatch, cancel_during_inference):
    import asyncio
    import json
    analysis = ProjectAnalysis(project_id=10, analysis_version=1, analysis_status="approved",
        original_input="Plan", analysis_result={"specification": {"validation_status": "approved"}})
    db.add(analysis)
    db.flush()
    db.add(ArchitectureDesign(project_id=10, source_specification_id=analysis.id, architecture_version=1,
        status="approved", architecture_content={}, diagrams=[], validation_results={}, decisions=[]))
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    class Client:
        model = "test-model"
        async def chat_with_metrics(self, *args, **kwargs):
            assert not db.in_transaction(), "Inference must not retain a database transaction"
            with factory() as observer:
                running = observer.query(AgentExecution).filter_by(project_id=10, status="running").one()
                if cancel_during_inference:
                    running.status = "cancelled"
                    observer.commit()
            return json.dumps({"summary":"Reviewed steps", "work_items": [{"title":"Sign in", "rationale":"Approved requirement", "related_requirement_codes":["FR-001"], "depends_on":[]}], "risks":[], "human_review_required":True}), {}
    monkeypatch.setattr("app.agents.runtime.save_execution", lambda **kwargs: None)
    execution = asyncio.run(agent_runtime.start_llm(db, 10, client=Client()))
    assert execution.status == ("cancelled" if cancel_during_inference else "waiting_for_approval")


def test_llm_planner_validates_output_and_stops_for_human_review(db, monkeypatch):
    import asyncio
    analysis = ProjectAnalysis(project_id=10, analysis_version=1, analysis_status="approved",
        original_input="Plan", analysis_result={"specification": {"validation_status": "approved"}})
    db.add(analysis); db.flush()
    db.add(ArchitectureDesign(project_id=10, source_specification_id=analysis.id, architecture_version=1,
        status="approved", architecture_content={}, diagrams=[], validation_results={}, decisions=[])); db.commit()
    class Client:
        model = "test-model"
        async def chat_with_metrics(self, *args, **kwargs):
            return ('{"summary":"Build in reviewed steps","work_items":[{"title":"Implement sign in","rationale":"Approved requirement","related_requirement_codes":["FR-001"],"depends_on":[]}],"risks":[],"human_review_required":true}', {"prompt_eval_count": 2, "eval_count": 3})
    monkeypatch.setattr("app.agents.runtime.save_execution", lambda **kwargs: None)
    execution = asyncio.run(agent_runtime.start_llm(db, 10, client=Client()))
    assert execution.status == "waiting_for_approval"
    task = db.query(AgentTask).filter_by(execution_id=execution.id, sequence=2).one()
    assert task.requires_approval and task.tool_output["work_items"][0]["title"] == "Implement sign in"


def test_llm_planner_persists_failure_for_invalid_model_output(db, monkeypatch):
    import asyncio
    analysis = ProjectAnalysis(project_id=10, analysis_version=1, analysis_status="approved",
        original_input="Plan", analysis_result={"specification": {"validation_status": "approved"}})
    db.add(analysis); db.flush()
    db.add(ArchitectureDesign(project_id=10, source_specification_id=analysis.id, architecture_version=1,
        status="approved", architecture_content={}, diagrams=[], validation_results={}, decisions=[])); db.commit()
    class Client:
        model = "test-model"
        async def chat_with_metrics(self, *args, **kwargs): return ("{}", {})
    monkeypatch.setattr("app.agents.runtime.save_execution", lambda **kwargs: None)
    execution = asyncio.run(agent_runtime.start_llm(db, 10, client=Client()))
    assert execution.status == "failed" and execution.failure_code == "ValidationError"
