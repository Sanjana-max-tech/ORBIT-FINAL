import { useEffect, useState } from "react";
import { orbitApi, type EvaluationRun, type EvaluationDetail } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay } from "../../components/index";

export function EvaluationsPage() {
  const [{ busy, error, clearError }, run] = useApi();
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<EvaluationDetail | null>(null);

  const load = async () => {
    const data = await run(() => orbitApi.evaluations());
    if (data) setRuns(data);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunEvaluation = async () => {
    const res = await run(() => orbitApi.runEvaluation());
    if (res) void load();
  };

  const handleInspectRun = async (runId: number) => {
    const detail = await run(() => orbitApi.evaluationDetail(runId));
    if (detail) setSelectedRun(detail);
  };

  return (
    <div className="evaluations-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">LLM Benchmark & Model Evaluation Engine</h2>
            <p className="card__subtitle">
              Continuous validation of cognitive extraction accuracy, specification hallucination rates, and architecture soundness against deterministic baselines.
            </p>
          </div>
          <button
            type="button"
            className="btn btn--primary btn--sm"
            onClick={handleRunEvaluation}
            disabled={busy}
          >
            {busy ? "Evaluating…" : "⚡ Run Deterministic Benchmark"}
          </button>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {runs.length === 0 ? (
        busy ? <Empty>Loading evaluation runs…</Empty> : <Empty>No evaluation runs executed yet. Click above to trigger a benchmark suite.</Empty>
      ) : (
        <div className="card">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Run ID</th>
                  <th>Model / Mode</th>
                  <th>Cases Passed</th>
                  <th>Pass Rate</th>
                  <th>Summary</th>
                  <th>Timestamp</th>
                  <th style={{ textAlign: "right" }}>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const rate = r.total_cases > 0 ? Math.round((r.passed_cases / r.total_cases) * 100) : 0;
                  return (
                    <tr key={r.id}>
                      <td className="mono">#{r.id}</td>
                      <td>
                        <strong>{r.model_name}</strong>
                        <span className="badge badge--gray" style={{ marginLeft: "6px" }}>{r.mode}</span>
                      </td>
                      <td className="mono">
                        {r.passed_cases} / {r.total_cases}
                      </td>
                      <td>
                        <span className={`badge ${rate >= 90 ? "badge--green" : rate >= 70 ? "badge--blue" : "badge--red"}`}>
                          {rate}%
                        </span>
                      </td>
                      <td className="text-muted text-sm">{typeof r.summary === "string" ? r.summary : r.summary ? JSON.stringify(r.summary) : "No summary available"}</td>
                      <td className="mono text-sm">{new Date(r.created_at).toLocaleString()}</td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          onClick={() => handleInspectRun(r.id)}
                        >
                          View Cases
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Selected Run Details Modal */}
      {selectedRun && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog confirm-dialog--wide" role="dialog">
            <h2>Evaluation Run #{selectedRun.id} Breakdown</h2>
            <p className="text-muted">
              Model: {selectedRun.model_name} • Pass Rate: {selectedRun.passed_cases}/{selectedRun.total_cases}
            </p>

            <div className="table-responsive" style={{ maxHeight: "50vh", overflowY: "auto", margin: "1rem 0" }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Case ID</th>
                    <th>Status</th>
                    <th>Failure Reason</th>
                    <th>Checks Passed</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedRun.results?.map((res, i) => (
                    <tr key={i}>
                      <td className="mono"><strong>{res.case_id}</strong></td>
                      <td>
                        <span className={`badge ${res.status === "passed" ? "badge--green" : "badge--red"}`}>
                          {res.status}
                        </span>
                      </td>
                      <td className="text-danger text-sm">{res.failure_category || "—"}</td>
                      <td>
                        {Object.entries(res.checks || {}).map(([chk, passed]) => (
                          <span
                            key={chk}
                            className={`badge ${passed ? "badge--green" : "badge--red"}`}
                            style={{ margin: "2px" }}
                          >
                            {chk}: {passed ? "✓" : "✗"}
                          </span>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="confirm-dialog__actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => setSelectedRun(null)}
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
