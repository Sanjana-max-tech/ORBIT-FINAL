"""Run expected-output checks against JSON-compatible model results."""
import json
from pathlib import Path
from typing import Any, Callable

DATASET = Path(__file__).with_name("dataset.json")


def load_cases(path: Path = DATASET) -> list[dict[str, Any]]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or any(not isinstance(case, dict) for case in cases):
        raise ValueError("Evaluation dataset must be a JSON array of cases")
    return cases


def _lookup(value: Any, path: str) -> Any:
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def evaluate_cases(cases: list[dict[str, Any]], invoke: Callable[[dict[str, Any]], dict[str, Any]],
                   model_name: str = "unspecified") -> dict[str, Any]:
    results = []
    for case in cases:
        try:
            actual = invoke(case)
            if not isinstance(actual, dict):
                raise ValueError("Model output must be a JSON object")
            expected = case.get("expected", {})
            checks = {"domain": actual.get("domain") == expected.get("domain")}
            text = json.dumps(actual, ensure_ascii=False).casefold()
            checks["terms"] = all(str(term).casefold() in text for term in expected.get("terms", []))
            results.append({"case_id": case["id"], "status": "passed" if all(checks.values()) else "failed",
                            "checks": checks, "failure_category": None if all(checks.values()) else "quality_assertion"})
        except Exception as exc:
            results.append({"case_id": case.get("id"), "status": "error", "checks": {},
                            "failure_category": type(exc).__name__})
    total = len(results)
    passed = sum(row["status"] == "passed" for row in results)
    return {"model": model_name, "total": total, "passed": passed, "failed": total - passed,
            "accuracy": passed / total if total else 0.0, "results": results,
            "semantic_metrics_are_estimates": True}


def compare_models(cases: list[dict[str, Any]], providers: dict[str, Callable]) -> dict[str, Any]:
    return {name: evaluate_cases(cases, invoke, model_name=name) for name, invoke in providers.items()}


if __name__ == "__main__":
    cases = load_cases()
    print(json.dumps({"dataset_cases": len(cases), "domains": sorted({x["domain"] for x in cases}),
                      "live_model_run": False}, indent=2))
