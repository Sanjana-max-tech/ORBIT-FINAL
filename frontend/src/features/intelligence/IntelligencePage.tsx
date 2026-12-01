import { useEffect, useState, type FormEvent } from "react";
import { ErrorDisplay, Loading, StatusBadge } from "../../components/index";
import { useApi } from "../../hooks/useApi";
import {
  assessmentStatuses, businessLabels, businessReportsApi as reports, riskStatuses,
  type Assessment, type BusinessField, type Dimension, type Finding, type IntelligenceReport, type ReportEdits, type ReportHistory, type ReportRiskEdit,
} from "./businessReportsApi";

const findings = Object.entries(businessLabels) as [BusinessField, string][];
const dimensions: Dimension[] = ["technical", "operational", "financial", "schedule"];
const label = (value: string) => value.toLowerCase().replaceAll("_", " ");
const origins: Record<Finding["origin"], string> = {
  confirmed_intake: "Confirmed intake",
  user_evidence: "User evidence",
  ai_inference: "AI inference",
  system_recommendation: "System recommendation",
  unknown: "Unknown",
};

function Evidence({ item }: { item: Finding }) {
  return <><span>{item.text}</span><small>{origins[item.origin]} · {item.reference}</small></>;
}

function EvidenceList({ items }: { items: Finding[] }) {
  return items.length ? (
    <ul className="intelligence-evidence">
      {items.map((item, index) => <li key={index}><Evidence item={item} /></li>)}
    </ul>
  ) : <p className="text-muted">No evidence recorded.</p>;
}

