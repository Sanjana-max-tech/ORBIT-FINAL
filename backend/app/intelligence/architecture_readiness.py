"""Review checks for designs based on a managed requirements specification."""
from collections import Counter, defaultdict
import re

from app.intelligence.architecture_artifacts import (
    CARDINALITIES, ROUTE_PARAMETER, api_operation, design_elements, diagrams_for, requirement_trace, validated_api_contract,
)
from app.intelligence.architecture_security import OWNERSHIP, authentication_scheme, has_structured_contract, validate_security_contract
from app.intelligence.architecture_validator import HTTP_METHODS, validate_architecture
from app.intelligence.intake import CLOUD_DEPLOYMENT, CLOUD_ONLY, OFFLINE
from app.intelligence.project_classifier import project_classifier
from app.schemas.architecture import ArchitectureIssue

OPERATIONS = {
    "logging": r"\b(?:logging|logs?)\b",
    "metrics": r"\b(?:metrics|monitoring|observability)\b",
    "backup": r"\bbackups?\b",
    "recovery": r"\b(?:disaster recovery|restore)\b",
    "incident_response": r"\bincident response\b",
}


def requirement_text(item):
    return " ".join([item.get("title") or "", item.get("description") or "", *(
        criterion.get("description") or "" for criterion in (item.get("acceptance_criteria") or [])
        if isinstance(criterion, dict)
    )])


def architecture_scope(requirements, specification):
    scopes = {name: set() for name in ("api", "rest", "data", "security", "ownership", "testing", "frontend",
                                     "optional_frontend", "deployment", "operations")}
    for code, item in requirements.items():
        description = requirement_text(item)
        if re.search(r"\bREST(?:ful)?\b", description, re.I):
            scopes["rest"].add(code)
        if item.get("requirement_kind") == "API" or code in scopes["rest"]:
            scopes["api"].add(code)
        if item.get("requirement_kind") == "DATA" or re.search(r"\bMySQL\b|\bpersist(?:ence|ent)?\b", description, re.I):
            scopes["data"].add(code)
        if re.search(r"\b(?:authenticat\w*|authoriz\w*|access control|JSON Web Tokens|JWT)\b", description, re.I):
            scopes["security"].add(code)
        if OWNERSHIP.search(description):
            scopes["ownership"].add(code)
        if re.search(r"\b(?:pytest|automated tests?|integration tests?|unit tests?)\b", description, re.I):
            scopes["testing"].add(code)
        if re.search(r"\b(?:front[ -]?end|web client)\b", description, re.I):
            scopes["frontend"].add(code)
            if re.search(r"\b(?:consider|evaluate|optional)\b", description, re.I):
                scopes["optional_frontend"].add(code)
        if item.get("category") == "infrastructure" or re.search(r"\b(?:deploy\w*|hosting|infrastructure)\b", description, re.I):
            scopes["deployment"].add(code)
        if any(re.search(pattern, description, re.I) for pattern in OPERATIONS.values()):
            scopes["operations"].add(code)
    scopes["roles"] = {role["name"].strip() for role in (specification.get("user_roles") or [])
                       if isinstance(role, dict) and (role.get("name") or "").strip()
                       and (scopes["security"] or role.get("permissions"))}
    scopes["entities"] = {entity["name"] for entity in (specification.get("data_entities") or [])
                          if isinstance(entity, dict) and entity.get("name")}
    for name in ("api", "rest", "data", "security", "ownership", "testing", "deployment", "operations"):
        scopes[name].difference_update(scopes["optional_frontend"])
    return scopes


