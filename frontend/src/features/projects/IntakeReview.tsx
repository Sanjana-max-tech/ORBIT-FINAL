import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError, intakeFieldLabels, orbitApi, type IntakeField, type IntakeFields,
  type IntakeQuestion, type IntakeSnapshot, type IntakeValue,
} from "../../api";
import { useApi } from "../../hooks/useApi";

const fields = Object.keys(intakeFieldLabels) as IntakeField[];
const singleFields: Partial<Record<IntakeField, number>> = {
  name: 150, project_type: 100, domain: 120, business_problem: 600,
};
const originLabels: Record<IntakeValue["origin"], string> = {
  user_explicit: "From your brief",
  user_confirmed: "User confirmed",
  ai_inferred: "AI suggestion",
  system_default: "System suggestion",
};
const analysisMessages: Record<IntakeSnapshot["analysis_status"], string> = {
  pending: "Your draft is saved. Run analysis to get suggestions from the configured provider.",
  completed: "Analysis finished. Review the suggestions and confirm the details you want to use.",
  timeout: "Analysis timed out. You can retry or finish the brief manually.",
  invalid: "The provider returned an invalid analysis. You can retry or finish the brief manually.",
  unavailable: "The AI provider is unavailable. You can retry or finish the brief manually.",
};
const readinessLabels: Record<IntakeSnapshot["readiness"], string> = {
  READY: "Ready",
  READY_WITH_ASSUMPTIONS: "Ready with assumptions",
  BLOCKED: "Blocked",
};

function QuestionCard({ question, disabled, onAction }: {
  question: IntakeQuestion;
  disabled: boolean;
  onAction: (action: "answer" | "defer" | "reopen", answer?: string) => void;
}) {
  const [answer, setAnswer] = useState("");
  const conflict = question.id === "offline_cloud" || question.id === "technology_conflict";
  return (
    <li className="intake-question">
      <strong>{question.question}</strong>
      <small>{question.priority} · {question.status}</small>
      {question.answer && <p>{question.answer}</p>}
      {question.status === "open" && !conflict && (
        <form onSubmit={(event) => { event.preventDefault(); onAction("answer", answer.trim()); }}>
          <label htmlFor={`intake-answer-${question.id}`}>Answer</label>
          <textarea id={`intake-answer-${question.id}`} className="form-textarea" rows={2}
            maxLength={600} value={answer} onChange={(event) => setAnswer(event.target.value)} disabled={disabled} />
          <div className="intake-actions">
            <button className="btn btn--secondary btn--sm" disabled={disabled || !answer.trim()}>Save answer</button>
            {question.priority !== "critical" && (
              <button type="button" className="btn btn--ghost btn--sm" disabled={disabled}
                onClick={() => onAction("defer")}>Defer</button>
            )}
          </div>
        </form>
      )}
      {(question.status === "answered" || question.status === "deferred") && !disabled && (
        <button type="button" className="btn btn--ghost btn--sm" onClick={() => onAction("reopen")}>Reopen</button>
      )}
    </li>
  );
}

function SummaryEditor({ snapshot, disabled, onSave, onCancel }: {
  snapshot: IntakeSnapshot;
  disabled: boolean;
  onSave: (fields: IntakeFields) => void;
  onCancel: () => void;
}) {
  const [changes, setChanges] = useState<Partial<Record<IntakeField, string>>>({});
  const [validation, setValidation] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const updated: IntakeFields = {};
    for (const field of fields) {
      const value = changes[field];
      if (value === undefined) continue;
      const entries = (singleFields[field] ? [value] : value.split("\n")).map((entry) => entry.trim()).filter(Boolean);
      if (entries.length > 20 || entries.some((entry) => entry.length > (singleFields[field] ?? 600))) {
        setValidation(`${intakeFieldLabels[field]} exceeds the allowed length or number of entries.`);
        return;
      }
      updated[field] = entries;
    }
    setValidation("");
    onSave(updated);
  };
  return (
    <form onSubmit={submit}>
      <p className="text-muted">Enter one item per line in list fields. Use the summary to accept or reject suggestions.</p>
      <div className="intake-fields">
        {fields.filter((field) => field !== "technology_recommendations").map((field) => {
          const value = changes[field] ?? (snapshot.fields[field] ?? [])
            .filter((item) => item.origin !== "ai_inferred").map((item) => item.text).join("\n");
          const common = {
            id: "intake-edit-" + field,
            value,
            disabled,
            onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
              const input = event.target.value;
              setChanges((previous) => ({ ...previous, [field]: input }));
            },
          };
          return (
            <div key={field} className="form-row">
              <label htmlFor={common.id}>{intakeFieldLabels[field]}</label>
              {singleFields[field] ? (
                <input {...common} className="form-input" maxLength={singleFields[field]} required={field === "name"} />
              ) : (
                <textarea {...common} className="form-textarea" rows={2} maxLength={12019} />
              )}
            </div>
          );
        })}
      </div>
      {validation && <p role="alert" className="form-error">{validation}</p>}
      <div className="intake-actions">
        <button className="btn btn--primary btn--sm" disabled={disabled}>Save draft</button>
        <button type="button" className="btn btn--ghost btn--sm" disabled={disabled} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

