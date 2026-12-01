"""Evidence, validation and traceability for the existing requirements and SRS workflow."""
import hashlib
import json
import re

from fastapi import HTTPException
from sqlalchemy import update

from app.intelligence.intake import CLOUD_DEPLOYMENT, CLOUD_ONLY, OFFLINE, OUT_OF_SCOPE_PREFIX, confirmed_context
from app.intelligence.requirement_analyzer import requirement_analyzer
from app.models import ArchitectureDesign, AuditEvent, Clarification, Project, ProjectAnalysis, Requirement
from app.models.requirement_dependency import RequirementDependency
from app.schemas.llm import (
    AnalyzedRequirement, BusinessRule, ClarificationEvidence, DataEntity, ProjectOverview, ProjectReadiness,
    ProjectScope, ProjectSpecification, RequirementDependencyItem, ScopeItem, TechnicalSpecification,
    TechnologyPreferences, UnifiedAnalysis, UserRole,
)
from app.services.business_reports import approved_report, requirements_report_context
from app.services.clarification_resolution import OPEN_CLARIFICATION_STATUSES, equivalent, mentions_scope, text_key
from app.services.intake import confirmed_intake

AUTHORITATIVE = {"user_text", "llm_explicit", "confirmed_after_clarification"}
EDIT_ACTION = "requirement.revised"
NFR_TOPICS = {
    "performance": r"latency|throughput|response time|performance|\bfast\b",
    "security": r"encrypt|authentication|authori[sz]ation|secure|security|single sign.on|\bsso\b",
    "reliability": r"recover|backup|reliab",
    "availability": r"uptime|available|availability",
    "scalability": r"concurrent|scalab|peak load",
    "maintainability": r"maintainab|maintenance",
    "accessibility": r"accessib|wcag",
    "usability": r"usab|ease of use",
    "retention": r"retain|retention",
    "compliance": r"complian|regulation|audit standard",
    "observability": r"observab|monitor|logg|metrics|trace",
}
RULE_PATTERN = re.compile(r"\b(?:only|must not|shall not|may not|must never|except|requires approval)\b", re.I)
ROLE_ACTION = re.compile(r"^(?:only\s+)?(.{2,70}?)\s+(?:can|may|must|shall|cannot|can't)\b", re.I)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def lock_project(db, project_id):
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(Project).where(Project.id == project_id).values(updated_at=Project.updated_at))
    return db.query(Project).filter_by(id=project_id).populate_existing().with_for_update().one()


def require_human(request, *, subject="Specification decisions"):
    principal = getattr(request.state, "orbit_principal", None) or {}
    if any(str(principal.get(key)).strip().casefold() in {"agent", "system", "automation", "service"}
           for key in ("actor_type", "type")):
        raise HTTPException(403, f"{subject} require a human reviewer.")
    return str(principal.get("actor_id") or "local user")[:160]


def source_for(db, project):
    intake = confirmed_intake(db, project, required=False)
    if project.intake_revision is not None and intake is None:
        raise HTTPException(409, "Confirm the intake before generating requirements.")
    if intake is None:
        return None, None
    report = approved_report(db, project.id, intake.version)
    if report is None:
        raise HTTPException(409, "Approve an Intelligence Report for the current confirmed intake before generating requirements.")
    return intake, report


def source_versions(intake, report):
    return {"intake_version": intake.version, "intelligence_report_version": report.version} if report else {}


def check_source(db, project, analysis):
    intake, report = source_for(db, project)
    if report and any(analysis.analysis_result.get(key) != value for key, value in source_versions(intake, report).items()):
        raise HTTPException(409, "The specification source versions are outdated. Reassess requirements and generate a new SRS.")
    return intake, report


def active_requirements(db, project_id):
    return db.query(Requirement).filter(Requirement.project_id == project_id, Requirement.status != "superseded").order_by(Requirement.id).all()


def project_dependencies(db, project_id):
    return db.query(RequirementDependency).join(
        Requirement, Requirement.id == RequirementDependency.requirement_id,
    ).filter(Requirement.project_id == project_id).order_by(RequirementDependency.id).all()


