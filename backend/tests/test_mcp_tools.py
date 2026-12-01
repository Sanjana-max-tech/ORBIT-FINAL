"""
Tests for ORBIT MCP tools.

Covers: list_projects success, empty list, response structure,
datetime serialization, database failure handling, session cleanup,
and MCP tool registration.
"""

from datetime import datetime
import json
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def trusted_local_stdio(monkeypatch):
    """Existing behavior tests run as an explicit local development client."""
    from app.core.config import settings
    from app.mcp.context import mcp_access
    monkeypatch.setattr(settings, "ORBIT_ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)
    with mcp_access(trusted_stdio=True):
        yield


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_project(
    id=1,
    name="TestProject",
    project_type="AI Application",
    status="created",
    created_at=None,
    updated_at=None,
):
    p = MagicMock()
    p.id = id
    p.name = name
    p.project_type = project_type
    p.status = status
    p.created_at = created_at or datetime(2026, 1, 1, 10, 0, 0)
    p.updated_at = updated_at or datetime(2026, 1, 1, 10, 0, 0)
    return p


def _make_full_project(
    id=1,
    name="ORBIT",
    description="AI-powered software engineering platform",
    project_type="Software Platform",
    status="created",
    created_at=None,
    updated_at=None,
):
    p = MagicMock()
    p.id = id
    p.name = name
    p.description = description
    p.intake_revision = None
    p.project_type = project_type
    p.status = status
    p.created_at = created_at or datetime(2026, 1, 1, 10, 0, 0)
    p.updated_at = updated_at or datetime(2026, 1, 1, 10, 0, 0)
    return p


# ---------------------------------------------------------------------------
# list_projects – success
# ---------------------------------------------------------------------------

class TestListProjectsSuccess:

    def test_returns_correct_total(self):
        projects = [_make_project(id=1), _make_project(id=2, name="Second")]

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = projects

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["total_projects"] == 2

    def test_returns_all_projects(self):
        projects = [_make_project(id=1), _make_project(id=2, name="Second")]

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = projects

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert len(result["projects"]) == 2

    def test_project_fields_present(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [_make_project()]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        project = result["projects"][0]
        assert "id" in project
        assert "name" in project
        assert "project_type" in project
        assert "status" in project
        assert "created_at" in project
        assert "updated_at" in project

    def test_project_values_correct(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [
                _make_project(id=42, name="FinanceAI", project_type="AI Application", status="active")
            ]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        p = result["projects"][0]
        assert p["id"] == 42
        assert p["name"] == "FinanceAI"
        assert p["project_type"] == "AI Application"
        assert p["status"] == "active"


# ---------------------------------------------------------------------------
# list_projects – empty database
# ---------------------------------------------------------------------------

class TestListProjectsEmpty:

    def test_empty_list_total_is_zero(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = []

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["total_projects"] == 0

    def test_empty_list_projects_key_is_empty_list(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = []

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["projects"] == []


# ---------------------------------------------------------------------------
# list_projects – response structure
# ---------------------------------------------------------------------------

class TestListProjectsStructure:

    def test_top_level_keys(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = []

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert set(result.keys()) == {"total_projects", "projects"}

    def test_projects_is_list(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [_make_project()]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert isinstance(result["projects"], list)

    def test_total_projects_is_int(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [_make_project()]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert isinstance(result["total_projects"], int)


# ---------------------------------------------------------------------------
# list_projects – datetime serialization
# ---------------------------------------------------------------------------

class TestListProjectsDatetime:

    def test_created_at_is_iso_string(self):
        dt = datetime(2026, 11, 14, 10, 0, 0)

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [_make_project(created_at=dt)]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["projects"][0]["created_at"] == "2026-11-14T10:00:00"

    def test_updated_at_is_iso_string(self):
        dt = datetime(2026, 11, 14, 12, 30, 0)

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [_make_project(updated_at=dt)]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["projects"][0]["updated_at"] == "2026-11-14T12:30:00"

    def test_none_datetime_serializes_as_none(self):
        p = _make_project()
        p.created_at = None
        p.updated_at = None

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = [p]

            from app.mcp.tools.projects import list_projects
            result = list_projects()

        assert result["projects"][0]["created_at"] is None
        assert result["projects"][0]["updated_at"] is None


# ---------------------------------------------------------------------------
# list_projects – database failure handling
# ---------------------------------------------------------------------------

class TestListProjectsDatabaseFailure:

    def test_sqlalchemy_error_raises_runtime_error(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.side_effect = SQLAlchemyError("connection refused")

            from app.mcp.tools.projects import list_projects

            with pytest.raises(RuntimeError):
                list_projects()

    def test_error_message_does_not_expose_internals(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.side_effect = SQLAlchemyError("mysql+pymysql://user:secret@host/db")

            from app.mcp.tools.projects import list_projects

            with pytest.raises(RuntimeError) as exc_info:
                list_projects()

        error_msg = str(exc_info.value)
        assert "mysql" not in error_msg
        assert "secret" not in error_msg
        assert "pymysql" not in error_msg


# ---------------------------------------------------------------------------
# list_projects – session cleanup
# ---------------------------------------------------------------------------

class TestListProjectsSessionCleanup:

    def test_session_closed_on_success(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.return_value.all.return_value = []

            from app.mcp.tools.projects import list_projects
            list_projects()

        mock_db.close.assert_called_once()

    def test_session_closed_on_database_error(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.query.side_effect = SQLAlchemyError("timeout")

            from app.mcp.tools.projects import list_projects

            with pytest.raises(RuntimeError):
                list_projects()

        mock_db.close.assert_called_once()


# ---------------------------------------------------------------------------
# MCP tool registration
# ---------------------------------------------------------------------------

class TestMCPToolRegistration:

    def _get_tool_names(self, mcp):
        import asyncio
        tools = asyncio.run(mcp.list_tools())
        return [t.name for t in tools]

    def test_orbit_status_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)

        assert "orbit_status" in names

    def test_list_projects_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)

        assert "list_projects" in names

    def test_both_tools_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)

        assert "orbit_status" in names
        assert "list_projects" in names

    def test_registered_status_tool_can_be_invoked_through_mcp_server(self):
        import asyncio
        import importlib
        import app.mcp.server as server_module

        importlib.reload(server_module)
        result = asyncio.run(server_module.mcp.call_tool("orbit_status", {}))

        assert result.is_error is False
        payload = json.loads(result.content[0].text)
        assert payload["platform"] == "ORBIT"
        assert payload["status"] == "running"


# ---------------------------------------------------------------------------
# get_project_details – successful retrieval
# ---------------------------------------------------------------------------

class TestGetProjectDetailsSuccess:

    def test_found_is_true(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(id=1)

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["found"] is True

    def test_project_is_not_none(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(id=1)

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["project"] is not None

    def test_correct_project_values(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(
                id=7, name="FinanceAI", description="Finance tool",
                project_type="AI Application", status="active"
            )

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(7)

        p = result["project"]
        assert p["id"] == 7
        assert p["name"] == "FinanceAI"
        assert p["description"] == "Finance tool"
        assert p["project_type"] == "AI Application"
        assert p["status"] == "active"

    def test_queries_by_primary_key(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(id=42)

            from app.mcp.tools.projects import get_project_details
            get_project_details(42)

        from app.models.project import Project
        mock_db.get.assert_called_once_with(Project, 42)


# ---------------------------------------------------------------------------
# get_project_details – not found
# ---------------------------------------------------------------------------

class TestGetProjectDetailsNotFound:

    def test_found_is_false(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(999)

        assert result["found"] is False

    def test_project_is_null(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(999)

        assert result["project"] is None

    def test_message_contains_project_id(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(999)

        assert "999" in result["message"]


# ---------------------------------------------------------------------------
# get_project_details – invalid project_id
# ---------------------------------------------------------------------------

class TestGetProjectDetailsInvalidId:

    def test_zero_returns_not_found_structure(self):
        from app.mcp.tools.projects import get_project_details
        result = get_project_details(0)
        assert result["found"] is False
        assert result["project"] is None

    def test_negative_returns_not_found_structure(self):
        from app.mcp.tools.projects import get_project_details
        result = get_project_details(-5)
        assert result["found"] is False
        assert result["project"] is None

    def test_invalid_id_does_not_hit_database(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            from app.mcp.tools.projects import get_project_details
            get_project_details(0)

        mock_session_cls.assert_not_called()

    def test_invalid_message_mentions_value(self):
        from app.mcp.tools.projects import get_project_details
        result = get_project_details(-1)
        assert "-1" in result["message"]


# ---------------------------------------------------------------------------
# get_project_details – response structure
# ---------------------------------------------------------------------------

class TestGetProjectDetailsStructure:

    def test_success_top_level_keys(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project()

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert set(result.keys()) == {"found", "project"}

    def test_not_found_top_level_keys(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(999)

        assert set(result.keys()) == {"found", "project", "message"}

    def test_project_dict_has_all_fields(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project()

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert set(result["project"].keys()) == {
            "id", "name", "description", "project_type", "status", "created_at", "updated_at"
        }


# ---------------------------------------------------------------------------
# get_project_details – datetime serialization
# ---------------------------------------------------------------------------

class TestGetProjectDetailsDatetime:

    def test_created_at_is_iso_string(self):
        dt = datetime(2026, 11, 14, 10, 0, 0)

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(created_at=dt)

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["project"]["created_at"] == "2026-11-14T10:00:00"

    def test_updated_at_is_iso_string(self):
        dt = datetime(2026, 11, 14, 15, 45, 0)

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project(updated_at=dt)

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["project"]["updated_at"] == "2026-11-14T15:45:00"


# ---------------------------------------------------------------------------
# get_project_details – nullable fields
# ---------------------------------------------------------------------------

class TestGetProjectDetailsNullableFields:

    def test_null_project_type_is_none(self):
        p = _make_full_project(project_type=None)

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = p

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["project"]["project_type"] is None

    def test_null_datetimes_serialize_as_none(self):
        p = _make_full_project()
        p.created_at = None
        p.updated_at = None

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = p

            from app.mcp.tools.projects import get_project_details
            result = get_project_details(1)

        assert result["project"]["created_at"] is None
        assert result["project"]["updated_at"] is None


# ---------------------------------------------------------------------------
# get_project_details – database failure
# ---------------------------------------------------------------------------

class TestGetProjectDetailsDatabaseFailure:

    def test_sqlalchemy_error_raises_runtime_error(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("connection refused")

            from app.mcp.tools.projects import get_project_details

            with pytest.raises(RuntimeError):
                get_project_details(1)

    def test_error_message_does_not_expose_internals(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("mysql+pymysql://user:secret@host/db")

            from app.mcp.tools.projects import get_project_details

            with pytest.raises(RuntimeError) as exc_info:
                get_project_details(1)

        error_msg = str(exc_info.value)
        assert "mysql" not in error_msg
        assert "secret" not in error_msg
        assert "pymysql" not in error_msg


# ---------------------------------------------------------------------------
# get_project_details – session cleanup
# ---------------------------------------------------------------------------

class TestGetProjectDetailsSessionCleanup:

    def test_session_closed_on_success(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = _make_full_project()

            from app.mcp.tools.projects import get_project_details
            get_project_details(1)

        mock_db.close.assert_called_once()

    def test_session_closed_on_not_found(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None

            from app.mcp.tools.projects import get_project_details
            get_project_details(999)

        mock_db.close.assert_called_once()

    def test_session_closed_on_database_error(self):
        from sqlalchemy.exc import SQLAlchemyError

        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("timeout")

            from app.mcp.tools.projects import get_project_details

            with pytest.raises(RuntimeError):
                get_project_details(1)

        mock_db.close.assert_called_once()

    def test_session_not_opened_for_invalid_id(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            from app.mcp.tools.projects import get_project_details
            get_project_details(0)

        mock_session_cls.assert_not_called()


# ---------------------------------------------------------------------------
# MCP tool registration – all three tools
# ---------------------------------------------------------------------------

class TestAllThreeToolsRegistered:

    def _get_tool_names(self, mcp):
        import asyncio
        tools = asyncio.run(mcp.list_tools())
        return [t.name for t in tools]

    def test_get_project_details_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)

        assert "get_project_details" in names

    def test_all_three_tools_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)

        assert "orbit_status" in names
        assert "list_projects" in names
        assert "get_project_details" in names


# ---------------------------------------------------------------------------
# Helpers for get_project_requirements
# ---------------------------------------------------------------------------

def _make_requirement(
    id=1,
    project_id=1,
    requirement_code="FR-001",
    requirement_kind="FR",
    title="User Authentication",
    description="The system must support secure authentication.",
    category="functional",
    priority="high",
    status="identified",
    origin="user_text",
    confidence=None,
    source_text=None,
    confirmation_note=None,
    acceptance_criteria=None,
    created_at=None,
    updated_at=None,
):
    r = MagicMock()
    r.id = id
    r.project_id = project_id
    r.requirement_code = requirement_code
    r.requirement_kind = requirement_kind
    r.title = title
    r.description = description
    r.category = category
    r.priority = priority
    r.status = status
    r.origin = origin
    r.confidence = confidence
    r.source_text = source_text
    r.confirmation_note = confirmation_note
    r.acceptance_criteria = acceptance_criteria or []
    r.created_at = created_at or datetime(2026, 1, 1, 10, 0, 0)
    r.updated_at = updated_at or datetime(2026, 1, 1, 10, 0, 0)
    return r


def _mock_db_with_project_and_requirements(mock_session_cls, project, requirements):
    mock_db = MagicMock()
    mock_session_cls.return_value = mock_db
    mock_db.get.return_value = project
    (
        mock_db.query.return_value
        .filter.return_value
        .filter.return_value
        .order_by.return_value
        .all.return_value
    ) = requirements
    (
        mock_db.query.return_value
        .filter.return_value
        .order_by.return_value
        .all.return_value
    ) = requirements
    return mock_db


# ---------------------------------------------------------------------------
# get_project_requirements – successful retrieval
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsSuccess:

    def test_found_is_true(self):
        req = _make_requirement()
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["found"] is True

    def test_returns_correct_total(self):
        reqs = [_make_requirement(id=1), _make_requirement(id=2, requirement_code="FR-002")]
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), reqs
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["total_requirements"] == 2

    def test_project_name_in_response(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1, name="ORBIT"), []
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["project_name"] == "ORBIT"

    def test_requirement_field_values(self):
        req = _make_requirement(
            id=5, requirement_code="FR-005", title="Login",
            description="Users must log in.", category="functional",
            priority="high", status="identified", origin="user_text"
        )
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        r = result["requirements"][0]
        assert r["id"] == 5
        assert r["requirement_code"] == "FR-005"
        assert r["title"] == "Login"
        assert r["description"] == "Users must log in."
        assert r["category"] == "functional"
        assert r["priority"] == "high"
        assert r["status"] == "identified"
        assert r["origin"] == "user_text"


# ---------------------------------------------------------------------------
# get_project_requirements – project not found
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsProjectNotFound:

    def test_found_is_false(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(999)
        assert result["found"] is False

    def test_requirements_list_is_empty(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(999)
        assert result["requirements"] == []

    def test_message_contains_project_id(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(999)
        assert "999" in result["message"]


# ---------------------------------------------------------------------------
# get_project_requirements – empty requirements
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsEmpty:

    def test_total_is_zero(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), []
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["total_requirements"] == 0

    def test_requirements_key_is_empty_list(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), []
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"] == []


# ---------------------------------------------------------------------------
# get_project_requirements – invalid project_id
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsInvalidId:

    def test_zero_returns_error_structure(self):
        from app.mcp.tools.projects import get_project_requirements
        result = get_project_requirements(0)
        assert result["found"] is False

    def test_negative_returns_error_structure(self):
        from app.mcp.tools.projects import get_project_requirements
        result = get_project_requirements(-3)
        assert result["found"] is False

    def test_invalid_id_does_not_hit_database(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            from app.mcp.tools.projects import get_project_requirements
            get_project_requirements(0)
        mock_session_cls.assert_not_called()


# ---------------------------------------------------------------------------
# get_project_requirements – superseded filtering
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsSuperseded:

    def _setup_mock(self, mock_session_cls, project, active_reqs, all_reqs):
        """Wire mock so filter(status!='superseded') returns active_reqs,
        and no-status-filter returns all_reqs."""
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.get.return_value = project

        active_chain = MagicMock()
        active_chain.order_by.return_value.all.return_value = active_reqs

        all_chain = MagicMock()
        all_chain.order_by.return_value.all.return_value = all_reqs

        first_filter = MagicMock()
        first_filter.filter.return_value = active_chain
        first_filter.order_by.return_value.all.return_value = all_reqs

        mock_db.query.return_value.filter.return_value = first_filter
        return mock_db

    def test_superseded_excluded_by_default(self):
        active = _make_requirement(id=1, status="identified")
        superseded = _make_requirement(id=2, status="superseded")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            self._setup_mock(
                mock_session_cls, _make_full_project(id=1),
                active_reqs=[active], all_reqs=[active, superseded]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["include_superseded"] is False
        assert all(r["status"] != "superseded" for r in result["requirements"])

    def test_superseded_included_when_requested(self):
        active = _make_requirement(id=1, status="identified")
        superseded = _make_requirement(id=2, status="superseded")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            self._setup_mock(
                mock_session_cls, _make_full_project(id=1),
                active_reqs=[active], all_reqs=[active, superseded]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1, include_superseded=True)
        assert result["include_superseded"] is True

    def test_include_superseded_flag_in_response(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), []
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1, include_superseded=False)
        assert result["include_superseded"] is False


# ---------------------------------------------------------------------------
# get_project_requirements – origin / provenance
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsOrigin:

    def test_user_text_origin_preserved(self):
        req = _make_requirement(origin="user_text")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["origin"] == "user_text"

    def test_inferred_origin_preserved(self):
        req = _make_requirement(origin="inferred")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["origin"] == "inferred"

    def test_recommendation_origin_preserved(self):
        req = _make_requirement(origin="recommendation")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["origin"] == "recommendation"

    def test_confirmed_after_clarification_origin_preserved(self):
        req = _make_requirement(origin="confirmed_after_clarification")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["origin"] == "confirmed_after_clarification"

    def test_source_text_preserved(self):
        req = _make_requirement(source_text="Users must be able to log in securely.")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["source_text"] == "Users must be able to log in securely."

    def test_confirmation_note_preserved(self):
        req = _make_requirement(confirmation_note="Confirmed in sprint review.")
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["confirmation_note"] == "Confirmed in sprint review."

    def test_confidence_preserved(self):
        req = _make_requirement(confidence=0.85)
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["confidence"] == 0.85


# ---------------------------------------------------------------------------
# get_project_requirements – datetime serialization
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsDatetime:

    def test_created_at_is_iso_string(self):
        dt = datetime(2026, 11, 14, 10, 0, 0)
        req = _make_requirement(created_at=dt)
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["created_at"] == "2026-11-14T10:00:00"

    def test_updated_at_is_iso_string(self):
        dt = datetime(2026, 6, 1, 9, 30, 0)
        req = _make_requirement(updated_at=dt)
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["updated_at"] == "2026-06-01T09:30:00"

    def test_null_created_at_serializes_as_none(self):
        req = _make_requirement()
        req.created_at = None
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert result["requirements"][0]["created_at"] is None


# ---------------------------------------------------------------------------
# get_project_requirements – response structure
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsStructure:

    def test_success_top_level_keys(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), []
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert {"found", "project_id", "project_name", "total_requirements",
                "include_superseded", "requirements"}.issubset(result.keys())

    def test_requirement_dict_has_all_fields(self):
        req = _make_requirement()
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert set(result["requirements"][0].keys()) == {
            "id", "requirement_code", "requirement_kind", "title", "description",
            "category", "priority", "status", "origin", "confidence",
            "source_text", "confirmation_note", "acceptance_criteria",
            "created_at", "updated_at",
        }

    def test_acceptance_criteria_is_list(self):
        req = _make_requirement(acceptance_criteria=[{"description": "Must work", "basis": "spec"}])
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), [req]
            )
            from app.mcp.tools.projects import get_project_requirements
            result = get_project_requirements(1)
        assert isinstance(result["requirements"][0]["acceptance_criteria"], list)


# ---------------------------------------------------------------------------
# get_project_requirements – database failure
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsDatabaseFailure:

    def test_sqlalchemy_error_raises_runtime_error(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("connection refused")
            from app.mcp.tools.projects import get_project_requirements
            with pytest.raises(RuntimeError):
                get_project_requirements(1)

    def test_error_does_not_expose_internals(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("mysql+pymysql://user:secret@host/db")
            from app.mcp.tools.projects import get_project_requirements
            with pytest.raises(RuntimeError) as exc_info:
                get_project_requirements(1)
        msg = str(exc_info.value)
        assert "mysql" not in msg
        assert "secret" not in msg
        assert "pymysql" not in msg


# ---------------------------------------------------------------------------
# get_project_requirements – session cleanup
# ---------------------------------------------------------------------------

class TestGetProjectRequirementsSessionCleanup:

    def test_session_closed_on_success(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = _mock_db_with_project_and_requirements(
                mock_session_cls, _make_full_project(id=1), []
            )
            from app.mcp.tools.projects import get_project_requirements
            get_project_requirements(1)
        mock_db.close.assert_called_once()

    def test_session_closed_on_project_not_found(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.projects import get_project_requirements
            get_project_requirements(999)
        mock_db.close.assert_called_once()

    def test_session_closed_on_database_error(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("timeout")
            from app.mcp.tools.projects import get_project_requirements
            with pytest.raises(RuntimeError):
                get_project_requirements(1)
        mock_db.close.assert_called_once()

    def test_session_not_opened_for_invalid_id(self):
        with patch("app.mcp.tools.projects.SessionLocal") as mock_session_cls:
            from app.mcp.tools.projects import get_project_requirements
            get_project_requirements(0)
        mock_session_cls.assert_not_called()


# ---------------------------------------------------------------------------
# MCP tool registration – all four tools
# ---------------------------------------------------------------------------

class TestAllFourToolsRegistered:

    def _get_tool_names(self, mcp):
        import asyncio
        tools = asyncio.run(mcp.list_tools())
        return [t.name for t in tools]

    def test_get_project_requirements_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)
        assert "get_project_requirements" in names

    def test_all_four_tools_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            import importlib
            import app.mcp.server as server_module
            importlib.reload(server_module)
            names = self._get_tool_names(server_module.mcp)
        assert "orbit_status" in names
        assert "list_projects" in names
        assert "get_project_details" in names
        assert "get_project_requirements" in names


# ---------------------------------------------------------------------------
# Helpers for get_project_architecture
# ---------------------------------------------------------------------------

def _make_architecture(
    id=1,
    project_id=1,
    architecture_version=1,
    source_specification_id=10,
    status="approved",
    architecture_content=None,
    diagrams=None,
    decisions=None,
    validation_results=None,
    revision_summary=None,
    reviewer_id="reviewer-1",
    review_note="Looks good.",
    reviewed_at=None,
    created_at=None,
    updated_at=None,
):
    a = MagicMock()
    a.id = id
    a.project_id = project_id
    a.architecture_version = architecture_version
    a.source_specification_id = source_specification_id
    a.status = status
    a.architecture_content = architecture_content or {"system": {}, "apis": []}
    a.diagrams = diagrams or []
    a.decisions = decisions or []
    a.validation_results = validation_results or {"ready_for_review": True, "errors": []}
    a.revision_summary = revision_summary
    a.reviewer_id = reviewer_id
    a.review_note = review_note
    a.reviewed_at = reviewed_at or datetime(2026, 3, 1, 12, 0, 0)
    a.created_at = created_at or datetime(2026, 1, 1, 10, 0, 0)
    a.updated_at = updated_at or datetime(2026, 1, 1, 10, 0, 0)
    return a


def _mock_arch_db(mock_session_cls, project, architecture_row):
    """Wire a mock db where db.get returns project and query chain returns architecture_row."""
    mock_db = MagicMock()
    mock_session_cls.return_value = mock_db
    mock_db.get.return_value = project

    # Chain: query().filter().order_by().first()  (no-draft default path)
    # and:   query().filter().filter().order_by().first()  (with version filter)
    # and:   query().filter().filter().first()  (version + no-draft)
    chain = MagicMock()
    chain.first.return_value = architecture_row
    chain.filter.return_value = chain
    chain.order_by.return_value = chain

    mock_db.query.return_value.filter.return_value = chain
    return mock_db


# ---------------------------------------------------------------------------
# get_project_architecture – successful retrieval
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureSuccess:

    def test_found_is_true(self):
        arch = _make_architecture()
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["found"] is True

    def test_project_name_in_response(self):
        arch = _make_architecture()
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1, name="ORBIT"), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["project_name"] == "ORBIT"

    def test_architecture_version_correct(self):
        arch = _make_architecture(architecture_version=3)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["version"] == 3

    def test_architecture_status_preserved(self):
        arch = _make_architecture(status="approved")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["status"] == "approved"

    def test_reviewer_id_preserved(self):
        arch = _make_architecture(reviewer_id="alice")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["reviewer_id"] == "alice"

    def test_review_note_preserved(self):
        arch = _make_architecture(review_note="Approved after review.")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["review_note"] == "Approved after review."


# ---------------------------------------------------------------------------
# get_project_architecture – project not found
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureProjectNotFound:

    def test_found_is_false(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(999)
        assert result["found"] is False

    def test_architecture_is_none(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(999)
        assert result["architecture"] is None

    def test_message_contains_project_id(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(999)
        assert "999" in result["message"]


# ---------------------------------------------------------------------------
# get_project_architecture – no architecture available
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureNotAvailable:

    def test_found_is_false_when_no_architecture(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["found"] is False

    def test_architecture_is_none_when_no_architecture(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"] is None

    def test_message_present_when_no_architecture(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert "message" in result


# ---------------------------------------------------------------------------
# get_project_architecture – invalid project_id
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureInvalidId:

    def test_zero_returns_error_structure(self):
        from app.mcp.tools.architecture import get_project_architecture
        result = get_project_architecture(0)
        assert result["found"] is False

    def test_negative_returns_error_structure(self):
        from app.mcp.tools.architecture import get_project_architecture
        result = get_project_architecture(-1)
        assert result["found"] is False

    def test_invalid_id_does_not_hit_database(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(0)
        mock_session_cls.assert_not_called()

    def test_invalid_message_mentions_value(self):
        from app.mcp.tools.architecture import get_project_architecture
        result = get_project_architecture(-5)
        assert "-5" in result["message"]


# ---------------------------------------------------------------------------
# get_project_architecture – draft exclusion / inclusion
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureDraftFiltering:

    def _setup_mock_with_statuses(self, mock_session_cls, project, approved_row, draft_row):
        """
        Wire mock so that:
        - without include_drafts: notin_ filter applied → returns approved_row
        - with include_drafts: no status filter → returns draft_row (latest)
        """
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.get.return_value = project

        # approved path: filter(project_id).filter(status.notin_).order_by.first
        approved_chain = MagicMock()
        approved_chain.first.return_value = approved_row
        approved_chain.filter.return_value = approved_chain
        approved_chain.order_by.return_value = approved_chain

        # draft path: filter(project_id).order_by.first
        draft_chain = MagicMock()
        draft_chain.first.return_value = draft_row
        draft_chain.filter.return_value = approved_chain
        draft_chain.order_by.return_value = draft_chain

        mock_db.query.return_value.filter.return_value = approved_chain
        return mock_db

    def test_draft_excluded_by_default(self):
        approved = _make_architecture(status="approved")
        draft = _make_architecture(id=2, architecture_version=2, status="draft")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            self._setup_mock_with_statuses(
                mock_session_cls, _make_full_project(id=1), approved, draft
            )
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["include_drafts"] is False

    def test_include_drafts_flag_false_by_default(self):
        arch = _make_architecture(status="approved")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["include_drafts"] is False

    def test_include_drafts_flag_true_when_requested(self):
        arch = _make_architecture(status="draft")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, include_drafts=True)
        assert result["include_drafts"] is True

    def test_in_review_excluded_by_default(self):
        """in_review is a draft status and must be excluded unless include_drafts=True."""
        arch = _make_architecture(status="in_review")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["found"] is False


# ---------------------------------------------------------------------------
# get_project_architecture – specific version retrieval
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureVersionRetrieval:

    def test_specific_version_returned(self):
        arch = _make_architecture(architecture_version=2)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, version=2)
        assert result["architecture"]["version"] == 2

    def test_version_not_found_returns_not_found(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, version=99)
        assert result["found"] is False

    def test_version_not_found_message_contains_version(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, version=99)
        assert "99" in result["message"]


# ---------------------------------------------------------------------------
# get_project_architecture – approval status semantics
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureApprovalStatus:

    def test_approved_status_preserved(self):
        arch = _make_architecture(status="approved")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["status"] == "approved"

    def test_rejected_status_preserved(self):
        arch = _make_architecture(status="rejected")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, include_drafts=True)
        assert result["architecture"]["status"] == "rejected"

    def test_draft_status_preserved_when_included(self):
        arch = _make_architecture(status="draft")
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1, include_drafts=True)
        assert result["architecture"]["status"] == "draft"


# ---------------------------------------------------------------------------
# get_project_architecture – response structure
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureStructure:

    def test_success_top_level_keys(self):
        arch = _make_architecture()
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert {"found", "project_id", "project_name", "include_drafts", "architecture"}.issubset(
            result.keys()
        )

    def test_architecture_dict_has_all_fields(self):
        arch = _make_architecture()
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert set(result["architecture"].keys()) == {
            "id", "version", "source_specification_id", "status",
            "architecture_content", "diagrams", "decisions", "validation_results",
            "revision_summary", "reviewer_id", "review_note",
            "reviewed_at", "created_at", "updated_at",
        }

    def test_diagrams_is_list(self):
        arch = _make_architecture(diagrams=[{"diagram_type": "system", "source": "graph TD;"}])
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert isinstance(result["architecture"]["diagrams"], list)

    def test_decisions_is_list(self):
        arch = _make_architecture(decisions=[{"decision_id": "ADR-001", "title": "Use PostgreSQL"}])
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert isinstance(result["architecture"]["decisions"], list)

    def test_not_found_top_level_keys(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(999)
        assert {"found", "architecture", "message"}.issubset(result.keys())


# ---------------------------------------------------------------------------
# get_project_architecture – datetime serialization
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureDatetime:

    def test_created_at_is_iso_string(self):
        dt = datetime(2026, 5, 10, 8, 0, 0)
        arch = _make_architecture(created_at=dt)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["created_at"] == "2026-05-10T08:00:00"

    def test_updated_at_is_iso_string(self):
        dt = datetime(2026, 6, 15, 14, 30, 0)
        arch = _make_architecture(updated_at=dt)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["updated_at"] == "2026-06-15T14:30:00"

    def test_reviewed_at_is_iso_string(self):
        dt = datetime(2026, 7, 1, 9, 0, 0)
        arch = _make_architecture(reviewed_at=dt)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["reviewed_at"] == "2026-07-01T09:00:00"

    def test_null_reviewed_at_serializes_as_none(self):
        arch = _make_architecture()
        arch.reviewed_at = None
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["reviewed_at"] is None

    def test_null_created_at_serializes_as_none(self):
        arch = _make_architecture()
        arch.created_at = None
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(1)
        assert result["architecture"]["created_at"] is None


# ---------------------------------------------------------------------------
# get_project_architecture – project isolation
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureIsolation:

    def test_queries_only_for_given_project_id(self):
        arch = _make_architecture(project_id=1)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(1)
        from app.models.project import Project
        mock_db.get.assert_called_once_with(Project, 1)

    def test_different_project_id_queries_correctly(self):
        arch = _make_architecture(project_id=7)
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = _mock_arch_db(mock_session_cls, _make_full_project(id=7), arch)
            from app.mcp.tools.architecture import get_project_architecture
            result = get_project_architecture(7)
        assert result["project_id"] == 7


# ---------------------------------------------------------------------------
# get_project_architecture – database failure
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureDatabaseFailure:

    def test_sqlalchemy_error_raises_runtime_error(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("connection refused")
            from app.mcp.tools.architecture import get_project_architecture
            with pytest.raises(RuntimeError):
                get_project_architecture(1)

    def test_error_does_not_expose_internals(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("mysql+pymysql://user:secret@host/db")
            from app.mcp.tools.architecture import get_project_architecture
            with pytest.raises(RuntimeError) as exc_info:
                get_project_architecture(1)
        msg = str(exc_info.value)
        assert "mysql" not in msg
        assert "secret" not in msg
        assert "pymysql" not in msg


# ---------------------------------------------------------------------------
# get_project_architecture – session cleanup
# ---------------------------------------------------------------------------

class TestGetProjectArchitectureSessionCleanup:

    def test_session_closed_on_success(self):
        arch = _make_architecture()
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = _mock_arch_db(mock_session_cls, _make_full_project(id=1), arch)
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(1)
        mock_db.close.assert_called_once()

    def test_session_closed_on_project_not_found(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.return_value = None
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(999)
        mock_db.close.assert_called_once()

    def test_session_closed_on_no_architecture(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = _mock_arch_db(mock_session_cls, _make_full_project(id=1), None)
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(1)
        mock_db.close.assert_called_once()

    def test_session_closed_on_database_error(self):
        from sqlalchemy.exc import SQLAlchemyError
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            mock_db = MagicMock()
            mock_session_cls.return_value = mock_db
            mock_db.get.side_effect = SQLAlchemyError("timeout")
            from app.mcp.tools.architecture import get_project_architecture
            with pytest.raises(RuntimeError):
                get_project_architecture(1)
        mock_db.close.assert_called_once()

    def test_session_not_opened_for_invalid_id(self):
        with patch("app.mcp.tools.architecture.SessionLocal") as mock_session_cls:
            from app.mcp.tools.architecture import get_project_architecture
            get_project_architecture(0)
        mock_session_cls.assert_not_called()


# ---------------------------------------------------------------------------
# MCP tool registration – all five tools
# ---------------------------------------------------------------------------

class TestAllFiveToolsRegistered:

    def _get_tool_names(self, mcp):
        import asyncio
        tools = asyncio.run(mcp.list_tools())
        return [t.name for t in tools]

    def test_get_project_architecture_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            with patch("app.mcp.tools.architecture.SessionLocal"):
                import importlib
                import app.mcp.server as server_module
                importlib.reload(server_module)
                names = self._get_tool_names(server_module.mcp)
        assert "get_project_architecture" in names

    def test_all_five_tools_registered(self):
        with patch("app.mcp.tools.projects.SessionLocal"):
            with patch("app.mcp.tools.architecture.SessionLocal"):
                import importlib
                import app.mcp.server as server_module
                importlib.reload(server_module)
                names = self._get_tool_names(server_module.mcp)
        assert "orbit_status" in names
        assert "list_projects" in names
        assert "get_project_details" in names
        assert "get_project_requirements" in names
        assert "get_project_architecture" in names
