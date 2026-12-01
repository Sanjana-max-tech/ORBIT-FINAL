"""Build a bounded project brief from user evidence and advisory analysis."""
import re

from app.intelligence.project_classifier import project_classifier
from app.intelligence.requirement_extractor import extract_requirements
from app.schemas.intake import IntakeQuestion, IntakeSnapshot, IntakeValue
from app.schemas.llm import UnifiedAnalysis
from app.services.clarification_resolution import equivalent, positive_scope, scope_exclusions

SINGLE_FIELDS = {"name": 150, "project_type": 100, "domain": 120, "business_problem": 600}
CLOUD_ONLY = (
    "Firebase", "OpenAI API", "Stripe API", "AWS Lambda", "AWS S3", "Amazon S3",
    "Azure Functions", "Azure SQL Database", "Google Gemini API", "Google Sheets",
)
OUT_OF_SCOPE_PREFIX = "Out of scope — "
OFFLINE = re.compile(r"\b(?:fully offline|offline[- ]only|no internet|without (?:an )?internet|must (?:work|run|operate) offline)\b", re.I)
CLOUD_DEPLOYMENT = re.compile(r"\b(?:must (?:run|deploy|operate) (?:in|on) the cloud|cloud[- ]only|requires (?:an )?(?:internet connection|cloud hosting))\b", re.I)
RESTRICTION = re.compile(r"\b(?:no|without|avoid|exclude|must not use|do not use|cannot use)\b", re.I)
TECH_SELECTION = re.compile(r"\b(?:use|uses|using|built with|build with|stack|powered by|runs on|requires|must|backend|frontend|database|deploy(?:ed)? (?:to|on)|integrate(?:s)? with)\b", re.I)
OPTIONAL_TECH = re.compile(r"\b(?:consider|maybe|optional|possibly|could use|might use|such as|e\.g\.)\b", re.I)

TOPICS = (
    ("objective", "objectives", "What should this project achieve?", "critical"),
    ("initial_scope", "features", "What should the first version let users do?", "critical"),
    ("target_users", "users", "Who will use the first version?", "important"),
)
USER_CAPABILITY = re.compile(r"^([\w -]{2,60})\s+can\s+\w", re.I)
GENERIC_SUBJECTS = {"it", "they", "user", "users", "the user", "the users", "the system", "the app", "the application"}
DECLARED_FIELDS = {
    "business problem": "business_problem", "problem": "business_problem",
    "business objective": "objectives", "objectives": "objectives", "objective": "objectives",
    "target users": "users", "users": "users", "stakeholders": "stakeholders", "sponsor": "stakeholders",
    "features": "features", "scope": "scope", "integrations": "integrations",
    "deployment": "deployment", "security": "security", "compliance": "compliance",
    "budget": "budget", "timeline": "timeline", "operations": "operations", "technology restrictions": "technology_restrictions",
    "current challenges": "challenges", "challenges": "challenges",
    "desired outcomes": "outcomes", "outcomes": "outcomes",
    "business processes": "processes", "processes": "processes", "success metrics": "success_metrics",
}
PROFESSIONAL_TOPICS = (
    ("stakeholders", "stakeholders", "Who owns or approves the project?", "important"),
    ("security", "security", "What data protection or access controls are required?", "important"),
    ("compliance", "compliance", "What regulatory or contractual obligations apply?", "important"),
    ("integrations", "integrations", "Which external systems must the application integrate with?", "important"),
    ("deployment", "deployment", "Where must the application run?", "important"),
    ("budget", "budget", "What budget limits apply?", "optional"),
    ("timeline", "timeline", "What deadlines or delivery milestones apply?", "optional"),
    ("operations", "operations", "What operational support and availability are required?", "optional"),
)


def add_value(snapshot, field, text, origin, evidence=None):
    text = text.strip()[:SINGLE_FIELDS.get(field, 600)].strip()
    if not text:
        return
    values = snapshot.fields.setdefault(field, [])
    if len(values) >= (1 if field in SINGLE_FIELDS else 20) or any(
        equivalent(item.text, text) for item in values
    ):
        return
    values.append(IntakeValue(text=text, origin=origin, evidence=(evidence.strip()[:600] or None) if evidence else None))


def field_text(snapshot, field, *, authoritative=False):
    return [value.text for value in snapshot.fields.get(field, [])
            if not authoritative or value.origin in {"user_explicit", "user_confirmed"}]


