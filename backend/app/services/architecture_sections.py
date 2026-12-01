"""Generate and validate bounded architecture sections in dependency order."""
import json
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import settings
from app.intelligence.architecture_artifacts import diagrams_for
from app.intelligence.architecture_security import OWNERSHIP
from app.llm.architecture_prompts import ARCHITECTURE_SECTION_SYSTEM_PROMPT
from app.llm.gemini_client import GeminiError
from app.llm.ollama_client import OllamaError, OllamaInvalidResponse, OllamaOutputTruncated
from app.llm.provider import cloud_json
from app.schemas.architecture import (
    AccessPermission, APIArchitecture, APIConvention, ApplicationModule, ArchitectureDecision, ComponentInterface,
    DatabaseArchitecture, DeploymentArchitecture, ExternalIntegration, OperationalControl, RuntimeService,
    SecurityArchitecture, SecurityControl,
)


MAX_CONTEXT_CHARS = 18_000
MAX_SECTION_ATTEMPTS = 2


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponsibilityLink(Section):
    requirement_id: str
    responsibility_index: int = Field(ge=0)


class Placement(Section):
    component_id: str = Field(min_length=1)
    module_id: str = Field(min_length=1)
    component_type: str = Field(min_length=1)
    runtime_boundary: str = Field(min_length=1)
    required_interfaces: list[str] = Field(default_factory=list)
    additional_responsibilities: list[str] = Field(default_factory=list)
    responsibility_links: list[ResponsibilityLink] = Field(default_factory=list)


class GeneratedModule(ApplicationModule):
    description: str = Field(min_length=3)


class GeneratedInterface(ComponentInterface):
    owner_component_id: str = Field(min_length=1)
    contract: str = Field(min_length=1)


class ApplicationSection(Section):
    modules: list[GeneratedModule]
    placements: list[Placement]
    interfaces: list[GeneratedInterface]
    decisions: list[ArchitectureDecision] = Field(default_factory=list)


class DataSection(Section):
    database: DatabaseArchitecture


class PathParameterSchema(Section):
    name: str
    json_schema: str = Field(alias="schema_json")


class ErrorResponse(Section):
    status_code: str
    description: str


class GeneratedAPI(APIArchitecture):
    """Keep model-generated inline JSON separate from the persisted API contract."""
    api_id: str = Field(min_length=1)
    endpoint: str = Field(min_length=1)
    owner_component_id: str = Field(min_length=1)
    request_schema: str | None = None
    response_schema: str = Field(min_length=2)
    path_parameters: list[PathParameterSchema] = Field(default_factory=list)
    error_responses: list[ErrorResponse]
    authorization_control_id: None = None


class APISection(Section):
    apis: list[GeneratedAPI]
    integrations: list[ExternalIntegration] = Field(default_factory=list)
    api_conventions: list[APIConvention] = Field(default_factory=list)


class AuthorizationBinding(Section):
    api_id: str
    control_id: str


class SecuritySection(Section):
    security_controls: list[SecurityControl]
    permissions: list[AccessPermission] = Field(default_factory=list)
    api_authorization: list[AuthorizationBinding] = Field(default_factory=list)
    api_auth_scheme: Literal["bearer", "basic", "session_cookie"] | None = None
    session_cookie_name: str | None = None
    role_permissions: list[str] = Field(default_factory=list)
    security: SecurityArchitecture | None = None


class DeploymentSection(Section):
    runtime_services: list[RuntimeService]
    deployment: DeploymentArchitecture | None = None


class OperationsSection(Section):
    operational_controls: list[OperationalControl]


@dataclass(frozen=True)
class Stage:
    name: str
    schema: type[Section]
    tokens: int
    instruction: str
    scopes: tuple[str, ...] = ()
    context_keys: tuple[str, ...] = ()


