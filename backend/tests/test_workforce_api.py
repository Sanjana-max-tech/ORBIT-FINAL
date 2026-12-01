"""Isolated integration coverage for the workforce allocation API."""
import asyncio
import json
from datetime import date

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import (
    ImplementationPlan,
    ImplementationTask,
    Project,
    ProjectAnalysis,
    Requirement,
    TaskDependency,
)


@pytest.fixture
def workforce_client(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    project_id, other_project_id = 701, 702
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader-key": {"actor_id": "reader", "projects": {str(project_id): ["reader"]}},
        "editor-key": {"actor_id": "editor", "projects": {str(project_id): ["editor"]}},
        "approver-key": {"actor_id": "approver", "projects": {str(project_id): ["approver"]}},
        "developer-key": {"actor_id": "developer", "projects": {str(project_id): ["editor"]}},
        "self-approver-key": {"actor_id": "developer", "projects": {str(project_id): ["approver"]}},
        "directory-key": {"actor_id": "directory-admin", "projects": {"*": ["admin"]}},
    }))

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = database
    with factory() as db:
        project = Project(id=project_id, name="Workforce fixture", description="Disposable")
        other = Project(id=other_project_id, name="Other fixture", description="Disposable")
        db.add_all([project, other])
        db.flush()
        requirement = Requirement(
            project_id=project_id,
            title="Implement API",
            description="Build the project API",
            category="functional",
            requirement_code="FR-T001",
        )
        db.add(requirement)
        db.flush()
        analysis = ProjectAnalysis(
            project_id=project_id,
            analysis_version=1,
            original_input="Disposable workforce test",
            analysis_result={},
        )
        other_analysis = ProjectAnalysis(
            project_id=other_project_id,
            analysis_version=1,
            original_input="Other disposable test",
            analysis_result={},
        )
        db.add_all([analysis, other_analysis])
        db.flush()
        approved = ImplementationPlan(
            public_id="workforce-plan-approved",
            project_id=project_id,
            analysis_id=analysis.id,
            revision=1,
            complexity={},
            status="approved",
        )
        draft = ImplementationPlan(
            public_id="workforce-plan-draft",
            project_id=project_id,
            analysis_id=analysis.id,
            revision=2,
            complexity={},
            status="awaiting_approval",
        )
        other_plan = ImplementationPlan(
            public_id="workforce-plan-other",
            project_id=other_project_id,
            analysis_id=other_analysis.id,
            revision=1,
            complexity={},
            status="approved",
        )
        db.add_all([approved, draft, other_plan])
        db.flush()
        tasks = [
            ImplementationTask(
                plan_id=approved.id,
                task_code="TASK-001",
                title="Implement API",
                description="Build the API",
                requirement_id=requirement.id,
                required_skills=["python", "sql"],
                acceptance_criteria=["API tests pass"],
                execution_order=1,
            ),
            ImplementationTask(
                plan_id=approved.id,
                task_code="TASK-002",
                title="Add integration",
                description="Add a second API task",
                required_skills=["python", "sql"],
                acceptance_criteria=["Integration is checked"],
                execution_order=2,
            ),
            ImplementationTask(
                plan_id=draft.id,
                task_code="TASK-DRAFT",
                title="Draft work",
                description="Must remain blocked",
                required_skills=["python"],
                acceptance_criteria=[],
                execution_order=1,
            ),
            ImplementationTask(
                plan_id=other_plan.id,
                task_code="TASK-OTHER",
                title="Other project work",
                description="Must remain scoped",
                required_skills=["python"],
                acceptance_criteria=[],
                execution_order=1,
            ),
        ]
        db.add_all(tasks)
        db.commit()

    # Successful mutations write audit events through this separate session factory.

    async def request(method, path, key="reader-key", **kwargs):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.request(
                method,
                path,
                headers={"x-orbit-api-key": key},
                **kwargs,
            )

    yield request, project_id, factory, [task.id for task in tasks]
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def test_workforce_approved_plan_allocation_workflow(workforce_client):
    request, project_id, _factory, _task_ids = workforce_client
    base = f"/api/v1/projects/{project_id}/workforce"

    denied = asyncio.run(request("POST", f"{base}/employees", key="reader-key", json={
        "name": "Riya", "actor_id": "developer", "skills": ["python", "sql"], "weekly_capacity": 40,
    }))
    assert denied.status_code == 403

    created = asyncio.run(request("POST", f"{base}/employees", key="editor-key", json={
        "name": "Riya", "actor_id": "developer", "skills": ["python", "sql"], "weekly_capacity": 40,
    }))
    assert created.status_code == 200
    employee_id = created.json()["employee_id"]

    employees = asyncio.run(request("GET", f"{base}/employees"))
    assert employees.status_code == 200
    assert employees.json()[0]["name"] == "Riya"

    dates = {"start_date": "2026-11-23", "end_date": "2026-11-27"}
    invalid_leave = asyncio.run(request(
        "POST", f"{base}/employees/{employee_id}/leave", key="editor-key",
        json={"start_date": "2026-11-27", "end_date": "2026-11-23", "reason": "family leave"},
    ))
    assert invalid_leave.status_code == 422
    leave = asyncio.run(request(
        "POST", f"{base}/employees/{employee_id}/leave", key="editor-key",
        json={"start_date": "2026-12-01", "end_date": "2026-12-01", "reason": "planned leave"},
    ))
    assert leave.status_code == 200

    draft_plan = asyncio.run(request(
        "POST", f"{base}/tasks/3/recommendations", json={**dates, "estimated_hours": 8},
    ))
    assert draft_plan.status_code == 409

    recommendation = asyncio.run(request(
        "POST", f"{base}/tasks/1/recommendations", json={**dates, "estimated_hours": 32},
    ))
    assert recommendation.status_code == 200
    assert recommendation.json()[0]["employee_id"] == employee_id
    assert recommendation.json()[0]["matching_skills"] == ["python", "sql"]

    assignment_body = {**dates, "estimated_hours": 32, "employee_id": employee_id}
    editor_assignment = asyncio.run(request(
        "POST", f"{base}/tasks/1/assign", key="editor-key", json=assignment_body,
    ))
    assert editor_assignment.status_code == 403

    assigned = asyncio.run(request(
        "POST", f"{base}/tasks/1/assign", key="approver-key", json=assignment_body,
    ))
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "assigned"

    assignments = asyncio.run(request("GET", f"{base}/assignments"))
    assert assignments.status_code == 200
    assert assignments.json()[0]["task_id"] == 1
    assert assignments.json()[0]["employee_id"] == employee_id

    duplicate = asyncio.run(request(
        "POST", f"{base}/tasks/1/assign", key="approver-key", json=assignment_body,
    ))
    assert duplicate.status_code == 409

    over_capacity = asyncio.run(request(
        "POST", f"{base}/tasks/2/assign", key="approver-key",
        json={**dates, "estimated_hours": 16, "employee_id": employee_id},
    ))
    assert over_capacity.status_code == 409

    cross_project = asyncio.run(request(
        "POST", f"{base}/tasks/4/recommendations", json={**dates, "estimated_hours": 8},
    ))
    assert cross_project.status_code == 404


