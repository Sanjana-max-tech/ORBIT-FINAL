"""Deterministic architecture visualization for ORBIT.

Converts canonical architecture views into structured
visualization graphs and Mermaid flowcharts.

The canonical model remains the source of truth.

This module does not execute AI requests, modify architecture
documents, persist diagrams or approve architecture designs.
"""

import hashlib
import json
import re

from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    model_validator,
)

from app.schemas.canonical_architecture import (
    CanonicalArchitectureModel,
    ArchitectureView,
    ElementType,
    RelationshipType,
    RelationshipDirection,
    ViewType,
)

from app.intelligence.canonical_architecture_builder import (
    canonical_model_fingerprint,
)


VISUALIZATION_VERSION = "1.0.0"


# ============================================================
# 1. VISUALIZATION CLASSIFICATIONS
# ============================================================


class LayoutDirection(str, Enum):

    LEFT_TO_RIGHT = "LR"

    TOP_TO_BOTTOM = "TB"

    RIGHT_TO_LEFT = "RL"

    BOTTOM_TO_TOP = "BT"


class NodeShape(str, Enum):

    RECTANGLE = "rectangle"

    ROUNDED = "rounded"

    CYLINDER = "cylinder"

    HEXAGON = "hexagon"


class NodeCategory(str, Enum):

    ACTOR = "actor"

    SYSTEM = "system"

    APPLICATION = "application"

    DATA = "data"

    INTEGRATION = "integration"

    SECURITY = "security"

    INFRASTRUCTURE = "infrastructure"

    OPERATIONS = "operations"

    BUSINESS = "business"

    EXTERNAL = "external"


class EdgeStyle(str, Enum):

    SOLID = "solid"

    DASHED = "dashed"

    THICK = "thick"


class VisualizationStatus(str, Enum):

    READY = "ready"

    REVIEW_REQUIRED = "review_required"


# ============================================================
# 2. BASE MODEL
# ============================================================


class VisualizationModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )


# ============================================================
# 3. VISUALIZATION CONFIGURATION
# ============================================================


class VisualizationConfiguration(VisualizationModel):

    maximum_nodes: int = Field(
        default=80,
        ge=1,
        le=500,
    )

    maximum_edges: int = Field(
        default=160,
        ge=1,
        le=2000,
    )

    maximum_label_length: int = Field(
        default=100,
        ge=20,
        le=300,
    )

    show_relationship_labels: bool = True

    show_containment_edges: bool = False

    show_boundaries: bool = True

    show_technology_labels: bool = True

    include_mermaid: bool = True


# ============================================================
# 4. VISUALIZATION NODE
# ============================================================


class VisualizationNode(VisualizationModel):

    node_id: str

    source_element_id: str

    label: str

    description: str = ""

    element_type: str

    category: NodeCategory

    shape: NodeShape

    layer: str

    technologies: tuple[str, ...] = ()

    responsibilities: tuple[str, ...] = ()

    related_requirement_ids: tuple[str, ...] = ()

    parent_element_id: str | None = None

    boundary_ids: tuple[str, ...] = ()

    external: bool = False

    criticality: str = "unspecified"

    sensitivity: str = "unknown"


# ============================================================
# 5. VISUALIZATION EDGE
# ============================================================


class VisualizationEdge(VisualizationModel):

    edge_id: str

    source_relationship_id: str

    source_node_id: str

    target_node_id: str

    relationship_type: str

    label: str

    description: str = ""

    style: EdgeStyle

    bidirectional: bool = False

    protocol: str | None = None

    communication_mode: str = "unspecified"

    data_exchanged: tuple[str, ...] = ()

    related_requirement_ids: tuple[str, ...] = ()


# ============================================================
# 6. VISUALIZATION BOUNDARY
# ============================================================


class VisualizationBoundary(VisualizationModel):

    boundary_id: str

    source_boundary_id: str

    label: str

    boundary_type: str

    node_ids: tuple[str, ...] = ()

    parent_boundary_id: str | None = None


# ============================================================
# 7. VISUALIZATION FINDING
# ============================================================


class VisualizationFinding(VisualizationModel):

    code: str

    message: str

    recommendation: str = ""

    related_element_ids: tuple[str, ...] = ()


# ============================================================
# 8. VISUALIZATION GRAPH
# ============================================================