def dependency_path(source, destination, graph):
    pending = [(source, [source])]
    visited = set()
    while pending:
        node, path = pending.pop()
        if node == destination:
            return path
        if node not in visited:
            visited.add(node)
            pending.extend((target, path + [target]) for target in graph.get(node, []))
    return []


def duplicate_requirement(left, right):
    """Preserve role, action and polarity when checking near matches."""
    if text_key(left) == text_key(right):
        return bool(text_key(left))
    left_actor, right_actor = ROLE_ACTION.match(left.strip()), ROLE_ACTION.match(right.strip())
    if left_actor and right_actor:
        normalize_actor = lambda actor: re.sub(r"^(?:a|an|the) ", "", text_key(actor)).rstrip("s")
        if normalize_actor(left_actor[1]) != normalize_actor(right_actor[1]):
            return False
    return equivalent(left, right)


def requirement_data(row):
    return {"code": row.requirement_code, "title": row.title, "description": row.description,
            "category": row.category, "kind": row.requirement_kind, "priority": row.priority,
            "origin": row.origin, "source_text": row.source_text, "note": row.confirmation_note,
            "criteria": row.acceptance_criteria or []}


def requirement_edits(db, project_id):
    rows = db.query(AuditEvent).filter_by(project_id=project_id, action=EDIT_ACTION).order_by(AuditEvent.id).all()
    grouped = {}
    for row in rows:
        grouped.setdefault(row.entity_id, []).append(row)
    return grouped


def revision(row, edits):
    return fingerprint([requirement_data(row), edits[-1].id if edits else None])


def catalog_for(intake, report):
    catalog = []
    if report:
        for field, kind in (("objectives", "objective"), ("stakeholders", "stakeholder"),
                            ("users", "role"), ("processes", "process"), ("scope", "scope")):
            for item in report.business.get(field, []):
                if item.origin in {"confirmed_intake", "user_evidence"}:
                    catalog.append({"id": f"{kind}-{fingerprint(item.text)[:12]}", "kind": kind,
                                    "text": item.text, "reference": item.reference})
        baseline = confirmed_context(intake)["fields"]
        for field in ("features", "security", "compliance", "operations", "processes", "scope"):
            for value in baseline.get(field, []):
                kind = "source"
                if RULE_PATTERN.search(value) and not value.startswith(OUT_OF_SCOPE_PREFIX):
                    kind = "business_rule"
                catalog.append({"id": f"{kind}-{fingerprint([field, value])[:12]}", "kind": kind,
                                "text": value, "reference": f"Intake v{intake.version} / {field}"})
        for item in report.business.get("processes", []):
            if item.origin == "user_evidence" and RULE_PATTERN.search(item.text):
                catalog.append({"id": f"business_rule-{fingerprint(item.text)[:12]}", "kind": "business_rule",
                                "text": item.text, "reference": item.reference})
    unique = {}
    for item in catalog:
        unique[item["id"]] = item
    return list(unique.values())


def trace_for(row, edits, catalog):
    refs = edits[-1].metadata_json.get("links", []) if edits else []
    inferred_links = []
    description = text_key(row.description)
    for item in catalog:
        key = text_key(item["text"])
        if key and ((item["kind"] == "role" and re.search(rf"\b{re.escape(key)}\b", description))
                    or (item["kind"] in {"source", "business_rule", "scope"} and duplicate_requirement(row.description, item["text"]))):
            inferred_links.append(item["id"])
    links = list(dict.fromkeys(refs + inferred_links))
    permitted = {item["id"] for item in catalog}
    return {
        "id": row.id, "code": row.requirement_code, "revision": revision(row, edits), "version": len(edits) + 1,
        "source_text": row.source_text, "origin": row.origin,
        "references": [item for item in catalog if item["id"] in links],
        "linked_ids": [value for value in links if value in permitted],
        "constraints": [item["text"] for item in catalog if item["id"] in links and item["kind"] == "scope"],
        "priority_rationale": priority_reason(row, catalog, links),
        "history": [{"version": index + 2, "date": edit.occurred_at, "actor": edit.actor_id,
                     "changes": edit.changes} for index, edit in enumerate(edits[-20:], start=max(0, len(edits)-20))],
    }