def test_workforce_input_limits_and_unavailable_employee(workforce_client):
    request, project_id, _factory, _task_ids = workforce_client
    base = f"/api/v1/projects/{project_id}/workforce"
    invalid_capacity = asyncio.run(request(
        "POST", f"{base}/employees", key="editor-key",
        json={"name": "Invalid", "skills": [], "weekly_capacity": 81},
    ))
    assert invalid_capacity.status_code == 422

    duplicate_skills = asyncio.run(request(
        "POST", f"{base}/employees", key="editor-key",
        json={"name": "Duplicate skills", "skills": [" Python ", "python"]},
    ))
    assert duplicate_skills.status_code == 422

    excessive_schedule = asyncio.run(request(
        "POST", f"{base}/tasks/1/recommendations", key="reader-key",
        json={"start_date": "2026-11-23", "end_date": "2038-01-01", "estimated_hours": 8},
    ))
    assert excessive_schedule.status_code == 422

    missing_employee = asyncio.run(request(
        "POST", f"{base}/tasks/1/assign", key="approver-key",
        json={"employee_id": 999, "start_date": "2026-11-23", "end_date": "2026-11-27", "estimated_hours": 1},
    ))
    assert missing_employee.status_code == 409


def test_active_assignments_block_leave_and_employee_deactivation(workforce_client):
    request, project_id, _factory, _task_ids = workforce_client
    base = f"/api/v1/projects/{project_id}/workforce"
    employee_response = asyncio.run(request(
        "POST", f"{base}/employees", key="editor-key",
        json={"name": "Capacity protected", "actor_id": "capacity-dev", "skills": ["python", "sql"], "weekly_capacity": 40},
    ))
    assert employee_response.status_code == 200
    employee_id = employee_response.json()["employee_id"]
    dates = {"start_date": "2026-11-23", "end_date": "2026-11-27", "estimated_hours": 8}
    assignment = asyncio.run(request(
        "POST", f"{base}/tasks/1/assign", key="approver-key",
        json={**dates, "employee_id": employee_id},
    ))
    assert assignment.status_code == 200

    conflicting_leave = asyncio.run(request(
        "POST", f"{base}/employees/{employee_id}/leave", key="editor-key",
        json={**{key: dates[key] for key in ("start_date", "end_date")}, "reason": "Planned time away"},
    ))
    assert conflicting_leave.status_code == 409

    deactivate = asyncio.run(request(
        "PATCH", f"/api/v1/workforce/employees/{employee_id}", key="directory-key",
        json={"active": False},
    ))
    assert deactivate.status_code == 409

    cancelled = asyncio.run(request(
        "POST", f"{base}/assignments/{assignment.json()['assignment_id']}/cancel", key="approver-key",
        json={"reason": "The disposable capacity check is complete."},
    ))
    assert cancelled.status_code == 200
    approved_leave = asyncio.run(request(
        "POST", f"{base}/employees/{employee_id}/leave", key="editor-key",
        json={**{key: dates[key] for key in ("start_date", "end_date")}, "reason": "Planned time away"},
    ))
    assert approved_leave.status_code == 200
    leave_id = approved_leave.json()["leave_id"]
    edited_leave = asyncio.run(request(
        "PATCH", f"{base}/employees/{employee_id}/leave/{leave_id}", key="editor-key",
        json={"reason": "Updated time away"},
    ))
    assert edited_leave.status_code == 200
    cancelled_leave = asyncio.run(request(
        "POST", f"{base}/employees/{employee_id}/leave/{leave_id}/cancel", key="editor-key",
        json={"reason": "Schedule changed"},
    ))
    assert cancelled_leave.status_code == 200
    assert cancelled_leave.json()["status"] == "cancelled"


