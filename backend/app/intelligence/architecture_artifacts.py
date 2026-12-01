"""Deterministic traceability, diagrams and API contract assembly."""
import re

from fastapi.openapi.models import OpenAPI
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import ValidationError

from app.schemas.architecture import MermaidDiagram


def design_elements(document):
    return {
        "drivers": [(item.id, item) for item in document.drivers],
        "modules": [(item.id, item) for item in document.modules],
        "components": [(item.component_id, item) for item in document.system.components],
        "interfaces": [(item.id, item) for item in document.interfaces],
        "apis": [(item.api_id, item) for item in document.apis],
        "api_conventions": [(item.id, item) for item in document.api_conventions],
        "entities": [(item.entity_id, item) for item in document.database.entities],
        "security_controls": [(item.id, item) for item in document.security_controls],
        "integrations": [(item.id, item) for item in document.integrations],
        "runtime_services": [(item.id, item) for item in document.runtime_services],
        "operational_controls": [(item.id, item) for item in document.operational_controls],
        "decisions": [(item.decision_id, item) for item in document.decisions],
    }


def requirement_trace(document, source):
    traces = {code: {**values} for code, values in source["requirement_sources"].items()}
    for group, elements in design_elements(document).items():
        for identifier, item in elements:
            for code in set(item.related_requirement_ids) & traces.keys():
                traces[code].setdefault(group, []).append(identifier)
    return traces


CARDINALITIES = {
    "one-to-one": "||--||", "one-to-many": "||--o{",
    "many-to-one": "}o--||", "many-to-many": "}o--o{",
}


def _label(text):
    return re.sub(r"[^\w .-]", " ", text, flags=re.UNICODE)[:110].strip() or "Unnamed"


def _flow(nodes, edges):
    return "\n".join(["flowchart LR", *(f'  {key}["{_label(label)}"]' for key, label in nodes),
                      *(f"  {start} --> {end}" for start, end in edges)])


def diagrams_for(document):
    comps = {item.component_id: f"C{index}" for index, item in enumerate(document.system.components, 1)}
    context_nodes = [("APP", document.system.application_type or "Application")]
    context_edges = []
    roles = dict.fromkeys(entry.split(":", 1)[0].strip() for entry in document.security.role_permissions if ":" in entry)
    for index, role in enumerate(filter(None, roles), 1):
        identifier = f"U{index}"
        context_nodes.append((identifier, role))
        context_edges.append((identifier, "APP"))
    for index, integration in enumerate(document.integrations, 1):
        identifier = f"I{index}"
        context_nodes.append((identifier, integration.external_system))
        context_edges.append(("APP", identifier))
    diagrams = [MermaidDiagram(diagram_type="system", source=_flow(context_nodes, context_edges))]
    if comps:
        diagrams.append(MermaidDiagram(diagram_type="component", source=_flow(
            [(comps[item.component_id], item.name) for item in document.system.components],
            [(comps[item.component_id], comps[target]) for item in document.system.components
             for target in item.dependencies if target in comps],
        )))
    if document.database.entities:
        entities = {item.entity_id: f"E{index}" for index, item in enumerate(document.database.entities, 1)}
        lines = ["erDiagram"]
        for entity in document.database.entities:
            lines.append(f'  {entities[entity.entity_id]}["{_label(entity.name)}"]')
        for relation in document.database.relationships:
            if relation.from_entity in entities and relation.to_entity in entities and relation.relationship in CARDINALITIES:
                lines.append(f'  {entities[relation.from_entity]} {CARDINALITIES[relation.relationship]} '
                             f'{entities[relation.to_entity]} : "{relation.relationship}"')
        diagrams.append(MermaidDiagram(diagram_type="database", source="\n".join(lines)))
    if document.runtime_services:
        services = {item.id: f"S{index}" for index, item in enumerate(document.runtime_services, 1)}
        diagrams.append(MermaidDiagram(diagram_type="deployment", source=_flow(
            [(services[item.id], item.name) for item in document.runtime_services],
            [(services[item.id], services[target]) for item in document.runtime_services
             for target in item.dependencies if target in services],
        )))
    elif document.deployment.topology.strip():
        nodes = [("TOPOLOGY", document.deployment.topology)]
        if document.deployment.database_deployment.strip():
            nodes.append(("DATABASE", document.deployment.database_deployment))
        diagrams.append(MermaidDiagram(diagram_type="deployment", source=_flow(nodes, [])))
    names = {item.component_id: item.name for item in document.system.components}
    for api in document.apis:
        node = comps.get(api.owner_component_id)
        if node is None:
            continue
        route = f"{api.method.upper()} {api.endpoint}"
        lines = ["sequenceDiagram", "  actor Client", f"  participant {node} as {_label(names[api.owner_component_id])}",
                 f"  Client->>{node}: {_label(route)}",
                 f"  {node}-->>Client: Response"]
        diagrams.append(MermaidDiagram(diagram_type="sequence", title=route[:200], source="\n".join(lines)))
    return diagrams


