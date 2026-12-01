"""Evaluate confirmed intake evidence without generating new requirements."""
import hashlib
import re

from app.intelligence.intake import conflict_topics
from app.schemas.business_analysis import Dependency, Feasibility, Finding, Risk
from app.services.clarification_resolution import equivalent

BUSINESS_FIELDS = (
    "business_problem", "challenges", "objectives", "outcomes", "stakeholders",
    "users", "processes", "scope", "success_metrics",
)
DIMENSIONS = {
    "technical": ("technology_preferences", "technology_restrictions", "integrations",
                  "deployment", "data_entities", "security", "compliance"),
    "operational": ("operations", "stakeholders", "users", "processes"),
    "financial": ("budget", "deployment", "integrations", "technology_preferences", "operations"),
    "schedule": ("timeline", "features", "scope", "integrations", "stakeholders"),
}
RISK_DIMENSIONS = {
    "technical": {"technical", "integration", "security", "data", "compliance"},
    "operational": {"operational"}, "financial": {"financial"}, "schedule": {"schedule", "integration"},
}
CONSTRAINT_FIELDS = (
    "technology_preferences", "technology_restrictions", "deployment", "security",
    "compliance", "budget", "timeline", "operations",
)
CHECKS = {
    "technical": ("Validate the selected stack, data ownership, access controls and integration compatibility.",
                  "Record a compatibility check or prototype result."),
    "operational": ("Confirm operating ownership, adoption, training, support and maintenance.",
                    "Record adoption, support and maintenance owners and capacity."),
    "financial": ("Assess infrastructure, third-party services, licensing and operational costs against the budget.",
                  "Record cost estimates or quotes with their assumptions."),
    "schedule": ("Validate delivery scope, staffing, milestones and dependency lead times.",
                 "Record team capacity and a dependency-based delivery estimate."),
}


def overall_assessment(feasibility):
    statuses = {entry.status for entry in feasibility.values()}
    return next((status for status in ("AT_RISK", "INSUFFICIENT_INFORMATION", "FEASIBLE_WITH_CONDITIONS")
                 if status in statuses), "FEASIBLE")


def finding(text, origin, reference):
    return Finding(text=text, origin=origin, reference=reference)


def intake_evidence(fields, version):
    return {key: [finding(value, "confirmed_intake", f"Intake v{version} / {key}") for value in values]
            for key, values in fields.items()}


def stable_id(prefix, category, key):
    identity = f"{category}|{' '.join(key.casefold().split())}"
    return f"{prefix}-{hashlib.sha256(identity.encode()).hexdigest()[:12].upper()}"


def risk(category, key, description, evidence, mitigation, impact="medium", likelihood="medium", origin="system_recommendation"):
    levels = {"low": 1, "medium": 2, "high": 3}
    score = levels[likelihood] * levels[impact]
    return Risk(
        id=stable_id("RISK", category, key), category=category, description=description,
        likelihood=likelihood, impact=impact, severity="high" if score >= 6 else "medium" if score >= 3 else "low",
        rationale=f"Qualitative likelihood × impact ({likelihood} × {impact}). Validate in review.",
        evidence=evidence, mitigation=finding(mitigation, origin, f"{category} risk response"),
        related=list(dict.fromkeys(item.reference for item in evidence)),
    )


def dependency_kind(text, default):
    for kind, pattern in (
        ("approval", r"\b(approv\w*|sign(?:s|ed|ing)?[- ]?off|authorization board)\b"),
        ("authentication", r"\b(sso|oauth|oidc|saml|identity provider|authentication|directory service)\b"),
        ("external_api", r"\b(api|webhook)\b"),
        ("external_data", r"\b(external data|data feed|dataset|data export|data source)\b"),
        ("database", r"\b(sqlite|mysql|postgresql|mongodb|redis|database|data warehouse)\b"),
        ("infrastructure", r"\b(hosting|cloud|on-premises|server|kubernetes|infrastructure)\b"),
    ):
        if re.search(pattern, text, re.I):
            return kind
    return default