STAGES = (
    Stage("application", ApplicationSection, 2800,
          "Place every component in an owned module with a runtime boundary. Keep existing component IDs. "
          "Declare meaningful interfaces and their owners. Each responsibility_links entry pairs a requirement_id "
          "from the SRS with a responsibility_index (existing zero-based indexes first, then additional responsibilities). "
          "Describe each module's concrete responsibility in its description. Leave module dependencies empty unless "
          "another module supplies a capability required here. Never add a module dependency on itself. "
          "Give each interface a contract and the exact owning component ID. Use an empty interfaces array if none are needed. "
          "Include exactly one placement for every supplied component ID. Each placement must name a declared "
          "module ID, a component type, and a runtime boundary. Use the numeric index, not the responsibility text. For an optional frontend, "
          "record a reasoned proposed decision with alternatives or deferral. Data ownership is assigned in the data stage.",
          ("frontend",), ("modules", "core_features", "workflows", "open_decisions")),
    Stage("data", DataSection, 2500,
          "Describe only required persistent entities. Supply owning module IDs, non-null keys, typed attributes, "
          "foreign key fields and justified relationships. Every attribute uses exactly name, data_type and nullable. "
          'For example {"name":"record_id","data_type":"integer","nullable":false}. '
          "Do not add attribute_id or type fields. When approved requirements grant access to owned records, "
          "model the non-null authenticated owner attribute. Use one-to-one, one-to-many, many-to-one or many-to-many.",
          ("data", "ownership"), ("data_entities", "business_rules")),
    Stage("api", APISection, 3700,
          "Give every endpoint a unique, non-empty api_id. Design concrete HTTP methods and relative paths, and use an existing "
          "component ID as owner_component_id. Encode each actual inline JSON Schema "
          "as a JSON string, for example {\"type\":\"object\",\"properties\":{\"id\":{\"type\":\"integer\"}}}. "
          "Use lowercase JSON Schema types, properties objects and required arrays. Each path parameter entry has a name and "
          "schema_json string. Use null for a request without a body. List errors by status_code string and description, "
          "including 401 and 403 for protected routes. Describe required "
          "authorization behavior but omit authorization_control_id until the security stage. Link only existing entities. "
          "Use owned_entity_ids to distinguish owner-scoped resources from shared lookup data. "
          "Confirm integrations only using approved dependency evidence. For REST requirements, add API conventions "
          "that state resource naming, HTTP method semantics and response/error handling, citing concrete endpoint IDs "
          "and the approved REST requirement IDs. Keep contracts compact.",
          ("api",), ("workflows", "dependencies", "external_integrations")),
    Stage("security", SecuritySection, 2400,
          "Specify enforceable controls and role permissions as 'Role name: allowed operations and resource boundary'. "
          "For each supplied protected API, return an api_authorization entry containing its api_id and the control_id. "
          "Leave this list empty when no protected APIs are supplied. Specify the matching auth scheme. Each control "
          "must link declared permission IDs, endpoint entity IDs and enforcement component IDs within the endpoint's "
          "application dependency chain. When ownership_required is true, link a rule for every owned_entity_id using its "
          "actual non-null owner attribute and subject authenticated_principal. Cover security_requirement_ids in both "
          "the control and its permissions. Ordinary functional IDs are not authorization requirements. Use only approved "
          "role names and grants justified by the supplied requirements. Include a compact security summary with "
          "authentication, authorization, data protection, input validation, API security, secret management, trust "
          "boundaries, and relevant threats.",
          ("security", "ownership"), ("user_roles", "risks", "risk_mitigations")),
    Stage("deployment", DeploymentSection, 2200,
          "Map every component to a runtime service. List environments, network boundaries, health, failure behavior, "
          "configuration names and real service dependencies. Include a deployment topology and runtime requirements. "
          "Describe persistent storage when entities exist.",
          ("deployment",), ()),
    Stage("operations", OperationsSection, 2400,
          "Provide procedures with responsible roles and existing service IDs. Cover logging, health, error monitoring, "
          "maintenance and incident response for each critical service, plus database backup and recovery. When required, "
          "use a testing control with verification.tool, concrete unit_boundaries and integration_boundaries, and an "
          "integration_approach that explains how relevant services and data are exercised. Use the approved testing "
          "tool and cite the testing requirement ID. Link direct evidence only.",
          ("operations", "testing"), ("non_functional_requirements",)),
)


