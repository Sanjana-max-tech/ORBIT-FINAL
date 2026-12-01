"""Deterministic architecture assurance for ORBIT.

Evaluates architecture documents against approved requirements
and existing architecture contracts.

This engine identifies structural defects, traceability gaps
and architecture review concerns.

It does not certify production readiness, execute tests,
modify architecture documents or approve AI-generated designs.
"""

import hashlib
import json
import time

from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
)

from app.schemas.architecture import ArchitectureDocument


ASSURANCE_VERSION = "1.0.0"


# ============================================================
# 1. ASSURANCE CLASSIFICATIONS
# ============================================================


class AssuranceDomain(str, Enum):

    REQUIREMENTS = "requirements"
    STRUCTURE = "structure"
    APPLICATION = "application"
    DEPENDENCIES = "dependencies"
    DATA = "data"
    API = "api"
    SECURITY = "security"
    DEPLOYMENT = "deployment"
    OPERATIONS = "operations"
    GOVERNANCE = "governance"
    VISUALIZATION = "visualization"


class AssuranceSeverity(str, Enum):

    BLOCKER = "BLOCKER"
    WARNING = "WARNING"
    INFORMATION = "INFORMATION"


class AssuranceStatus(str, Enum):

    BLOCKED = "blocked"
    REVIEW_REQUIRED = "review_required"
    STRUCTURALLY_READY = "structurally_ready"


# ============================================================
# 2. BASE MODEL
# ============================================================


class AssuranceModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. ASSURANCE CONFIGURATION
# ============================================================


class AssuranceConfiguration(AssuranceModel):

    require_components: bool = True

    require_requirement_coverage: bool = True

    require_data_ownership: bool = True

    require_api_ownership: bool = True

    require_runtime_mapping: bool = True

    require_security_review: bool = True

    require_operational_review: bool = True

    require_architecture_decisions: bool = True

    required_diagram_types: tuple[str, ...] = (
        "system",
        "component",
    )

    block_component_cycles: bool = False

    block_runtime_cycles: bool = False


# ============================================================
# 4. ASSURANCE FINDING
# ============================================================


class AssuranceFinding(AssuranceModel):

    finding_id: str

    code: str

    domain: AssuranceDomain

    severity: AssuranceSeverity

    message: str

    recommendation: str

    path: str | None = None

    related_requirement_ids: tuple[str, ...] = ()

    related_element_ids: tuple[str, ...] = ()

    principle_ids: tuple[str, ...] = ()


# ============================================================
# 5. REQUIREMENT COVERAGE
# ============================================================


class RequirementCoverage(AssuranceModel):

    requirement_id: str

    linked_elements: tuple[str, ...] = ()

    implementation_elements: tuple[str, ...] = ()

    explicit_coverage_claims: tuple[str, ...] = ()

    @computed_field
    @property
    def has_implementation_reference(self) -> bool:

        return bool(self.implementation_elements)


# ============================================================
# 6. DOMAIN ASSESSMENT
# ============================================================


class DomainAssessment(AssuranceModel):

    domain: AssuranceDomain

    blocker_count: int = Field(ge=0)

    warning_count: int = Field(ge=0)

    information_count: int = Field(ge=0)

    @computed_field
    @property
    def status(self) -> AssuranceStatus:

        if self.blocker_count:

            return AssuranceStatus.BLOCKED

        if self.warning_count:

            return AssuranceStatus.REVIEW_REQUIRED

        return AssuranceStatus.STRUCTURALLY_READY


# ============================================================
# 7. ASSURANCE REPORT
# ============================================================


class ArchitectureAssuranceReport(AssuranceModel):

    version: str = ASSURANCE_VERSION

    project_id: int = Field(gt=0)

    specification_id: int = Field(gt=0)

    specification_version: int = Field(ge=1)

    architecture_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    assurance_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    findings: tuple[AssuranceFinding, ...] = ()

    requirement_coverage: tuple[
        RequirementCoverage, ...
    ] = ()

    domain_assessments: tuple[
        DomainAssessment, ...
    ] = ()

    processing_time_ms: float = Field(ge=0)

    @computed_field
    @property
    def blocker_count(self) -> int:

        return sum(

            finding.severity == AssuranceSeverity.BLOCKER

            for finding in self.findings
        )

    @computed_field
    @property
    def warning_count(self) -> int:

        return sum(

            finding.severity == AssuranceSeverity.WARNING

            for finding in self.findings
        )

    @computed_field
    @property
    def information_count(self) -> int:

        return sum(

            finding.severity == AssuranceSeverity.INFORMATION

            for finding in self.findings
        )

    @computed_field
    @property
    def status(self) -> AssuranceStatus:

        if self.blocker_count:

            return AssuranceStatus.BLOCKED

        if self.warning_count:

            return AssuranceStatus.REVIEW_REQUIRED

        return AssuranceStatus.STRUCTURALLY_READY

    @computed_field
    @property
    def requirement_reference_percentage(self) -> float | None:

        if not self.requirement_coverage:

            return None

        covered = sum(

            item.has_implementation_reference

            for item in self.requirement_coverage
        )

        return round(

            covered / len(self.requirement_coverage) * 100,

            2,
        )

    @computed_field
    @property
    def eligible_for_human_review(self) -> bool:

        return self.blocker_count == 0

    @computed_field
    @property
    def human_review_required(self) -> bool:

        return True


# ============================================================
# 8. SERIALIZATION AND FINGERPRINTING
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


def unique_values(values) -> tuple:

    return tuple(dict.fromkeys(values))


# ============================================================
# 9. FINDING GENERATION
# ============================================================