def build_dependencies(evidence, context, known_codes):
    dependencies = []
    def add(item, kind, confirmed):
        if any(dep.kind == kind and equivalent(dep.name, item.text) for dep in dependencies):
            return
        impact = ("Confirm availability, owner and lead time before using this dependency in delivery planning."
                  if confirmed else "Validate whether this dependency is needed. It may change delivery scope or sequencing.")
        dependencies.append(Dependency(id=stable_id("DEP", kind, item.text), name=item.text,
                                       kind=kind, evidence=item, impact=impact, confirmed=confirmed))

    for field, default in (("integrations", "third_party_service"), ("deployment", None),
                           ("stakeholders", "organization"), ("operations", "organization"),
                           ("security", None), ("data_entities", None), ("technology_preferences", None)):
        for item in evidence.get(field, []):
            kind = dependency_kind(item.text, default)
            if kind:
                # A role, operating expectation or data entity identifies a candidate dependency
                # unless the text itself explicitly describes a dependency.
                confirmed = field in {"integrations", "deployment", "technology_preferences", "security"} or (
                    field == "operations" and kind == "approval"
                )
                if not re.match(r"^(?:no |none\b|without |not required)", item.text, re.I):
                    add(item, kind, confirmed)
    for edge in context.dependencies:
        left, right = edge.get("requirement_code"), edge.get("depends_on_code")
        if left in known_codes and right in known_codes:
            label = f"{left} depends on {right}"
            add(finding(label, "user_evidence", f"Requirement dependency {edge['id']}"),
                "internal_requirement", True)
    return dependencies[:60]


def business_gaps(business):
    gaps = [finding(f"Confirm {key.replace('_', ' ')}.", "unknown", f"Business analysis / {key}")
            for key in BUSINESS_FIELDS if not business.get(key)]
    for item in business.get("success_metrics", []):
        parts = [part.strip() for part in item.text.split("|")]
        name = parts[0]
        for label, index in (("baseline", 1), ("target", 2)):
            if index >= len(parts) or parts[index].casefold() in {"", "unknown", "tbd", "n/a", "none"}:
                gaps.append(finding(f"Provide a {label} for {name}.", "unknown", item.reference))
    return gaps


