"""Coding/release boundaries, exercised with temporary files and SQLite only."""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.api_policy import policy_for
from app.core.config import settings
from app.database.session import Base
from app.llm.policy import AIPolicy
from app.models import AgentExecution, AgentTask, ArchitectureDesign, ImplementationPlan, Project, ProjectAnalysis
from app.services import coding, delivery, workspace


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", tmp_path / "workspaces")
    monkeypatch.setattr(settings, "ORBIT_RUNNABLE_PROJECTS_JSON", '{"1":{"port":19999}}')
    monkeypatch.setattr(coding, "read_policy", lambda db: AIPolicy("local", False, False, True))
    monkeypatch.setattr(coding, "SessionLocal", factory)
    monkeypatch.setattr(delivery, "STATE_ROOT", tmp_path / "delivery")
    monkeypatch.setattr(delivery, "preview_health", lambda project_id, port: None)
    interpreter = tmp_path / "python.exe"
    interpreter.touch()
    monkeypatch.setattr(coding, "WORKER_PYTHON", interpreter)
    with factory() as db:
        db.add_all([Project(id=1, name="IMS", description="Institute management"), Project(id=2, name="Other", description="Separate project")])
        db.flush()
        db.add(ProjectAnalysis(id=1, project_id=1, analysis_version=1, analysis_status="approved", original_input="Institute management", approved_at=datetime.utcnow(), analysis_result={"requirements":[{"requirement_id":"FR-001"}],"specification":{"validation_status":"approved"}}))
        db.flush()
        db.add(ArchitectureDesign(project_id=1, source_specification_id=1, architecture_version=1, status="approved", architecture_content={}))
        db.add(ImplementationPlan(project_id=1, analysis_id=1, public_id=str(uuid4()), revision=1, complexity={}, status="approved"))
        db.commit()
        yield db, factory, tmp_path
    engine.dispose()


def queue(db, files=None):
    return coding.start_coding(db, 1, "Implement a small, readable attendance helper.", files or ["src/helper.py"], "test-operator")


def proposal(db, changes):
    run = queue(db, [item["path"] for item in changes])
    run.status = "waiting_for_approval"
    run.result_json = {"sdk":"openhands-sdk", "changes":changes}
    db.add(AgentTask(execution_id=run.id, sequence=2, task_type="review_code_changes", status="waiting_for_approval", requires_approval=True))
    db.commit()
    return run


def test_coding_requires_approved_allocations_and_design(isolated):
    db, _, _ = isolated
    plan = db.query(ImplementationPlan).one()
    plan.status = "awaiting_approval"
    db.commit()
    with pytest.raises(HTTPException) as error:
        queue(db)
    assert error.value.status_code == 409
    plan.status = "approved"
    db.query(ArchitectureDesign).delete()
    db.commit()
    with pytest.raises(HTTPException):
        queue(db)
    assert db.query(AgentExecution).count() == 0


@pytest.mark.parametrize("name", ["../outside.py", ".local-access.json", ".private/source.py", "program.exe"])
def test_coding_rejects_traversal_secrets_and_non_source_files(isolated, name):
    db, _, _ = isolated
    with pytest.raises(HTTPException):
        queue(db, [name])
    assert db.query(AgentExecution).count() == 0


def test_only_one_pending_coding_run_per_project(isolated):
    db, _, _ = isolated
    run = queue(db)
    assert run.status == "queued"
    assert run.context_snapshot["specification_id"] == 1
    with pytest.raises(HTTPException) as error:
        queue(db)
    assert error.value.status_code == 409


def test_review_applies_real_files_and_preserves_project_isolation(isolated):
    db, _, _ = isolated
    run = proposal(db, [{"path":"src/helper.py","content":"VALUE = 5\n"}])
    with pytest.raises(HTTPException) as error:
        coding.apply_coding(db, 2, run.id, "reviewer")
    assert error.value.status_code == 404
    result = coding.apply_coding(db, 1, run.id, "reviewer")
    assert result.status == "completed"
    assert workspace.read_file(1, "src/helper.py")["content"] == "VALUE = 5\n"
    assert db.query(AgentTask).one().approved_by == "reviewer"


def test_review_refuses_to_overwrite_intervening_edits(isolated):
    db, _, _ = isolated
    workspace.write_file(1,"src/helper.py","original",overwrite=False)
    run = proposal(db,[{"path":"src/helper.py","content":"generated"}])
    workspace.write_file(1,"src/helper.py","manual edit",overwrite=True)
    with pytest.raises(HTTPException) as error:
        coding.apply_coding(db,1,run.id,"reviewer")
    assert error.value.status_code == 409
    assert workspace.read_file(1,"src/helper.py")["content"] == "manual edit"