def _context(stage, approved, decisions, document, scope, receipt):
    focus = set().union(*(scope.get(key, set()) for key in stage.scopes))
    if stage.name in {"application", "api", "data"}:
        focus.update(item["requirement_id"] for item in approved["requirements"]
                     if item["kind"] == "FR" or item["category"] == "functional")
    context = {
        "source": {"id": approved["id"], "version": approved["version"]},
        "requirement_ids": sorted(focus),
        "requirements": [{k: item[k] for k in ("requirement_id", "description", "kind", "acceptance_criteria")
                          if item.get(k)}
                         for item in approved["requirements"] if item["requirement_id"] in focus],
        "constraints": approved.get("constraints") or [],
        "approved_decisions": [item for item in decisions if not item.get("related_requirement_ids")
                               or focus.intersection(item["related_requirement_ids"])],
        "srs": {key: approved[key] for key in stage.context_keys if approved.get(key)},
    }
    if stage.name == "application":
        context["decision_only_requirement_ids"] = sorted(scope["optional_frontend"])
    if stage.name == "api":
        context["confirmed_dependencies"] = receipt["confirmed_dependencies"]
    if stage.name == "security":
        context["risk_ids"] = receipt["risk_ids"]
    if stage.name != "operations":
        context["components"] = [{"id": item.component_id, "name": item.name, "module_id": item.module_id,
                                  **({"responsibilities": [{"index": index, "text": text}
                                                           for index, text in enumerate(item.responsibilities)],
                                      "dependencies": item.dependencies}
                                     if stage.name == "application" else {})}
                                 for item in document.system.components]
    if stage.name == "deployment":
        for component, source in zip(context["components"], document.system.components):
            component["dependencies"] = source.dependencies
    if stage.name in {"data", "api"}:
        context["modules"] = [{"id": item.id, "name": item.name} for item in document.modules]
    if stage.name in {"api", "security", "deployment"}:
        context["entities"] = [{"id": item.entity_id, "name": item.name, "sensitivity": item.sensitivity}
                               for item in document.database.entities]
    if stage.name == "security":
        protected = [api for api in document.apis if api.authentication_required]
        resources = {identifier for api in protected for identifier in api.entity_ids}
        context["entities"] = [{"id": entity.entity_id, "name": entity.name, "sensitivity": entity.sensitivity,
                                "non_null_attributes": [attr.name for attr in entity.attributes if not attr.nullable]}
                               for entity in document.database.entities
                               if entity.entity_id in resources or entity.sensitivity in {"restricted", "confidential"}]
        for component, source in zip(context["components"], document.system.components):
            component["dependencies"] = source.dependencies
        context["apis"] = [{"id": api.api_id, "method": api.method, "path": api.endpoint,
                            "authorization": api.authorization_requirements, "protected": True,
                            "owner_component_id": api.owner_component_id, "entity_ids": api.entity_ids,
                            "owned_entity_ids": api.owned_entity_ids or (api.entity_ids if (
                                set(api.related_requirement_ids) & scope["ownership"]
                                or OWNERSHIP.search(api.authorization_requirements)) else []),
                            "authentication_scheme": api.authentication_scheme,
                            "authorization_control_id": api.authorization_control_id,
                            "security_requirement_ids": sorted(set(api.related_requirement_ids) & scope["security"]),
                            "ownership_required": bool(api.owned_entity_ids or set(api.related_requirement_ids) & scope["ownership"]
                                                       or OWNERSHIP.search(api.authorization_requirements))}
                           for api in protected]
        context["existing_authentication_scheme"] = document.security.api_auth_scheme
    if stage.name == "deployment":
        context["topology"] = document.deployment.topology
        context["database"] = document.database.selection
        context["deployment_constraints"] = receipt.get("deployment_constraints", [])
    if stage.name == "operations":
        context["services"] = [{"id": item.id, "kind": item.kind, "name": item.name, "critical": item.critical}
                               for item in document.runtime_services]
    return context


class SectionRejected(ValueError):
    def __init__(self, *issues):
        self.issues = list(issues)
        super().__init__("Architecture section failed validation")


def _merge(existing, items, key, *, coverage=False):
    by_id = {getattr(item, key): item for item in existing}
    returned = set()
    for item in items:
        identifier = getattr(item, key)
        if not identifier.strip() or identifier in returned:
            raise SectionRejected({"code": "duplicate_or_empty_identifier", "identifier": identifier})
        returned.add(identifier)
        if identifier in by_id:
            current = by_id[identifier]
            if coverage and item.model_dump(exclude={"related_requirement_ids"}) == current.model_dump(exclude={"related_requirement_ids"}):
                current.related_requirement_ids = list(dict.fromkeys([*current.related_requirement_ids, *item.related_requirement_ids]))
            elif item != current:
                raise SectionRejected({"code": "conflicting_identifier", "identifier": identifier})
        else:
            existing.append(item)


