import re
from difflib import SequenceMatcher
from typing import Iterable

from app.schemas.llm import AnalyzedRequirement, RequirementDependencyItem, SpecificationIssue
from app.schemas.project_intelligence import RequirementChange, RequirementChangeReport


def _norm(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _snapshot(item) -> dict:
    return {
        "requirement_id": getattr(item, "requirement_id", None),
        "requirement_code": getattr(item, "requirement_code", None),
        "title": item.title,
        "description": item.description,
        "category": item.category,
        "priority": item.priority,
        "requirement_kind": getattr(item, "requirement_kind", "REQ"),
        "confidence": getattr(item, "confidence", None),
        "source_text": getattr(item, "source_text", None),
        "origin": getattr(item, "origin", "unknown"),
        "acceptance_criteria": getattr(item, "acceptance_criteria", []) or [],
    }


def _match_requirement(proposed, existing, unused_codes):
    proposed_code = (getattr(proposed, "requirement_id", None) or "").casefold()
    for row in existing:
        if row.requirement_code.casefold() == proposed_code and row.requirement_code in unused_codes:
            return row
    title = _norm(proposed.title)
    description = _norm(proposed.description)
    for row in existing:
        if row.requirement_code not in unused_codes:
            continue
        if title == _norm(row.title) or description == _norm(row.description):
            return row
    best, best_score = None, 0.86
    for row in existing:
        if row.requirement_code not in unused_codes:
            continue
        title_score = SequenceMatcher(None, title, _norm(row.title)).ratio()
        description_score = SequenceMatcher(None, description, _norm(row.description)).ratio()
        score = max(title_score, description_score)
        if score >= best_score:
            best, best_score = row, score
    return best


def _is_significant(item: AnalyzedRequirement, change_type: str) -> bool:
    if change_type in {"modified", "removed"}:
        return True
    return item.priority == "high" or item.category in {"security", "infrastructure"} or item.requirement_kind in {"API", "DATA"}


class RequirementChangeIntelligence:
    """Compare an analysis snapshot with active persisted requirements."""

    NEGATION = re.compile(r"\b(?:not|never|no|without|cannot|can't|mustn't|shouldn't|won't)\b", re.I)

    def compare(
        self,
        existing_requirements: Iterable,
        proposed_requirements: Iterable[AnalyzedRequirement],
        *,
        authoritative: bool = False,
        authoritative_dependencies: bool = False,
        existing_dependencies: Iterable = (),
        proposed_dependencies: Iterable[RequirementDependencyItem] = (),
        contradictions: Iterable[SpecificationIssue] = (),
    ) -> RequirementChangeReport:
        existing = [row for row in existing_requirements if row.status != "superseded"]
        proposed = list(proposed_requirements)
        report = RequirementChangeReport()
        unused_codes = {row.requirement_code for row in existing}
        matched_codes: set[str] = set()
        proposed_pairs: list[tuple[str, str, RequirementDependencyItem]] = []
        changed_codes: set[str] = set()
        seen_proposed: list[AnalyzedRequirement] = []

        for item in proposed:
            duplicate_of = next((known for known in seen_proposed if
                _norm(item.title) == _norm(known.title) or
                SequenceMatcher(None, _norm(item.description), _norm(known.description)).ratio() >= 0.94
            ), None)
            if duplicate_of is not None:
                report.duplicates.append(RequirementChange(
                    change_type="duplicate",
                    description=f"'{item.title}' duplicates '{duplicate_of.title}' in this proposed set.",
                    significance="low",
                    after=_snapshot(item),
                ))
                continue
            seen_proposed.append(item)

            row = _match_requirement(item, existing, unused_codes)
            if row is None:
                duplicate_row = next((known for known in existing if
                    _norm(item.title) == _norm(known.title) or
                    SequenceMatcher(None, _norm(item.description), _norm(known.description)).ratio() >= 0.94
                ), None)
                if duplicate_row is not None:
                    report.duplicates.append(RequirementChange(
                        change_type="duplicate",
                        description=f"'{item.title}' duplicates existing requirement {duplicate_row.requirement_code}.",
                        requirement_code=duplicate_row.requirement_code,
                        related_requirement_codes=[duplicate_row.requirement_code],
                        significance="low",
                        after=_snapshot(item),
                        before=_snapshot(duplicate_row),
                    ))
                    continue
                significant = _is_significant(item, "introduced")
                report.introduced.append(RequirementChange(
                    change_type="introduced",
                    description=f"New requirement proposed: {item.title}.",
                    significance="high" if significant else "low",
                    requires_approval=significant,
                    after=_snapshot(item),
                ))
                continue

            unused_codes.discard(row.requirement_code)
            matched_codes.add(row.requirement_code)
            same_content = (
                _norm(item.title) == _norm(row.title)
                and _norm(item.description) == _norm(row.description)
                and item.category == row.category
                and item.priority == row.priority
            )
            if not same_content:
                changed_codes.add(row.requirement_code)
                report.modified.append(RequirementChange(
                    change_type="modified",
                    description=f"Existing requirement {row.requirement_code} has changed.",
                    significance="high",
                    requires_approval=True,
                    requirement_code=row.requirement_code,
                    related_requirement_codes=[row.requirement_code],
                    before=_snapshot(row),
                    after=_snapshot(item),
                ))

        if authoritative:
            for row in existing:
                if row.requirement_code in unused_codes:
                    changed_codes.add(row.requirement_code)
                    report.removed.append(RequirementChange(
                        change_type="removed",
                        description=f"Requirement {row.requirement_code} is absent from the authoritative replacement set.",
                        significance="high",
                        requires_approval=True,
                        requirement_code=row.requirement_code,
                        related_requirement_codes=[row.requirement_code],
                        before=_snapshot(row),
                    ))

        # Conflicts reported by the specification analyzer are retained with source titles.
        for conflict in contradictions:
            severity = conflict.severity
            codes = [
                row.requirement_code for row in existing
                if _norm(row.title) in {_norm(title) for title in conflict.related_requirement_titles}
            ]
            report.conflicts.append(RequirementChange(
                change_type="conflict",
                description=conflict.description,
                significance=severity,
                requires_approval=severity == "high",
                related_requirement_codes=codes,
                after={"clarification_question": conflict.clarification_question,
                       "related_requirement_titles": conflict.related_requirement_titles},
            ))

        # Catch directly opposed statements with a matching title, even if the model omitted a conflict object.
        for item in proposed:
            for row in existing:
                if _norm(item.title) != _norm(row.title):
                    continue
                if bool(self.NEGATION.search(item.description)) != bool(self.NEGATION.search(row.description)):
                    if not any(change.requirement_code == row.requirement_code for change in report.conflicts):
                        report.conflicts.append(RequirementChange(
                            change_type="conflict",
                            description=f"Proposed requirement '{item.title}' reverses the stored requirement's polarity.",
                            significance="high", requires_approval=True,
                            requirement_code=row.requirement_code,
                            related_requirement_codes=[row.requirement_code],
                            before=_snapshot(row), after=_snapshot(item),
                        ))

        existing_dependencies = list(existing_dependencies)
        codes_by_id = {row.id: row.requirement_code for row in existing}
        existing_pairs = set()
        for dependency in existing_dependencies:
            source = codes_by_id.get(dependency.requirement_id)
            target = codes_by_id.get(dependency.depends_on_requirement_id)
            if source and target:
                existing_pairs.add((source.casefold(), target.casefold()))
                if source in changed_codes or target in changed_codes:
                    report.affected_dependencies.append(RequirementChange(
                        change_type="dependency_affected",
                        description=f"Dependency {source} → {target} may need review after a requirement change.",
                        significance="medium", requires_approval=True,
                        related_requirement_codes=[source, target],
                        before={"dependency_id": dependency.id, "dependency_type": dependency.dependency_type},
                    ))

        code_by_title = {_norm(row.title): row.requirement_code for row in existing}
        for item in proposed:
            code_by_title[_norm(item.title)] = item.requirement_id or f"NEW:{_norm(item.title)}"
        for dependency in proposed_dependencies:
            source = code_by_title.get(_norm(dependency.requirement_title))
            target = code_by_title.get(_norm(dependency.depends_on_title))
            proposed_pairs.append((source or _norm(dependency.requirement_title), target or _norm(dependency.depends_on_title), dependency))
            pair = ((source or "").casefold(), (target or "").casefold())
            if source and target and pair not in existing_pairs:
                report.affected_dependencies.append(RequirementChange(
                    change_type="dependency_added",
                    description=f"Dependency {source} → {target} is proposed.",
                    significance="medium" if dependency.origin != "inferred" else "low",
                    requires_approval=dependency.origin != "inferred",
                    related_requirement_codes=[source, target],
                    after={"requirement_title": dependency.requirement_title,
                           "depends_on_title": dependency.depends_on_title,
                           "requirement_code": source,
                           "depends_on_code": target,
                           "origin": dependency.origin},
                ))

        if authoritative_dependencies:
            proposed_code_pairs = {
                (source.casefold(), target.casefold()) for source, target, _ in proposed_pairs if source and target
            }
            for source, target in existing_pairs:
                if (source, target) not in proposed_code_pairs:
                    report.affected_dependencies.append(RequirementChange(
                        change_type="dependency_removed",
                        description=f"Dependency {source} → {target} is absent from the authoritative set.",
                        significance="high", requires_approval=True,
                        related_requirement_codes=[source.upper(), target.upper()],
                        before={"requirement_code": source, "depends_on_code": target},
                    ))
        return report


requirement_change_intelligence = RequirementChangeIntelligence()