function ReportEditForm({ report, saving, onSave, onCancel }: {
  report: IntelligenceReport;
  saving: boolean;
  onSave: (edits: ReportEdits) => void;
  onCancel: () => void;
}) {
  const [summary, setSummary] = useState(report.executive_summary.text);
  const [evidence, setEvidence] = useState<Partial<Record<BusinessField, string>>>({});
  const [risks, setRisks] = useState<Record<string, ReportRiskEdit>>({});
  const [assessments, setAssessments] = useState<Partial<Record<Dimension, {
    status: Assessment; explanation: string; evidence: string;
  }>>>({});
  const [validation, setValidation] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const values: ReportEdits["evidence"] = {};
    for (const [field, value] of Object.entries(evidence)) {
      const lines = value.split("\n").map((line) => line.trim()).filter(Boolean);
      if (lines.length > 12 || lines.some((line) => line.length > 600)) {
        setValidation("Enter up to 12 evidence entries of at most 600 characters per section.");
        return;
      }
      values[field as BusinessField] = lines;
    }
    const feasibility: ReportEdits["feasibility"] = {};
    for (const dimension of dimensions) {
      const edit = assessments[dimension];
      if (!edit) continue;
      const lines = edit.evidence.split("\n").map((line) => line.trim()).filter(Boolean);
      if (!edit.explanation.trim() || lines.length > 12 || lines.some((line) => line.length > 600)) {
        setValidation("Provide an explanation and up to 12 evidence entries of at most 600 characters per assessment.");
        return;
      }
      feasibility[dimension] = { ...edit, evidence: lines };
    }
    setValidation("");
    onSave({ executive_summary: summary.trim() || undefined, evidence: values, feasibility, risks });
  };

  return (
    <form onSubmit={submit} className="card intelligence-stack">
      <h3>Edit report draft</h3>
      <div className="form-row">
        <label htmlFor="report-summary">Executive summary</label>
        <textarea id="report-summary" className="form-textarea" maxLength={2000}
          required value={summary} onChange={(event) => setSummary(event.target.value)} />
      </div>
      <details>
        <summary>Additional business evidence</summary>
        <p className="text-muted">Enter one item per line. For metrics, use Metric | Baseline | Target.</p>
        <div className="intelligence-grid">
          {findings.map(([key, title]) => (
            <div key={key} className="form-row">
              <label htmlFor={`evidence-${key}`}>{title}</label>
              <textarea id={`evidence-${key}`} className="form-textarea" rows={2} maxLength={7211}
                value={evidence[key] ?? (report.business[key] ?? []).filter((item) =>
                  item.origin === "user_evidence").map((item) => item.text).join("\n")}
                onChange={(event) => {
                  const { value } = event.target;
                  setEvidence((prior) => ({ ...prior, [key]: value }));
                }} />
            </div>
          ))}
        </div>
      </details>
      <details>
        <summary>Feasibility assessments</summary>
        <div className="intelligence-grid">
          {dimensions.map((dimension) => {
            const existing = report.feasibility[dimension];
            const edit = assessments[dimension] ?? {
              status: existing.status, explanation: existing.explanation,
              evidence: existing.evidence.filter((item) => item.origin === "user_evidence").map((item) => item.text).join("\n"),
            };
            const saveChange = (change: Partial<typeof edit>) =>
              setAssessments((previous) => ({ ...previous, [dimension]: { ...edit, ...change } }));
            return (
              <fieldset key={dimension} className="intelligence-assessment">
                <legend>{dimension} feasibility</legend>
                <label htmlFor={`${dimension}-assessment`}>Assessment</label>
                <select id={`${dimension}-assessment`} className="form-select" value={edit.status}
                  onChange={(event) => saveChange({ status: event.target.value as Assessment })}>
                  {assessmentStatuses.map((status) => <option key={status} value={status}>{label(status)}</option>)}
                </select>
                <label htmlFor={`${dimension}-explanation`}>Explanation</label>
                <textarea id={`${dimension}-explanation`} className="form-textarea" rows={2} maxLength={2000}
                  value={edit.explanation} onChange={(event) => saveChange({ explanation: event.target.value })} />
                <label htmlFor={`${dimension}-evidence`}>Supporting evidence</label>
                <textarea id={`${dimension}-evidence`} className="form-textarea" rows={2} maxLength={7211}
                  value={edit.evidence} onChange={(event) => saveChange({ evidence: event.target.value })} />
              </fieldset>
            );
          })}
        </div>
      </details>
      {report.risks.length > 0 && (
        <details>
          <summary>Risk ownership and status</summary>
          <div className="intelligence-stack">
            {report.risks.map((risk) => {
              const edit = risks[risk.id] ?? { owner: risk.owner, status: risk.status };
              return (
                <fieldset key={risk.id} className="intelligence-grid">
                  <legend>{risk.id} · {risk.description}</legend>
                  <div className="form-row">
                    <label htmlFor={`owner-${risk.id}`}>Owner</label>
                    <input id={`owner-${risk.id}`} className="form-input" maxLength={600} value={edit.owner ?? ""}
                      onChange={(event) => setRisks({ ...risks, [risk.id]: { ...edit, owner: event.target.value || null } })} />
                  </div>
                  <div className="form-row">
                    <label htmlFor={`status-${risk.id}`}>Status</label>
                    <select id={`status-${risk.id}`} className="form-select" value={edit.status}
                      onChange={(event) => setRisks({ ...risks, [risk.id]: { ...edit, status: event.target.value as ReportRiskEdit["status"] } })}>
                      {riskStatuses.map((value) => <option key={value} value={value}>{value}</option>)}
                    </select>
                  </div>
                </fieldset>
              );
            })}
          </div>
        </details>
      )}
      {validation && <p role="alert" className="form-error">{validation}</p>}
      <div className="intake-actions">
        <button className="btn btn--primary" disabled={saving}>Save report draft</button>
        <button type="button" className="btn btn--ghost" onClick={onCancel} disabled={saving}>Cancel</button>
      </div>
    </form>
  );
}