class ArchitectureVisualizationGraph(VisualizationModel):

    version: str = VISUALIZATION_VERSION

    graph_id: str

    canonical_model_id: str

    canonical_fingerprint: str

    view_id: str

    view_type: str

    title: str

    description: str = ""

    direction: LayoutDirection

    nodes: tuple[VisualizationNode, ...]

    edges: tuple[VisualizationEdge, ...]

    boundaries: tuple[VisualizationBoundary, ...] = ()

    omitted_relationship_ids: tuple[str, ...] = ()

    findings: tuple[VisualizationFinding, ...] = ()

    @computed_field
    @property
    def node_count(self) -> int:

        return len(self.nodes)

    @computed_field
    @property
    def edge_count(self) -> int:

        return len(self.edges)

    @computed_field
    @property
    def boundary_count(self) -> int:

        return len(self.boundaries)

    @computed_field
    @property
    def status(self) -> VisualizationStatus:

        if self.findings:

            return VisualizationStatus.REVIEW_REQUIRED

        return VisualizationStatus.READY

    @model_validator(mode="after")
    def validate_graph(self):

        node_ids = [
            node.node_id
            for node in self.nodes
        ]

        if len(node_ids) != len(set(node_ids)):

            raise ValueError(
                "Duplicate visualization node identifiers."
            )

        edge_ids = [
            edge.edge_id
            for edge in self.edges
        ]

        if len(edge_ids) != len(set(edge_ids)):

            raise ValueError(
                "Duplicate visualization edge identifiers."
            )

        valid_nodes = set(node_ids)

        for edge in self.edges:

            if edge.source_node_id not in valid_nodes:

                raise ValueError(
                    "Visualization edge has an unknown source."
                )

            if edge.target_node_id not in valid_nodes:

                raise ValueError(
                    "Visualization edge has an unknown target."
                )

        boundary_ids = [
            boundary.boundary_id
            for boundary in self.boundaries
        ]

        if len(boundary_ids) != len(set(boundary_ids)):

            raise ValueError(
                "Duplicate visualization boundaries."
            )

        valid_boundaries = set(boundary_ids)

        for boundary in self.boundaries:

            if set(boundary.node_ids) - valid_nodes:

                raise ValueError(
                    "Boundary references unknown nodes."
                )

            if (
                boundary.parent_boundary_id
                and boundary.parent_boundary_id
                not in valid_boundaries
            ):

                raise ValueError(
                    "Boundary references an unknown parent."
                )

        for node in self.nodes:

            if set(node.boundary_ids) - valid_boundaries:

                raise ValueError(
                    "Node references unknown boundaries."
                )

        return self


# ============================================================
# 9. VISUALIZATION ARTIFACT
# ============================================================


class ArchitectureVisualizationArtifact(VisualizationModel):

    version: str = VISUALIZATION_VERSION

    artifact_id: str

    graph: ArchitectureVisualizationGraph

    mermaid_source: str | None = None

    visualization_fingerprint: str

    human_review_required: bool = True


# ============================================================
# 10. ERROR CONTRACT
# ============================================================


class ArchitectureVisualizationError(ValueError):

    pass


# ============================================================
# 11. SERIALIZATION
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


def safe_identifier(
    prefix: str,
    original_id: str,
) -> str:

    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", prefix):

        raise ArchitectureVisualizationError(
            "Invalid visualization identifier prefix."
        )

    digest = hashlib.sha256(
        original_id.encode("utf-8")
    ).hexdigest()

    return f"{prefix}_{digest[:24]}"


# ============================================================
# 12. LABEL NORMALIZATION
# ============================================================


def normalize_label(
    value: str,
    maximum_length: int = 100,
) -> str:

    value = " ".join(value.split())

    if len(value) <= maximum_length:

        return value

    return value[:maximum_length - 3] + "..."


def escape_mermaid_label(value: str) -> str:

    # Keep source content as text rather than allowing it
    # to become Mermaid syntax or embedded HTML.

    value = " ".join(value.split())

    replacements = {

        "&": "#38;",

        '"': "#34;",

        "'": "#39;",

        "<": "#60;",

        ">": "#62;",

        "|": "#124;",

        "`": "#96;",

        "\\": "#92;",

        "#": "#35;",
    }

    return "".join(
        replacements.get(character, character)
        for character in value
    )


# ============================================================
# 13. NODE CLASSIFICATION
# ============================================================


