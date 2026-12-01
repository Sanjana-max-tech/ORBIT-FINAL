from collections.abc import Iterable, Mapping


KNOWN_HISTORICAL_ORIGINS = {"user_text", "llm_explicit"}


def _normalize(value: str | None) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.casefold().split())


def recover_legacy_origin(
    requirement_title: str,
    requirement_description: str,
    prior_analysis_results: Iterable[Mapping],
) -> str:
    """Recover origin only when matching analysis history agrees; otherwise unknown."""
    title = _normalize(requirement_title)
    description = _normalize(requirement_description)
    matches = []

    for result in prior_analysis_results:
        if not isinstance(result, Mapping):
            continue
        requirements = result.get("requirements", [])
        if not isinstance(requirements, list):
            continue
        for item in requirements:
            if not isinstance(item, Mapping):
                continue
            if _normalize(item.get("title")) != title:
                continue
            if _normalize(item.get("description")) != description:
                continue
            matches.append(item.get("origin"))

    if not matches or any(origin not in KNOWN_HISTORICAL_ORIGINS for origin in matches):
        return "unknown"
    if len(set(matches)) != 1:
        return "unknown"
    return matches[0]