def _fill(model, field, value):
    current = getattr(model, field)
    if current and value and current != value:
        raise SectionRejected({"code": "conflicting_field", "field": field})
    if not current and value:
        setattr(model, field, value)


def _api_contract(item):
    parameters = {parameter.name: json.loads(parameter.json_schema) for parameter in item.path_parameters}
    if len(parameters) != len(item.path_parameters):
        raise SectionRejected({"code": "duplicate_path_parameter", "identifier": item.api_id})
    errors = {error.status_code: error.description for error in item.error_responses}
    if len(errors) != len(item.error_responses):
        raise SectionRejected({"code": "duplicate_api_error_status", "identifier": item.api_id})
    return APIArchitecture.model_validate({
        **item.model_dump(exclude={"request_schema", "response_schema", "path_parameters", "error_responses"}),
        "request_schema": json.loads(item.request_schema) if item.request_schema is not None else {},
        "response_schema": json.loads(item.response_schema),
        "path_parameters": parameters,
        "error_responses": errors,
    })


def _apply(document, output, valid_ids, scope, *, reject_bad_links, coverage=False):
    candidate = document.model_copy(deep=True)
    rejected_links = []
    if isinstance(output, ApplicationSection):
        for module in output.modules:
            if module.id in module.dependencies:
                raise SectionRejected({"code": "module_self_dependency", "identifier": module.id})
        _merge(candidate.modules, output.modules, "id", coverage=coverage)
        _merge(candidate.interfaces, output.interfaces, "id", coverage=coverage)
        _merge(candidate.decisions, [item.model_copy(update={"status": "proposed", "decision_source": "ai_proposal"})
                                     for item in output.decisions], "decision_id")
        components = {item.component_id: item for item in candidate.system.components}
        placed = set()
        for placement in output.placements:
            identifier = placement.component_id
            if identifier in placed or identifier not in components:
                raise SectionRejected({"code": "invalid_component_placement", "identifier": identifier})
            placed.add(identifier)
            component = components[identifier]
            for field in ("module_id", "component_type", "runtime_boundary", "required_interfaces"):
                _fill(component, field, getattr(placement, field))
            responsibilities = [*component.responsibilities, *placement.additional_responsibilities]
            component.responsibilities = list(dict.fromkeys(responsibilities))
            for link in placement.responsibility_links:
                code, index = link.requirement_id, link.responsibility_index
                if code not in valid_ids or index >= len(responsibilities):
                    issue = {"code": "invalid_responsibility_reference", "requirement_ids": [code],
                             "component_id": identifier, "index": index, "responsibility_count": len(responsibilities)}
                    if reject_bad_links:
                        raise SectionRejected(issue)
                    rejected_links.append(issue)
                    continue
                existing = component.requirement_coverage.get(code, "")
                if existing.strip() not in {line.strip() for line in component.responsibilities if len(line.split()) >= 3}:
                    component.requirement_coverage[code] = responsibilities[index]
                if code not in component.related_requirement_ids:
                    component.related_requirement_ids.append(code)
        interfaces = {item.id: item for item in candidate.interfaces}
        for interface in interfaces.values():
            owner = components.get(interface.owner_component_id)
            if owner and interface.id not in owner.provided_interfaces:
                owner.provided_interfaces.append(interface.id)
        for component in components.values():
            required = []
            for interface_id in dict.fromkeys(component.required_interfaces):
                interface = interfaces.get(interface_id)
                if interface and interface.owner_component_id == component.component_id:
                    rejected_links.append({"code": "self_interface_reference", "component_id": component.component_id,
                                           "identifier": interface_id})
                    continue
                required.append(interface_id)
                if interface and interface.owner_component_id in components and interface.owner_component_id not in component.dependencies:
                    # A declared interface consumption establishes a dependency on its owner.
                    component.dependencies.append(interface.owner_component_id)
            component.required_interfaces = required
        missing = [item.component_id for item in components.values()
                   if not (item.module_id and item.component_type.strip() and item.runtime_boundary.strip())]
        if missing:
            raise SectionRejected(*({"code": "component_placement_missing", "identifier": identifier}
                                    for identifier in missing[:12]))
    elif isinstance(output, DataSection):
        database = candidate.database
        _merge(database.entities, output.database.entities, "entity_id", coverage=coverage)
        for field in ("selection", "justification", "constraints", "relationships", "index_recommendations", "data_ownership"):
            _fill(database, field, getattr(output.database, field))
        for module in candidate.modules:
            module.data_ownership = list(dict.fromkeys([*module.data_ownership, *(
                entity.entity_id for entity in database.entities if entity.data_owner == module.id
            )]))
        if (scope["data"] or scope["entities"]) and not database.entities:
            raise SectionRejected({"code": "persistent_entities_missing"})
    elif isinstance(output, APISection):
        apis = [_api_contract(item) for item in output.apis]
        if coverage:
            bindings = {item.api_id: item.authorization_control_id for item in candidate.apis}
            for item in apis:
                item.authorization_control_id = bindings.get(item.api_id)
        _merge(candidate.apis, apis, "api_id", coverage=coverage)
        _merge(candidate.integrations, output.integrations, "id")
        _merge(candidate.api_conventions, output.api_conventions, "id", coverage=coverage)
        if scope["api"] and not candidate.apis:
            raise SectionRejected({"code": "api_contracts_missing"})
    elif isinstance(output, SecuritySection):
        if output.security:
            for field in ("authentication", "authorization", "data_protection", "input_validation",
                          "api_security", "secret_management", "trust_boundaries", "threat_considerations"):
                _fill(candidate.security, field, getattr(output.security, field))
        _merge(candidate.security.permissions, output.permissions, "id", coverage=coverage)
        _merge(candidate.security_controls, output.security_controls, "id", coverage=coverage)
        _fill(candidate.security, "api_auth_scheme", output.api_auth_scheme)
        _fill(candidate.security, "session_cookie_name", output.session_cookie_name)
        candidate.security.role_permissions = list(dict.fromkeys([*candidate.security.role_permissions, *output.role_permissions]))
        apis = {item.api_id: item for item in candidate.apis}
        controls = {item.id for item in candidate.security_controls}
        bound = set()
        for binding in output.api_authorization:
            api_id, control_id = binding.api_id, binding.control_id
            if api_id in bound or api_id not in apis or control_id not in controls or not apis[api_id].authentication_required:
                raise SectionRejected({"code": "invalid_api_authorization_binding", "identifier": api_id})
            bound.add(api_id)
            _fill(apis[api_id], "authorization_control_id", control_id)
        if scope["security"] and not controls:
            raise SectionRejected({"code": "security_controls_missing"})
    elif isinstance(output, DeploymentSection):
        if output.deployment:
            for field in type(output.deployment).model_fields:
                _fill(candidate.deployment, field, getattr(output.deployment, field))
        _merge(candidate.runtime_services, output.runtime_services, "id", coverage=coverage)
        if not candidate.runtime_services:
            raise SectionRejected({"code": "runtime_services_missing"})
    elif isinstance(output, OperationsSection):
        _merge(candidate.operational_controls, output.operational_controls, "id", coverage=coverage)
        if not candidate.operational_controls:
            raise SectionRejected({"code": "operational_controls_missing"})
    return candidate, rejected_links