def create_finding(
    *,
    code: str,
    domain: AssuranceDomain,
    severity: AssuranceSeverity,
    message: str,
    recommendation: str,
    path: str | None = None,
    requirement_ids=(),
    element_ids=(),
    principle_ids=(),
) -> AssuranceFinding:

    requirement_ids = tuple(
        sorted(set(requirement_ids))
    )

    element_ids = tuple(
        sorted(set(element_ids))
    )

    principle_ids = tuple(
        sorted(set(principle_ids))
    )

    finding_key = fingerprint({

        "code": code,

        "domain": domain.value,

        "path": path,

        "requirement_ids": requirement_ids,

        "element_ids": element_ids,

        "message": message,
    })

    return AssuranceFinding(

        finding_id=f"AF-{finding_key[:20].upper()}",

        code=code,

        domain=domain,

        severity=severity,

        message=message,

        recommendation=recommendation,

        path=path,

        related_requirement_ids=requirement_ids,

        related_element_ids=element_ids,

        principle_ids=principle_ids,
    )


# ============================================================
# 10. ARCHITECTURE ELEMENT COLLECTION
# ============================================================


def collect_design_elements(
    document: ArchitectureDocument,
) -> list[tuple[str, str, Any, bool]]:
    """Collect traceable architecture elements.

    The final boolean identifies implementation-oriented
    elements rather than drivers or governance records.
    """

    collections = (

        ("drivers", document.drivers, "id", False),

        ("modules", document.modules, "id", True),

        (
            "interfaces",
            document.interfaces,
            "id",
            True,
        ),

        (
            "system.components",
            document.system.components,
            "component_id",
            True,
        ),

        (
            "database.entities",
            document.database.entities,
            "entity_id",
            True,
        ),

        ("apis", document.apis, "api_id", True),

        (
            "security_controls",
            document.security_controls,
            "id",
            True,
        ),

        (
            "security.permissions",
            document.security.permissions,
            "id",
            True,
        ),

        (
            "integrations",
            document.integrations,
            "id",
            True,
        ),

        (
            "runtime_services",
            document.runtime_services,
            "id",
            True,
        ),

        (
            "operational_controls",
            document.operational_controls,
            "id",
            True,
        ),

        (
            "api_conventions",
            document.api_conventions,
            "id",
            False,
        ),

        (
            "decisions",
            document.decisions,
            "decision_id",
            False,
        ),
    )

    elements = []

    for path, items, identifier_field, implementation in collections:

        for index, item in enumerate(items):

            identifier = getattr(
                item,
                identifier_field,
            )

            elements.append((

                f"{path}[{index}]",

                identifier,

                item,

                implementation,
            ))

    return elements


# ============================================================
# 11. IDENTIFIER VALIDATION
# ============================================================


def validate_identifiers(
    document: ArchitectureDocument,
) -> list[AssuranceFinding]:

    findings = []

    seen = {}

    for path, identifier, _, _ in collect_design_elements(document):

        if not identifier or not identifier.strip():

            findings.append(create_finding(

                code="EMPTY_ELEMENT_IDENTIFIER",

                domain=AssuranceDomain.STRUCTURE,

                severity=AssuranceSeverity.BLOCKER,

                message="Architecture element has no identifier.",

                recommendation=(
                    "Assign a stable, unique identifier."
                ),

                path=path,
            ))

            continue

        collection = path.split("[", 1)[0]

        key = (collection, identifier)

        if key in seen:

            findings.append(create_finding(

                code="DUPLICATE_ELEMENT_IDENTIFIER",

                domain=AssuranceDomain.STRUCTURE,

                severity=AssuranceSeverity.BLOCKER,

                message=(
                    f"Duplicate identifier {identifier} "
                    f"in {collection}."
                ),

                recommendation=(
                    "Assign distinct identifiers and "
                    "update dependent references."
                ),

                path=path,

                element_ids=(identifier,),
            ))

        else:

            seen[key] = path

    return findings


# ============================================================
# 12. GENERIC REFERENCE VALIDATION
# ============================================================


def validate_references(
    *,
    references,
    valid_ids: set[str],
    domain: AssuranceDomain,
    path: str,
    owner_id: str,
    code: str,
) -> list[AssuranceFinding]:

    findings = []

    unknown_ids = set(references) - valid_ids

    for reference in sorted(unknown_ids):

        findings.append(create_finding(

            code=code,

            domain=domain,

            severity=AssuranceSeverity.BLOCKER,

            message=(
                f"{owner_id} references unknown "
                f"element {reference}."
            ),

            recommendation=(
                "Correct the reference or define "
                "the missing architecture element."
            ),

            path=path,

            element_ids=(owner_id, reference),
        ))

    return findings


# ============================================================
# 13. REQUIREMENT TRACEABILITY
# ============================================================


