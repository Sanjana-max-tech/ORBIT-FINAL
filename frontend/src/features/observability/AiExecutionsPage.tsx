import { useEffect, useState } from "react";
import { orbitApi, type AIExecutionTrace } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, StatusBadge } from "../../components/index";

type Props = { projectId: number };

export function AiExecutionsPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [traces, setTraces] = useState<AIExecutionTrace[]>([]);

  const load = async () => {
    const data = await run(() => orbitApi.aiExecutions(projectId));
    if (data) setTraces(data);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const totalTokens = traces.reduce(
    (acc, t) => acc + (t.input_tokens || 0) + (t.output_tokens || 0),
    0
  );
  const avgDuration = traces.length
    ? Math.round(traces.reduce((acc, t) => acc + (t.duration_ms || 0), 0) / traces.length)
    : 0;

  return (
    <div className="ai-executions-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">AI Execution History & LLM Telemetry</h2>
            <p className="card__subtitle">
              Granular observability into prompt templates, model invocations, token consumption, and response validation.
            </p>
          </div>
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => void load()}
            disabled={busy}
          >
            🔄 Refresh Traces
          </button>
        </div>

        {/* Telemetry Metrics Bar */}
        <div className="metric-grid" style={{ marginTop: "1rem" }}>
          <div className="metric-card">
            <span className="metric-card__label">Total Invocations</span>
            <span className="metric-card__value">{traces.length}</span>
            <span className="metric-card__hint">Inference calls</span>
          </div>
          <div className="metric-card">
            <span className="metric-card__label">Token Consumption</span>
            <span className="metric-card__value">{totalTokens.toLocaleString()}</span>
            <span className="metric-card__hint">Input + Output tokens</span>
          </div>
          <div className="metric-card">
            <span className="metric-card__label">Avg Latency</span>
            <span className="metric-card__value">{avgDuration}ms</span>
            <span className="metric-card__hint">End-to-end execution</span>
          </div>
          <div className="metric-card">
            <span className="metric-card__label">Success Rate</span>
            <span className="metric-card__value">
              {traces.length
                ? `${Math.round(
                    (traces.filter((t) => t.response_status === "success" || !t.error_category).length /
                      traces.length) *
                      100
                  )}%`
                : "100%"}
            </span>
            <span className="metric-card__hint">Validation conformance</span>
          </div>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {traces.length === 0 ? (
        busy ? <Empty>Loading AI execution traces…</Empty> : <Empty>No AI execution telemetry captured for this project yet.</Empty>
      ) : (
        <div className="card">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Trace ID</th>
                  <th>Operation</th>
                  <th>Model / Provider</th>
                  <th>AI policy / Review</th>
                  <th>Tokens (In / Out)</th>
                  <th>Duration</th>
                  <th>Validation</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {traces.map((t) => (
                  <tr key={t.execution_id}>
                    <td className="mono text-sm">
                      <strong>{t.execution_id.slice(0, 8)}…</strong>
                    </td>
                    <td>
                      <strong>{t.operation}</strong>
                      {t.prompt_template && (
                        <div className="text-muted text-sm mono">tpl: {t.prompt_template}</div>
                      )}
                    </td>
                    <td>
                      <span className="model-pill">
                        {t.provider}: {t.model_name}
                      </span>
                    </td>
                    <td>
                      <div>{t.metadata?.selected_mode || "—"} / {t.metadata?.review_status || "—"}</div>
                      {t.metadata?.fallback_reason && <div>{t.metadata.fallback_reason.replace(/_/g, " ")}</div>}
                      {t.metadata?.processing_status === "degraded" && <strong>Degraded</strong>}
                      {t.metadata?.human_review_required && <div>Human review required</div>}
                    </td>
                    <td className="mono text-sm">
                      {t.input_tokens ?? "—"} / {t.output_tokens ?? "—"}
                    </td>
                    <td className="mono text-sm">
                      {t.duration_ms !== undefined ? `${t.duration_ms}ms` : "—"}
                    </td>
                    <td>
                      <span className={`badge ${t.validation_status === "valid" ? "badge--green" : "badge--gray"}`}>
                        {t.validation_status || "passed"}
                      </span>
                    </td>
                    <td>
                      <StatusBadge status={t.response_status || (t.error_category ? "failed" : "completed")} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