NODE_CLASSIFICATIONS = {

    ElementType.PERSON: (
        NodeCategory.ACTOR,
        NodeShape.ROUNDED,
    ),

    ElementType.ORGANIZATION: (
        NodeCategory.ACTOR,
        NodeShape.ROUNDED,
    ),

    ElementType.SOFTWARE_SYSTEM: (
        NodeCategory.SYSTEM,
        NodeShape.ROUNDED,
    ),

    ElementType.EXTERNAL_SYSTEM: (
        NodeCategory.EXTERNAL,
        NodeShape.ROUNDED,
    ),

    ElementType.APPLICATION: (
        NodeCategory.APPLICATION,
        NodeShape.RECTANGLE,
    ),

    ElementType.CONTAINER: (
        NodeCategory.APPLICATION,
        NodeShape.RECTANGLE,
    ),

    ElementType.COMPONENT: (
        NodeCategory.APPLICATION,
        NodeShape.RECTANGLE,
    ),

    ElementType.MODULE: (
        NodeCategory.APPLICATION,
        NodeShape.RECTANGLE,
    ),

    ElementType.SERVICE: (
        NodeCategory.APPLICATION,
        NodeShape.RECTANGLE,
    ),

    ElementType.DATABASE: (
        NodeCategory.DATA,
        NodeShape.CYLINDER,
    ),

    ElementType.DATA_STORE: (
        NodeCategory.DATA,
        NodeShape.CYLINDER,
    ),

    ElementType.DATA_ENTITY: (
        NodeCategory.DATA,
        NodeShape.RECTANGLE,
    ),

    ElementType.API: (
        NodeCategory.INTEGRATION,
        NodeShape.ROUNDED,
    ),

    ElementType.INTERFACE: (
        NodeCategory.INTEGRATION,
        NodeShape.ROUNDED,
    ),

    ElementType.MESSAGE_BROKER: (
        NodeCategory.INTEGRATION,
        NodeShape.HEXAGON,
    ),

    ElementType.MESSAGE_QUEUE: (
        NodeCategory.INTEGRATION,
        NodeShape.HEXAGON,
    ),

    ElementType.CACHE: (
        NodeCategory.DATA,
        NodeShape.CYLINDER,
    ),

    ElementType.SECURITY_CONTROL: (
        NodeCategory.SECURITY,
        NodeShape.HEXAGON,
    ),

    ElementType.IDENTITY_PROVIDER: (
        NodeCategory.SECURITY,
        NodeShape.HEXAGON,
    ),

    ElementType.DEPLOYMENT_NODE: (
        NodeCategory.INFRASTRUCTURE,
        NodeShape.RECTANGLE,
    ),

    ElementType.NETWORK_RESOURCE: (
        NodeCategory.INFRASTRUCTURE,
        NodeShape.RECTANGLE,
    ),

    ElementType.INFRASTRUCTURE: (
        NodeCategory.INFRASTRUCTURE,
        NodeShape.RECTANGLE,
    ),

    ElementType.MONITORING_SERVICE: (
        NodeCategory.OPERATIONS,
        NodeShape.ROUNDED,
    ),

    ElementType.LOGGING_SERVICE: (
        NodeCategory.OPERATIONS,
        NodeShape.ROUNDED,
    ),

    ElementType.BUSINESS_CAPABILITY: (
        NodeCategory.BUSINESS,
        NodeShape.ROUNDED,
    ),

    ElementType.BUSINESS_PROCESS: (
        NodeCategory.BUSINESS,
        NodeShape.ROUNDED,
    ),

    ElementType.EXTERNAL_RESOURCE: (
        NodeCategory.EXTERNAL,
        NodeShape.RECTANGLE,
    ),
}


def classify_node(
    element_type: ElementType,
    layer: str,
    external: bool,
) -> tuple[NodeCategory, NodeShape]:

    category, shape = NODE_CLASSIFICATIONS.get(

        element_type,

        (
            NodeCategory.APPLICATION,
            NodeShape.RECTANGLE,
        ),
    )

    if external:

        category = NodeCategory.EXTERNAL

    elif layer == "operations":

        category = NodeCategory.OPERATIONS

    return category, shape


# ============================================================
# 14. RELATIONSHIP CLASSIFICATION
# ============================================================


def classify_edge(
    relationship_type: RelationshipType,
) -> EdgeStyle:

    if relationship_type in {

        RelationshipType.DEPENDS_ON,

        RelationshipType.RELATED_TO,

        RelationshipType.MONITORS,

        RelationshipType.LOGS_TO,

        RelationshipType.CONTAINS,
    }:

        return EdgeStyle.DASHED

    if relationship_type in {

        RelationshipType.PROTECTS,

        RelationshipType.AUTHENTICATES,

        RelationshipType.AUTHORIZES,
    }:

        return EdgeStyle.THICK

    return EdgeStyle.SOLID