def assess_requirement_coverage(
    document: ArchitectureDocument,
    approved_requirement_ids: set[str],
    configuration: AssuranceConfiguration,
) -> tuple[
    list[RequirementCoverage],
    list[AssuranceFinding],
]:

    findings = []

    linked = {

        requirement_id: []

        for requirement_id in approved_requirement_ids
    }

    implementations = {

        requirement_id: []

        for requirement_id in approved_requirement_ids
    }

    coverage_claims = {

        requirement_id: []

        for requirement_id in approved_requirement_ids
    }

    for path, identifier, item, implementation in (
        collect_design_elements(document)
    ):

        references = item.related_requirement_ids

        qualified_id = f"{path}:{identifier}"

        for requirement_id in references:

            if requirement_id not in approved_requirement_ids:

                findings.append(create_finding(

                    code="UNKNOWN_REQUIREMENT_REFERENCE",

                    domain=AssuranceDomain.REQUIREMENTS,

                    severity=AssuranceSeverity.BLOCKER,

                    message=(
                        f"{identifier} references unapproved "
                        f"requirement {requirement_id}."
                    ),

                    recommendation=(
                        "Use requirement identifiers from "
                        "the approved specification."
                    ),

                    path=path,

                    requirement_ids=(requirement_id,),

                    element_ids=(identifier,),

                    principle_ids=("AP-GOV-001",),
                ))

                continue

            linked[requirement_id].append(
                qualified_id
            )

            if implementation:

                implementations[requirement_id].append(
                    qualified_id
                )

        # Explicit coverage descriptions are available
        # on the existing ArchitectureComponent contract.

        claims = getattr(
            item,
            "requirement_coverage",
            {},
        )

        for requirement_id, explanation in claims.items():

            if requirement_id not in approved_requirement_ids:

                findings.append(create_finding(

                    code="UNKNOWN_COVERAGE_CLAIM",

                    domain=AssuranceDomain.REQUIREMENTS,

                    severity=AssuranceSeverity.BLOCKER,

                    message=(
                        "Coverage claim references an "
                        "unknown requirement."
                    ),

                    recommendation=(
                        "Correct the requirement identifier."
                    ),

                    path=path,

                    requirement_ids=(requirement_id,),

                    element_ids=(identifier,),
                ))

                continue

            if requirement_id not in references:

                findings.append(create_finding(

                    code="UNLINKED_COVERAGE_CLAIM",

                    domain=AssuranceDomain.REQUIREMENTS,

                    severity=AssuranceSeverity.WARNING,

                    message=(
                        "Coverage explanation exists without "
                        "a corresponding requirement reference."
                    ),

                    recommendation=(
                        "Align the coverage explanation "
                        "with component traceability."
                    ),

                    path=path,

                    requirement_ids=(requirement_id,),

                    element_ids=(identifier,),
                ))

            if explanation and explanation.strip():

                coverage_claims[requirement_id].append(

                    f"{qualified_id}: {explanation}"
                )

    coverage = []

    for requirement_id in sorted(approved_requirement_ids):

        item = RequirementCoverage(

            requirement_id=requirement_id,

            linked_elements=unique_values(
                linked[requirement_id]
            ),

            implementation_elements=unique_values(
                implementations[requirement_id]
            ),

            explicit_coverage_claims=unique_values(
                coverage_claims[requirement_id]
            ),
        )

        coverage.append(item)

        if not item.has_implementation_reference:

            severity = (

                AssuranceSeverity.BLOCKER

                if configuration.require_requirement_coverage

                else AssuranceSeverity.WARNING
            )

            findings.append(create_finding(

                code="REQUIREMENT_IMPLEMENTATION_REFERENCE_MISSING",

                domain=AssuranceDomain.REQUIREMENTS,

                severity=severity,

                message=(
                    f"Requirement {requirement_id} has no "
                    "implementation-oriented reference."
                ),

                recommendation=(
                    "Identify the component, data entity, "
                    "API or control responsible for it."
                ),

                requirement_ids=(requirement_id,),

                principle_ids=("AP-GOV-001",),
            ))

    return coverage, findings


# ============================================================
# 14. CIRCULAR DEPENDENCY DETECTION
# ============================================================


def detect_dependency_cycles(
    graph: dict[str, list[str]],
) -> list[tuple[str, ...]]:
    """Detect dependency cycles using iterative DFS.

    Unknown references are ignored here because they are
    reported separately by reference validation.
    """

    state = {}

    cycles = set()

    for root in sorted(graph):

        if state.get(root, 0) != 0:

            continue

        path = [root]

        positions = {root: 0}

        state[root] = 1

        stack = [

            (root, iter(graph[root]))
        ]

        while stack:

            node, neighbors = stack[-1]

            try:

                neighbor = next(neighbors)

            except StopIteration:

                stack.pop()

                state[node] = 2

                positions.pop(node, None)

                path.pop()

                continue

            if neighbor not in graph:

                continue

            neighbor_state = state.get(
                neighbor,
                0,
            )

            if neighbor_state == 0:

                state[neighbor] = 1

                positions[neighbor] = len(path)

                path.append(neighbor)

                stack.append((

                    neighbor,

                    iter(graph[neighbor]),
                ))

            elif neighbor_state == 1:

                start = positions[neighbor]

                cycle = path[start:]

                rotations = [

                    tuple(cycle[index:] + cycle[:index])

                    for index in range(len(cycle))
                ]

                normalized = min(rotations)

                cycles.add(

                    normalized + (normalized[0],)
                )

    return sorted(cycles)


# ============================================================
# 15. DEPENDENCY GRAPH ASSESSMENT
# ============================================================


def assess_dependency_graph(
    graph: dict[str, list[str]],
    *,
    path: str,
    block_cycles: bool,
) -> list[AssuranceFinding]:

    findings = []

    valid_ids = set(graph)

    for owner_id, dependencies in graph.items():

        findings.extend(validate_references(

            references=dependencies,

            valid_ids=valid_ids,

            domain=AssuranceDomain.DEPENDENCIES,

            path=path,

            owner_id=owner_id,

            code="UNKNOWN_DEPENDENCY",
        ))

        if owner_id in dependencies:

            findings.append(create_finding(

                code="SELF_DEPENDENCY",

                domain=AssuranceDomain.DEPENDENCIES,

                severity=AssuranceSeverity.BLOCKER,

                message=(
                    f"{owner_id} depends on itself."
                ),

                recommendation=(
                    "Remove the invalid self-dependency."
                ),

                path=path,

                element_ids=(owner_id,),
            ))

    for cycle in detect_dependency_cycles(graph):

        if len(cycle) <= 2:

            continue

        severity = (

            AssuranceSeverity.BLOCKER

            if block_cycles

            else AssuranceSeverity.WARNING
        )

        findings.append(create_finding(

            code="CIRCULAR_DEPENDENCY",

            domain=AssuranceDomain.DEPENDENCIES,

            severity=severity,

            message=(
                "Circular dependency detected: "
                + " -> ".join(cycle)
            ),

            recommendation=(
                "Review component coupling and determine "
                "whether the dependency cycle is intentional."
            ),

            path=path,

            element_ids=cycle,

            principle_ids=(
                "AP-STR-004",
                "AP-STR-005",
            ),
        ))

    return findings


# ============================================================
# 16. APPLICATION ARCHITECTURE
# ============================================================


