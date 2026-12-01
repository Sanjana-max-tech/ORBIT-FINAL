"""Deterministic architecture graph layout for ORBIT.

Provides hierarchical and architecture-layer positioning
for canonical visualization graphs.

This module does not modify the canonical architecture,
execute AI requests or persist layout changes.
"""

import hashlib
import json

from collections import defaultdict, deque
from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.intelligence.architecture_visualization import (
    ArchitectureVisualizationGraph,
    ArchitectureVisualizationArtifact,
    LayoutDirection,
    build_frontend_graph,
)


LAYOUT_VERSION = "1.0.0"


# ============================================================
# 1. LAYOUT CLASSIFICATIONS
# ============================================================


class LayoutStrategy(str, Enum):

    HIERARCHICAL = "hierarchical"

    ARCHITECTURE_LAYER = "architecture_layer"

    GRID = "grid"


class LayoutStatus(str, Enum):

    READY = "ready"

    REVIEW_REQUIRED = "review_required"


class LayoutError(ValueError):

    pass


# ============================================================
# 2. BASE MODEL
# ============================================================


class LayoutModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )


# ============================================================
# 3. LAYOUT CONFIGURATION
# ============================================================


class LayoutConfiguration(LayoutModel):

    strategy: LayoutStrategy = (
        LayoutStrategy.HIERARCHICAL
    )

    direction: LayoutDirection | None = None

    node_width: int = Field(
        default=240,
        ge=100,
        le=600,
    )

    node_height: int = Field(
        default=112,
        ge=60,
        le=400,
    )

    horizontal_spacing: int = Field(
        default=100,
        ge=20,
    )

    vertical_spacing: int = Field(
        default=80,
        ge=20,
    )

    boundary_padding: int = Field(
        default=32,
        ge=10,
    )

    canvas_padding: int = Field(
        default=64,
        ge=0,
    )

    grid_columns: int = Field(
        default=4,
        ge=1,
        le=20,
    )

    ordering_iterations: int = Field(
        default=4,
        ge=0,
        le=20,
    )

    maximum_nodes: int = Field(
        default=500,
        ge=1,
        le=2000,
    )


# ============================================================
# 4. GEOMETRY CONTRACTS
# ============================================================


class Position(LayoutModel):

    x: float

    y: float


class Dimensions(LayoutModel):

    width: float = Field(gt=0)

    height: float = Field(gt=0)


class Rectangle(LayoutModel):

    x: float

    y: float

    width: float = Field(gt=0)

    height: float = Field(gt=0)


class PositionedNode(LayoutModel):

    node_id: str

    position: Position

    dimensions: Dimensions

    rank: int = Field(ge=0)

    order: int = Field(ge=0)


class PositionedBoundary(LayoutModel):

    boundary_id: str

    bounds: Rectangle

    node_ids: tuple[str, ...]


class LayoutFinding(LayoutModel):

    code: str

    message: str

    related_node_ids: tuple[str, ...] = ()


# ============================================================
# 5. LAYOUT RESULT
# ============================================================


class ArchitectureLayout(LayoutModel):

    version: str = LAYOUT_VERSION

    graph_id: str

    canonical_fingerprint: str

    source_graph_fingerprint: str

    strategy: LayoutStrategy

    direction: LayoutDirection

    nodes: tuple[PositionedNode, ...]

    boundaries: tuple[PositionedBoundary, ...] = ()

    canvas: Dimensions

    cycle_groups: tuple[tuple[str, ...], ...] = ()

    findings: tuple[LayoutFinding, ...] = ()

    status: LayoutStatus

    layout_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    @model_validator(mode="after")
    def validate_layout(self):

        node_ids = [
            node.node_id
            for node in self.nodes
        ]

        if len(node_ids) != len(set(node_ids)):

            raise ValueError(
                "Duplicate positioned nodes."
            )

        valid_ids = set(node_ids)

        for boundary in self.boundaries:

            if set(boundary.node_ids) - valid_ids:

                raise ValueError(
                    "Boundary contains unknown nodes."
                )

        return self


# ============================================================
# 6. SERIALIZATION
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


# ============================================================
# 7. ARCHITECTURE LAYER ORDER
# ============================================================