# ============================================================
# 15. VIEW LAYOUT SELECTION
# ============================================================


VIEW_LAYOUTS = {

    ViewType.SYSTEM_CONTEXT:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.CONTAINER:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.COMPONENT:
        LayoutDirection.TOP_TO_BOTTOM,

    ViewType.DATA:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.INTEGRATION:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.SECURITY:
        LayoutDirection.TOP_TO_BOTTOM,

    ViewType.DEPLOYMENT:
        LayoutDirection.TOP_TO_BOTTOM,

    ViewType.OPERATIONS:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.BUSINESS:
        LayoutDirection.LEFT_TO_RIGHT,

    ViewType.DOMAIN:
        LayoutDirection.TOP_TO_BOTTOM,
}


def select_layout(
    view_type: ViewType,
) -> LayoutDirection:

    return VIEW_LAYOUTS.get(

        view_type,

        LayoutDirection.LEFT_TO_RIGHT,
    )


# ============================================================
# 16. VIEW LOOKUP
# ============================================================


def get_architecture_view(
    model: CanonicalArchitectureModel,
    view_id: str,
) -> ArchitectureView:

    for view in model.views:

        if view.view_id == view_id:

            return view

    raise ArchitectureVisualizationError(
        f"Architecture view not found: {view_id}"
    )


# ============================================================
# 17. BOUNDARY PROJECTION
# ============================================================


def build_visualization_boundaries(
    model: CanonicalArchitectureModel,
    view: ArchitectureView,
    node_index: dict[str, str],
) -> tuple[VisualizationBoundary, ...]:

    selected_boundaries = set(
        view.boundary_ids
    )

    included = {}

    for boundary in model.boundaries:

        if boundary.boundary_id not in selected_boundaries:

            continue

        node_ids = tuple(

            sorted(

                node_index[element_id]

                for element_id in boundary.element_ids

                if element_id in node_index
            )
        )

        if not node_ids:

            continue

        included[boundary.boundary_id] = (
            boundary,
            node_ids,
        )

    results = []

    for source_id, (boundary, node_ids) in included.items():

        parent_id = None

        if boundary.parent_boundary_id in included:

            parent_id = safe_identifier(
                "boundary",
                boundary.parent_boundary_id,
            )

        results.append(

            VisualizationBoundary(

                boundary_id=safe_identifier(
                    "boundary",
                    source_id,
                ),

                source_boundary_id=source_id,

                label=boundary.name,

                boundary_type=boundary.boundary_type.value,

                node_ids=node_ids,

                parent_boundary_id=parent_id,
            )
        )

    return tuple(results)


# ============================================================
# 18. VISUALIZATION NODE PROJECTION
# ============================================================


def build_visualization_nodes(
    model: CanonicalArchitectureModel,
    view: ArchitectureView,
    boundaries: tuple[VisualizationBoundary, ...],
    configuration: VisualizationConfiguration,
) -> tuple[VisualizationNode, ...]:

    selected_elements = set(
        view.element_ids
    )

    nodes = []

    for element in model.elements:

        if element.element_id not in selected_elements:

            continue

        node_id = safe_identifier(
            "node",
            element.element_id,
        )

        category, shape = classify_node(

            element.element_type,

            element.layer.value,

            element.external,
        )

        boundary_ids = tuple(

            boundary.boundary_id

            for boundary in boundaries

            if node_id in boundary.node_ids
        )

        nodes.append(

            VisualizationNode(

                node_id=node_id,

                source_element_id=element.element_id,

                label=normalize_label(

                    element.name,

                    configuration.maximum_label_length,
                ),

                description=element.description,

                element_type=element.element_type.value,

                category=category,

                shape=shape,

                layer=element.layer.value,

                technologies=element.technologies,

                responsibilities=element.responsibilities,

                related_requirement_ids=(
                    element.related_requirement_ids
                ),

                parent_element_id=element.parent_element_id,

                boundary_ids=boundary_ids,

                external=element.external,

                criticality=element.criticality.value,

                sensitivity=element.sensitivity.value,
            )
        )

    return tuple(nodes)


# ============================================================
# 19. VISUALIZATION EDGE PROJECTION
# ============================================================