def assess_application_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    components = document.system.components

    component_ids = {

        component.component_id

        for component in components
    }

    module_ids = {

        module.id

        for module in document.modules
    }

    interface_ids = {

        interface.id

        for interface in document.interfaces
    }

    if configuration.require_components and not components:

        findings.append(create_finding(

            code="APPLICATION_COMPONENTS_MISSING",

            domain=AssuranceDomain.APPLICATION,

            severity=AssuranceSeverity.BLOCKER,

            message="Architecture contains no components.",

            recommendation=(
                "Define application components and "
                "their responsibilities."
            ),

            path="system.components",
        ))

    if not document.system.architectural_style.strip():

        findings.append(create_finding(

            code="ARCHITECTURAL_STYLE_UNSPECIFIED",

            domain=AssuranceDomain.APPLICATION,

            severity=AssuranceSeverity.WARNING,

            message="Architectural style is unspecified.",

            recommendation=(
                "Document the selected architecture style "
                "and its supporting rationale."
            ),

            path="system.architectural_style",
        ))

    for component in components:

        component_id = component.component_id

        path = f"system.components.{component_id}"

        if not any(
            value.strip()
            for value in component.responsibilities
        ):

            findings.append(create_finding(

                code="COMPONENT_RESPONSIBILITY_MISSING",

                domain=AssuranceDomain.APPLICATION,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"{component_id} has no defined "
                    "responsibilities."
                ),

                recommendation=(
                    "Define the component's functional "
                    "responsibility and boundary."
                ),

                path=path,

                element_ids=(component_id,),

                principle_ids=("AP-STR-003",),
            ))

        if component.module_id is not None:

            findings.extend(validate_references(

                references=(component.module_id,),

                valid_ids=module_ids,

                domain=AssuranceDomain.APPLICATION,

                path=path,

                owner_id=component_id,

                code="UNKNOWN_COMPONENT_MODULE",
            ))

        findings.extend(validate_references(

            references=(
                component.provided_interfaces
                + component.required_interfaces
            ),

            valid_ids=interface_ids,

            domain=AssuranceDomain.APPLICATION,

            path=path,

            owner_id=component_id,

            code="UNKNOWN_COMPONENT_INTERFACE",
        ))

    for interface in document.interfaces:

        findings.extend(validate_references(

            references=(interface.owner_component_id,),

            valid_ids=component_ids,

            domain=AssuranceDomain.APPLICATION,

            path="interfaces",

            owner_id=interface.id,

            code="UNKNOWN_INTERFACE_OWNER",
        ))

        if not interface.contract.strip():

            findings.append(create_finding(

                code="INTERFACE_CONTRACT_MISSING",

                domain=AssuranceDomain.APPLICATION,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Interface {interface.id} "
                    "has no defined contract."
                ),

                recommendation=(
                    "Document interface inputs, outputs "
                    "and expected behavior."
                ),

                element_ids=(interface.id,),

                principle_ids=("AP-INT-001",),
            ))

    graph = {

        component.component_id: component.dependencies

        for component in components
    }

    findings.extend(assess_dependency_graph(

        graph,

        path="system.components.dependencies",

        block_cycles=configuration.block_component_cycles,
    ))

    return findings


# ============================================================
# 17. DATA ARCHITECTURE
# ============================================================


def assess_data_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    entities = document.database.entities

    entity_ids = {

        entity.entity_id

        for entity in entities
    }

    for entity in entities:

        entity_id = entity.entity_id

        path = f"database.entities.{entity_id}"

        attribute_names = [

            attribute.name

            for attribute in entity.attributes
        ]

        if len(attribute_names) != len(set(attribute_names)):

            findings.append(create_finding(

                code="DUPLICATE_ENTITY_ATTRIBUTE",

                domain=AssuranceDomain.DATA,

                severity=AssuranceSeverity.BLOCKER,

                message=(
                    f"{entity_id} contains duplicate attributes."
                ),

                recommendation=(
                    "Assign unique attribute names."
                ),

                path=path,

                element_ids=(entity_id,),
            ))

        findings.extend(validate_references(

            references=entity.primary_keys,

            valid_ids=set(attribute_names),

            domain=AssuranceDomain.DATA,

            path=path,

            owner_id=entity_id,

            code="UNKNOWN_PRIMARY_KEY_ATTRIBUTE",
        ))

        if not entity.primary_keys:

            findings.append(create_finding(

                code="ENTITY_PRIMARY_KEY_UNSPECIFIED",

                domain=AssuranceDomain.DATA,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"{entity_id} has no primary key definition."
                ),

                recommendation=(
                    "Define its identity mechanism or "
                    "document why a primary key is unnecessary."
                ),

                path=path,

                element_ids=(entity_id,),
            ))

        if configuration.require_data_ownership:

            if not entity.data_owner or not entity.data_owner.strip():

                findings.append(create_finding(

                    code="DATA_OWNER_UNSPECIFIED",

                    domain=AssuranceDomain.DATA,

                    severity=AssuranceSeverity.WARNING,

                    message=(
                        f"{entity_id} has no defined data owner."
                    ),

                    recommendation=(
                        "Identify the authoritative owner "
                        "of this entity."
                    ),

                    path=path,

                    element_ids=(entity_id,),

                    principle_ids=("AP-DAT-001",),
                ))

        if entity.sensitivity == "unknown":

            findings.append(create_finding(

                code="DATA_SENSITIVITY_UNKNOWN",

                domain=AssuranceDomain.DATA,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Data sensitivity for {entity_id} "
                    "has not been classified."
                ),

                recommendation=(
                    "Review the entity's data classification "
                    "and protection requirements."
                ),

                path=path,

                element_ids=(entity_id,),

                principle_ids=("AP-SEC-003",),
            ))

    for index, relationship in enumerate(
        document.database.relationships
    ):

        findings.extend(validate_references(

            references=(

                relationship.from_entity,

                relationship.to_entity,
            ),

            valid_ids=entity_ids,

            domain=AssuranceDomain.DATA,

            path=f"database.relationships[{index}]",

            owner_id=f"relationship-{index}",

            code="UNKNOWN_RELATIONSHIP_ENTITY",
        ))

    if entities and not document.database.selection.strip():

        findings.append(create_finding(

            code="DATABASE_TECHNOLOGY_UNSPECIFIED",

            domain=AssuranceDomain.DATA,

            severity=AssuranceSeverity.WARNING,

            message="Database technology is unspecified.",

            recommendation=(
                "Document the selected persistence "
                "technology and its justification."
            ),

            path="database.selection",
        ))

    return findings


