"""Architecture visualization quality validation for ORBIT.

Validates canonical architecture graphs, visualization artifacts
and calculated layouts before frontend consumption.

Structural readiness does not establish architecture approval
or successful browser rendering.
"""

import hashlib
import json
import math
import time

from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
)

from app.schemas.canonical_architecture import (
    CanonicalArchitectureModel,
)

from app.intelligence.canonical_architecture_builder import (
    canonical_model_fingerprint,
)

from app.intelligence.architecture_visualization import (
    ArchitectureVisualizationArtifact,
    ArchitectureVisualizationError,
    validate_visualization_consistency,
)

from app.intelligence.architecture_layout import (
    ArchitectureLayout,
    LayoutError,
    validate_layout_consistency,
    detect_node_collisions,
    rectangles_overlap,
    node_rectangle,
)


VALIDATOR_VERSION = "1.0.0"


# ============================================================
# 1. VALIDATION CLASSIFICATIONS
# ============================================================


class ValidationSeverity(str, Enum):

    BLOCKER = "blocker"
    WARNING = "warning"
    INFORMATION = "information"


class ValidationDomain(str, Enum):

    SOURCE = "source"
    COMPLETENESS = "completeness"
    RELATIONSHIPS = "relationships"
    LAYOUT = "layout"
    BOUNDARIES = "boundaries"
    READABILITY = "readability"
    TRACEABILITY = "traceability"
    RENDERING = "rendering"
    GOVERNANCE = "governance"


class ValidationStatus(str, Enum):

    BLOCKED = "blocked"
    REVIEW_REQUIRED = "review_required"
    STRUCTURALLY_READY = "structurally_ready"


class VisualizationValidationError(ValueError):

    pass


# ============================================================
# 2. BASE MODEL
# ============================================================


class ValidationModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )


# ============================================================
# 3. VALIDATION CONFIGURATION
# ============================================================


class ValidationConfiguration(ValidationModel):

    maximum_recommended_nodes: int = Field(
        default=40,
        ge=1,
    )

    maximum_recommended_edges: int = Field(
        default=80,
        ge=1,
    )

    maximum_node_degree: int = Field(
        default=12,
        ge=1,
    )

    maximum_canvas_width: int = Field(
        default=10000,
        ge=320,
    )

    maximum_canvas_height: int = Field(
        default=10000,
        ge=240,
    )

    require_layout: bool = True

    require_mermaid: bool = False

    check_boundary_intrusions: bool = True

    check_requirement_references: bool = True


# ============================================================
# 4. VALIDATION FINDING
# ============================================================


class VisualizationValidationFinding(ValidationModel):

    code: str

    domain: ValidationDomain

    severity: ValidationSeverity

    message: str

    recommendation: str = ""

    related_element_ids: tuple[str, ...] = ()

    related_relationship_ids: tuple[str, ...] = ()

    related_boundary_ids: tuple[str, ...] = ()


# ============================================================
# 5. VISUALIZATION METRICS
# ============================================================


class VisualizationMetrics(ValidationModel):

    expected_nodes: int = 0

    actual_nodes: int = 0

    expected_relationships: int = 0

    rendered_relationships: int = 0

    intentionally_omitted_relationships: int = 0

    isolated_nodes: int = 0

    maximum_node_degree: int = 0

    node_collisions: int = 0

    boundary_intrusions: int = 0

    canvas_width: float | None = None

    canvas_height: float | None = None

    mermaid_available: bool = False

    layout_available: bool = False

    node_preservation_percentage: float = Field(
        default=0,
        ge=0,
        le=100,
    )

    relationship_preservation_percentage: float = Field(
        default=0,
        ge=0,
        le=100,
    )


# ============================================================
# 6. VALIDATION REPORT
# ============================================================