LAYER_ORDER = {

    "business": 0,

    "functional": 1,

    "domain": 2,

    "application": 3,

    "integration": 4,

    "data": 5,

    "technology": 6,

    "security": 7,

    "deployment": 8,

    "operations": 9,
}


# Relationships that should not determine dependency ranks.
# These describe containment, protection or observation
# rather than application dependency ordering.

NON_RANKING_RELATIONSHIPS = {

    "contains",

    "protects",

    "monitors",

    "logs_to",

    "related_to",

    "authenticates",

    "authorizes",
}


# ============================================================
# 8. GRAPH ADJACENCY
# ============================================================


def build_adjacency(
    graph: ArchitectureVisualizationGraph,
) -> dict[str, set[str]]:

    adjacency = {

        node.node_id: set()

        for node in graph.nodes
    }

    for edge in graph.edges:

        if edge.relationship_type in (
            NON_RANKING_RELATIONSHIPS
        ):

            continue

        adjacency[
            edge.source_node_id
        ].add(
            edge.target_node_id
        )

        if edge.bidirectional:

            adjacency[
                edge.target_node_id
            ].add(
                edge.source_node_id
            )

    return adjacency


def reverse_adjacency(
    adjacency: dict[str, set[str]],
) -> dict[str, set[str]]:

    reversed_graph = {

        node_id: set()

        for node_id in adjacency
    }

    for source, targets in adjacency.items():

        for target in targets:

            reversed_graph[target].add(source)

    return reversed_graph


# ============================================================
# 9. STRONGLY CONNECTED COMPONENTS
# ============================================================


def find_connected_cycles(
    adjacency: dict[str, set[str]],
) -> tuple[tuple[str, ...], ...]:

    """Find strongly connected groups using iterative DFS.

    Nodes inside the same strongly connected group
    can reach one another through directed relationships.
    """

    visited = set()

    finish_order = []

    for start in sorted(adjacency):

        if start in visited:

            continue

        visited.add(start)

        stack = [

            (
                start,
                iter(sorted(adjacency[start])),
            )
        ]

        while stack:

            node_id, neighbours = stack[-1]

            try:

                neighbour = next(neighbours)

            except StopIteration:

                finish_order.append(node_id)

                stack.pop()

                continue

            if neighbour not in visited:

                visited.add(neighbour)

                stack.append(

                    (
                        neighbour,

                        iter(
                            sorted(adjacency[neighbour])
                        ),
                    )
                )

    reversed_graph = reverse_adjacency(
        adjacency
    )

    visited.clear()

    groups = []

    for start in reversed(finish_order):

        if start in visited:

            continue

        stack = [start]

        visited.add(start)

        group = []

        while stack:

            current = stack.pop()

            group.append(current)

            for neighbour in sorted(
                reversed_graph[current]
            ):

                if neighbour not in visited:

                    visited.add(neighbour)

                    stack.append(neighbour)

        groups.append(
            tuple(sorted(group))
        )

    return tuple(groups)


# ============================================================
# 10. COLLAPSE CYCLIC GROUPS
# ============================================================


def build_condensed_graph(
    adjacency: dict[str, set[str]],
    groups: tuple[tuple[str, ...], ...],
):

    group_index = {}

    for index, group in enumerate(groups):

        for node_id in group:

            group_index[node_id] = index

    condensed = {

        index: set()

        for index in range(len(groups))
    }

    for source, targets in adjacency.items():

        source_group = group_index[source]

        for target in targets:

            target_group = group_index[target]

            if source_group != target_group:

                condensed[source_group].add(
                    target_group
                )

    return condensed, group_index


# ============================================================
# 11. HIERARCHICAL RANK CALCULATION
# ============================================================