def build_visualization_edges(
    model: CanonicalArchitectureModel,
    view: ArchitectureView,
    node_index: dict[str, str],
    configuration: VisualizationConfiguration,
) -> tuple[
    tuple[VisualizationEdge, ...],
    tuple[str, ...],
]:

    selected_relationships = set(
        view.relationship_ids
    )

    edges = []

    omitted = []

    for relationship in model.relationships:

        if (
            relationship.relationship_id
            not in selected_relationships
        ):

            continue

        if (

            relationship.relationship_type
            == RelationshipType.CONTAINS

            and not configuration.show_containment_edges
        ):

            omitted.append(
                relationship.relationship_id
            )

            continue

        if (

            relationship.source_element_id not in node_index

            or relationship.target_element_id not in node_index
        ):

            raise ArchitectureVisualizationError(
                "Architecture view contains hidden "
                "relationship endpoints."
            )

        label = normalize_label(

            relationship.description,

            configuration.maximum_label_length,
        )

        edges.append(

            VisualizationEdge(

                edge_id=safe_identifier(

                    "edge",

                    relationship.relationship_id,
                ),

                source_relationship_id=(
                    relationship.relationship_id
                ),

                source_node_id=node_index[
                    relationship.source_element_id
                ],

                target_node_id=node_index[
                    relationship.target_element_id
                ],

                relationship_type=(
                    relationship.relationship_type.value
                ),

                label=label,

                description=relationship.description,

                style=classify_edge(
                    relationship.relationship_type
                ),

                bidirectional=(

                    relationship.direction
                    == RelationshipDirection.BIDIRECTIONAL
                ),

                protocol=relationship.protocol,

                communication_mode=(
                    relationship.communication_mode.value
                ),

                data_exchanged=relationship.data_exchanged,

                related_requirement_ids=(
                    relationship.related_requirement_ids
                ),
            )
        )

    return tuple(edges), tuple(omitted)


# ============================================================
# 20. VISUALIZATION QUALITY FINDINGS
# ============================================================


def inspect_visualization_graph(
    nodes: tuple[VisualizationNode, ...],
    edges: tuple[VisualizationEdge, ...],
    boundaries: tuple[VisualizationBoundary, ...],
    configuration: VisualizationConfiguration,
) -> tuple[VisualizationFinding, ...]:

    findings = []

    if len(nodes) > configuration.maximum_nodes:

        findings.append(

            VisualizationFinding(

                code="VIEW_NODE_LIMIT_EXCEEDED",

                message=(
                    f"View contains {len(nodes)} nodes."
                ),

                recommendation=(
                    "Create smaller scoped architecture views."
                ),
            )
        )

    if len(edges) > configuration.maximum_edges:

        findings.append(

            VisualizationFinding(

                code="VIEW_EDGE_LIMIT_EXCEEDED",

                message=(
                    f"View contains {len(edges)} relationships."
                ),

                recommendation=(
                    "Separate relationships by architectural concern."
                ),
            )
        )

    connected_nodes = set()

    for edge in edges:

        connected_nodes.add(
            edge.source_node_id
        )

        connected_nodes.add(
            edge.target_node_id
        )

    isolated = tuple(

        node.source_element_id

        for node in nodes

        if node.node_id not in connected_nodes
    )

    if len(nodes) > 1 and isolated:

        findings.append(

            VisualizationFinding(

                code="ISOLATED_VIEW_ELEMENTS",

                message=(
                    "Some elements have no visible relationships "
                    "in this view."
                ),

                recommendation=(
                    "Review the view scope and source relationships."
                ),

                related_element_ids=isolated,
            )
        )

    # Mermaid subgraphs cannot accurately represent every
    # possible overlapping architecture boundary.

    for index, first in enumerate(boundaries):

        first_nodes = set(first.node_ids)

        for second in boundaries[index + 1:]:

            second_nodes = set(second.node_ids)

            overlap = first_nodes & second_nodes

            if (

                overlap

                and not first_nodes.issubset(second_nodes)

                and not second_nodes.issubset(first_nodes)
            ):

                findings.append(

                    VisualizationFinding(

                        code="OVERLAPPING_BOUNDARIES",

                        message=(
                            f"Boundaries '{first.label}' and "
                            f"'{second.label}' overlap."
                        ),

                        recommendation=(
                            "Use the structured frontend graph "
                            "to inspect overlapping boundaries."
                        ),
                    )
                )

    return tuple(findings)


# ============================================================
# 21. GRAPH CONSTRUCTION
# ============================================================