def build_report(snapshot, source, context):
    evidence = intake_evidence(source["fields"], snapshot.version)
    name = next(iter(source["fields"].get("name", [])), context.project["name"])
    business = {key: list(evidence.get(key, [])) for key in BUSINESS_FIELDS}
    if not business["scope"]:
        business["scope"] = evidence.get("features", [])
    assumptions = evidence.get("assumptions", []) + [
        finding(value, "confirmed_intake", f"Intake v{snapshot.version} / deferred assumptions")
        for value in source["deferred_assumptions"]
    ]
    requirements = [item for group in (context.functional_requirements, context.non_functional_requirements,
                                          context.technical_requirements) for item in group
                    if item["status"] != "superseded" and item["origin"] in {"user_text", "confirmed_after_clarification"}]
    known_codes = {item["code"] for item in requirements}
    relevant = [finding(item["description"][:600], "user_evidence", f"Requirement {item['code']}")
                for item in requirements[:25]]
    relevant += [finding(item["description"][:600], "user_evidence", f"Project decision {item['id']}")
                 for item in context.decisions if item["approval_status"] == "approved"
                 and item["source"] == "user" and item["type"] not in {"intake_baseline", "project_intelligence_report"}][:15]

    dependencies = build_dependencies(evidence, context, known_codes)
    conflicts = list(conflict_topics(snapshot))
    risks = [risk("technical", key, prompt, [item for field in DIMENSIONS["technical"]
                  for item in evidence.get(field, [])], "Resolve the conflicting intake constraints before proceeding.",
                  impact="high", likelihood="high") for key, _, prompt, _ in conflicts]
    triggers = (
        ("integration", "integrations", "Integration access or readiness may delay delivery.", "Validate service access, ownership, terms and lead times."),
        ("security", "security", "Security requirements need implementation and verification evidence.", "Confirm controls, owners and verification criteria."),
        ("data", "data_entities", "Data ownership, quality or migration work may affect the scope.", "Sample the data and confirm its owner, retention and migration plan."),
        ("compliance", "compliance", "Unverified obligations may block release.", "Have the accountable reviewer verify applicable obligations and evidence."),
        ("operational", "operations", "Support and maintenance capacity may constrain rollout.", "Confirm accountable owners, coverage and training."),
        ("financial", "budget", "The budget may be affected by unverified cost drivers.", "Estimate hosting, services, licenses and operating costs from evidence."),
        ("schedule", "timeline", "An unvalidated timeline may conflict with available delivery capacity.", "Estimate work and dependency lead times before committing to milestones."),
    )
    for category, field, description, mitigation in triggers:
        if evidence.get(field):
            risks.append(risk(category, field, description, evidence[field], mitigation,
                              impact="high" if category in {"security", "compliance"} else "medium"))
    for category, field, gap in (("financial", "budget", "Funding has not been established."),
                                 ("schedule", "timeline", "Delivery milestones have not been established.")):
        if not evidence.get(field):
            risks.append(risk(category, field, gap, [finding(gap, "unknown", f"Intake v{snapshot.version} / {field}")],
                              CHECKS[category][1]))

    feasibility = {}
    for dimension, fields in DIMENSIONS.items():
        recommendation, missing = CHECKS[dimension]
        supporting = [item for field in fields for item in evidence.get(field, [])]
        blockers = [finding(missing, "unknown", f"{dimension} feasibility")]
        if dimension == "financial" and not evidence.get("budget"):
            blockers.append(finding("Confirm a budget or an approved funding decision.", "unknown", "Financial feasibility"))
        if dimension == "schedule" and not evidence.get("timeline"):
            blockers.append(finding("Confirm target milestones or deadline constraints.", "unknown", "Schedule feasibility"))
        related = [entry.id for entry in risks if entry.category in RISK_DIMENSIONS[dimension]]
        status = "AT_RISK" if conflicts and dimension == "technical" else "INSUFFICIENT_INFORMATION"
        if status != "AT_RISK" and dimension in {"technical", "operational"} and supporting:
            status = "FEASIBLE_WITH_CONDITIONS"
        explanations = {
            "AT_RISK": "The recorded constraints conflict and require a decision.",
            "INSUFFICIENT_INFORMATION": "The evidence does not establish feasibility.",
            "FEASIBLE_WITH_CONDITIONS": "The intake establishes a starting point. Validate the open conditions before committing.",
        }
        feasibility[dimension] = Feasibility(
            status=status, explanation=explanations[status], evidence=supporting, risks=related,
            assumptions=assumptions[:12], recommendations=[finding(recommendation, "system_recommendation", f"{dimension} feasibility")],
            missing_information=blockers,
        )
    assessment = overall_assessment(feasibility)
    return {
        "project_name": name, "business": business, "feasibility": feasibility, "risks": risks,
        "dependencies": dependencies, "constraints": [item for field in CONSTRAINT_FIELDS for item in evidence.get(field, [])],
        "assumptions": assumptions, "context_evidence": relevant, "overall": assessment,
        "overall_reason": "Overall assessment follows the least supported feasibility dimension, with conflicts taking precedence.",
        "executive_summary": finding(
            f"The report assesses {name} against the confirmed brief, feasibility conditions and evidence gaps.",
            "system_recommendation", f"Intake v{snapshot.version} and feasibility assessments"),
        "recommendations": [entry.recommendations[0] for entry in feasibility.values()],
        "missing_information": business_gaps(business)
        + [item for assessment in feasibility.values() for item in assessment.missing_information]
        + [finding(value, "unknown", f"Intake v{snapshot.version} / unresolved item") for value in source["unresolved_information"]],
    }


def add_advice(data, advice, source, version):
    evidence = intake_evidence(source["fields"], version)
    for item in advice.items:
        supporting = evidence.get(item.evidence_field)
        if not supporting:
            continue
        # Advisory output is deliberately qualitative. Only user evidence can establish amounts or targets.
        if re.search(r"[\d$€£₹%]|\b(?:guarantee\w*|certainly|definitely)\b",
                     item.recommendation + " " + (item.risk or ""), re.I):
            continue
        if not any(equivalent(old.text, item.recommendation) for old in data["recommendations"]):
            data["recommendations"].append(finding(item.recommendation, "ai_inference", supporting[0].reference))
        if item.risk:
            entry = risk(item.category, f"advisory/{item.evidence_field}", item.risk, supporting,
                         item.recommendation, origin="ai_inference")
            if any(old.id == entry.id or equivalent(old.description, item.risk) for old in data["risks"]):
                continue
            data["risks"].append(entry)
            for dimension, categories in RISK_DIMENSIONS.items():
                if entry.category in categories:
                    data["feasibility"][dimension].risks.append(entry.id)