ROUTE_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_-]*)\}")
HTTP_PATH = re.compile(r"/(?:[A-Za-z0-9_.~/-]|\{[A-Za-z_][A-Za-z0-9_-]*\})*")


def _standalone_schema(value):
    if isinstance(value, dict):
        return not {"$ref", "$dynamicRef", "$schema"} & value.keys() and all(
            _standalone_schema(item) for item in value.values()
        )
    if isinstance(value, list):
        return all(_standalone_schema(item) for item in value)
    return True


def api_operation(api):
    """Validate payload schemas offline and assemble one OpenAPI 3.1 operation."""
    method = api.method.upper()
    if not HTTP_PATH.fullmatch(api.endpoint):
        raise ValueError("Use a relative HTTP path with valid parameter names.")
    parameters = ROUTE_PARAMETER.findall(api.endpoint)
    if len(parameters) != len(set(parameters)) or set(parameters) != api.path_parameters.keys():
        raise ValueError("Declare exactly one schema for each path parameter.")
    if method in {"POST", "PUT", "PATCH"} and not api.request_schema:
        raise ValueError("A write operation needs a request body schema.")
    if not api.response_schema:
        raise ValueError("A response schema is required.")
    for schema in [api.request_schema, api.response_schema, *api.path_parameters.values()]:
        if not _standalone_schema(schema):
            raise ValueError("Use inline JSON schemas without external or unresolved references.")
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise ValueError("A payload or path parameter schema is invalid JSON Schema.") from exc
    if not api.error_responses or any(not re.fullmatch(r"[45][0-9]{2}", code) or not text.strip()
                                      for code, text in api.error_responses.items()):
        raise ValueError("Provide named 4xx or 5xx error responses.")
    if api.authentication_required and not {"401", "403"} <= api.error_responses.keys():
        raise ValueError("Protected endpoints require documented 401 and 403 responses.")
    operation = {
        "operationId": api.api_id,
        "summary": api.purpose,
        "description": api.authorization_requirements,
        "parameters": [{"name": name, "in": "path", "required": True, "schema": api.path_parameters[name]}
                       for name in parameters],
        "responses": {
            "200": {"description": "Success", "content": {"application/json": {"schema": api.response_schema}}},
            **{code: {"description": text} for code, text in api.error_responses.items()},
        },
    }
    if api.request_schema:
        operation["requestBody"] = {"required": True, "content": {"application/json": {"schema": api.request_schema}}}
    return operation


def validated_api_contract(paths, *, authentication_scheme=None):
    if not paths:
        return None
    artifact = {"openapi": "3.1.0", "info": {"title": "Project API", "version": "1.0.0"}, "paths": paths}
    if authentication_scheme:
        artifact["components"] = {"securitySchemes": {"applicationAuth": authentication_scheme}}
    try:
        OpenAPI.model_validate(artifact)
    except ValidationError as exc:
        raise ValueError("Generated API document failed OpenAPI structural validation.") from exc
    return artifact