def build_visualization_graph(
    model: CanonicalArchitectureModel,
    view_id: str,
    configuration: VisualizationConfiguration | None = None,
) -> ArchitectureVisualizationGraph:

    configuration = (
        configuration
        or VisualizationConfiguration()
    )

    view = get_architecture_view(
        model,
        view_id,
    )

    model_fingerprint = canonical_model_fingerprint(
        model
    )

    node_index = {

        element_id: safe_identifier(
            "node",
            element_id,
        )

        for element_id in view.element_ids
    }

    boundaries = ()

    if configuration.show_boundaries:

        boundaries = build_visualization_boundaries(

            model,

            view,

            node_index,
        )

    nodes = build_visualization_nodes(

        model,

        view,

        boundaries,

        configuration,
    )

    edges, omitted = build_visualization_edges(

        model,

        view,

        node_index,

        configuration,
    )

    findings = inspect_visualization_graph(

        nodes,

        edges,

        boundaries,

        configuration,
    )

    graph_id = safe_identifier(

        "graph",

        canonical_json({

            "model": model_fingerprint,

            "view": view_id,

            "configuration": configuration.model_dump(
                mode="json"
            ),
        }),
    )

    return ArchitectureVisualizationGraph(

        graph_id=graph_id,

        canonical_model_id=model.model_id,

        canonical_fingerprint=model_fingerprint,

        view_id=view.view_id,

        view_type=view.view_type.value,

        title=view.name,

        description=view.purpose,

        direction=select_layout(view.view_type),

        nodes=nodes,

        edges=edges,

        boundaries=boundaries,

        omitted_relationship_ids=omitted,

        findings=findings,
    )


# ============================================================
# 22. MERMAID NODE RENDERING
# ============================================================


def render_mermaid_node(
    node: VisualizationNode,
    configuration: VisualizationConfiguration,
) -> str:

    label = node.label

    if (

        configuration.show_technology_labels

        and node.technologies
    ):

        technology = ", ".join(
            node.technologies
        )

        label += f" ({technology})"

    label = normalize_label(

        label,

        configuration.maximum_label_length,
    )

    label = escape_mermaid_label(label)

    if node.shape == NodeShape.CYLINDER:

        return f'{node.node_id}[("{label}")]'

    if node.shape == NodeShape.ROUNDED:

        return f'{node.node_id}("{label}")'

    if node.shape == NodeShape.HEXAGON:

        return f'{node.node_id}{{{{"{label}"}}}}'

    return f'{node.node_id}["{label}"]'


# ============================================================
# 23. MERMAID EDGE RENDERING
# ============================================================


def render_mermaid_edge(
    edge: VisualizationEdge,
    configuration: VisualizationConfiguration,
) -> str:

    source = edge.source_node_id

    target = edge.target_node_id

    label = edge.label

    if edge.protocol:

        label += f" ({edge.protocol})"

    label = escape_mermaid_label(

        normalize_label(

            label,

            configuration.maximum_label_length,
        )
    )

    if edge.bidirectional:

        operator = "<-->"

    elif edge.style == EdgeStyle.DASHED:

        operator = "-.->"

    elif edge.style == EdgeStyle.THICK:

        operator = "==>"

    else:

        operator = "-->"

    if configuration.show_relationship_labels and label:

        return (
            f'{source} {operator}|"{label}"| {target}'
        )

    return f"{source} {operator} {target}"


# ============================================================
# 24. MERMAID BOUNDARY GROUPING
# ============================================================


def select_mermaid_boundary_membership(
    graph: ArchitectureVisualizationGraph,
) -> dict[str, str]:

    # A node may belong to multiple architecture boundaries.
    # Mermaid receives one visual group per node.
    # The structured graph retains every membership.

    membership = {}

    ordered_boundaries = sorted(

        graph.boundaries,

        key=lambda item: (
            len(item.node_ids),
            item.boundary_id,
        ),
    )

    for boundary in ordered_boundaries:

        for node_id in boundary.node_ids:

            membership.setdefault(

                node_id,

                boundary.boundary_id,
            )

    return membership


# ============================================================
# 25. MERMAID RENDERER
# ============================================================


