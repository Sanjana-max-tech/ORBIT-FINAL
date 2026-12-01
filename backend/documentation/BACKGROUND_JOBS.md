# ORBIT background jobs

Project analysis can run through the durable database job API. Apply the new Alembic revision, start the API, then start a separate worker process from `backend`:

```powershell
alembic upgrade head
python -m app.worker
```

The worker polls MySQL for queued work. The database stores the job payload, state, attempts, worker owner, lease, timestamps, and structured result. The claim guard row serializes competing workers and enforces the global AI concurrency setting. The default is one active AI job.

## API

All paths are under `/api/v1` and follow the existing ORBIT project authorization policy. Submission and cancellation require the `analyze` permission. Listing, status, and result retrieval require `read` permission.

* `POST /projects/{project_id}/jobs` with `{"job_type":"project_analysis","input":{"context":"...","audience":"beginner"}}`
* `GET /projects/{project_id}/jobs`
* `GET /projects/{project_id}/jobs/{job_id}`
* `POST /projects/{project_id}/jobs/{job_id}/cancel`
* `GET /projects/{project_id}/jobs/{job_id}/result`

Submission returns HTTP 202 with a UUID job ID and `queued` state. Clients can poll status. Result retrieval returns the structured analysis only for `completed` jobs. Job input is an allow-listed object; credential-like values are rejected. Project descriptions and saved clarification context are loaded from project records by the existing analysis workflow.

## Worker settings

The settings can be supplied as environment variables or in the existing backend `.env` file:

| Setting | Default | Purpose |
| --- | ---: | --- |
| `ORBIT_JOB_POLL_INTERVAL_SECONDS` | `1` | Idle worker polling interval |
| `ORBIT_JOB_LEASE_SECONDS` | `180` | Lease length before abandoned work is recovered |
| `ORBIT_JOB_HEARTBEAT_SECONDS` | `10` | Lease renewal and cancellation check interval |
| `ORBIT_JOB_TIMEOUT_SECONDS` | `660` | Hard maximum execution duration before failure/retry |
| `ORBIT_JOB_MAX_ATTEMPTS` | `2` | Total attempts, including the first execution |
| `ORBIT_JOB_MAX_CONCURRENT_AI` | `1` | Global active AI jobs across workers |
| `ORBIT_JOB_RETRY_BACKOFF_SECONDS` | `5` | Linear retry delay multiplier |

Job creation and lease deadlines use application-generated UTC timestamps so queued-job eligibility is independent of the MySQL server's local timezone. Existing general project timestamp columns retain their current conventions.

The worker handles SIGINT/SIGTERM by stopping new claims and finishing the current inference. An ungraceful exit leaves a lease; another worker recovers the job after expiration. Running cancellation is cooperative and is checked at each heartbeat plus immediately before project-analysis persistence.

## Delivery guarantee

This is at-least-once execution. Atomic claims prevent two workers from owning the same live lease, but a worker can crash after the existing analysis service has persisted its analysis and before the job completion transaction commits. Lease recovery can then execute that analysis again and create another analysis version. This increment does not claim exactly-once side effects. Consumers should use the job ID for future idempotency support before adding workflows with non-repeatable external side effects.