def _blocking_issues(validation, stage):
    # These checks require evidence later in the dependency order or at final review.
    deferred = {"drivers_missing", "requirement_without_architecture_coverage", "component_coverage_missing",
                "approved_entities_missing", "role_permissions_missing", "operational_controls_missing",
                "runtime_services_missing"}
    if stage != "security":
        deferred |= {"api_authorization_missing", "sensitive_entity_control_missing", "security_section_missing"}
    if stage != "deployment":
        deferred |= {"runtime_mapping_missing", "persistent_storage_missing", "deployment_section_missing", "database_deployment_missing"}
    if stage != "operations":
        deferred.add("operational_coverage_missing")
    return {(issue.code, issue.path or "", issue.message, tuple(issue.requirement_ids)) for issue in validation.errors
            if issue.code not in deferred and not issue.code.endswith(("_design_evidence_missing", "_requirement_unmapped"))
            and (stage == "security" or not issue.code.startswith("security_contract_")
                 or issue.code == "security_contract_public_conflict")}


def _validate_section(stage, before, candidate, validate):
    original = _blocking_issues(validate(before), stage)
    after = _blocking_issues(validate(candidate), stage)
    # Structural checks owned by this stage still apply if a core field already caused the same issue.
    owned = {
        "security": {"api_authorization_missing", "sensitive_entity_control_missing", "security_section_missing"},
        "deployment": {"runtime_mapping_missing", "persistent_storage_missing", "deployment_section_missing", "database_deployment_missing"},
        "operations": {"operational_coverage_missing"},
    }
    problems = sorted((after - original) | {issue for issue in after if issue[0] in owned.get(stage, set())
                                            or stage == "security" and issue[0].startswith("security_contract_")})
    if problems:
        raise SectionRejected(*({"code": code, "path": path, "message": message, "requirement_ids": list(ids)}
                                for code, path, message, ids in problems[:12]))