export function IntakeReview({ projectId, onConfirmed, onContinue, onIntelligence }: {
  projectId: number;
  onConfirmed: () => void;
  onContinue: () => void;
  onIntelligence: () => void;
}) {
  const [{ busy, error }, run] = useApi();
  const [current, setCurrent] = useState<IntakeSnapshot>();
  const [editing, setEditing] = useState(false);
  const [history, setHistory] = useState<IntakeSnapshot[]>([]);
  const [moreHistory, setMoreHistory] = useState(false);
  const [historical, setHistorical] = useState<IntakeSnapshot>();

  const read = () => orbitApi.intake(projectId).catch((failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 404) return undefined;
    throw failure;
  });

  useEffect(() => {
    let active = true;
    void run(read).then((snapshot) => { if (active) setCurrent(snapshot); });
    return () => { active = false; };
    // The parent remounts this view when the project changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, run]);

  const update = async (work: () => Promise<IntakeSnapshot>) => {
    const result = await run(work);
    if (result) {
      setCurrent(result);
      setHistory([]);
      setHistorical(undefined);
      setEditing(false);
    }
    return result;
  };

  const loadHistory = async (before?: number) => {
    const revisions = await run(() => orbitApi.intakeHistory(projectId, before));
    if (revisions) {
      setHistory((previous) => before ? [...previous, ...revisions] : revisions);
      setMoreHistory(revisions.length === 20);
    }
  };

  if (!current) {
    if (error) return <p className="form-error" role="alert">{error.message}</p>;
    return busy ? <p role="status">Loading intake…</p> : null;
  }
  const snapshot = historical ?? current;
  const { version } = current;
  const editable = !historical && !editing;
  const disabled = busy || !editable;
  const report = (values: string[]) => (
    <ul className="intake-list">{values.map((value, index) => <li key={index}>{value}</li>)}</ul>
  );

  return (
    <section className="card intake-review" aria-labelledby="intake-heading">
      <div className="card__header card__header--split">
        <div>
          <h3 id="intake-heading" className="card__title">Project Intake</h3>
          <p className="card__subtitle">
            {snapshot.mode === "quick" ? "Quick Build" : "Professional Build"} · Version {snapshot.version} · {snapshot.state}
          </p>
        </div>
        <span className={`badge ${snapshot.readiness === "BLOCKED" ? "badge--amber" : "badge--green"}`}>
          {readinessLabels[snapshot.readiness]}
        </span>
      </div>

      {error && (
        <p className="form-error" role="alert">
          {error.message}{" "}
          {error.status === 409 && (
            <button className="btn btn--ghost btn--sm" onClick={async () => {
              const latest = await run(read);
              if (latest) {
                setCurrent(latest);
                setEditing(false);
              }
            }}>Reload intake</button>
          )}
        </p>
      )}
      {busy && <p role="status">Working on intake…</p>}

      <div className="intake-columns">
        <div>
          <h4>Project brief and clarifications</h4>
          <details open={snapshot.state !== "CONFIRMED"}>
            <summary>Original description</summary>
            <p className="intake-original">{snapshot.original_description}</p>
          </details>
          <p className="text-muted">{analysisMessages[snapshot.analysis_status]}</p>
          {snapshot.state === "DRAFT" && snapshot.analysis_status !== "completed" && editable && (
            <button type="button" className="btn btn--secondary btn--sm" disabled={disabled}
              onClick={() => void update(() => orbitApi.analyzeIntake(projectId, version))}>
              {snapshot.analysis_status === "pending" ? "Analyze idea" : "Retry analysis"}
            </button>
          )}
          {snapshot.questions.length > 0 && (
            <ul className="intake-questions">
              {snapshot.questions.map((question) => (
                <QuestionCard key={`${snapshot.version}-${question.id}`} question={question}
                  disabled={disabled || snapshot.state === "CONFIRMED"}
                  onAction={(action, answer) =>
                    void update(() => orbitApi.answerIntake(projectId, version, question.id, action, answer))} />
              ))}
            </ul>
          )}
        </div>

        <div>
          <h4>Intake summary</h4>
          {editing ? (
            <SummaryEditor key={version} snapshot={snapshot} disabled={busy}
              onCancel={() => setEditing(false)} onSave={(updated) =>
                void update(() => orbitApi.editIntake(projectId, version, updated))} />
          ) : (
            <dl className="intake-summary">
              {fields.filter((field) => snapshot.fields[field]?.length).map((field) => (
                <div key={field}>
                  <dt>{intakeFieldLabels[field]}</dt>
                  {snapshot.fields[field]?.map((item) => (
                    <dd key={item.text}>
                      <span>{item.text}</span>
                      <small>{originLabels[item.origin]}{item.evidence && ` · ${item.evidence}`}</small>
                      {(item.origin === "ai_inferred" || (["technology_recommendations", "assumptions"].includes(field) && item.origin === "system_default")) &&
                       snapshot.state !== "CONFIRMED" && editable && (
                        <div className="intake-actions">
                          <button type="button" className="btn btn--secondary btn--sm" disabled={disabled}
                            onClick={() => void update(() => orbitApi.decideIntakeSuggestion(projectId, version, field, item.text, "accept"))}>
                            Accept
                          </button>
                          <button type="button" className="btn btn--ghost btn--sm" disabled={disabled}
                            onClick={() => void update(() => orbitApi.decideIntakeSuggestion(projectId, version, field, item.text, "reject"))}>
                            Reject
                          </button>
                        </div>
                      )}
                    </dd>
                  ))}
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>
      <details>
        <summary>Complexity · {snapshot.complexity}</summary>
        {report(snapshot.complexity_factors)}
        {snapshot.risks.length > 0 && report(snapshot.risks)}
      </details>
      {snapshot.advisory_issues.length > 0 && (
        <details><summary>AI issues to review</summary>{report(snapshot.advisory_issues)}</details>
      )}
      <div>
        <h4>Readiness</h4>
        {report(snapshot.reasons)}
        {snapshot.deferred_assumptions.length > 0 && <details><summary>Deferred assumptions</summary>{report(snapshot.deferred_assumptions)}</details>}
      </div>

      <div className="intake-actions">
        {historical ? (
          <button type="button" className="btn btn--secondary" onClick={() => setHistorical(undefined)}>Return to current version</button>
        ) : !editing && (
          <>
            <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => setEditing(true)}>Edit details</button>
            {snapshot.state === "DRAFT" && (
              <button type="button" className="btn btn--primary" disabled={busy}
                onClick={() => void update(() => orbitApi.reviewIntake(projectId, version))}>Review intake</button>
            )}
            {snapshot.state === "REVIEW" && (
              <button type="button" className="btn btn--primary" disabled={busy || snapshot.readiness === "BLOCKED"}
                onClick={async () => {
                  if (await update(() => orbitApi.confirmIntake(projectId, version))) onConfirmed();
                }}>Confirm intake</button>
            )}
            {snapshot.confirmed_version !== null && (
              <button type="button" className="btn btn--primary" disabled={busy} onClick={onContinue}>
                {snapshot.state === "CONFIRMED" ? "Continue to Requirements" : `Continue with confirmed v${snapshot.confirmed_version}`}
              </button>
            )}
            {snapshot.confirmed_version !== null && (
              <button type="button" className="btn btn--secondary" disabled={busy}
                onClick={onIntelligence}>Open Intelligence Report</button>
            )}
            <button type="button" className="btn btn--ghost" disabled={busy} onClick={() => void loadHistory()}>Version history</button>
          </>
        )}
      </div>
      {history.length > 0 && !editing && (
        <div className="intake-actions" aria-label="Intake version history">
          {history.map((revision) => (
            <button type="button" className="btn btn--ghost btn--sm" key={revision.version}
              aria-pressed={revision.version === snapshot.version}
              onClick={() => setHistorical(revision.version === current.version ? undefined : revision)}>
              v{revision.version} · {revision.state}
            </button>
          ))}
          {moreHistory && <button className="btn btn--ghost btn--sm" disabled={busy} onClick={() =>
            void loadHistory(history[history.length - 1].version)}>Older versions</button>}
        </div>
      )}
    </section>
  );
}
