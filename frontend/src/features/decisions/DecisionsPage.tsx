import { useEffect, useState } from "react";
import {
  orbitApi,
  type ProjectDecision,
  type RequirementChangeReport,
} from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, FormField, StatusBadge } from "../../components/index";

type Props = { projectId: number };

export function DecisionsPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [decisions, setDecisions] = useState<ProjectDecision[]>([]);
  const [changes, setChanges] = useState<RequirementChangeReport | null>(null);
  const [activeTab, setActiveTab] = useState<"decisions" | "changes">("decisions");
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [reviewingDecision, setReviewingDecision] = useState<ProjectDecision | null>(null);

  // New decision state
  const [desc, setDesc] = useState("");
  const [type, setType] = useState<"technology" | "scope" | "architecture" | "other">("technology");
  const [reason, setReason] = useState("");
  const [impact, setImpact] = useState("");

  // Review state
  const [reviewStatus, setReviewStatus] = useState<"approved" | "rejected">("approved");
  const [reviewNote, setReviewNote] = useState("");

  const load = async () => {
    const [decs, chgs] = await Promise.all([
      run(() => orbitApi.intelligenceDecisions(projectId)),
      orbitApi.intelligenceChanges(projectId).catch(() => null),
    ]);
    if (decs) setDecisions(decs);
    setChanges(chgs);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const handleRefreshIntelligence = async () => {
    await run(() => orbitApi.refreshIntelligence(projectId));
    void load();
  };

  const handleCreateDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      decision_type: type,
      description: desc.trim(),
      reason: reason.trim() || undefined,
      impact: impact.trim() || undefined,
    };
    const created = await run(() => orbitApi.createDecision(projectId, payload));
    if (created) {
      setDesc("");
      setReason("");
      setImpact("");
      setShowCreateModal(false);
      void load();
    }
  };

  const handleReviewDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewingDecision) return;
    const res = await run(() =>
      orbitApi.reviewDecision(projectId, reviewingDecision.id, {
        approval_status: reviewStatus,
        review_note: reviewNote.trim() || undefined,
      })
    );
    if (res) {
      setReviewingDecision(null);
      setReviewNote("");
      void load();
    }
  };

  return (
    <div className="decisions-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Project Intelligence & Decisions Log</h2>
            <p className="card__subtitle">
              Formal record of technological selections, architectural deviations, requirement changes, and human reviews.
            </p>
          </div>
          <div className="page-actions">
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={handleRefreshIntelligence}
              disabled={busy}
            >
              ⚡ Refresh Intelligence
            </button>
            <button
              type="button"
              className="btn btn--primary btn--sm"
              onClick={() => setShowCreateModal(true)}
            >
              + Record Decision
            </button>
          </div>
        </div>

        <div className="tab-bar">
          <button
            type="button"
            className={`tab-btn${activeTab === "decisions" ? " tab-btn--active" : ""}`}
            onClick={() => setActiveTab("decisions")}
          >
            Decisions Log ({decisions.length})
          </button>
          <button
            type="button"
            className={`tab-btn${activeTab === "changes" ? " tab-btn--active" : ""}`}
            onClick={() => setActiveTab("changes")}
          >
            Requirement Change Report
          </button>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {activeTab === "decisions" ? (
        decisions.length === 0 ? (
          busy ? <Empty>Loading decisions…</Empty> : <Empty>No project decisions recorded yet.</Empty>
        ) : (
          <div className="card-stack">
            {decisions.map((d) => (
              <div key={d.id} className="card decision-card">
                <div className="card__header card__header--split">
                  <div className="decision-card__title-row">
                    <span className="card__code">DEC-{d.id}</span>
                    <span className="badge badge--gray">{d.decision_type}</span>
                    <StatusBadge status={d.approval_status} />
                  </div>
                  <span className="text-muted text-sm mono">
                    {new Date(d.created_at).toLocaleDateString()}
                  </span>
                </div>

                <p className="card__description">{d.description}</p>

                {d.reason && (
                  <p className="card__meta">
                    <strong>Reason:</strong> {d.reason}
                  </p>
                )}
                {d.impact && (
                  <p className="card__meta">
                    <strong>Architectural Impact:</strong> {d.impact}
                  </p>
                )}
                {d.review_note && (
                  <div className="callout callout--info" style={{ marginTop: "0.5rem" }}>
                    <span>
                      Reviewed by {d.reviewed_by || "Reviewer"}: "{d.review_note}"
                    </span>
                  </div>
                )}

                <div className="card__actions">
                  <span className="text-muted text-sm">Source: {d.decision_source}</span>
                  {d.approval_status === "pending" || d.approval_status === "proposed" ? (
                    <button
                      type="button"
                      className="btn btn--secondary btn--sm"
                      onClick={() => setReviewingDecision(d)}
                    >
                      Review Decision
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        /* Requirement Change Report Tab */
        <div className="card">
          <h3 className="card__title">Requirement Changes & Drift</h3>
          {!changes ? (
            <Empty>No requirement changes detected against baseline analysis.</Empty>
          ) : (
            <div className="change-report">
              <div className="change-section">
                <h4>Introduced ({changes.introduced?.length || 0})</h4>
                {changes.introduced?.length ? (
                  <ul>
                    {changes.introduced.map((c, i) => (
                      <li key={i}>{c.description}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted text-sm">None</p>
                )}
              </div>

              <div className="change-section">
                <h4>Modified ({changes.modified?.length || 0})</h4>
                {changes.modified?.length ? (
                  <ul>
                    {changes.modified.map((c, i) => (
                      <li key={i}>{c.description}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted text-sm">None</p>
                )}
              </div>

              <div className="change-section">
                <h4>Removed ({changes.removed?.length || 0})</h4>
                {changes.removed?.length ? (
                  <ul>
                    {changes.removed.map((c, i) => (
                      <li key={i}>{c.description}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted text-sm">None</p>
                )}
              </div>

              <div className="change-section">
                <h4>Conflicts ({changes.conflicts?.length || 0})</h4>
                {changes.conflicts?.length ? (
                  <ul className="text-danger">
                    {changes.conflicts.map((c, i) => (
                      <li key={i}>{c.description}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted text-sm">None</p>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Record Decision Modal */}
      {showCreateModal && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="create-dec-title">
            <h2 id="create-dec-title">Record Project Decision</h2>
            <form onSubmit={handleCreateDecision}>
              <FormField label="Decision Type" htmlFor="dec-type">
                <select
                  id="dec-type"
                  className="form-select"
                  value={type}
                  onChange={(e) => setType(e.target.value as any)}
                >
                  <option value="technology">Technology Selection</option>
                  <option value="architecture">Architectural Topology</option>
                  <option value="scope">Scope Boundary</option>
                  <option value="other">Other</option>
                </select>
              </FormField>

              <FormField label="Decision Summary" htmlFor="dec-desc">
                <textarea
                  id="dec-desc"
                  className="form-textarea"
                  rows={3}
                  placeholder="e.g. Selected PostgreSQL with TimescaleDB extension for telemetry persistence..."
                  value={desc}
                  onChange={(e) => setDesc(e.target.value)}
                  required
                />
              </FormField>

              <FormField label="Reason / Motivation" htmlFor="dec-reason">
                <input
                  id="dec-reason"
                  className="form-input"
                  placeholder="e.g. Native high-frequency time series support with standard SQL compliance"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </FormField>

              <FormField label="Impact Assessment" htmlFor="dec-impact">
                <input
                  id="dec-impact"
                  className="form-input"
                  placeholder="e.g. Requires PostgreSQL 16+ with vector extensions"
                  value={impact}
                  onChange={(e) => setImpact(e.target.value)}
                />
              </FormField>

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Recording…" : "Save Decision"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Review Decision Modal */}
      {reviewingDecision && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="rev-dec-title">
            <h2 id="rev-dec-title">Review Decision DEC-{reviewingDecision.id}</h2>
            <p className="text-muted">{reviewingDecision.description}</p>

            <form onSubmit={handleReviewDecision}>
              <FormField label="Decision Action" htmlFor="rev-status">
                <select
                  id="rev-status"
                  className="form-select"
                  value={reviewStatus}
                  onChange={(e) => setReviewStatus(e.target.value as any)}
                >
                  <option value="approved">Approve Decision</option>
                  <option value="rejected">Reject Decision</option>
                </select>
              </FormField>

              <FormField label="Reviewer Notes" htmlFor="rev-note">
                <textarea
                  id="rev-note"
                  className="form-textarea"
                  rows={2}
                  placeholder="Explain rationale for approval or rejection..."
                  value={reviewNote}
                  onChange={(e) => setReviewNote(e.target.value)}
                />
              </FormField>

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setReviewingDecision(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Submitting…" : "Confirm Review"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
