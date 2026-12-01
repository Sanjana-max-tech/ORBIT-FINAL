import { useEffect, useState } from "react";
import { orbitApi, type BackgroundJob } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, FormField, Json, StatusBadge } from "../../components/index";

type Props = { projectId: number };

export function JobsPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [showQueueModal, setShowQueueModal] = useState(false);
  const [contextInput, setContextInput] = useState("");
  const [audience, setAudience] = useState<"beginner" | "professional">("professional");
  const [selectedResult, setSelectedResult] = useState<{ id: string; data: any } | null>(null);

  const load = async () => {
    const data = await run(() => orbitApi.jobs(projectId));
    if (data) setJobs(data);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // Auto-polling for in-flight jobs
  useEffect(() => {
    const hasActive = jobs.some((j) => j.status === "queued" || j.status === "running");
    if (!hasActive) return;

    const timer = setInterval(() => {
      void orbitApi.jobs(projectId).then((data) => {
        if (data) setJobs(data);
      }).catch(() => {});
    }, 3000);

    return () => clearInterval(timer);
  }, [projectId, jobs]);

  const handleQueueJob = async (e: React.FormEvent) => {
    e.preventDefault();
    const created = await run(() =>
      orbitApi.createJob(projectId, {
        context: contextInput.trim() || undefined,
        audience,
      })
    );
    if (created) {
      setContextInput("");
      setShowQueueModal(false);
      void load();
    }
  };

  const handleCancelJob = async (jobId: string) => {
    await run(() => orbitApi.cancelJob(projectId, jobId));
    void load();
  };

  const handleViewResult = async (jobId: string) => {
    const res = await run(() => orbitApi.jobResult(projectId, jobId));
    if (res) setSelectedResult({ id: jobId, data: res });
  };

  return (
    <div className="jobs-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Durable Background Jobs</h2>
            <p className="card__subtitle">
              Asynchronous worker execution queue for long-running requirement extractions, full codebase indexing, and synthetic evaluations.
            </p>
          </div>
          <button
            type="button"
            className="btn btn--primary btn--sm"
            onClick={() => setShowQueueModal(true)}
          >
            + Queue Analysis Job
          </button>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {jobs.length === 0 ? (
        busy ? <Empty>Loading background jobs…</Empty> : <Empty>No background jobs queued for this project yet.</Empty>
      ) : (
        <div className="card">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Job ID</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Duration</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => {
                  const duration =
                    j.started_at && j.completed_at
                      ? `${Math.round(
                          (new Date(j.completed_at).getTime() - new Date(j.started_at).getTime()) / 1000
                        )}s`
                      : j.started_at
                      ? "In progress…"
                      : "Pending";

                  return (
                    <tr key={j.job_id}>
                      <td className="mono">
                        <strong>{j.job_id.slice(0, 8)}…</strong>
                      </td>
                      <td>{j.job_type.replace(/_/g, " ")}</td>
                      <td>
                        <StatusBadge status={j.status} />
                      </td>
                      <td className="text-muted text-sm">
                        {new Date(j.created_at).toLocaleTimeString()}
                      </td>
                      <td className="mono text-sm">{duration}</td>
                      <td style={{ textAlign: "right" }}>
                        {j.status === "completed" && (
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm"
                            onClick={() => handleViewResult(j.job_id)}
                          >
                            View Result
                          </button>
                        )}
                        {(j.status === "queued" || j.status === "running") && (
                          <button
                            type="button"
                            className="btn btn--danger btn--sm"
                            onClick={() => handleCancelJob(j.job_id)}
                          >
                            Cancel
                          </button>
                        )}
                        {j.error && (
                          <span className="text-danger text-sm" style={{ marginLeft: "8px" }}>
                            Failed
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Queue Job Modal */}
      {showQueueModal && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="queue-job-title">
            <h2 id="queue-job-title">Queue Asynchronous Analysis Job</h2>
            <form onSubmit={handleQueueJob}>
              <FormField label="Additional Analysis Context (Optional)" htmlFor="job-context">
                <textarea
                  id="job-context"
                  className="form-textarea"
                  rows={4}
                  placeholder="Provide supplemental system constraints, target SLA thresholds, or compliance requirements..."
                  value={contextInput}
                  onChange={(e) => setContextInput(e.target.value)}
                />
              </FormField>

              <FormField label="Audience Strategy" htmlFor="job-audience">
                <select
                  id="job-audience"
                  className="form-select"
                  value={audience}
                  onChange={(e) => setAudience(e.target.value as any)}
                >
                  <option value="professional">Enterprise / Production Rigor</option>
                  <option value="beginner">Accelerated Feasibility Prototype</option>
                </select>
              </FormField>

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setShowQueueModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Queueing…" : "Queue Background Job"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Result Inspector Modal */}
      {selectedResult && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog confirm-dialog--wide" role="dialog">
            <h2>Job Result: {selectedResult.id}</h2>
            <div style={{ maxHeight: "60vh", overflowY: "auto", margin: "1rem 0" }}>
              <Json value={selectedResult.data} />
            </div>
            <div className="confirm-dialog__actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => setSelectedResult(null)}
              >
                Close
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
