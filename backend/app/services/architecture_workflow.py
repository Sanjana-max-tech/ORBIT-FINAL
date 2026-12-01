"""Source receipts and handoff rules shared by architecture, planning and MCP."""

import logging

from fastapi import HTTPException

from app.intelligence.architecture_assurance import (
    assess_architecture,
    summarize_architecture_assurance,
)

from app.intelligence.architecture_artifacts import diagrams_for

from app.intelligence.architecture_readiness import (
    architecture_scope,
    assess_design,
)

from app.models import (
    ArchitectureDesign,
    ProjectDecision,
)

from app.schemas.architecture import (
    ArchitectureDecision,
    ArchitectureDocument,
    ArchitectureIssue,
)

from app.services.architecture_generation import (
    SELECTED_ORIGINS,
    _source_technology_choices,
    approved_specification_record,
    architectural_drivers,
    source_requirements,
)

from app.services.requirements_engineering import (
    fingerprint,
    source_for,
    workspace_state,
)

from app.services.intake import confirmed_intake


logger = logging.getLogger(__name__)


# ============================================================
# 1. APPROVED REQUIREMENTS
# ============================================================


def approved_requirements(analysis):

    return source_requirements(
        analysis.analysis_result
    )


# ============================================================
# 2. ARCHITECTURE SOURCE RECEIPT
# ============================================================


def source_receipt(analysis):

    result = analysis.analysis_result

    engineering = result.get("engineering") or {}

    context = engineering.get("approved_context") or {}

    technical = (
        result["specification"].get("technical_specification")
        or {}
    )

    requirements = approved_requirements(analysis)

    traces = {
        item["code"]: item
        for item in engineering.get("traceability", [])
    }

    return {

        "specification_id": analysis.id,

        "specification_version": analysis.analysis_version,

        "specification_fingerprint": fingerprint(result),

        "requirement_fingerprint": (
            engineering.get("digest")
            or fingerprint(requirements)
        ),

        "intake_version": result.get("intake_version"),

        "intelligence_report_version": result.get(
            "intelligence_report_version"
        ),

        "risk_ids": sorted(
            item["id"]
            for item in context.get("risk_register", [])
            if item.get("id")
        ),

        "confirmed_dependencies": {

            item["id"]: item["name"]

            for item in context.get("dependencies", [])

            if item.get("id")
            and item.get("confirmed")
        },

        "technology_constraints": [

            item["description"]

            for item in technical.get("constraints", [])

            if item.get("description")
            and item.get("origin") in SELECTED_ORIGINS
        ],

        "deployment_constraints": [

            item["description"]

            for item in technical.get("deployment", [])

            if item.get("description")
            and item.get("origin") in SELECTED_ORIGINS
        ],

        "requirement_sources": {

            code: {

                "objectives": [

                    ref["id"]

                    for ref in traces.get(
                        code, {}
                    ).get("references", [])

                    if ref.get("kind") == "objective"
                ],

                "evidence": list(

                    traces.get(
                        code, {}
                    ).get("linked_ids", [])
                ),

                "depends_on": list(

                    traces.get(
                        code, {}
                    ).get("dependencies", [])
                ),
            }

            for code in requirements
        },
    }


# ============================================================
# 3. ARCHITECTURE PREPARATION
# ============================================================


def prepare_design(
    db,
    project,
    analysis,
    document,
):

    # Work on a copy instead of modifying the original document.

    document = document.model_copy(deep=True)

    if project.intake_revision is not None:

        _, unresolved = architectural_drivers(
            analysis.analysis_result
        )

        document.design_assumptions = list(

            dict.fromkeys([

                *document.design_assumptions,

                *unresolved,
            ])
        )

        # Authoritative decisions must come from persisted,
        # approved project decisions.

        decisions = (

            db.query(ProjectDecision)

            .filter_by(
                project_id=project.id,
                approval_status="approved",
            )

            .all()
        )

        trusted = [

            item

            for item in decisions

            if item.decision_type in {
                "architecture",
                "technology",
            }
        ]

        trusted_ids = {

            f"ADR-USER-{item.id}"

            for item in trusted
        }

        # AI-generated decisions cannot approve themselves.

        for decision in document.decisions:

            decision.decision_source = "ai_proposal"

            decision.status = "proposed"

        document.decisions = [

            item

            for item in document.decisions

            if item.decision_id not in trusted_ids
        ]

        requirements = approved_requirements(analysis)

        # Restore trusted project decisions.

        for item in sorted(
            trusted,
            key=lambda decision: decision.id,
        ):

            document.decisions.append(

                ArchitectureDecision(

                    decision_id=f"ADR-USER-{item.id}",

                    title=item.description[:255],

                    decision=item.description,

                    context=(
                        item.reason
                        or "Approved project decision."
                    ),

                    rationale=item.reason or "",

                    consequences=(
                        [item.impact]
                        if item.impact
                        else []
                    ),

                    related_requirement_ids=[

                        code

                        for code in (
                            item.related_requirement_codes
                            or []
                        )

                        if code in requirements
                    ],

                    status="accepted",

                    decision_source="user_decision",
                )
            )

        # Preserve authoritative technology selections.

        selected, inherited = _source_technology_choices(

            analysis.analysis_result["specification"],

            [],
        )

        document.technology.user_selected = selected

        document.technology.inherited = inherited

    scope = architecture_scope(

        approved_requirements(analysis),

        analysis.analysis_result["specification"],
    )

    # Preserve the existing production diagram generator.

    if (

        project.intake_revision is not None

        or any(scope.values())

        or not document.diagrams
    ):

        document.diagrams = diagrams_for(document)

        document.database.diagram_source = next(

            (

                item.source

                for item in document.diagrams

                if item.diagram_type == "database"
            ),

            "",
        )

    return document