def test_partial_file_failure_restores_previous_source(isolated, monkeypatch):
    db, _, _ = isolated
    workspace.write_file(1,"src/first.py","original",overwrite=False)
    run = proposal(db,[{"path":"src/first.py","content":"generated"},{"path":"src/second.py","content":"other"}])
    original_write = Path.write_text
    def fail_second(path, *args, **kwargs):
        if path.name == "second.py":
            raise OSError("Simulated disk failure")
        return original_write(path,*args,**kwargs)
    monkeypatch.setattr(Path,"write_text",fail_second)
    with pytest.raises(OSError):
        coding.apply_coding(db,1,run.id,"reviewer")
    assert workspace.read_file(1,"src/first.py")["content"] == "original"
    assert not workspace.safe_path(1,"src/second.py").exists()
    assert db.get(AgentExecution,run.id).status == "waiting_for_approval"


def test_worker_edits_are_staged_until_review_and_receive_no_database_secrets(isolated, monkeypatch):
    db, factory, _ = isolated
    run = queue(db)
    class Process:
        pid = 123
        returncode = 0
        def communicate(self, value, timeout):
            payload = json.loads(value)
            file = Path(payload["workspace"]) / "src/helper.py"
            file.parent.mkdir(parents=True)
            file.write_text("VALUE = 9\n")
            Path(payload["result_path"]).write_text(json.dumps({"edits":[{"path":"src/helper.py"}],"events":[{"event":"ActionEvent"}]}))
            return "", ""
    def popen(*args, **kwargs):
        environment = kwargs["env"]
        assert "DB_PASSWORD" not in environment
        assert "ORBIT_API_KEYS_JSON" not in environment
        assert "GEMINI_API_KEY" not in environment
        return Process()
    monkeypatch.setattr(coding.subprocess,"Popen",popen)
    coding.run_coding(run.id)
    db.expire_all()
    saved = db.get(AgentExecution,run.id)
    assert saved.status == "waiting_for_approval"
    assert saved.result_json["changes"][0]["content"] == "VALUE = 9\n"
    assert not workspace.safe_path(1,"src/helper.py").exists()


def test_workspace_listing_hides_credentials_caches_and_binary_files(isolated):
    _, _, _ = isolated
    folder = workspace.ensure_workspace(1)
    (folder/".local-access.json").write_text('{"password":"example"}')
    (folder/"__pycache__").mkdir()
    (folder/"__pycache__/example.pyc").write_bytes(b"compiled")
    (folder/"source.svg").write_text("<svg/>")
    names = [row["path"] for row in workspace.list_files(1)]
    assert not any("local-access" in name or "__pycache__" in name for name in names)
    assert workspace.read_file(1,"source.svg")["content"] == "<svg/>"


def test_checks_require_registration_and_fresh_success(isolated, monkeypatch):
    _, _, _ = isolated
    with pytest.raises(HTTPException):
        delivery.run_checks(2)
    with pytest.raises(HTTPException):
        delivery.start_preview(1)
    folder = workspace.ensure_workspace(1)
    (folder/"tests/test_example.py").write_text("# isolated test\n")
    def execute(command, **kwargs):
        assert command[0] == "docker"
        assert "DB_PASSWORD" not in kwargs["env"]
        if command[1] == "rm":
            return SimpleNamespace(returncode=0)
        assert command[1] == "run"
        assert "IMS_TESTING=1" in command
        assert command[command.index("--network") + 1] == "none"
        return SimpleNamespace(returncode=0,stdout="",stderr="Ran 1 test in 0.001s\nOK")
    monkeypatch.setattr(delivery.subprocess,"run",execute)
    result = delivery.run_checks(1)
    assert result["checks_current"] is True
    assert result["checks"]["count"] == 1
    (folder/"src/changed.py").write_text("VALUE = 1\n")
    assert delivery.delivery_status(1)["checks_current"] is False


def test_new_routes_have_explicit_permissions():
    assert policy_for("POST","/api/v1/projects/1/development/coding-runs").permission == "write"
    assert policy_for("POST","/api/v1/projects/1/development/coding-runs/2/apply").permission == "approve"
    assert policy_for("POST","/api/v1/projects/1/development/checks").permission == "approve"
    assert policy_for("POST","/api/v1/projects/1/development/preview/start").permission == "approve"
    assert policy_for("POST","/api/v1/projects/1/architectures/drafts").permission == "write"
    assert policy_for("POST","/api/v1/projects/1/development/complete").permission == "approve"