function ReportSections({ report }: { report: IntelligenceReport }) {
  return (
    <>
      <section className="card intelligence-stack">
        <h3>Business analysis</h3>
        <div className="intelligence-grid">
          {findings.map(([key, title]) => <div key={key}><h4>{title}</h4><EvidenceList items={report.business[key] ?? []} /></div>)}
        </div>
      </section>
      <section className="card intelligence-stack">
        <h3>Feasibility</h3>
        <div className="intelligence-grid">
          {Object.entries(report.feasibility).map(([key, assessment]) => (
            <article key={key} className="intelligence-assessment">
              <h4>{key[0].toUpperCase() + key.slice(1)} feasibility</h4>
              <strong>{label(assessment.status)}</strong>
              <p>{assessment.explanation}</p>
              <h5>Supporting evidence</h5><EvidenceList items={assessment.evidence} />
              <h5>Missing information</h5><EvidenceList items={assessment.missing_information} />
              <details><summary>Risks, assumptions, and recommendations</summary>
                {assessment.risks.length ? <p>{assessment.risks.join(", ")}</p> : null}
                <EvidenceList items={[...assessment.assumptions, ...assessment.recommendations]} />
              </details>
            </article>
          ))}
        </div>
      </section>
      <section className="card intelligence-stack">
        <h3>Risk register</h3>
        {!report.risks.length && <p>No risks identified from the recorded evidence.</p>}
        {report.risks.map((risk) => (
          <article key={risk.id} className="intelligence-assessment">
            <h4>{risk.description}</h4>
            <p>{risk.id} · {risk.category} · {risk.status}</p>
            <p>Likelihood {risk.likelihood} · Impact {risk.impact} · Severity {risk.severity}</p>
            <p>{risk.rationale}</p>
            <p>{risk.owner ? `Owner ${risk.owner}` : "Owner unassigned"}</p>
            <h5>Mitigation</h5><EvidenceList items={[risk.mitigation]} />
            <details><summary>Evidence and related records</summary><EvidenceList items={risk.evidence} />
              <p>{risk.related.join(", ")}</p>
            </details>
          </article>
        ))}
      </section>
      <section className="card intelligence-stack">
        <h3>Dependency register</h3>
        {!report.dependencies.length && <p>No dependencies identified from the recorded evidence.</p>}
        {report.dependencies.map((dependency) => (
          <article key={dependency.id} className="intelligence-assessment">
            <h4>{dependency.name}</h4>
            <p>{label(dependency.kind)} · {dependency.confirmed ? "Confirmed" : "Inferred"}</p>
            <p>{dependency.impact}</p>
            <EvidenceList items={[dependency.evidence]} />
          </article>
        ))}
      </section>
      <section className="card intelligence-stack">
        <h3>Constraints, assumptions, and missing information</h3>
        <div className="intelligence-grid">
          <div><h4>Constraints</h4><EvidenceList items={report.constraints} /></div>
          <div><h4>Assumptions</h4><EvidenceList items={report.assumptions} /></div>
          <div><h4>Missing information</h4><EvidenceList items={report.missing_information} /></div>
          <div><h4>Recommendations</h4><EvidenceList items={report.recommendations} /></div>
        </div>
        <details><summary>Related requirements and decisions</summary><EvidenceList items={report.context_evidence} /></details>
      </section>
    </>
  );
}