def calculate_hierarchical_ranks(
    adjacency: dict[str, set[str]],
) -> tuple[
    dict[str, int],
    tuple[tuple[str, ...], ...],
]:

    groups = find_connected_cycles(
        adjacency
    )

    condensed, group_index = (
        build_condensed_graph(
            adjacency,
            groups,
        )
    )

    indegree = {

        group_id: 0

        for group_id in condensed
    }

    for targets in condensed.values():

        for target in targets:

            indegree[target] += 1

    queue = deque(

        sorted(

            group_id

            for group_id, degree in indegree.items()

            if degree == 0
        )
    )

    group_ranks = {

        group_id: 0

        for group_id in condensed
    }

    processed = 0

    while queue:

        current = queue.popleft()

        processed += 1

        for target in sorted(condensed[current]):

            group_ranks[target] = max(

                group_ranks[target],

                group_ranks[current] + 1,
            )

            indegree[target] -= 1

            if indegree[target] == 0:

                queue.append(target)

    if processed != len(condensed):

        raise LayoutError(
            "Unable to calculate dependency ranks."
        )

    ranks = {

        node_id: group_ranks[group_id]

        for node_id, group_id in group_index.items()
    }

    cycles = tuple(

        group

        for group in groups

        if len(group) > 1

        or group[0] in adjacency[group[0]]
    )

    return ranks, cycles


# ============================================================
# 12. ARCHITECTURE LAYER RANKS
# ============================================================


def calculate_layer_ranks(
    graph: ArchitectureVisualizationGraph,
) -> dict[str, int]:

    raw_ranks = {

        node.node_id: LAYER_ORDER.get(
            node.layer,
            10,
        )

        for node in graph.nodes
    }

    existing_ranks = sorted(
        set(raw_ranks.values())
    )

    normalized = {

        rank: index

        for index, rank in enumerate(existing_ranks)
    }

    return {

        node_id: normalized[rank]

        for node_id, rank in raw_ranks.items()
    }


# ============================================================
# 13. GROUP NODES BY RANK
# ============================================================


def group_nodes_by_rank(
    ranks: dict[str, int],
) -> dict[int, list[str]]:

    grouped = defaultdict(list)

    for node_id, rank in ranks.items():

        grouped[rank].append(node_id)

    return {

        rank: sorted(node_ids)

        for rank, node_ids in sorted(
            grouped.items()
        )
    }


# ============================================================
# 14. BARYCENTRIC ORDERING
# ============================================================


def calculate_barycenter(
    node_id: str,
    neighbours: dict[str, set[str]],
    positions: dict[str, int],
    fallback: int,
) -> float:

    connected_positions = [

        positions[neighbour]

        for neighbour in neighbours.get(
            node_id,
            set(),
        )

        if neighbour in positions
    ]

    if not connected_positions:

        return float(fallback)

    return (

        sum(connected_positions)

        / len(connected_positions)
    )


def reduce_edge_crossings(
    grouped: dict[int, list[str]],
    adjacency: dict[str, set[str]],
    iterations: int,
) -> dict[int, list[str]]:

    """Apply a deterministic ordering heuristic.

    This attempts to improve graph readability but
    does not guarantee the minimum crossing count.
    """

    result = {

        rank: list(node_ids)

        for rank, node_ids in grouped.items()
    }

    predecessors = reverse_adjacency(
        adjacency
    )

    ranks = sorted(result)

    for _ in range(iterations):

        # Forward sweep.

        for rank in ranks[1:]:

            positions = {

                node_id: index

                for previous_rank in ranks

                if previous_rank < rank

                for index, node_id in enumerate(
                    result[previous_rank]
                )
            }

            old_order = {

                node_id: index

                for index, node_id in enumerate(
                    result[rank]
                )
            }

            result[rank].sort(

                key=lambda node_id: (

                    calculate_barycenter(

                        node_id,

                        predecessors,

                        positions,

                        old_order[node_id],
                    ),

                    old_order[node_id],

                    node_id,
                )
            )

        # Backward sweep.

        for rank in reversed(ranks[:-1]):

            positions = {

                node_id: index

                for next_rank in ranks

                if next_rank > rank

                for index, node_id in enumerate(
                    result[next_rank]
                )
            }

            old_order = {

                node_id: index

                for index, node_id in enumerate(
                    result[rank]
                )
            }

            result[rank].sort(

                key=lambda node_id: (

                    calculate_barycenter(

                        node_id,

                        adjacency,

                        positions,

                        old_order[node_id],
                    ),

                    old_order[node_id],

                    node_id,
                )
            )

    return result


# ============================================================
# 15. HIERARCHICAL NODE POSITIONING
# ============================================================


