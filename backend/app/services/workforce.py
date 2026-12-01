"""Deterministic employee availability, recommendations, and task readiness."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import ImplementationPlan, ImplementationTask, TaskDependency
from app.models.workforce import (
    WorkforceActiveAssignment,
    WorkforceAssignment,
    WorkforceEmployee,
    WorkforceLeave,
    WorkforceMember,
    WorkforceProjectSettings,
)


DEFAULT_SCORING_WEIGHTS = {
    "skill": 40,
    "availability": 25,
    "experience": 15,
    "workload": 15,
    "familiarity": 5,
}
SKILL_LEVELS = {1: "beginner", 2: "basic", 3: "intermediate", 4: "advanced", 5: "expert"}
ACTIVE_ASSIGNMENT_STATUSES = {
    "assigned", "in_progress", "blocked", "in_review", "changes_requested",
}


def weekdays(start: date, end: date):
    """Yield weekdays between two inclusive dates."""
    day = start
    while day <= end:
        if day.weekday() < 5:
            yield day
        day += timedelta(days=1)


def normalize_skill(skill: str) -> str:
    return str(skill).strip().casefold()


def normalized_weights(db: Session, project_id: int) -> dict[str, float]:
    """Load project weights and normalize them to percentages summing to 100."""
    row = db.get(WorkforceProjectSettings, project_id)
    supplied = row.scoring_weights if row else DEFAULT_SCORING_WEIGHTS
    if not isinstance(supplied, dict) or set(supplied) != set(DEFAULT_SCORING_WEIGHTS):
        supplied = DEFAULT_SCORING_WEIGHTS
    try:
        values = {key: float(supplied[key]) for key in DEFAULT_SCORING_WEIGHTS}
    except (TypeError, ValueError):
        values = dict(DEFAULT_SCORING_WEIGHTS)
    total = sum(values.values())
    if any(value < 0 for value in values.values()) or total <= 0:
        values = dict(DEFAULT_SCORING_WEIGHTS)
        total = 100
    return {key: value * 100 / total for key, value in values.items()}


def allocated_hours(db: Session, employee_id: int, start: date, end: date, *, lock: bool = False) -> float:
    """Return this employee's scheduled hours in the requested inclusive date range."""
    query = (
        db.query(WorkforceAssignment)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .filter(
            WorkforceAssignment.employee_id == employee_id,
            WorkforceAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
        )
    )
    if lock:
        query = query.with_for_update()
    total = 0.0
    for assignment in query.all():
        scheduled_days = list(weekdays(assignment.start_date, assignment.end_date))
        if not scheduled_days:
            continue
        overlapping_days = sum(start <= day <= end for day in scheduled_days)
        total += assignment.estimated_hours * overlapping_days / len(scheduled_days)
    return total


def capacity_summary(
    db: Session,
    employee: WorkforceEmployee,
    start: date,
    end: date,
    *,
    lock_records: bool = False,
) -> dict[str, float]:
    """Calculate weekday capacity, leave, committed workload, and remaining hours."""
    days = list(weekdays(start, end))
    if not days:
        return {"capacity_hours": 0.0, "allocated_hours": 0.0, "available_hours": 0.0}
    leave_query = db.query(WorkforceLeave).filter_by(employee_id=employee.id, status="approved")
    if lock_records:
        leave_query = leave_query.with_for_update()
    leave_rows = leave_query.all()
    work_days = [
        day for day in days
        if not any(item.start_date <= day <= item.end_date for item in leave_rows)
    ]
    capacity = len(work_days) * employee.weekly_capacity / 5
    assigned = allocated_hours(db, employee.id, start, end, lock=lock_records)
    return {
        "capacity_hours": round(capacity, 2),
        "allocated_hours": round(assigned, 2),
        "available_hours": round(max(0.0, capacity - assigned), 2),
    }


def availability(db: Session, employee: WorkforceEmployee, start: date, end: date) -> float:
    return capacity_summary(db, employee, start, end)["available_hours"]


def _skill_match(employee: WorkforceEmployee, required_skills: list[str]) -> dict:
    required = sorted({normalize_skill(skill) for skill in required_skills if normalize_skill(skill)})
    skills = {normalize_skill(skill) for skill in (employee.skills or [])}
    levels = {normalize_skill(key): value for key, value in (employee.skill_proficiency or {}).items()
              if isinstance(key, str) and isinstance(value, int)}
    matched = [skill for skill in required if skill in skills]
    missing = [skill for skill in required if skill not in skills]
    gaps = [skill for skill in matched if levels.get(skill, 2) < 2]
    proficiency = {skill: levels.get(skill, 2) for skill in matched}
    score = (sum(proficiency.values()) / (5 * len(required)) * 100) if required else 100.0
    return {"required_skills": required, "matching_skills": matched,
            "missing_skills": missing, "proficiency_gaps": gaps,
            "skill_score": score, "skill_proficiency": proficiency}


