"""Convert ORBIT architecture documents into canonical models.

The existing ArchitectureDocument remains the source of truth.

This builder creates deterministic architecture elements,
relationships, views and requirement traces.

No AI calls, database writes or automatic approvals occur here.
"""

import hashlib
import json

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from app.schemas.architecture import ArchitectureDocument

from app.schemas.canonical_architecture import (
    ArchitectureSource,
    ArchitectureElement,
    ArchitectureRelationship,
    ArchitectureBoundary,
    ArchitectureView,
    CanonicalArchitectureDecision,
    CanonicalArchitectureModel,
    SourceReference,
    RequirementTrace,
    ElementType,
    ArchitectureLayer,
    ElementOrigin,
    ElementLifecycle,
    Criticality,
    InformationSensitivity,
    RelationshipType,
    CommunicationMode,
    BoundaryType,
    ViewType,
    ViewAudience,
    ModelStatus,
    DecisionStatus,
    TraceType,
)


BUILDER_VERSION = "1.0.0"


# ============================================================
# 1. ERROR CONTRACT
# ============================================================


class CanonicalArchitectureBuilderError(ValueError):

    pass


# ============================================================
# 2. SERIALIZATION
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


def unique_strings(values) -> tuple[str, ...]:

    return tuple(
        dict.fromkeys(
            value.strip()
            for value in values
            if isinstance(value, str) and value.strip()
        )
    )


def stable_identifier(
    prefix: str,
    value: Any,
) -> str:

    return f"{prefix}:{fingerprint(value)[:24]}"


def qualified_identifier(
    prefix: str,
    identifier: str,
) -> str:

    if not isinstance(identifier, str) or not identifier.strip():

        raise CanonicalArchitectureBuilderError(
            f"Missing identifier for {prefix}."
        )

    encoded = quote(identifier, safe="")

    result = f"{prefix}:{encoded}"

    if len(result) > 200:

        return stable_identifier(
            prefix,
            identifier,
        )

    return result


# ============================================================
# 3. BUILD STATE
# ============================================================


@dataclass
class BuildState:

    approved_requirement_ids: set[str]

    elements: dict[str, ArchitectureElement] = field(
        default_factory=dict
    )

    relationships: dict[str, ArchitectureRelationship] = field(
        default_factory=dict
    )

    boundaries: dict[str, ArchitectureBoundary] = field(
        default_factory=dict
    )

    decisions: dict[str, CanonicalArchitectureDecision] = field(
        default_factory=dict
    )

    traces: dict[str, RequirementTrace] = field(
        default_factory=dict
    )

    warnings: list[str] = field(
        default_factory=list
    )


# ============================================================
# 4. SOURCE PROVENANCE
# ============================================================


def source_reference(
    path: str,
    original_id: str | None = None,
    description: str = "",
    origin: ElementOrigin = (
        ElementOrigin.GENERATED_ARCHITECTURE
    ),
) -> SourceReference:

    return SourceReference(
        source_type=origin,
        source_reference="ArchitectureDocument",
        source_path=path,
        source_element_id=original_id,
        description=description,
    )


# ============================================================
# 5. REQUIREMENT VALIDATION
# ============================================================


def validate_requirement_ids(
    state: BuildState,
    requirement_ids,
    path: str,
) -> tuple[str, ...]:

    references = unique_strings(
        requirement_ids
    )

    unknown = (
        set(references)
        - state.approved_requirement_ids
    )

    if unknown:

        raise CanonicalArchitectureBuilderError(
            f"Unknown requirements at {path}: "
            + ", ".join(sorted(unknown))
        )

    return references


# ============================================================
# 6. ELEMENT REGISTRATION
# ============================================================


def register_element(
    state: BuildState,
    *,
    element_id: str,
    name: str,
    element_type: ElementType,
    layer: ArchitectureLayer,
    path: str,
    original_id: str | None = None,
    description: str = "",
    responsibilities=(),
    technologies=(),
    parent_element_id: str | None = None,
    requirement_ids=(),
    sensitivity: InformationSensitivity = (
        InformationSensitivity.UNKNOWN
    ),
    criticality: Criticality = (
        Criticality.UNSPECIFIED
    ),
    origin: ElementOrigin = (
        ElementOrigin.GENERATED_ARCHITECTURE
    ),
    external: bool = False,
    tags=(),
) -> ArchitectureElement:

    if element_id in state.elements:

        raise CanonicalArchitectureBuilderError(
            f"Duplicate canonical element: {element_id}"
        )

    element = ArchitectureElement(

        element_id=element_id,

        name=name,

        element_type=element_type,

        layer=layer,

        description=description,

        responsibilities=unique_strings(
            responsibilities
        ),

        technologies=unique_strings(
            technologies
        ),

        parent_element_id=parent_element_id,

        related_requirement_ids=validate_requirement_ids(
            state,
            requirement_ids,
            path,
        ),

        source_references=(

            source_reference(
                path,
                original_id,
                origin=origin,
            ),
        ),

        lifecycle=ElementLifecycle.PROPOSED,

        criticality=criticality,

        sensitivity=sensitivity,

        origin=origin,

        external=external,

        tags=unique_strings(tags),
    )

    state.elements[element_id] = element

    return element


# ============================================================
# 7. RELATIONSHIP REGISTRATION
# ============================================================