def priority_reason(row, catalog, links):
    if row.origin in {"user_text", "confirmed_after_clarification"}:
        basis = "Current priority is recorded on the requirement and survives regeneration."
    else:
        basis = "Current priority came from the recorded analysis and is editable."
    if row.category in {"security", "business"}:
        basis += " Review mandatory controls and policy impact first."
    if any(item["id"] in links and item["kind"] in {"objective", "stakeholder"} for item in catalog):
        basis += " Consider the linked business objective and stakeholder importance."
    return basis


def conflict_pairs(rows):
    pattern = re.compile(r"^(only\s+|all\s+)?(.{2,70}?)\s+(can|may|must|shall|cannot|\w+ not)\s+(.+)$", re.I)
    facts = []
    for row in rows:
        if match := pattern.match(row.description.strip().rstrip(".")):
            quantifier, actor, modal, action = match.groups()
            facts.append((row, (quantifier or "").strip().lower(), text_key(actor),
                          "not" in modal.lower(), text_key(action)))
    for index, (left, qa, aa, na, va) in enumerate(facts):
        for right, qb, ab, nb, vb in facts[index + 1:]:
            if va == vb and ((aa == ab and na != nb) or (
                not na and not nb and aa != ab and {qa, qb} == {"only", "all"}
            )):
                yield left, right
    retention = {}
    for row in rows:
        match = re.search(r"\bretain\s+(.+?)\s+for\s+(\d+\s+(?:days?|months?|years?))\b", row.description, re.I)
        if match:
            key, period = text_key(match[1]), text_key(match[2])
            for old, prior in retention.get(key, []):
                if period != prior:
                    yield old, row
            retention.setdefault(key, []).append((row, period))
    offline = [row for row in rows if OFFLINE.search(row.description)]
    cloud = [row for row in rows if CLOUD_DEPLOYMENT.search(row.description) or (
        re.search(r"\b(?:must|shall|required)\b", row.description, re.I)
        and not re.search(r"\b(?:not|without|never)\b", row.description, re.I)
        and any(re.search(rf"\b{re.escape(service)}\b", row.description, re.I) for service in CLOUD_ONLY)
    )]
    for left in offline:
        for right in cloud:
            if left.id != right.id:
                yield left, right


def constraint_conflicts(rows, intake):
    if intake is None:
        return []
    fields = confirmed_context(intake)["fields"]
    offline = any(OFFLINE.search(value) for value in fields.get("deployment", []))
    restrictions = {re.sub(r"^(?:do not use |must not use |no |avoid )", "", value, flags=re.I).strip()
                    for value in fields.get("technology_restrictions", [])}
    blocked = []
    for row in rows:
        positive = re.search(r"\b(?:must|shall|required)\b", row.description, re.I) and not re.search(
            r"\b(?:not|without|never)\b", row.description, re.I,
        )
        if positive:
            for technology in restrictions | (set(CLOUD_ONLY) if offline else set()):
                if technology and re.search(rf"(?<!\w){re.escape(technology)}(?!\w)", row.description, re.I):
                    blocked.append(f"{row.requirement_code} conflicts with an approved constraint for {technology}.")
        if offline and CLOUD_DEPLOYMENT.search(row.description):
            blocked.append(f"{row.requirement_code} conflicts with the approved offline deployment constraint.")
    return blocked


