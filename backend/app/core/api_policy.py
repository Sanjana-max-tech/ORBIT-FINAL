"""Explicit method/template policies; unregistered operations fail closed."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Policy:
    permission: str
    scope: str = "project"


POLICIES: dict[tuple[str, str], Policy] = {}


def register(method, paths, permission, scope="project"):
    for path in paths:
        POLICIES[(method, "/api/v1" + path)] = Policy(permission, scope)


register("GET", ["/projects"], "read", "collection")
register("POST", ["/projects", "/projects/intake", "/projects/intakes"], "write", "global")
register("GET", ["/projects/{project_id}/intake", "/projects/{project_id}/intake/history"], "read")
register("PUT", ["/projects/{project_id}/intake"], "write")
register("POST", [
    "/projects/{project_id}/intake/analyze", "/projects/{project_id}/intake/questions/{topic}",
    "/projects/{project_id}/intake/review", "/projects/{project_id}/intake/suggestions",
], "write")
register("POST", ["/projects/{project_id}/intake/confirm"], "approve")
register("GET", ["/projects/{project_id}/requirements/engineering"], "read")
register("PATCH", ["/requirements/{requirement_id}", "/clarifications/{clarification_id}"], "write")
register("POST", ["/requirements/{requirement_id}/merge"], "write")
register("DELETE", ["/requirements/{requirement_id}/dependencies/{dependency_id}"], "write")
register("GET", ["/projects/{project_id}/intelligence/reports",
                 "/projects/{project_id}/intelligence/reports/{version}"], "read")
register("POST", ["/projects/{project_id}/intelligence/reports/generate"], "analyze")
register("PUT", ["/projects/{project_id}/intelligence/reports/current"], "write")
register("POST", ["/projects/{project_id}/intelligence/reports/submit"], "write")
register("POST", ["/projects/{project_id}/intelligence/reports/approve",
                  "/projects/{project_id}/intelligence/reports/reject"], "approve")
register("GET", ["/models", "/governance/permissions"], "read", "authenticated")
register("GET", ["/ai/settings", "/ai/providers"], "read", "authenticated")
register("PUT", ["/ai/settings"], "manage", "global")
register("GET", ["/ai/executions/summary"], "manage", "global")
register("GET", ["/evaluations/runs", "/evaluations/runs/{run_id}"], "manage", "global")
register("POST", ["/evaluations/runs"], "manage", "global")
register("GET", ["/health"], "read", "authenticated")
register("GET", [
    "/projects/{project_id}", "/projects/{project_id}/requirements",
    "/requirements/{requirement_id}", "/projects/{project_id}/clarifications",
    "/projects/{project_id}/analyses", "/analyses/{analysis_id}",
    "/projects/{project_id}/classification", "/projects/{project_id}/specification",
    "/projects/{project_id}/specifications/latest", "/projects/{project_id}/specifications/history",
    "/projects/{project_id}/specifications/{version}", "/projects/{project_id}/questions",
    "/projects/{project_id}/allocation-plan", "/projects/{project_id}/allocation-plans",
    "/projects/{project_id}/allocation-plans/{plan_id}",
    "/projects/{project_id}/allocation-plans/{plan_id}/tasks/{task_code}",
    "/projects/{project_id}/allocation-plans/{plan_id}/tasks/{task_code}/history",
    "/projects/{project_id}/intelligence/context", "/projects/{project_id}/intelligence/agent-context",
    "/projects/{project_id}/intelligence/graph",
    "/projects/{project_id}/jobs", "/projects/{project_id}/jobs/{job_id}",
    "/projects/{project_id}/jobs/{job_id}/result",
    "/projects/{project_id}/intelligence/decisions", "/projects/{project_id}/intelligence/changes",
    "/projects/{project_id}/activity", "/projects/{project_id}/ai-executions",
    "/projects/{project_id}/logs/events",
    "/projects/{project_id}/logs/events/{source}/{event_id}",
    "/projects/{project_id}/logs/events/{source}/{event_id}/related",
    "/projects/{project_id}/logs/summary",
    "/projects/{project_id}/logs/tail",
    "/projects/{project_id}/logs/incidents",
    "/projects/{project_id}/logs/incidents/{incident_id}",
    "/projects/{project_id}/knowledge/evidence", "/projects/{project_id}/workspace/files",
    "/projects/{project_id}/workspace/file", "/projects/{project_id}/architectures",
    "/projects/{project_id}/architectures/latest", "/projects/{project_id}/architectures/planning-handoff",
    "/projects/{project_id}/architectures/generation",
    "/architectures/{architecture_id}",
    "/architectures/{architecture_id}/validation",
    "/architectures/{architecture_id}/visualizations",
    "/projects/{project_id}/agents/executions", "/projects/{project_id}/agents/executions/{execution_id}",
    "/projects/{project_id}/mcp-servers", "/projects/{project_id}/mcp-servers/{server_id}/tools",
    "/projects/{project_id}/mcp-servers/{server_id}/health",
], "read")
register("GET", ["/projects/{project_id}/logs/export"], "manage")
register("POST", ["/projects/{project_id}/logs/incidents/detect"], "analyze")
register("POST", ["/projects/{project_id}/logs/incidents/{incident_id}/acknowledge",
                  "/projects/{project_id}/logs/incidents/{incident_id}/resolve"], "write")
register("POST", [
    "/projects/{project_id}/requirements", "/projects/{project_id}/clarifications",
    "/projects/{project_id}/requirements/{requirement_code}/acceptance-criteria/generate",
    "/clarifications/{clarification_id}/answer", "/requirements/{requirement_id}/dependencies",
    "/projects/{project_id}/analyses", "/projects/{project_id}/specifications/{analysis_id}/submit",
    "/projects/{project_id}/allocation-plan", "/projects/{project_id}/workspace/file",
    "/projects/{project_id}/workspace/folder", "/architectures/{architecture_id}/revise",
    "/architectures/{architecture_id}/submit",
], "write")
register("GET", ["/projects/{project_id}/allocation-handoff"], "read")
register("PATCH", ["/projects/{project_id}/implementation-plans/{plan_id}"], "write")
register("POST", ["/projects/{project_id}/implementation-plans/{plan_id}/submit"], "write")
register("POST", ["/projects/{project_id}/implementation-plans/{plan_id}/approve",
                  "/projects/{project_id}/implementation-plans/{plan_id}/reject"], "approve")
register("POST", ["/projects/{project_id}/agents/project-planner/executions"], "analyze")
register("POST", ["/projects/{project_id}/chat"], "analyze")
register("POST", ["/projects/{project_id}/development/coding-runs"], "write")
register("GET", ["/projects/{project_id}/development/delivery"], "read")
register("POST", ["/projects/{project_id}/development/complete"], "approve")
register("POST", ["/projects/{project_id}/development/checks", "/projects/{project_id}/development/preview/start", "/projects/{project_id}/development/preview/stop"], "approve")
register("POST", ["/projects/{project_id}/architectures/drafts"], "write")
register("GET", ["/projects/{project_id}/development/coding-runs"], "read")
register("POST", ["/projects/{project_id}/development/coding-runs/{execution_id}/apply"], "approve")
register("POST", ["/projects/{project_id}/agents/executions/{execution_id}/cancel"], "write")
# MCP tool authorization is server-specific: the manager applies the Git
# read-only allowlist and requires read permission for Git, while retaining
# write permission for all other external MCP tools.
register("POST", ["/projects/{project_id}/mcp-servers/{server_id}/tools/{tool_name}"], "read")
register("POST", ["/projects/{project_id}/agents/executions/{execution_id}/approve"], "approve")
register("POST", ["/projects/{project_id}/mcp-servers"], "manage")
register("PUT", ["/projects/{project_id}/workspace/file"], "write")
register("PATCH", ["/projects/{project_id}/mcp-servers/{server_id}"], "manage")
register("DELETE", ["/projects/{project_id}/workspace/file"], "write")
register("POST", [
    "/projects/{project_id}/analyze", "/projects/{project_id}/intelligence/refresh",
    "/projects/{project_id}/jobs", "/projects/{project_id}/jobs/{job_id}/cancel",
    "/projects/{project_id}/architectures/generate",
    "/projects/{project_id}/architectures/generation",
], "analyze")
# Preserve the existing write policy on specification generation.
register("POST", ["/projects/{project_id}/specifications/generate"], "write")
register("POST", [
    "/projects/{project_id}/analyses/{analysis_id}/review",
    "/projects/{project_id}/analyses/{analysis_id}/approve",
    "/projects/{project_id}/analyses/{analysis_id}/reject",
    "/projects/{project_id}/specifications/{analysis_id}/approve",
    "/projects/{project_id}/specifications/{analysis_id}/reject",
    "/projects/{project_id}/intelligence/decisions",
    "/architectures/{architecture_id}/approve", "/architectures/{architecture_id}/reject",
], "approve")
# This endpoint executes requirement confirmation, the same as analysis review.
register("PUT", ["/projects/{project_id}/specifications/{analysis_id}"], "approve")
register("PATCH", [
    "/projects/{project_id}/intelligence/decisions/{decision_id}",
    "/projects/{project_id}/allocation-plan/tasks/{task_code}/decision",
], "approve")
register("GET", [
    "/projects/{project_id}/workforce/employees",
    "/projects/{project_id}/workforce/assignments",
    "/projects/{project_id}/workforce/assignments/history",
    "/projects/{project_id}/workforce/my-assignments",
    "/projects/{project_id}/workforce/summary",
    "/projects/{project_id}/workforce/proposals",
    "/projects/{project_id}/workforce/stage7-handoff",
    "/projects/{project_id}/workforce/settings",
    "/projects/{project_id}/workforce/tasks/{task_id}/readiness",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/history",
    "/projects/{project_id}/workforce/employees/{employee_id}/leave",
], "read")
register("POST", [
    "/projects/{project_id}/workforce/employees",
    "/projects/{project_id}/workforce/employees/{employee_id}/leave",
    "/projects/{project_id}/workforce/tasks/{task_id}/proposals",
], "write")
register("PATCH", ["/projects/{project_id}/workforce/employees/{employee_id}/leave/{leave_id}"], "write")
register("PATCH", ["/projects/{project_id}/workforce/proposals/{assignment_id}"], "write")
register("POST", ["/projects/{project_id}/workforce/employees/{employee_id}/leave/{leave_id}/cancel"], "write")
register("POST", ["/projects/{project_id}/workforce/tasks/{task_id}/recommendations"], "read")
register("POST", ["/projects/{project_id}/workforce/tasks/{task_id}/assign"], "approve")
register("POST", ["/projects/{project_id}/workforce/employees/{employee_id}/membership"], "manage")
register("DELETE", ["/projects/{project_id}/workforce/employees/{employee_id}/membership"], "manage")
register("PUT", ["/projects/{project_id}/workforce/settings"], "manage")
register("POST", [
    "/projects/{project_id}/workforce/assignments/{assignment_id}/start",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/blocker",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/resolve-blocker",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/submit",
], "write")
register("PATCH", ["/projects/{project_id}/workforce/assignments/{assignment_id}/progress"], "write")
register("POST", [
    "/projects/{project_id}/workforce/assignments/{assignment_id}/request-changes",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/approve",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/cancel",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/reassign",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/allocation-approve",
    "/projects/{project_id}/workforce/assignments/{assignment_id}/allocation-reject",
], "approve")
register("GET", [
    "/workforce/employees", "/workforce/employees/{employee_id}",
    "/workforce/employees/{employee_id}/projects",
    "/workforce/employees/{employee_id}/assignments",
], "manage", "global")
register("POST", ["/workforce/employees"], "manage", "global")
register("PATCH", ["/workforce/employees/{employee_id}"], "manage", "global")
register("PUT", ["/workforce/employees/{employee_id}/skills"], "manage", "global")
register("GET", [
    "/admin/overview",
    "/admin/projects",
    "/admin/projects/{project_id}",
    "/admin/projects/{project_id}/lifecycle-history",
    "/admin/audit",
    "/admin/principals",
    "/admin/roles-permissions",
    "/admin/workforce-summary",
    "/admin/workforce/employees/{employee_id}",
    "/admin/ai-mcp-summary",
    "/admin/agents/{agent_id}/executions",
    "/admin/configurations",
    "/admin/master-data",
    "/admin/data-quality",
], "read", "authenticated")
register("POST", [
    "/admin/projects/{project_id}/archive",
    "/admin/projects/{project_id}/restore",
    "/admin/principals",
    "/admin/principals/{actor_id}/rotate",
    "/admin/principals/{actor_id}/deactivate",
    "/admin/workforce/employees",
    "/admin/workforce/employees/{employee_id}/toggle-active",
    "/admin/workforce/employees/{employee_id}/leaves",
    "/admin/ai-providers/test-connection",
    "/admin/mcp-servers",
    "/admin/mcp-servers/{server_id}/test-connection",
    "/admin/master-data/items",
    "/admin/data-quality/findings/dismiss",
], "manage", "global")
register("PATCH", [
    "/admin/projects/{project_id}",
    "/admin/principals/{actor_id}",
    "/admin/workforce/employees/{employee_id}",
    "/admin/agents/{agent_id}",
    "/admin/mcp-servers/{server_id}",
    "/admin/configurations",
], "manage", "global")
register("PUT", [
    "/admin/ai-providers/policy",
], "manage", "global")
register("DELETE", [
    "/admin/principals/{actor_id}",
], "manage", "global")
for path in ("/", "/pui/evaluation", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"):
    for method in ("GET", "HEAD"):
        POLICIES[(method, path)] = Policy("read", "authenticated")


def normalize_path(path):
    return path.rstrip("/") or "/"


def policy_for(method: str, path: str) -> Policy | None:
    path = normalize_path(path)
    direct = POLICIES.get((method, path))
    if direct:
        return direct
    for (verb, template), policy in POLICIES.items():
        if verb == method and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", template), path):
            return policy
    return None