def test_employee_directory_membership_scoring_and_lifecycle(workforce_client):
    request, project_id, factory, task_ids = workforce_client
    other_project_id = 702
    base = f"/api/v1/projects/{project_id}/workforce"
    other_base = f"/api/v1/projects/{other_project_id}/workforce"

    first_profile = asyncio.run(request(
        "POST", "/api/v1/workforce/employees", key="directory-key", json={
            "name": "Riya", "email": "RIYA@example.test", "actor_id": "developer",
            "role": "Backend Engineer", "skills": ["python", "sql"],
            "skill_proficiency": {"python": 4, "sql": 3}, "relevant_experience_years": 5,
            "weekly_capacity": 40,
        },
    ))
    assert first_profile.status_code == 200
    first_id = first_profile.json()["id"]
    assert first_profile.json()["skill_proficiency"] == {"python": 4, "sql": 3}
    assert first_profile.json()["identity_linked"] is True

    second_profile = asyncio.run(request(
        "POST", "/api/v1/workforce/employees", key="directory-key", json={
            "name": "Riya", "email": "second@example.test", "actor_id": "developer-2",
            "role": "Backend Engineer", "skills": ["python", "sql"],
            "skill_proficiency": {"python": 3, "sql": 3}, "relevant_experience_years": 2,
            "weekly_capacity": 40,
        },
    ))
    assert second_profile.status_code == 200
    second_id = second_profile.json()["id"]
    assert second_id != first_id  # Names are not identity keys.

    duplicate_email = asyncio.run(request(
        "POST", "/api/v1/workforce/employees", key="directory-key", json={
            "name": "Another Name", "email": "riya@EXAMPLE.test", "skills": [],
        },
    ))
    assert duplicate_email.status_code == 409

    for employee_id in (first_id, second_id):
        added = asyncio.run(request(
            "POST", f"{base}/employees/{employee_id}/membership", key="directory-key",
        ))
        assert added.status_code == 200
    cross_project_member = asyncio.run(request(
        "POST", f"{other_base}/employees/{first_id}/membership", key="directory-key",
    ))
    assert cross_project_member.status_code == 200
    duplicate_membership = asyncio.run(request(
        "POST", f"{base}/employees/{first_id}/membership", key="directory-key",
    ))
    assert duplicate_membership.status_code == 409
    projects = asyncio.run(request(
        "GET", f"/api/v1/workforce/employees/{first_id}/projects", key="directory-key",
    ))
    assert projects.status_code == 200
    assert {item["project_id"] for item in projects.json()} == {project_id, other_project_id}

    skills = asyncio.run(request(
        "PUT", f"/api/v1/workforce/employees/{first_id}/skills", key="directory-key",
        json={"skills": ["python", "sql"], "skill_proficiency": {"python": 5, "sql": 4}},
    ))
    assert skills.status_code == 200
    weights = {"skill": 40, "availability": 25, "experience": 15, "workload": 15, "familiarity": 5}
    saved_weights = asyncio.run(request("PUT", f"{base}/settings", key="directory-key", json=weights))
    assert saved_weights.status_code == 200
    bad_weights = asyncio.run(request(
        "PUT", f"{base}/settings", key="directory-key",
        json={**weights, "skill": 50},
    ))
    assert bad_weights.status_code == 422

    with factory() as db:
        db.add(TaskDependency(
            plan_id=1,
            task_id=task_ids[1],
            depends_on_task_id=task_ids[0],
        ))
        db.commit()

    dates = {"start_date": "2026-11-23", "end_date": "2026-11-27"}
    readiness = asyncio.run(request("GET", f"{base}/tasks/{task_ids[1]}/readiness"))
    assert readiness.status_code == 200
    assert readiness.json()["state"] == "waiting_for_dependencies"
    recommendations = asyncio.run(request(
        "POST", f"{base}/tasks/{task_ids[1]}/recommendations", json={**dates, "estimated_hours": 8},
    ))
    assert recommendations.status_code == 200
    assert recommendations.json()[0]["dependency_readiness"]["ready"] is False
    assert recommendations.json()[0]["skill_score"] == 90
    assert recommendations.json()[0]["experience_score"] == 50
    assert recommendations.json()[0]["eligible"] is True

    # Assignment is allowed before prerequisites finish, but execution is blocked.
    child_assignment = asyncio.run(request(
        "POST", f"{base}/tasks/{task_ids[1]}/assign", key="approver-key",
        json={**dates, "estimated_hours": 8, "employee_id": first_id},
    ))
    assert child_assignment.status_code == 200
    child_id = child_assignment.json()["assignment_id"]
    blocked_start = asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/start", key="developer-key",
    ))
    assert blocked_start.status_code == 409

    parent_assignment = asyncio.run(request(
        "POST", f"{base}/tasks/{task_ids[0]}/assign", key="approver-key",
        json={**dates, "estimated_hours": 8, "employee_id": first_id},
    ))
    assert parent_assignment.status_code == 200
    parent_id = parent_assignment.json()["assignment_id"]
    started = asyncio.run(request("POST", f"{base}/assignments/{parent_id}/start", key="developer-key"))
    assert started.status_code == 200
    invalid_progress = asyncio.run(request(
        "PATCH", f"{base}/assignments/{parent_id}/progress", key="developer-key",
        json={"progress_percent": 101, "note": "invalid"},
    ))
    assert invalid_progress.status_code == 422
    for progress in (50, 100):
        updated = asyncio.run(request(
            "PATCH", f"{base}/assignments/{parent_id}/progress", key="developer-key",
            json={"progress_percent": progress, "note": f"Completed {progress}%", "actual_hours": progress // 5},
        ))
        assert updated.status_code == 200
        assert updated.json()["actual_hours"] == progress // 5
    submitted = asyncio.run(request("POST", f"{base}/assignments/{parent_id}/submit", key="developer-key"))
    assert submitted.status_code == 200
    assert submitted.json()["completion_evidence"] == "Completed 100%"
    self_approval = asyncio.run(request(
        "POST", f"{base}/assignments/{parent_id}/approve", key="self-approver-key",
        json={"reason": "review complete"},
    ))
    assert self_approval.status_code == 403
    approved = asyncio.run(request(
        "POST", f"{base}/assignments/{parent_id}/approve", key="approver-key",
        json={"reason": "Acceptance criteria verified"},
    ))
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    readiness = asyncio.run(request("GET", f"{base}/tasks/{task_ids[1]}/readiness"))
    assert readiness.status_code == 200 and readiness.json()["ready"] is True
    started_child = asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/start", key="developer-key",
    ))
    assert started_child.status_code == 200
    blocker = asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/blocker", key="developer-key",
        json={"description": "Waiting for the upstream service contract."},
    ))
    assert blocker.status_code == 200 and blocker.json()["status"] == "blocked"
    resolved = asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/resolve-blocker", key="developer-key",
        json={"reason": "The service contract is now available."},
    ))
    assert resolved.status_code == 200 and resolved.json()["status"] == "in_progress"
    for progress in (100,):
        updated = asyncio.run(request(
            "PATCH", f"{base}/assignments/{child_id}/progress", key="developer-key",
            json={"progress_percent": progress, "note": "Work complete"},
        ))
        assert updated.status_code == 200
    assert asyncio.run(request("POST", f"{base}/assignments/{child_id}/submit", key="developer-key")).status_code == 200
    changes = asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/request-changes", key="approver-key",
        json={"reason": "Add the missing integration case."},
    ))
    assert changes.status_code == 200 and changes.json()["status"] == "changes_requested"
    assert asyncio.run(request("POST", f"{base}/assignments/{child_id}/start", key="developer-key")).status_code == 200
    assert asyncio.run(request(
        "PATCH", f"{base}/assignments/{child_id}/progress", key="developer-key",
        json={"progress_percent": 100, "note": "Integration case added"},
    )).status_code == 200
    assert asyncio.run(request("POST", f"{base}/assignments/{child_id}/submit", key="developer-key")).status_code == 200
    assert asyncio.run(request(
        "POST", f"{base}/assignments/{child_id}/approve", key="approver-key",
        json={"reason": "Updated work reviewed"},
    )).status_code == 200

    history = asyncio.run(request("GET", f"{base}/assignments/{child_id}/history"))
    assert history.status_code == 200
    assert {event["event_type"] for event in history.json()} >= {
        "assignment_created", "started", "blocker_reported", "blocker_resolved",
        "progress_updated", "submitted_for_review", "changes_requested", "completion_approved",
    }


    # A second employee is protected by the same capacity policy and project scope.
    child_task = ImplementationTask(
        plan_id=1, task_code="TASK-005", title="Reassignment fixture", description="For reassignment",
        required_skills=["python", "sql"], acceptance_criteria=[], execution_order=3,
    )
    with factory() as db:
        db.add(child_task)
        db.commit()
        child_task_id = child_task.id
    assignment = asyncio.run(request(
        "POST", f"{base}/tasks/{child_task_id}/assign", key="approver-key",
        json={**dates, "estimated_hours": 8, "employee_id": second_id},
    ))
    assert assignment.status_code == 200
    old_assignment_id = assignment.json()["assignment_id"]
    wrong_developer = asyncio.run(request(
        "POST", f"{base}/assignments/{old_assignment_id}/start", key="developer-key",
    ))
    assert wrong_developer.status_code == 403
    assert asyncio.run(request(
        "DELETE", f"{base}/employees/{second_id}/membership", key="directory-key",
    )).status_code == 409
    reassigned = asyncio.run(request(
        "POST", f"{base}/assignments/{old_assignment_id}/reassign", key="approver-key",
        json={**dates, "estimated_hours": 8, "employee_id": first_id, "reason": "Balance team workload"},
    ))
    assert reassigned.status_code == 200
    new_assignment_id = reassigned.json()["assignment_id"]
    cancel = asyncio.run(request(
        "POST", f"{base}/assignments/{new_assignment_id}/cancel", key="approver-key",
        json={"reason": "The task scope changed."},
    ))
    assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled"
    stopped_progress = asyncio.run(request(
        "PATCH", f"{base}/assignments/{new_assignment_id}/progress", key="developer-key",
        json={"progress_percent": 40, "note": "Should be denied"},
    ))
    assert stopped_progress.status_code == 409
    old_history = asyncio.run(request("GET", f"{base}/assignments/{old_assignment_id}/history"))
    assert old_history.status_code == 200
    assert any(item["event_type"] == "reassigned" for item in old_history.json())

    removed = asyncio.run(request(
        "DELETE", f"{base}/employees/{first_id}/membership", key="directory-key",
    ))
    assert removed.status_code == 200
    removed_second = asyncio.run(request(
        "DELETE", f"{base}/employees/{second_id}/membership", key="directory-key",
    ))
    assert removed_second.status_code == 200

    forbidden_project = asyncio.run(request("GET", f"{other_base}/employees", key="reader-key"))
    assert forbidden_project.status_code == 404