def position_ranked_nodes(
    grouped: dict[int, list[str]],
    configuration: LayoutConfiguration,
    direction: LayoutDirection,
) -> tuple[PositionedNode, ...]:

    if not grouped:

        return ()

    horizontal = direction in {

        LayoutDirection.LEFT_TO_RIGHT,

        LayoutDirection.RIGHT_TO_LEFT,
    }

    largest_group = max(

        len(nodes)

        for nodes in grouped.values()
    )

    positioned = []

    for rank, node_ids in grouped.items():

        for order, node_id in enumerate(node_ids):

            if horizontal:

                cross_step = (

                    configuration.node_height

                    + configuration.vertical_spacing
                )

                offset = (

                    largest_group - len(node_ids)

                ) * cross_step / 2

                x = (

                    rank

                    * (

                        configuration.node_width

                        + configuration.horizontal_spacing
                    )
                )

                y = order * cross_step + offset

            else:

                cross_step = (

                    configuration.node_width

                    + configuration.horizontal_spacing
                )

                offset = (

                    largest_group - len(node_ids)

                ) * cross_step / 2

                x = order * cross_step + offset

                y = (

                    rank

                    * (

                        configuration.node_height

                        + configuration.vertical_spacing
                    )
                )

            positioned.append(

                PositionedNode(

                    node_id=node_id,

                    position=Position(
                        x=x,
                        y=y,
                    ),

                    dimensions=Dimensions(

                        width=configuration.node_width,

                        height=configuration.node_height,
                    ),

                    rank=rank,

                    order=order,
                )
            )

    return tuple(positioned)


# ============================================================
# 16. GRID POSITIONING
# ============================================================


def position_grid_nodes(
    graph: ArchitectureVisualizationGraph,
    configuration: LayoutConfiguration,
) -> tuple[PositionedNode, ...]:

    positioned = []

    for index, node in enumerate(

        sorted(
            graph.nodes,
            key=lambda item: item.node_id,
        )
    ):

        row = index // configuration.grid_columns

        column = index % configuration.grid_columns

        positioned.append(

            PositionedNode(

                node_id=node.node_id,

                position=Position(

                    x=column * (

                        configuration.node_width

                        + configuration.horizontal_spacing
                    ),

                    y=row * (

                        configuration.node_height

                        + configuration.vertical_spacing
                    ),
                ),

                dimensions=Dimensions(

                    width=configuration.node_width,

                    height=configuration.node_height,
                ),

                rank=row,

                order=column,
            )
        )

    return tuple(positioned)


# ============================================================
# 17. DIRECTION TRANSFORMATION
# ============================================================


def transform_direction(
    nodes: tuple[PositionedNode, ...],
    direction: LayoutDirection,
) -> tuple[PositionedNode, ...]:

    if not nodes:

        return nodes

    maximum_x = max(

        node.position.x + node.dimensions.width

        for node in nodes
    )

    maximum_y = max(

        node.position.y + node.dimensions.height

        for node in nodes
    )

    transformed = []

    for node in nodes:

        x = node.position.x

        y = node.position.y

        if direction == LayoutDirection.RIGHT_TO_LEFT:

            x = maximum_x - x - node.dimensions.width

        elif direction == LayoutDirection.BOTTOM_TO_TOP:

            y = maximum_y - y - node.dimensions.height

        transformed.append(

            node.model_copy(

                update={

                    "position": Position(
                        x=x,
                        y=y,
                    )
                }
            )
        )

    return tuple(transformed)


# ============================================================
# 18. CANVAS PADDING
# ============================================================


def apply_canvas_padding(
    nodes: tuple[PositionedNode, ...],
    configuration: LayoutConfiguration,
) -> tuple[PositionedNode, ...]:

    padding = (

        configuration.canvas_padding

        + configuration.boundary_padding
    )

    return tuple(

        node.model_copy(

            update={

                "position": Position(

                    x=node.position.x + padding,

                    y=node.position.y + padding,
                )
            }
        )

        for node in nodes
    )


# ============================================================
# 19. BOUNDARY GEOMETRY
# ============================================================