def architecture_gaps(document, requirements, scope, *, verified_controls=None):
    issues = []

    def missing(code, message, path, ids=()):
        issues.append(ArchitectureIssue(code=code, message=message, path=path, requirement_ids=sorted(ids)))

    documented = defaultdict(set)
    for component in document.system.components:
        responsibilities = {line.strip() for line in component.responsibilities if len(line.split()) >= 3}
        for code in set(component.related_requirement_ids) & requirements.keys():
            if component.requirement_coverage.get(code, "").strip() in responsibilities:
                documented[code].add(component.component_id)

    testing_terms = (r"\bpytest\b", r"\bunit tests?\b", r"\bintegration tests?\b")
    test_evidence = defaultdict(list)
    for control in document.operational_controls:
        if control.kind == "testing" and control.description.strip() and control.responsibility.strip() and control.service_ids:
            for code in set(control.related_requirement_ids) & scope["testing"]:
                test_evidence[code].append(control.description)
    tested = {code for code, procedures in test_evidence.items() if all(
        not re.search(term, requirement_text(requirements[code]), re.I)
        or re.search(term, " ".join(procedures), re.I) for term in testing_terms
    )}
    if document.contract_version:
        services = {service.id for service in document.runtime_services}
        tested = {code for control in document.operational_controls if (
            control.kind == "testing" and control.responsibility.strip() and control.description.strip()
            and control.service_ids and set(control.service_ids) <= services and control.verification
        ) for code in set(control.related_requirement_ids) & scope["testing"]
            if _verification_covers(control.verification, requirement_text(requirements[code]))}
    components = {item.component_id for item in document.system.components}
    api_evidence = set()
    valid_endpoints = set()
    for api in document.apis:
        if api.owner_component_id not in components or api.method.upper() not in HTTP_METHODS or not api.purpose.strip():
            continue
        try:
            api_operation(api)
        except ValueError:
            continue
        valid_endpoints.add(api.api_id)
        api_evidence.update(api.related_requirement_ids)
    if document.contract_version:
        rest_evidence = {code for item in document.api_conventions
                         if item.api_ids and set(item.api_ids) <= valid_endpoints
                         and all(len(value.split()) >= 3 for value in (item.resources, item.methods, item.responses_and_errors))
                         for code in item.related_requirement_ids}
        api_evidence = (api_evidence - scope["rest"]) | (rest_evidence & scope["rest"])
    data_evidence = {code for entity in document.database.entities if entity.attributes and entity.primary_keys and entity.data_owner
                     for code in entity.related_requirement_ids}
    interface_evidence = {code for item in document.interfaces if item.owner_component_id in components and len(item.contract.split()) >= 3
                          for code in item.related_requirement_ids}
    control_evidence = {code for control in document.security_controls if len(control.policy.split()) >= 3
                        and (verified_controls is None or control.id in verified_controls)
                        for code in control.related_requirement_ids}
    deployment_evidence = {code for service in document.runtime_services
                           if service.environments and service.network_boundary.strip() and document.deployment.topology.strip()
                           for code in service.related_requirement_ids}
    service_ids = {service.id for service in document.runtime_services}
    operational_evidence = {code for code in scope["operations"] if all(
        not re.search(pattern, requirement_text(requirements[code]), re.I)
        or any(control.kind in ({"metrics", "error_monitoring"} if kind == "metrics" else {kind})
               and code in control.related_requirement_ids and len(control.description.split()) >= 3
               and control.responsibility.strip() and control.service_ids and set(control.service_ids) <= service_ids
               for control in document.operational_controls) for kind, pattern in OPERATIONS.items()
    )}
    evidence = {
        "api": (api_evidence, "apis"), "data": (data_evidence, "database.entities"),
        "security": (control_evidence, "security_controls"), "testing": (tested, "operational_controls"),
        "deployment": (deployment_evidence, "runtime_services"), "operations": (operational_evidence, "operational_controls"),
    }
    for name, (artifacts, path) in evidence.items():
        for code in sorted(scope[name] - artifacts):
            missing(f"{name}_design_evidence_missing", f"Provide concrete {name} design evidence for {code}.",
                    path, [code])

    frontend_decisions = {code for decision in document.decisions
                          if decision.decision.strip() and decision.rationale.strip() and decision.alternatives_considered
                          and re.search(r"\b(?:front[ -]?end|web client)\b", decision.title + " " + decision.decision, re.I)
                          for code in decision.related_requirement_ids}
    frontend_components = {code for component in document.system.components
                           if re.search(r"\b(?:front[ -]?end|web client|browser)\b",
                                        component.name + " " + component.component_type, re.I)
                           for code in component.related_requirement_ids if component.component_id in documented[code]}
    frontend_supported = (frontend_components - scope["optional_frontend"]) | frontend_decisions
    for code in sorted(scope["frontend"] - frontend_supported):
        missing("frontend_design_evidence_missing", f"Describe the client boundary or record a reasoned frontend decision for {code}.",
                "system.components", [code])
    assigned_domains = set().union(*(scope[name] for name in evidence), scope["frontend"])
    functional_evidence = {code for code, linked in documented.items() if linked} | api_evidence | data_evidence | interface_evidence
    for code in sorted(requirements.keys() - assigned_domains - functional_evidence):
        missing("requirement_without_architecture_coverage", f"Tie {code} to a concrete responsibility, interface, API or data design.",
                "system.components", [code])

    role_entries = {role.strip().casefold() for entry in document.security.role_permissions
                    for role, separator, policy in [entry.partition(":")] if separator and len(policy.split()) >= 3}
    for role in sorted(scope["roles"]):
        if role.casefold() not in role_entries:
            missing("role_permissions_missing", f"Specify allowed operations and resource boundaries for role {role}.",
                    "security.role_permissions", scope["security"])
    if scope["entities"] and not document.database.entities:
        missing("approved_entities_missing", "Describe the persistent entities named by the approved SRS.", "database.entities")
    if not document.runtime_services:
        missing("runtime_services_missing", "Describe the deployed services and their boundaries.", "runtime_services")
    if not document.operational_controls:
        missing("operational_controls_missing", "Describe health checks, failure handling and ownership.", "operational_controls")
    return issues, documented