def _failure(error):
    if isinstance(error, SectionRejected):
        return "section_validation_failed", error.issues, True
    if isinstance(error, GeminiError):
        return error.category, [], error.category in {"output_truncated", "invalid_response", "empty_response"}
    if isinstance(error, OllamaOutputTruncated):
        return "output_truncated", [], True
    if isinstance(error, ValidationError):
        return "invalid_section_output", [
            {"code": issue["type"], "path": ".".join(map(str, issue["loc"]))}
            for issue in error.errors(include_input=False)[:12]
        ], True
    if isinstance(error, json.JSONDecodeError):
        return "invalid_section_output", [{"code": "invalid_json", "line": error.lineno, "column": error.colno}], True
    if isinstance(error, (OllamaInvalidResponse, ValueError)):
        return "invalid_section_output", [], True
    return type(error).__name__, [], False


def _response_schema(stage, document, repair):
    schema = stage.schema.model_json_schema()
    definitions = schema.get("$defs", {})
    properties = schema["properties"]
    if stage.name == "application":
        identifiers = [item.component_id for item in document.system.components]
        for definition, field in (("Placement", "component_id"), ("GeneratedInterface", "owner_component_id")):
            definitions[definition]["properties"][field]["enum"] = identifiers
        if not repair:
            properties["placements"].update(minItems=len(identifiers), maxItems=len(identifiers))
    elif stage.name == "data":
        attribute = definitions["DatabaseAttribute"]
        attribute["required"] = ["name", "data_type", "nullable"]
        attribute["properties"]["data_type"]["minLength"] = 1
        entity = definitions["DatabaseEntityArchitecture"]
        entity["required"].extend(("attributes", "primary_keys"))
        for field in ("attributes", "primary_keys"):
            entity["properties"][field]["minItems"] = 1
        modules = [module.id for module in document.modules]
        if modules:
            entity["required"].append("data_owner")
            entity["properties"]["data_owner"] = {"type": "string", "enum": modules}
    elif stage.name == "api":
        api = definitions["GeneratedAPI"]["properties"]
        api["owner_component_id"]["enum"] = [component.component_id for component in document.system.components]
        entity_ids = [entity.entity_id for entity in document.database.entities]
        for field in ("entity_ids", "owned_entity_ids"):
            if entity_ids:
                api[field]["items"]["enum"] = entity_ids
            else:
                api[field]["maxItems"] = 0
    elif stage.name == "security":
        ids = [api.api_id for api in document.apis if api.authentication_required]
        if ids and not repair:
            schema["required"].append("api_authorization")
            properties["api_authorization"]["minItems"] = len(ids)
            definitions["AuthorizationBinding"]["properties"]["api_id"]["enum"] = ids
        if not ids:
            properties["api_authorization"]["maxItems"] = 0
        if not document.security.authentication:
            summary = definitions["SecurityArchitecture"]
            required = ["authentication", "authorization", "data_protection", "input_validation",
                        "api_security", "secret_management", "trust_boundaries", "threat_considerations"]
            summary["required"] = required
            for name in required:
                summary["properties"][name]["minItems"] = 1
            schema["required"].append("security")
            properties["security"] = {"$ref": "#/$defs/SecurityArchitecture"}
    elif stage.name == "deployment" and not document.deployment.topology:
        summary = definitions["DeploymentArchitecture"]
        summary["required"] = ["topology", "runtime_requirements", "environment_configuration"]
        if document.database.entities:
            summary["required"].append("database_deployment")
        for field in summary["required"]:
            prop = summary["properties"][field]
            prop["minItems" if prop["type"] == "array" else "minLength"] = 1
        schema["required"].append("deployment")
        properties["deployment"] = {"$ref": "#/$defs/DeploymentArchitecture"}
    return schema