def register_relationship(
    state: BuildState,
    *,
    source_id: str,
    target_id: str,
    relationship_type: RelationshipType,
    description: str,
    path: str,
    requirement_ids=(),
    protocol: str | None = None,
    data_exchanged=(),
    communication_mode: CommunicationMode = (
        CommunicationMode.UNSPECIFIED
    ),
) -> ArchitectureRelationship:

    if source_id not in state.elements:

        raise CanonicalArchitectureBuilderError(
            f"Unknown relationship source: {source_id}"
        )

    if target_id not in state.elements:

        raise CanonicalArchitectureBuilderError(
            f"Unknown relationship target: {target_id}"
        )

    if source_id == target_id:

        raise CanonicalArchitectureBuilderError(
            f"Self-referencing relationship at {path}."
        )

    requirements = validate_requirement_ids(
        state,
        requirement_ids,
        path,
    )

    relationship_id = stable_identifier(

        "relationship",

        {
            "source": source_id,
            "target": target_id,
            "type": relationship_type.value,
            "description": description,
            "protocol": protocol,
            "communication_mode": communication_mode.value,
            "data_exchanged": unique_strings(data_exchanged),
        },
    )

    reference = source_reference(path)

    existing = state.relationships.get(
        relationship_id
    )

    if existing is not None:

        updated = existing.model_copy(

            update={

                "related_requirement_ids": tuple(

                    sorted(

                        set(existing.related_requirement_ids)
                        | set(requirements)
                    )
                ),

                "source_references": tuple(

                    dict.fromkeys(

                        existing.source_references
                        + (reference,)
                    )
                ),
            }
        )

        state.relationships[relationship_id] = updated

        return updated

    relationship = ArchitectureRelationship(

        relationship_id=relationship_id,

        source_element_id=source_id,

        target_element_id=target_id,

        relationship_type=relationship_type,

        description=description,

        protocol=protocol,

        communication_mode=communication_mode,

        data_exchanged=unique_strings(
            data_exchanged
        ),

        related_requirement_ids=requirements,

        source_references=(reference,),

        origin=ElementOrigin.DERIVED,
    )

    state.relationships[relationship_id] = relationship

    return relationship


# ============================================================
# 8. ROOT SOFTWARE SYSTEM
# ============================================================


def build_system_element(
    state: BuildState,
    document: ArchitectureDocument,
    project_id: int,
    project_name: str,
) -> str:

    system_id = qualified_identifier(
        "system",
        str(project_id),
    )

    register_element(

        state,

        element_id=system_id,

        name=project_name,

        element_type=ElementType.SOFTWARE_SYSTEM,

        layer=ArchitectureLayer.APPLICATION,

        description=document.system.overview,

        path="system",

        tags=(

            document.system.application_type,

            document.system.architectural_style,
        ),
    )

    return system_id


# ============================================================
# 9. APPLICATION MODULES
# ============================================================


def build_module_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for module in document.modules:

        register_element(

            state,

            element_id=qualified_identifier(
                "module",
                module.id,
            ),

            name=module.name,

            element_type=ElementType.MODULE,

            layer=ArchitectureLayer.APPLICATION,

            description=module.description,

            parent_element_id=system_id,

            requirement_ids=module.related_requirement_ids,

            path=f"modules.{module.id}",

            original_id=module.id,
        )


# ============================================================
# 10. APPLICATION COMPONENTS
# ============================================================


def build_component_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for component in document.system.components:

        parent_id = system_id

        if component.module_id:

            parent_id = qualified_identifier(

                "module",

                component.module_id,
            )

            if parent_id not in state.elements:

                raise CanonicalArchitectureBuilderError(
                    f"Component {component.component_id} "
                    "references an unknown module."
                )

        register_element(

            state,

            element_id=qualified_identifier(
                "component",
                component.component_id,
            ),

            name=component.name,

            element_type=ElementType.COMPONENT,

            layer=ArchitectureLayer.APPLICATION,

            description=component.description,

            responsibilities=component.responsibilities,

            technologies=component.technology_choices,

            parent_element_id=parent_id,

            requirement_ids=component.related_requirement_ids,

            path=(
                f"system.components."
                f"{component.component_id}"
            ),

            original_id=component.component_id,

            tags=(component.component_type,),
        )


# ============================================================
# 11. COMPONENT INTERFACES
# ============================================================


