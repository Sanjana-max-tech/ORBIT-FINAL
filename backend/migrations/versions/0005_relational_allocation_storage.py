"""Add relational storage for implementation plans and allocations.

Existing plan JSON is retained. Its current and historical plan snapshots are
copied idempotently into the new tables; the JSON is deliberately not rewritten.
"""
import json
from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, select

from app.database.session import Base
from app import models  # noqa: F401 - register all relational tables


revision = "0005_relational_allocation_storage"
down_revision = "0004_project_specification"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "implementation_plans",
    "implementation_tasks",
    "task_dependencies",
    "allocation_decisions",
    "allocation_history",
)


def _mapping(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        try:
            result = json.loads(value)
            return result if isinstance(result, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _positive_int(value):
    try:
        return int(value) if int(value) > 0 else None
    except (TypeError, ValueError):
        return None


def _backfill_plan(connection, tables, row, plan_data, ordinal, existing_requirement_ids):
    if not isinstance(plan_data, dict) or not isinstance(plan_data.get("tasks", []), list):
        return

    plan_table = tables["implementation_plans"]
    task_table = tables["implementation_tasks"]
    dep_table = tables["task_dependencies"]
    decision_table = tables["allocation_decisions"]
    history_table = tables["allocation_history"]

    revision_number = _positive_int(plan_data.get("revision")) or ordinal
    public_id = plan_data.get("plan_id")
    if not isinstance(public_id, str) or not public_id.strip() or len(public_id.strip()) > 36:
        public_id = str(uuid5(NAMESPACE_URL, f"orbit-analysis-{row['id']}-plan-{ordinal}:{public_id}"))
    else:
        public_id = public_id.strip()
    if connection.execute(select(plan_table.c.id).where(plan_table.c.public_id == public_id)).first():
        return
    while connection.execute(select(plan_table.c.id).where(
        plan_table.c.analysis_id == row["id"], plan_table.c.revision == revision_number
    )).first():
        revision_number += 1

    complexity = plan_data.get("complexity")
    if not isinstance(complexity, dict):
        complexity = {"level": complexity or "undetermined", "note": "Imported from the prior analysis JSON."}
    models_snapshot = plan_data.get("models")
    if not isinstance(models_snapshot, list):
        models_snapshot = []

    plan_result = connection.execute(plan_table.insert().values(
        public_id=public_id,
        project_id=row["project_id"],
        analysis_id=row["id"],
        revision=revision_number,
        project_mode=plan_data.get("project_mode") or "programmer",
        complexity=complexity,
        status=plan_data.get("status") or "awaiting_approval",
        model_registry_status=plan_data.get("model_registry_status") or "unknown",
        model_snapshot=models_snapshot,
        notice=plan_data.get("notice"),
        is_legacy_backfill=True,
    ))
    plan_id = plan_result.inserted_primary_key[0]

    task_rows = []
    code_map = {}
    for index, old_task in enumerate(plan_data.get("tasks", []), 1):
        if not isinstance(old_task, dict):
            continue
        task_code = str(old_task.get("task_id") or f"TASK-{index:03d}")[:64]
        if task_code in code_map:
            task_code = f"TASK-{index:03d}"
        old_requirement_ids = old_task.get("requirement_ids") or []
        requirement_id = None
        if old_requirement_ids:
            candidate = old_requirement_ids[0]
            requirement_id = _positive_int(candidate)
            if requirement_id not in existing_requirement_ids:
                requirement_id = existing_requirement_ids.get(str(candidate).casefold())
        category = old_task.get("category") or "unclassified"
        skills = old_task.get("required_skills")
        criteria = old_task.get("acceptance_criteria")
        deps = old_task.get("dependencies")
        recommendation = old_task.get("recommendation")
        recommendation = recommendation if isinstance(recommendation, dict) else {}
        execution_order = _positive_int(old_task.get("execution_order")) or index
        task_rows.append({
            "task_code": task_code,
            "old_task": old_task,
            "requirement_id": requirement_id,
            "category": category,
            "required_skills": skills if isinstance(skills, list) else [],
            "acceptance_criteria": criteria if isinstance(criteria, list) else [],
            "dependencies": deps if isinstance(deps, list) else [],
            "recommendation": recommendation,
            "execution_order": execution_order,
        })

    # Ensure the unique execution-order key remains valid for old snapshots.
    used_orders = set()
    for task_index, item in enumerate(task_rows, 1):
        order = item["execution_order"]
        while order in used_orders:
            order = task_index + max(used_orders, default=0)
        item["execution_order"] = order
        used_orders.add(order)
        task = item["old_task"]
        task_result = connection.execute(task_table.insert().values(
            plan_id=plan_id,
            task_code=item["task_code"],
            title=str(task.get("name") or task.get("title") or item["task_code"])[:255],
            description=str(task.get("description") or task.get("name") or "Legacy task"),
            requirement_id=item["requirement_id"],
            category=item["category"],
            priority=task.get("priority") or "medium",
            complexity=task.get("complexity") or "undetermined",
            required_skills=item["required_skills"],
            acceptance_criteria=item["acceptance_criteria"],
            required_input=task.get("required_input"),
            expected_output=task.get("expected_output"),
            suggested_human_role=task.get("human_role"),
            execution_order=item["execution_order"],
            task_status="planned",
        ))
        internal_id = task_result.inserted_primary_key[0]
        code_map[item["task_code"]] = internal_id

        recommendation = item["recommendation"]
        resource_type = recommendation.get("resource_type") or "human"
        resource = recommendation.get("resource") or task.get("human_role") or "Unassigned"
        evidence = recommendation.get("capability_evidence")
        evidence = dict(evidence) if isinstance(evidence, dict) else {}
        evidence.update({
            "reason": recommendation.get("reason"),
            "limitations": recommendation.get("limitations"),
            "human_approval_required": recommendation.get("human_approval_required", True),
        })
        score = _positive_int(recommendation.get("suitability_score", recommendation.get("score")))
        if score is not None and score > 100:
            score = None
        approval_status = task.get("approval_status") or "pending"
        decision_result = connection.execute(decision_table.insert().values(
            task_id=internal_id,
            resource_type=resource_type,
            selected_resource=str(resource)[:160],
            allocation_reason=str(recommendation.get("reason") or "Imported from the prior analysis JSON."),
            capability_evidence=evidence,
            suitability_score=score,
            alternatives=recommendation.get("alternatives") if isinstance(recommendation.get("alternatives"), list) else [],
            limitations=recommendation.get("limitations"),
            human_approval_required=bool(recommendation.get("human_approval_required", True)),
            approval_status=approval_status,
        ))
        decision_id = decision_result.inserted_primary_key[0]
        connection.execute(history_table.insert().values(
            task_id=internal_id,
            decision_id=decision_id,
            previous_resource_type=None,
            previous_resource=None,
            new_resource_type=resource_type,
            new_resource=str(resource)[:160],
            decision_action="backfilled",
            reason="Initial allocation state copied from the existing analysis JSON.",
            approval_status=approval_status,
        ))

    # Preserve only edges whose endpoints were safely migrated. The original
    # dependency lists remain untouched in analysis JSON as the audit source.
    pending_edges = []
    for item in task_rows:
        source_id = code_map.get(item["task_code"])
        for dependency_code in item["dependencies"]:
            target_id = code_map.get(str(dependency_code))
            if source_id and target_id and source_id != target_id:
                pending_edges.append((item["task_code"], str(dependency_code), source_id, target_id))
    adjacency = {code: set() for code in code_map}
    for source_code, target_code, source_id, target_id in pending_edges:
        # Add one edge at a time, rejecting the edge if it closes a cycle.
        stack = [source_code]
        seen = set()
        while stack:
            current = stack.pop()
            if current == target_code:
                break
            if current in seen:
                continue
            seen.add(current)
            stack.extend(adjacency.get(current, ()))
        else:
            adjacency[target_code].add(source_code)
            connection.execute(dep_table.insert().values(
                plan_id=plan_id, task_id=source_id, depends_on_task_id=target_id,
                dependency_type="depends_on",
            ))


def upgrade():
    connection = op.get_bind()
    inspector = inspect(connection)
    if "alembic_version" in inspector.get_table_names():
        version_column = next(
            (column for column in inspector.get_columns("alembic_version") if column["name"] == "version_num"),
            None,
        )
        current_length = getattr(version_column["type"], "length", None) if version_column else None
        if current_length is not None and current_length < 50:
            op.alter_column(
                "alembic_version",
                "version_num",
                existing_type=sa.String(length=current_length),
                type_=sa.String(length=50),
                existing_nullable=version_column["nullable"],
            )
    for table_name in NEW_TABLES:
        Base.metadata.tables[table_name].create(bind=connection, checkfirst=True)

    table_names = set(inspect(connection).get_table_names())
    if not {"project_analysis", "requirements"}.issubset(table_names):
        return
    tables = {name: Base.metadata.tables[name] for name in NEW_TABLES}
    requirement_rows = connection.execute(sa.text("SELECT id, project_id, requirement_code FROM requirements")).mappings().all()
    requirements_by_project = {}
    for item in requirement_rows:
        requirement_map = requirements_by_project.setdefault(item["project_id"], {})
        requirement_map[item["id"]] = item["id"]
        requirement_map[str(item["requirement_code"]).casefold()] = item["id"]

    rows = connection.execute(sa.text(
        "SELECT id, project_id, analysis_result FROM project_analysis ORDER BY project_id, analysis_version"
    )).mappings().all()
    for row in rows:
        result = _mapping(row["analysis_result"])
        plans = result.get("allocation_plans")
        plans = list(plans) if isinstance(plans, list) else []
        active = result.get("allocation_plan")
        if isinstance(active, dict) and not any(
            item.get("plan_id") == active.get("plan_id") for item in plans if isinstance(item, dict)
        ):
            plans.append(active)
        for index, plan_data in enumerate(plans, 1):
            _backfill_plan(connection, tables, row, plan_data, index, requirements_by_project.get(row["project_id"], {}))


def downgrade():
    connection = op.get_bind()
    inspector = inspect(connection)
    if "implementation_plans" not in inspector.get_table_names():
        return
    count = connection.execute(sa.text("SELECT count(*) FROM implementation_plans")).scalar_one()
    if count:
        raise RuntimeError(
            "Downgrade refused because relational plans may contain newer decisions. "
            "Export and preserve the relational records before manually removing these tables."
        )
    for table_name in reversed(NEW_TABLES):
        Base.metadata.tables[table_name].drop(bind=connection, checkfirst=True)