# ============================================================
# 18. API ARCHITECTURE
# ============================================================


def assess_api_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    component_ids = {

        component.component_id

        for component in document.system.components
    }

    entity_ids = {

        entity.entity_id

        for entity in document.database.entities
    }

    control_ids = {

        control.id

        for control in document.security_controls
    }

    valid_methods = {

        "GET", "POST", "PUT", "PATCH",

        "DELETE", "HEAD", "OPTIONS",

        "TRACE", "CONNECT",
    }

    seen_routes = set()

    for api in document.apis:

        api_id = api.api_id

        path = f"apis.{api_id}"

        method = api.method.strip().upper()

        endpoint = api.endpoint.strip()

        route = (method, endpoint)

        if method not in valid_methods or not endpoint:

            findings.append(create_finding(

                code="INVALID_API_DEFINITION",

                domain=AssuranceDomain.API,

                severity=AssuranceSeverity.BLOCKER,

                message=(
                    f"API {api_id} has an invalid method "
                    "or missing endpoint."
                ),

                recommendation=(
                    "Define a valid HTTP method and endpoint."
                ),

                path=path,

                element_ids=(api_id,),
            ))

        if route in seen_routes:

            findings.append(create_finding(

                code="DUPLICATE_API_ROUTE",

                domain=AssuranceDomain.API,

                severity=AssuranceSeverity.BLOCKER,

                message=(
                    f"Duplicate API route: {method} {endpoint}."
                ),

                recommendation=(
                    "Ensure each API operation has "
                    "a unique method and route."
                ),

                path=path,

                element_ids=(api_id,),
            ))

        seen_routes.add(route)

        if configuration.require_api_ownership:

            findings.extend(validate_references(

                references=(api.owner_component_id,),

                valid_ids=component_ids,

                domain=AssuranceDomain.API,

                path=path,

                owner_id=api_id,

                code="INVALID_API_OWNER",
            ))

        findings.extend(validate_references(

            references=api.related_components,

            valid_ids=component_ids,

            domain=AssuranceDomain.API,

            path=path,

            owner_id=api_id,

            code="UNKNOWN_API_COMPONENT",
        ))

        findings.extend(validate_references(

            references=(
                api.entity_ids + api.owned_entity_ids
            ),

            valid_ids=entity_ids,

            domain=AssuranceDomain.API,

            path=path,

            owner_id=api_id,

            code="UNKNOWN_API_ENTITY",
        ))

        if api.authorization_control_id is not None:

            findings.extend(validate_references(

                references=(api.authorization_control_id,),

                valid_ids=control_ids,

                domain=AssuranceDomain.SECURITY,

                path=path,

                owner_id=api_id,

                code="UNKNOWN_API_AUTHORIZATION_CONTROL",
            ))

        if api.authentication_required:

            if not (
                api.authentication_scheme
                or document.security.api_auth_scheme
            ):

                findings.append(create_finding(

                    code="API_AUTHENTICATION_SCHEME_MISSING",

                    domain=AssuranceDomain.SECURITY,

                    severity=AssuranceSeverity.WARNING,

                    message=(
                        f"Protected API {api_id} has "
                        "no authentication scheme."
                    ),

                    recommendation=(
                        "Specify the authentication "
                        "mechanism for this API."
                    ),

                    path=path,

                    element_ids=(api_id,),
                ))

            if not (
                api.authorization_requirements.strip()
                or api.authorization_control_id
            ):

                findings.append(create_finding(

                    code="API_AUTHORIZATION_UNSPECIFIED",

                    domain=AssuranceDomain.SECURITY,

                    severity=AssuranceSeverity.WARNING,

                    message=(
                        f"API {api_id} has no explicit "
                        "authorization definition."
                    ),

                    recommendation=(
                        "Define permitted actions and "
                        "authorization enforcement."
                    ),

                    path=path,

                    element_ids=(api_id,),

                    principle_ids=("AP-SEC-002",),
                ))

        elif method in {"POST", "PUT", "PATCH", "DELETE"}:

            findings.append(create_finding(

                code="PUBLIC_MUTATING_API",

                domain=AssuranceDomain.SECURITY,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"{method} {endpoint} permits "
                    "unauthenticated requests."
                ),

                recommendation=(
                    "Confirm that public access is intentional "
                    "and appropriate for the operation."
                ),

                path=path,

                element_ids=(api_id,),
            ))

    return findings


# ============================================================
# 19. SECURITY ARCHITECTURE
# ============================================================