class VisualizationValidationReport(ValidationModel):

    version: str = VALIDATOR_VERSION

    model_id: str

    view_id: str

    artifact_id: str

    canonical_fingerprint: str

    visualization_fingerprint: str

    layout_fingerprint: str | None = None

    validation_fingerprint: str

    metrics: VisualizationMetrics

    findings: tuple[
        VisualizationValidationFinding, ...
    ] = ()

    processing_time_ms: float = Field(ge=0)

    @computed_field
    @property
    def blocker_count(self) -> int:

        return sum(
            finding.severity == ValidationSeverity.BLOCKER
            for finding in self.findings
        )

    @computed_field
    @property
    def warning_count(self) -> int:

        return sum(
            finding.severity == ValidationSeverity.WARNING
            for finding in self.findings
        )

    @computed_field
    @property
    def information_count(self) -> int:

        return sum(
            finding.severity == ValidationSeverity.INFORMATION
            for finding in self.findings
        )

    @computed_field
    @property
    def status(self) -> ValidationStatus:

        if self.blocker_count:

            return ValidationStatus.BLOCKED

        if self.warning_count:

            return ValidationStatus.REVIEW_REQUIRED

        return ValidationStatus.STRUCTURALLY_READY

    @computed_field
    @property
    def eligible_for_frontend_preview(self) -> bool:

        return self.blocker_count == 0

    @computed_field
    @property
    def browser_rendering_verified(self) -> bool:

        return False

    @computed_field
    @property
    def human_review_required(self) -> bool:

        return True


# ============================================================
# 7. SERIALIZATION
# ============================================================


def fingerprint(value: Any) -> str:

    serialized = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def calculate_percentage(
    actual: int,
    expected: int,
) -> float:

    if expected == 0:

        return 100.0 if actual == 0 else 0.0

    return round(
        min(actual / expected, 1.0) * 100,
        2,
    )


# ============================================================
# 8. FINDING CREATION
# ============================================================


def create_finding(
    code: str,
    domain: ValidationDomain,
    severity: ValidationSeverity,
    message: str,
    recommendation: str = "",
    *,
    element_ids=(),
    relationship_ids=(),
    boundary_ids=(),
) -> VisualizationValidationFinding:

    return VisualizationValidationFinding(
        code=code,
        domain=domain,
        severity=severity,
        message=message,
        recommendation=recommendation,
        related_element_ids=tuple(
            sorted(set(element_ids))
        ),
        related_relationship_ids=tuple(
            sorted(set(relationship_ids))
        ),
        related_boundary_ids=tuple(
            sorted(set(boundary_ids))
        ),
    )


# ============================================================
# 9. SOURCE INTEGRITY VALIDATION
# ============================================================