def render_mermaid(
    graph: ArchitectureVisualizationGraph,
    configuration: VisualizationConfiguration | None = None,
) -> str:

    configuration = (
        configuration
        or VisualizationConfiguration()
    )

    if graph.node_count > configuration.maximum_nodes:

        raise ArchitectureVisualizationError(
            "View exceeds Mermaid node limit."
        )

    if graph.edge_count > configuration.maximum_edges:

        raise ArchitectureVisualizationError(
            "View exceeds Mermaid edge limit."
        )

    lines = [
        f"flowchart {graph.direction.value}"
    ]

    membership = {}

    if configuration.show_boundaries:

        membership = select_mermaid_boundary_membership(
            graph
        )

    rendered_nodes = set()

    for boundary in graph.boundaries:

        members = [

            node

            for node in graph.nodes

            if membership.get(node.node_id)
            == boundary.boundary_id
        ]

        if not members:

            continue

        boundary_label = escape_mermaid_label(

            normalize_label(

                boundary.label,

                configuration.maximum_label_length,
            )
        )

        lines.append(

            f'    subgraph {boundary.boundary_id}'
            f'["{boundary_label}"]'
        )

        for node in members:

            lines.append(

                "        "

                + render_mermaid_node(
                    node,
                    configuration,
                )
            )

            rendered_nodes.add(
                node.node_id
            )

        lines.append("    end")

    for node in graph.nodes:

        if node.node_id in rendered_nodes:

            continue

        lines.append(

            "    "

            + render_mermaid_node(
                node,
                configuration,
            )
        )

    for edge in graph.edges:

        lines.append(

            "    "

            + render_mermaid_edge(
                edge,
                configuration,
            )
        )

    return "\n".join(lines)


# ============================================================
# 26. GRAPH-TO-MODEL CONSISTENCY VALIDATION
# ============================================================


def validate_visualization_consistency(
    graph: ArchitectureVisualizationGraph,
    model: CanonicalArchitectureModel,
) -> None:

    if graph.canonical_model_id != model.model_id:

        raise ArchitectureVisualizationError(
            "Visualization model identity mismatch."
        )

    if (

        graph.canonical_fingerprint

        != canonical_model_fingerprint(model)
    ):

        raise ArchitectureVisualizationError(
            "Visualization refers to an outdated model."
        )

    view = get_architecture_view(
        model,
        graph.view_id,
    )

    expected_elements = set(
        view.element_ids
    )

    actual_elements = {

        node.source_element_id

        for node in graph.nodes
    }

    if expected_elements != actual_elements:

        raise ArchitectureVisualizationError(
            "Visualization does not preserve view elements."
        )

    if len(actual_elements) != len(graph.nodes):

        raise ArchitectureVisualizationError(
            "Visualization contains duplicate source elements."
        )

    relationship_index = {

        relationship.relationship_id: relationship

        for relationship in model.relationships
    }

    node_index = {

        node.node_id: node.source_element_id

        for node in graph.nodes
    }

    actual_relationships = {

        edge.source_relationship_id

        for edge in graph.edges
    }

    if len(actual_relationships) != len(graph.edges):

        raise ArchitectureVisualizationError(
            "Visualization contains duplicate relationships."
        )

    omitted = set(
        graph.omitted_relationship_ids
    )

    if actual_relationships & omitted:

        raise ArchitectureVisualizationError(
            "Relationship is both rendered and omitted."
        )

    if (

        actual_relationships | omitted

        != set(view.relationship_ids)
    ):

        raise ArchitectureVisualizationError(
            "Visualization does not preserve view relationships."
        )

    for relationship_id in omitted:

        relationship = relationship_index[
            relationship_id
        ]

        if relationship.relationship_type != RelationshipType.CONTAINS:

            raise ArchitectureVisualizationError(
                "Non-containment relationship was omitted."
            )

    for edge in graph.edges:

        relationship = relationship_index[
            edge.source_relationship_id
        ]

        if (

            node_index[edge.source_node_id]

            != relationship.source_element_id
        ):

            raise ArchitectureVisualizationError(
                "Visualization changed a relationship source."
            )

        if (

            node_index[edge.target_node_id]

            != relationship.target_element_id
        ):

            raise ArchitectureVisualizationError(
                "Visualization changed a relationship target."
            )

        if (

            edge.relationship_type

            != relationship.relationship_type.value
        ):

            raise ArchitectureVisualizationError(
                "Visualization changed a relationship type."
            )

        if edge.bidirectional != (

            relationship.direction
            == RelationshipDirection.BIDIRECTIONAL
        ):

            raise ArchitectureVisualizationError(
                "Visualization changed relationship direction."
            )


# ============================================================
# 27. VISUALIZATION ARTIFACT GENERATION
# ============================================================


