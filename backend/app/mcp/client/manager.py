"""Safe external MCP client manager with ephemeral credentials and execution audit records."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import Any, AsyncIterator, Protocol, cast as type_cast

import httpx

from fastapi import HTTPException
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.orm import Session

from app.core.authorization import has_permission, require_permission
from app.mcp.client.git_policy import (
    is_canonical_git_server,
    is_git_mcp_candidate,
    prepare_git_tool_arguments,
)
from app.mcp.client.playwright_policy import (
    is_canonical_playwright_server,
    is_playwright_mcp_candidate,
    prepare_playwright_tool_arguments,
)
from app.models.mcp_server import MCPServerRegistration
from app.models.mcp_tool_execution import MCPToolExecution
from app.services.workspace import workspace_path


# ============================================================
# CREDENTIAL MANAGEMENT
# ============================================================

class CredentialProvider(Protocol):
    """Resolves credentials for an individual MCP connection."""

    async def resolve(self, reference: str) -> str | None:
        ...


@dataclass
class RuntimeCredentialProvider:
    """
    In-memory credential resolver.

    Credentials are not persisted in database records or audit logs.
    """

    values: dict[str, str]

    async def resolve(self, reference: str) -> str | None:
        return self.values.get(reference)


# ============================================================
# AUDIT HELPERS
# ============================================================

def _safe_summary(value: Any) -> dict:
    """
    Generate a limited audit summary without storing full payloads
    or values associated with sensitive field names.
    """

    if isinstance(value, dict):

        summary = {}

        sensitive_fields = (
            "secret",
            "token",
            "password",
            "authorization",
            "key",
        )

        for key, item in list(value.items())[:30]:

            key_string = str(key)

            if any(
                field in key_string.casefold()
                for field in sensitive_fields
            ):
                summary[key_string] = "[redacted]"
            else:
                summary[key_string] = type(item).__name__

        return summary

    return {"type": type(value).__name__}


def _serialize_content(item: Any) -> dict:
    """
    Serialize MCP tool results.

    Normalize JSON-formatted text while preserving ordinary text.
    """

    value = item.model_dump(mode="json")

    if (
        value.get("type") == "text"
        and isinstance(value.get("text"), str)
    ):

        try:

            parsed = json.loads(value["text"])

            value["text"] = json.dumps(
                parsed,
                ensure_ascii=False,
                separators=(",", ":"),
            )

        except (TypeError, ValueError):
            pass

    return value


# ============================================================
# EXTERNAL MCP MANAGER
# ============================================================

class ExternalMCPManager:

    def __init__(
        self,
        *,
        timeout_seconds: float = 20.0,
        credential_provider: CredentialProvider | None = None,
    ):

        self.timeout_seconds = timeout_seconds
        self.credential_provider = credential_provider

    # --------------------------------------------------------
    # CREDENTIAL RESOLUTION
    # --------------------------------------------------------

    async def _credential(
        self,
        server: MCPServerRegistration,
        supplied: str | None,
    ) -> str | None:

        if supplied is not None:
            return supplied

        if (
            server.credential_reference is not None
            and self.credential_provider is not None
        ):

            return await self.credential_provider.resolve(
                str(server.credential_reference)
            )

        return None

    # --------------------------------------------------------
    # MCP SESSION MANAGEMENT
    # --------------------------------------------------------

    @asynccontextmanager
    async def _session(
        self,
        server: MCPServerRegistration,
        credential: str | None = None,
    ) -> AsyncIterator[ClientSession]:

        if server.enabled is False:
            raise HTTPException(
                status_code=409,
                detail="MCP server is disabled",
            )

        credential = await self._credential(
            server,
            credential,
        )

        # ====================================================
        # STDIO TRANSPORT
        # ====================================================

        if str(server.transport) == "stdio":

            process_env = None
            server_arguments = list(server.arguments) if isinstance(server.arguments, list) else []
            profile_context = nullcontext()
            if is_git_mcp_candidate(server):
                process_env = {
                    **os.environ,
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_OPTIONAL_LOCKS": "0",
                }
            elif is_playwright_mcp_candidate(server):
                browser_cache = (
                    Path(__file__).resolve().parents[3]
                    / "mcp-tools"
                    / "playwright"
                    / "browsers"
                )
                process_env = {"PLAYWRIGHT_BROWSERS_PATH": str(browser_cache)}
                project_workspace = workspace_path(server.project_id)
                artifact_directory = project_workspace / ".playwright-artifacts"
                if artifact_directory.is_symlink():
                    raise HTTPException(422, "Playwright artifact directory cannot be a symbolic link")
                artifact_directory.mkdir(parents=True, exist_ok=True)
                profile_parent = artifact_directory / ".sessions"
                if profile_parent.is_symlink():
                    raise HTTPException(422, "Playwright session directory cannot be a symbolic link")
                profile_parent.mkdir(parents=True, exist_ok=True)
                if project_workspace.resolve() not in profile_parent.resolve().parents:
                    raise HTTPException(422, "Playwright session directory must remain in the project workspace")
                profile_context = tempfile.TemporaryDirectory(
                    prefix="browser-session-",
                    dir=str(profile_parent.resolve()),
                )

            with profile_context as profile_dir:
                if profile_dir is not None and process_env is not None:
                    # Keep Playwright's temporary state within this project
                    # session and remove it when the STDIO process exits.
                    process_env["LOCALAPPDATA"] = profile_dir
                    process_env["TEMP"] = profile_dir
                    process_env["TMP"] = profile_dir
                parameters = StdioServerParameters(
                    command=str(server.command),
                    args=server_arguments,
                    env=process_env,
                )

                async with stdio_client(parameters) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        yield session

            return

        # ====================================================
        # STREAMABLE HTTP TRANSPORT
        # ====================================================

        if str(server.transport) == "streamable_http":

            headers = (
                {"Authorization": f"Bearer {credential}"}
                if credential
                else {}
            )

            async with httpx.AsyncClient(
                headers=headers,
                follow_redirects=False,
            ) as client:

                async with streamable_http_client(
                    str(server.endpoint),
                ) as (read, write, *_):

                    async with ClientSession(
                        read,
                        write,
                    ) as session:

                        await session.initialize()

                        yield session

            return

        raise HTTPException(
            status_code=422,
            detail="Unsupported MCP transport",
        )

    # --------------------------------------------------------
    # MCP HEALTH CHECK
    # --------------------------------------------------------

    async def health_check(
        self,
        db: Session,
        principal: dict,
        project_id: int,
        server: MCPServerRegistration,
        *,
        credential: str | None = None,
    ) -> dict:

        require_permission(
            principal,
            project_id,
            "read",
        )

        if server.project_id != project_id:
            raise HTTPException(
                status_code=404,
                detail="MCP server not found",
            )

        if is_git_mcp_candidate(server) and not is_canonical_git_server(server, project_id):
            raise HTTPException(403, "Git MCP registration does not match the approved project configuration")
        if is_playwright_mcp_candidate(server) and not is_canonical_playwright_server(server, project_id):
            raise HTTPException(403, "Playwright MCP registration does not match the approved project configuration")

        try:

            async with asyncio.timeout(
                self.timeout_seconds
            ):

                async with self._session(
                    server,
                    credential,
                ) as session:

                    tools = await session.list_tools()

            return {
                "status": "healthy",
                "tool_count": len(tools.tools),
            }

        except TimeoutError as exc:

            raise HTTPException(
                status_code=504,
                detail="External MCP connection timed out",
            ) from exc

        except HTTPException:
            raise

        except Exception as exc:

            raise HTTPException(
                status_code=503,
                detail="External MCP connection is unavailable",
            ) from exc

    # --------------------------------------------------------
    # MCP TOOL DISCOVERY
    # --------------------------------------------------------

    async def discover_tools(
        self,
        db: Session,
        principal: dict,
        project_id: int,
        server: MCPServerRegistration,
        *,
        credential: str | None = None,
    ) -> list[dict]:

        require_permission(
            principal,
            project_id,
            "read",
        )

        if server.project_id != project_id:
            raise HTTPException(
                status_code=404,
                detail="MCP server not found",
            )

        if is_git_mcp_candidate(server) and not is_canonical_git_server(server, project_id):
            raise HTTPException(403, "Git MCP registration does not match the approved project configuration")
        if is_playwright_mcp_candidate(server) and not is_canonical_playwright_server(server, project_id):
            raise HTTPException(403, "Playwright MCP registration does not match the approved project configuration")

        try:

            async with asyncio.timeout(
                self.timeout_seconds
            ):

                async with self._session(
                    server,
                    credential,
                ) as session:

                    result = await session.list_tools()

        except TimeoutError as exc:

            raise HTTPException(
                status_code=504,
                detail="External MCP connection timed out",
            ) from exc

        except HTTPException:
            raise

        except Exception as exc:

            raise HTTPException(
                status_code=503,
                detail="External MCP connection is unavailable",
            ) from exc

        return [
            {
                "name": item.name,
                "description": item.description or "",
                "input_schema": item.input_schema,
            }
            for item in result.tools
        ]

    # --------------------------------------------------------
    # MCP TOOL EXECUTION
    # --------------------------------------------------------

    async def invoke_tool(
        self,
        db: Session,
        principal: dict,
        project_id: int,
        server: MCPServerRegistration,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        credential: str | None = None,
    ) -> dict:

        if is_playwright_mcp_candidate(server):
            results = await self.invoke_tool_sequence(
                db,
                principal,
                project_id,
                server,
                [{"tool_name": tool_name, "arguments": arguments}],
                credential=credential,
            )
            return results[0]["result"]

        git_server = is_git_mcp_candidate(server)
        if git_server and server.project_id != project_id:
            raise HTTPException(
                status_code=404,
                detail="MCP server not found",
            )

        if git_server:
            denial, safe_arguments = None, None
            try:
                denial, safe_arguments = prepare_git_tool_arguments(
                    server, project_id, tool_name, arguments
                )
            except HTTPException as exc:
                denial = str(exc.detail)
            if denial is None and not has_permission(principal, project_id, "read"):
                denial = "The API key lacks permission for this Git MCP operation"
            if denial:
                audit = MCPToolExecution(
                    project_id=project_id,
                    server_id=server.id,
                    tool_name=tool_name,
                    actor_id=(
                        str(principal.get("actor_id") or "")[:160] or None
                        if isinstance(principal, dict)
                        else None
                    ),
                    status="denied",
                    input_summary=_safe_summary(arguments),
                    result_summary={},
                    error_message=denial[:500],
                )
                db.add(audit)
                db.commit()
                raise HTTPException(403, denial)
            arguments = safe_arguments or {}
        else:
            require_permission(principal, project_id, "write")
            if server.project_id != project_id:
                raise HTTPException(
                    status_code=404,
                    detail="MCP server not found",
                )

        # Create execution audit record

        audit = MCPToolExecution(
            project_id=project_id,
            server_id=server.id,
            tool_name=tool_name,
            actor_id=(
                str(principal.get("actor_id") or "")[:160]
                or None
            ),
            status="running",
            input_summary=_safe_summary(arguments),
            result_summary={},
        )

        db.add(audit)
        db.commit()

        try:

            async with asyncio.timeout(
                self.timeout_seconds
            ):

                async with self._session(
                    server,
                    credential,
                ) as session:

                    result = await session.call_tool(
                        tool_name,
                        arguments,
                    )

            is_error = bool(result.is_error)

            payload = {
                "is_error": is_error,
                "content": [
                    _serialize_content(item)
                    for item in result.content
                ],
            }

            audit.status = (
                "error"
                if is_error
                else "success"
            )

            audit.result_summary = _safe_summary(
                payload
            )

            db.commit()

            return payload

        except TimeoutError as exc:

            audit.status = "timeout"

            audit.error_message = (
                "External MCP tool invocation timed out"
            )

            db.commit()

            raise HTTPException(
                status_code=504,
                detail="External MCP tool invocation timed out",
            ) from exc

        except HTTPException as exc:

            audit.status = "error"
            audit.error_message = "MCP invocation rejected"
            db.commit()

            raise

        except Exception as exc:

            audit.status = "error"

            # Avoid storing raw exception text that may contain
            # credentials, request data, or other sensitive details.
            audit.error_message = (
                "External MCP tool invocation failed"
            )

            db.commit()

            raise HTTPException(
                status_code=502,
                detail="External MCP tool invocation failed",
            ) from exc

    async def invoke_tool_sequence(
        self,
        db: Session,
        principal: dict,
        project_id: int,
        server: MCPServerRegistration,
        actions: list[dict[str, Any]],
        *,
        credential: str | None = None,
        timeout_seconds: float | None = None,
    ) -> list[dict[str, Any]]:
        """Run a bounded Playwright action sequence in one auditable MCP session.

        Playwright page state is process-local. Keeping the existing STDIO
        session open for the sequence allows navigation, interaction, and
        verification without adding a second manager or persistent browser
        session shared between projects.
        """
        if server.project_id != project_id:
            raise HTTPException(status_code=404, detail="MCP server not found")
        if not is_playwright_mcp_candidate(server):
            raise HTTPException(status_code=422, detail="Tool sequences are limited to ORBIT's Playwright profile")
        if not isinstance(actions, list) or not actions or len(actions) > 40:
            raise HTTPException(status_code=422, detail="A Playwright sequence must contain between 1 and 40 actions")

        try:
            require_permission(principal, project_id, "write")
        except HTTPException as exc:
            if exc.status_code in {401, 403}:
                self._write_playwright_audit(
                    db, principal, project_id, server, "authorization_denied", "denied",
                    {}, "The API principal lacks project write permission",
                )
            raise

        normalized: list[tuple[str, dict[str, Any]]] = []
        for action in actions:
            if not isinstance(action, dict):
                raise HTTPException(422, detail="Each Playwright action must be an object")
            tool_name = action.get("tool_name")
            arguments = action.get("arguments", {})
            if not isinstance(tool_name, str) or not isinstance(arguments, dict):
                raise HTTPException(422, detail="Each Playwright action needs a tool name and object arguments")
            denial, safe_arguments = prepare_playwright_tool_arguments(
                server, project_id, tool_name, arguments,
            )
            if denial:
                self._write_playwright_audit(
                    db, principal, project_id, server, tool_name, "denied",
                    arguments, denial,
                )
                raise HTTPException(status_code=403, detail=denial)
            normalized.append((tool_name, safe_arguments or {}))

        audit_rows = []
        for tool_name, arguments in normalized:
            row = MCPToolExecution(
                project_id=project_id,
                server_id=server.id,
                tool_name=tool_name,
                actor_id=str(principal.get("actor_id") or "")[:160] or None,
                status="running",
                input_summary=_safe_summary(arguments),
                result_summary={},
            )
            db.add(row)
            db.commit()
            audit_rows.append(row)

        timeout = min(max(timeout_seconds or self.timeout_seconds, 0.05), 120.0)
        results: list[dict[str, Any]] = []
        active_index = 0
        try:
            async with asyncio.timeout(timeout):
                async with self._session(server, credential) as session:
                    for active_index, (tool_name, arguments) in enumerate(normalized):
                        result = await session.call_tool(tool_name, arguments)
                        payload = {
                            "is_error": bool(result.is_error),
                            "content": [_serialize_content(item) for item in result.content],
                        }
                        audit = audit_rows[active_index]
                        audit.status = "error" if result.is_error else "success"
                        audit.result_summary = _safe_summary(payload)
                        db.commit()
                        results.append({
                            "tool_name": tool_name,
                            "audit_id": audit.id,
                            "result": payload,
                        })
                        if result.is_error:
                            for pending in audit_rows[active_index + 1:]:
                                if pending.status == "running":
                                    pending.status = "cancelled"
                                    pending.error_message = "Not run because a preceding Playwright action failed"
                            db.commit()
                            break
        except TimeoutError as exc:
            self._finish_playwright_audit(db, audit_rows, active_index, "timeout", "Playwright MCP action sequence timed out")
            for row in audit_rows[active_index + 1:]:
                if row.status == "running":
                    row.status = "cancelled"
                    row.error_message = "Not run because the sequence timed out"
            db.commit()
            raise HTTPException(504, "Playwright MCP action sequence timed out") from exc
        except HTTPException:
            self._finish_playwright_audit(db, audit_rows, active_index, "error", "Playwright MCP invocation was rejected")
            for row in audit_rows[active_index + 1:]:
                if row.status == "running":
                    row.status = "cancelled"
                    row.error_message = "Not run because the sequence was rejected"
            db.commit()
            raise
        except Exception as exc:
            self._finish_playwright_audit(db, audit_rows, active_index, "error", "Playwright MCP action sequence failed")
            for row in audit_rows[active_index + 1:]:
                if row.status == "running":
                    row.status = "cancelled"
                    row.error_message = "Not run because the sequence failed"
            db.commit()
            raise HTTPException(502, "Playwright MCP action sequence failed") from exc
        return results

    @staticmethod
    def _write_playwright_audit(db, principal, project_id, server, tool_name, status, arguments, error):
        row = MCPToolExecution(
            project_id=project_id,
            server_id=server.id,
            tool_name=str(tool_name)[:255],
            actor_id=str(principal.get("actor_id") or "")[:160] or None,
            status=status,
            input_summary=_safe_summary(arguments),
            result_summary={},
            error_message=str(error)[:500],
        )
        db.add(row)
        db.commit()
        return row

    @staticmethod
    def _finish_playwright_audit(db, rows, index, status, message):
        if rows:
            row = rows[min(index, len(rows) - 1)]
            if row.status == "running":
                row.status = status
                row.error_message = message
                db.commit()

    def record_playwright_test_result(
        self,
        db: Session,
        principal: dict,
        project_id: int,
        server: MCPServerRegistration,
        *,
        test_case: str,
        status: str,
        expected: str,
        actual: str,
        artifact_path: str | None = None,
    ) -> MCPToolExecution:
        """Persist a bounded browser assertion and a project-local artifact reference."""
        if server.project_id != project_id:
            raise HTTPException(status_code=404, detail="MCP server not found")
        if not is_canonical_playwright_server(server, project_id):
            raise HTTPException(403, "Playwright MCP registration does not match the approved project configuration")
        require_permission(principal, project_id, "write")
        if status not in {"success", "error"}:
            raise HTTPException(422, "Playwright test result status must be success or error")
        if not test_case.strip() or len(test_case) > 160 or len(expected) > 500 or len(actual) > 500:
            raise HTTPException(422, "Playwright test result text exceeds allowed bounds")
        relative_artifact = None
        if artifact_path is not None:
            workspace = workspace_path(project_id).resolve()
            supplied = Path(artifact_path)
            if supplied.is_absolute() or any(part in {"..", "."} for part in supplied.parts):
                raise HTTPException(422, "Playwright artifact path must be project-relative")
            try:
                artifact = (workspace / supplied).resolve(strict=True)
            except (OSError, RuntimeError):
                raise HTTPException(422, "Playwright artifact is unavailable") from None
            if workspace not in artifact.parents or not artifact.is_file():
                raise HTTPException(422, "Playwright artifact must be a file inside this project's workspace")
            relative_artifact = artifact.relative_to(workspace).as_posix()
        row = MCPToolExecution(
            project_id=project_id,
            server_id=server.id,
            tool_name="browser_test_result",
            actor_id=str(principal.get("actor_id") or "")[:160] or None,
            status=status,
            input_summary={"test_case": test_case, "expected": expected},
            result_summary={"actual": actual, "artifact_path": relative_artifact},
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


# ============================================================
# SINGLETON MCP MANAGER
# ============================================================

external_mcp_manager = ExternalMCPManager()