def diagnostics(rows, edges, questions, catalog, traces):
    blockers, warnings, conflicts, missing_links = [], [], [], []
    by_id = {row.id: row for row in rows}
    graph = {}
    for edge in edges:
        if edge.requirement_id not in by_id:
            continue
        if edge.depends_on_requirement_id not in by_id:
            code = by_id[edge.requirement_id].requirement_code
            missing_links.append({"requirement": code, "edge_id": edge.id})
            blockers.append(f"{code} depends on an inactive requirement.")
        else:
            graph.setdefault(edge.requirement_id, []).append(edge.depends_on_requirement_id)
    for source, targets in graph.items():
        if any(dependency_path(target, source, graph) for target in targets):
            blockers.append(f"{by_id[source].requirement_code} participates in a dependency cycle.")
    for left, right in conflict_pairs(rows):
        codes = sorted([left.requirement_code, right.requirement_code])
        message = f"Resolve the conflict between {codes[0]} and {codes[1]}."
        if message not in blockers:
            conflicts.append({"codes": codes, "message": message})
            blockers.append(message)
    if not any(row.requirement_kind == "FR" for row in rows):
        blockers.append("Record at least one functional requirement.")
    if not any(row.requirement_kind == "NFR" for row in rows):
        warnings.append("Review non-functional coverage.")
    duplicate_candidates = []
    for index, left in enumerate(rows):
        for right in rows[index + 1:]:
            if left.requirement_kind == right.requirement_kind and duplicate_requirement(left.description, right.description):
                duplicate_candidates.append({"left_id": left.id, "right_id": right.id,
                                             "codes": [left.requirement_code, right.requirement_code]})
    if duplicate_candidates:
        warnings.append("Review duplicate requirement candidates.")
    for row in rows:
        if row.origin not in AUTHORITATIVE:
            blockers.append(f"{row.requirement_code} needs confirmed provenance.")
        if row.requirement_kind == "FR" and row.priority != "low":
            if not row.acceptance_criteria:
                blockers.append(f"{row.requirement_code} needs an observable acceptance criterion.")
            for criterion in row.acceptance_criteria or []:
                if feedback := requirement_analyzer.criterion_feedback(criterion.get("description", "")):
                    blockers.append(f"{row.requirement_code}: {feedback}")
        if row.requirement_kind == "NFR" and re.search(r"latency|throughput|response time|\bfast\b|uptime", row.description, re.I):
            if not re.search(r"\d+\s*(?:ms|milliseconds?|s\b|seconds?|requests?|%)", row.description, re.I):
                warnings.append(f"{row.requirement_code} has an unspecified measurement target.")
    for question in questions:
        if question.status in OPEN_CLARIFICATION_STATUSES and question.category != "engineering_conflict":
            message = f"Clarification #{question.id}: {question.question}"
            if question.category in {"engineering_dependency", "optional", "engineering_optional"}:
                warnings.append(message)
            else:
                blockers.append(message)
        elif question.status == "deferred":
            warnings.append(f"Deferred clarification #{question.id}: {question.question}")
    covered = {ref["id"] for trace in traces for ref in trace["references"]}
    for item in catalog:
        if item["kind"] == "objective" and item["id"] not in covered:
            warnings.append(f"Confirm requirement coverage for objective “{item['text']}”.")
    return {"status": "BLOCKED" if blockers else "READY_WITH_WARNINGS" if warnings else "READY",
            "blockers": list(dict.fromkeys(blockers)), "warnings": warnings, "conflicts": conflicts,
            "missing_dependencies": missing_links, "duplicate_candidates": duplicate_candidates}


def declared_dependencies(rows, catalog):
    by_label = {}
    for row in rows:
        for label in {row.title, row.description, row.requirement_code}:
            by_label.setdefault(text_key(label), set()).add(row.id)
    by_id = {row.id: row for row in rows}
    evidence = [(row.description, row.id) for row in rows]
    evidence.extend((item["text"], None) for item in catalog if item["kind"] in {"process", "scope"})
    found = {}
    for text, row_id in evidence:
        left, marker, right = text.casefold().partition(" depends on ")
        source = by_label.get(text_key(left), set())
        if not marker or not right.strip() or (row_id is None and len(source) != 1):
            continue
        target = by_label.get(text_key(right), set())
        requirement_id = row_id if row_id is not None else next(iter(source))
        target_id = next(iter(target)) if len(target) == 1 else None
        key = (requirement_id, text_key(right))
        found[key] = (by_id[requirement_id], target_id, right.strip().rstrip("."))
    return list(found.values())


