# Database migrations

Alembic is the schema migration tool. Set up the Python 3.12 backend environment in the [local startup instructions](../README.md#local-startup) before using these commands. Configuration reads the existing backend `.env`, with process environment variables taking precedence. Credentials stay outside `alembic.ini`.

For a completely new database, the migration chain starts at `0000_projects_baseline`, which creates the core `projects` table if it is absent. Then `0001_project_intelligence` and later revisions add ORBIT's remaining schema. Set `DB_NAME` to the new database in the process environment before running `alembic upgrade head`; do not create application tables manually. The baseline downgrade intentionally preserves the core table and its records.

```powershell
cd backend
& .\.venv\Scripts\python.exe -m alembic current
& .\.venv\Scripts\python.exe -m alembic heads
& .\.venv\Scripts\python.exe -m alembic upgrade head
```

Revision `0001_project_intelligence` is safe to apply to an existing installation: it preserves `projects`, its records, and any existing requirements table; it creates missing persistence tables and adds the optional requirement update timestamp when absent. Back up the database before schema changes.

Revision 0002 added the provenance column. Revision 0003 checks each legacy requirement against its project's saved analysis history. It restores user_text or llm_explicit only when matching title and description entries agree; otherwise it sets unknown. The new database default is also unknown. Existing rows are preserved.

Revision 0004 adds stable project-scoped requirement codes, requirement kinds, acceptance-criteria JSON, and reviewer confirmation notes. It backfills codes from existing requirement row IDs and infers a conservative kind from the old category. It also adds analysis-version links and an approval timestamp. The complete project specification and correction history remain in the existing `analysis_result` JSON field; no separate specification table is introduced.

Revision 0005 stores implementation plans and allocation records relationally and keeps their legacy JSON snapshots intact. Its upgrade safely backfills existing JSON plans and widens Alembic's `version_num` column before advancing to the longer revision ID. Downgrade refuses to remove populated relational plan tables; it drops only empty new tables.

The compatibility migrations' downgrades intentionally retain tables, data, and recovered provenance. For the allocation migration, populated rows also prevent downgrade. To roll back application code, leave the schema in place. If a full schema rollback is needed, first back up/export data and remove only tables confirmed to have been created by these migrations.

For a new revision, use `alembic revision -m "describe change"`, implement both directions, then run `alembic upgrade head`. No automatic baseline is stamped: the first migration inspects actual table names and does not recreate existing project data.

Revision `0010_durable_background_jobs` adds persisted project-analysis jobs and the singleton claim-serialization row. Revision `0011_merge_agent_and_job_heads` joins that branch with the existing MCP/agent revision so `alembic upgrade head` has one unambiguous target. Job rollback refuses to drop populated job data.


## Shared AI policy

Revision `0014_ai_configuration` follows `0013_workforce_lifecycle` and creates one global AI policy table. The singleton primary key has auto-increment disabled so MySQL can enforce `id = 1`. A second check constraint restricts modes to local, gemini, and hybrid. The row stores policy, revision, administrator attribution and update time. Credentials remain in backend environment configuration. No existing records or migration files are rewritten.

During this implementation the revision was applied only to verified `orbit_test_db`. A SQLite migration test verifies preservation of pre-existing records and both check constraints. MySQL schema inspection verifies the primary key and constraints. Deployment requires applying the forward migration in the normal deployment process. See [AI provider architecture](../documentation/AI_PROVIDER_ARCHITECTURE.md).

## Intelligent project intake

Revision `0015_project_intake` adds two nullable columns to `projects`. The
unique intake submission key prevents a retried create request from inserting
another project. The intake revision supports optimistic concurrency. Existing
projects retain null values and continue through the legacy workflow. Intake
snapshots use the existing project decision ledger and audit events.

Apply the revision through the normal Alembic deployment process before running
code that uses the new project columns. The downgrade refuses to remove the
columns once an intake project exists. To roll back application code in that
case, keep the schema and retained history.

## Test database isolation

Run backend tests from `backend` with `python -m pytest`. The test bootstrap
selects a separate in-memory SQLite database for each test process. An explicit
database configuration must pass the same isolation guard used by the API,
worker, and Alembic. The guard verifies the connected database before allowing
test work.

For opt-in MySQL concurrency tests, use a disposable, migrated local schema
with an allowed test name. Set `ORBIT_ENVIRONMENT=test` and set `DB_NAME`,
`ORBIT_TEST_DATABASE`, and `ORBIT_MYSQL_CONCURRENCY_DB` to the same schema.
The test process holds a MySQL advisory lock for the duration of the suite.
Dedicated browser launchers create a fresh schema and verify the connected
schema through the isolated API before performing mutations. The launchers
retain test schemas for inspection.

On 24 November 2026, a regression run wrote 33 test audit events to the shared
schema. The specification fixtures selected SQLite through a FastAPI override,
while the outer audit middleware opened its own session using the application
configuration from `.env`. The route and audit transactions now use the
same database binding. The historical audit records were preserved. As a
second layer of protection, give CI a dedicated MySQL account with privileges
limited to its test schemas.

## Architecture jobs

Architecture Studio queues generation using the existing background job tables.
Start a worker with `python -m app.worker` under the same database and provider
configuration as the API. A failed or cancelled generation can resume from
validated sections while its source specification, approved decisions, and
architecture version remain current. Checkpoints stay in job storage. A draft
is published atomically with a successful job, and the existing review and
approval gates still apply.