def substantive(value: str) -> bool:
    return value.casefold().rstrip(".") not in {"none", "unknown", "unsure", "tbd", "n/a"}


def source_technologies(snapshot):
    # Evaluate selection and restrictions within clauses. A technology mention
    # alone does not turn a candidate or an exclusion into a selected product.
    clauses = re.split(r"[;\n]|(?<=[.!?])\s+|,\s*(?=(?:no|avoid|without|do not)\b)|\s+(?:but|instead of)\s+", snapshot.original_description, flags=re.I)
    for clause in clauses:
        for technology in project_classifier.TECHNOLOGIES:
            if not project_classifier._has(clause.casefold(), technology):
                continue
            field = "technology_recommendations"
            origin = "system_default"
            match = re.search(rf"(?<!\w){re.escape(technology)}(?!\w)", clause, re.I)
            before = clause[:match.start()] if match else clause
            if RESTRICTION.search(before):
                field, origin = "technology_restrictions", "user_explicit"
            elif TECH_SELECTION.search(clause) and not OPTIONAL_TECH.search(clause):
                field, origin = "technology_preferences", "user_explicit"
            add_value(snapshot, field, technology, origin, clause)
        if offline := OFFLINE.search(clause):
            add_value(snapshot, "deployment", offline.group(), "user_explicit", clause)
        if (cloud := CLOUD_DEPLOYMENT.search(clause)) and not RESTRICTION.search(clause[:cloud.start()]):
            add_value(snapshot, "deployment", cloud.group(), "user_explicit", clause)


def initial_brief(project_id, description, name, supplied_name, mode, details):
    snapshot = IntakeSnapshot(project_id=project_id, version=1, mode=mode, original_description=description)
    add_value(snapshot, "name", name, "user_explicit" if supplied_name else "system_default")
    classification = project_classifier.classify(positive_scope(description))
    for index, category in enumerate(classification["project_types"]):
        signals = classification["type_signals"].get(category, [])
        add_value(snapshot, "project_type" if index == 0 else "secondary_types",
                  category, "system_default", ", ".join(signals) or "No specific application type detected.")
    domain = classification["primary_business_domain"]
    cues = project_classifier.BUSINESS_DOMAINS.get(domain, [])
    matched = [cue for cue in cues if project_classifier._has(description.casefold(), cue)]
    add_value(snapshot, "domain", domain, "system_default", ", ".join(matched) or "No specific business domain detected.")
    source_technologies(snapshot)
    for boundary in scope_exclusions(description)[:20]:
        if not OFFLINE.search("without " + boundary):
            add_value(snapshot, "scope", OUT_OF_SCOPE_PREFIX + boundary, "user_explicit", boundary)

    positive = positive_scope(description)
    extracted = set(extract_requirements(positive))
    sentences = re.split(r"(?<=[.!?])\s+|[;\n]+", positive)
    for raw in sentences[:40]:
        sentence = re.sub(r"^(?:[-*]+|\d+[.)])\s*", "", raw.strip())
        label, separator, declared = sentence.partition(":")
        if separator and (field := DECLARED_FIELDS.get(label.strip().casefold())):
            add_value(snapshot, field, declared, "user_explicit", sentence)
            continue
        capability = USER_CAPABILITY.match(sentence)
        if not capability and sentence not in extracted:
            continue
        has_technology = TECH_SELECTION.search(sentence) and any(
            project_classifier._has(sentence.casefold(), tech) for tech in project_classifier.TECHNOLOGIES
        )
        if has_technology:
            original = sentence
            sentence = re.split(r"\b(?:using|built with|with a stack of)\b", sentence, maxsplit=1, flags=re.I)[0].strip()
            if sentence == original or re.fullmatch(r"build (?:the )?(?:back[- ]?end|front[- ]?end|database)", sentence, re.I):
                continue
        if OFFLINE.search(sentence) or CLOUD_DEPLOYMENT.search(sentence):
            continue
        if re.match(r"^(?:i want to\s+|we want to\s+)?(?:build|create|develop|design)\b", sentence, re.I):
            add_value(snapshot, "objectives", sentence, "user_explicit", sentence)
            continue
        add_value(snapshot, "features", sentence, "user_explicit", sentence)
        if capability and capability[1].casefold() not in GENERIC_SUBJECTS:
            add_value(snapshot, "users", capability[1], "user_explicit", sentence)
    edit_fields(snapshot, details, origin="user_explicit")
    assess(snapshot)
    return snapshot