# ============================================================
# 4. ARCHITECTURE EVALUATION
# ============================================================


def evaluate_design(
    project,
    analysis,
    document,
    *,
    sections=None,
):

    # --------------------------------------------------------
    # Step 1: Create the authoritative source receipt.
    # --------------------------------------------------------

    receipt = source_receipt(analysis)

    receipt["design_fingerprint"] = fingerprint(

        document.model_dump(mode="json")
    )

    requirements = approved_requirements(analysis)

    specification = analysis.analysis_result[
        "specification"
    ]

    scope = architecture_scope(
        requirements,
        specification,
    )

    # --------------------------------------------------------
    # Step 2: Execute existing architecture validation.
    # --------------------------------------------------------

    validation = assess_design(

        document,

        receipt,

        requirements,

        managed=project.intake_revision is not None,

        scope=scope,

        approved_roles=(
            specification.get("user_roles")
            or []
        ),
    )

    # --------------------------------------------------------
    # Step 3: Validate architecture generation sections.
    # --------------------------------------------------------

    if sections:

        validation.source[
            "generation_sections"
        ] = sections

        for name, section in sections.items():

            status = section["status"]

            if status != "completed":

                attempts = section.get(
                    "attempts",
                    [],
                )

                reason = (

                    attempts[-1]["category"]

                    if attempts

                    else ", ".join(

                        section.get("blocked_by", [])
                    )
                )

                validation.errors.append(

                    ArchitectureIssue(

                        code=f"architecture_section_{status}",

                        path=name,

                        message=(

                            f"The {name} section is "

                            f"{status.replace('_', ' ')} "

                            f"({reason})."
                        ),
                    )
                )

            elif issues := [

                issue

                for attempt in section["attempts"]

                if attempt["status"] == "success"

                for issue in attempt.get("issues", [])
            ]:

                validation.warnings.append(

                    ArchitectureIssue(

                        code=(
                            "architecture_section_links_rejected"
                        ),

                        path=name,

                        severity="WARNING",

                        message=(

                            f"The {name} section omitted "

                            f"{len(issues)} invalid links."
                        ),

                        requirement_ids=sorted(

                            {

                                code

                                for issue in issues

                                for code in issue.get(
                                    "requirement_ids",
                                    [],
                                )
                            }

                            & requirements.keys()
                        ),
                    )
                )

        validation.ready_for_review = (
            not validation.errors
        )

    # --------------------------------------------------------
    # Step 4: NEW — Enterprise structural assurance.
    # --------------------------------------------------------

    # Initially run in diagnostic-only mode.
    #
    # Existing approval and planning rules remain authoritative
    # until the new assurance rules are calibrated against
    # real ORBIT projects.

    try:

        assurance = assess_architecture(

            document,

            project_id=project.id,

            specification_id=analysis.id,

            specification_version=(
                analysis.analysis_version
            ),

            approved_requirement_ids=set(
                requirements
            ),
        )

        validation.source["architecture_assurance"] = {

            **summarize_architecture_assurance(
                assurance
            ),

            "mode": "diagnostic_only",

            "findings": [

                item.model_dump(mode="json")

                for item in assurance.findings
            ],
        }

    except Exception:

        # Assurance failure must be recorded.
        # Existing production validation remains unchanged
        # during the shadow-evaluation phase.

        logger.exception(

            "Architecture assurance failed for project %s",

            project.id,
        )

        validation.source["architecture_assurance"] = {

            "mode": "diagnostic_only",

            "status": "evaluation_failed",

            "human_review_required": True,
        }

    # --------------------------------------------------------
    # Step 5: Return the existing validation contract.
    # --------------------------------------------------------

    return validation


