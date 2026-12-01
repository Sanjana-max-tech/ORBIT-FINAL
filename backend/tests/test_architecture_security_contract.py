"""Authorization consistency and typed evidence for generated designs."""
import pytest

from app.intelligence.architecture_artifacts import diagrams_for
from app.intelligence.architecture_readiness import architecture_scope, assess_design
from app.schemas.architecture import APIArchitecture, AccessPermission, OwnershipRule
from test_architecture_stage4 import unit_design


REQUIREMENTS = {
    "FR-001": {"description": "Record a leave request.", "requirement_kind": "FR"},
    "NFR-002": {"description": "Authorize students to access their own leave records.", "category": "security"},
}
ROLES = [{"name": "Student", "permissions": ["manage own leave"]}]
SOURCE = {"requirement_sources": {code: {} for code in REQUIREMENTS}, "risk_ids": [], "confirmed_dependencies": {}}


@pytest.fixture
def design():
    document = unit_design()
    document.contract_version = 1
    document.security.role_permissions = ["Student: submit, read and amend owned leave requests."]
    document.security.permissions = [AccessPermission(
        id="PERM-LEAVE", name="Manage leave", role="Student", action="manage own leave",
        description="Allow students to manage records within their approved ownership.",
        related_requirement_ids=["NFR-002"],
    )]
    control = document.security_controls[0]
    control.related_requirement_ids = ["NFR-002"]
    control.permission_ids = ["PERM-LEAVE"]
    control.entity_ids = ["ENT-LEAVE"]
    control.enforcement_component_ids = ["COMP-LEAVE"]
    control.ownership_rules = [OwnershipRule(entity_id="ENT-LEAVE", owner_attribute="owner_id",
                                            subject="authenticated_principal", rule="Match the owner to the session identity.")]
    return document


def check(document):
    document.diagrams = diagrams_for(document)
    scope = architecture_scope(REQUIREMENTS, {"user_roles": ROLES})
    return assess_design(document, SOURCE, REQUIREMENTS, managed=True, scope=scope, approved_roles=ROLES)


def test_public_and_protected_operations_export_only_their_actual_security(design):
    design.apis.append(APIArchitecture(api_id="PUBLIC-STATUS", owner_component_id="COMP-LEAVE",
                                       method="GET", endpoint="/status", purpose="Report service status.",
                                       authentication_required=False, response_schema={"type": "object"},
                                       error_responses={"503": "Service not available"}))
    checked = check(design)
    assert checked.ready_for_review, checked.errors
    assert checked.api_contract["components"]["securitySchemes"]["applicationAuth"]["in"] == "cookie"
    paths = checked.api_contract["paths"]
    assert paths["/status"]["get"]["security"] == []
    assert paths["/leave"]["post"]["security"] == [{"applicationAuth": []}]
    assert design.security_controls[0].related_requirement_ids == ["NFR-002"]


def test_ownership_rule_applies_to_owned_resources_without_claiming_shared_lookups(design):
    shared = design.database.entities[0].model_copy(update={"entity_id": "ENT-SHARED", "name": "Shared lookup"})
    design.database.entities.append(shared)
    design.modules[0].data_ownership.append("ENT-SHARED")
    design.apis[0].entity_ids.append("ENT-SHARED")
    design.apis[0].owned_entity_ids = ["ENT-LEAVE"]
    design.security_controls[0].entity_ids.append("ENT-SHARED")
    checked = check(design)
    assert checked.ready_for_review, checked.errors
    assert checked.api_contract


@pytest.mark.parametrize(("fault", "code"), [
    ("missing_binding", "security_contract_binding_missing"),
    ("missing_policy", "security_contract_policy_missing"),
    ("unknown_permission", "security_contract_permission_reference"),
    ("missing_ownership", "security_contract_ownership_missing"),
    ("invalid_owner_attribute", "security_contract_ownership_rule"),
    ("unknown_resource", "api_resource_reference"),
    ("unknown_enforcement", "security_contract_enforcement"),
    ("unapproved_role", "security_contract_permission_role"),
    ("unapproved_grant", "security_contract_permission_action"),
    ("conflicting_scheme", "security_contract_authentication_conflict"),
    ("public_conflict", "security_contract_public_conflict"),
    ("malformed_schema", "invalid_api_contract"),
])
def test_invalid_contract_blocks_openapi_and_review(design, fault, code):
    api = design.apis[0]
    control = design.security_controls[0]
    permission = design.security.permissions[0]
    if fault == "missing_binding":
        api.authorization_control_id = None
    elif fault == "missing_policy":
        api.authorization_requirements = ""
    elif fault == "unknown_permission":
        control.permission_ids = ["unregistered"]
    elif fault == "missing_ownership":
        control.ownership_rules = []
    elif fault == "invalid_owner_attribute":
        control.ownership_rules[0].owner_attribute = "missing_owner"
    elif fault == "unknown_resource":
        api.entity_ids = ["Missing"]
    elif fault == "unknown_enforcement":
        control.enforcement_component_ids = ["Unreachable"]
    elif fault == "unapproved_role":
        permission.role = "Invented"
    elif fault == "unapproved_grant":
        permission.action = "impersonate another user"
    elif fault == "conflicting_scheme":
        api.authentication_scheme = "bearer"
    elif fault == "public_conflict":
        api.authentication_required = False
    else:
        api.response_schema = {"type": "arbitrary"}
    checked = check(design)
    assert code in {issue.code for issue in checked.errors}, checked.errors
    assert checked.api_contract is None
    assert not checked.ready_for_review


def test_structured_evidence_requires_more_than_requirement_ids(design):
    from app.intelligence.architecture_readiness import architecture_gaps
    from app.schemas.architecture import OperationalControl

    requirements = {
        "NFR-001": {"description": "Follow REST API principles."},
        "NFR-010": {"description": "Use pytest unit and integration tests to verify API reliability."},
    }
    design.apis[0].related_requirement_ids = ["NFR-001"]
    design.operational_controls.append(OperationalControl(
        id="OPS-TEST", name="Testing", kind="testing", service_ids=["RUN-APP"], responsibility="Maintainers",
        description="Use pytest unit tests and integration tests.", related_requirement_ids=["NFR-010"],
    ))
    gaps, _ = architecture_gaps(design, requirements, architecture_scope(requirements, {}))
    assert {(i.code, i.requirement_ids[0]) for i in gaps if i.requirement_ids} >= {
        ("api_design_evidence_missing", "NFR-001"), ("testing_design_evidence_missing", "NFR-010"),
    }