def workspace_state(db, project, intake=None, report=None, *, history=True):
    rows = active_requirements(db, project.id)
    edges = project_dependencies(db, project.id)
    questions = db.query(Clarification).filter_by(project_id=project.id).order_by(Clarification.id).all()
    edits = requirement_edits(db, project.id)
    catalog = catalog_for(intake, report)
    traces = [trace_for(row, edits.get(str(row.id), []), catalog) for row in rows]
    by_id = {row.id: row.requirement_code for row in db.query(Requirement).filter_by(project_id=project.id)}
    links = [{"id": edge.id, "source": by_id.get(edge.requirement_id), "target": by_id.get(edge.depends_on_requirement_id)}
             for edge in edges if edge.requirement_id in {row.id for row in rows}]
    validation = diagnostics(rows, edges, questions, catalog, traces)
    for message in constraint_conflicts(rows, intake):
        validation["blockers"].append(message)
        validation["conflicts"].append({"codes": [message.split()[0]], "message": message})
        validation["status"] = "BLOCKED"
    excluded = [re.sub(r"^Out of scope(?:\s*—|: )\s*", "", item["text"], flags=re.I) for item in catalog
                if item["kind"] == "scope" and re.match(r"^Out of scope(?:\s*—|: )", item["text"], re.I)]
    for row in rows:
        if mentions_scope(row.description, excluded) and not re.search(r"\b(?:not|without|never)\b", row.description, re.I):
            message = f"{row.requirement_code} conflicts with an approved scope exclusion."
            validation["conflicts"].append({"codes": [row.requirement_code], "message": message})
            validation["blockers"].append(message)
            validation["status"] = "BLOCKED"
    declared_graph = {}
    for edge in edges:
        declared_graph.setdefault(edge.requirement_id, []).append(edge.depends_on_requirement_id)
    for requirement, target, name in declared_dependencies(rows, catalog):
        if target is None:
            validation["missing_dependencies"].append({"requirement": requirement.requirement_code, "prerequisite": name})
            validation["blockers"].append(f"Identify the approved prerequisite for {requirement.requirement_code}: {name}.")
            validation["status"] = "BLOCKED"
        elif dependency_path(target, requirement.id, declared_graph):
            validation["blockers"].append(f"The declared prerequisite for {requirement.requirement_code} would create a dependency cycle.")
            validation["status"] = "BLOCKED"
    if report:
        validation["warnings"].extend(f"Review assumption: {item.text}" for item in report.assumptions)
        validation["warnings"].extend(f"Intelligence report gap: {item.text}" for item in report.missing_information[:15])
        if validation["status"] == "READY" and validation["warnings"]:
            validation["status"] = "READY_WITH_WARNINGS"
    assumptions = [item.text for item in report.assumptions] if report else []
    constraints = [item.text for item in report.constraints] if report else []
    for trace in traces:
        trace["assumptions"] = assumptions
        trace["constraints"] = list(dict.fromkeys(trace["constraints"] + constraints))
        trace["dependencies"] = [item["target"] for item in links if item["source"] == trace["code"]]
        dependents = [item["source"] for item in links if item["target"] == trace["code"]]
        if dependents:
            trace["priority_rationale"] += f" Delivery of {', '.join(dependents)} depends on it."
        if intake and intake.complexity in {"complex", "enterprise-level"}:
            trace["priority_rationale"] += " Estimate implementation complexity before scheduling."
        if not history:
            trace.pop("history", None)
    signatures = {row.requirement_code: fingerprint([requirement_data(row), trace["linked_ids"], trace["dependencies"]])
                  for row, trace in zip(rows, traces)}
    digest = fingerprint([signatures, links, [(item.id, item.status, item.answer) for item in questions
                                               if item.category != "engineering_conflict"]])
    return {
        **source_versions(intake, report), "project_id": project.id, "catalog": catalog, "traceability": traces,
        "dependencies": links, "validation": validation, "digest": digest, "signatures": signatures,
        "assumptions": assumptions, "constraints": constraints,
        "approved_context": requirements_report_context(report),
    }