def _experience_score(years: int | None) -> float:
    # Unknown history gets a neutral midpoint; it is never treated as zero years.
    if years is None:
        return 50.0
    return min(max(years, 0) / 10 * 100, 100.0)


def _familiarity_score(db: Session, employee_id: int, category: str) -> tuple[float, int]:
    completed_count = (
        db.query(WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .filter(
            WorkforceAssignment.employee_id == employee_id,
            WorkforceAssignment.status == "completed",
            ImplementationTask.category == category,
        )
        .count()
    )
    return min(completed_count / 3 * 100, 100.0), completed_count


def recommendations(
    db: Session,
    project_id: int,
    task: ImplementationTask,
    start: date,
    end: date,
    hours: int,
    *,
    lock_records: bool = False,
    include_ineligible: bool = False,
) -> list[dict]:
    """Rank eligible project members with explainable, configurable score parts."""
    base_weights = normalized_weights(db, project_id)
    priority = (task.priority or "medium").casefold()
    weights = dict(base_weights)
    # High urgency favors available capacity; low urgency favors workload balance.
    if priority in {"high", "critical"}:
        shift = min(10 if priority == "critical" else 5, weights["workload"])
        weights["availability"] += shift
        weights["workload"] -= shift
    elif priority == "low":
        shift = min(5, weights["availability"])
        weights["availability"] -= shift
        weights["workload"] += shift

    candidates = []
    members = db.query(WorkforceMember).filter_by(project_id=project_id).all()
    for member in members:
        employee = db.get(WorkforceEmployee, member.employee_id)
        if employee is None or not employee.active:
            continue
        match = _skill_match(employee, task.required_skills or [])
        skill_score = match["skill_score"]
        capacity = capacity_summary(db, employee, start, end, lock_records=lock_records)
        capacity_ok = capacity["available_hours"] + 0.00001 >= hours
        skill_ok = not match["missing_skills"] and not match["proficiency_gaps"]
        if not include_ineligible and (not employee.active or not skill_ok or not capacity_ok):
            continue
        # More free capacity than the task needs improves scheduling flexibility,
        # but the score saturates once twice the requested hours are available.
        availability_score = min(capacity["available_hours"] / (hours * 2), 1.0) * 100
        if capacity["capacity_hours"] > 0:
            workload_score = max(0.0, 100 - capacity["allocated_hours"] / capacity["capacity_hours"] * 100)
        else:
            workload_score = 0.0
        experience_score = _experience_score(employee.relevant_experience_years)
        familiarity_score, completed_similar = _familiarity_score(db, employee.id, task.category or "unclassified")
        parts = {
            "skill_score": skill_score,
            "availability_score": availability_score,
            "experience_score": experience_score,
            "workload_score": workload_score,
            "task_familiarity_score": familiarity_score,
        }
        overall = sum(
            parts["task_familiarity_score" if key == "familiarity" else f"{key}_score"] * weight / 100
            for key, weight in weights.items()
        )
        reasons = []
        if skill_ok:
            reasons.append("matches the recorded required skills and proficiency")
        if match["missing_skills"]:
            reasons.append("missing recorded skills: " + ", ".join(match["missing_skills"]))
        if match["proficiency_gaps"]:
            reasons.append("proficiency below the minimum for: " + ", ".join(match["proficiency_gaps"]))
        reasons.append(f"has {capacity['available_hours']:.1f} available of {hours} requested hours")
        if not capacity_ok:
            reasons.append("requires an authorized, justified capacity exception")
        if not employee.active:
            reasons.append("resource is inactive")
        validation = []
        if not employee.active:
            validation.append({"severity": "BLOCKER", "code": "RESOURCE_INACTIVE", "message": "Resource is inactive."})
        for skill in match["missing_skills"]:
            validation.append({"severity": "BLOCKER", "code": "SKILL_MISSING", "message": f"No verified {skill} skill is recorded."})
        for skill in match["proficiency_gaps"]:
            validation.append({"severity": "BLOCKER", "code": "PROFICIENCY_GAP", "message": f"Recorded proficiency for {skill} is below the minimum level 2."})
        if not capacity_ok:
            validation.append({"severity": "WARNING", "code": "CAPACITY_EXCEPTION_REQUIRED",
                               "message": f"Requested effort {hours}h exceeds estimated available capacity {capacity['available_hours']}h."})
        if employee.relevant_experience_years is None:
            reasons.append("experience is not recorded")
        if completed_similar == 0:
            reasons.append("no completed tasks in this category are recorded")
        candidates.append({
            "employee_id": employee.id,
            "employee_name": employee.name,
            "role": employee.role,
            "score": round(overall, 2),
            **{key: round(value, 2) for key, value in parts.items()},
            **match,
            "eligible": bool(employee.active and skill_ok and capacity_ok),
            "eligibility_status": ("eligible" if employee.active and skill_ok and capacity_ok else
                                   "requires_capacity_exception" if employee.active and skill_ok else "ineligible"),
            "validation_findings": validation,
            "available_hours": capacity["available_hours"],
            "capacity_hours": capacity["capacity_hours"],
            "allocated_hours": capacity["allocated_hours"],
            "priority": priority,
            "applied_weights": {key: round(value, 2) for key, value in weights.items()},
            "reason": "; ".join(reasons) + ".",
        })
    return sorted(candidates, key=lambda item: (not item["eligible"], -item["score"], item["employee_id"]))


def dependency_readiness(db: Session, task: ImplementationTask) -> dict:
    """Check prerequisite state and detect missing or circular plan dependencies."""
    plan = db.get(ImplementationPlan, task.plan_id)
    if plan is None:
        return {"state": "blocked", "ready": False, "reason": "Implementation plan is missing", "blocked_by": [], "cycle": []}
    tasks = {row.id: row for row in db.query(ImplementationTask).filter_by(plan_id=plan.id).all()}
    edges = db.query(TaskDependency).filter_by(plan_id=plan.id).all()
    graph: dict[int, list[int]] = {task_id: [] for task_id in tasks}
    missing = []
    for edge in edges:
        if edge.task_id not in tasks or edge.depends_on_task_id not in tasks:
            missing.append(edge.depends_on_task_id)
        else:
            graph[edge.task_id].append(edge.depends_on_task_id)

    state: dict[int, int] = {}
    path: list[int] = []
    cycle_nodes: list[int] = []

    def visit(task_id: int):
        state[task_id] = 1
        path.append(task_id)
        for dependency_id in graph.get(task_id, []):
            if state.get(dependency_id, 0) == 0:
                visit(dependency_id)
            elif state.get(dependency_id) == 1:
                start_index = path.index(dependency_id)
                cycle_nodes.extend(path[start_index:])
        path.pop()
        state[task_id] = 2

    visit(task.id)
    reachable = set()
    pending = list(graph.get(task.id, []))
    while pending:
        dependency_id = pending.pop()
        if dependency_id in reachable:
            continue
        reachable.add(dependency_id)
        pending.extend(graph.get(dependency_id, []))
    blocked_by = [
        {"task_id": dep_id, "task_code": tasks[dep_id].task_code, "status": tasks[dep_id].task_status}
        for dep_id in graph.get(task.id, [])
        if tasks[dep_id].task_status.casefold() != "completed"
    ]
    cycle = sorted(set(cycle_nodes) & ({task.id} | reachable))
    if missing or cycle:
        state_name, ready = "blocked", False
        reason = "Dependency graph has missing references" if missing else "Dependency graph contains a cycle"
    elif blocked_by:
        state_name, ready = "waiting_for_dependencies", False
        reason = "One or more prerequisite tasks are not completed"
    else:
        state_name, ready = "ready", True
        reason = "All prerequisite tasks are completed"
    return {
        "state": state_name,
        "ready": ready,
        "reason": reason,
        "blocked_by": blocked_by,
        "missing_dependency_ids": sorted(set(missing)),
        "cycle": cycle,
    }


ALLOWED_ASSIGNMENT_TRANSITIONS = {
    "assigned": {"in_progress", "cancelled"},
    "in_progress": {"blocked", "in_review", "cancelled"},
    "blocked": {"in_progress", "cancelled"},
    "in_review": {"completed", "changes_requested"},
    "changes_requested": {"in_progress", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def validate_transition(current: str, target: str) -> bool:
    return target in ALLOWED_ASSIGNMENT_TRANSITIONS.get(current, set())
