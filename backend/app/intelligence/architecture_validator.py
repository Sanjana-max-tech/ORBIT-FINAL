"""Deterministic architecture integrity and readiness checks."""
from app.schemas.architecture import ArchitectureDocument, ArchitectureIssue, ArchitectureValidation


HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
MERMAID_STARTERS = {
    "system": ("flowchart", "graph", "C4Context"),
    "component": ("flowchart", "graph", "C4Component"),
    "database": ("erDiagram",),
    "deployment": ("flowchart", "graph", "C4Deployment"),
    "sequence": ("sequenceDiagram",),
}


def validate_architecture(
    architecture: ArchitectureDocument,
    valid_requirement_ids: set[str],
) -> ArchitectureValidation:
    errors: list[ArchitectureIssue] = []
    warnings: list[ArchitectureIssue] = []
    recommendations: list[ArchitectureIssue] = []

    def issue(target, code, message, path=None, requirement_ids=None):
        target.append(ArchitectureIssue(
            code=code, message=message, path=path,
            requirement_ids=requirement_ids or [],
            severity="BLOCKER" if target is errors else "WARNING" if target is warnings else "INFORMATION",
        ))

    system = architecture.system
    for path, value in (
        ("system.overview", system.overview),
        ("system.application_type", system.application_type),
        ("system.architectural_style", system.architectural_style),
    ):
        if not value.strip():
            issue(errors, "missing_system_section", f"{path} is required.", path)
    if not system.components:
        issue(errors, "missing_components", "At least one application component is required.", "system.components")

    component_ids = [item.component_id for item in system.components]
    component_set = set(component_ids)
    duplicates = sorted({item for item in component_ids if component_ids.count(item) > 1})
    for item in duplicates:
        issue(errors, "duplicate_component_id", f"Component ID '{item}' is duplicated.", "system.components")
    graph: dict[str, list[str]] = {item: [] for item in component_ids}
    for index, component in enumerate(system.components):
        path = f"system.components[{index}]"
        if not component.responsibilities:
            issue(warnings, "component_responsibilities_missing", f"{component.name} has no listed responsibilities.", path)
        if not component.related_requirement_ids:
            issue(warnings, "component_without_traceability", f"{component.name} has no linked requirements.", path)
        for requirement_id in component.related_requirement_ids:
            if requirement_id not in valid_requirement_ids:
                issue(errors, "invalid_requirement_reference", f"Requirement ID '{requirement_id}' is not in the approved specification.", path, [requirement_id])
        for dependency in component.dependencies:
            if dependency not in component_set:
                issue(errors, "invalid_component_dependency", f"{component.name} depends on unknown component '{dependency}'.", path)
            else:
                graph[component.component_id].append(dependency)

    visiting: set[str] = set()
    visited: set[str] = set()
    cycles: set[tuple[str, ...]] = set()

    def visit(node: str, trail: list[str]):
        if node in visiting:
            cycle = trail[trail.index(node):] + [node] if node in trail else [node]
            cycles.add(tuple(cycle))
            return
        if node in visited:
            return
        visiting.add(node)
        for child in graph.get(node, []):
            visit(child, [*trail, node])
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        visit(node, [])
    for cycle in sorted(cycles):
        issue(errors, "circular_component_dependency", "Circular component dependency: " + " -> ".join(cycle), "system.components")

    api_paths: set[tuple[str, str]] = set()
    for index, api in enumerate(architecture.apis):
        path = f"apis[{index}]"
        method = api.method.upper()
        if method not in HTTP_METHODS:
            issue(errors, "invalid_api_method", f"Unsupported HTTP method '{api.method}'.", path)
        if not api.endpoint.startswith("/") or " " in api.endpoint:
            issue(errors, "invalid_api_endpoint", "API endpoint must be an absolute path without spaces.", path)
        key = (method, api.endpoint.rstrip("/") or "/")
        if key in api_paths:
            issue(errors, "duplicate_api_endpoint", f"Duplicate API route {method} {api.endpoint}.", path)
        api_paths.add(key)
        if not api.purpose.strip():
            issue(errors, "api_purpose_missing", "API purpose is required.", path)
        if not api.authorization_requirements.strip():
            issue(warnings, "api_authorization_unspecified", "Document the authorization requirements for this API.", path)
        if not api.request_schema:
            issue(warnings, "api_request_schema_missing", "Document an OpenAPI-compatible request schema or state that no body is expected.", path)
        if not api.response_schema:
            issue(warnings, "api_response_schema_missing", "Document an OpenAPI-compatible response schema.", path)
        for component_id in api.related_components:
            if component_id not in component_set:
                issue(errors, "invalid_api_component_reference", f"API references unknown component '{component_id}'.", path)
        for requirement_id in api.related_requirement_ids:
            if requirement_id not in valid_requirement_ids:
                issue(errors, "invalid_requirement_reference", f"Requirement ID '{requirement_id}' is not in the approved specification.", path, [requirement_id])
        if not api.related_requirement_ids:
            issue(warnings, "api_without_traceability", f"{method} {api.endpoint} has no linked requirements.", path)

    entity_ids = [item.entity_id for item in architecture.database.entities]
    entity_set = set(entity_ids)
    duplicate_entities = sorted({item for item in entity_ids if entity_ids.count(item) > 1})
    for entity_id in duplicate_entities:
        issue(errors, "duplicate_entity_id", f"Database entity ID '{entity_id}' is duplicated.", "database.entities")
    for index, entity in enumerate(architecture.database.entities):
        path = f"database.entities[{index}]"
        attribute_names = {item.name for item in entity.attributes}
        if entity.attributes and not entity.primary_keys:
            issue(errors, "database_primary_key_missing", f"Entity {entity.name} has attributes but no primary key.", path)
        for primary_key in entity.primary_keys:
            if primary_key not in attribute_names:
                issue(errors, "invalid_primary_key", f"Primary key '{primary_key}' is not an attribute of {entity.name}.", path)
        for foreign_key in entity.foreign_keys:
            target = foreign_key.get("references") or foreign_key.get("target_entity")
            if target and target not in entity_set:
                issue(errors, "invalid_foreign_key", f"Entity {entity.name} references unknown entity '{target}'.", path)
        for requirement_id in entity.related_requirement_ids:
            if requirement_id not in valid_requirement_ids:
                issue(errors, "invalid_requirement_reference", f"Requirement ID '{requirement_id}' is not in the approved specification.", path, [requirement_id])
        if not entity.related_requirement_ids:
            issue(warnings, "database_entity_without_traceability", f"Entity {entity.name} has no linked requirements.", path)
    for index, relationship in enumerate(architecture.database.relationships):
        if relationship.from_entity not in entity_set or relationship.to_entity not in entity_set:
            issue(errors, "invalid_database_relationship", "Database relationship references an unknown entity.", f"database.relationships[{index}]")
    if architecture.database.entities and not architecture.database.selection.strip():
        issue(errors, "database_selection_missing", "Database selection is required when entities are defined.", "database.selection")
    if len(entity_set) > 1 and not architecture.database.relationships:
        issue(warnings, "database_relationships_missing", "Multiple database entities are defined without relationships.", "database.relationships")

    for index, item in enumerate(architecture.decisions):
        for requirement_id in item.related_requirement_ids:
            if requirement_id not in valid_requirement_ids:
                issue(errors, "invalid_requirement_reference", f"Requirement ID '{requirement_id}' is not in the approved specification.", f"decisions[{index}]", [requirement_id])
        if item.decision_source == "ai_proposal" and item.status != "proposed":
            issue(errors, "ai_decision_not_proposed", "AI-generated ADRs must remain proposed until a user decision is recorded.", f"decisions[{index}].status")
        if not item.related_requirement_ids:
            issue(warnings, "adr_without_traceability", f"ADR {item.decision_id} has no linked requirements.", f"decisions[{index}]")
    decision_ids = [item.decision_id for item in architecture.decisions]
    for decision_id in sorted({item for item in decision_ids if decision_ids.count(item) > 1}):
        issue(errors, "duplicate_decision_id", f"Architecture decision ID '{decision_id}' is duplicated.", "decisions")

    security = architecture.security
    for field, label in (
        ("authentication", "authentication"), ("authorization", "authorization"),
        ("data_protection", "data protection"), ("input_validation", "input validation"),
        ("api_security", "API security"), ("secret_management", "secret management"),
        ("trust_boundaries", "trust boundaries"), ("threat_considerations", "threat considerations"),
    ):
        if not getattr(security, field):
            issue(errors, "security_section_missing", f"Security architecture must address {label}.", f"security.{field}")
    if not security.role_permissions:
        issue(warnings, "role_permissions_missing", "Document application role permissions or explain why roles are unnecessary.", "security.role_permissions")

    deployment = architecture.deployment
    for field, label in (
        ("topology", "deployment topology"), ("runtime_requirements", "runtime requirements"),
        ("environment_configuration", "environment configuration"),
    ):
        value = getattr(deployment, field)
        if not value or (isinstance(value, str) and not value.strip()):
            issue(errors, "deployment_section_missing", f"Deployment architecture must specify {label}.", f"deployment.{field}")
    if architecture.database.entities and not deployment.database_deployment.strip():
        issue(errors, "database_deployment_missing", "Specify how the database will be deployed.", "deployment.database_deployment")
    if not deployment.scaling_considerations:
        issue(warnings, "scaling_considerations_missing", "Document scaling considerations.", "deployment.scaling_considerations")
    if not deployment.monitoring_recommendations:
        issue(warnings, "monitoring_missing", "Add monitoring recommendations.", "deployment.monitoring_recommendations")

    diagram_types: set[str] = set()
    for index, diagram in enumerate(architecture.diagrams):
        diagram_types.add(diagram.diagram_type)
        lines = [line.strip() for line in diagram.source.splitlines() if line.strip() and not line.strip().startswith("%%")]
        first = lines[0] if lines else ""
        valid_start = any(first.startswith(prefix) for prefix in MERMAID_STARTERS[diagram.diagram_type])
        if not valid_start:
            issue(errors, "invalid_mermaid_header", f"Diagram '{diagram.diagram_type}' has an invalid Mermaid header.", f"diagrams[{index}]")
        if "```" in diagram.source:
            issue(warnings, "mermaid_fence_present", "Store raw Mermaid source without Markdown code fences.", f"diagrams[{index}]")
    for diagram_type in ("system", "component", "deployment"):
        if diagram_type not in diagram_types:
            issue(warnings, "diagram_missing", f"A {diagram_type} Mermaid diagram is recommended.", "diagrams")
    if architecture.database.entities and "database" not in diagram_types:
        issue(warnings, "database_diagram_missing", "An ER Mermaid diagram is recommended for the defined entities.", "diagrams")

    # Both explicit choices and choices inherited from the approved
    # specification are authoritative. Recommendations must not override
    # either source.
    technology_by_category: dict[str, set[str]] = {}
    for item in (*architecture.technology.user_selected, *architecture.technology.inherited):
        technology_by_category.setdefault(item.category.casefold(), set()).add(item.technology.casefold())
    for item in architecture.technology.recommended:
        selected = technology_by_category.get(item.category.casefold(), set())
        if selected and item.technology.casefold() not in selected:
            issue(warnings, "technology_preference_conflict", f"Recommendation '{item.technology}' differs from the approved {item.category} preference; retain the approved choice unless the user changes it.", "technology.recommended")
    selected_databases = technology_by_category.get("database", set())
    if selected_databases and architecture.database.selection.strip().casefold() not in selected_databases:
        issue(warnings, "database_selection_conflict", f"Architecture database '{architecture.database.selection}' differs from the approved database preference: {', '.join(sorted(selected_databases))}.", "database.selection")
    category_by_technology = {
        name.casefold(): category for category, names in {
            "programming_language": ("python", "java", "javascript", "typescript", "c#", "c++", "go", "rust"),
            "frontend": ("react", "angular", "vue", "next.js", "svelte"),
            "backend": ("fastapi", "django", "flask", "spring", "express", "asp.net", "nestjs"),
            "database": ("mysql", "postgresql", "sqlite", "mongodb", "redis", "mariadb"),
            "ai_ml": ("ollama", "pytorch", "tensorflow", "scikit-learn"),
            "deployment": ("docker", "kubernetes", "aws", "azure", "gcp"),
        }.items() for name in names
    }
    for index, component in enumerate(system.components):
        for technology in component.technology_choices:
            category = category_by_technology.get(technology.casefold())
            selected = technology_by_category.get(category or "", set())
            if selected and technology.casefold() not in selected:
                issue(warnings, "component_technology_conflict", f"Component {component.name} uses {technology} while the approved specification selects {', '.join(sorted(selected))} for {category}; review before approval.", f"system.components[{index}].technology_choices")

    covered: set[str] = set()
    for component in system.components:
        covered.update(component.related_requirement_ids)
    for api in architecture.apis:
        covered.update(api.related_requirement_ids)
    for entity in architecture.database.entities:
        covered.update(entity.related_requirement_ids)
    for decision in architecture.decisions:
        covered.update(decision.related_requirement_ids)
    uncovered = sorted(valid_requirement_ids - covered)
    for requirement_id in uncovered:
        issue(errors, "requirement_without_architecture_coverage", f"Requirement '{requirement_id}' has no architecture element linked to it.", requirement_ids=[requirement_id])
    for item in architecture.technology.compatibility_concerns:
        issue(recommendations, "technology_compatibility_review", item, "technology.compatibility_concerns")

    return ArchitectureValidation(
        ready_for_review=not errors,
        errors=errors,
        warnings=warnings,
        recommendations=recommendations,
        uncovered_requirement_ids=uncovered,
    )


def mermaid_header_valid(source: str, diagram_type: str) -> bool:
    lines = [line.strip() for line in source.splitlines() if line.strip() and not line.strip().startswith("%%")]
    return bool(lines and any(lines[0].startswith(prefix) for prefix in MERMAID_STARTERS.get(diagram_type, ())))