export function IntelligencePage({ projectId, onOpenIntake, onOpenRequirements }: {
  projectId: number;
  onOpenIntake: () => void;
  onOpenRequirements: () => void;
}) {
  const [{ busy, error }, run] = useApi();
  const [history, setHistory] = useState<ReportHistory>();
  const [report, setReport] = useState<IntelligenceReport>();
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState("");
  const [useAI, setUseAI] = useState(false);
  const latestVersion = history?.reports[0]?.version ?? 0;
  const isLatest = report?.version === latestVersion;

  const refresh = async () => {
    const versions = await reports.history(projectId);
    const latest = versions.reports[0];
    const data = latest ? await reports.read(projectId, latest.version) : undefined;
    setHistory(versions);
    setReport(data);
  };

  useEffect(() => {
    void run(refresh);
    // StageContent remounts on project selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, run]);

  const apply = async (operation: () => Promise<IntelligenceReport>) => {
    const updated = await run(operation);
    if (updated) {
      setEditing(false);
      setNote("");
      setReport(updated);
      setHistory((existing) => existing && ({
        ...existing,
        approved_report_version: updated.status === "APPROVED" ? updated.version : existing.approved_report_version,
        reports: [updated, ...existing.reports],
      }));
    }
  };

  const selectVersion = async (version: number) => {
    const selected = await run(() => reports.read(projectId, version));
    if (selected) {
      setReport(selected);
      setEditing(false);
      setNote("");
    }
  };

  if (!history && busy) return <Loading label="Loading project intelligence…" />;

  return (
    <div className="intelligence-stack">
      <section className="card intelligence-stack">
        <div className="card__header card__header--split">
          <div><h2 className="card__title">Project Intelligence Report</h2>
            <p>{report?.project_name ?? `Project #${projectId}`}</p></div>
          {report && <StatusBadge status={report.status.toLowerCase()} />}
        </div>
        {error && <ErrorDisplay error={error} />}
        {error && <button type="button" className="btn btn--secondary" onClick={() => void run(refresh)}>Reload report</button>}
        {history && history.confirmed_intake_version === null && (
          <><p>Confirm the project intake to generate a report.</p>
            <button type="button" className="btn btn--secondary" onClick={onOpenIntake}>Open project intake</button></>
        )}
        {report && (
          <>
            <p>Confirmed intake v{report.intake_version} · Report v{report.version}</p>
            <p><strong>Overall assessment</strong> · {label(report.overall)}</p>
            <p>{report.overall_reason}</p>
            <EvidenceList items={[report.executive_summary]} />
            {report.outdated && <p role="status">Outdated. Current confirmed intake is v{history?.confirmed_intake_version}.</p>}
            {report.ai_status !== "completed" && report.ai_status !== "not_requested" && (
              <p role="status">AI assistance {report.ai_status}. The report uses confirmed evidence and assessment rules.</p>
            )}
            {report.review_note && <p>Review note · {report.review_note}</p>}
            {report.reviewer && <p>Reviewed by {report.reviewer}</p>}
          </>
        )}
        {history?.confirmed_intake_version && !editing && (
          <div className="intake-actions">
            {(!report || (isLatest && (report.outdated || report.status !== "IN_REVIEW"))) && (
              <>
                <label><input type="checkbox" checked={useAI} onChange={(event) => setUseAI(event.target.checked)} /> Include AI advice</label>
                <button type="button" className="btn btn--primary" disabled={busy}
                  onClick={() => void apply(() => reports.generate(projectId, latestVersion, useAI))}>
                  {report ? "Generate new draft" : "Generate intelligence report"}
                </button>
              </>
            )}
            {history.approved_report_version !== null && (
              <button type="button" className="btn btn--secondary" disabled={busy} onClick={onOpenRequirements}>Open Requirements</button>
            )}
          </div>
        )}
        {history && history.reports.length > 0 && (
          <div className="form-row">
            <label htmlFor="intelligence-versions">Version history</label>
            <select id="intelligence-versions" className="form-select" value={report?.version ?? ""} disabled={busy || editing}
              onChange={(event) => void selectVersion(Number(event.target.value))}>
              {history.reports.map((item) => <option key={item.version} value={item.version}>
                v{item.version} · {label(item.status)} · Intake v{item.intake_version}
              </option>)}
            </select>
            {history.reports.length >= 25 && (
              <button type="button" className="btn btn--ghost" disabled={busy || editing} onClick={async () => {
                const older = await run(() => reports.history(projectId, history.reports.length));
                if (older?.reports.length) setHistory({ ...history, reports: [...history.reports, ...older.reports] });
              }}>Load older versions</button>
            )}
          </div>
        )}
      </section>
      {busy && <p role="status">Working on report…</p>}
      {report?.change_impact.length ? (
        <section className="card intelligence-stack">
          <h3>Intake change impact</h3>
          <ul className="intelligence-evidence">
            {report.change_impact.map((impact) => (
              <li key={impact.field}><strong>{label(impact.field)}</strong> · Affects {impact.affects.join(", ")}
                {impact.added.length > 0 && <small>Added · {impact.added.join(", ")}</small>}
                {impact.removed.length > 0 && <small>Removed · {impact.removed.join(", ")}</small>}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {report && editing && <ReportEditForm key={report.version} report={report} saving={busy}
        onCancel={() => setEditing(false)} onSave={(edits) => void apply(() => reports.edit(projectId, report.version, edits))} />}
      {report && isLatest && !report.outdated && !editing && (
        <section className="card intelligence-stack">
          <h3>Review and approval</h3>
          {(report.status === "DRAFT" || report.status === "IN_REVIEW") && (
            <div className="form-row">
              <label htmlFor="report-review-note">Review notes</label>
              <textarea id="report-review-note" className="form-textarea" rows={2} maxLength={2000}
                value={note} onChange={(event) => setNote(event.target.value)} />
            </div>
          )}
          <div className="intake-actions">
            {(report.status === "DRAFT" || report.status === "REJECTED") && (
              <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => setEditing(true)}>Edit report</button>
            )}
            {report.status === "DRAFT" && <button type="button" className="btn btn--primary" disabled={busy}
              onClick={() => void apply(() => reports.review(projectId, report.version, "submit", note))}>Submit for review</button>}
            {report.status === "IN_REVIEW" && (
              <>
                <button type="button" className="btn btn--primary" disabled={busy}
                  onClick={() => void apply(() => reports.review(projectId, report.version, "approve", note))}>Approve report</button>
                <button type="button" className="btn btn--secondary" disabled={busy || !note.trim()}
                  onClick={() => void apply(() => reports.review(projectId, report.version, "reject", note))}>Reject report</button>
              </>
            )}
          </div>
        </section>
      )}
      {report && <ReportSections report={report} />}
    </div>
  );
}
