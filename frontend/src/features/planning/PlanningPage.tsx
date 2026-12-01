import { useEffect, useState } from "react";
import { orbitApi, type ImplementationPlan, type ImplementationTask } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, Json, StatusBadge } from "../../components/index";

type Props = { projectId: number; onNavigateStage?: (stage: "Requirements" | "Workforce") => void };

export function PlanningPage({ projectId, onNavigateStage }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [plans, setPlans] = useState<ImplementationPlan[]>([]);
  const [activePlanIdx, setActivePlanIdx] = useState(0);
  const [filterCategory, setFilterCategory] = useState("all");
  const [selectedTask, setSelectedTask] = useState<ImplementationTask | null>(null);
  const [handoff, setHandoff] = useState<Awaited<ReturnType<typeof orbitApi.architectureHandoff>> | null>(null);
  const [taskDraft, setTaskDraft] = useState<{ title: string; description: string; priority: string; criteria: string } | null>(null);
  const [reviewNote, setReviewNote] = useState("");

  const load = async () => {
    const data = await run(() => Promise.all([orbitApi.plans(projectId), orbitApi.architectureHandoff(projectId)]));
    if (data) {
      setPlans(data[0]);
      setHandoff(data[1]);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const generate = async () => {
    const created = await run(() => orbitApi.createPlan(projectId, handoff?.architecture?.architecture_id));
    if (created) {
      setActivePlanIdx(0);
      setSelectedTask(null);
      void load();
    }
  };

  const act = async (action: "submit" | "approve" | "reject") => {
    if (!currentPlan?.planning) return;
    const updated = await run(() => orbitApi.reviewPlan(projectId, currentPlan.plan_id, action,
      currentPlan.planning!.edit_revision, reviewNote || undefined));
    if (updated) { setReviewNote(""); void load(); }
  };

  const saveTask = async () => {
    if (!currentPlan?.planning || !selectedTask || !taskDraft) return;
    const updated = await run(() => orbitApi.editPlan(projectId, currentPlan.plan_id, {
      expected_revision: currentPlan.planning!.edit_revision,
      tasks: { [selectedTask.task_id]: { title: taskDraft.title, description: taskDraft.description,
        priority: taskDraft.priority, acceptance_criteria: taskDraft.criteria.split("\n").map((v) => v.trim()).filter(Boolean) } },
    }));
    if (updated) { setTaskDraft(null); setSelectedTask(null); void load(); }
  };

  const currentPlan = plans[activePlanIdx] ?? plans[0];

  const filteredTasks = currentPlan?.tasks?.filter((t) => {
    if (filterCategory === "all") return true;
    return t.category.toLowerCase() === filterCategory.toLowerCase();
  }) ?? [];

  return (
    <div className="planning-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Implementation Planning & Phases</h2>
            <p className="card__subtitle">
              Deconstruct architectural components into prioritized, dependency-ordered development tasks.
            </p>
          </div>
          <div className="page-actions">
            <button className="btn btn--primary btn--sm" onClick={generate}
              disabled={busy || !handoff || (handoff.required && !handoff.architecture)}>
              {busy ? "Generating…" : "Generate implementation plan"}
            </button>
          </div>
        </div>
        {handoff?.architecture && <p className="card__meta">
          Approved architecture v{handoff.architecture.architecture_version} · #{handoff.architecture.architecture_id}
          {" · "}Approved SRS #{handoff.architecture.source_specification_id}
        </p>}
        {handoff?.required && !handoff.architecture && <p role="status">
          Approve an architecture for the current SRS to generate a plan.
        </p>}

        {plans.length > 1 && (
          <div className="tab-bar">
            {plans.map((p, idx) => (
              <button
                key={p.plan_id}
                type="button"
                className={`tab-btn${activePlanIdx === idx ? " tab-btn--active" : ""}`}
                onClick={() => {
                  setActivePlanIdx(idx);
                  setSelectedTask(null);
                }}
              >
                Revision {p.revision} ({p.status})
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {plans.length === 0 ? (
        busy ? <Empty>Loading…</Empty> : <Empty>No implementation plan yet.</Empty>
      ) : (
        <div className="plan-container">
          {currentPlan && (
            <div key={currentPlan.plan_id} className="plan-block card">
              <div className="card__header card__header--split">
                <div className="plan-meta-row">
                  <span className="card__code">Plan revision {currentPlan.revision}</span>
                  <StatusBadge status={currentPlan.status} />
                  {currentPlan.architecture && <span className="badge">
                    Architecture v{currentPlan.architecture.architecture_version} · #{currentPlan.architecture.architecture_id}
                  </span>}
                  {currentPlan.complexity && (
                    <span className="badge badge--gray">
                      complexity: {currentPlan.complexity.level}
                    </span>
                  )}
                  <span className="text-muted text-sm mono">
                    Total Tasks: {currentPlan.tasks?.length || 0}
                  </span>
                </div>

                <div className="filter-group">
                  <label htmlFor="task-cat-filter" className="form-label">Category:</label>
                  <select
                    id="task-cat-filter"
                    className="form-select form-select--sm"
                    value={filterCategory}
                    onChange={(e) => setFilterCategory(e.target.value)}
                  >
                    <option value="all">All Categories</option>
                    <option value="backend">Backend</option>
                    <option value="frontend">Frontend</option>
                    <option value="database">Database</option>
                    <option value="devops">DevOps / Infra</option>
                    <option value="security">Security</option>
                  </select>
                </div>
              </div>

              {/* Execution Order Stepper */}
              {currentPlan.execution_order && currentPlan.execution_order.length > 0 && (
                <div className="execution-flow">
                  <span className="execution-flow__title">Dependency Execution Order:</span>
                  <div className="execution-flow__tags">
                    {currentPlan.execution_order.map((taskId, i) => (
                      <span key={i} className="task-flow-pill">
                        {i + 1}. {taskId}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {currentPlan.planning && <section className="card" aria-label="Plan governance and schedule">
                <h3>{currentPlan.planning.title}</h3>
                <p>Architecture source {currentPlan.architecture?.architecture_version ?? "—"} · plan v{currentPlan.revision} · edit {currentPlan.planning.edit_revision}</p>
                {!currentPlan.planning.source_current && <p role="alert">The approved architecture has changed. Generate a new plan version.</p>}
                <h4>Validation</h4>
                {currentPlan.planning.validation.findings.length ? <ul>{currentPlan.planning.validation.findings.map((f) => <li key={f.code}>{f.severity}: {f.message}</li>)}</ul> : <p>Ready for review</p>}
                <h4>Milestones</h4>
                <ul>{currentPlan.planning.milestones.map((m) => <li key={m.id}>{m.name} · {m.task_ids.length} tasks · {m.effort.minimum_hours}–{m.effort.maximum_hours} hours</li>)}</ul>
                <h4>Critical path</h4>
                {currentPlan.planning.critical_path.task_ids?.length ? (
                  <ol className="obsidian-plan-path" aria-label="Recorded critical path">
                    {currentPlan.planning.critical_path.task_ids.map((id, index, ids) => (
                      <li key={index}><code>{id}</code>{index + 1 < ids.length && <span aria-hidden="true">→</span>}</li>
                    ))}
                  </ol>
                ) : <p>No critical path available</p>}
                <h4>Dependencies</h4>
                {currentPlan.planning.dependencies.length ? <ul>{currentPlan.planning.dependencies.map((dependency) => <li key={dependency.id}><strong>{dependency.name}</strong> · {dependency.type} · {dependency.confirmation_status} · {dependency.impact} · {dependency.source}</li>)}</ul> : <p>No explicit dependencies in the approved architecture.</p>}
                <h4>Risks</h4>
                {currentPlan.planning.risks.length ? <ul>{currentPlan.planning.risks.map((risk) => <li key={risk.id}><StatusBadge status={risk.severity} /> {risk.description} ({risk.category}; likelihood {risk.likelihood}, impact {risk.impact}) · {risk.evidence} · Mitigation: {risk.mitigation}</li>)}</ul> : <p>No identified risks</p>}
                <h4>Plan review</h4>
                {currentPlan.planning.review_note && <p>Reviewer note: {currentPlan.planning.review_note}</p>}
                {currentPlan.status !== "approved" && <label className="form-label">Review note
                  <textarea className="form-textarea" value={reviewNote} onChange={(e) => setReviewNote(e.target.value)} />
                </label>}
                {currentPlan.status === "draft" || currentPlan.status === "rejected" ? <button className="btn btn--primary" disabled={busy || !currentPlan.planning.validation.ready} onClick={() => void act("submit")}>Submit for review</button> : null}
                {currentPlan.status === "in_review" && <><button className="btn btn--success" disabled={busy} onClick={() => void act("approve")}>Approve plan</button> <button className="btn btn--danger" disabled={busy || reviewNote.trim().length < 3} onClick={() => void act("reject")}>Reject plan</button></>}
                {currentPlan.status === "approved" && <div className="page-actions"><p>Approved plan is available to Workforce and Requirements.</p>
                  <button className="btn btn--secondary" onClick={() => onNavigateStage?.("Requirements")}>Open Requirements</button>
                  <button className="btn btn--secondary" onClick={() => onNavigateStage?.("Workforce")}>Open Workforce</button>
                </div>}
                {currentPlan.planning.previous_plan_id && <p>Previous version: {currentPlan.planning.previous_plan_id}</p>}
              </section>}

              {/* Task Table */}
              {filteredTasks.length > 0 ? (
                <div className="table-responsive">
                  <table className="task-table data-table">
                    <thead>
                      <tr>
                        <th>Task</th>
                        <th>Category</th>
                        <th>Priority</th>
                        <th>Assigned to</th>
                        <th>Status</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredTasks.map((t) => (
                        <tr key={t.task_id} className={selectedTask?.task_id === t.task_id ? "tr--active" : ""}>
                          <td>
                            <strong>{t.task_id}</strong>
                            <br />
                            <span className="task-table__name">{t.name}</span>
                          </td>
                          <td>
                            <span className="badge badge--gray">{t.category}</span>
                          </td>
                          <td>
                            <span className={`badge badge--priority-${t.priority}`}>{t.priority}</span>
                          </td>
                          <td>
                            {t.recommendation
                              ? `${t.recommendation.resource_type}: ${t.recommendation.resource}`
                              : "—"}
                          </td>
                          <td>
                            <StatusBadge status={t.approval_status} />
                          </td>
                          <td>
                            <button
                              type="button"
                              className="btn btn--ghost btn--sm"
                              onClick={() => { const next = selectedTask?.task_id === t.task_id ? null : t; setSelectedTask(next); setTaskDraft(next ? { title: next.name, description: next.description, priority: next.priority, criteria: next.acceptance_criteria.map((x) => x.description).join("\n") } : null); }}
                            >
                              {selectedTask?.task_id === t.task_id ? "Hide Details" : "View"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Json value={currentPlan} />
              )}
            </div>
          )}

          {/* Task Detail Card if selected */}
          {selectedTask && (
            <div className="card task-detail-card">
              <div className="card__header card__header--split">
                <div>
                  <span className="card__code">{selectedTask.task_id}</span>
                  <h3 className="card__title">{selectedTask.name}</h3>
                </div>
                <StatusBadge status={selectedTask.approval_status} />
              </div>

              <p className="card__description">{selectedTask.description}</p>
              {currentPlan?.planning && currentPlan.status !== "in_review" && currentPlan.status !== "approved" && <div className="form-grid">
                <label className="form-label">Task title<input className="form-input" value={taskDraft?.title ?? selectedTask.name} onChange={(e) => setTaskDraft({ ...(taskDraft ?? { title: "", description: "", priority: "medium", criteria: "" }), title: e.target.value })} /></label>
                <label className="form-label">Priority<select className="form-select" value={taskDraft?.priority ?? selectedTask.priority} onChange={(e) => setTaskDraft({ ...(taskDraft ?? { title: selectedTask.name, description: selectedTask.description, priority: "medium", criteria: "" }), priority: e.target.value })}><option>low</option><option>medium</option><option>high</option><option>critical</option></select></label>
                <label className="form-label">Description<textarea className="form-textarea" value={taskDraft?.description ?? selectedTask.description} onChange={(e) => setTaskDraft({ ...(taskDraft ?? { title: selectedTask.name, description: "", priority: selectedTask.priority, criteria: "" }), description: e.target.value })} /></label>
                <label className="form-label">Acceptance criteria<textarea className="form-textarea" value={taskDraft?.criteria ?? selectedTask.acceptance_criteria.map((x) => x.description).join("\n")} onChange={(e) => setTaskDraft({ ...(taskDraft ?? { title: selectedTask.name, description: selectedTask.description, priority: selectedTask.priority, criteria: "" }), criteria: e.target.value })} /></label>
                <button className="btn btn--primary" disabled={busy} onClick={() => void saveTask()}>Save task changes</button>
              </div>}

              <div className="meta-list">
                <div className="meta-item">
                  <span className="meta-item__key">Dependencies:</span>
                  <span className="meta-item__value mono">
                    {selectedTask.dependencies?.length ? selectedTask.dependencies.join(", ") : "None (Root task)"}
                  </span>
                </div>
                <div className="meta-item">
                  <span className="meta-item__key">Requirements Mapped:</span>
                  <span className="meta-item__value mono">
                    {selectedTask.requirement_ids?.join(", ") || "None"}
                  </span>
                </div>
                <div className="meta-item">
                  <span className="meta-item__key">Recommended Resource:</span>
                  <span className="meta-item__value">
                    {selectedTask.recommendation
                      ? `${selectedTask.recommendation.resource_type} (${selectedTask.recommendation.resource})`
                      : "Unallocated"}
                  </span>
                </div>
              </div>

              {selectedTask.acceptance_criteria && selectedTask.acceptance_criteria.length > 0 && (
                <div className="acceptance-criteria" style={{ marginTop: "1rem" }}>
                  <span className="acceptance-criteria__title">Criteria for Completion:</span>
                  <ul>
                    {selectedTask.acceptance_criteria.map((ac, idx) => (
                      <li key={idx}>
                        <span>{ac.description}</span>
                        {ac.basis && <small className="text-muted"> — {ac.basis}</small>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