def _verification_covers(strategy, requirement):
    if not strategy.tool.strip() or not strategy.unit_boundaries and not strategy.integration_boundaries:
        return False
    if re.search(r"\bpytest\b", requirement, re.I) and not re.search(r"\bpytest\b", strategy.tool, re.I):
        return False
    if re.search(r"\bunit tests?\b", requirement, re.I) and not any(len(value.split()) >= 3 for value in strategy.unit_boundaries):
        return False
    if strategy.integration_boundaries or re.search(r"\bintegration tests?\b", requirement, re.I):
        return (any(len(value.split()) >= 3 for value in strategy.integration_boundaries)
                and len(strategy.integration_approach.split()) >= 5)
    return True


def assess_design(document, source, requirements, *, managed, scope=None, approved_roles=()):
    result = validate_architecture(document, set(requirements))
    result.source = source
    result.traceability = requirement_trace(document, source)
    structured = has_structured_contract(document)
    contract_issues = []
    verified_controls = None
    if structured:
        contract_issues, verified_controls = validate_security_contract(
            document, requirements, (scope or {}).get("security", set()),
            (scope or {}).get("ownership", set()), approved_roles,
        )
        result.errors.extend(contract_issues)
    enforce_coverage = bool(scope and any(scope.values()))
    if enforce_coverage:
        gaps, documented = architecture_gaps(document, requirements, scope, verified_controls=verified_controls)
        result.errors = [issue for issue in result.errors if issue.code != "requirement_without_architecture_coverage"] + gaps
        result.uncovered_requirement_ids = sorted({code for issue in gaps if "evidence_missing" in issue.code
                                                   or issue.code == "requirement_without_architecture_coverage"
                                                   for code in issue.requirement_ids})
        for code, trace in result.traceability.items():
            trace["components"] = sorted(documented[code])
            trace["component_coverage_evidence"] = [
                f"{item.component_id}: {item.requirement_coverage[code]}" for item in document.system.components
                if item.component_id in documented[code] and code in item.requirement_coverage
            ]
            if code in scope["optional_frontend"]:
                for key in ("modules", "interfaces", "apis", "api_conventions", "entities", "security_controls", "integrations",
                            "runtime_services", "operational_controls"):
                    trace.pop(key, None)
                trace["components"] = []
                trace["component_coverage_evidence"] = []
        result.ready_for_review = not result.errors
    if not managed and not enforce_coverage and not structured:
        return result

    def blocker(code, message, path, codes=()):
        result.errors.append(ArchitectureIssue(code=code, message=message, path=path, requirement_ids=list(codes)))

    def warning(code, message, path):
        result.warnings.append(ArchitectureIssue(code=code, message=message, path=path, severity="WARNING"))

    groups = design_elements(document)
    if document.diagrams != diagrams_for(document):
        blocker("diagram_source_mismatch", "Regenerate diagrams from the current architecture elements.", "diagrams")
    for group, entries in groups.items():
        for identifier, count in Counter(identifier for identifier, _ in entries).items():
            if not identifier.strip() or count > 1:
                blocker("invalid_design_identifier", f"Use a unique, non-empty identifier for {identifier!r}.", group)
        for identifier, item in entries:
            unknown = sorted(set(item.related_requirement_ids) - requirements.keys())
            if unknown:
                blocker("invalid_requirement_reference", f"{identifier} links to requirements outside the approved SRS.", group, unknown)

    def references(values, group, identifier):
        unknown = sorted(set(values) - indexes[group].keys())
        if unknown:
            blocker("unknown_design_reference", f"{identifier} references unknown {group}: {', '.join(unknown)}.", group)

    def check_dependency_cycles(group):
        remaining = {identifier: set(item.dependencies) & indexes[group].keys()
                     for identifier, item in indexes[group].items()}
        while remaining:
            ready = {identifier for identifier, deps in remaining.items() if not deps}
            if not ready:
                blocker("circular_design_dependency", f"Resolve dependency cycles affecting {', '.join(sorted(remaining))}.", group)
                return
            remaining = {identifier: deps - ready for identifier, deps in remaining.items() if identifier not in ready}

    indexes = {key: dict(items) for key, items in groups.items()}
    components = indexes["components"]
    interfaces = indexes["interfaces"]
    entities = indexes["entities"]
    services = indexes["runtime_services"]
    if not document.drivers:
        blocker("drivers_missing", "Identify the approved requirements or constraints that drive this design.", "drivers")
    for driver in document.drivers:
        if not (driver.description.strip() and driver.priority and driver.implications.strip()):
            blocker("driver_details_missing", f"{driver.id} needs a description, priority and design implication.", "drivers")
    responsibilities = Counter((item.module_id, item.description.strip().casefold()) for item in components.values())
    for identifier, item in components.items():
        references([item.module_id] if item.module_id else [], "modules", identifier)
        if not all((item.component_type.strip(), item.module_id, item.runtime_boundary.strip(), item.responsibilities)):
            blocker("component_design_incomplete", f"{identifier} needs a module, type, responsibilities and runtime boundary.", "system.components")
        if responsibilities[item.module_id, item.description.strip().casefold()] > 1:
            blocker("component_responsibility_conflict", f"{identifier} duplicates a component responsibility in the same module.", "system.components")
        references(item.provided_interfaces + item.required_interfaces, "interfaces", identifier)
        for interface_id in item.provided_interfaces:
            if interface_id in interfaces and interfaces[interface_id].owner_component_id != identifier:
                blocker("interface_owner_mismatch", f"{identifier} is not the owner of {interface_id}.", "interfaces")
        for interface_id in item.required_interfaces:
            if interface_id in interfaces and interfaces[interface_id].owner_component_id not in item.dependencies:
                blocker("interface_dependency_missing", f"{identifier} must depend on the provider of {interface_id}.", "interfaces")
    for identifier, item in interfaces.items():
        owner = components.get(item.owner_component_id)
        if owner is None or identifier not in owner.provided_interfaces or not item.contract.strip():
            blocker("invalid_interface_owner", f"{identifier} needs an owning provider and an interface contract.", "interfaces")
    for item in document.api_conventions:
        references(item.api_ids, "apis", item.id)
    for item in document.modules:
        references(item.dependencies, "modules", item.id)
        references(item.interfaces, "interfaces", item.id)
        references(item.data_ownership, "entities", item.id)
        if item.id in item.dependencies or not item.description.strip():
            blocker("invalid_module_design", f"{item.id} needs a responsibility and must not depend on itself.", "modules")
    check_dependency_cycles("modules")

    controls = indexes["security_controls"]
    for item in controls.values():
        if not item.policy.strip():
            blocker("security_policy_missing", f"Describe the enforceable policy for {item.id}.", "security_controls")
        unknown_risks = set(item.risk_references) - set(source["risk_ids"])
        if unknown_risks:
            blocker("unknown_security_risk", f"{item.id} references risks outside the approved source.", "security_controls")
    for item in document.integrations:
        if not all(value.strip() for value in (item.external_system, item.description, item.authentication,
                                               item.failure_behavior, item.retry, item.timeout)):
            blocker("integration_details_missing", f"{item.id} needs data and failure behavior specifications.", "integrations")
        evidence = source["confirmed_dependencies"].get(item.evidence_reference)
        if item.status == "confirmed" and (not evidence or evidence.casefold() != item.external_system.strip().casefold()):
            blocker("unverified_integration", f"{item.id} needs matching evidence from the approved intelligence report.", "integrations")
        if not item.data_exchanged:
            warning("integration_data_unspecified", f"Document data exchanged by {item.id}.", "integrations")

    for item in entities.values():
        attributes = {attr.name: attr for attr in item.attributes}
        references([item.data_owner] if item.data_owner else [], "modules", item.entity_id)
        if not item.primary_keys or not item.data_owner or not attributes:
            blocker("entity_definition_incomplete", f"{item.name} needs attributes, a key and an owning module.", "database.entities")
        elif item.data_owner in indexes["modules"] and item.entity_id not in indexes["modules"][item.data_owner].data_ownership:
            blocker("entity_ownership_mismatch", f"The owner of {item.name} must declare it in data ownership.", "database.entities")
        if len(attributes) != len(item.attributes) or any(not attr.data_type.strip() for attr in item.attributes):
            blocker("invalid_entity_attributes", f"{item.name} needs unique attributes with declared types.", "database.entities")
        for key in item.primary_keys:
            if key in attributes and attributes[key].nullable:
                blocker("nullable_primary_key", f"{item.name}.{key} must be non-nullable.", "database.entities")
        foreign_keys = defaultdict(list)
        for index, key in enumerate(item.foreign_keys):
            foreign_keys[key.get("constraint") or index].append(key)
        for fields in foreign_keys.values():
            targets = {field.get("target_entity") or field.get("references") for field in fields}
            target = entities.get(next(iter(targets))) if len(targets) == 1 else None
            remote = {attr.name: attr.data_type.strip().casefold() for attr in target.attributes} if target else {}
            local_fields = [field.get("attribute") for field in fields]
            target_fields = [field.get("target_attribute") for field in fields]
            if (not target or target.primary_keys != target_fields or len(set(local_fields)) != len(fields) or any(
                name not in attributes or ref not in remote or attributes[name].data_type.strip().casefold() != remote[ref]
                for name, ref in zip(local_fields, target_fields)
            )):
                blocker("invalid_foreign_key_fields", f"{item.name} has a foreign key with missing fields or incompatible types.", "database.entities")
        if item.sensitivity == "unknown":
            warning("sensitivity_unresolved", f"Classify data handled by {item.name} before implementation.", "database.entities")
        if item.sensitivity in {"confidential", "restricted"} and not any(
                set(item.related_requirement_ids) & set(control.related_requirement_ids) for control in controls.values()):
            blocker("sensitive_entity_control_missing", f"Link {item.name} to an approved requirement with a data protection control.", "database.entities")
    for relationship in document.database.relationships:
        if relationship.relationship not in CARDINALITIES:
            blocker("invalid_cardinality", f"Unknown relationship cardinality {relationship.relationship!r}.", "database.relationships")

    paths = {}
    path_shapes = {}
    scheme = authentication_scheme(document.security)
    for index, api in enumerate(document.apis):
        path = f"apis[{index}]"
        if set(api.entity_ids) - entities.keys():
            blocker("api_resource_reference", f"{api.api_id} references an unknown data entity.", path)
        owner = components.get(api.owner_component_id)
        if owner is None:
            blocker("api_owner_missing", f"{api.api_id} needs a valid owning component.", path)
        elif not enforce_coverage and not set(api.related_requirement_ids) <= set(owner.related_requirement_ids):
            blocker("api_requirement_owner_mismatch", f"Trace {api.api_id} requirements to its owning component.", path)
        control = controls.get(api.authorization_control_id)
        if not structured and api.authentication_required and (not api.authorization_requirements.strip() or not control or not scheme
                or not set(api.related_requirement_ids) <= set(control.related_requirement_ids)):
            blocker("api_authorization_missing", "Protected APIs need an auth scheme and a linked authorization control that covers their requirements.", path)
        shape = ROUTE_PARAMETER.sub("{}", api.endpoint.rstrip("/") or "/")
        previous = path_shapes.setdefault(shape, api.endpoint)
        if previous != api.endpoint:
            blocker("ambiguous_api_path", f"{api.endpoint} conflicts with path template {previous}.", path)
        try:
            if api.method.upper() in HTTP_METHODS:
                operation = api_operation(api)
                if api.authentication_required and scheme:
                    operation["security"] = [{"applicationAuth": []}]
                if not api.authentication_required and structured:
                    operation["security"] = []
                paths.setdefault(api.endpoint, {})[api.method.lower()] = operation
        except ValueError as exc:
            blocker("invalid_api_contract", str(exc), path)
    if not (contract_issues and any(api.authentication_required for api in document.apis)) and not any(
        item.path and item.path.startswith("apis") and item.code not in {"api_design_evidence_missing", "api_requirement_unmapped"}
        for item in result.errors
    ):
        try:
            result.api_contract = validated_api_contract(paths, authentication_scheme=scheme)
        except ValueError as exc:
            blocker("invalid_openapi_document", str(exc), "apis")

    mapped = set()
    for item in services.values():
        mapped.update(item.component_ids)
        references(item.component_ids, "components", item.id)
        references(item.dependencies, "runtime_services", item.id)
        if item.id in item.dependencies or not item.environments or not item.network_boundary.strip():
            blocker("runtime_service_incomplete", f"{item.id} needs an environment and network boundary.", "runtime_services")
        if item.critical and not (item.health_check.strip() and item.failure_behavior.strip()):
            blocker("critical_service_unhealthy", f"Specify a health check and failure behavior for {item.id}.", "runtime_services")
        if not all(re.fullmatch(r"[A-Z_][A-Z0-9_]*", name) for name in item.environment_variables + item.secret_references):
            blocker("invalid_config_reference", f"Use names only for {item.id} environment variables and secret references.", "runtime_services")
    for identifier in components.keys() - mapped:
        blocker("runtime_mapping_missing", f"Map {identifier} to a runtime service.", "runtime_services")
    if entities and not any(item.kind == "database" and item.storage.strip() for item in services.values()):
        blocker("persistent_storage_missing", "Declare the database service and its storage requirements.", "runtime_services")
    check_dependency_cycles("runtime_services")
    for item in document.operational_controls:
        references(item.service_ids, "runtime_services", item.id)
        if not (item.description.strip() and item.responsibility.strip() and item.service_ids):
            blocker("operational_control_incomplete", f"{item.id} needs a procedure, owner role and service.", "operational_controls")
    for service in services.values():
        expected = {"logging", "health", "error_monitoring", "maintenance", "incident_response"}
        if service.kind == "database":
            expected |= {"backup", "recovery"}
        covered = {item.kind for item in document.operational_controls if service.id in item.service_ids}
        if service.critical and expected - covered:
            blocker("operational_coverage_missing", f"{service.id} needs controls for {', '.join(sorted(expected - covered))}.", "operational_controls")
        if service.critical and "metrics" not in covered:
            warning("metrics_unspecified", f"Describe metrics for {service.id}.", "operational_controls")

    coverage = result.traceability
    uncovered = set()
    for code, requirement in requirements.items():
        if enforce_coverage and code in scope["optional_frontend"]:
            continue
        kind = requirement.get("requirement_kind")
        category = requirement.get("category")
        links = coverage[code]
        if not enforce_coverage and not links.get("components") and (requirement.get("priority") != "low" or kind == "FR"):
            uncovered.add(code)
        if kind == "API" and not (links.get("apis") or links.get("integrations")):
            blocker("api_requirement_unmapped", f"Map {code} to an API or external integration.", "apis", [code])
        if kind == "DATA" and not links.get("entities"):
            blocker("data_requirement_unmapped", f"Map {code} to a data entity.", "database.entities", [code])
        security_topic = re.search(r"\b(authenticat\w*|authoriz\w*|encrypt\w*|audit|access control|privacy)\b",
                                   requirement.get("description") or "", re.I)
        if (category == "security" or (kind == "NFR" and security_topic)) and not links.get("security_controls"):
            blocker("security_requirement_unmapped", f"Map {code} to a security control.", "security_controls", [code])
        if category == "infrastructure" and not links.get("runtime_services"):
            blocker("deployment_requirement_unmapped", f"Map {code} to a runtime service.", "runtime_services", [code])
        operational_topic = re.search(r"\b(logging|metrics|monitoring|observability|backups?|disaster recovery|incident response)\b",
                                      requirement.get("description") or "", re.I)
        if kind == "NFR" and operational_topic and not links.get("operational_controls"):
            blocker("operational_requirement_unmapped", f"Map {code} to an operational control.", "operational_controls", [code])
    if uncovered:
        blocker("component_coverage_missing", "Map major requirements to implementing components.", "system.components", sorted(uncovered))
    for item in document.decisions:
        if not item.rationale.strip() or not item.alternatives_considered or not item.consequences:
            warning("adr_tradeoffs_unspecified", f"Complete the rationale, alternatives and consequences for {item.decision_id}.", "decisions")
    result.uncovered_requirement_ids = sorted(uncovered | set(result.uncovered_requirement_ids))
    for item in list(result.warnings):
        if item.code in {"database_selection_conflict", "component_technology_conflict"}:
            result.warnings.remove(item)
            result.errors.append(item.model_copy(update={"severity": "BLOCKER"}))
    constraints = [re.sub(r"^(?:do not use |must not use |no |avoid |exclude )", "", value, flags=re.I).strip().casefold()
                   for value in source.get("technology_constraints", [])]
    restricted = {name for name in project_classifier.TECHNOLOGIES if name.casefold() in constraints}
    offline = any(OFFLINE.search(value) for value in source.get("deployment_constraints", []))
    if offline:
        restricted.update(CLOUD_ONLY)
        if CLOUD_DEPLOYMENT.search(document.deployment.topology):
            blocker("offline_deployment_conflict", "The proposed topology conflicts with the approved offline deployment constraint.", "deployment")
    actual_technology = [document.database.selection, *(item.external_system for item in document.integrations),
                         *(technology for item in components.values() for technology in item.technology_choices),
                         *(item.name for item in services.values())]
    for name in sorted(restricted):
        if any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", value, re.I) for value in actual_technology):
            blocker("restricted_technology", f"The selected design uses {name}, which conflicts with an approved constraint.", "technology")
    result.ready_for_review = not result.errors
    return result
