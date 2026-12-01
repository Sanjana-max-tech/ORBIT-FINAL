# ORBIT Version 2.0

This folder is an isolated source copy of the ORBIT backend and frontend. The current project remains separate.

## Contents

- `backend/` contains the backend source, migrations, scripts, tests, and requirements.
- `frontend/` serves the Stitch ORBIT app and its prototype gallery from `public/orbit-dashboards/`.
- `frontend/public/orbit-dashboards/index.html` is the prototype gallery.

The backend copy excludes live `.env` files, virtual environments, browser binaries, logs, and build caches. Configure `backend/.env` from `backend/.env.example` before starting the API. Install frontend dependencies from `frontend/package-lock.json` before starting Vite.

## Frontend integration

The Stitch command center is the sole app at `/`. Its screens call the ORBIT API through a shared adapter, and the Vite development server proxies requests under `/api/v1` to `ORBIT_API_TARGET` (default `http://127.0.0.1:8000`). All stage links stay within the Stitch screen set. Workforce and Resource Allocation open the supplied Implementation Planning screen because the ZIP does not include dedicated screens for them. The prototype gallery checks `/api/v1/health/`, carries the selected project into each screen, and links to source-pack screens.

The 27 source-pack screens use a shared `public/orbit-dashboards/orbit-api.js` adapter. It loads screen data from existing backend routes, carries the selected project between screens, and connects supported primary actions while preserving the supplied layout and styles. The ZIP in Downloads remains untouched; the matching in-workspace source-pack files contain only an added script include. Prototype controls without a matching backend operation remain reference-only.

The data strip on each screen shows which backend sources actually loaded and makes their responses inspectable. Other Stitch graphics and metrics can still be design examples; read [STITCH_CONNECTION_AUDIT.md](STITCH_CONNECTION_AUDIT.md) before treating a displayed figure as a live backend value.

`public/orbit-dashboards/orbit-ui.js` adds lifecycle-grouped navigation, a collapsible sidebar, Copilot and project inspectors, searchable and sortable live tables, guided empty states, notification details, and a `Ctrl/Cmd+K` command palette. The operations inspector refreshes jobs, agent executions, and workforce summaries every 15 seconds while open. Its CPU, memory, and event-latency message is intentional: those metrics are not available from the current API. These additions live in shared JavaScript and CSS, so the supplied screen layouts remain in place.

## Local startup

The Stitch adapter sends API requests to `/api/v1`. During development, Vite forwards those same-origin requests to the FastAPI backend, so the browser does not need CORS configuration.

1. Start MySQL and ensure the schema configured in `backend/.env` exists. This workspace's local config points to `orbit_db_copy_20261127`, cloned from the original `orbit_db`; a fresh setup based on `.env.example` defaults to `orbit`.
2. In a PowerShell terminal, install and start the API:

   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   # Edit .env with the MySQL connection values for your machine.
   python -m alembic upgrade head
   python -m uvicorn app.main:app --reload --port 8000
   ```

3. In a second PowerShell terminal, configure and start the frontend:

   ```powershell
   cd frontend
   npm ci
   Copy-Item .env.example .env.local
   npm run dev
   ```

4. Open `http://localhost:5173` for the Stitch command center. The Vite proxy sends API calls to `http://127.0.0.1:8000` by default. Change `ORBIT_API_TARGET` in `frontend/.env.local` when the backend uses another address or port.

For a backend that requires API-key authentication, set its key in `frontend/.env.local` as `ORBIT_DEV_API_KEY`. Vite injects this server-side on proxied API requests; do not use a `VITE_` prefix for the key.