def apply_analysis(snapshot, analysis: UnifiedAnalysis):
    spec = analysis.specification
    fields = {
        "business_problem": [spec.project_overview.problem_statement],
        "objectives": analysis.objectives or spec.project_overview.business_objectives,
        "users": spec.project_overview.intended_users or [item.name for item in spec.user_roles],
        "features": [item.description for item in analysis.requirements if item.category == "functional"]
                    + [item.description for item in analysis.inferred_requirements if item.category == "functional"],
        "scope": [item.description for item in spec.scope.in_scope]
                 + [OUT_OF_SCOPE_PREFIX + item.description for item in spec.scope.out_of_scope],
        "integrations": analysis.external_integrations,
        "deployment": analysis.infrastructure_requirements,
        "security": analysis.security_requirements,
        "data_entities": [item.name for item in spec.data_entities],
        "technology_recommendations": [item.technology for item in spec.technology_justifications],
        "assumptions": spec.assumptions,
    }
    current_types = field_text(snapshot, "project_type")
    ai_type = analysis.project_type or analysis.classification.primary_project_type
    if current_types == ["Other software system"] and ai_type != current_types[0]:
        fields["project_type"] = [ai_type]
        snapshot.fields.pop("project_type")
    ai_domain = analysis.classification.primary_business_domain
    if field_text(snapshot, "domain") == ["Other"] and ai_domain != "Other":
        fields["domain"] = [ai_domain]
        snapshot.fields.pop("domain")
    for field, values in fields.items():
        if field not in {"features", "technology_recommendations"} and snapshot.fields.get(field):
            continue
        for value in values[:20]:
            if value:
                add_value(snapshot, field, value, "ai_inferred")
    if not snapshot.fields.get("technology_preferences") and not snapshot.fields.get("technology_recommendations"):
        add_value(snapshot, "assumptions", "Defer stack selection until requirements are reviewed.",
                  "system_default")
    snapshot.analysis_status = "completed"
    issues = [*analysis.potential_risks, *(item.description for item in analysis.contradictions)]
    snapshot.advisory_issues = list(dict.fromkeys(item.strip()[:600] for item in issues if item.strip()))[:10]
    assess(snapshot)


def edit_fields(snapshot, fields, *, origin="user_confirmed", preserve_suggestions=False):
    for field, values in fields.items():
        previous = snapshot.fields.pop(field, [])
        for value in values:
            prior = next((entry for entry in previous if entry.text == value), None)
            evidence = prior.evidence if prior else None
            add_value(snapshot, field, value, origin, evidence)
        if preserve_suggestions:
            for prior in previous:
                if prior.origin == "ai_inferred":
                    add_value(snapshot, field, prior.text, prior.origin, prior.evidence)


def conflict_topics(snapshot):
    preferences = field_text(snapshot, "technology_preferences", authoritative=True)
    restrictions = field_text(snapshot, "technology_restrictions", authoritative=True)
    deploy = " ".join(field_text(snapshot, "deployment", authoritative=True))
    cloud = [tech for tech in CLOUD_ONLY if any(
        project_classifier._has(value.casefold(), tech) for value in preferences
    )]
    if OFFLINE.search(deploy) and cloud:
        yield ("offline_cloud", "deployment",
               f"Offline operation conflicts with {', '.join(cloud)}. Revise deployment or the selected technologies.",
               "critical")
    elif OFFLINE.search(deploy) and CLOUD_DEPLOYMENT.search(deploy):
        yield ("offline_cloud", "deployment",
               "Offline operation conflicts with the required internet connection or cloud hosting. Revise the deployment constraints.",
               "critical")
    overlaps = sorted({tech for tech in project_classifier.TECHNOLOGIES
                       if any(project_classifier._has(value.casefold(), tech) for value in preferences)
                       and any(project_classifier._has(value.casefold(), tech) for value in restrictions)})
    overlaps.extend(value for value in preferences if value not in overlaps and any(
        value.casefold() == restriction.casefold() for restriction in restrictions
    ))
    if overlaps:
        yield ("technology_conflict", "technology_restrictions",
               f"Both selected and restricted: {', '.join(overlaps)}. Revise the relevant technology choices.",
               "critical")


