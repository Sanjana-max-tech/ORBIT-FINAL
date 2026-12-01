"""Deterministic tests for workforce scoring, availability, dependencies, and states."""
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.models import ImplementationPlan, ImplementationTask, Project, ProjectAnalysis, TaskDependency
from app.models.workforce import (
    WorkforceActiveAssignment,
    WorkforceAssignment,
    WorkforceEmployee,
    WorkforceLeave,
    WorkforceMember,
    WorkforceProjectSettings,
)
from app.services.workforce import (
    capacity_summary,
    dependency_readiness,
    recommendations,
    validate_transition,
)


def make_session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def seed_task(db, project_id=81, task_code="TASK-001", required_skills=None, priority="medium"):
    project = Project(id=project_id, name="Workforce unit test", description="Fixture")
    db.add(project)
    db.flush()
    analysis = ProjectAnalysis(
        project_id=project_id, analysis_version=1,
        original_input="Approved test", analysis_result={},
    )
    db.add(analysis)
    db.flush()
    plan = ImplementationPlan(
        public_id=f"plan-{project_id}", project_id=project_id,
        analysis_id=analysis.id, revision=1, complexity={}, status="approved",
    )
    db.add(plan)
    db.flush()
    task = ImplementationTask(
        plan_id=plan.id, task_code=task_code, title=task_code,
        description="Fixture task", required_skills=required_skills or ["python"],
        acceptance_criteria=[], execution_order=1, priority=priority,
    )
    db.add(task)
    db.flush()
    return project, plan, task


def test_weekday_capacity_accounts_for_leave_and_overlapping_assignment():
    engine, factory = make_session()
    try:
        with factory() as db:
            project, _plan, task = seed_task(db)
            employee = WorkforceEmployee(
                name="Developer", skills=["python"], skill_proficiency={"python": 4}, weekly_capacity=40,
            )
            db.add(employee)
            db.flush()
            db.add_all([
                WorkforceMember(project_id=project.id, employee_id=employee.id),
                WorkforceLeave(
                    employee_id=employee.id,
                    start_date=date(2026, 11, 23),
                    end_date=date(2026, 11, 23),
                    status="approved",
                ),
            ])
            existing = WorkforceAssignment(
                task_id=task.id, employee_id=employee.id,
                start_date=date(2026, 11, 23), end_date=date(2026, 11, 27),
                estimated_hours=16, status="in_progress",
            )
            db.add(existing)
            db.flush()
            db.add(WorkforceActiveAssignment(task_id=task.id, assignment_id=existing.id))
            db.flush()
            summary = capacity_summary(db, employee, date(2026, 11, 23), date(2026, 11, 27))
            assert summary == {"capacity_hours": 32.0, "allocated_hours": 16.0, "available_hours": 16.0}
    finally:
        engine.dispose()


def test_recommendations_apply_skill_proficiency_experience_and_project_weights():
    engine, factory = make_session()
    try:
        with factory() as db:
            project, _plan, task = seed_task(db, required_skills=["python", "sql"], priority="high")
            employee = WorkforceEmployee(
                name="Experienced", skills=["python", "sql"],
                skill_proficiency={"python": 5, "sql": 3},
                relevant_experience_years=10, weekly_capacity=40,
            )
            missing_skill = WorkforceEmployee(name="Missing skill", skills=["python"], weekly_capacity=40)
            inactive = WorkforceEmployee(name="Inactive", skills=["python", "sql"], active=False, weekly_capacity=40)
            db.add_all([employee, missing_skill, inactive])
            db.flush()
            db.add_all([
                WorkforceMember(project_id=project.id, employee_id=employee.id),
                WorkforceMember(project_id=project.id, employee_id=missing_skill.id),
                WorkforceMember(project_id=project.id, employee_id=inactive.id),
                WorkforceProjectSettings(project_id=project.id, scoring_weights={
                    "skill": 40, "availability": 25, "experience": 15, "workload": 15, "familiarity": 5,
                }),
            ])
            db.flush()
            ranked = recommendations(
                db, project.id, task, date(2026, 11, 23), date(2026, 11, 27), 8,
            )
            assert [item["employee_id"] for item in ranked] == [employee.id]
            item = ranked[0]
            assert item["skill_score"] == 80
            assert item["experience_score"] == 100
            assert item["task_familiarity_score"] == 0
            assert item["applied_weights"]["availability"] == 30
            assert item["score"] == 87
            assert "no completed tasks" in item["reason"]
    finally:
        engine.dispose()


def test_dependency_readiness_handles_ready_waiting_and_cycles():
    engine, factory = make_session()
    try:
        with factory() as db:
            project, plan, first = seed_task(db)
            second = ImplementationTask(
                plan_id=plan.id, task_code="TASK-002", title="Second",
                description="Depends on first", required_skills=[], acceptance_criteria=[], execution_order=2,
            )
            db.add(second)
            db.flush()
            db.add(TaskDependency(plan_id=plan.id, task_id=second.id, depends_on_task_id=first.id))
            db.flush()
            waiting = dependency_readiness(db, second)
            assert waiting["state"] == "waiting_for_dependencies"
            first.task_status = "completed"
            db.flush()
            ready = dependency_readiness(db, second)
            assert ready["ready"] is True
            db.add(TaskDependency(plan_id=plan.id, task_id=first.id, depends_on_task_id=second.id))
            db.flush()
            cycle = dependency_readiness(db, second)
            assert cycle["state"] == "blocked"
            assert cycle["cycle"]
    finally:
        engine.dispose()


def test_assignment_transition_policy_rejects_arbitrary_changes():
    assert validate_transition("assigned", "in_progress")
    assert validate_transition("blocked", "in_progress")
    assert validate_transition("in_review", "completed")
    assert validate_transition("in_review", "changes_requested")
    assert not validate_transition("assigned", "completed")
    assert not validate_transition("cancelled", "in_progress")
    assert not validate_transition("completed", "cancelled")
