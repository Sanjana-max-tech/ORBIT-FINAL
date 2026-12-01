"""Deterministic task identity, graph validation and critical-path behavior."""
from app.intelligence.project_planning import schedule, task_id


def row(task_id_value, hours, dependencies=()):
    return {"task_id": task_id_value, "dependencies": list(dependencies),
            "estimated_effort": {"minimum_hours": hours, "maximum_hours": hours}}


def test_architecture_task_ids_are_stable_and_scoped_to_artifacts():
    assert task_id("components", "COMP-LEAVE") == task_id("components", "COMP-LEAVE")
    assert task_id("components", "COMP-LEAVE") != task_id("apis", "COMP-LEAVE")
    assert task_id("components", "COMP-LEAVE") != task_id("components", "COMP-OTHER")


def test_schedule_calculates_critical_path_and_independent_effort():
    order, errors, result = schedule([
        row("A", 2), row("B", 3, ["A"]), row("C", 4),
    ])
    assert not errors
    assert set(order) == {"A", "B", "C"}
    assert result["critical_path"] == ["A", "B"]
    assert result["dependency_path_hours"]["maximum_hours"] == 5
    assert result["total_effort_hours"]["maximum_hours"] == 9


def test_schedule_rejects_cycles_and_missing_dependency_targets():
    _, cycle_errors, _ = schedule([row("A", 1, ["B"]), row("B", 1, ["A"])])
    _, missing_errors, _ = schedule([row("A", 1, ["retired-task"])])
    assert any("Dependency cycle" in message for message in cycle_errors)
    assert any("missing or retired" in message for message in missing_errors)
