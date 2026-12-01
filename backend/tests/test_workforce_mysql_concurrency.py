"""MySQL row-lock and capacity race checks on an explicitly named isolated schema."""
import asyncio
from datetime import date, timedelta
import json
import os
import threading
import uuid

import httpx
import pytest
from sqlalchemy import event, inspect, text

from app.core.config import settings
from app.database.session import SessionLocal, engine
from app.main import app
from app.models import ImplementationPlan, ImplementationTask, Project, ProjectAnalysis
from app.models.task_dependency import TaskDependency
from app.models.workforce import (
    WorkforceActiveAssignment,
    WorkforceAssignment,
    WorkforceAssignmentEvent,
    WorkforceEmployee,
    WorkforceLeave,
    WorkforceMember,
)


MYSQL_SCHEMA = os.environ.get("ORBIT_MYSQL_CONCURRENCY_DB", "")
Barrier = threading.Barrier
pytestmark = [
    pytest.mark.mysql_concurrency,
    pytest.mark.skipif(not MYSQL_SCHEMA, reason="set ORBIT_MYSQL_CONCURRENCY_DB to an isolated MySQL schema"),
]

MANAGER_KEY = "workforce-concurrency-manager"
DEVELOPER_KEY = "workforce-concurrency-developer"


def next_workweek() -> tuple[date, date]:
    today = date.today()
    days_until_monday = 7 - today.weekday()
    start = today + timedelta(days=days_until_monday)
    return start, start + timedelta(days=4)


def assert_isolated_schema():
    if not MYSQL_SCHEMA or MYSQL_SCHEMA == "orbit_db":
        pytest.skip("a separate disposable schema is required")
    with engine.connect() as connection:
        connected = connection.execute(text("SELECT DATABASE()")).scalar()
        assert connected == MYSQL_SCHEMA, f"Refusing workforce concurrency test against unexpected schema {connected!r}"
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        expected_head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
        assert revision == expected_head
        names = set(inspect(connection).get_table_names())
        assert {"workforce_active_assignments", "workforce_assignment_events", "workforce_project_settings"} <= names


def configure_test_auth(project_ids: list[int], developer_actor_id: str = "concurrency-developer"):
    settings.ORBIT_AUTH_REQUIRED = True
    settings.ORBIT_API_KEYS_JSON = json.dumps({
        MANAGER_KEY: {"actor_id": "concurrency-manager", "projects": {"*": ["admin"]}},
        DEVELOPER_KEY: {"actor_id": developer_actor_id, "projects": {"*": ["editor"]}},
    })


def seed_project(task_count: int, *, employee_count: int = 1, shared_employee: WorkforceEmployee | None = None):
    assert_isolated_schema()
    with SessionLocal() as db:
        project = Project(name=f"Workforce concurrency {uuid.uuid4().hex[:10]}", description="Disposable row-lock fixture")
        db.add(project)
        db.flush()
        analysis = ProjectAnalysis(
            project_id=project.id,
            analysis_version=1,
            original_input="Disposable workforce concurrency test",
            analysis_result={},
        )
        db.add(analysis)
        db.flush()
        plan = ImplementationPlan(
            public_id=str(uuid.uuid4()), project_id=project.id, analysis_id=analysis.id,
            revision=1, complexity={}, status="approved",
        )
        db.add(plan)
        db.flush()
        tasks = []
        for index in range(task_count):
            task = ImplementationTask(
                plan_id=plan.id, task_code=f"RACE-{index + 1}", title=f"Concurrent task {index + 1}",
                description="Disposable race test task", category="backend", priority="medium",
                required_skills=["python"], acceptance_criteria=[], execution_order=index + 1,
                task_status="planned",
            )
            db.add(task)
            tasks.append(task)
        employees = []
        if shared_employee is not None:
            employees.append(shared_employee)
        else:
            for index in range(employee_count):
                employee = WorkforceEmployee(
                    name=f"Concurrency worker {uuid.uuid4().hex[:8]}",
                    actor_id=f"concurrency-worker-{uuid.uuid4().hex[:8]}",
                    role="Backend developer", skills=["python"], skill_proficiency={"python": 4},
                    relevant_experience_years=4, weekly_capacity=40, active=True,
                )
                db.add(employee)
                employees.append(employee)
        db.flush()
        for employee in employees:
            db.add(WorkforceMember(project_id=project.id, employee_id=employee.id))
        db.commit()
        return project.id, [task.id for task in tasks], [employee.id for employee in employees]