def assess_security_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    component_ids = {

        component.component_id

        for component in document.system.components
    }

    permission_ids = {

        permission.id

        for permission in document.security.permissions
    }

    entity_index = {

        entity.entity_id: entity

        for entity in document.database.entities
    }

    for control in document.security_controls:

        path = f"security_controls.{control.id}"

        reference_groups = (

            (
                control.permission_ids,
                permission_ids,
                "UNKNOWN_SECURITY_PERMISSION",
            ),

            (
                control.entity_ids,
                set(entity_index),
                "UNKNOWN_SECURITY_ENTITY",
            ),

            (
                control.enforcement_component_ids,
                component_ids,
                "UNKNOWN_SECURITY_ENFORCEMENT_COMPONENT",
            ),
        )

        for references, valid_ids, code in reference_groups:

            findings.extend(validate_references(

                references=references,

                valid_ids=valid_ids,

                domain=AssuranceDomain.SECURITY,

                path=path,

                owner_id=control.id,

                code=code,
            ))

        if not control.enforcement_component_ids:

            findings.append(create_finding(

                code="SECURITY_ENFORCEMENT_UNSPECIFIED",

                domain=AssuranceDomain.SECURITY,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Security control {control.id} has "
                    "no enforcement component."
                ),

                recommendation=(
                    "Identify where the security policy "
                    "is enforced."
                ),

                path=path,

                element_ids=(control.id,),
            ))

        for rule in control.ownership_rules:

            entity = entity_index.get(
                rule.entity_id
            )

            if entity is None:

                findings.extend(validate_references(

                    references=(rule.entity_id,),

                    valid_ids=set(entity_index),

                    domain=AssuranceDomain.SECURITY,

                    path=path,

                    owner_id=control.id,

                    code="UNKNOWN_OWNERSHIP_RULE_ENTITY",
                ))

                continue

            attribute_names = {

                attribute.name

                for attribute in entity.attributes
            }

            findings.extend(validate_references(

                references=(rule.owner_attribute,),

                valid_ids=attribute_names,

                domain=AssuranceDomain.SECURITY,

                path=path,

                owner_id=control.id,

                code="UNKNOWN_OWNERSHIP_ATTRIBUTE",
            ))

    if configuration.require_security_review:

        if not document.security.trust_boundaries:

            findings.append(create_finding(

                code="TRUST_BOUNDARIES_UNSPECIFIED",

                domain=AssuranceDomain.SECURITY,

                severity=AssuranceSeverity.WARNING,

                message="Trust boundaries are not documented.",

                recommendation=(
                    "Identify trust zones and security "
                    "controls at their boundaries."
                ),

                path="security.trust_boundaries",

                principle_ids=("AP-SEC-004",),
            ))

        if not document.security.threat_considerations:

            findings.append(create_finding(

                code="THREAT_ANALYSIS_MISSING",

                domain=AssuranceDomain.SECURITY,

                severity=AssuranceSeverity.WARNING,

                message="Threat considerations are missing.",

                recommendation=(
                    "Perform threat analysis appropriate "
                    "to the application and its data."
                ),

                path="security.threat_considerations",

                principle_ids=("AP-SEC-001",),
            ))

    return findings


# ============================================================
# 20. DEPLOYMENT ARCHITECTURE
# ============================================================


def assess_deployment_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    component_ids = {

        component.component_id

        for component in document.system.components
    }

    deployed_components = set()

    for service in document.runtime_services:

        path = f"runtime_services.{service.id}"

        findings.extend(validate_references(

            references=service.component_ids,

            valid_ids=component_ids,

            domain=AssuranceDomain.DEPLOYMENT,

            path=path,

            owner_id=service.id,

            code="UNKNOWN_RUNTIME_COMPONENT",
        ))

        deployed_components.update(
            service.component_ids
        )

        if service.critical and not service.health_check.strip():

            findings.append(create_finding(

                code="CRITICAL_SERVICE_HEALTH_CHECK_MISSING",

                domain=AssuranceDomain.DEPLOYMENT,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Critical service {service.id} "
                    "has no defined health check."
                ),

                recommendation=(
                    "Specify service health verification."
                ),

                path=path,

                element_ids=(service.id,),
            ))

        if service.critical and not service.failure_behavior.strip():

            findings.append(create_finding(

                code="CRITICAL_SERVICE_FAILURE_BEHAVIOR_MISSING",

                domain=AssuranceDomain.DEPLOYMENT,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Failure behavior for critical service "
                    f"{service.id} is unspecified."
                ),

                recommendation=(
                    "Define expected behavior during "
                    "service failure."
                ),

                path=path,

                element_ids=(service.id,),

                principle_ids=("AP-REL-001",),
            ))

    if configuration.require_runtime_mapping:

        for component_id in sorted(
            component_ids - deployed_components
        ):

            findings.append(create_finding(

                code="COMPONENT_RUNTIME_MAPPING_MISSING",

                domain=AssuranceDomain.DEPLOYMENT,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Component {component_id} has "
                    "no runtime mapping."
                ),

                recommendation=(
                    "Identify the runtime service or explain "
                    "why no independent mapping is needed."
                ),

                element_ids=(component_id,),
            ))

    graph = {

        service.id: service.dependencies

        for service in document.runtime_services
    }

    findings.extend(assess_dependency_graph(

        graph,

        path="runtime_services.dependencies",

        block_cycles=configuration.block_runtime_cycles,
    ))

    if not document.deployment.topology.strip():

        findings.append(create_finding(

            code="DEPLOYMENT_TOPOLOGY_UNSPECIFIED",

            domain=AssuranceDomain.DEPLOYMENT,

            severity=AssuranceSeverity.WARNING,

            message="Deployment topology is unspecified.",

            recommendation=(
                "Document the intended runtime topology "
                "and infrastructure boundaries."
            ),

            path="deployment.topology",
        ))

    return findings


# ============================================================
# 21. OPERATIONAL ARCHITECTURE
# ============================================================


