"""Deterministic task decomposition and transparent resource recommendations."""
from __future__ import annotations

import re
from typing import Any


ROLE_BY_CATEGORY = {
    "functional": "Software developer",
    "non_functional": "Software architect",
    "technical": "Technical specialist",
    "infrastructure": "DevOps engineer",
    "security": "Security engineer",
    "business": "Business analyst",
    "unclassified": "Software developer",
}


def _skills(category: str, text: str) -> list[str]:
    value = f"{category} {text}".casefold()
    skills = []
    checks = (
        ("python", ("python", "fastapi", "django")),
        ("java", ("java", "spring boot")),
        ("javascript", ("javascript", "frontend", "web interface")),
        ("react", ("react",)),
        ("sql", ("sql", "database", "schema", "mysql", "postgres")),
        ("api testing", ("api test", "test api", "endpoint test")),
        ("testing", ("test", "quality", "validation")),
        ("debugging", ("debug", "troubleshoot", "fix defect")),
        ("security", ("security", "authentication", "authorization", "privacy")),
        ("cloud and deployment", ("deploy", "cloud", "infrastructure", "hosting")),
        ("technical writing", ("documentation", "guide", "document")),
        ("requirements analysis", ("requirement", "analy", "business", "user story")),
    )
    for skill, terms in checks:
        if any(
            bool(re.search(r"\bjava\b", value)) if skill == "java" and term == "java"
            else term in value
            for term in terms
        ):
            skills.append(skill)
    return skills or ["Software development"]


def build_tasks(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """Create one traceable plan task per confirmed requirement; never add scope."""
    requirements = analysis.get("requirements") or []
    title_to_id = {}
    for index, item in enumerate(requirements, 1):
        title = str(item.get("title", "")).casefold().strip()
        if not title or title in title_to_id:
            raise ValueError("Confirmed requirements must have unique, non-empty titles")
        if item.get("id") is None:
            raise ValueError(f"Requirement '{item.get('title', '')}' has no persisted requirement ID")
        title_to_id[title] = f"TASK-{index:03d}"

    trusted_origins = {"user_text", "llm_explicit", "confirmed_after_clarification"}
    dependencies_by_task: dict[str, set[str]] = {task_id: set() for task_id in title_to_id.values()}
    for edge in analysis.get("dependencies", []):
        # Legacy edges without provenance are not safe to turn into execution constraints.
        if edge.get("origin") not in trusted_origins:
            continue
        source = str(edge.get("requirement_title", "")).casefold().strip()
        target = str(edge.get("depends_on_title", "")).casefold().strip()
        if source not in title_to_id or target not in title_to_id:
            raise ValueError("A confirmed dependency references a requirement outside this plan")
        source_task, target_task = title_to_id[source], title_to_id[target]
        if source_task == target_task:
            raise ValueError("A confirmed requirement cannot depend on itself")
        dependencies_by_task[source_task].add(target_task)

    tasks = []
    for index, req in enumerate(requirements, 1):
        title = str(req.get("title") or f"Requirement {index}")
        desc = str(req.get("description") or title)
        req_id = req.get("id")
        criteria = req.get("acceptance_criteria") or [{
            "description": f"The deliverable satisfies the confirmed requirement: {desc}",
            "basis": "Derived directly from the confirmed requirement description.",
        }]
        category = req.get("category") or "unclassified"
        tasks.append({
            "task_id": f"TASK-{index:03d}", "name": title,
            "description": desc, "requirement_ids": [req_id] if req_id else [],
            "category": category,
            "acceptance_criteria": criteria,
            "required_skills": _skills(category, f"{title} {desc}"),
            "required_input": "Approved project specification and referenced requirement.",
            "expected_output": f"An implementation or review deliverable satisfying: {desc}",
            "dependencies": sorted(dependencies_by_task[f"TASK-{index:03d}"]), "priority": req.get("priority", "medium"),
            "complexity": "undetermined", "estimated_effort": None,
            "human_role": ROLE_BY_CATEGORY.get(category, "Software developer"),
            "recommendation": None, "approval_status": "pending",
        })
    # Stable Kahn topological sort: dependencies always precede dependent tasks.
    remaining = {task["task_id"]: set(task["dependencies"]) for task in tasks}
    execution_order = []
    while remaining:
        ready = sorted(task_id for task_id, deps in remaining.items() if not deps)
        if not ready:
            raise ValueError("Circular task dependencies were detected")
        execution_order.extend(ready)
        for task_id in ready:
            remaining.pop(task_id)
        for deps in remaining.values():
            deps.difference_update(ready)
    order_by_id = {task_id: index for index, task_id in enumerate(execution_order, 1)}
    for task in tasks:
        task["execution_order"] = order_by_id[task["task_id"]]
    return tasks


def recommend_allocations(tasks: list[dict[str, Any]], models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank only models with declared capabilities; unknowns are not guessed."""
    for task in tasks:
        ranked = []
        required = {skill.casefold() for skill in task["required_skills"]}
        for model in models:
            if model.get("available") is False:
                continue
            capabilities = model.get("capabilities")
            if not isinstance(capabilities, list) or not capabilities:
                continue
            declared = {str(item).casefold() for item in capabilities}
            score = round(100 * len(required & declared) / len(required))
            if score:
                ranked.append({"model": model["name"], "provider": model.get("provider", "unknown"), "score": score,
                               "suitable": score == 100,
                               "reason": f"Declared capabilities match {score}% of required skills."})
        ranked.sort(key=lambda item: (-item["score"], item["model"]))
        suitable = [item for item in ranked if item["suitable"]]
        if suitable:
            selected_capabilities = next(
                (model.get("capabilities", []) for model in models if model.get("name") == suitable[0]["model"]), []
            )
            task["recommendation"] = {
                "resource_type": "ai_model", "resource": suitable[0]["model"],
                "reason": suitable[0]["reason"], "alternatives": suitable[1:] + [item for item in ranked if not item["suitable"]],
                "suitability_score": suitable[0]["score"],
                "capability_evidence": {
                    "required_capabilities": sorted(required),
                    "declared_capabilities": selected_capabilities,
                    "matched_capabilities": sorted(required & {str(item).casefold() for item in selected_capabilities}),
                },
                "limitations": "Suitability reflects declared metadata only; validate output and retain human review.",
                "human_approval_required": True,
            }
        else:
            task["recommendation"] = {
                "resource_type": "human", "resource": task["human_role"],
                "reason": "No available model has verified capability metadata matching this task.",
                "suitability_score": None,
                "capability_evidence": {"required_capabilities": sorted(required), "matched_capabilities": []},
                "limitations": "No suitable AI model can be confirmed from current registry information.",
                "alternatives": ranked,
                "human_approval_required": True,
            }
    return tasks
