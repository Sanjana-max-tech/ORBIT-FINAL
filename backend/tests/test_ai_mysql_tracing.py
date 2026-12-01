"""Verify intake trace foreign keys with independent MySQL transactions."""
import os
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.database.session import SessionLocal, engine
from app.llm.policy import policy_scope
from app.models import AIExecutionTrace, Project, ProjectAnalysis
from app.services.observability import link_analysis_executions, save_execution

pytestmark = [pytest.mark.mysql_concurrency, pytest.mark.skipif(
    os.environ.get("ORBIT_MYSQL_CONCURRENCY_DB") != "orbit_test_db",
    reason="requires an explicitly selected orbit_test_db MySQL schema",
)]


def test_intake_trace_does_not_wait_on_uncommitted_project_and_links_afterward():
    with engine.connect() as connection:
        assert connection.execute(text("SELECT DATABASE()")).scalar_one() == "orbit_test_db"
    execution_id = str(uuid4())
    project_id = None
    db = SessionLocal()
    try:
        with policy_scope(db):
            project = Project(name=f"Trace isolation {execution_id}", description="Disposable trace test")
            db.add(project)
            db.flush()
            project_id = project.id
            started = datetime.utcnow()
            save_execution(execution_id=execution_id, operation="intake_trace_test", provider="ollama",
                model_name="mock-model", project_id=project_id, started_at=started, ended_at=started,
                status="success", validation_status="valid")
            with SessionLocal() as other:
                pending = other.query(AIExecutionTrace).filter_by(execution_id=execution_id).one()
                assert pending.project_id is None
                assert pending.metadata_json["pending_project_id"] == project_id
            analysis = ProjectAnalysis(project_id=project_id, analysis_version=1,
                original_input="Disposable trace test", analysis_result={})
            db.add(analysis)
            db.flush()
            link_analysis_executions(db, project_id, analysis.id)
            analysis_id = analysis.id
            db.commit()
        with SessionLocal() as other:
            linked = other.query(AIExecutionTrace).filter_by(execution_id=execution_id).one()
            assert linked.project_id == project_id and linked.analysis_id == analysis_id
    finally:
        db.rollback()
        db.close()
        with SessionLocal() as cleanup:
            cleanup.query(AIExecutionTrace).filter_by(execution_id=execution_id).delete()
            if project_id is not None:
                project = cleanup.get(Project, project_id)
                if project is not None:
                    cleanup.delete(project)
            cleanup.commit()