def calculate_boundary_bounds(
    graph: ArchitectureVisualizationGraph,
    nodes: tuple[PositionedNode, ...],
    configuration: LayoutConfiguration,
) -> tuple[PositionedBoundary, ...]:

    node_index = {

        node.node_id: node

        for node in nodes
    }

    boundaries = []

    padding = configuration.boundary_padding

    for boundary in graph.boundaries:

        members = [

            node_index[node_id]

            for node_id in boundary.node_ids
        ]

        if not members:

            continue

        left = min(

            node.position.x

            for node in members
        ) - padding

        top = min(

            node.position.y

            for node in members
        ) - padding

        right = max(

            node.position.x + node.dimensions.width

            for node in members
        ) + padding

        bottom = max(

            node.position.y + node.dimensions.height

            for node in members
        ) + padding

        boundaries.append(

            PositionedBoundary(

                boundary_id=boundary.boundary_id,

                bounds=Rectangle(

                    x=left,

                    y=top,

                    width=right - left,

                    height=bottom - top,
                ),

                node_ids=boundary.node_ids,
            )
        )

    return tuple(boundaries)


# ============================================================
# 20. COLLISION DETECTION
# ============================================================


def rectangles_overlap(
    first: Rectangle,
    second: Rectangle,
) -> bool:

    return (

        first.x < second.x + second.width

        and first.x + first.width > second.x

        and first.y < second.y + second.height

        and first.y + first.height > second.y
    )


def node_rectangle(
    node: PositionedNode,
) -> Rectangle:

    return Rectangle(

        x=node.position.x,

        y=node.position.y,

        width=node.dimensions.width,

        height=node.dimensions.height,
    )


def detect_node_collisions(
    nodes: tuple[PositionedNode, ...],
) -> tuple[tuple[str, str], ...]:

    collisions = []

    rectangles = {

        node.node_id: node_rectangle(node)

        for node in nodes
    }

    for index, first in enumerate(nodes):

        for second in nodes[index + 1:]:

            if rectangles_overlap(

                rectangles[first.node_id],

                rectangles[second.node_id],
            ):

                collisions.append(

                    (
                        first.node_id,

                        second.node_id,
                    )
                )

    return tuple(collisions)


# ============================================================
# 21. BOUNDARY INTRUSION DETECTION
# ============================================================


def detect_boundary_intrusions(
    nodes: tuple[PositionedNode, ...],
    boundaries: tuple[PositionedBoundary, ...],
) -> tuple[LayoutFinding, ...]:

    findings = []

    for boundary in boundaries:

        member_ids = set(boundary.node_ids)

        intruders = []

        for node in nodes:

            if node.node_id in member_ids:

                continue

            if rectangles_overlap(

                boundary.bounds,

                node_rectangle(node),
            ):

                intruders.append(node.node_id)

        if intruders:

            findings.append(

                LayoutFinding(

                    code="BOUNDARY_INTRUSION",

                    message=(

                        f"Boundary {boundary.boundary_id} "

                        "overlaps non-member nodes."
                    ),

                    related_node_ids=tuple(
                        sorted(intruders)
                    ),
                )
            )

    return tuple(findings)


# ============================================================
# 22. CANVAS DIMENSIONS
# ============================================================


def calculate_canvas_dimensions(
    nodes: tuple[PositionedNode, ...],
    boundaries: tuple[PositionedBoundary, ...],
    configuration: LayoutConfiguration,
) -> Dimensions:

    right_edges = [

        node.position.x + node.dimensions.width

        for node in nodes
    ]

    bottom_edges = [

        node.position.y + node.dimensions.height

        for node in nodes
    ]

    right_edges.extend(

        boundary.bounds.x + boundary.bounds.width

        for boundary in boundaries
    )

    bottom_edges.extend(

        boundary.bounds.y + boundary.bounds.height

        for boundary in boundaries
    )

    return Dimensions(

        width=max(

            320,

            max(right_edges, default=0)

            + configuration.canvas_padding,
        ),

        height=max(

            240,

            max(bottom_edges, default=0)

            + configuration.canvas_padding,
        ),
    )


# ============================================================
# 23. DEFAULT LAYOUT STRATEGY
# ============================================================


def select_default_strategy(
    graph: ArchitectureVisualizationGraph,
) -> LayoutStrategy:

    if graph.view_type in {

        "deployment",

        "security",

        "operations",

        "business",

        "domain",
    }:

        return LayoutStrategy.ARCHITECTURE_LAYER

    return LayoutStrategy.HIERARCHICAL