def add_project_membership(project_id: int, employee_id: int):
    with SessionLocal() as db:
        if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).first():
            db.add(WorkforceMember(project_id=project_id, employee_id=employee_id))
            db.commit()


def prepare_http_auth(project_ids: list[int]):
    configure_test_auth(project_ids)


async def request(method: str, project_id: int, path: str, *, key: str = MANAGER_KEY, body: dict | None = None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://orbit-workforce-test") as client:
        return await client.request(
            method,
            f"/api/v1/projects/{project_id}/workforce{path}",
            headers={"x-orbit-api-key": key},
            json=body,
        )


def barrier_pair(target_table: str, target_method):
    """Synchronize the first two row-locking SELECTs, with timeout protection."""
    barrier = Barrier(2)
    mutex = threading.Lock()
    reached = 0

    def before_cursor_execute(_conn, _cursor, statement, _parameters, _context, _executemany):
        nonlocal reached
        normalized = " ".join(statement.lower().split())
        if "select" not in normalized or "for update" not in normalized:
            return
        with mutex:
            if reached >= 2:
                return
            reached += 1
        barrier.wait(timeout=20)

    event.listen(engine, "before_cursor_execute", before_cursor_execute)

    async def execute_pair(requests):
        try:
            return await asyncio.wait_for(asyncio.gather(*requests, return_exceptions=True), timeout=35)
        finally:
            event.remove(engine, "before_cursor_execute", before_cursor_execute)
            barrier.abort()

    return execute_pair


def assignment_payload(employee_id: int, hours: int, start: date, end: date):
    return {
        "employee_id": employee_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "estimated_hours": hours,
    }


def response_codes(responses):
    errors = [item for item in responses if isinstance(item, BaseException)]
    assert not errors, f"Concurrent requests raised: {errors}"
    return sorted(response.status_code for response in responses)


def test_mysql_two_tasks_cannot_overallocate_one_employee():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=2)
    configure_test_auth([project_id])
    start, end = next_workweek()
    synchronize = barrier_pair("workforce_employees", None)
    responses = asyncio.run(synchronize([
        request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=assignment_payload(employees[0], 30, start, end)),
        request("POST", project_id, f"/tasks/{tasks[1]}/assign", body=assignment_payload(employees[0], 20, start, end)),
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        assigned = db.query(WorkforceAssignment).join(
            WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id,
        ).filter(WorkforceAssignment.employee_id == employees[0]).all()
        assert sum(item.estimated_hours for item in assigned) <= 40


def test_mysql_duplicate_assignment_request_creates_one_active_slot():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=1)
    configure_test_auth([project_id])
    start, end = next_workweek()
    synchronize = barrier_pair("implementation_tasks", None)
    payload = assignment_payload(employees[0], 8, start, end)
    responses = asyncio.run(synchronize([
        request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=payload),
        request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=payload),
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        assert db.query(WorkforceActiveAssignment).filter_by(task_id=tasks[0]).count() == 1


def test_mysql_assignment_and_overlapping_leave_are_serialized():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=1)
    configure_test_auth([project_id])
    start, end = next_workweek()
    synchronize = barrier_pair("workforce_employees", None)
    responses = asyncio.run(synchronize([
        request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=assignment_payload(employees[0], 8, start, end)),
        request("POST", project_id, f"/employees/{employees[0]}/leave", body={"start_date": start.isoformat(), "end_date": end.isoformat(), "reason": "Concurrency leave test"}),
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        assignments = db.query(WorkforceAssignment).join(
            WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id,
        ).filter(WorkforceAssignment.employee_id == employees[0]).all()
        approved_leaves = db.query(WorkforceLeave).filter_by(employee_id=employees[0], status="approved").all()
        for assignment in assignments:
            for leave in approved_leaves:
                assert leave.end_date < assignment.start_date or leave.start_date > assignment.end_date


def test_mysql_concurrent_reassignment_preserves_one_active_assignment():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=1, employee_count=3)
    configure_test_auth([project_id])
    start, end = next_workweek()
    original = asyncio.run(request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=assignment_payload(employees[0], 8, start, end)))
    assert original.status_code == 200, original.text
    assignment_id = original.json()["assignment_id"]
    synchronize = barrier_pair("implementation_tasks", None)
    responses = asyncio.run(synchronize([
        request("POST", project_id, f"/assignments/{assignment_id}/reassign", body={**assignment_payload(employees[1], 8, start, end), "reason": "Concurrency replacement one"}),
        request("POST", project_id, f"/assignments/{assignment_id}/reassign", body={**assignment_payload(employees[2], 8, start, end), "reason": "Concurrency replacement two"}),
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        active = db.query(WorkforceActiveAssignment).filter_by(task_id=tasks[0]).one()
        history = db.query(WorkforceAssignment).filter_by(task_id=tasks[0]).count()
        assert history == 2
        assert active.assignment_id != assignment_id
        assert db.query(WorkforceAssignmentEvent).filter_by(assignment_id=assignment_id, event_type="reassigned").count() == 1


def test_mysql_cancellation_and_progress_race_ends_in_cancelled_state():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=1)
    with SessionLocal() as db:
        developer_actor_id = db.get(WorkforceEmployee, employees[0]).actor_id
    configure_test_auth([project_id], developer_actor_id)
    start, end = next_workweek()
    created = asyncio.run(request("POST", project_id, f"/tasks/{tasks[0]}/assign", body=assignment_payload(employees[0], 8, start, end)))
    assignment_id = created.json()["assignment_id"]
    started = asyncio.run(request("POST", project_id, f"/assignments/{assignment_id}/start"))
    assert started.status_code == 200
    synchronize = barrier_pair("implementation_tasks", None)
    responses = asyncio.run(synchronize([
        request("PATCH", project_id, f"/assignments/{assignment_id}/progress", key=DEVELOPER_KEY, body={"progress_percent": 50, "note": "Concurrent progress update"}),
        request("POST", project_id, f"/assignments/{assignment_id}/cancel", body={"reason": "Concurrent cancellation test"}),
    ]))
    codes = response_codes(responses)
    assert codes in ([200, 200], [200, 409])
    with SessionLocal() as db:
        assignment = db.get(WorkforceAssignment, assignment_id)
        task = db.get(ImplementationTask, tasks[0])
        assert assignment.status == "cancelled"
        assert task.task_status == "planned"
        assert db.query(WorkforceActiveAssignment).filter_by(task_id=tasks[0]).count() == 0
        events = db.query(WorkforceAssignmentEvent).filter_by(assignment_id=assignment_id).order_by(WorkforceAssignmentEvent.id).all()
        if any(item.event_type == "progress_updated" for item in events):
            assert events[-1].event_type == "cancelled"


def test_mysql_cross_project_capacity_uses_shared_employee_lock():
    assert_isolated_schema()
    first_project, first_tasks, employee_ids = seed_project(task_count=1)
    shared_employee_id = employee_ids[0]
    with SessionLocal() as db:
        shared_employee = db.get(WorkforceEmployee, shared_employee_id)
        assert shared_employee is not None
        second_project, second_tasks, _ = seed_project(task_count=1, shared_employee=shared_employee)
    configure_test_auth([first_project, second_project])
    start, end = next_workweek()
    synchronize = barrier_pair("workforce_employees", None)
    responses = asyncio.run(synchronize([
        request("POST", first_project, f"/tasks/{first_tasks[0]}/assign", body=assignment_payload(shared_employee_id, 30, start, end)),
        request("POST", second_project, f"/tasks/{second_tasks[0]}/assign", body=assignment_payload(shared_employee_id, 20, start, end)),
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        assignments = db.query(WorkforceAssignment).join(
            WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id,
        ).filter(WorkforceAssignment.employee_id == shared_employee_id).all()
        assert sum(item.estimated_hours for item in assignments) <= 40


def test_mysql_concurrent_proposal_approvals_cannot_overallocate_resource():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=2)
    configure_test_auth([project_id])
    start, end = next_workweek()
    proposals = [
        asyncio.run(request("POST", project_id, f"/tasks/{task_id}/proposals",
                            key=DEVELOPER_KEY,
                            body=assignment_payload(employees[0], hours, start, end)))
        for task_id, hours in zip(tasks, (30, 20))
    ]
    assert response_codes(proposals) == [200, 200]
    proposal_ids = [response.json()["assignment_id"] for response in proposals]
    synchronize = barrier_pair("workforce_employees", None)
    responses = asyncio.run(synchronize([
        request("POST", project_id, f"/assignments/{assignment_id}/allocation-approve",
                body={"reason": "Review resource fit and scheduled capacity"})
        for assignment_id in proposal_ids
    ]))
    assert response_codes(responses) == [200, 409]
    with SessionLocal() as db:
        assignments = (db.query(WorkforceAssignment)
                       .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
                       .filter(WorkforceAssignment.employee_id == employees[0]).all())
        assert sum(item.estimated_hours for item in assignments) <= 40


def test_mysql_dependency_blocker_review_reassignment_and_cancellation_lifecycle():
    assert_isolated_schema()
    project_id, tasks, employees = seed_project(task_count=3, employee_count=2)
    with SessionLocal() as db:
        developer_actor_id = db.get(WorkforceEmployee, employees[0]).actor_id
        plan_id = db.get(ImplementationTask, tasks[0]).plan_id
        db.add(TaskDependency(plan_id=plan_id, task_id=tasks[1], depends_on_task_id=tasks[0]))
        db.commit()
    configure_test_auth([project_id], developer_actor_id)
    base = f"/api/v1/projects/{project_id}/workforce"
    start, end = next_workweek()
    schedule = {"start_date": start.isoformat(), "end_date": end.isoformat(), "estimated_hours": 8}

    readiness = asyncio.run(request("GET", project_id, f"/tasks/{tasks[1]}/readiness"))
    assert readiness.status_code == 200 and readiness.json()["state"] == "waiting_for_dependencies"
    recommendation = asyncio.run(request(
        "POST", project_id, f"/tasks/{tasks[1]}/recommendations",
        body={"start_date": start.isoformat(), "end_date": end.isoformat(), "estimated_hours": 8},
    ))
    assert recommendation.status_code == 200 and recommendation.json()[0]["eligible"] is True
    child = asyncio.run(request(
        "POST", project_id, f"/tasks/{tasks[1]}/assign",
        body={**schedule, "employee_id": employees[0]},
    ))
    assert child.status_code == 200, child.text
    child_id = child.json()["assignment_id"]
    assert asyncio.run(request("POST", project_id, f"/assignments/{child_id}/start", key=DEVELOPER_KEY)).status_code == 409

    parent = asyncio.run(request(
        "POST", project_id, f"/tasks/{tasks[0]}/assign",
        body={**schedule, "employee_id": employees[0]},
    ))
    assert parent.status_code == 200, parent.text
    parent_id = parent.json()["assignment_id"]
    assert asyncio.run(request("POST", project_id, f"/assignments/{parent_id}/start", key=DEVELOPER_KEY)).status_code == 200
    for percent in (50, 100):
        updated = asyncio.run(request(
            "PATCH", project_id, f"/assignments/{parent_id}/progress", key=DEVELOPER_KEY,
            body={"progress_percent": percent, "note": f"Parent completed {percent}%"},
        ))
        assert updated.status_code == 200
    assert asyncio.run(request("POST", project_id, f"/assignments/{parent_id}/submit", key=DEVELOPER_KEY)).status_code == 200
    approved_parent = asyncio.run(request(
        "POST", project_id, f"/assignments/{parent_id}/approve",
        body={"reason": "Prerequisite work reviewed"},
    ))
    assert approved_parent.status_code == 200 and approved_parent.json()["status"] == "completed"

    ready_child = asyncio.run(request("GET", project_id, f"/tasks/{tasks[1]}/readiness"))
    assert ready_child.status_code == 200 and ready_child.json()["ready"] is True
    assert asyncio.run(request("POST", project_id, f"/assignments/{child_id}/start", key=DEVELOPER_KEY)).status_code == 200
    blocked = asyncio.run(request(
        "POST", project_id, f"/assignments/{child_id}/blocker", key=DEVELOPER_KEY,
        body={"description": "Waiting for the upstream service contract."},
    ))
    assert blocked.status_code == 200 and blocked.json()["status"] == "blocked"
    resolved = asyncio.run(request(
        "POST", project_id, f"/assignments/{child_id}/resolve-blocker", key=DEVELOPER_KEY,
        body={"reason": "The service contract is now available."},
    ))
    assert resolved.status_code == 200 and resolved.json()["status"] == "in_progress"
    assert asyncio.run(request(
        "PATCH", project_id, f"/assignments/{child_id}/progress", key=DEVELOPER_KEY,
        body={"progress_percent": 100, "note": "Integration work complete"},
    )).status_code == 200
    assert asyncio.run(request("POST", project_id, f"/assignments/{child_id}/submit", key=DEVELOPER_KEY)).status_code == 200
    changes = asyncio.run(request(
        "POST", project_id, f"/assignments/{child_id}/request-changes",
        body={"reason": "Add the missing integration test."},
    ))
    assert changes.status_code == 200 and changes.json()["status"] == "changes_requested"
    assert asyncio.run(request("POST", project_id, f"/assignments/{child_id}/start", key=DEVELOPER_KEY)).status_code == 200
    assert asyncio.run(request(
        "PATCH", project_id, f"/assignments/{child_id}/progress", key=DEVELOPER_KEY,
        body={"progress_percent": 100, "note": "Integration test added"},
    )).status_code == 200
    assert asyncio.run(request("POST", project_id, f"/assignments/{child_id}/submit", key=DEVELOPER_KEY)).status_code == 200
    approved_child = asyncio.run(request(
        "POST", project_id, f"/assignments/{child_id}/approve",
        body={"reason": "Revised work approved"},
    ))
    assert approved_child.status_code == 200 and approved_child.json()["status"] == "completed"
    history = asyncio.run(request("GET", project_id, f"/assignments/{child_id}/history"))
    assert history.status_code == 200
    assert {event["event_type"] for event in history.json()} >= {
        "assignment_created", "started", "blocker_reported", "blocker_resolved",
        "submitted_for_review", "changes_requested", "completion_approved",
    }

    third = asyncio.run(request(
        "POST", project_id, f"/tasks/{tasks[2]}/assign",
        body={**schedule, "employee_id": employees[1]},
    ))
    assert third.status_code == 200, third.text
    reassigned = asyncio.run(request(
        "POST", project_id, f"/assignments/{third.json()['assignment_id']}/reassign",
        body={**schedule, "employee_id": employees[0], "reason": "Balance available team capacity"},
    ))
    assert reassigned.status_code == 200, reassigned.text
    reassigned_id = reassigned.json()["assignment_id"]
    cancelled = asyncio.run(request(
        "POST", project_id, f"/assignments/{reassigned_id}/cancel",
        body={"reason": "Disposable lifecycle cancellation check."},
    ))
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    stopped_update = asyncio.run(request(
        "PATCH", project_id, f"/assignments/{reassigned_id}/progress", key=DEVELOPER_KEY,
        body={"progress_percent": 20, "note": "Must be rejected after cancellation"},
    ))
    assert stopped_update.status_code == 409

    with SessionLocal() as db:
        assert db.get(ImplementationTask, tasks[0]).task_status == "completed"
        assert db.get(ImplementationTask, tasks[1]).task_status == "completed"
        assert db.get(WorkforceAssignment, parent_id).status == "completed"
        assert db.get(WorkforceAssignment, child_id).status == "completed"
        assert db.get(WorkforceAssignment, reassigned_id).status == "cancelled"
        assert db.query(WorkforceAssignmentEvent).filter_by(assignment_id=child_id).count() >= 8
    summary = asyncio.run(request("GET", project_id, "/summary"))
    assert summary.status_code == 200 and summary.json()["completed_tasks"] >= 2
