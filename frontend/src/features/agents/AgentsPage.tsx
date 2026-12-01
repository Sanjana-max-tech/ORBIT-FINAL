import { useEffect, useState } from "react";
import { orbitApi, type AgentExecution } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, FormField, Json, List, StatusBadge } from "../../components/index";

type Props = { projectId: number };

const TERMINAL = new Set(["completed", "failed", "cancelled"]);

export function AgentsPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [showStartModal, setShowStartModal] = useState(false);
  const [mode, setMode] = useState<"deterministic" | "llm">("deterministic");
  const [customInputJson, setCustomInputJson] = useState("{}");
  const [cancelTarget, setCancelTarget] = useState<AgentExecution | null>(null);
  const [cancelReason, setCancelReason] = useState("Cancelled by operator");

  const load = async () => {
    const data = await run(() => orbitApi.agentExecutions(projectId));
    if (data) setExecutions(data);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // Auto-polling for active executions
  useEffect(() => {
    const hasActive = executions.some((x) => !TERMINAL.has(x.status));
    if (!hasActive) return;

    const timer = setInterval(() => {
      void orbitApi.agentExecutions(projectId).then((data) => {
        if (data) setExecutions(data);
      }).catch(() => {});
    }, 4000);

    return () => clearInterval(timer);
  }, [projectId, executions]);

  const handleStart = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    let parsedInput = {};
    try {
      parsedInput = JSON.parse(customInputJson);
    } catch {
      // default to empty
    }
    await run(() => orbitApi.startAgent(projectId, { mode, input: parsedInput }));
    setShowStartModal(false);
    void load();
  };

  const approve = async (x: AgentExecution) => {
    await run(() => orbitApi.approveAgent(projectId, x.id));
    void load();
  };

  const confirmCancel = async () => {
    if (!cancelTarget) return;
    await run(() => orbitApi.cancelAgent(projectId, cancelTarget.id, cancelReason));
    setCancelTarget(null);
    void load();
  };

  return (
    <div className="agents-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Autonomous AI Agent Execution Engine</h2>
            <p className="card__subtitle">
              Plan, coordinate, and orchestrate autonomous coding and planning agents with human-in-the-loop checkpoint approvals.
            </p>
          </div>
          <div className="page-actions">
            <button
              className="btn btn--secondary btn--sm"
              onClick={() => setShowStartModal(true)}
              disabled={busy}
            >
              Configure & Start Agent
            </button>
            <button
              className="btn btn--primary btn--sm"
              onClick={() => void handleStart()}
              disabled={busy}
            >
              Start project planner
            </button>
          </div>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {busy && executions.length === 0 ? (
        <Empty>Loading…</Empty>
      ) : executions.length === 0 ? (
        <Empty>No agent executions recorded yet. Click "Start project planner" to launch an autonomous planning run.</Empty>
      ) : (
        <List
          items={executions}
          render={(x: AgentExecution) => (
            <article key={x.id} className="card agent-card">
              <div className="card__header">
                <span className="card__code">Execution #{x.id}</span>
                <StatusBadge status={x.status} />
              </div>
              {x.failure_code && (
                <p className="card__meta text-danger">Failure code: {x.failure_code}</p>
              )}
              {x.cancellation_reason && (
                <p className="card__meta text-muted">Cancelled: {x.cancellation_reason}</p>
              )}
              <div className="card__actions">
                {x.status === "waiting_for_approval" && (
                  <button
                    className="btn btn--success btn--sm"
                    onClick={() => void approve(x)}
                    disabled={busy}
                  >
                    Approve checkpoint
                  </button>
                )}
                {!TERMINAL.has(x.status) && (
                  <button
                    className="btn btn--danger btn--sm"
                    onClick={() => setCancelTarget(x)}
                    disabled={busy}
                  >
                    Cancel
                  </button>
                )}
              </div>
              {(x.result !== undefined || x.failure_message) && (
                <Json value={x.result ?? x.failure_message} />
              )}
            </article>
          )}
        />
      )}

      {/* Start Agent Modal */}
      {showStartModal && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="start-agent-title">
            <h2 id="start-agent-title">Configure Agent Execution</h2>
            <form onSubmit={handleStart}>
              <FormField label="Execution Mode" htmlFor="agent-mode">
                <select
                  id="agent-mode"
                  className="form-select"
                  value={mode}
                  onChange={(e) => setMode(e.target.value as any)}
                >
                  <option value="deterministic">Deterministic Engine (Zero hallucination)</option>
                  <option value="llm">LLM Cognitive Synthesis (configured AI policy)</option>
                </select>
              </FormField>

              <FormField label="Initial Input Context (JSON)" htmlFor="agent-input-json">
                <textarea
                  id="agent-input-json"
                  className="form-textarea mono"
                  rows={4}
                  value={customInputJson}
                  onChange={(e) => setCustomInputJson(e.target.value)}
                />
              </FormField>

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setShowStartModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Starting…" : "Start Agent"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Cancel Confirmation Modal */}
      {cancelTarget && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="cancel-agent-title">
            <h2 id="cancel-agent-title">Cancel Execution #{cancelTarget.id}?</h2>
            <FormField label="Reason for Cancellation" htmlFor="cancel-reason-input">
              <input
                id="cancel-reason-input"
                className="form-input"
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                required
              />
            </FormField>
            <div className="confirm-dialog__actions">
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setCancelTarget(null)}
              >
                Back
              </button>
              <button
                type="button"
                className="btn btn--danger"
                onClick={confirmCancel}
                disabled={busy}
              >
                Confirm Cancellation
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