# ============================================================
# 24. MAIN LAYOUT ENGINE
# ============================================================


def generate_architecture_layout(
    graph: ArchitectureVisualizationGraph,
    configuration: LayoutConfiguration | None = None,
) -> ArchitectureLayout:

    if configuration is None:

        configuration = LayoutConfiguration(

            strategy=select_default_strategy(graph)
        )

    if len(graph.nodes) > configuration.maximum_nodes:

        raise LayoutError(

            "Graph exceeds the configured layout node limit."
        )

    direction = (

        configuration.direction

        or graph.direction
    )

    adjacency = build_adjacency(graph)

    hierarchical_ranks, cycles = (

        calculate_hierarchical_ranks(
            adjacency
        )
    )

    findings = []

    if configuration.strategy == LayoutStrategy.GRID:

        positioned = position_grid_nodes(

            graph,

            configuration,
        )

    else:

        if configuration.strategy == (

            LayoutStrategy.ARCHITECTURE_LAYER
        ):

            ranks = calculate_layer_ranks(graph)

        else:

            ranks = hierarchical_ranks

        grouped = group_nodes_by_rank(ranks)

        grouped = reduce_edge_crossings(

            grouped,

            adjacency,

            configuration.ordering_iterations,
        )

        positioned = position_ranked_nodes(

            grouped,

            configuration,

            direction,
        )

    positioned = transform_direction(

        positioned,

        direction,
    )

    positioned = apply_canvas_padding(

        positioned,

        configuration,
    )

    boundaries = calculate_boundary_bounds(

        graph,

        positioned,

        configuration,
    )

    collisions = detect_node_collisions(
        positioned
    )

    for first, second in collisions:

        findings.append(

            LayoutFinding(

                code="NODE_COLLISION",

                message="Architecture nodes overlap.",

                related_node_ids=(first, second),
            )
        )

    for cycle in cycles:

        findings.append(

            LayoutFinding(

                code="CYCLIC_RELATIONSHIP_GROUP",

                message=(

                    "Connected elements form a directed cycle. "

                    "Review the relationship semantics."
                ),

                related_node_ids=cycle,
            )
        )

    findings.extend(

        detect_boundary_intrusions(

            positioned,

            boundaries,
        )
    )

    canvas = calculate_canvas_dimensions(

        positioned,

        boundaries,

        configuration,
    )

    source_graph_fingerprint = fingerprint(

        graph.model_dump(mode="json")
    )

    payload = {

        "version": LAYOUT_VERSION,

        "graph_id": graph.graph_id,

        "canonical_fingerprint": (
            graph.canonical_fingerprint
        ),

        "source_graph_fingerprint": (
            source_graph_fingerprint
        ),

        "strategy": configuration.strategy,

        "direction": direction,

        "nodes": [

            node.model_dump(mode="json")

            for node in positioned
        ],

        "boundaries": [

            boundary.model_dump(mode="json")

            for boundary in boundaries
        ],

        "canvas": canvas.model_dump(mode="json"),

        "cycle_groups": cycles,

        "findings": [

            finding.model_dump(mode="json")

            for finding in findings
        ],

        "status": (

            LayoutStatus.REVIEW_REQUIRED

            if findings

            else LayoutStatus.READY
        ),
    }

    return ArchitectureLayout(

        **payload,

        layout_fingerprint=fingerprint(payload),
    )


# ============================================================
# 25. SOURCE CONSISTENCY VALIDATION
# ============================================================


