"""Match recurring issues and reconcile a draft against durable project evidence."""
import re

from app.schemas.llm import ClarificationEvidence, PrioritizedClarificationQuestion


_WORDS = {
    "add": "create", "adding": "create", "creation": "create",
    "edit": "update", "editing": "update", "modify": "update",
    "remove": "delete", "removed": "delete", "deleted": "delete", "deleting": "delete", "deletion": "delete",
    "display": "view", "read": "view", "show": "view", "viewing": "view",
    "tasks": "task", "users": "user", "accounts": "account",
    "mandatory": "required", "require": "required", "needed": "required",
    "login": "authentication", "authenticate": "authentication",
    "statuses": "status", "states": "status", "priorities": "priority", "allowed": "supported",
}
_FILLER = set("a an the to for of by in on is are be it this that do does should would can could will what which how please must when with".split())
OPEN_CLARIFICATION_STATUSES = ("unanswered", "open")


def text_key(text: str) -> str:
    text = re.sub(r"^what needs to be decided about\s+", "", text, flags=re.IGNORECASE)
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _concepts(text: str) -> set[str]:
    return {_WORDS.get(word, word) for word in text_key(text).split() if word not in _FILLER}


def equivalent(left: str, right: str) -> bool:
    """Use conservative lexical paraphrase matching; preserve negation and numbers."""
    if text_key(left) == text_key(right):
        return bool(text_key(left))
    first, second = _concepts(left), _concepts(right)
    sensitive = {"no", "not", "never", "without", "only", "except", "unless", "before", "after", "and", "or",
                 "create", "view", "update", "delete"}
    if {word for word in first if word in sensitive or word.isdecimal()} != {
        word for word in second if word in sensitive or word.isdecimal()
    }:
        return False
    return min(len(first), len(second)) >= 2 and len(first & second) / len(first | second) >= 0.8


def scope_exclusions(description: str) -> list[str]:
    """Recognize explicit exclusion lists without interpreting general prose as policy."""
    exclusions = []
    for match in re.finditer(
        r"\b(?:does not require|do not require|does not need|do not need|without|out of scope:)\s+([^.!?;\n]+)",
        description, re.IGNORECASE,
    ):
        exclusions.extend(value.strip() for value in re.split(r",|\band\b|\bor\b", match[1]) if value.strip())
    return exclusions


def positive_scope(description: str) -> str:
    return re.sub(r"\b(?:does not require|do not require|does not need|do not need|out of scope:)\s+[^.!?;\n]+",
                  "", description, flags=re.IGNORECASE)


def mentions_scope(value: str, exclusions: list[str]) -> bool:
    concepts = _concepts(value)
    return any((terms := _concepts(item)) and terms <= concepts for item in exclusions)


def known_choice(value: str, evidence: str) -> bool:
    """Recognize already-declared lists and choices in explicit project text."""
    question = text_key(value)
    if not re.match(r"^(?:what|which|list)\b", question):
        return False
    ignored = {"supported", "available", "permitted", "possible", "use", "choose", "value", "values"}
    terms = _concepts(question) - ignored
    if not terms or len(terms) > 5:
        return False
    for match in re.finditer(r"(?:^|[.!?\n])\s*([\w -]{2,45})\s+(?:are|is|include|includes|uses)\s+([^.!?\n]+)",
                             evidence, re.IGNORECASE):
        subject, answer = match.groups()
        if "," not in answer and not re.search(r"\band\b", answer, re.IGNORECASE):
            continue
        label = _concepts(subject)
        if label and label <= terms and len(terms - label) <= 1:
            return True
    return False


def close_resolved_duplicates(rows, exclusions, evidence, *, conflict_questions=()):
    resolved = [row.question for row in rows if row.status in {"answered", "closed", "rejected", "out_of_scope"}]
    for row in rows:
        if row.status not in OPEN_CLARIFICATION_STATUSES:
            continue
        if any(equivalent(row.question, question) for question in conflict_questions):
            continue
        if mentions_scope(row.question, exclusions) or known_choice(row.question, evidence) or any(
            equivalent(row.question, question) for question in resolved
        ):
            row.status = "closed"