def assess_operational_architecture(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    service_ids = {

        service.id

        for service in document.runtime_services
    }

    service_controls = {

        service_id: set()

        for service_id in service_ids
    }

    for control in document.operational_controls:

        findings.extend(validate_references(

            references=control.service_ids,

            valid_ids=service_ids,

            domain=AssuranceDomain.OPERATIONS,

            path=f"operational_controls.{control.id}",

            owner_id=control.id,

            code="UNKNOWN_OPERATIONAL_SERVICE",
        ))

        for service_id in control.service_ids:

            if service_id in service_controls:

                service_controls[service_id].add(
                    control.kind
                )

        if not control.responsibility.strip():

            findings.append(create_finding(

                code="OPERATIONAL_RESPONSIBILITY_MISSING",

                domain=AssuranceDomain.OPERATIONS,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Operational control {control.id} "
                    "has no defined responsibility."
                ),

                recommendation=(
                    "Identify operational ownership "
                    "and responsibility."
                ),

                element_ids=(control.id,),

                principle_ids=("AP-OPS-002",),
            ))

    if not configuration.require_operational_review:

        return findings

    for service in document.runtime_services:

        controls = service_controls[service.id]

        if service.critical:

            observability_controls = {

                "logging",

                "metrics",

                "tracing",

                "error_monitoring",
            }

            if not controls.intersection(
                observability_controls
            ):

                findings.append(create_finding(

                    code="CRITICAL_SERVICE_OBSERVABILITY_MISSING",

                    domain=AssuranceDomain.OPERATIONS,

                    severity=AssuranceSeverity.WARNING,

                    message=(
                        f"Critical service {service.id} "
                        "has no observability control."
                    ),

                    recommendation=(
                        "Define appropriate logging, metrics "
                        "and monitoring responsibilities."
                    ),

                    element_ids=(service.id,),

                    principle_ids=("AP-OPS-001",),
                ))

        if service.kind == "database":

            for required_control in ("backup", "recovery"):

                if required_control not in controls:

                    findings.append(create_finding(

                        code="DATABASE_RESILIENCE_CONTROL_MISSING",

                        domain=AssuranceDomain.OPERATIONS,

                        severity=AssuranceSeverity.WARNING,

                        message=(
                            f"Database service {service.id} "
                            f"has no {required_control} control."
                        ),

                        recommendation=(
                            "Define and review the database "
                            f"{required_control} strategy."
                        ),

                        element_ids=(service.id,),

                        principle_ids=("AP-REL-002",),
                    ))

    return findings


# ============================================================
# 22. ARCHITECTURE GOVERNANCE
# ============================================================


def assess_architecture_governance(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    if (
        configuration.require_architecture_decisions
        and not document.decisions
    ):

        findings.append(create_finding(

            code="ARCHITECTURE_DECISIONS_MISSING",

            domain=AssuranceDomain.GOVERNANCE,

            severity=AssuranceSeverity.WARNING,

            message="No architecture decisions are documented.",

            recommendation=(
                "Record significant architecture decisions "
                "and their rationale."
            ),

            path="decisions",

            principle_ids=("AP-GOV-002",),
        ))

    for decision in document.decisions:

        if not decision.decision.strip() or not decision.rationale.strip():

            findings.append(create_finding(

                code="ARCHITECTURE_DECISION_RATIONALE_MISSING",

                domain=AssuranceDomain.GOVERNANCE,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Decision {decision.decision_id} "
                    "has incomplete decision information."
                ),

                recommendation=(
                    "Document the decision, rationale "
                    "and relevant alternatives."
                ),

                element_ids=(decision.decision_id,),

                principle_ids=("AP-GOV-002",),
            ))

        if (
            decision.status == "accepted"
            and decision.decision_source == "ai_proposal"
        ):

            findings.append(create_finding(

                code="AI_DECISION_APPROVAL_REQUIRES_EVIDENCE",

                domain=AssuranceDomain.GOVERNANCE,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"AI-originated decision {decision.decision_id} "
                    "is marked accepted."
                ),

                recommendation=(
                    "Verify that an authorized reviewer "
                    "explicitly accepted this decision."
                ),

                element_ids=(decision.decision_id,),

                principle_ids=("AP-GOV-004",),
            ))

    return findings


# ============================================================
# 23. VISUALIZATION ASSURANCE
# ============================================================


def assess_architecture_visualization(
    document: ArchitectureDocument,
    configuration: AssuranceConfiguration,
) -> list[AssuranceFinding]:

    findings = []

    diagram_types = {

        diagram.diagram_type

        for diagram in document.diagrams

        if diagram.source.strip()
    }

    for diagram_type in configuration.required_diagram_types:

        if diagram_type not in diagram_types:

            findings.append(create_finding(

                code="REQUIRED_ARCHITECTURE_DIAGRAM_MISSING",

                domain=AssuranceDomain.VISUALIZATION,

                severity=AssuranceSeverity.WARNING,

                message=(
                    f"Required {diagram_type} diagram is missing."
                ),

                recommendation=(
                    "Generate the diagram from the "
                    "authoritative architecture model."
                ),

                path="diagrams",

                principle_ids=("AP-GOV-003",),
            ))

    if document.diagrams:

        findings.append(create_finding(

            code="DIAGRAM_SEMANTIC_VALIDATION_PENDING",

            domain=AssuranceDomain.VISUALIZATION,

            severity=AssuranceSeverity.INFORMATION,

            message=(
                "Diagram presence was assessed, but "
                "diagram semantics were not validated."
            ),

            recommendation=(
                "Validate diagram nodes and relationships "
                "against the canonical architecture model."
            ),

            path="diagrams",
        ))

    return findings


# ============================================================
# 24. DOMAIN ASSESSMENT GENERATION
# ============================================================


def build_domain_assessments(
    findings: list[AssuranceFinding],
) -> tuple[DomainAssessment, ...]:

    assessments = []

    for domain in AssuranceDomain:

        domain_findings = [

            finding

            for finding in findings

            if finding.domain == domain
        ]

        assessments.append(DomainAssessment(

            domain=domain,

            blocker_count=sum(

                item.severity == AssuranceSeverity.BLOCKER

                for item in domain_findings
            ),

            warning_count=sum(

                item.severity == AssuranceSeverity.WARNING

                for item in domain_findings
            ),

            information_count=sum(

                item.severity == AssuranceSeverity.INFORMATION

                for item in domain_findings
            ),
        ))

    return tuple(assessments)


# ============================================================
# 25. MAIN ARCHITECTURE ASSURANCE ENGINE
# ============================================================