async def generate_sections(provider, project_id, document, approved, decisions, scope, receipt, evaluate, checkpoints=None):
    """Merge only validated contributions. A failed request cannot discard earlier sections."""
    valid_ids = set(approved["requirement_ids"])
    document = document.model_copy(update={"contract_version": 1})
    report = {}

    def validate(candidate):
        candidate.diagrams = diagrams_for(candidate)
        return evaluate(candidate)

    persistence_required = bool(scope["data"] or scope["entities"] or document.database.selection or document.database.entities)
    dependencies = {"data": ("application",), "api": ("application",), "security": ("application",), "deployment": ("application",),
                    "operations": ("deployment",)}
    if persistence_required:
        dependencies["api"] += ("data",)
        dependencies["deployment"] += ("data",)

    def issue_keys(issues):
        return {(item.code, item.path, item.message, tuple(item.requirement_ids)) for item in issues}

    async def attempt_section(stage, current, entry, coverage_issues=()):
        preparation_started = perf_counter()
        context = _context(stage, approved, decisions, current, scope, receipt)
        before = issue_keys(validate(current).errors) if coverage_issues else set()
        targets = issue_keys(coverage_issues)
        if coverage_issues:
            codes = {code for issue in coverage_issues for code in issue.requirement_ids}
            context["requirements"] = [item for item in approved["requirements"] if item["requirement_id"] in codes]
            context["coverage_repair"] = {
                "issues": [{"code": item.code, "requirement_ids": item.requirement_ids} for item in coverage_issues],
                "instruction": "Add only evidence for these requirements. Preserve accepted contracts, controls and decisions. "
                               "Return empty arrays for unchanged records.",
            }
            evidence = {
                "api": (current.apis, "api_id"), "data": (current.database.entities, "entity_id"),
                "security": (current.security_controls, "id"), "operations": (current.operational_controls, "id"),
                "deployment": (current.runtime_services, "id"), "application": (current.decisions, "decision_id"),
            }
            records, key = evidence[stage.name]
            context["existing_section_ids"] = [getattr(item, key) for item in records]
            if stage.name == "api":
                context["existing_routes"] = [{"id": api.api_id, "method": api.method, "path": api.endpoint}
                                              for api in current.apis]
        payload = {"section": stage.name, "instruction": stage.instruction, **context}
        slot = f"repair:{stage.name}" if coverage_issues else stage.name
        response_schema = _response_schema(stage, current, bool(coverage_issues))
        checkpoint_key = checkpoints.fingerprint([payload, response_schema]) if checkpoints else None
        context_preparation_ms = round((perf_counter() - preparation_started) * 1000, 2)
        cached = checkpoints.reusable(slot, checkpoint_key) if checkpoints else None
        if cached is not None:
            try:
                candidate, rejected_links = _apply(current, stage.schema.model_validate(cached), valid_ids, scope,
                                                     reject_bad_links=False, coverage=bool(coverage_issues))
                _validate_section(stage.name, current, candidate, validate)
                if coverage_issues and (issue_keys(validate(candidate).errors) - before
                                        or not targets - issue_keys(validate(candidate).errors)):
                    raise SectionRejected({"code": "checkpoint_no_longer_valid"})
            except ValueError:
                pass
            else:
                entry["attempts"].append({"status": "success", "reused": True, "issues": rejected_links})
                entry["status"] = "completed"
                checkpoints.update(stage.name, entry)
                return candidate
        if checkpoints:
            checkpoints.update(stage.name, {**entry, "status": "running"}, slot=slot)
        provider_limit = (settings.GEMINI_MAX_OUTPUT_TOKENS if provider.policy.mode == "gemini" else settings.OLLAMA_NUM_PREDICT)
        if provider.policy.mode == "hybrid" and provider.policy.cloud_enabled and provider.policy.allow_cloud_fallback:
            provider_limit = min(provider_limit, settings.GEMINI_MAX_OUTPUT_TOKENS)
        for number in range(len(entry["attempts"]) + 1, MAX_SECTION_ATTEMPTS + 1):
            attempt = {"number": number, "max_output_tokens": min(stage.tokens, provider_limit),
                       "provider": provider.provider, "model": provider.model}
            if coverage_issues:
                attempt["kind"] = "coverage_repair"
            entry["attempts"].append(attempt)
            attempt_payload = dict(payload)
            if number > 1 and not coverage_issues:
                previous = entry["attempts"][-2]
                attempt_payload["retry"] = {"failure": previous["category"], "issues": previous["issues"],
                                    "instruction": "Return a smaller valid JSON object. Fix the cited issues and omit optional prose."}
            prompt = json.dumps(attempt_payload, ensure_ascii=False, separators=(",", ":"))
            attempt["context_chars"] = len(prompt)
            if len(prompt) > MAX_CONTEXT_CHARS:
                attempt.update(status="error", category="section_context_too_large", issues=[])
                break
            started = perf_counter()
            try:
                result = await provider.generate_structured(
                    prompt=prompt, schema=stage.schema, response_schema=response_schema,
                    operation=f"architecture_section_{stage.name}",
                    system=ARCHITECTURE_SECTION_SYSTEM_PROMPT, project_id=project_id,
                    max_tokens=attempt["max_output_tokens"],
                    trace_metadata={"context_chars": len(prompt), "max_output_tokens": attempt["max_output_tokens"],
                                    "context_preparation_ms": context_preparation_ms},
                    cloud_prompt=cloud_json({"system": ARCHITECTURE_SECTION_SYSTEM_PROMPT, **attempt_payload}, list_limit=None)
                    if provider.policy.mode != "local" and provider.policy.cloud_enabled else None,
                )
                attempt["provider_ms"] = round((perf_counter() - started) * 1000)
                attempt.update(provider=result.provider, model=result.model)
                validation_started = perf_counter()
                candidate, rejected_links = _apply(
                    current, result.value, valid_ids, scope, reject_bad_links=number < MAX_SECTION_ATTEMPTS,
                    coverage=bool(coverage_issues),
                )
                _validate_section(stage.name, current, candidate, validate)
                if coverage_issues:
                    remaining = issue_keys(validate(candidate).errors)
                    if remaining - before:
                        raise SectionRejected({"code": "coverage_repair_regression"})
                    if not targets - remaining:
                        raise SectionRejected({"code": "coverage_repair_no_progress"})
            except (OllamaError, GeminiError, ValueError) as exc:
                category, issues, retry = _failure(exc)
                attempt.update(status="error", category=category, issues=issues)
                if not retry:
                    break
            else:
                attempt["status"] = "success"
                if rejected_links:
                    attempt["issues"] = rejected_links
                entry.update(status="completed", provider=result.provider, model=result.model)
                attempt["validation_ms"] = round((perf_counter() - validation_started) * 1000, 2)
                attempt["duration_ms"] = round((perf_counter() - started) * 1000)
                if checkpoints:
                    checkpoints.update(stage.name, entry, slot=slot, key=checkpoint_key,
                                       value=result.value.model_dump(mode="json", by_alias=True, exclude_defaults=True))
                return candidate
            finally:
                attempt["duration_ms"] = round((perf_counter() - started) * 1000)
        if checkpoints:
            checkpoints.update(stage.name, entry)
        return current

    for stage in STAGES:
        blocked_by = [name for name in dependencies.get(stage.name, ()) if report[name]["status"] != "completed"]
        if blocked_by:
            report[stage.name] = {"status": "blocked", "blocked_by": blocked_by, "attempts": []}
            if checkpoints:
                checkpoints.update(stage.name, report[stage.name])
            continue
        entry = {"status": "failed", "attempts": []}
        report[stage.name] = entry
        document = await attempt_section(stage, document, entry)

    coverage_stages = {
        "api_design_evidence_missing": "api", "data_design_evidence_missing": "data",
        "security_design_evidence_missing": "security", "role_permissions_missing": "security",
        "deployment_design_evidence_missing": "deployment", "operations_design_evidence_missing": "operations",
        "testing_design_evidence_missing": "operations", "frontend_design_evidence_missing": "application",
        "requirement_without_architecture_coverage": "application",
    }
    for stage in STAGES:
        entry = report[stage.name]
        if entry["status"] == "completed" and len(entry["attempts"]) < MAX_SECTION_ATTEMPTS:
            gaps = [item for item in validate(document).errors if coverage_stages.get(item.code) == stage.name]
            if gaps:
                document = await attempt_section(stage, document, entry, gaps)
    return document, report