# ============================================================
# 5. ARCHITECTURE SOURCE FRESHNESS
# ============================================================


def receipt_is_current(
    row,
    source,
):

    if (

        source is None

        or row.source_specification_id != source.id
    ):

        return False

    receipt = (

        (row.validation_results or {}).get("source")

        or {}
    )

    expected = source_receipt(source)

    return (

        all(

            receipt.get(key) == value

            for key, value in expected.items()
        )

        and receipt.get("design_fingerprint")

        == fingerprint(row.architecture_content)
    )


# ============================================================
# 6. PROJECT CHANGE CONTEXT
# ============================================================


def change_context(
    db,
    project,
):

    if project.intake_revision is None:

        return {}

    try:

        intake, report = source_for(
            db,
            project,
        )

    except HTTPException as exc:

        if exc.status_code != 409:

            raise

        intake = confirmed_intake(

            db,

            project,

            required=False,
        )

        report = None

    state = workspace_state(

        db,

        project,

        intake,

        report,

        history=False,
    )

    return {

        **state,

        "intake_version": (

            intake.version

            if intake

            else None
        ),
    }


# ============================================================
# 7. ARCHITECTURE CHANGE IMPACT ANALYSIS
# ============================================================


def change_impact(
    row,
    previous,
    current,
    source_current,
):

    if (

        not current

        or source_current

        or previous is None
    ):

        return {}

    original = previous.analysis_result or {}

    old_signatures = (

        original.get("engineering") or {}

    ).get("signatures", {})

    new_signatures = current["signatures"]

    added = sorted(

        new_signatures.keys()

        - old_signatures.keys()
    )

    removed = sorted(

        old_signatures.keys()

        - new_signatures.keys()
    )

    changed = sorted(

        code

        for code in (

            old_signatures.keys()

            & new_signatures.keys()
        )

        if old_signatures[code]

        != new_signatures[code]
    )

    source_changed = any(

        original.get(key) != current.get(key)

        for key in (

            "intake_version",

            "intelligence_report_version",
        )
    )

    traces = (

        (row.validation_results or {}).get(
            "traceability"
        )

        or {}
    )

    groups = (

        "drivers",

        "modules",

        "components",

        "apis",

        "entities",

        "security_controls",

        "integrations",

        "runtime_services",

        "operational_controls",

        "decisions",
    )

    review_codes = (

        set(changed + removed)

        | (

            traces.keys()

            if source_changed

            else set()
        )
    )

    impacted = {

        group: sorted({

            identifier

            for code in review_codes

            for identifier in traces.get(

                code,

                {},

            ).get(group, [])
        })

        for group in groups
    }

    return {

        "added": added,

        "removed": removed,

        "changed": changed,

        "source_changed": source_changed,

        "affected": impacted,
    }


# ============================================================
# 8. APPROVED ARCHITECTURE FOR PROJECT PLANNING
# ============================================================


def approved_planning_design(
    db,
    project,
    *,
    specification_id=None,
):

    managed = (
        project.intake_revision is not None
    )

    source = approved_specification_record(

        db,

        project.id,

        None if managed else specification_id,
    )

    if (

        source is None

        or (

            specification_id is not None

            and source.id != specification_id
        )
    ):

        return source, None

    design = (

        db.query(ArchitectureDesign)

        .filter_by(

            project_id=project.id,

            source_specification_id=source.id,

            status="approved",
        )

        .order_by(

            ArchitectureDesign.architecture_version.desc()
        )

        .first()
    )

    if managed and design is not None:

        if (

            not receipt_is_current(design, source)

            or not evaluate_design(

                project,

                source,

                ArchitectureDocument.model_validate(

                    design.architecture_content
                ),

            ).ready_for_review
        ):

            return source, None

    return source, design


# ============================================================
# 9. ARCHITECTURE-TO-PLANNING HANDOFF RECEIPT
# ============================================================


def planning_receipt(
    design,
    *,
    include_design=False,
):

    receipt = {

        "architecture_id": design.id,

        "architecture_version": (
            design.architecture_version
        ),

        "source_specification_id": (
            design.source_specification_id
        ),

        "source": (

            (design.validation_results or {}).get(
                "source"
            )

            or {}
        ),

        "traceability": (

            (design.validation_results or {}).get(
                "traceability"
            )

            or {}
        ),
    }

    if include_design:

        receipt["design"] = (
            design.architecture_content
        )

    return receipt