def build_interface_elements(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for interface in document.interfaces:

        register_element(

            state,

            element_id=qualified_identifier(
                "interface",
                interface.id,
            ),

            name=interface.name,

            element_type=ElementType.INTERFACE,

            layer=ArchitectureLayer.INTEGRATION,

            description=interface.description,

            responsibilities=(interface.contract,),

            parent_element_id=qualified_identifier(

                "component",

                interface.owner_component_id,
            ),

            requirement_ids=interface.related_requirement_ids,

            path=f"interfaces.{interface.id}",

            original_id=interface.id,
        )


# ============================================================
# 12. DATA ARCHITECTURE
# ============================================================


def build_database_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    # Do not invent a physical database instance merely
    # because logical data entities exist.

    database_id = None

    if document.database.selection.strip():

        database_id = "database:logical"

        register_element(

            state,

            element_id=database_id,

            name=document.database.selection,

            element_type=ElementType.DATABASE,

            layer=ArchitectureLayer.DATA,

            description=document.database.justification,

            technologies=(document.database.selection,),

            parent_element_id=system_id,

            path="database.selection",

            tags=("logical_database",),
        )

    for entity in document.database.entities:

        register_element(

            state,

            element_id=qualified_identifier(
                "entity",
                entity.entity_id,
            ),

            name=entity.name,

            element_type=ElementType.DATA_ENTITY,

            layer=ArchitectureLayer.DATA,

            description=entity.description,

            parent_element_id=database_id or system_id,

            requirement_ids=entity.related_requirement_ids,

            sensitivity=InformationSensitivity(
                entity.sensitivity
            ),

            path=f"database.entities.{entity.entity_id}",

            original_id=entity.entity_id,
        )


# ============================================================
# 13. API ARCHITECTURE
# ============================================================


def source_api_id(api, index: int) -> str:
    """Identify legacy API operations from their saved method, path and position."""
    if api.api_id.strip():
        return qualified_identifier("api", api.api_id)
    return stable_identifier("api", {"index": index, "method": api.method, "endpoint": api.endpoint})


def build_api_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for index, api in enumerate(document.apis):

        api_id = source_api_id(api, index)
        if not api.api_id.strip():
            state.warnings.append(f"API at apis[{index}] has no saved identifier; a stable projection identifier was derived.")
        if not api.owner_component_id.strip():
            state.warnings.append(f"API at apis[{index}] has no declared owner component.")

        register_element(

            state,

            element_id=api_id,

            name=f"{api.method} {api.endpoint}",

            element_type=ElementType.API,

            layer=ArchitectureLayer.INTEGRATION,

            description=api.purpose,

            parent_element_id=(qualified_identifier("component", api.owner_component_id)
                               if api.owner_component_id.strip() else system_id),

            requirement_ids=api.related_requirement_ids,

            path=f"apis[{index}]",

            original_id=api.api_id or None,

            tags=(

                api.method,

                "authentication_required"

                if api.authentication_required

                else "public_api",
            ),
        )


# ============================================================
# 14. EXTERNAL INTEGRATIONS
# ============================================================


def build_integration_elements(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for integration in document.integrations:

        register_element(

            state,

            element_id=qualified_identifier(
                "external",
                integration.id,
            ),

            name=integration.external_system,

            element_type=ElementType.EXTERNAL_SYSTEM,

            layer=ArchitectureLayer.INTEGRATION,

            description=integration.description,

            requirement_ids=integration.related_requirement_ids,

            path=f"integrations.{integration.id}",

            original_id=integration.id,

            external=True,

            tags=(integration.status,),
        )


# ============================================================
# 15. SECURITY ARCHITECTURE
# ============================================================


def build_security_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for control in document.security_controls:

        register_element(

            state,

            element_id=qualified_identifier(
                "security",
                control.id,
            ),

            name=control.name,

            element_type=ElementType.SECURITY_CONTROL,

            layer=ArchitectureLayer.SECURITY,

            description=control.description,

            responsibilities=(control.policy,),

            parent_element_id=system_id,

            requirement_ids=control.related_requirement_ids,

            path=f"security_controls.{control.id}",

            original_id=control.id,
        )

    for permission in document.security.permissions:

        register_element(

            state,

            element_id=qualified_identifier(
                "permission",
                permission.id,
            ),

            name=permission.name,

            element_type=ElementType.SECURITY_CONTROL,

            layer=ArchitectureLayer.SECURITY,

            description=permission.description,

            responsibilities=(permission.action,),

            parent_element_id=system_id,

            requirement_ids=permission.related_requirement_ids,

            path=f"security.permissions.{permission.id}",

            original_id=permission.id,

            tags=("access_permission",),
        )


# ============================================================
# 16. RUNTIME ARCHITECTURE
# ============================================================


RUNTIME_ELEMENT_TYPES = {

    "application": ElementType.CONTAINER,

    "database": ElementType.DATABASE,

    "worker": ElementType.SERVICE,

    "infrastructure": ElementType.INFRASTRUCTURE,
}


def build_runtime_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for service in document.runtime_services:

        register_element(

            state,

            element_id=qualified_identifier(
                "runtime",
                service.id,
            ),

            name=service.name,

            element_type=RUNTIME_ELEMENT_TYPES[
                service.kind
            ],

            layer=ArchitectureLayer.DEPLOYMENT,

            description=service.description,

            parent_element_id=system_id,

            requirement_ids=service.related_requirement_ids,

            criticality=(

                Criticality.CRITICAL

                if service.critical

                else Criticality.UNSPECIFIED
            ),

            path=f"runtime_services.{service.id}",

            original_id=service.id,

            tags=(service.kind,),
        )


# ============================================================
# 17. OPERATIONAL ARCHITECTURE
# ============================================================


def build_operational_elements(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for control in document.operational_controls:

        # Operational controls are not necessarily
        # independently deployed software services.

        register_element(

            state,

            element_id=qualified_identifier(
                "operation",
                control.id,
            ),

            name=control.name,

            element_type=ElementType.BUSINESS_CAPABILITY,

            layer=ArchitectureLayer.OPERATIONS,

            description=control.description,

            responsibilities=(control.responsibility,),

            parent_element_id=system_id,

            requirement_ids=control.related_requirement_ids,

            path=f"operational_controls.{control.id}",

            original_id=control.id,

            tags=(control.kind, "operational_control"),
        )


# ============================================================
# 18. CONTAINMENT RELATIONSHIPS
# ============================================================


def build_containment_relationships(
    state: BuildState,
) -> None:

    for element in state.elements.values():

        if not element.parent_element_id:

            continue

        register_relationship(

            state,

            source_id=element.parent_element_id,

            target_id=element.element_id,

            relationship_type=RelationshipType.CONTAINS,

            description="Contains",

            path=element.source_references[0].source_path,

            communication_mode=(
                CommunicationMode.NOT_APPLICABLE
            ),
        )


# ============================================================
# 19. MODULE AND COMPONENT DEPENDENCIES
# ============================================================


def build_application_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for module in document.modules:

        for dependency in module.dependencies:

            register_relationship(

                state,

                source_id=qualified_identifier(
                    "module",
                    module.id,
                ),

                target_id=qualified_identifier(
                    "module",
                    dependency,
                ),

                relationship_type=(
                    RelationshipType.DEPENDS_ON
                ),

                description="Module dependency",

                path=f"modules.{module.id}.dependencies",
            )

    for component in document.system.components:

        component_id = qualified_identifier(

            "component",

            component.component_id,
        )

        for dependency in component.dependencies:

            register_relationship(

                state,

                source_id=component_id,

                target_id=qualified_identifier(
                    "component",
                    dependency,
                ),

                relationship_type=(
                    RelationshipType.DEPENDS_ON
                ),

                description="Component dependency",

                path=(
                    f"system.components."
                    f"{component.component_id}.dependencies"
                ),
            )

        for interface_id in component.provided_interfaces:

            register_relationship(

                state,

                source_id=component_id,

                target_id=qualified_identifier(
                    "interface",
                    interface_id,
                ),

                relationship_type=RelationshipType.EXPOSES,

                description="Provides interface",

                path=(
                    f"system.components."
                    f"{component.component_id}.provided_interfaces"
                ),
            )

        for interface_id in component.required_interfaces:

            register_relationship(

                state,

                source_id=component_id,

                target_id=qualified_identifier(
                    "interface",
                    interface_id,
                ),

                relationship_type=RelationshipType.USES,

                description="Requires interface",

                path=(
                    f"system.components."
                    f"{component.component_id}.required_interfaces"
                ),
            )


# ============================================================
# 20. DATABASE RELATIONSHIPS
# ============================================================


def build_data_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for index, relationship in enumerate(
        document.database.relationships
    ):

        source_id = qualified_identifier(

            "entity",

            relationship.from_entity,
        )

        target_id = qualified_identifier(

            "entity",

            relationship.to_entity,
        )

        # Recursive data relationships can be legitimate.
        # Canonical schema v1 currently prohibits self-edges.

        if source_id == target_id:

            if source_id not in state.elements:

                raise CanonicalArchitectureBuilderError(
                    f"Unknown recursive entity: {source_id}"
                )

            state.warnings.append(

                f"Recursive data relationship at "
                f"database.relationships[{index}] "
                "cannot be represented by canonical schema v1."
            )

            continue

        register_relationship(

            state,

            source_id=source_id,

            target_id=target_id,

            relationship_type=RelationshipType.RELATED_TO,

            description=relationship.relationship,

            path=f"database.relationships[{index}]",

            communication_mode=(
                CommunicationMode.NOT_APPLICABLE
            ),
        )


# ============================================================
# 21. API RELATIONSHIPS
# ============================================================


def build_api_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for index, api in enumerate(document.apis):

        api_id = source_api_id(api, index)

        if api.owner_component_id.strip():
            register_relationship(
                state,
                source_id=qualified_identifier("component", api.owner_component_id),
                target_id=api_id,
                relationship_type=RelationshipType.EXPOSES,
                description="Exposes API operation",
                path=f"apis[{index}].owner_component_id",
            )

        for component_id in api.related_components:

            if component_id == api.owner_component_id:

                continue

            register_relationship(

                state,

                source_id=api_id,

                target_id=qualified_identifier(
                    "component",
                    component_id,
                ),

                relationship_type=RelationshipType.RELATED_TO,

                description="Associated component",

                path=f"apis.{api.api_id}.related_components",
            )

        for entity_id in unique_strings(
            api.entity_ids + api.owned_entity_ids
        ):

            register_relationship(

                state,

                source_id=api_id,

                target_id=qualified_identifier(
                    "entity",
                    entity_id,
                ),

                relationship_type=RelationshipType.RELATED_TO,

                description="Associated data entity",

                path=f"apis.{api.api_id}.entity_ids",
            )

        if api.authorization_control_id:

            register_relationship(

                state,

                source_id=qualified_identifier(

                    "security",

                    api.authorization_control_id,
                ),

                target_id=api_id,

                relationship_type=RelationshipType.PROTECTS,

                description="API authorization control",

                path=(
                    f"apis.{api.api_id}."
                    "authorization_control_id"
                ),
            )


# ============================================================
# 22. EXTERNAL INTEGRATION RELATIONSHIPS
# ============================================================


def build_integration_relationships(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
) -> None:

    for integration in document.integrations:

        register_relationship(

            state,

            source_id=system_id,

            target_id=qualified_identifier(

                "external",

                integration.id,
            ),

            relationship_type=RelationshipType.CONNECTS_TO,

            description=(
                f"{integration.status.capitalize()} integration"
            ),

            path=f"integrations.{integration.id}",

            data_exchanged=integration.data_exchanged,

            requirement_ids=integration.related_requirement_ids,
        )


# ============================================================
# 23. SECURITY RELATIONSHIPS
# ============================================================


def build_security_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for control in document.security_controls:

        control_id = qualified_identifier(

            "security",

            control.id,
        )

        for component_id in control.enforcement_component_ids:

            register_relationship(

                state,

                source_id=qualified_identifier(
                    "component",
                    component_id,
                ),

                target_id=control_id,

                relationship_type=RelationshipType.IMPLEMENTS,

                description="Enforces security control",

                path=(
                    f"security_controls.{control.id}."
                    "enforcement_component_ids"
                ),
            )

        for entity_id in control.entity_ids:

            register_relationship(

                state,

                source_id=control_id,

                target_id=qualified_identifier(
                    "entity",
                    entity_id,
                ),

                relationship_type=RelationshipType.PROTECTS,

                description="Protects data entity",

                path=f"security_controls.{control.id}.entity_ids",
            )

        for permission_id in control.permission_ids:

            register_relationship(

                state,

                source_id=control_id,

                target_id=qualified_identifier(
                    "permission",
                    permission_id,
                ),

                relationship_type=RelationshipType.IMPLEMENTS,

                description="Enforces access permission",

                path=(
                    f"security_controls.{control.id}."
                    "permission_ids"
                ),
            )


# ============================================================
# 24. RUNTIME RELATIONSHIPS
# ============================================================


def build_runtime_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for service in document.runtime_services:

        service_id = qualified_identifier(

            "runtime",

            service.id,
        )

        for component_id in service.component_ids:

            register_relationship(

                state,

                source_id=qualified_identifier(
                    "component",
                    component_id,
                ),

                target_id=service_id,

                relationship_type=RelationshipType.DEPLOYED_ON,

                description="Runs within runtime service",

                path=f"runtime_services.{service.id}.component_ids",
            )

        for dependency in service.dependencies:

            register_relationship(

                state,

                source_id=service_id,

                target_id=qualified_identifier(
                    "runtime",
                    dependency,
                ),

                relationship_type=RelationshipType.DEPENDS_ON,

                description="Runtime dependency",

                path=f"runtime_services.{service.id}.dependencies",
            )


# ============================================================
# 25. OPERATIONAL RELATIONSHIPS
# ============================================================


def build_operational_relationships(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    monitoring_kinds = {

        "logging",

        "metrics",

        "tracing",

        "error_monitoring",

        "health",
    }

    for control in document.operational_controls:

        operation_id = qualified_identifier(

            "operation",

            control.id,
        )

        relationship_type = (

            RelationshipType.MONITORS

            if control.kind in monitoring_kinds

            else RelationshipType.RELATED_TO
        )

        for service_id in control.service_ids:

            register_relationship(

                state,

                source_id=operation_id,

                target_id=qualified_identifier(
                    "runtime",
                    service_id,
                ),

                relationship_type=relationship_type,

                description=f"Operational control: {control.kind}",

                path=(
                    f"operational_controls.{control.id}."
                    "service_ids"
                ),
            )


# ============================================================
# 26. ARCHITECTURE BOUNDARIES
# ============================================================


def build_architecture_boundaries(
    state: BuildState,
    document: ArchitectureDocument,
    system_id: str,
    project_name: str,
) -> None:

    internal_elements = tuple(

        element.element_id

        for element in state.elements.values()

        if not element.external
    )

    system_boundary = ArchitectureBoundary(

        boundary_id="boundary:system",

        name=f"{project_name} system boundary",

        boundary_type=BoundaryType.SYSTEM,

        element_ids=internal_elements,

        source_references=(

            source_reference("system"),
        ),

        origin=ElementOrigin.DERIVED,
    )

    state.boundaries[
        system_boundary.boundary_id
    ] = system_boundary

    runtime_groups = {}

    for service in document.runtime_services:

        boundary_name = service.network_boundary.strip()

        if not boundary_name:

            continue

        runtime_groups.setdefault(

            boundary_name,

            [],
        ).append(

            qualified_identifier(
                "runtime",
                service.id,
            )
        )

    for name, element_ids in runtime_groups.items():

        boundary_id = stable_identifier(

            "boundary:network",

            name,
        )

        state.boundaries[boundary_id] = ArchitectureBoundary(

            boundary_id=boundary_id,

            name=name,

            boundary_type=BoundaryType.NETWORK,

            parent_boundary_id="boundary:system",

            element_ids=tuple(
                sorted(set(element_ids))
            ),

            source_references=(

                source_reference(
                    "runtime_services.network_boundary"
                ),
            ),

            origin=ElementOrigin.DERIVED,
        )

    if document.security.trust_boundaries:

        state.warnings.append(

            "Textual trust boundaries require explicit "
            "element membership before they can be "
            "rendered as verified trust zones."
        )


# ============================================================
# 27. ARCHITECTURE DECISIONS
# ============================================================


def build_architecture_decisions(
    state: BuildState,
    document: ArchitectureDocument,
) -> None:

    for decision in document.decisions:

        if not all((

            decision.context.strip(),

            decision.decision.strip(),

            decision.rationale.strip(),
        )):

            state.warnings.append(

                f"Decision {decision.decision_id} has "
                "incomplete canonical decision information."
            )

            continue

        status = DecisionStatus.PROPOSED

        if decision.status == "rejected":

            status = DecisionStatus.REJECTED

        if decision.status == "accepted":

            state.warnings.append(

                f"Decision {decision.decision_id} requires "
                "trusted approval evidence before its "
                "accepted status can be preserved."
            )

        decision_id = qualified_identifier(

            "decision",

            decision.decision_id,
        )

        if decision_id in state.decisions:

            raise CanonicalArchitectureBuilderError(
                f"Duplicate decision: {decision_id}"
            )

        state.decisions[decision_id] = (

            CanonicalArchitectureDecision(

                decision_id=decision_id,

                title=decision.title,

                context=decision.context,

                decision=decision.decision,

                rationale=decision.rationale,

                status=status,

                alternatives=unique_strings(
                    decision.alternatives_considered
                ),

                consequences=unique_strings(
                    decision.consequences
                ),

                related_requirement_ids=validate_requirement_ids(

                    state,

                    decision.related_requirement_ids,

                    f"decisions.{decision.decision_id}",
                ),

                source_references=(

                    source_reference(

                        f"decisions.{decision.decision_id}",

                        decision.decision_id,

                        description=(
                            f"Original status: {decision.status}"
                        ),
                    ),
                ),
            )
        )


# ============================================================
# 28. REQUIREMENT TRACEABILITY
# ============================================================


def build_requirement_traces(
    state: BuildState,
) -> None:

    for element in state.elements.values():

        for requirement_id in element.related_requirement_ids:

            trace_type = TraceType.DESIGN_SUPPORT

            if element.element_type == ElementType.SECURITY_CONTROL:

                trace_type = TraceType.SECURITY_CONTROL

            trace_id = stable_identifier(

                "trace",

                {

                    "requirement": requirement_id,

                    "element": element.element_id,

                    "type": trace_type.value,
                },
            )

            state.traces[trace_id] = RequirementTrace(

                trace_id=trace_id,

                requirement_id=requirement_id,

                trace_type=trace_type,

                element_ids=(element.element_id,),

                description=(
                    "Requirement reference inherited "
                    "from the source architecture."
                ),

                source_references=element.source_references,
            )

    for relationship in state.relationships.values():

        for requirement_id in relationship.related_requirement_ids:

            trace_id = stable_identifier(

                "trace:relationship",

                {

                    "requirement": requirement_id,

                    "relationship": relationship.relationship_id,
                },
            )

            state.traces[trace_id] = RequirementTrace(

                trace_id=trace_id,

                requirement_id=requirement_id,

                trace_type=TraceType.DESIGN_SUPPORT,

                relationship_ids=(
                    relationship.relationship_id,
                ),

                source_references=relationship.source_references,
            )

    for decision in state.decisions.values():

        for requirement_id in decision.related_requirement_ids:

            trace_id = stable_identifier(

                "trace:decision",

                {

                    "requirement": requirement_id,

                    "decision": decision.decision_id,
                },
            )

            state.traces[trace_id] = RequirementTrace(

                trace_id=trace_id,

                requirement_id=requirement_id,

                trace_type=TraceType.DESIGN_SUPPORT,

                decision_ids=(decision.decision_id,),

                source_references=decision.source_references,
            )


# ============================================================
# 29. VIEW CONSTRUCTION
# ============================================================


def create_architecture_view(
    state: BuildState,
    *,
    view_type: ViewType,
    name: str,
    purpose: str,
    element_ids: set[str],
    audience: tuple[ViewAudience, ...],
    scope_element_id: str | None = None,
) -> ArchitectureView | None:

    if not element_ids:

        return None

    relationship_ids = tuple(

        sorted(

            relationship.relationship_id

            for relationship in state.relationships.values()

            if relationship.source_element_id in element_ids

            and relationship.target_element_id in element_ids
        )
    )

    boundary_ids = tuple(

        sorted(

            boundary.boundary_id

            for boundary in state.boundaries.values()

            if set(boundary.element_ids).intersection(
                element_ids
            )
        )
    )

    return ArchitectureView(

        view_id=f"view:{view_type.value}",

        name=name,

        view_type=view_type,

        purpose=purpose,

        audience=audience,

        scope_element_id=scope_element_id,

        element_ids=tuple(sorted(element_ids)),

        relationship_ids=relationship_ids,

        boundary_ids=boundary_ids,
    )


# ============================================================
# 30. STANDARD ARCHITECTURE VIEWS
# ============================================================


def build_standard_views(
    state: BuildState,
    system_id: str,
) -> tuple[ArchitectureView, ...]:

    views = []

    configurations = (

        (
            ViewType.SYSTEM_CONTEXT,

            "System Context",

            "Show the system and its external dependencies.",

            {
                ElementType.SOFTWARE_SYSTEM,
                ElementType.EXTERNAL_SYSTEM,
                ElementType.PERSON,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.BUSINESS_ANALYST,
            ),
        ),

        (
            ViewType.CONTAINER,

            "Runtime Containers",

            "Show application runtime services and data stores.",

            {
                ElementType.CONTAINER,
                ElementType.SERVICE,
                ElementType.DATABASE,
                ElementType.INFRASTRUCTURE,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.DEVELOPER,
            ),
        ),

        (
            ViewType.COMPONENT,

            "Component Architecture",

            "Show modules, components and their interfaces.",

            {
                ElementType.MODULE,
                ElementType.COMPONENT,
                ElementType.INTERFACE,
                ElementType.API,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.DEVELOPER,
            ),
        ),

        (
            ViewType.DATA,

            "Data Architecture",

            "Show logical databases and data relationships.",

            {
                ElementType.DATABASE,
                ElementType.DATA_ENTITY,
            },

            ArchitectureLayer.DATA,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.DEVELOPER,
            ),
        ),

        (
            ViewType.INTEGRATION,

            "Integration Architecture",

            "Show APIs, interfaces and external systems.",

            {
                ElementType.API,
                ElementType.INTERFACE,
                ElementType.EXTERNAL_SYSTEM,
                ElementType.COMPONENT,
                ElementType.SOFTWARE_SYSTEM,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.DEVELOPER,
            ),
        ),

        (
            ViewType.SECURITY,

            "Security Architecture",

            "Show security controls and protected resources.",

            {
                ElementType.SECURITY_CONTROL,
                ElementType.COMPONENT,
                ElementType.API,
                ElementType.DATA_ENTITY,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.SECURITY_ENGINEER,
            ),
        ),

        (
            ViewType.DEPLOYMENT,

            "Deployment Architecture",

            "Show runtime services and component deployment.",

            {
                ElementType.CONTAINER,
                ElementType.SERVICE,
                ElementType.DATABASE,
                ElementType.INFRASTRUCTURE,
                ElementType.COMPONENT,
            },

            None,

            (
                ViewAudience.ARCHITECT,
                ViewAudience.OPERATIONS_ENGINEER,
            ),
        ),
    )

    for (
        view_type,
        name,
        purpose,
        element_types,
        required_layer,
        audience,
    ) in configurations:

        selected_ids = {

            element.element_id

            for element in state.elements.values()

            if element.element_type in element_types

            and (

                required_layer is None

                or element.layer == required_layer
            )
        }

        view = create_architecture_view(

            state,

            view_type=view_type,

            name=name,

            purpose=purpose,

            element_ids=selected_ids,

            audience=audience,

            scope_element_id=system_id,
        )

        if view is not None:

            views.append(view)

    operation_ids = {

        element.element_id

        for element in state.elements.values()

        if element.layer in {

            ArchitectureLayer.OPERATIONS,

            ArchitectureLayer.DEPLOYMENT,
        }
    }

    operations_view = create_architecture_view(

        state,

        view_type=ViewType.OPERATIONS,

        name="Operational Architecture",

        purpose="Show runtime services and operational controls.",

        element_ids=operation_ids,

        audience=(

            ViewAudience.OPERATIONS_ENGINEER,

            ViewAudience.ARCHITECT,
        ),

        scope_element_id=system_id,
    )

    if operations_view is not None:

        views.append(operations_view)

    return tuple(views)


# ============================================================
# 31. MAIN CANONICAL MODEL BUILDER
# ============================================================


def build_canonical_architecture(
    document: ArchitectureDocument,
    *,
    project_id: int,
    project_name: str,
    specification_id: int,
    specification_version: int,
    approved_requirement_ids: set[str],
    architecture_id: int | None = None,
    architecture_version: int | None = None,
    source_intelligence_fingerprint: str | None = None,
    source_assurance_fingerprint: str | None = None,
) -> CanonicalArchitectureModel:

    if project_id <= 0:

        raise CanonicalArchitectureBuilderError(
            "Invalid project identifier."
        )

    if not project_name.strip():

        raise CanonicalArchitectureBuilderError(
            "Project name is required."
        )

    if specification_id <= 0 or specification_version < 1:

        raise CanonicalArchitectureBuilderError(
            "Invalid specification identity."
        )

    if not approved_requirement_ids:

        raise CanonicalArchitectureBuilderError(
            "Approved requirement identifiers are required."
        )

    if any(

        not isinstance(code, str)

        or not code.strip()

        or code != code.strip()

        for code in approved_requirement_ids
    ):

        raise CanonicalArchitectureBuilderError(
            "Invalid approved requirement identifiers."
        )

    document_fingerprint = fingerprint(

        document.model_dump(mode="json")
    )

    state = BuildState(

        approved_requirement_ids=set(
            approved_requirement_ids
        ),
    )

    # Phase 1: Register all elements.

    system_id = build_system_element(

        state,
        document,
        project_id,
        project_name,
    )

    build_module_elements(state, document, system_id)

    build_component_elements(state, document, system_id)

    build_interface_elements(state, document)

    build_database_elements(state, document, system_id)

    build_api_elements(state, document, system_id)

    build_integration_elements(state, document)

    build_security_elements(state, document, system_id)

    build_runtime_elements(state, document, system_id)

    build_operational_elements(state, document, system_id)

    # Phase 2: Connect registered elements.

    build_containment_relationships(state)

    build_application_relationships(state, document)

    build_data_relationships(state, document)

    build_api_relationships(state, document)

    build_integration_relationships(

        state,
        document,
        system_id,
    )

    build_security_relationships(state, document)

    build_runtime_relationships(state, document)

    build_operational_relationships(state, document)

    # Phase 3: Governance and traceability.

    build_architecture_boundaries(

        state,
        document,
        system_id,
        project_name,
    )

    build_architecture_decisions(state, document)

    build_requirement_traces(state)

    # Phase 4: Derive architecture views.

    views = build_standard_views(
        state,
        system_id,
    )

    referenced_requirements = {

        trace.requirement_id

        for trace in state.traces.values()
    }

    for requirement_id in sorted(

        approved_requirement_ids - referenced_requirements
    ):

        state.warnings.append(

            f"Requirement {requirement_id} has no "
            "canonical architecture trace."
        )

    if not document.system.components:

        state.warnings.append(

            "Source architecture contains no application components."
        )

    # Phase 5: Construct and validate the canonical model.

    source = ArchitectureSource(

        project_id=project_id,

        specification_id=specification_id,

        specification_version=specification_version,

        architecture_id=architecture_id,

        architecture_version=architecture_version,

        source_architecture_fingerprint=document_fingerprint,

        source_intelligence_fingerprint=(
            source_intelligence_fingerprint
        ),

        source_assurance_fingerprint=(
            source_assurance_fingerprint
        ),
    )

    model_id = stable_identifier(

        "canonical",

        {

            "builder_version": BUILDER_VERSION,

            "source": source.model_dump(mode="json"),

            "project_name": project_name,
        },
    )

    return CanonicalArchitectureModel(

        model_id=model_id,

        model_version=architecture_version or 1,

        project_name=project_name,

        description=document.system.overview,

        source=source,

        status=(

            ModelStatus.REVIEW_REQUIRED

            if state.warnings

            else ModelStatus.DRAFT
        ),

        approved_requirement_ids=tuple(
            sorted(approved_requirement_ids)
        ),

        elements=tuple(state.elements.values()),

        relationships=tuple(state.relationships.values()),

        boundaries=tuple(state.boundaries.values()),

        decisions=tuple(state.decisions.values()),

        requirement_traces=tuple(state.traces.values()),

        views=views,

        assumptions=unique_strings(
            document.design_assumptions
        ),

        unresolved_questions=unique_strings(
            state.warnings
        ),
    )


# ============================================================
# 32. CANONICAL MODEL FINGERPRINT
# ============================================================


def canonical_model_fingerprint(
    model: CanonicalArchitectureModel,
) -> str:

    return fingerprint(

        model.model_dump(

            mode="json",

            exclude={

                "element_count",

                "relationship_count",

                "view_count",

                "boundary_count",

                "referenced_requirement_count",

                "implementation_trace_count",

                "requirement_reference_percentage",

                "human_review_required",
            },
        )
    )


# ============================================================
# 33. SOURCE FRESHNESS VALIDATION
# ============================================================


def validate_canonical_source(
    model: CanonicalArchitectureModel,
    document: ArchitectureDocument,
) -> None:

    current_fingerprint = fingerprint(

        document.model_dump(mode="json")
    )

    if (

        current_fingerprint

        != model.source.source_architecture_fingerprint
    ):

        raise CanonicalArchitectureBuilderError(

            "Canonical architecture is outdated. "
            "Rebuild it from the current source architecture."
        )


# ============================================================
# 34. FRONTEND SUMMARY
# ============================================================


def summarize_canonical_architecture(
    model: CanonicalArchitectureModel,
) -> dict[str, Any]:

    element_counts = {}

    for element in model.elements:

        key = element.element_type.value

        element_counts[key] = (

            element_counts.get(key, 0) + 1
        )

    relationship_counts = {}

    for relationship in model.relationships:

        key = relationship.relationship_type.value

        relationship_counts[key] = (

            relationship_counts.get(key, 0) + 1
        )

    return {

        "builder_version": BUILDER_VERSION,

        "schema_version": model.schema_version,

        "model_id": model.model_id,

        "project_name": model.project_name,

        "status": model.status.value,

        "element_count": model.element_count,

        "relationship_count": model.relationship_count,

        "boundary_count": model.boundary_count,

        "view_count": model.view_count,

        "decision_count": len(model.decisions),

        "requirement_trace_count": len(
            model.requirement_traces
        ),

        "requirement_reference_percentage": (
            model.requirement_reference_percentage
        ),

        "element_counts": element_counts,

        "relationship_counts": relationship_counts,

        "views": [

            {

                "view_id": view.view_id,

                "name": view.name,

                "view_type": view.view_type.value,

                "element_count": len(view.element_ids),

                "relationship_count": len(
                    view.relationship_ids
                ),
            }

            for view in model.views
        ],

        "unresolved_questions": list(
            model.unresolved_questions
        ),

        "canonical_fingerprint": (
            canonical_model_fingerprint(model)
        ),

        "human_review_required": True,
    }


# ============================================================
# 35. BUILDER DIAGNOSTICS
# ============================================================


def get_canonical_builder_summary() -> dict[str, Any]:

    return {

        "version": BUILDER_VERSION,

        "source_contract": "ArchitectureDocument",

        "target_contract": "CanonicalArchitectureModel",

        "deterministic_conversion": True,

        "qualified_identifiers": True,

        "source_provenance": True,

        "element_conversion": True,

        "relationship_conversion": True,

        "boundary_conversion": True,

        "decision_conversion": True,

        "requirement_traceability": True,

        "standard_view_generation": True,

        "source_freshness_validation": True,

        "maximum_standard_view_types": 8,

        "requires_ai_provider": False,

        "requires_database": False,

        "automatic_persistence": False,

        "automatic_approval": False,
    }
