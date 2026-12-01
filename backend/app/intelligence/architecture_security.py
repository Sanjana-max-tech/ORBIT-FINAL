"""Validate the permission, resource and enforcement chain in a design."""
import re

from app.schemas.architecture import ArchitectureIssue


OWNERSHIP = re.compile(
    r"\b(?:own\b|ownership|owner[- ]scoped|user[- ]specific|per[- ]user|individual user|their (?:own|tasks|records|data)\b)",
    re.I,
)


def authentication_scheme(security):
    scheme = security.api_auth_scheme
    if scheme in {"bearer", "basic"}:
        return {"type": "http", "scheme": scheme}
    if scheme == "session_cookie" and re.fullmatch(r"[A-Za-z0-9_.-]+", security.session_cookie_name or ""):
        return {"type": "apiKey", "in": "cookie", "name": security.session_cookie_name}
    return None


def has_structured_contract(document):
    return bool(document.contract_version or document.security.permissions or document.api_conventions
                or any(api.authentication_scheme for api in document.apis)
                or any(item.permission_ids or item.entity_ids or item.enforcement_component_ids or item.ownership_rules
                       for item in document.security_controls))


def validate_security_contract(document, requirements, security_ids, ownership_ids, approved_roles):
    """Return precise blockers and the controls eligible as security evidence."""
    issues = []
    permissions = {}
    valid_permissions = set()
    components = {item.component_id: item for item in document.system.components}
    entities = {item.entity_id: item for item in document.database.entities}
    roles = {item["name"].strip().casefold(): {
        grant.strip().casefold() for grant in (item.get("permissions") or []) if isinstance(grant, str) and grant.strip()
    } for item in approved_roles if isinstance(item, dict) and (item.get("name") or "").strip()}
    scheme = authentication_scheme(document.security)

    def blocker(code, path, message, codes=()):
        issues.append(ArchitectureIssue(code=f"security_contract_{code}", path=path, message=message,
                                        requirement_ids=sorted(set(codes))))

    for index, entry in enumerate(document.security.role_permissions):
        name, separator, _ = entry.partition(":")
        if roles and separator and name.strip().casefold() not in roles:
            blocker("role_assignment", f"security.role_permissions[{index}]",
                    f"Role {name.strip()!r} is outside the approved specification.")

    for index, item in enumerate(document.security.permissions):
        path = f"security.permissions[{index}]"
        valid_id = bool(item.id.strip() and item.id not in permissions)
        if not valid_id:
            blocker("permission_id", path, f"Permission {item.id!r} must have a unique identifier.")
            valid_permissions.discard(item.id)
            continue
        permissions[item.id] = item
        before = len(issues)
        role = (item.role or "").strip().casefold()
        if (role and role not in roles) or (roles and not role):
            blocker("permission_role", path, f"Permission {item.id} must reference a role from the approved specification.")
        if not item.action.strip() or (roles.get(role) and item.action.strip().casefold() not in roles[role]):
            blocker("permission_action", path, f"Permission {item.id} needs an action consistent with approved grants.")
        codes = set(item.related_requirement_ids)
        if not codes or codes - requirements.keys() or len(item.description.split()) < 3:
            blocker("permission_basis", path, f"Permission {item.id} needs a concrete rationale tied to approved requirements.")
        if len(issues) == before:
            valid_permissions.add(item.id)

    controls = {item.id: item for item in document.security_controls}
    valid_controls = set()
    ownership = {}
    for index, item in enumerate(document.security_controls):
        path = f"security_controls[{index}]"
        before = len(issues)
        if len(item.policy.split()) < 3:
            blocker("policy", path, f"Control {item.id} needs an enforceable policy.")
        enforcement = set(item.enforcement_component_ids)
        if not enforcement or enforcement - components.keys():
            blocker("enforcement", path, f"Control {item.id} needs existing enforcement components.")
        if set(item.permission_ids) - valid_permissions:
            blocker("permission_reference", path, f"Control {item.id} references an unknown or invalid permission.")
        resources = set(item.entity_ids)
        if resources - entities.keys():
            blocker("resource_reference", path, f"Control {item.id} references an unknown data entity.")
        owned = set()
        for rule in item.ownership_rules:
            entity = entities.get(rule.entity_id)
            attributes = {attr.name: attr for attr in entity.attributes} if entity else {}
            owner = attributes.get(rule.owner_attribute)
            if (rule.entity_id in owned or rule.entity_id not in resources or not owner or owner.nullable
                    or not owner.data_type.strip() or len(rule.rule.split()) < 3):
                blocker("ownership_rule", path, f"Control {item.id} needs a unique ownership rule backed by a non-null identity attribute on {rule.entity_id}.")
            else:
                owned.add(rule.entity_id)
        ownership[item.id] = owned
        if len(issues) == before:
            valid_controls.add(item.id)

    def enforcement_for(owner_id):
        reached = set()
        pending = [owner_id]
        while pending:
            identifier = pending.pop()
            if identifier in components and identifier not in reached:
                reached.add(identifier)
                pending.extend(components[identifier].dependencies)
        return reached

    bound_controls = set()
    for index, api in enumerate(document.apis):
        path = f"apis[{index}]"
        name = f"{api.api_id} ({api.method.upper()} {api.endpoint})"
        codes = set(api.related_requirement_ids)
        if not api.authentication_required:
            if (api.authorization_control_id or api.authentication_scheme or api.owned_entity_ids
                    or codes & ownership_ids or OWNERSHIP.search(api.authorization_requirements)):
                blocker("public_conflict", path, f"Public API {name} conflicts with its authentication or authorization declaration.", codes & ownership_ids)
            continue
        before = len(issues)
        if not scheme:
            blocker("authentication_missing", path, f"Protected API {name} needs a valid application authentication scheme.")
        elif api.authentication_scheme and api.authentication_scheme != document.security.api_auth_scheme:
            blocker("authentication_conflict", path, f"Protected API {name} declares a conflicting authentication scheme.")
        if not api.authorization_requirements.strip():
            blocker("policy_missing", path, f"Protected API {name} must state its required authorization behavior.")
        control = controls.get(api.authorization_control_id)
        if not control:
            blocker("binding_missing", path, f"Protected API {name} needs a reference to an existing security control.")
            continue
        if control.id not in valid_controls:
            blocker("binding_invalid", path, f"Protected API {name} references invalid control {control.id}.")
        if not control.permission_ids:
            blocker("permission_missing", path, f"Control {control.id} needs a permission for protected API {name}.")
        permission_codes = {code for identifier in control.permission_ids if identifier in valid_permissions
                            for code in permissions[identifier].related_requirement_ids}
        required_codes = codes & security_ids
        missing_codes = required_codes - (set(control.related_requirement_ids) & permission_codes)
        if missing_codes:
            blocker("requirement_scope", path, f"Control {control.id} and its permissions must cover the security requirements of {name}.",
                    missing_codes)
        resources = set(api.entity_ids)
        if resources - entities.keys() or not resources <= set(control.entity_ids):
            blocker("resource_mismatch", path, f"Control {control.id} must govern the existing data entities used by {name}.")
        if not enforcement_for(api.owner_component_id).intersection(control.enforcement_component_ids):
            blocker("enforcement_mismatch", path, f"Control {control.id} must run in {name}'s owner or a reachable dependency.")
        owned_resources = set(api.owned_entity_ids)
        if not owned_resources <= resources:
            blocker("ownership_resource", path, f"Owned entities on {name} must be part of its resource contract.")
        if owned_resources or codes & ownership_ids or OWNERSHIP.search(api.authorization_requirements):
            expected = owned_resources or resources
            if not expected or not expected <= ownership[control.id]:
                blocker("ownership_missing", path, f"Protected API {name} needs an authenticated ownership rule for each owned resource.")
        if len(issues) == before:
            bound_controls.add(control.id)

    # Controls carrying grants must be demonstrably enforced for an API. Standalone
    # controls such as encryption can supply evidence through a known component.
    evidence = {item.id for item in controls.values() if item.id in valid_controls
                and (item.id in bound_controls or not item.permission_ids and not set(item.related_requirement_ids) & security_ids)}
    return issues, evidence
