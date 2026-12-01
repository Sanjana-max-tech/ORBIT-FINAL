"""Compatibility adapter for enterprise architectural drivers.

Converts the Architecture Intelligence Engine's driver analysis
into ORBIT's existing ArchitectureDriver document contract.

Preserves requirement traceability and source provenance.

Does not approve architecture decisions or execute AI requests.
"""

import hashlib
import json

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.architecture import ArchitectureDriver

from app.intelligence.architecture_drivers import (
    ArchitecturalDriver,
    DriverAnalysisReport,
    DriverPriority,
    DriverSource,
)


ADAPTER_VERSION = "1.0.0"


# ============================================================
# 1. ERROR CONTRACT
# ============================================================


class ArchitectureDriverAdapterError(ValueError):

    pass


# ============================================================
# 2. BASE MODEL
# ============================================================


class AdapterModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. DRIVER PROVENANCE
# ============================================================


class DriverProvenance(AdapterModel):

    legacy_driver_id: str

    enterprise_driver_id: str

    source_type: str

    source_reference: str

    source_context_fingerprint: str

    source_analysis_fingerprint: str

    related_requirement_ids: tuple[str, ...] = ()

    evidence_references: tuple[str, ...] = ()

    categories: tuple[str, ...] = ()

    original_priority: str

    significance: str

    review_required: bool


# ============================================================
# 4. ADAPTER FINDINGS
# ============================================================


class AdapterFinding(AdapterModel):

    code: str

    message: str

    enterprise_driver_id: str | None = None

    review_required: bool = True


# ============================================================
# 5. ADAPTER RESULT
# ============================================================


class DriverAdapterResult(AdapterModel):

    version: str = ADAPTER_VERSION

    source_specification_id: int = Field(gt=0)

    source_specification_version: int = Field(ge=1)

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    source_analysis_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    drivers: tuple[ArchitectureDriver, ...]

    provenance: tuple[DriverProvenance, ...]

    findings: tuple[AdapterFinding, ...] = ()

    source_driver_count: int = Field(ge=0)

    adapted_driver_count: int = Field(ge=0)

    deferred_driver_ids: tuple[str, ...] = ()

    adapter_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    review_required: bool = True


# ============================================================
# 6. SERIALIZATION
# ============================================================


def canonical_json(value: Any) -> str:

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def fingerprint(value: Any) -> str:

    return hashlib.sha256(
        canonical_json(value).encode("utf-8")
    ).hexdigest()


# ============================================================
# 7. REQUIREMENT REFERENCE VALIDATION
# ============================================================


def validate_requirement_references(
    driver: ArchitecturalDriver,
    valid_requirement_ids: set[str],
) -> None:

    related_ids = driver.related_requirement_ids

    if len(related_ids) != len(set(related_ids)):

        raise ArchitectureDriverAdapterError(
            f"Duplicate requirement references in "
            f"{driver.driver_id}."
        )

    unknown_ids = (
        set(related_ids) - valid_requirement_ids
    )

    if unknown_ids:

        raise ArchitectureDriverAdapterError(
            f"Unknown requirement references in "
            f"{driver.driver_id}: "
            f"{', '.join(sorted(unknown_ids))}"
        )

    for evidence in driver.evidence:

        unknown_evidence_ids = (

            set(evidence.related_requirement_ids)

            - valid_requirement_ids
        )

        if unknown_evidence_ids:

            raise ArchitectureDriverAdapterError(
                f"Invalid evidence references in "
                f"{driver.driver_id}."
            )


# ============================================================
# 8. LEGACY IDENTIFIER GENERATION
# ============================================================


def build_legacy_driver_id(
    driver: ArchitecturalDriver,
) -> str:
    """Generate a deterministic compatibility identifier."""

    if (

        driver.source_type == DriverSource.REQUIREMENT

        and len(driver.related_requirement_ids) == 1
    ):

        requirement_id = (
            driver.related_requirement_ids[0]
        )

        return f"DRV-{requirement_id}"

    identifier = fingerprint({

        "enterprise_driver_id": driver.driver_id,

        "source_type": driver.source_type.value,

        "source_reference": driver.source_reference,
    })

    return f"DRV-ENT-{identifier[:20].upper()}"