def validate_layout_consistency(
    layout: ArchitectureLayout,
    graph: ArchitectureVisualizationGraph,
) -> None:

    if layout.graph_id != graph.graph_id:

        raise LayoutError(
            "Layout graph identity mismatch."
        )

    if (

        layout.canonical_fingerprint

        != graph.canonical_fingerprint
    ):

        raise LayoutError(
            "Layout refers to an outdated canonical model."
        )

    if (

        layout.source_graph_fingerprint

        != fingerprint(graph.model_dump(mode="json"))
    ):

        raise LayoutError(
            "Layout refers to outdated graph content."
        )

    expected_nodes = {

        node.node_id

        for node in graph.nodes
    }

    actual_nodes = {

        node.node_id

        for node in layout.nodes
    }

    if expected_nodes != actual_nodes:

        raise LayoutError(
            "Layout does not preserve all graph nodes."
        )

    expected_boundaries = {

        boundary.boundary_id: set(boundary.node_ids)

        for boundary in graph.boundaries

        if boundary.node_ids
    }

    actual_boundaries = {

        boundary.boundary_id: set(boundary.node_ids)

        for boundary in layout.boundaries
    }

    if expected_boundaries != actual_boundaries:

        raise LayoutError(
            "Layout changed architecture boundary membership."
        )

    if detect_node_collisions(layout.nodes):

        raise LayoutError(
            "Layout contains overlapping nodes."
        )

    for node in layout.nodes:

        if (

            node.position.x < 0

            or node.position.y < 0

            or node.position.x + node.dimensions.width
            > layout.canvas.width

            or node.position.y + node.dimensions.height
            > layout.canvas.height
        ):

            raise LayoutError(
                "Architecture node lies outside the canvas."
            )


# ============================================================
# 26. FRONTEND GRAPH WITH POSITIONS
# ============================================================


def build_positioned_frontend_graph(
    artifact: ArchitectureVisualizationArtifact,
    layout: ArchitectureLayout,
) -> dict[str, Any]:

    validate_layout_consistency(

        layout,

        artifact.graph,
    )

    frontend_graph = build_frontend_graph(
        artifact
    )

    position_index = {

        node.node_id: node

        for node in layout.nodes
    }

    for node in frontend_graph["nodes"]:

        positioned = position_index[
            node["id"]
        ]

        node["position"] = (

            positioned.position.model_dump()
        )

        node["width"] = positioned.dimensions.width

        node["height"] = positioned.dimensions.height

        node["data"]["rank"] = positioned.rank

        node["data"]["order"] = positioned.order

    boundary_index = {

        boundary.boundary_id: boundary

        for boundary in layout.boundaries
    }

    for boundary in frontend_graph["boundaries"]:

        positioned = boundary_index.get(
            boundary["boundary_id"]
        )

        if positioned:

            boundary["bounds"] = (

                positioned.bounds.model_dump()
            )

    frontend_graph["layout"] = {

        "version": layout.version,

        "strategy": layout.strategy.value,

        "direction": layout.direction.value,

        "status": layout.status.value,

        "canvas": layout.canvas.model_dump(),

        "fingerprint": layout.layout_fingerprint,

        "findings": [

            finding.model_dump(mode="json")

            for finding in layout.findings
        ],
    }

    return frontend_graph


# ============================================================
# 27. LAYOUT SUMMARY
# ============================================================


def summarize_architecture_layout(
    layout: ArchitectureLayout,
) -> dict[str, Any]:

    return {

        "version": layout.version,

        "graph_id": layout.graph_id,

        "strategy": layout.strategy.value,

        "direction": layout.direction.value,

        "status": layout.status.value,

        "node_count": len(layout.nodes),

        "boundary_count": len(layout.boundaries),

        "cycle_group_count": len(layout.cycle_groups),

        "finding_count": len(layout.findings),

        "canvas_width": layout.canvas.width,

        "canvas_height": layout.canvas.height,

        "layout_fingerprint": layout.layout_fingerprint,
    }


# ============================================================
# 28. ENGINE DIAGNOSTICS
# ============================================================


def get_layout_engine_summary() -> dict[str, Any]:

    return {

        "version": LAYOUT_VERSION,

        "layout_strategies": len(LayoutStrategy),

        "layout_directions": len(LayoutDirection),

        "hierarchical_layout": True,

        "architecture_layer_layout": True,

        "grid_layout": True,

        "strongly_connected_components": True,

        "cycle_handling": True,

        "crossing_reduction_heuristic": True,

        "node_collision_detection": True,

        "boundary_geometry": True,

        "boundary_intrusion_detection": True,

        "canvas_calculation": True,

        "source_consistency_validation": True,

        "deterministic_positioning": True,

        "frontend_position_export": True,

        "advanced_edge_routing": False,

        "automatic_boundary_packing": False,

        "requires_ai_provider": False,

        "requires_database": False,
    }