def source_is_current(db, project, analysis, *, check_content=True):
    if project.intake_revision is None:
        return True
    try:
        intake, report = check_source(db, project, analysis)
    except HTTPException as exc:
        if exc.status_code == 409:
            return False
        raise
    if not check_content:
        return True
    saved = analysis.analysis_result.get("engineering", {})
    return saved.get("digest") == workspace_state(db, project, intake, report, history=False)["digest"]


def check_specification(db, project, analysis):
    intake, report = check_source(db, project, analysis)
    state = workspace_state(db, project, intake, report, history=False)
    if analysis.analysis_result.get("engineering", {}).get("digest") != state["digest"]:
        raise HTTPException(409, "Requirements or clarifications changed. Generate a new SRS before review.")
    return state


def version_impact(old, current):
    if not old:
        return {"source_changed": False, "added": [], "changed": [], "removed": [], "review_criteria_for": []}
    previous = old.get("signatures", {})
    active = current["signatures"]
    changed = sorted(code for code in previous.keys() & active.keys() if previous[code] != active[code])
    source_changed = any(old.get(key) != current.get(key) for key in ("intake_version", "intelligence_report_version"))
    return {
        "source_changed": source_changed, "added": sorted(active.keys() - previous.keys()),
        "changed": changed, "removed": sorted(previous.keys() - active.keys()),
        "review_criteria_for": sorted(active) if source_changed else changed,
    }


def seed_approved_requirements(db, project, intake, report):
    from app.services.persistence import create_user_requirement

    fields = confirmed_context(intake)["fields"]
    eligible_scope = [finding.text for finding in report.business.get("scope", [])
                      if finding.origin == "user_evidence" and ROLE_ACTION.match(finding.text)]
    fields["features"] = [*fields.get("features", []), *eligible_scope]
    existing = db.query(Requirement).filter_by(project_id=project.id).all()
    retained = []
    for field, category, kind, priority in (
        ("features", "functional", "FR", "medium"), ("security", "security", "NFR", "high"),
        ("compliance", "non_functional", "NFR", "high"), ("operations", "non_functional", "NFR", "medium"),
        ("integrations", "technical", "API", "medium"),
    ):
        for value in fields.get(field, []):
            if field == "operations" and not any(re.search(pattern, value, re.I) for pattern in NFR_TOPICS.values()):
                continue
            if value.startswith(OUT_OF_SCOPE_PREFIX) or re.match(r"^(?:none\b|tbd\b|n/a(?:$|\s))", value, re.I):
                continue
            retained.append(value)
            match = next((row for row in existing if duplicate_requirement(row.source_text or row.description, value)), None)
            is_quality_target = field == "features" and re.match(
                r"^(?:(?:the|system)\s+)*(?:response time|latency|throughput|uptime|availability|retention)\b", value, re.I,
            )
            if match:
                if (is_quality_target and match.status == "identified" and not match.acceptance_criteria
                        and (match.confirmation_note or "").startswith("Confirmed in intake version ")):
                    match.category, match.requirement_kind = "non_functional", "NFR"
                continue
            create_user_requirement(db, project.id, {
                "title": value[:255], "description": value, "source_text": value,
                "category": "non_functional" if is_quality_target else category, "priority": priority,
                "requirement_kind": "NFR" if is_quality_target else kind,
                "confirmation_note": f"Generated from approved requirements intake v{intake.version} / {field}.",
            }, commit=False, origin="confirmed_after_clarification")
    for row in existing:
        if (row.status == "identified" and not row.acceptance_criteria and row.description == row.source_text
                and (row.confirmation_note or "").startswith("Generated from approved requirements intake ")
                and not any(duplicate_requirement(row.description, value) for value in retained)):
            row.status = "superseded"
    db.flush()


