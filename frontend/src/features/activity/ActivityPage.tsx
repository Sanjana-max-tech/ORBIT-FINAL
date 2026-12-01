import { useEffect, useState } from "react";
import { orbitApi, type AuditEvent } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, Json } from "../../components/index";

type Props = { projectId: number };

export function ActivityPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [category, setCategory] = useState<string>("all");
  const [inspectEvent, setInspectEvent] = useState<AuditEvent | null>(null);

  const load = async (cat = category) => {
    const data = await run(() => orbitApi.activity(projectId, cat === "all" ? undefined : cat));
    if (data) setEvents(data);
  };

  useEffect(() => {
    void load(category);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, category]);

  return (
    <div className="activity-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Project Activity & Audit Trail</h2>
            <p className="card__subtitle">
              Immutable provenance trail of all API mutations, specification approvals, architectural revisions, and background jobs.
            </p>
          </div>
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => void load()}
            disabled={busy}
          >
            🔄 Refresh Events
          </button>
        </div>

        <div className="filter-bar">
          <div className="filter-group">
            <label htmlFor="cat-filter" className="form-label">Category Filter:</label>
            <select
              id="cat-filter"
              className="form-select form-select--sm"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="all">All Event Categories</option>
              <option value="analysis">Analysis & Intake</option>
              <option value="approval">Approvals & Reviews</option>
              <option value="architecture">Architecture</option>
              <option value="allocation">Resource Allocation</option>
              <option value="clarification">Clarifications</option>
              <option value="requirement">Requirements</option>
              <option value="background_job">Background Jobs</option>
            </select>
          </div>
          <span className="text-muted text-sm" style={{ marginLeft: "auto" }}>
            Showing {events.length} audit records
          </span>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {events.length === 0 ? (
        busy ? <Empty>Loading activity records…</Empty> : <Empty>No audit events recorded for this category yet.</Empty>
      ) : (
        <div className="card">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Category</th>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Correlation ID</th>
                  <th style={{ textAlign: "right" }}>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="mono text-sm">
                      {new Date(ev.occurred_at).toLocaleString()}
                    </td>
                    <td>
                      <span className="badge badge--gray">{ev.category}</span>
                    </td>
                    <td>
                      <strong>{ev.action}</strong>
                    </td>
                    <td>
                      <span className="actor-pill">
                        {ev.actor_type}: {ev.actor_id || "system"}
                      </span>
                    </td>
                    <td className="mono text-sm text-muted">
                      {ev.correlation_id ? `${ev.correlation_id.slice(0, 8)}…` : "—"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => setInspectEvent(ev)}
                      >
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Inspect Event Modal */}
      {inspectEvent && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog confirm-dialog--wide" role="dialog">
            <h2>Audit Event #{inspectEvent.id}</h2>
            <div className="meta-list">
              <div className="meta-item">
                <span className="meta-item__key">Action:</span>
                <span className="meta-item__value"><strong>{inspectEvent.action}</strong></span>
              </div>
              <div className="meta-item">
                <span className="meta-item__key">Category:</span>
                <span className="meta-item__value">{inspectEvent.category}</span>
              </div>
              <div className="meta-item">
                <span className="meta-item__key">Actor:</span>
                <span className="meta-item__value">{inspectEvent.actor_type} ({inspectEvent.actor_id || "system"})</span>
              </div>
              <div className="meta-item">
                <span className="meta-item__key">Occurred At:</span>
                <span className="meta-item__value">{new Date(inspectEvent.occurred_at).toISOString()}</span>
              </div>
              <div className="meta-item">
                <span className="meta-item__key">Correlation ID:</span>
                <span className="meta-item__value mono">{inspectEvent.correlation_id || "None"}</span>
              </div>
            </div>

            {Boolean(inspectEvent.metadata) && (
              <div style={{ marginTop: "1rem" }}>
                <span className="form-label">Metadata:</span>
                <Json value={inspectEvent.metadata} />
              </div>
            )}
            {Boolean(inspectEvent.changes) && (
              <div style={{ marginTop: "1rem" }}>
                <span className="form-label">Recorded Changes:</span>
                <Json value={inspectEvent.changes} />
              </div>
            )}

            <div className="confirm-dialog__actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => setInspectEvent(null)}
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