def assess(snapshot):
    conflicts = list(conflict_topics(snapshot))
    missing = [topic for topic in TOPICS if not any(
        substantive(value) for value in field_text(snapshot, topic[1], authoritative=True)
    )]
    if snapshot.mode == "professional":
        enterprise = snapshot.original_description.casefold()
        relevant = {
            "stakeholders", "budget", "timeline", "operations",
            *({"security", "compliance"} if any(word in enterprise for word in (
                "tenant", "enterprise", "patient", "payment", "personal data", "compliance", "security"
            )) else set()),
            *({"integrations"} if any(word in enterprise for word in ("integrat", "external", " api")) else set()),
            *({"deployment"} if any(word in enterprise for word in ("deploy", "cloud", "tenant", "enterprise")) else set()),
        }
        missing.extend(topic for topic in PROFESSIONAL_TOPICS if topic[0] in relevant
                       and not field_text(snapshot, topic[1], authoritative=True))

    # Stable topic IDs suppress paraphrases and keep closed questions available
    # for history. A real regression in the associated field reopens the topic.
    known = {question.id: question for question in snapshot.questions}
    previous_gaps = set(snapshot.missing_information)
    active = {topic[0] for topic in conflicts + missing}
    for question in known.values():
        if question.id not in active and question.status in {"open", "deferred"}:
            question.status = "resolved"
    cap = 3 if snapshot.mode == "quick" else 8
    visible = 0
    for key, field, prompt, priority in conflicts + missing:
        question = known.get(key)
        if question is None and prompt in previous_gaps and priority != "critical":
            continue
        if question and question.status == "deferred" and priority != "critical":
            continue
        if visible >= cap:
            if question and question.status == "open":
                question.status = "resolved"
            continue
        visible += 1
        if question is None:
            question = known[key] = IntakeQuestion(id=key, field=field, question=prompt, priority=priority)
        elif question.status != "open":
            question.status, question.answer = "open", None
        question.question = prompt
    snapshot.questions = list(known.values())
    snapshot.deferred_assumptions = [
        f"Defer {topic[1].replace('_', ' ')} until Requirements review."
        for topic in missing if topic[3] != "critical"
    ]
    snapshot.missing_information = [topic[2] for topic in missing]
    blocking = [topic[2] for topic in conflicts + missing if topic[3] == "critical"]
    snapshot.reasons = blocking or snapshot.missing_information or ["The initial objective and functional scope are recorded."]
    assumptions = field_text(snapshot, "assumptions", authoritative=True)
    if blocking:
        snapshot.readiness = "BLOCKED"
    elif missing or assumptions:
        snapshot.readiness = "READY_WITH_ASSUMPTIONS"
        if assumptions and not missing:
            snapshot.reasons = ["The brief contains assumptions to validate during Requirements."]
    else:
        snapshot.readiness = "READY"

    complexity = project_classifier.assess_complexity(
        modules=field_text(snapshot, "features") + field_text(snapshot, "scope"),
        roles=field_text(snapshot, "users"),
        integrations=field_text(snapshot, "integrations"),
        entities=field_text(snapshot, "data_entities"),
        technical={"security_privacy": field_text(snapshot, "security") + field_text(snapshot, "compliance"),
                   "infrastructure": field_text(snapshot, "deployment"),
                   "availability": field_text(snapshot, "operations")},
        text=snapshot.original_description,
    )
    snapshot.complexity = complexity["level"]
    snapshot.complexity_factors = complexity["reasons"]
    snapshot.risks = [topic[2] for topic in conflicts]
    if field_text(snapshot, "integrations"):
        snapshot.risks.append("Verify external dependencies and integration ownership during Requirements.")
    if field_text(snapshot, "security") or field_text(snapshot, "compliance"):
        snapshot.risks.append("Validate security and compliance obligations with the responsible stakeholders.")


def confirmed_context(snapshot):
    fields = {key: field_text(snapshot, key, authoritative=True) for key in snapshot.fields}
    for key in ("objectives", "features", "users"):
        fields[key] = [value for value in fields.get(key, []) if substantive(value)]
    return {
        "version": snapshot.version, "mode": snapshot.mode,
        "fields": {key: values for key, values in fields.items() if values},
        "unresolved_information": snapshot.missing_information,
        "deferred_assumptions": snapshot.deferred_assumptions,
    }