def sync_engineering_questions(db, project, rows, catalog):
    categories = ("engineering_conflict", "engineering_dependency")
    existing = {(row.category, row.question): row for row in db.query(Clarification).filter(
        Clarification.project_id == project.id, Clarification.category.in_(categories),
    )}
    issues = {("engineering_conflict", f"Resolve the conflict between {a} and {b}."): min(left.id, right.id)
              for left, right in conflict_pairs(rows)
              for a, b in [sorted([left.requirement_code, right.requirement_code])]}
    for requirement, target, _ in declared_dependencies(rows, catalog):
        if target is None:
            prompt = f"Which approved requirement supplies the missing prerequisite for {requirement.requirement_code}?"
            issues["engineering_dependency", prompt] = requirement.id
    for (category, prompt), linked_id in issues.items():
        if (category, prompt) not in existing:
            db.add(Clarification(project_id=project.id, requirement_id=linked_id, question=prompt,
                                 category=category, status="unanswered"))
    for key, row in existing.items():
        if key not in issues and row.status in OPEN_CLARIFICATION_STATUSES:
            row.status = "closed"
        elif key in issues and row.status == "closed":
            row.status = "unanswered"
    db.flush()


def assemble_analysis(db, project, intake, report, state):
    fields = confirmed_context(intake)["fields"]
    def values(key):
        return [item.text for item in report.business.get(key, [])
                if item.origin in {"confirmed_intake", "user_evidence"}]
    by_code = {row.requirement_code: row for row in active_requirements(db, project.id)}
    requirements = [AnalyzedRequirement(
        requirement_id=code, title=row.title, description=row.description, category=row.category,
        priority=row.priority, origin=row.origin if row.origin in AUTHORITATIVE else "unknown",
        source_text=row.source_text, confirmation_note=row.confirmation_note,
        requirement_kind=row.requirement_kind, acceptance_criteria=row.acceptance_criteria or [],
        dependencies=[item["target"] for item in state["dependencies"] if item["source"] == code and item["target"]],
    ) for code, row in by_code.items()]
    def sourced(text):
        return {"description": text, "source_text": text, "origin": "confirmed_after_clarification"}
    def technical(key):
        return [sourced(text) for text in fields.get(key, [])]
    technologies = {}
    for text in fields.get("technology_preferences", []):
        key = requirement_analyzer.TECHNOLOGY_BUCKETS.get(text, "integrations")
        technologies.setdefault(key, []).append(sourced(text))
    dependencies = [RequirementDependencyItem(
        dependency_id=f"DEP-{edge['id']}", requirement_title=by_code[edge["source"]].title,
        depends_on_title=by_code[edge["target"]].title, origin="user_text",
    ) for edge in state["dependencies"] if edge["source"] in by_code and edge["target"] in by_code]
    rules = [BusinessRule(rule_id=item["id"], **sourced(item["text"])) for item in state["catalog"]
             if item["kind"] == "business_rule"]
    overview = ProjectOverview(
        project_name=project.name, problem_statement=next(iter(values("business_problem")), None),
        project_objective=next(iter(values("objectives")), None), business_objectives=values("objectives"),
        intended_users=values("users"), expected_outcomes=values("outcomes"),
    )
    scope = values("scope") or fields.get("features", [])
    issues = state["validation"]
    questions = db.query(Clarification).filter_by(project_id=project.id).order_by(Clarification.id).all()
    open_questions = [row.question for row in questions if row.status in OPEN_CLARIFICATION_STATUSES]
    spec = ProjectSpecification(
        project_overview=overview, business_domain=next(iter(fields.get("domain", [])), "Other"),
        project_category=next(iter(fields.get("project_type", [])), "Other software system"),
        scope=ProjectScope(
            in_scope=[ScopeItem(**sourced(text)) for text in scope if not text.startswith(OUT_OF_SCOPE_PREFIX)],
            out_of_scope=[ScopeItem(**sourced(text.removeprefix(OUT_OF_SCOPE_PREFIX)))
                          for text in scope if text.startswith(OUT_OF_SCOPE_PREFIX)],
        ),
        requirements=requirements, non_functional_requirements=[item for item in requirements if item.requirement_kind == "NFR"],
        user_roles=[UserRole(name=name, source_text=name, origin="confirmed_after_clarification") for name in values("users")],
        business_rules=rules, data_entities=[DataEntity(name=name, source_text=name, origin="confirmed_after_clarification")
                                              for name in fields.get("data_entities", [])],
        technical_specification=TechnicalSpecification(
            security_privacy=technical("security"), deployment=technical("deployment"),
            integrations=technical("integrations"), constraints=technical("technology_restrictions") + technical("compliance"),
        ),
        technology_preferences=TechnologyPreferences(**technologies),
        dependencies=dependencies, assumptions=state["assumptions"],
        open_questions=open_questions,
        clarification_answers=[ClarificationEvidence(clarification_id=row.id, question=row.question, answer=row.answer)
                               for row in questions if row.status == "answered" and row.answer],
        risks=[item.description for item in report.risks],
        missing_information=issues["warnings"], validation_status="draft",
    )
    return UnifiedAnalysis(
        project_id=project.id, project_type=project.project_type, objectives=overview.business_objectives,
        requirements=requirements, total_requirements=len(requirements), dependencies=dependencies,
        specification=spec, missing_information=issues["warnings"],
        clarification_questions=open_questions,
        external_integrations=fields.get("integrations", []), security_requirements=fields.get("security", []),
        readiness=ProjectReadiness(
            score=0 if issues["blockers"] else 100, status="needs_clarification" if issues["blockers"] else "ready_for_review",
            rationale=issues["blockers"] or issues["warnings"],
        ),
    )


