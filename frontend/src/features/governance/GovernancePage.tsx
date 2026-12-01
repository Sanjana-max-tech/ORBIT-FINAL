import { useEffect, useState } from "react";
import { orbitApi, type GovernancePermissions, type KnowledgeEvidence } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay } from "../../components/index";

type Props = { projectId?: number };

export function GovernancePage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [permissions, setPermissions] = useState<GovernancePermissions | null>(null);
  const [evidence, setEvidence] = useState<KnowledgeEvidence[]>([]);
  const [evidenceUnavailable, setEvidenceUnavailable] = useState(false);

  const load = async () => {
    const perm = await run(() => orbitApi.permissions());
    if (perm) setPermissions(perm);

    if (projectId) {
      try {
        const ev = await orbitApi.knowledgeEvidence(projectId);
        setEvidence(ev || []);
        setEvidenceUnavailable(false);
      } catch {
        setEvidence([]);
        setEvidenceUnavailable(true);
      }
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  return (
    <div className="governance-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Governance, Security & Knowledge Evidence</h2>
            <p className="card__subtitle">
              Principal access boundaries, tokenized permissions, regulatory compliance baselines, and knowledge engine provenance.
            </p>
          </div>
          {permissions && <span className={`badge ${permissions.authorization_enabled ? "badge--green" : "badge--yellow"}`}>
            {permissions.authorization_enabled ? "Authorization enforced" : "Local development mode"}
          </span>}
        </div>

        {/* Security Posture Cards */}
        {permissions && (
          <div className="metric-grid" style={{ marginTop: "1rem" }}>
            <div className="metric-card">
              <span className="metric-card__label">Session Status</span>
              <span className="metric-card__value">
                {permissions.authenticated ? "Authenticated" : "Local Dev Mode"}
              </span>
              <span className="metric-card__hint">
                {permissions.actor_id ? `Principal: ${permissions.actor_id}` : "Single-tenant local instance"}
              </span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">Authorization Enforcement</span>
              <span className="metric-card__value">
                {permissions.authorization_enabled ? "Strict Enforced" : "Permissive (Dev)"}
              </span>
              <span className="metric-card__hint">Role-based access controls</span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">Project Scopes</span>
              <span className="metric-card__value">
                {permissions.projects ? Object.keys(permissions.projects).length : "All (Unrestricted)"}
              </span>
              <span className="metric-card__hint">Authorized projects</span>
            </div>
          </div>
        )}
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {/* Knowledge Evidence Table */}
      <div className="card">
        <h3 className="card__title">Knowledge Engine Grounding Evidence</h3>
        <p className="card__subtitle">
          Auditable domain facts, architectural constraints, and requirements evidence referenced by AI agents.
        </p>

        {!projectId ? (
          <Empty>Select a project to view project-specific knowledge evidence.</Empty>
        ) : evidenceUnavailable ? (
          <p role="alert">Knowledge evidence could not be loaded for this project.</p>
        ) : evidence.length === 0 ? (
          busy ? <Empty>Loading knowledge evidence…</Empty> : <Empty>No knowledge evidence entries recorded for this project yet.</Empty>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Finding ID</th>
                  <th>Category</th>
                  <th>Description</th>
                  <th>Source Reference</th>
                  <th>Confidence</th>
                </tr>
              </thead>
              <tbody>
                {evidence.map((ev) => (
                  <tr key={ev.finding_id}>
                    <td className="mono text-sm">
                      <strong>{ev.finding_id.slice(0, 8)}…</strong>
                    </td>
                    <td>
                      <span className="badge badge--gray">{ev.category}</span>
                    </td>
                    <td>{ev.description}</td>
                    <td className="mono text-sm text-muted">
                      {ev.source_reference || ev.source_type}
                    </td>
                    <td className="mono">
                      {ev.confidence !== undefined ? `${Math.round(ev.confidence * 100)}%` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
