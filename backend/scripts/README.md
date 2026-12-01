# Isolated real browser and MySQL lifecycle

From `backend`, run:

```powershell
..\..\venv\Scripts\python.exe .\scripts\real_browser_mysql_lifecycle.py
```

The runner reads the MySQL host, port, username, and password from the current
process environment or `backend/.env`. It does not use that file's `DB_NAME`.
It creates a random `orbit_lifecycle_e2e_<24 hex characters>` schema, applies
Alembic migrations to that schema only, then starts a test-authenticated FastAPI
server and the real Vite frontend on free loopback ports. Browser requests pass
through the real Vite API proxy to FastAPI and MySQL. Acceptance-criteria
generation receives a deterministic response by replacing only
`OllamaClient.chat_with_metrics` in this test server; application API routes,
authorization, persistence, and approval gates remain real.

The workflow creates and confirms an intake, generates and approves an
intelligence report, generates requirements, answers two clarifications,
generates and reviews acceptance criteria, verifies stale submission and
unauthorized approval are refused, submits and approves the current
specification with an authorized reviewer, and reloads the real React page to
confirm the approved state. The runner checks the resulting MySQL rows and
Alembic version before stopping only its own services and dropping only the
random schema it created. A schema name outside the fixed test prefix, the
shared `orbit_db` name, an unexpected active connection, or an app connection
that resolves to another schema causes refusal.