def generate_managed_analysis(db, project_id, *, commit=True, note=None):
    from app.services.jobs import ensure_job_can_publish
    from app.services.persistence import add_dependency, persist_project_analysis

    project = lock_project(db, project_id)
    intake, report = source_for(db, project)
    seed_approved_requirements(db, project, intake, report)
    rows = active_requirements(db, project.id)
    catalog = catalog_for(intake, report)
    sync_engineering_questions(db, project, rows, catalog)
    for left, target, _ in declared_dependencies(rows, catalog):
        if target is not None:
            try:
                add_dependency(db, left.id, target, "depends_on", commit=False)
            except HTTPException as exc:
                if exc.status_code not in {409, 422}:
                    raise
    current = workspace_state(db, project, intake, report, history=False)
    previous = db.query(ProjectAnalysis).filter_by(project_id=project.id).order_by(
        ProjectAnalysis.analysis_version.desc(),
    ).with_for_update().first()
    old = previous.analysis_result.get("engineering", {}) if previous else {}
    versions = source_versions(intake, report)
    if (previous and previous.analysis_status in {"draft", "updated_draft", "submitted_for_review", "approved"}
            and note is None and old.get("digest") == current["digest"]
            and all(previous.analysis_result.get(key) == value for key, value in versions.items())):
        ensure_job_can_publish(db)
        if commit:
            db.commit()
        return previous
    current["impact"] = version_impact(old, current)
    analysis = assemble_analysis(db, project, intake, report, current)
    if note:
        analysis.review_notes = note
    ensure_job_can_publish(db)
    if previous and previous.analysis_status in {"draft", "updated_draft", "submitted_for_review"}:
        previous.analysis_status = "superseded"
    return persist_project_analysis(
        db, project, analysis, model_name="approved-evidence", model_provider="deterministic",
        supersedes_analysis_id=previous.id if previous else None,
        analysis_status="updated_draft" if note else "draft",
        analysis_metadata={**versions, "engineering": current}, commit=commit,
        original_input=json.dumps(confirmed_context(intake), ensure_ascii=False),
    )


def historical_links(db, project_id):
    specs, components = {}, {}
    for row in db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(ProjectAnalysis.analysis_version.desc()).limit(35):
        if isinstance(row.analysis_result, dict):
            for item in row.analysis_result.get("requirements", []):
                if isinstance(item, dict) and item.get("requirement_id"):
                    specs.setdefault(item["requirement_id"], []).append({"id": row.id, "version": row.analysis_version,
                                                                        "status": row.analysis_status})
    for row in db.query(ArchitectureDesign).filter_by(project_id=project_id).order_by(ArchitectureDesign.architecture_version.desc()).limit(20):
        content = row.architecture_content or {}
        system = content.get("system") or {}
        for item in system.get("components", []):
            for code in item.get("related_requirement_ids", []):
                components.setdefault(code, []).append({"id": row.id, "component": item.get("name"),
                                                         "version": row.architecture_version})
    return specs, components