def test_stage6_proposal_review_capacity_exception_and_stage7_handoff(workforce_client, monkeypatch):
    class ScheduleDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 23)

    monkeypatch.setattr("app.api.routes.workforce.date", ScheduleDate)
    request, project_id, _factory, task_ids = workforce_client
    base = f"/api/v1/projects/{project_id}/workforce"
    profile = asyncio.run(request("POST", "/api/v1/workforce/employees", key="directory-key", json={
        "name": "Over capacity engineer", "actor_id": "over-capacity",
        "skills": ["python", "sql"], "skill_proficiency": {"python": 4, "sql": 3},
        "weekly_capacity": 40,
    }))
    assert profile.status_code == 200
    employee_id = profile.json()["id"]
    assert asyncio.run(request("POST", f"{base}/employees/{employee_id}/membership", key="directory-key")).status_code == 200

    dates = {"start_date": "2026-11-23", "end_date": "2026-11-26", "estimated_hours": 50}
    candidates = asyncio.run(request("POST", f"{base}/tasks/{task_ids[0]}/recommendations", json=dates))
    assert candidates.status_code == 200
    candidate = next(item for item in candidates.json() if item["employee_id"] == employee_id)
    assert candidate["eligibility_status"] == "requires_capacity_exception"
    assert candidate["eligible"] is False

    proposal = asyncio.run(request("POST", f"{base}/tasks/{task_ids[0]}/proposals", key="editor-key", json={
        **dates, "employee_id": employee_id,
    }))
    assert proposal.status_code == 200
    assignment_id = proposal.json()["assignment_id"]
    assert proposal.json()["status"] == "proposed"
    assert asyncio.run(request("GET", f"{base}/assignments")).json() == []
    assert len(asyncio.run(request("GET", f"{base}/proposals")).json()) == 1
    duplicate = asyncio.run(request("POST", f"{base}/tasks/{task_ids[0]}/proposals", key="editor-key", json={
        **dates, "employee_id": employee_id,
    }))
    assert duplicate.status_code == 409

    forbidden = asyncio.run(request("POST", f"{base}/assignments/{assignment_id}/allocation-approve", key="editor-key", json={
        "reason": "Reviewer note",
    }))
    assert forbidden.status_code == 403
    no_override = asyncio.run(request("POST", f"{base}/assignments/{assignment_id}/allocation-approve", key="approver-key", json={
        "reason": "Reviewer approved",
    }))
    assert no_override.status_code == 409
    approved = asyncio.run(request("POST", f"{base}/assignments/{assignment_id}/allocation-approve", key="approver-key", json={
        "reason": "Urgent delivery allocation accepted",
        "capacity_override_reason": "Manager accepts the temporary capacity exception after review",
    }))
    assert approved.status_code == 200
    assert approved.json()["status"] == "assigned"
    assert approved.json()["capacity_override_reason"].startswith("Manager accepts")
    assert asyncio.run(request("GET", f"{base}/proposals")).json() == []
    events = asyncio.run(request("GET", f"{base}/assignments/{assignment_id}/history"))
    approval_event = next(item for item in events.json() if item["event_type"] == "allocation_approved")
    assert approval_event["note"].startswith("Manager accepts")
    summary = asyncio.run(request("GET", f"{base}/summary"))
    assert summary.status_code == 200
    assert summary.json()["allocation_conflicts"] == 1
    assert summary.json()["team_workload"][0]["resource_status"] == "FULLY_ALLOCATED"

    rejected_proposal = asyncio.run(request("POST", f"{base}/tasks/{task_ids[1]}/proposals", key="editor-key", json={
        "start_date": "2026-11-23", "end_date": "2026-11-27", "estimated_hours": 8,
        "employee_id": employee_id,
    }))
    assert rejected_proposal.status_code == 200
    rejected = asyncio.run(request("POST", f"{base}/assignments/{rejected_proposal.json()['assignment_id']}/allocation-reject", key="approver-key", json={
        "reason": "Capacity is reserved for higher priority work.",
    }))
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    handoff = asyncio.run(request("GET", f"{base}/stage7-handoff"))
    assert handoff.status_code == 200
    assert handoff.json()["autonomous_execution_enabled"] is False
    assert handoff.json()["execution_started"] is False
    assert len(handoff.json()["assignments"]) == 1
    assert handoff.json()["assignments"][0]["approval_status"] == "approved"