def validate_source_integrity(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    graph = artifact.graph

    try:

        validate_visualization_consistency(
            graph,
            model,
        )

    except ArchitectureVisualizationError as error:

        findings.append(
            create_finding(
                "CANONICAL_SOURCE_MISMATCH",
                ValidationDomain.SOURCE,
                ValidationSeverity.BLOCKER,
                str(error),
                "Regenerate the visualization from the current model.",
            )
        )

    expected_fingerprint = fingerprint({
        "version": artifact.version,
        "graph": graph.model_dump(mode="json"),
        "mermaid_source": artifact.mermaid_source,
    })

    if expected_fingerprint != artifact.visualization_fingerprint:

        findings.append(
            create_finding(
                "VISUALIZATION_FINGERPRINT_MISMATCH",
                ValidationDomain.SOURCE,
                ValidationSeverity.BLOCKER,
                "Visualization content differs from its fingerprint.",
                "Regenerate the visualization artifact.",
            )
        )

    return findings


# ============================================================
# 10. ELEMENT COMPLETENESS
# ============================================================


def validate_element_completeness(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    graph = artifact.graph

    view = next(
        (
            item
            for item in model.views
            if item.view_id == graph.view_id
        ),
        None,
    )

    if view is None:

        return [
            create_finding(
                "UNKNOWN_ARCHITECTURE_VIEW",
                ValidationDomain.COMPLETENESS,
                ValidationSeverity.BLOCKER,
                "Visualization references an unknown architecture view.",
            )
        ]

    expected = set(view.element_ids)

    actual = {
        node.source_element_id
        for node in graph.nodes
    }

    missing = expected - actual

    unexpected = actual - expected

    if missing:

        findings.append(
            create_finding(
                "MISSING_ARCHITECTURE_ELEMENTS",
                ValidationDomain.COMPLETENESS,
                ValidationSeverity.BLOCKER,
                "Architecture elements are missing from the visualization.",
                "Restore every element declared in the architecture view.",
                element_ids=missing,
            )
        )

    if unexpected:

        findings.append(
            create_finding(
                "UNEXPECTED_ARCHITECTURE_ELEMENTS",
                ValidationDomain.COMPLETENESS,
                ValidationSeverity.BLOCKER,
                "Visualization contains undeclared architecture elements.",
                "Remove elements outside the selected view.",
                element_ids=unexpected,
            )
        )

    if not graph.nodes:

        findings.append(
            create_finding(
                "EMPTY_VISUALIZATION",
                ValidationDomain.COMPLETENESS,
                ValidationSeverity.BLOCKER,
                "Architecture visualization contains no nodes.",
            )
        )

    return findings


# ============================================================
# 11. RELATIONSHIP VALIDATION
# ============================================================


def validate_relationships(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    graph = artifact.graph

    relationship_index = {
        item.relationship_id: item
        for item in model.relationships
    }

    for edge in graph.edges:

        source = relationship_index.get(
            edge.source_relationship_id
        )

        if source is None:

            findings.append(
                create_finding(
                    "UNKNOWN_RELATIONSHIP",
                    ValidationDomain.RELATIONSHIPS,
                    ValidationSeverity.BLOCKER,
                    "Visualization contains an unknown relationship.",
                    relationship_ids=(
                        edge.source_relationship_id,
                    ),
                )
            )

            continue

        if edge.description != source.description:

            findings.append(
                create_finding(
                    "RELATIONSHIP_DESCRIPTION_CHANGED",
                    ValidationDomain.RELATIONSHIPS,
                    ValidationSeverity.BLOCKER,
                    "Relationship description differs from the canonical model.",
                    relationship_ids=(
                        source.relationship_id,
                    ),
                )
            )

        if (
            edge.protocol != source.protocol
            or edge.communication_mode
            != source.communication_mode.value
            or set(edge.data_exchanged)
            != set(source.data_exchanged)
        ):

            findings.append(
                create_finding(
                    "RELATIONSHIP_METADATA_CHANGED",
                    ValidationDomain.RELATIONSHIPS,
                    ValidationSeverity.BLOCKER,
                    "Relationship communication metadata was modified.",
                    relationship_ids=(
                        source.relationship_id,
                    ),
                )
            )

    return findings


# ============================================================
# 12. NODE METADATA VALIDATION
# ============================================================


def validate_node_metadata(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    element_index = {
        element.element_id: element
        for element in model.elements
    }

    for node in artifact.graph.nodes:

        element = element_index.get(
            node.source_element_id
        )

        if element is None:

            continue

        if (
            node.element_type != element.element_type.value
            or node.layer != element.layer.value
            or node.external != element.external
            or node.sensitivity != element.sensitivity.value
            or node.criticality != element.criticality.value
            or node.description != element.description
            or node.parent_element_id != element.parent_element_id
            or set(node.technologies) != set(element.technologies)
            or set(node.responsibilities) != set(element.responsibilities)
        ):

            findings.append(
                create_finding(
                    "ELEMENT_METADATA_CHANGED",
                    ValidationDomain.COMPLETENESS,
                    ValidationSeverity.BLOCKER,
                    "Visualization changed canonical element metadata.",
                    element_ids=(element.element_id,),
                )
            )

    return findings


# ============================================================
# 13. REQUIREMENT TRACEABILITY
# ============================================================


def validate_requirement_traceability(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    elements = {
        element.element_id: element
        for element in model.elements
    }

    relationships = {
        relationship.relationship_id: relationship
        for relationship in model.relationships
    }

    for node in artifact.graph.nodes:

        source = elements.get(
            node.source_element_id
        )

        if source is None:

            continue

        if set(node.related_requirement_ids) != set(
            source.related_requirement_ids
        ):

            findings.append(
                create_finding(
                    "NODE_REQUIREMENT_TRACE_MISMATCH",
                    ValidationDomain.TRACEABILITY,
                    ValidationSeverity.BLOCKER,
                    "Node requirement references differ from the source.",
                    element_ids=(source.element_id,),
                )
            )

    for edge in artifact.graph.edges:

        source = relationships.get(
            edge.source_relationship_id
        )

        if source is None:

            continue

        if set(edge.related_requirement_ids) != set(
            source.related_requirement_ids
        ):

            findings.append(
                create_finding(
                    "EDGE_REQUIREMENT_TRACE_MISMATCH",
                    ValidationDomain.TRACEABILITY,
                    ValidationSeverity.BLOCKER,
                    "Relationship requirement references were changed.",
                    relationship_ids=(
                        source.relationship_id,
                    ),
                )
            )

    return findings


# ============================================================
# 14. BOUNDARY MEMBERSHIP VALIDATION
# ============================================================


def validate_boundary_membership(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
) -> list[VisualizationValidationFinding]:

    findings = []

    graph = artifact.graph

    source_boundaries = {
        boundary.boundary_id: boundary
        for boundary in model.boundaries
    }

    node_index = {
        node.node_id: node.source_element_id
        for node in graph.nodes
    }

    visible_elements = set(
        node_index.values()
    )

    view = next(
        (
            item
            for item in model.views
            if item.view_id == graph.view_id
        ),
        None,
    )

    if view is None:

        return findings

    for boundary in graph.boundaries:

        source = source_boundaries.get(
            boundary.source_boundary_id
        )

        if (
            source is None
            or boundary.source_boundary_id
            not in view.boundary_ids
        ):

            findings.append(
                create_finding(
                    "UNKNOWN_VISUALIZATION_BOUNDARY",
                    ValidationDomain.BOUNDARIES,
                    ValidationSeverity.BLOCKER,
                    "Visualization contains an undeclared boundary.",
                    boundary_ids=(boundary.boundary_id,),
                )
            )

            continue

        expected_members = (
            set(source.element_ids)
            & visible_elements
        )

        actual_members = {
            node_index[node_id]
            for node_id in boundary.node_ids
        }

        if expected_members != actual_members:

            findings.append(
                create_finding(
                    "BOUNDARY_MEMBERSHIP_CHANGED",
                    ValidationDomain.BOUNDARIES,
                    ValidationSeverity.BLOCKER,
                    "Boundary membership differs from the canonical model.",
                    boundary_ids=(boundary.boundary_id,),
                )
            )

    for node in graph.nodes:

        expected_boundaries = {
            boundary.boundary_id
            for boundary in graph.boundaries
            if node.node_id in boundary.node_ids
        }

        if expected_boundaries != set(node.boundary_ids):

            findings.append(
                create_finding(
                    "INCONSISTENT_NODE_BOUNDARIES",
                    ValidationDomain.BOUNDARIES,
                    ValidationSeverity.BLOCKER,
                    "Node boundary references are inconsistent.",
                    element_ids=(node.source_element_id,),
                )
            )

    expected_boundary_ids = {
        boundary_id
        for boundary_id in view.boundary_ids
        if set(source_boundaries[boundary_id].element_ids)
        & visible_elements
    }

    actual_boundary_ids = {
        boundary.source_boundary_id
        for boundary in graph.boundaries
    }

    if expected_boundary_ids - actual_boundary_ids:

        findings.append(
            create_finding(
                "BOUNDARIES_NOT_DISPLAYED",
                ValidationDomain.BOUNDARIES,
                ValidationSeverity.WARNING,
                "Some declared architecture boundaries are not displayed.",
                "Enable boundaries when reviewing architectural isolation.",
                boundary_ids=(
                    expected_boundary_ids - actual_boundary_ids
                ),
            )
        )

    return findings


# ============================================================
# 15. GRAPH READABILITY
# ============================================================


def inspect_readability(
    artifact: ArchitectureVisualizationArtifact,
    configuration: ValidationConfiguration,
) -> tuple[
    list[VisualizationValidationFinding],
    dict[str, int],
]:

    findings = []

    graph = artifact.graph

    degrees = {
        node.node_id: 0
        for node in graph.nodes
    }

    for edge in graph.edges:

        degrees[edge.source_node_id] += 1

        degrees[edge.target_node_id] += 1

    isolated_nodes = [
        node.source_element_id
        for node in graph.nodes
        if degrees[node.node_id] == 0
    ]

    maximum_degree = max(
        degrees.values(),
        default=0,
    )

    if len(graph.nodes) > configuration.maximum_recommended_nodes:

        findings.append(
            create_finding(
                "HIGH_NODE_COMPLEXITY",
                ValidationDomain.READABILITY,
                ValidationSeverity.WARNING,
                f"View contains {len(graph.nodes)} nodes.",
                "Split the architecture into smaller scoped views.",
            )
        )

    if len(graph.edges) > configuration.maximum_recommended_edges:

        findings.append(
            create_finding(
                "HIGH_RELATIONSHIP_COMPLEXITY",
                ValidationDomain.READABILITY,
                ValidationSeverity.WARNING,
                f"View contains {len(graph.edges)} relationships.",
                "Separate relationships by architectural concern.",
            )
        )

    if len(graph.nodes) > 1 and isolated_nodes:

        findings.append(
            create_finding(
                "ISOLATED_ARCHITECTURE_ELEMENTS",
                ValidationDomain.READABILITY,
                ValidationSeverity.WARNING,
                "Some elements have no visible relationships.",
                "Review view scope and source relationships.",
                element_ids=isolated_nodes,
            )
        )

    if maximum_degree > configuration.maximum_node_degree:

        findings.append(
            create_finding(
                "HIGH_NODE_CONNECTIVITY",
                ValidationDomain.READABILITY,
                ValidationSeverity.WARNING,
                "A node has a high number of visible connections.",
                "Consider focused dependency or integration views.",
            )
        )

    return findings, {
        "isolated_nodes": len(isolated_nodes),
        "maximum_node_degree": maximum_degree,
    }


# ============================================================
# 16. LAYOUT VALIDATION
# ============================================================


def validate_layout_geometry(
    artifact: ArchitectureVisualizationArtifact,
    layout: ArchitectureLayout | None,
    configuration: ValidationConfiguration,
) -> tuple[
    list[VisualizationValidationFinding],
    dict[str, Any],
]:

    findings = []

    metrics = {
        "node_collisions": 0,
        "boundary_intrusions": 0,
        "canvas_width": None,
        "canvas_height": None,
    }

    if layout is None:

        findings.append(
            create_finding(
                "LAYOUT_NOT_AVAILABLE",
                ValidationDomain.LAYOUT,
                (
                    ValidationSeverity.BLOCKER
                    if configuration.require_layout
                    else ValidationSeverity.INFORMATION
                ),
                "No calculated architecture layout is available.",
                "Generate node positions before interactive rendering.",
            )
        )

        return findings, metrics

    try:

        validate_layout_consistency(
            layout,
            artifact.graph,
        )

    except LayoutError as error:

        findings.append(
            create_finding(
                "LAYOUT_SOURCE_MISMATCH",
                ValidationDomain.LAYOUT,
                ValidationSeverity.BLOCKER,
                str(error),
                "Recalculate the architecture layout.",
            )
        )

    layout_payload = layout.model_dump(
        mode="json",
        exclude={"layout_fingerprint"},
    )

    if fingerprint(layout_payload) != layout.layout_fingerprint:

        findings.append(
            create_finding(
                "LAYOUT_FINGERPRINT_MISMATCH",
                ValidationDomain.SOURCE,
                ValidationSeverity.BLOCKER,
                "Layout content differs from its fingerprint.",
            )
        )

    collisions = detect_node_collisions(
        layout.nodes
    )

    metrics["node_collisions"] = len(collisions)

    metrics["canvas_width"] = layout.canvas.width

    metrics["canvas_height"] = layout.canvas.height

    node_index = {
        node.node_id: node.source_element_id
        for node in artifact.graph.nodes
    }

    for first, second in collisions:

        findings.append(
            create_finding(
                "NODE_COLLISION",
                ValidationDomain.LAYOUT,
                ValidationSeverity.BLOCKER,
                "Architecture nodes overlap.",
                element_ids=(
                    node_index.get(first, first),
                    node_index.get(second, second),
                ),
            )
        )

    if (
        layout.canvas.width > configuration.maximum_canvas_width
        or layout.canvas.height > configuration.maximum_canvas_height
    ):

        findings.append(
            create_finding(
                "EXCESSIVE_CANVAS_SIZE",
                ValidationDomain.READABILITY,
                ValidationSeverity.WARNING,
                "Architecture canvas exceeds recommended dimensions.",
                "Create smaller architecture views.",
            )
        )

    for node in layout.nodes:

        geometry = (
            node.position.x,
            node.position.y,
            node.dimensions.width,
            node.dimensions.height,
        )

        if not all(math.isfinite(value) for value in geometry):

            findings.append(
                create_finding(
                    "INVALID_NODE_GEOMETRY",
                    ValidationDomain.LAYOUT,
                    ValidationSeverity.BLOCKER,
                    "Node geometry contains invalid numeric values.",
                    element_ids=(
                        node_index.get(node.node_id, node.node_id),
                    ),
                )
            )

    for boundary in layout.boundaries:

        bounds = boundary.bounds

        if (
            bounds.x < 0
            or bounds.y < 0
            or bounds.x + bounds.width > layout.canvas.width
            or bounds.y + bounds.height > layout.canvas.height
        ):

            findings.append(
                create_finding(
                    "BOUNDARY_OUTSIDE_CANVAS",
                    ValidationDomain.BOUNDARIES,
                    ValidationSeverity.BLOCKER,
                    "Architecture boundary extends outside the canvas.",
                    boundary_ids=(boundary.boundary_id,),
                )
            )

        members = set(boundary.node_ids)

        for node in layout.nodes:

            rectangle = node_rectangle(node)

            if node.node_id in members:

                contained = (
                    rectangle.x >= bounds.x
                    and rectangle.y >= bounds.y
                    and rectangle.x + rectangle.width
                    <= bounds.x + bounds.width
                    and rectangle.y + rectangle.height
                    <= bounds.y + bounds.height
                )

                if not contained:

                    findings.append(
                        create_finding(
                            "BOUNDARY_MEMBER_OUTSIDE",
                            ValidationDomain.BOUNDARIES,
                            ValidationSeverity.BLOCKER,
                            "Boundary does not contain a declared member.",
                            element_ids=(
                                node_index.get(
                                    node.node_id,
                                    node.node_id,
                                ),
                            ),
                            boundary_ids=(boundary.boundary_id,),
                        )
                    )

            elif configuration.check_boundary_intrusions:

                if rectangles_overlap(bounds, rectangle):

                    metrics["boundary_intrusions"] += 1

                    findings.append(
                        create_finding(
                            "BOUNDARY_INTRUSION",
                            ValidationDomain.BOUNDARIES,
                            ValidationSeverity.WARNING,
                            "Boundary overlaps a non-member node.",
                            "Review grouping and boundary positioning.",
                            element_ids=(
                                node_index.get(
                                    node.node_id,
                                    node.node_id,
                                ),
                            ),
                            boundary_ids=(boundary.boundary_id,),
                        )
                    )

    return findings, metrics


# ============================================================
# 17. RENDERING VALIDATION
# ============================================================


def inspect_rendering(
    artifact: ArchitectureVisualizationArtifact,
    configuration: ValidationConfiguration,
) -> list[VisualizationValidationFinding]:

    findings = []

    source = artifact.mermaid_source

    if not source or not source.strip():

        findings.append(
            create_finding(
                "MERMAID_NOT_AVAILABLE",
                ValidationDomain.RENDERING,
                (
                    ValidationSeverity.BLOCKER
                    if configuration.require_mermaid
                    else ValidationSeverity.INFORMATION
                ),
                "Mermaid output is not available for this view.",
                "Use the structured graph or generate a smaller diagram.",
            )
        )

    else:

        first_line = source.strip().splitlines()[0]

        expected_header = (
            f"flowchart {artifact.graph.direction.value}"
        )

        if first_line != expected_header:

            findings.append(
                create_finding(
                    "UNEXPECTED_MERMAID_HEADER",
                    ValidationDomain.RENDERING,
                    ValidationSeverity.BLOCKER,
                    "Mermaid header differs from the expected graph direction.",
                )
            )

    findings.append(
        create_finding(
            "BROWSER_RENDERING_NOT_VERIFIED",
            ValidationDomain.RENDERING,
            ValidationSeverity.INFORMATION,
            "Actual Mermaid parsing and browser rendering remain unverified.",
            "Inspect the architecture in the original application browser.",
        )
    )

    return findings


# ============================================================
# 18. MAIN VALIDATION ENGINE
# ============================================================


def validate_architecture_visualization(
    model: CanonicalArchitectureModel,
    artifact: ArchitectureVisualizationArtifact,
    layout: ArchitectureLayout | None = None,
    configuration: ValidationConfiguration | None = None,
) -> VisualizationValidationReport:

    started = time.perf_counter()

    configuration = (
        configuration or ValidationConfiguration()
    )

    graph = artifact.graph

    findings = []

    findings.extend(
        validate_source_integrity(model, artifact)
    )

    findings.extend(
        validate_element_completeness(model, artifact)
    )

    findings.extend(
        validate_relationships(model, artifact)
    )

    findings.extend(
        validate_node_metadata(model, artifact)
    )

    findings.extend(
        validate_boundary_membership(model, artifact)
    )

    if configuration.check_requirement_references:

        findings.extend(
            validate_requirement_traceability(
                model,
                artifact,
            )
        )

    readability_findings, readability_metrics = (
        inspect_readability(
            artifact,
            configuration,
        )
    )

    findings.extend(readability_findings)

    layout_findings, layout_metrics = (
        validate_layout_geometry(
            artifact,
            layout,
            configuration,
        )
    )

    findings.extend(layout_findings)

    findings.extend(
        inspect_rendering(
            artifact,
            configuration,
        )
    )

    if model.unresolved_questions:

        findings.append(
            create_finding(
                "CANONICAL_MODEL_REQUIRES_REVIEW",
                ValidationDomain.GOVERNANCE,
                ValidationSeverity.WARNING,
                "The canonical model contains unresolved architecture questions.",
                "Review source architecture findings before approval.",
            )
        )

    view = next(
        (
            item
            for item in model.views
            if item.view_id == graph.view_id
        ),
        None,
    )

    expected_nodes = (
        set(view.element_ids)
        if view else set()
    )

    expected_relationships = (
        set(view.relationship_ids)
        if view else set()
    )

    actual_nodes = {
        node.source_element_id
        for node in graph.nodes
    }

    actual_relationships = {
        edge.source_relationship_id
        for edge in graph.edges
    }

    relationship_index = {
        relationship.relationship_id: relationship
        for relationship in model.relationships
    }

    valid_omissions = {
        relationship_id
        for relationship_id in graph.omitted_relationship_ids
        if relationship_id in relationship_index
        and relationship_index[
            relationship_id
        ].relationship_type.value == "contains"
    }

    metrics = VisualizationMetrics(
        expected_nodes=len(expected_nodes),
        actual_nodes=len(graph.nodes),
        expected_relationships=len(expected_relationships),
        rendered_relationships=len(graph.edges),
        intentionally_omitted_relationships=len(valid_omissions),
        isolated_nodes=readability_metrics["isolated_nodes"],
        maximum_node_degree=readability_metrics[
            "maximum_node_degree"
        ],
        node_collisions=layout_metrics["node_collisions"],
        boundary_intrusions=layout_metrics["boundary_intrusions"],
        canvas_width=layout_metrics["canvas_width"],
        canvas_height=layout_metrics["canvas_height"],
        mermaid_available=bool(artifact.mermaid_source),
        layout_available=layout is not None,
        node_preservation_percentage=calculate_percentage(
            len(expected_nodes & actual_nodes),
            len(expected_nodes),
        ),
        relationship_preservation_percentage=calculate_percentage(
            len(
                expected_relationships
                & (actual_relationships | valid_omissions)
            ),
            len(expected_relationships),
        ),
    )

    findings = tuple(
        sorted(
            set(findings),
            key=lambda finding: (
                {
                    ValidationSeverity.BLOCKER: 0,
                    ValidationSeverity.WARNING: 1,
                    ValidationSeverity.INFORMATION: 2,
                }[finding.severity],
                finding.code,
                finding.related_element_ids,
                finding.related_relationship_ids,
                finding.related_boundary_ids,
                finding.message,
            ),
        )
    )

    report_payload = {
        "version": VALIDATOR_VERSION,
        "model_id": model.model_id,
        "view_id": graph.view_id,
        "artifact_id": artifact.artifact_id,
        "canonical_fingerprint": canonical_model_fingerprint(
            model
        ),
        "visualization_fingerprint": (
            artifact.visualization_fingerprint
        ),
        "layout_fingerprint": (
            layout.layout_fingerprint
            if layout else None
        ),
        "metrics": metrics.model_dump(mode="json"),
        "findings": [
            finding.model_dump(mode="json")
            for finding in findings
        ],
    }

    return VisualizationValidationReport(
        **report_payload,
        validation_fingerprint=fingerprint({
            **report_payload,
            "configuration": configuration.model_dump(
                mode="json"
            ),
        }),
        processing_time_ms=round(
            (time.perf_counter() - started) * 1000,
            2,
        ),
    )


# ============================================================
# 19. FRONTEND PREVIEW GATE
# ============================================================


def require_visualization_readiness(
    report: VisualizationValidationReport,
) -> None:

    if report.blocker_count:

        messages = [
            finding.message
            for finding in report.findings
            if finding.severity == ValidationSeverity.BLOCKER
        ]

        raise VisualizationValidationError(
            "Architecture visualization is blocked: "
            + "; ".join(messages)
        )


# ============================================================
# 20. FRONTEND VALIDATION SUMMARY
# ============================================================


def summarize_visualization_validation(
    report: VisualizationValidationReport,
) -> dict[str, Any]:

    return {
        "version": report.version,
        "model_id": report.model_id,
        "view_id": report.view_id,
        "status": report.status.value,
        "blocker_count": report.blocker_count,
        "warning_count": report.warning_count,
        "information_count": report.information_count,
        "eligible_for_frontend_preview": (
            report.eligible_for_frontend_preview
        ),
        "browser_rendering_verified": False,
        "human_review_required": True,
        "metrics": report.metrics.model_dump(mode="json"),
        "findings": [
            finding.model_dump(mode="json")
            for finding in report.findings
        ],
        "validation_fingerprint": (
            report.validation_fingerprint
        ),
        "processing_time_ms": report.processing_time_ms,
    }


# ============================================================
# 21. ENGINE DIAGNOSTICS
# ============================================================


def get_visualization_validator_summary() -> dict[str, Any]:

    return {
        "version": VALIDATOR_VERSION,
        "validation_domains": len(ValidationDomain),
        "severity_levels": len(ValidationSeverity),
        "source_integrity_validation": True,
        "artifact_fingerprint_validation": True,
        "layout_fingerprint_validation": True,
        "element_completeness_validation": True,
        "relationship_metadata_validation": True,
        "requirement_traceability_validation": True,
        "boundary_membership_validation": True,
        "boundary_geometry_validation": True,
        "node_collision_detection": True,
        "readability_analysis": True,
        "frontend_preview_gate": True,
        "mermaid_parser_validation": False,
        "browser_rendering_validation": False,
        "automatic_architecture_approval": False,
        "requires_ai_provider": False,
        "requires_database": False,
    }