def generate_architecture_visualization(
    model: CanonicalArchitectureModel,
    view_id: str,
    configuration: VisualizationConfiguration | None = None,
) -> ArchitectureVisualizationArtifact:

    configuration = (
        configuration
        or VisualizationConfiguration()
    )

    graph = build_visualization_graph(

        model,

        view_id,

        configuration,
    )

    validate_visualization_consistency(

        graph,

        model,
    )

    mermaid_source = None

    within_limits = (

        graph.node_count <= configuration.maximum_nodes

        and graph.edge_count <= configuration.maximum_edges
    )

    if configuration.include_mermaid and within_limits:

        mermaid_source = render_mermaid(

            graph,

            configuration,
        )

    artifact_fingerprint = fingerprint({

        "version": VISUALIZATION_VERSION,

        "graph": graph.model_dump(mode="json"),

        "mermaid_source": mermaid_source,
    })

    return ArchitectureVisualizationArtifact(

        artifact_id=safe_identifier(

            "artifact",

            artifact_fingerprint,
        ),

        graph=graph,

        mermaid_source=mermaid_source,

        visualization_fingerprint=artifact_fingerprint,
    )


# ============================================================
# 28. ALL ARCHITECTURE VIEWS
# ============================================================


def generate_all_visualizations(
    model: CanonicalArchitectureModel,
    configuration: VisualizationConfiguration | None = None,
) -> tuple[ArchitectureVisualizationArtifact, ...]:

    return tuple(

        generate_architecture_visualization(

            model,

            view.view_id,

            configuration,
        )

        for view in model.views
    )


# ============================================================
# 29. FRONTEND GRAPH EXPORT
# ============================================================


def build_frontend_graph(
    artifact: ArchitectureVisualizationArtifact,
) -> dict[str, Any]:

    graph = artifact.graph

    return {

        "version": artifact.version,

        "artifact_id": artifact.artifact_id,

        "view_id": graph.view_id,

        "view_type": graph.view_type,

        "title": graph.title,

        "description": graph.description,

        "direction": graph.direction.value,

        "status": graph.status.value,

        "nodes": [

            {

                "id": node.node_id,

                "type": "architectureNode",

                "data": node.model_dump(mode="json"),
            }

            for node in graph.nodes
        ],

        "edges": [

            {

                "id": edge.edge_id,

                "source": edge.source_node_id,

                "target": edge.target_node_id,

                "label": edge.label,

                "data": edge.model_dump(mode="json"),
            }

            for edge in graph.edges
        ],

        "boundaries": [

            boundary.model_dump(mode="json")

            for boundary in graph.boundaries
        ],

        "findings": [

            finding.model_dump(mode="json")

            for finding in graph.findings
        ],

        "omitted_relationship_ids": list(
            graph.omitted_relationship_ids
        ),

        "mermaid_source": artifact.mermaid_source,

        "canonical_fingerprint": (
            graph.canonical_fingerprint
        ),

        "visualization_fingerprint": (
            artifact.visualization_fingerprint
        ),
    }


# ============================================================
# 30. VISUALIZATION SUMMARY
# ============================================================


def summarize_visualization(
    artifact: ArchitectureVisualizationArtifact,
) -> dict[str, Any]:

    graph = artifact.graph

    return {

        "version": artifact.version,

        "artifact_id": artifact.artifact_id,

        "view_id": graph.view_id,

        "title": graph.title,

        "view_type": graph.view_type,

        "status": graph.status.value,

        "node_count": graph.node_count,

        "edge_count": graph.edge_count,

        "boundary_count": graph.boundary_count,

        "finding_count": len(graph.findings),

        "omitted_relationship_count": len(
            graph.omitted_relationship_ids
        ),

        "mermaid_available": (
            artifact.mermaid_source is not None
        ),

        "visualization_fingerprint": (
            artifact.visualization_fingerprint
        ),

        "human_review_required": True,
    }


# ============================================================
# 31. ENGINE DIAGNOSTICS
# ============================================================


def get_visualization_engine_summary() -> dict[str, Any]:

    return {

        "version": VISUALIZATION_VERSION,

        "supported_element_types": len(
            NODE_CLASSIFICATIONS
        ),

        "node_categories": len(NodeCategory),

        "node_shapes": len(NodeShape),

        "layout_directions": len(LayoutDirection),

        "edge_styles": len(EdgeStyle),

        "deterministic_graph_generation": True,

        "canonical_source_validation": True,

        "relationship_preservation": True,

        "boundary_projection": True,

        "mermaid_generation": True,

        "frontend_graph_export": True,

        "visualization_fingerprinting": True,

        "requires_ai_provider": False,

        "requires_database": False,

        "automatic_persistence": False,

        "automatic_approval": False,
    }