def assess_architecture(
    document: ArchitectureDocument,
    *,
    project_id: int,
    specification_id: int,
    specification_version: int,
    approved_requirement_ids: set[str],
    configuration: AssuranceConfiguration | None = None,
) -> ArchitectureAssuranceReport:

    started = time.perf_counter()

    if project_id <= 0:

        raise ValueError("Invalid project identifier.")

    if specification_id <= 0 or specification_version < 1:

        raise ValueError("Invalid specification identity.")

    if not approved_requirement_ids:

        raise ValueError(
            "Architecture assurance requires "
            "approved requirement identifiers."
        )

    if any(

        not isinstance(code, str) or not code.strip()

        for code in approved_requirement_ids
    ):

        raise ValueError(
            "Approved requirement identifiers are invalid."
        )

    if configuration is None:

        configuration = AssuranceConfiguration()

    findings = []

    architecture_fingerprint = fingerprint(

        document.model_dump(mode="json")
    )

    findings.extend(

        validate_identifiers(document)
    )

    coverage, coverage_findings = assess_requirement_coverage(

        document,

        approved_requirement_ids,

        configuration,
    )

    findings.extend(coverage_findings)

    findings.extend(assess_application_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_data_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_api_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_security_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_deployment_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_operational_architecture(

        document,

        configuration,
    ))

    findings.extend(assess_architecture_governance(

        document,

        configuration,
    ))

    findings.extend(assess_architecture_visualization(

        document,

        configuration,
    ))

    # Structural validation does not establish
    # semantic or operational correctness.

    findings.append(create_finding(

        code="SEMANTIC_ASSURANCE_REQUIRED",

        domain=AssuranceDomain.GOVERNANCE,

        severity=AssuranceSeverity.INFORMATION,

        message=(
            "Deterministic assurance does not establish "
            "business correctness, security compliance "
            "or production readiness."
        ),

        recommendation=(
            "Perform semantic architecture review and "
            "verify applicable quality scenarios."
        ),
    ))

    severity_order = {

        AssuranceSeverity.BLOCKER: 0,

        AssuranceSeverity.WARNING: 1,

        AssuranceSeverity.INFORMATION: 2,
    }

    unique_findings = {

        finding.finding_id: finding

        for finding in findings
    }

    findings = sorted(

        unique_findings.values(),

        key=lambda item: (

            severity_order[item.severity],

            item.domain.value,

            item.code,

            item.finding_id,
        ),
    )

    domain_assessments = build_domain_assessments(
        findings
    )

    assurance_fingerprint = fingerprint({

        "version": ASSURANCE_VERSION,

        "project_id": project_id,

        "specification_id": specification_id,

        "specification_version": specification_version,

        "approved_requirement_ids": sorted(
            approved_requirement_ids
        ),

        "architecture_fingerprint": (
            architecture_fingerprint
        ),

        "configuration": configuration.model_dump(
            mode="json"
        ),

        "findings": [

            finding.model_dump(mode="json")

            for finding in findings
        ],

        "requirement_coverage": [

            item.model_dump(mode="json")

            for item in coverage
        ],
    })

    return ArchitectureAssuranceReport(

        project_id=project_id,

        specification_id=specification_id,

        specification_version=specification_version,

        architecture_fingerprint=architecture_fingerprint,

        assurance_fingerprint=assurance_fingerprint,

        findings=tuple(findings),

        requirement_coverage=tuple(coverage),

        domain_assessments=domain_assessments,

        processing_time_ms=round(

            (time.perf_counter() - started) * 1000,

            2,
        ),
    )


# ============================================================
# 26. ASSURANCE REVIEW GATE
# ============================================================


def require_structural_review_readiness(
    report: ArchitectureAssuranceReport,
    document: ArchitectureDocument,
) -> ArchitectureAssuranceReport:

    current_fingerprint = fingerprint(

        document.model_dump(mode="json")
    )

    if current_fingerprint != report.architecture_fingerprint:

        raise ValueError(
            "Architecture changed after assurance. "
            "Run assurance again."
        )

    if report.blocker_count:

        raise ValueError(

            f"Architecture has {report.blocker_count} "
            "blocking assurance findings."
        )

    return report


# ============================================================
# 27. FRONTEND AND DOWNSTREAM SUMMARY
# ============================================================


def summarize_architecture_assurance(
    report: ArchitectureAssuranceReport,
) -> dict[str, Any]:

    return {

        "version": report.version,

        "project_id": report.project_id,

        "specification_id": report.specification_id,

        "specification_version": (
            report.specification_version
        ),

        "status": report.status.value,

        "blocker_count": report.blocker_count,

        "warning_count": report.warning_count,

        "information_count": report.information_count,

        "requirement_reference_percentage": (
            report.requirement_reference_percentage
        ),

        "eligible_for_human_review": (
            report.eligible_for_human_review
        ),

        "human_review_required": True,

        "domains": [

            assessment.model_dump(mode="json")

            for assessment in report.domain_assessments
        ],

        "assurance_fingerprint": (
            report.assurance_fingerprint
        ),

        "processing_time_ms": report.processing_time_ms,
    }


# ============================================================
# 28. ENGINE DIAGNOSTICS
# ============================================================


def get_assurance_engine_summary() -> dict[str, Any]:

    return {

        "version": ASSURANCE_VERSION,

        "total_domains": len(AssuranceDomain),

        "domains": [

            domain.value

            for domain in AssuranceDomain
        ],

        "deterministic_validation": True,

        "requirement_reference_validation": True,

        "duplicate_identifier_detection": True,

        "dependency_cycle_detection": True,

        "data_relationship_validation": True,

        "api_route_validation": True,

        "security_reference_validation": True,

        "runtime_mapping_assessment": True,

        "operational_readiness_assessment": True,

        "architecture_fingerprinting": True,

        "diagram_presence_validation": True,

        "diagram_semantic_validation": False,

        "semantic_requirement_validation": False,

        "requires_ai_provider": False,

        "requires_database": False,

        "automatically_approves_architecture": False,
    }