# ============================================================
# 9. PRIORITY CONVERSION
# ============================================================


def convert_priority(
    priority: DriverPriority,
) -> str:
    """Preserve explicit priorities.

    Unspecified priorities must be resolved separately.
    """

    mapping = {

        DriverPriority.CRITICAL: "critical",

        DriverPriority.HIGH: "high",

        DriverPriority.MEDIUM: "medium",

        DriverPriority.LOW: "low",
    }

    if priority not in mapping:

        raise ArchitectureDriverAdapterError(
            "Unspecified driver priority cannot be "
            "silently converted into an approved priority."
        )

    return mapping[priority]


# ============================================================
# 10. ARCHITECTURAL IMPLICATIONS
# ============================================================


def build_architectural_implications(
    driver: ArchitecturalDriver,
) -> str:

    sections = []

    if driver.architectural_implications:

        sections.append(

            "Architectural implications: "

            + "; ".join(
                driver.architectural_implications
            )
        )

    if driver.decision_questions:

        sections.append(

            "Decision questions: "

            + "; ".join(
                driver.decision_questions
            )
        )

    if driver.review_required:

        sections.append(
            "Architectural review is required."
        )

    if not sections:

        return (
            "Architectural implications require "
            "further evaluation."
        )

    return "\n\n".join(sections)


# ============================================================
# 11. REQUIREMENT CONSTRAINT EXTRACTION
# ============================================================


def collect_requirement_constraints(
    driver: ArchitecturalDriver,
    requirement_constraints: dict[str, list[str]],
) -> list[str]:
    """Collect constraints supplied by the trusted caller."""

    constraints = []

    seen = set()

    for requirement_id in driver.related_requirement_ids:

        values = requirement_constraints.get(
            requirement_id,
            [],
        )

        for value in values:

            if not isinstance(value, str):

                raise ArchitectureDriverAdapterError(
                    "Requirement constraints must be strings."
                )

            normalized = value.strip()

            if not normalized:

                continue

            if normalized not in seen:

                constraints.append(normalized)

                seen.add(normalized)

    if driver.source_type == DriverSource.CONSTRAINT:

        description = driver.description.strip()

        if description and description not in seen:

            constraints.append(description)

    return constraints


# ============================================================
# 12. SINGLE DRIVER CONVERSION
# ============================================================


def adapt_architectural_driver(
    driver: ArchitecturalDriver,
    *,
    valid_requirement_ids: set[str],
    requirement_constraints: dict[str, list[str]],
) -> ArchitectureDriver:

    validate_requirement_references(

        driver,

        valid_requirement_ids,
    )

    legacy_driver_id = build_legacy_driver_id(
        driver
    )

    priority = convert_priority(
        driver.priority
    )

    name = driver.name.strip()

    if not name:

        raise ArchitectureDriverAdapterError(
            "Architecture driver name cannot be empty."
        )

    # The existing architecture generator limits
    # driver names to 200 characters.

    name = name[:200]

    return ArchitectureDriver(

        id=legacy_driver_id,

        name=name,

        description=driver.description,

        priority=priority,

        related_requirement_ids=list(
            driver.related_requirement_ids
        ),

        constraints=collect_requirement_constraints(

            driver,

            requirement_constraints,
        ),

        implications=build_architectural_implications(
            driver
        ),
    )


# ============================================================
# 13. PROVENANCE GENERATION
# ============================================================


def build_driver_provenance(
    driver: ArchitecturalDriver,
    legacy_driver: ArchitectureDriver,
    report: DriverAnalysisReport,
) -> DriverProvenance:

    return DriverProvenance(

        legacy_driver_id=legacy_driver.id,

        enterprise_driver_id=driver.driver_id,

        source_type=driver.source_type.value,

        source_reference=driver.source_reference,

        source_context_fingerprint=(
            report.source_context_fingerprint
        ),

        source_analysis_fingerprint=(
            report.analysis_fingerprint
        ),

        related_requirement_ids=(
            driver.related_requirement_ids
        ),

        evidence_references=tuple(

            dict.fromkeys(

                evidence.source_reference

                for evidence in driver.evidence
            )
        ),

        categories=tuple(

            category.value

            for category in driver.categories
        ),

        original_priority=driver.priority.value,

        significance=driver.significance.value,

        review_required=driver.review_required,
    )