def reconcile_clarifications(analysis, rows, *, excluded=(), evidence=""):
    """Resolve matching issues while preserving saved answers and contradiction history."""
    answered = [row for row in rows if row.status == "answered" and row.answer]
    resolved = [row.question for row in rows if row.status in {"answered", "closed", "rejected", "out_of_scope"}]
    evidence = "\n".join([evidence, *(row.answer for row in answered if row.answer)])

    def was_closed(value):
        return any(equivalent(value, question) for question in resolved)

    def is_resolved(value):
        return known_choice(value, evidence) or was_closed(value) or any(
            equivalent(value, row.question) for row in answered
        )

    def unresolved(values):
        kept = []
        for value in values:
            if not is_resolved(value) and not any(equivalent(value, old) for old in kept):
                kept.append(value)
        return kept

    # A new contradiction needs a distinct question that identifies the conflict.
    contradictions = [
        issue for issue in analysis.contradictions
        if not was_closed(issue.clarification_question or issue.description)
    ]
    ambiguities = [
        issue for issue in analysis.ambiguities
        if not is_resolved(issue.clarification_question or issue.description)
        and not mentions_scope(issue.clarification_question or issue.description, excluded)
    ]
    critical = [value for value in unresolved(analysis.critical_missing_information)
                if not mentions_scope(value, excluded)]
    questions = []
    priorities = []
    for value in unresolved(analysis.clarification_questions):
        is_conflict = any(issue.clarification_question and equivalent(issue.clarification_question, value)
                          for issue in contradictions)
        if not is_conflict and mentions_scope(value, excluded):
            continue
        priority = next((item for item in analysis.prioritized_questions if equivalent(item.question, value)), None)
        if priority is not None and priority.priority == "optional":
            continue
        match = next((row for row in rows if row.status in OPEN_CLARIFICATION_STATUSES and equivalent(row.question, value)), None)
        question = match.question if match else value.strip()
        questions.append(question)
        priorities.append(
            priority.model_copy(update={"question": question}) if priority else
            PrioritizedClarificationQuestion(question=question)
        )
    # A clarification can be created from a missing-information card or a
    # criteria-generation request. Keep saved open rows visible in the analysis
    # and readiness calculation even when the model did not emit that question.
    for row in rows:
        if row.status not in OPEN_CLARIFICATION_STATUSES or any(
            equivalent(row.question, old) for old in questions
        ):
            continue
        questions.append(row.question)
        priorities.append(PrioritizedClarificationQuestion(question=row.question))
    missing = [value for value in unresolved(analysis.missing_information) if not mentions_scope(value, excluded)]
    specification = analysis.specification.model_copy(update={
        "clarification_answers": [
            ClarificationEvidence(clarification_id=row.id, question=row.question, answer=row.answer)
            for row in answered
        ],
        "open_questions": questions, "missing_information": missing,
        "critical_missing_information": critical, "ambiguities": ambiguities,
        "contradictions": contradictions,
        "sections_requiring_information": analysis.specification.sections_requiring_information
        if critical or questions or contradictions or any(issue.severity == "high" for issue in ambiguities) else [],
    })
    from app.intelligence.requirement_analyzer import requirement_analyzer

    overview = specification.project_overview
    readiness = requirement_analyzer.assess_readiness(
        analysis.requirements, analysis.objectives, analysis.objective_clarity,
        missing, critical, questions, ambiguities, contradictions,
        problem_statement=overview.problem_statement, proposed_solution=overview.proposed_solution,
        intended_users=overview.intended_users, expected_outcomes=overview.expected_outcomes,
        validate_overview=True,
    )
    specification = specification.model_copy(update={
        "validation_status": "ready_for_review" if readiness.status == "ready_for_review" else "draft",
    })
    return analysis.model_copy(update={
        "clarification_questions": questions, "prioritized_questions": priorities,
        "missing_information": missing, "critical_missing_information": critical,
        "ambiguities": ambiguities, "contradictions": contradictions, "specification": specification,
        "readiness": readiness,
    })
