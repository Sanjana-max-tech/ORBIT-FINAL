import { useEffect, useState } from "react";
import {
  orbitApi,
  type ImplementationPlan,
  type ImplementationTask,
  type OllamaModel,
  type AllocationDecision,
} from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, FormField, StatusBadge } from "../../components/index";

type Props = { projectId: number };

export function AllocationPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [plans, setPlans] = useState<ImplementationPlan[]>([]);
  const [models, setModels] = useState<OllamaModel[]>([]);
  const [decidingTask, setDecidingTask] = useState<ImplementationTask | null>(null);

  // Decision form state
  const [decision, setDecision] = useState<"approved" | "rejected" | "modified">("approved");
  const [modifiedType, setModifiedType] = useState<string>("human");
  const [modifiedResource, setModifiedResource] = useState<string>("");
  const [reason, setReason] = useState<string>("");

  const load = async () => {
    const [planList, modelList] = await Promise.all([
      run(() => orbitApi.plans(projectId)),
      orbitApi.models().catch(() => []),
    ]);
    if (planList) setPlans(planList);
    setModels(modelList || []);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const latestPlan = plans[0];
  const tasks = latestPlan?.tasks || [];

  const openDecisionModal = (task: ImplementationTask) => {
    setDecidingTask(task);
    setDecision("approved");
    setModifiedType(task.recommendation?.resource_type || "human");
    setModifiedResource(task.recommendation?.resource || (models[0]?.name || "llama3"));
    setReason("");
  };

  const submitDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!decidingTask) return;

    const payload: AllocationDecision = {
      decision,
      modified_resource_type: decision === "modified" ? modifiedType : undefined,
      modified_resource: decision === "modified" ? modifiedResource : undefined,
      reason: reason.trim() || undefined,
    };

    const res = await run(() =>
      orbitApi.decideTaskAllocation(projectId, decidingTask.task_id, payload)
    );
    if (res) {
      setDecidingTask(null);
      void load();
    }
  };

  return (
    <div className="allocation-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Resource Allocation & Model Orchestration</h2>
            <p className="card__subtitle">
              Map implementation tasks to autonomous AI agents, fine-tuned local models, or human developers.
            </p>
          </div>
          <span className="badge badge--blue">{models.length} Local Models Registered</span>
        </div>

        {/* Model Registry Quick Bar */}
        <div className="model-registry-strip">
          <span className="model-registry-strip__title">Inference Engines:</span>
          {models.length === 0 ? (
            <span className="text-muted text-sm">No local Ollama models responding</span>
          ) : (
            models.map((m) => (
              <span key={m.name} className="model-pill">
                ⚡ {m.name} {m.size ? `(${Math.round(m.size / (1024 * 1024 * 1024))}GB)` : ""}
              </span>
            ))
          )}
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {tasks.length === 0 ? (
        busy ? <Empty>Loading allocation plan…</Empty> : <Empty>No implementation tasks found to allocate. Generate an implementation plan first.</Empty>
      ) : (
        <div className="card">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Task ID</th>
                  <th>Task Name</th>
                  <th>Priority</th>
                  <th>Recommended Resource</th>
                  <th>Allocation Status</th>
                  <th style={{ textAlign: "right" }}>Decision</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.task_id}>
                    <td className="mono">
                      <strong>{t.task_id}</strong>
                    </td>
                    <td>{t.name}</td>
                    <td>
                      <span className={`badge badge--priority-${t.priority}`}>{t.priority}</span>
                    </td>
                    <td>
                      {t.recommendation ? (
                        <span className="resource-pill">
                          {t.recommendation.resource_type === "ai_agent" ? "🤖" : "👤"}{" "}
                          {t.recommendation.resource_type}: <strong>{t.recommendation.resource}</strong>
                        </span>
                      ) : (
                        <span className="text-muted">Unassigned</span>
                      )}
                    </td>
                    <td>
                      <StatusBadge status={t.approval_status} />
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm"
                        onClick={() => openDecisionModal(t)}
                      >
                        Triage / Decide
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Decision Dialog Modal */}
      {decidingTask && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="decision-title">
            <h2 id="decision-title">Resource Decision: {decidingTask.task_id}</h2>
            <p className="text-muted">{decidingTask.name}</p>

            <form onSubmit={submitDecision}>
              <FormField label="Decision Action" htmlFor="decision-action">
                <select
                  id="decision-action"
                  className="form-select"
                  value={decision}
                  onChange={(e) => setDecision(e.target.value as any)}
                >
                  <option value="approved">Approve Recommended Allocation</option>
                  <option value="modified">Modify Assigned Resource</option>
                  <option value="rejected">Reject Allocation</option>
                </select>
              </FormField>

              {decision === "modified" && (
                <div className="grid-2col">
                  <FormField label="Resource Type" htmlFor="mod-type">
                    <select
                      id="mod-type"
                      className="form-select"
                      value={modifiedType}
                      onChange={(e) => setModifiedType(e.target.value)}
                    >
                      <option value="ai_model">AI Model</option>
                      <option value="human">Human Developer</option>
                    </select>
                  </FormField>

                  <FormField label="Resource Target" htmlFor="mod-target">
                    {modifiedType === "ai_model" && models.length > 0 ? (
                      <select
                        id="mod-target"
                        className="form-select"
                        value={modifiedResource}
                        onChange={(e) => setModifiedResource(e.target.value)}
                      >
                        {models.map((m) => (
                          <option key={m.name} value={m.name}>
                            {m.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        id="mod-target"
                        className="form-input"
                        placeholder="e.g. Senior Backend Engineer"
                        value={modifiedResource}
                        onChange={(e) => setModifiedResource(e.target.value)}
                        required
                      />
                    )}
                  </FormField>
                </div>
              )}

              <FormField label="Decision Rationale / Notes" htmlFor="decision-reason">
                <textarea
                  id="decision-reason"
                  className="form-textarea"
                  rows={2}
                  placeholder="Record rationale for audit trail..."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </FormField>

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setDecidingTask(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Saving…" : "Record Decision"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