# ============================================================
# 14. SOURCE REPORT VALIDATION
# ============================================================


def validate_source_report(
    report: DriverAnalysisReport,
    valid_requirement_ids: set[str],
) -> None:

    driver_ids = [

        driver.driver_id

        for driver in report.drivers
    ]

    if len(driver_ids) != len(set(driver_ids)):

        raise ArchitectureDriverAdapterError(
            "Source driver report contains "
            "duplicate driver identifiers."
        )

    for driver in report.drivers:

        validate_requirement_references(

            driver,

            valid_requirement_ids,
        )


# ============================================================
# 15. COMPLETE DRIVER REPORT ADAPTATION
# ============================================================


def adapt_architectural_drivers(
    report: DriverAnalysisReport,
    *,
    valid_requirement_ids: set[str],
    requirement_constraints: dict[str, list[str]] | None = None,
) -> DriverAdapterResult:

    validate_source_report(

        report,

        valid_requirement_ids,
    )

    if requirement_constraints is None:

        requirement_constraints = {}

    unknown_constraint_ids = (

        set(requirement_constraints)

        - valid_requirement_ids
    )

    if unknown_constraint_ids:

        raise ArchitectureDriverAdapterError(
            "Constraint mapping references "
            "unknown requirements."
        )

    adapted_drivers = []

    provenance = []

    findings = []

    deferred_driver_ids = []

    used_legacy_ids = set()

    for driver in report.drivers:

        # Never invent a priority for an unspecified
        # architectural driver.

        if driver.priority == DriverPriority.UNSPECIFIED:

            deferred_driver_ids.append(
                driver.driver_id
            )

            findings.append(

                AdapterFinding(

                    code="UNSPECIFIED_DRIVER_PRIORITY",

                    message=(
                        "Driver requires priority review "
                        "before legacy document conversion."
                    ),

                    enterprise_driver_id=driver.driver_id,
                )
            )

            continue

        legacy_driver = adapt_architectural_driver(

            driver,

            valid_requirement_ids=valid_requirement_ids,

            requirement_constraints=requirement_constraints,
        )

        if legacy_driver.id in used_legacy_ids:

            raise ArchitectureDriverAdapterError(
                f"Legacy driver identifier collision: "
                f"{legacy_driver.id}"
            )

        used_legacy_ids.add(
            legacy_driver.id
        )

        adapted_drivers.append(
            legacy_driver
        )

        provenance.append(

            build_driver_provenance(

                driver,

                legacy_driver,

                report,
            )
        )

        if driver.review_required:

            findings.append(

                AdapterFinding(

                    code="DRIVER_REVIEW_REQUIRED",

                    message=(
                        "Converted driver still requires "
                        "architectural review."
                    ),

                    enterprise_driver_id=driver.driver_id,
                )
            )

    if not adapted_drivers:

        findings.append(

            AdapterFinding(

                code="NO_ADAPTED_DRIVERS",

                message=(
                    "No enterprise drivers were eligible "
                    "for legacy document conversion."
                ),
            )
        )

    if (

        len(adapted_drivers)

        + len(deferred_driver_ids)

        != len(report.drivers)
    ):

        raise ArchitectureDriverAdapterError(
            "Driver adaptation coverage mismatch."
        )

    adapter_fingerprint = fingerprint({

        "version": ADAPTER_VERSION,

        "source_analysis_fingerprint": (
            report.analysis_fingerprint
        ),

        "drivers": [

            driver.model_dump(mode="json")

            for driver in adapted_drivers
        ],

        "provenance": [

            item.model_dump(mode="json")

            for item in provenance
        ],

        "deferred_driver_ids": deferred_driver_ids,

        "findings": [

            item.model_dump(mode="json")

            for item in findings
        ],
    })

    return DriverAdapterResult(

        source_specification_id=(
            report.source_specification_id
        ),

        source_specification_version=(
            report.source_specification_version
        ),

        source_context_fingerprint=(
            report.source_context_fingerprint
        ),

        source_analysis_fingerprint=(
            report.analysis_fingerprint
        ),

        drivers=tuple(adapted_drivers),

        provenance=tuple(provenance),

        findings=tuple(findings),

        source_driver_count=len(
            report.drivers
        ),

        adapted_driver_count=len(
            adapted_drivers
        ),

        deferred_driver_ids=tuple(
            deferred_driver_ids
        ),

        adapter_fingerprint=adapter_fingerprint,

        review_required=(

            report.review_required

            or bool(findings)
        ),
    )


