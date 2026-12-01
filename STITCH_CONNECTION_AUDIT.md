# Stitch dashboard connection audit

The 27 Stitch HTML screens all load the shared API adapter. That establishes a network connection; it does not make every displayed value or control live. The earlier claim that all 27 dashboards were connected was too broad.

## Verified now

- Every screen loaded against the local FastAPI service through Vite for two different projects, one with mostly empty records and one with populated records.
- After removing a nonexistent `/intelligence/graph` request, the browser audit recorded zero API errors and zero page errors across both 27-screen runs. Each screen displays its actual backend sources in the **Live Backend Data** strip. The template content below that strip is explicitly identified as design examples.
- The AI Agents headline now uses actual execution statuses for its active count and success rate; unavailable latency is shown as N/A. The command center labels its topology as illustrative because no graph endpoint exists.
- The existing adapter updates selected areas such as portfolio project names, intake fields, requirements, clarifications, decisions, jobs, MCP servers, and observability rows. Some are partial bindings; for example, the portfolio template has five cards while the backend has more projects.
- Controls without a backend handler now report that they are design previews instead of claiming that an operation ran.

## Still incomplete

- Many dashboard graphics, counts, rows, and status badges remain static Stitch examples. For example, architecture and delivery diagrams still contain template figures that are not API measurements.
- Many template controls have no matching backend operation or are not wired yet. A successful source fetch does not make a button functional.
- The backend has no `/projects/{id}/intelligence/graph` route, so the command center's illustrated graph cannot be treated as a live backend graph.
- The original HTML loads Tailwind from a public CDN. Restricted or offline browsers may not render its intended styling.

## Reproduce

With FastAPI and Vite running, execute `node e2e/audit-stitch-live.mjs` from `frontend/`. Set `ORBIT_AUDIT_URL` for a different Vite address and `ORBIT_AUDIT_PROJECT` for a specific project ID. The script checks each screen's API requests, page errors, and visible live-source chips, then writes a count-only JSON report in `frontend/e2e/artifacts/`.
