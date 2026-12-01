"""Managed planning revisions, source checks and allocation eligibility."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, update

from app.intelligence.architecture_artifacts import design_elements
from app.intelligence.project_planning import PLAN_ASSUMPTIONS, analyze_plan, build_work
from app.models import AllocationDecision, AllocationHistory, ImplementationPlan, ImplementationTask, TaskDependency
from app.models.implementation_plan import ImplementationPlanArchitecture, ImplementationPlanReview
from app.models.workforce import WorkforceActiveAssignment
from app.schemas.architecture import ArchitectureDocument
from app.services.architecture_workflow import approved_planning_design, planning_receipt
from app.services.audit import record_event
from app.services.requirements_engineering import fingerprint, lock_project


TASK_COLUMNS = {
    "name": "title", "description": "description", "category": "category", "priority": "priority",
    "complexity": "complexity", "required_skills": "required_skills", "acceptance_criteria": "acceptance_criteria",
    "required_input": "required_input", "expected_output": "expected_output", "human_role": "suggested_human_role",
}


def latest_reviewed_plan(db, project_id, *, approved_only=False):
    query = db.query(ImplementationPlan).join(ImplementationPlanReview).filter(ImplementationPlan.project_id == project_id)
    if approved_only:
        query = query.filter(ImplementationPlan.status == "approved")
    return query.order_by(ImplementationPlan.revision.desc(), ImplementationPlan.id.desc()).first()


def source_current(plan, design):
    return bool(plan.review and plan.architecture_link and design
                and plan.architecture_link.architecture_id == design.id
                and plan.review.document["source_fingerprint"] == fingerprint(planning_receipt(design)))


def allocation_plan(db, project):
    _, architecture = approved_planning_design(db, project)
    approved = latest_reviewed_plan(db, project.id, approved_only=True)
    return approved if approved and source_current(approved, architecture) else None


def verify_allocation_source(db, project, plan):
    if project.intake_revision is not None:
        current = allocation_plan(db, project)
        if current is None or current.id != plan.id:
            raise HTTPException(409, "Allocation requires the current approved implementation plan.")


def verify_task_allocation(db, plan, task):
    if not plan.review:
        return
    if task.task_status == "completed":
        raise HTTPException(409, "This task is already complete.")
    history = plan.review.document["task_details"][task.task_code].get("prior_execution") or {}
    prior_id = history.get("task_record_id")
    if prior_id:
        previous_task = db.get(ImplementationTask, prior_id)
        if previous_task and previous_task.task_status == "completed":
            raise HTTPException(409, "An earlier version of this work is already complete.")
        if db.get(WorkforceActiveAssignment, prior_id):
            raise HTTPException(409, "An earlier version of this work still has an active assignment.")


def planning_event(db, plan, request, action, actor=None, note=None):
    principal = getattr(request.state, "orbit_principal", None) or {}
    record_event(
        db, action=f"plan.{action}", entity_type="implementation_plan", entity_id=plan.public_id,
        project_id=plan.project_id, actor_type="user", actor_id=actor or principal.get("actor_id"),
        correlation_id=request.headers.get("x-correlation-id"), category="planning",
        metadata={"version": plan.revision, "edit_revision": plan.review.edit_revision, "review_note": note},
    )


def _task_rows(db, plan):
    tasks = db.query(ImplementationTask).filter_by(plan_id=plan.id).order_by(ImplementationTask.execution_order).all()
    ids = {task.id: task.task_code for task in tasks}
    edges = {code: [] for code in ids.values()}
    for edge in db.query(TaskDependency).filter_by(plan_id=plan.id):
        edges[ids[edge.task_id]].append(ids[edge.depends_on_task_id])
    details = plan.review.document["task_details"]
    return [
        {"task_id": task.task_code, **{name: getattr(task, field) for name, field in TASK_COLUMNS.items()},
         **deepcopy(details[task.task_code]), "dependencies": sorted(edges[task.task_code]),
         "task_record_id": task.id, "task_status": task.task_status}
        for task in tasks
    ]


def _risk_register(architecture, analysis, tasks, critical):
    def score(likelihood, impact):
        rank = {"low": 1, "medium": 2, "high": 3}
        value = rank.get(str(likelihood).casefold(), 2) * rank.get(str(impact).casefold(), 2)
        return "high" if value >= 6 else "medium" if value >= 3 else "low"

    items = []
    for value in architecture.design_assumptions:
        items.append({"id": fingerprint(value)[:16], "description": value, "category": "technical",
                      "likelihood": "medium", "impact": "medium", "evidence": "Approved architecture assumption",
                      "severity": score("medium", "medium"), "status": "open", "related_constraints": [],
                      "task_ids": [row["task_id"] for row in tasks if row["category"] == "deployment"],
                      "mitigation": "Confirm the assumption with the responsible team before committing a delivery date.",
                      "owner": None})
    for dependency in architecture.integrations:
        if dependency.status == "confirmed":
            continue
        items.append({"id": f"integration/{dependency.id}", "description": f"Confirm the {dependency.external_system} contract.",
                      "category": "integration", "likelihood": "high", "impact": "high",
                      "evidence": dependency.evidence_reference or f"Proposed integration {dependency.id}",
                      "severity": score("high", "high"), "status": "open", "related_constraints": [],
                      "task_ids": [row["task_id"] for row in tasks
                                                       if dependency.id in row["architecture_refs"].get("integrations", [])],
                      "mitigation": "Validate access, data exchange and failure behavior before implementation.", "owner": None})
    context = (analysis.get("engineering") or {}).get("approved_context") or {}
    risks_by_id = {item["id"]: item for item in context.get("risk_register", []) if item.get("id")}
    for risk_id, risk in risks_by_id.items():
        if risk.get("status") in {"closed", "resolved"}:
            continue
        linked = {control.id for control in architecture.security_controls if risk_id in control.risk_references}
        likelihood = risk.get("likelihood") or "medium"
        impact = risk.get("impact") or "medium"
        items.append({"id": risk_id, "description": risk["description"], "evidence": f"Approved Intelligence risk {risk_id}",
                      "category": risk.get("category") or "technical", "likelihood": likelihood, "impact": impact,
                      "severity": score(likelihood, impact), "status": risk.get("status") or "open",
                      "related_constraints": risk.get("constraint_ids") or [], "task_ids": [row["task_id"] for row in tasks
                          if linked & set(row["architecture_refs"].get("security_controls", []))],
                      "mitigation": (risk.get("mitigation") or {}).get("text") or "Review mitigation with the risk owner.",
                      "owner": risk.get("owner"), "linked_risk_id": risk_id})
    for value in critical.get("bottlenecks", []):
        code = value["task_id"]
        items.append({"id": f"capacity/{code}", "description": f"Work depending on {code} may queue.",
                      "category": "schedule", "likelihood": "medium", "impact": "medium",
                      "evidence": f"{value['direct_dependents']} direct dependents on the critical path.",
                      "severity": score("medium", "medium"), "status": "open", "related_constraints": [],
                      "task_ids": [code], "owner": None,
                      "mitigation": "Confirm engineering capacity and reserve review time for this prerequisite."})
    return list({item["id"]: item for item in items}.values())


def _impact(old, proposed, retired, changed_elements):
    previous = {row["task_id"]: row for row in old}
    current = {row["task_id"]: row for row in proposed}
    changed = {key for key in set(previous) & set(current)
               if current[key]["source_signature"] != previous[key]["source_signature"]}
    changed |= set(current) - set(previous)
    affected = set(changed | set(retired))
    dependencies = []
    for key, row in {**previous, **current}.items():
        before = set(previous.get(key, {}).get("dependencies", []))
        after = set(current.get(key, {}).get("dependencies", []))
        if before != after:
            dependencies.append({"task_id": key, "added": sorted(after - before), "removed": sorted(before - after)})
            affected.add(key)
    all_tasks = {**previous, **current}
    prior = -1
    while prior != len(affected):
        prior = len(affected)
        affected.update(key for key, row in all_tasks.items() if set(row["dependencies"]) & affected)
    return {
        "added_tasks": sorted(set(current) - set(previous)), "changed_tasks": sorted(changed & set(previous)),
        "retired_tasks": sorted(retired), "affected_tasks": sorted(affected),
        "work_packages": sorted({all_tasks[key]["package_id"] for key in affected}),
        "milestones": sorted({all_tasks[key]["milestone_id"] for key in affected}),
        "dependencies": dependencies, "architecture_elements": changed_elements,
    }


def _record_details(row):
    excluded = set(TASK_COLUMNS) | {"task_id", "dependencies", "task_record_id", "task_status", "execution_order"}
    return {key: value for key, value in row.items() if key not in excluded}


def _write_graph(db, plan, rows, existing=None):
    existing = existing or {}
    if existing:
        db.query(TaskDependency).filter_by(plan_id=plan.id).delete(synchronize_session=False)
        db.execute(update(ImplementationTask).where(ImplementationTask.plan_id == plan.id)
                   .values(execution_order=ImplementationTask.execution_order + len(rows) + len(existing)))
    task_map = {}
    for order, row in enumerate(rows, 1):
        task = existing.get(row["task_id"]) or ImplementationTask(plan_id=plan.id, task_code=row["task_id"],
                requirement_id=row["primary_requirement_id"], task_status=row.get("task_status", "planned"))
        for name, field in TASK_COLUMNS.items():
            setattr(task, field, row[name])
        task.execution_order = order
        db.add(task)
        task_map[row["task_id"]] = task
    db.flush()
    for row in rows:
        for target in row["dependencies"]:
            db.add(TaskDependency(plan_id=plan.id, task_id=task_map[row["task_id"]].id, depends_on_task_id=task_map[target].id))
    db.flush()


def _ordered(rows, order):
    keys = {value: index for index, value in enumerate(order)}
    return sorted(rows, key=lambda item: (keys.get(item["task_id"], len(keys)), item["task_id"]))


def _design_signatures(architecture):
    return {f"{group}/{key}": fingerprint(item.model_dump(mode="json"))
            for group, items in design_elements(architecture).items() for key, item in items}


def generate_plan(db, project_id, request, architecture_id=None, analysis_id=None, mode="programmer", *, base=None):
    if base is None:
        db.rollback()
    project = lock_project(db, project_id)
    if project.intake_revision is None:
        raise HTTPException(409, "Use the existing planning workflow for projects without managed intake.")
    specification, design = approved_planning_design(db, project, specification_id=analysis_id)
    if design is None or (architecture_id is not None and design.id != architecture_id):
        raise HTTPException(409, "Planning requires the current approved architecture. Reload the project design.")
    previous = latest_reviewed_plan(db, project_id)
    if base and (previous is None or previous.id != base.id):
        raise HTTPException(409, "The plan version changed. Reload the latest version.")
    if previous and previous.status == "in_review" and source_current(previous, design):
        if base:
            raise HTTPException(409, "Resolve the plan currently in review before creating a revision.")
        return previous
    if previous and source_current(previous, design) and not base:
        return previous

    architecture = ArchitectureDocument.model_validate(design.architecture_content)
    analysis = specification.analysis_result
    rows, milestones = build_work(architecture, analysis)
    signatures = _design_signatures(architecture)
    old_rows = _task_rows(db, previous) if previous else []
    old = {item["task_id"]: item for item in old_rows}
    new_codes = {row["task_id"] for row in rows}
    former_signatures = previous.review.document["element_signatures"] if previous else {}
    requirement_signatures = (analysis.get("engineering") or {}).get("signatures", {})
    source = planning_receipt(design)
    requirement_records = {item["code"]: item["id"] for item in (analysis.get("engineering") or {}).get("traceability", [])}
    for row in rows:
        code = row["task_id"]
        refs = row["architecture_refs"]
        signature_material = [signatures.get(f"{group}/{value}") for group, ids in sorted(refs.items()) for value in ids]
        row["source_signature"] = fingerprint([signature_material, row["dependencies"],
                                              {key: requirement_signatures.get(key) for key in row["requirement_codes"]}])
        row["primary_requirement_id"] = next((requirement_records[key] for key in row["requirement_codes"]
                                               if key in requirement_records), None)
        row["objective_ids"] = sorted({objective for key in row["requirement_codes"]
                                      for objective in source["traceability"].get(key, {}).get("objectives", [])})
        row["related_tasks"] = []
        earlier = old.get(code)
        if not earlier:
            continue
        if earlier["estimated_effort"]["origin"] == "user":
            row["estimated_effort"] = earlier["estimated_effort"]
        if earlier.get("priority_origin") == "user":
            row.update(priority=earlier["priority"], priority_reason=earlier["priority_reason"], priority_origin="user")
        if not base and row["source_signature"] != earlier["source_signature"]:
            row["estimate_needs_review"] = earlier["estimated_effort"]["origin"] == "user"
        if base:
            for field in ("name", "description", "acceptance_criteria", "definition_of_done", "dependencies"):
                row[field] = earlier[field]
        lineage = earlier.get("prior_execution")
        if earlier["task_status"] != "planned" or db.get(WorkforceActiveAssignment, earlier["task_record_id"]):
            lineage = {"task_record_id": earlier["task_record_id"], "plan_id": previous.public_id,
                       "status": earlier["task_status"]}
        if lineage:
            row["prior_execution"] = lineage
            if earlier["task_status"] == "completed" and row["source_signature"] == earlier["source_signature"]:
                row["task_status"] = "completed"
    by_requirement = {}
    for row in rows:
        for code in row["requirement_codes"]:
            by_requirement.setdefault(code, set()).add(row["task_id"])
    for row in rows:
        row["related_tasks"] = sorted({item for code in row["requirement_codes"] for item in by_requirement[code]} - {row["task_id"]})
    prior_doc = previous.review.document if previous else {}
    if base:
        milestones = deepcopy(prior_doc["milestones"])
    retired = sorted(set(old) - new_codes)
    impact = _impact(old_rows, rows, retired, sorted(key for key in set(signatures) | set(former_signatures)
                     if signatures.get(key) != former_signatures.get(key))) if previous else {}
    revision = (db.query(func.max(ImplementationPlan.revision)).filter_by(project_id=project_id).scalar() or 0) + 1
    document = {
        "source_fingerprint": fingerprint(source), "element_signatures": signatures,
        "title": prior_doc.get("title") or f"{project.name} implementation plan",
        "scheduling_assumptions": prior_doc.get("scheduling_assumptions") or PLAN_ASSUMPTIONS,
        "milestones": milestones, "task_details": {row["task_id"]: _record_details(row) for row in rows},
        "previous_plan_id": previous.public_id if previous else None, "change_impact": impact,
    }
    validation, order, _ = analyze_plan(rows, milestones, architecture, analysis["requirements"])
    if any(issue["code"] == "task_dependency" for issue in validation["findings"]):
        # Generated tasks remain editable. An approved source cannot create a valid plan
        # if its task-level ordering is internally inconsistent.
        raise HTTPException(409, {"message": "Resolve conflicting dependencies across the approved architecture and SRS.",
                                  "blockers": [item["message"] for item in validation["findings"] if item["code"] == "task_dependency"]})
    counts = {level: sum(row["complexity"] == level for row in rows) for level in ("low", "medium", "high")}
    plan = ImplementationPlan(public_id=str(uuid4()), project_id=project_id, analysis_id=specification.id, revision=revision,
                              status="draft", project_mode=mode, complexity={"level": max(counts, key=counts.get), "task_counts": counts},
                              notice="This plan requires human review before resource allocation.")
    plan.architecture_link = ImplementationPlanArchitecture(architecture_id=design.id)
    plan.review = ImplementationPlanReview(document=document, edit_revision=1)
    db.add(plan)
    db.flush()
    rows = _ordered(rows, order)
    _write_graph(db, plan, rows)
    for row in rows:
        task = next(item for item in plan.tasks if item.task_code == row["task_id"])
        role = row["human_role"]
        decision = AllocationDecision(
            task_id=task.id, resource_type="human", selected_resource=role,
            allocation_reason=f"Suggested {role} role from the approved architecture artifact. Human allocation review is required.",
            capability_evidence={"required_capabilities": row["required_skills"], "basis": "Architecture task category"},
            human_approval_required=True, approval_status="pending",
        )
        db.add(decision)
        db.flush()
        db.add(AllocationHistory(task_id=task.id, decision_id=decision.id,
            new_resource_type="human", new_resource=role, decision_action="recommended",
            reason="Role recommendation derived from approved architecture; no person was assigned.",
            approval_status="pending"))
    planning_event(db, plan, request, "revised" if previous else "generated")
    return plan


def analyze_saved_plan(db, plan, current_design):
    rows = _task_rows(db, plan)
    document = plan.review.document
    architecture = ArchitectureDocument.model_validate(plan.architecture_link.architecture.architecture_content)
    analysis = plan.analysis.analysis_result
    validation, _, critical = analyze_plan(rows, document["milestones"], architecture, analysis["requirements"])
    if not source_current(plan, current_design):
        validation["ready"] = False
        validation["findings"].insert(0, {"severity": "BLOCKER", "code": "stale_architecture",
                                        "message": "Approve the current architecture and generate a new plan version."})
    packages = {}
    for row in rows:
        package = packages.setdefault(row["package_id"], {"id": row["package_id"], "name": row["package_name"],
            "milestone_id": row["milestone_id"], "task_ids": [], "architecture_refs": {}})
        package["task_ids"].append(row["task_id"])
        for group, ids in row["architecture_refs"].items():
            package["architecture_refs"][group] = sorted(set(package["architecture_refs"].get(group, [])) | set(ids))
    milestones = []
    for milestone in document["milestones"].values():
        related = [row for row in rows if row["milestone_id"] == milestone["id"]]
        effort = {key: sum(row["estimated_effort"][key] for row in related) for key in ("minimum_hours", "maximum_hours")}
        milestones.append({**milestone, "task_ids": [row["task_id"] for row in related], "effort": effort,
                           "status": "completed" if related and all(row["task_status"] == "completed" for row in related) else "planned"})
    dependencies = []
    for item in architecture.integrations:
        dependencies.append({"id": item.id, "name": item.external_system, "type": "external_service",
            "source": item.evidence_reference or "Approved architecture", "impact": item.failure_behavior,
            "confirmation_status": "confirmed" if item.status == "confirmed" else "inferred",
            "task_ids": [row["task_id"] for row in rows if item.id in row["architecture_refs"].get("integrations", [])]})
    for service in architecture.runtime_services:
        dependencies.append({"id": service.id, "name": service.name, "type": "infrastructure",
            "source": "Approved architecture runtime service", "impact": service.failure_behavior,
            "confirmation_status": "confirmed", "task_ids": [row["task_id"] for row in rows
                if service.id in row["architecture_refs"].get("runtime_services", [])]})
        for target in service.dependencies:
            dependencies.append({"id": f"{service.id}->{target}", "name": target, "type": "infrastructure",
                "source": f"Runtime dependency of {service.name}", "impact": service.failure_behavior,
                "confirmation_status": "confirmed", "task_ids": [row["task_id"] for row in rows
                    if service.id in row["architecture_refs"].get("runtime_services", [])]})
    database = architecture.database.selection
    if database:
        dependencies.append({"id": f"database/{database}", "name": database, "type": "database",
            "source": architecture.database.justification or "Approved architecture", "impact": "Application persistence depends on database availability.",
            "confirmation_status": "confirmed", "task_ids": [row["task_id"] for row in rows
                if row["category"] == "database"]})
    if architecture.security.api_auth_scheme:
        dependencies.append({"id": f"auth/{architecture.security.api_auth_scheme}", "name": architecture.security.api_auth_scheme,
            "type": "authentication", "source": "Approved architecture API security scheme",
            "impact": "Protected API access depends on identity and session services.",
            "confirmation_status": "confirmed", "task_ids": [row["task_id"] for row in rows
                if row["category"] == "security"]})
    for control in architecture.operational_controls:
        if control.responsibility:
            dependencies.append({"id": f"owner/{control.id}", "name": control.responsibility,
                "type": "organizational", "source": f"Operational control {control.id}",
                "impact": control.description, "confirmation_status": "confirmed",
                "task_ids": [row["task_id"] for row in rows
                    if control.id in row["architecture_refs"].get("operational_controls", [])]})
    return {
        "title": document["title"], "edit_revision": plan.review.edit_revision,
        "review_note": plan.review.review_note, "reviewer_id": plan.review.reviewer_id,
        "reviewed_at": plan.review.reviewed_at.isoformat() if plan.review.reviewed_at else None,
        "source_current": source_current(plan, current_design), "validation": validation,
        "scheduling_assumptions": document["scheduling_assumptions"], "work_packages": list(packages.values()),
        "milestones": milestones, "critical_path": critical, "risks": _risk_register(architecture, analysis, rows, critical),
        "dependencies": list({item["id"]: item for item in dependencies}.values()),
        "previous_plan_id": document["previous_plan_id"], "change_impact": document["change_impact"],
    }


def edit_plan(db, plan, payload):
    document = deepcopy(plan.review.document)
    tasks = _task_rows(db, plan)
    by_code = {row["task_id"]: row for row in tasks}
    for code, changes in payload.tasks.items():
        if code not in by_code:
            raise HTTPException(404, f"Task {code} was not found in this version.")
        row = by_code[code]
        if row["task_status"] == "completed" or db.get(WorkforceActiveAssignment, row["task_record_id"]):
            raise HTTPException(409, f"Task {code} has execution history and cannot be edited.")
        fields = changes.model_dump(exclude_none=True)
        if "title" in fields:
            fields["name"] = fields.pop("title")
        if "acceptance_criteria" in fields:
            fields["acceptance_criteria"] = [{"description": item, "basis": "human planning revision"}
                                             for item in fields["acceptance_criteria"] if item]
        if "effort" in fields:
            fields["estimated_effort"] = {**fields.pop("effort"), "origin": "user"}
            fields["estimate_needs_review"] = False
        if "priority" in fields:
            fields.update(priority_origin="user", priority_reason="Explicit priority set by the plan editor.")
        row.update(fields)
    for code, changes in payload.milestones.items():
        if code not in document["milestones"]:
            raise HTTPException(404, f"Milestone {code} was not found in this version.")
        document["milestones"][code].update(changes.model_dump(exclude_none=True))
    for name in ("title", "scheduling_assumptions"):
        if getattr(payload, name) is not None:
            document[name] = getattr(payload, name)
    architecture = ArchitectureDocument.model_validate(plan.architecture_link.architecture.architecture_content)
    validation, order, _ = analyze_plan(tasks, document["milestones"], architecture, plan.analysis.analysis_result["requirements"])
    blockers = [issue["message"] for issue in validation["findings"]
                if issue["code"] in {"task_dependency", "milestone_dependency", "duplicate_task"}]
    if blockers:
        raise HTTPException(409, {"message": "Fix planning relationships before saving.", "blockers": blockers})
    document["task_details"] = {row["task_id"]: _record_details(row) for row in tasks}
    plan.review.document = document
    if payload.tasks:
        _write_graph(db, plan, _ordered(tasks, order), existing={task.task_code: task for task in plan.tasks})
    plan.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