# ============================================================
# 16. ADAPTATION COMPLETENESS VALIDATION
# ============================================================


def require_complete_adaptation(
    result: DriverAdapterResult,
) -> DriverAdapterResult:
    """Reject incomplete conversion before document replacement."""

    if result.deferred_driver_ids:

        raise ArchitectureDriverAdapterError(
            "Architecture driver conversion is incomplete. "
            "Resolve deferred driver priorities first."
        )

    if not result.drivers:

        raise ArchitectureDriverAdapterError(
            "Architecture document requires eligible drivers."
        )

    if (

        result.adapted_driver_count

        != result.source_driver_count
    ):

        raise ArchitectureDriverAdapterError(
            "Not all source drivers were converted."
        )

    driver_ids = {

        driver.id

        for driver in result.drivers
    }

    provenance_ids = {

        item.legacy_driver_id

        for item in result.provenance
    }

    if driver_ids != provenance_ids:

        raise ArchitectureDriverAdapterError(
            "Architecture driver provenance is incomplete."
        )

    if len(driver_ids) != len(result.drivers):

        raise ArchitectureDriverAdapterError(
            "Duplicate adapted driver identifiers."
        )

    if len(provenance_ids) != len(result.provenance):

        raise ArchitectureDriverAdapterError(
            "Duplicate driver provenance records."
        )

    return result


# ============================================================
# 17. DOCUMENT COMPATIBILITY OUTPUT
# ============================================================


def build_document_drivers(
    result: DriverAdapterResult,
) -> list[ArchitectureDriver]:
    """Return complete drivers for the existing document schema."""

    require_complete_adaptation(
        result
    )

    return list(
        result.drivers
    )


# ============================================================
# 18. DOWNSTREAM PROVENANCE CONTEXT
# ============================================================


def build_driver_provenance_context(
    result: DriverAdapterResult,
) -> dict[str, Any]:

    return {

        "adapter_version": result.version,

        "adapter_fingerprint": (
            result.adapter_fingerprint
        ),

        "source_analysis_fingerprint": (
            result.source_analysis_fingerprint
        ),

        "source_context_fingerprint": (
            result.source_context_fingerprint
        ),

        "provenance": [

            item.model_dump(mode="json")

            for item in result.provenance
        ],

        "findings": [

            item.model_dump(mode="json")

            for item in result.findings
        ],

        "deferred_driver_ids": list(
            result.deferred_driver_ids
        ),

        "review_required": result.review_required,
    }


# ============================================================
# 19. ADAPTER SUMMARY
# ============================================================


def summarize_driver_adaptation(
    result: DriverAdapterResult,
) -> dict[str, Any]:

    return {

        "version": result.version,

        "specification_id": (
            result.source_specification_id
        ),

        "specification_version": (
            result.source_specification_version
        ),

        "source_driver_count": (
            result.source_driver_count
        ),

        "adapted_driver_count": (
            result.adapted_driver_count
        ),

        "deferred_driver_count": len(
            result.deferred_driver_ids
        ),

        "provenance_count": len(
            result.provenance
        ),

        "finding_count": len(
            result.findings
        ),

        "adapter_fingerprint": (
            result.adapter_fingerprint
        ),

        "review_required": result.review_required,
    }


# ============================================================
# 20. ENGINE DIAGNOSTICS
# ============================================================


def get_driver_adapter_summary() -> dict[str, Any]:

    return {

        "version": ADAPTER_VERSION,

        "target_contract": "ArchitectureDriver",

        "deterministic_conversion": True,

        "requirement_reference_validation": True,

        "constraint_preservation": True,

        "priority_preservation": True,

        "source_provenance": True,

        "identifier_collision_detection": True,

        "incomplete_conversion_detection": True,

        "unspecified_priority_deferred": True,

        "requires_ai_provider": False,

        "requires_database": False,

        "automatically_approves_drivers": False,
    }