def test_explicit_local_model_stays_local_under_a_cloud_default(isolated, monkeypatch):
    db, _, _ = isolated
    monkeypatch.setattr(coding, "read_policy", lambda session: AIPolicy("gemini", False, False, True))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"models":[{"name":"local-coder"}]})
    monkeypatch.setattr(coding.httpx, "get", lambda *args, **kwargs: response)
    result = coding.start_coding(db, 1, "Apply a small local-only source edit.", ["src/helper.py"], "reviewer", model="local-coder")
    assert result.input_json["cloud"] is False
    assert result.input_json["model"] == "local-coder"


def test_finish_requires_current_checks_and_reviewed_tasks(isolated, monkeypatch):
    from app.api.routes import development
    from app.models import ImplementationTask
    db, _, _ = isolated
    result = {"configured":True,"checks_current":False,"checks":{"count":1},"preview":{"running":True,"current":True},"source_revision":"fixture"}
    monkeypatch.setattr(development, "delivery_status", lambda project_id: result)
    request = SimpleNamespace(state=SimpleNamespace(orbit_principal={"actor_id":"reviewer"}))
    with pytest.raises(HTTPException):
        development.finish_project(1,request,db)
    result["checks_current"] = True
    plan = db.query(ImplementationPlan).one()
    task = ImplementationTask(plan_id=plan.id,task_code="TASK-001",title="Implement",description="Verified implementation",execution_order=1,task_status="in_review")
    db.add(task)
    db.commit()
    with pytest.raises(HTTPException):
        development.finish_project(1,request,db)
    task.task_status = "completed"
    db.commit()
    assert development.finish_project(1,request,db)["project_status"] == "completed"
    assert db.get(Project,1).status == "completed"


def test_finish_repairs_only_requirements_matching_the_approved_document(isolated, monkeypatch):
    from app.api.routes import development
    from app.models import ImplementationTask, Requirement
    db, _, _ = isolated
    monkeypatch.setattr(development, "delivery_status", lambda project_id: {
        "checks_current": True, "checks": {"count": 1},
        "preview": {"running": True, "current": True}, "source_revision": "fixture"
    })
    analysis = db.get(ProjectAnalysis, 1)
    analysis.analysis_result = {"requirements": [{
        "requirement_id": "FR-001", "title": "Attendance", "description": "Save daily marks"
    }]}
    plan = db.query(ImplementationPlan).one()
    db.add(ImplementationTask(plan_id=plan.id, task_code="TASK-001", title="Implement",
                              description="Verified implementation", execution_order=1, task_status="completed"))
    matching = Requirement(project_id=1, requirement_code="FR-001", title="Attendance",
                           description="Save daily marks", category="functional", status="identified")
    changed = Requirement(project_id=1, requirement_code="FR-001", title="Attendance",
                          description="A later unreviewed change", category="functional", status="identified")
    history = Requirement(project_id=1, requirement_code="FR-001", title="Attendance",
                          description="Save daily marks", category="functional", status="superseded")
    db.add_all([matching, changed, history])
    db.commit()
    request = SimpleNamespace(state=SimpleNamespace(orbit_principal={"actor_id": "reviewer"}))
    development.finish_project(1, request, db)
    assert matching.status == "validated"
    assert changed.status == "identified"
    assert history.status == "superseded"


def test_manual_architecture_draft_preserves_validation_gate(isolated):
    from app.api.routes.architectures import ManualArchitectureDraft, create_architecture_draft
    from app.schemas.architecture import ArchitectureDocument
    db, _, _ = isolated
    request = SimpleNamespace(state=SimpleNamespace(orbit_principal={"actor_id":"reviewer"}),headers={})
    payload = ManualArchitectureDraft(architecture=ArchitectureDocument(),revision_summary="Manually reviewed initial draft, still incomplete")
    saved = create_architecture_draft(1,payload,request,db)
    assert saved.status == "draft"
    assert saved.source_specification_id == 1
    assert saved.validation.ready_for_review is False


def test_check_and_preview_routes_record_successful_audit_events(isolated, monkeypatch):
    from app.api.routes import development
    from app.models import AuditEvent
    db, _, _ = isolated
    request = SimpleNamespace(state=SimpleNamespace(orbit_principal={"actor_id":"reviewer"}))
    result = {"configured":True,"checks_current":True,"checks":{"passed":True,"count":1},"preview":{"running":True,"current":True},"source_revision":"fixture"}
    monkeypatch.setattr(development,"run_checks",lambda project_id:result)
    monkeypatch.setattr(development,"start_preview",lambda project_id:result)
    assert development.check_project(1,request,db) == result
    assert development.open_preview(1,request,db) == result
    assert db.query(AuditEvent).filter_by(project_id=1,entity_type="project").count() == 2
