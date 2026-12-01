import { useEffect, useId, useState } from "react";
import type { AcceptanceCriteriaDraft } from "../../api";

type JsonRecord = Record<string, unknown>;
export type Criterion = { description: string; basis: string; validation_feedback?: string };

function asRecords(value: unknown): JsonRecord[] {
  return Array.isArray(value)
    ? value.filter((item): item is JsonRecord => typeof item === "object" && item !== null && !Array.isArray(item))
    : [];
}

function asText(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function criterionFeedback(value: string): string {
  if (/\b(?:good|easy|simple|user[- ]friendly|fast|quick|promptly|efficient|properly|appropriately|reasonable|seamlessly|robustly|as needed|etc\.?|and so on)\b/i.test(value)) {
    return "Replace vague wording with a result that can be observed and checked.";
  }
  if (!/\b(?:display\w*|show\w*|return\w*|save\w*|store\w*|create\w*|update\w*|delete\w*|remove\w*|send\w*|receive\w*|record\w*|calculate\w*|assign\w*|export\w*|download\w*|appear\w*|list\w*|contain\w*|include\w*|prevent\w*|reject\w*|allow\w*|block\w*|remain\w*|change\w*|confirm\w*|submit\w*|open\w*|close\w*|authenticat\w*|register\w*|enroll\w*|process\w*|complete\w*|mark\w*|set\w*|navigate\w*|access\w*|log\s+in|login|visible|accessible|available|can\s+(?:view|see|open|submit|create|edit|delete|download|export|select|register|sign|book|search|filter|access|log\s+in|navigate|choose|upload|manage|add|remove|browse)\w*)\b/i.test(value)) {
    return "Name an observable result, such as what the system displays, saves, returns, or changes.";
  }
  return "";
}

export function RequirementCriteriaEditor({
  requirement,
  canEdit,
  allowEmpty = false,
  busy,
  onGenerate,
  onSave,
  onResolveQuestion,
}: {
  requirement: JsonRecord;
  canEdit: boolean;
  allowEmpty?: boolean;
  busy: boolean;
  onGenerate: (requirementCode: string) => Promise<AcceptanceCriteriaDraft | undefined>;
  onSave: (requirement: JsonRecord, criteria: Criterion[], note: string) => Promise<boolean>;
  onResolveQuestion: (question: string) => void;
}) {
  const requirementCode = asText(requirement.requirement_id);
  const editorId = useId();
  const savedCriteria = asRecords(requirement.acceptance_criteria).map((item) => ({
    description: asText(item.description),
    basis: asText(item.basis) || "reviewer_defined",
  })).filter((item) => item.description);
  const [editing, setEditing] = useState(false);
  const [criteria, setCriteria] = useState<Criterion[]>(savedCriteria);
  const [generated, setGenerated] = useState<Criterion[]>([]);
  const [questions, setQuestions] = useState<string[]>([]);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    if (!editing) setCriteria(savedCriteria);
    // Refresh accepted server values after a successful specification revision.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(requirement.acceptance_criteria), editing]);

  const generate = async () => {
    setGenerating(true);
    const result = await onGenerate(requirementCode);
    if (result) {
      setGenerated((current) => {
        const known = new Set([...criteria, ...current].map((item) => item.description.trim().toLocaleLowerCase()));
        return [...current, ...result.criteria.filter((item) => !known.has(item.description.trim().toLocaleLowerCase()))];
      });
      setQuestions(result.clarification_questions);
      setEditing(true);
    }
    setGenerating(false);
  };

  const save = async (acceptDrafts: boolean) => {
    const next = acceptDrafts ? [...criteria, ...generated] : criteria;
    const succeeded = await onSave(requirement, next, `Reviewed acceptance criteria for ${requirementCode}.`);
    if (succeeded) {
      setCriteria(next);
      setGenerated([]);
      setQuestions([]);
      setEditing(false);
    }
  };

  return (
    <div className="acceptance-criteria-editor" data-criteria-for={requirementCode || undefined}>
      <strong>Acceptance criteria</strong>
      {!editing || !canEdit ? (
        <>
          {savedCriteria.length ? (
            <ul>{savedCriteria.map((item, index) => (
              <li key={`${item.description}-${index}`}>
                {item.description}
                {criterionFeedback(item.description) && <small className="text-danger"> — {criterionFeedback(item.description)}</small>}
              </li>
            ))}</ul>
          ) : <p className="text-danger text-sm">No criteria saved. Add criteria before approving this specification.</p>}
          {canEdit && (
            <div className="inline-form__actions">
              <button data-edit-criteria type="button" className="btn btn--sm" onClick={() => setEditing(true)}>Edit criteria</button>
              {asText(requirement.priority) !== "low" && (
                <button type="button" className="btn btn--secondary btn--sm" disabled={busy || generating} onClick={() => void generate()}>
                  {generating ? "Generating drafts…" : "Generate Missing Criteria"}
                </button>
              )}
            </div>
          )}
        </>
      ) : (
        <div className="inline-form">
          {criteria.map((item, index) => (
            <div className="form-field" key={`saved-${index}`}>
              <label className="inline-form__label" htmlFor={`${editorId}-criterion-${index}`}>
                {item.basis === "reviewer_defined" ? "Reviewer criterion" : `Criterion ${index + 1}`}
              </label>
              <textarea id={`${editorId}-criterion-${index}`} className="inline-form__textarea" rows={2} required
                value={item.description} onChange={(event) => setCriteria((current) => current.map((value, at) => at === index ? { ...value, description: event.target.value } : value))} />
              {criterionFeedback(item.description) && <small className="text-danger">{criterionFeedback(item.description)}</small>}
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setCriteria((current) => current.filter((_, at) => at !== index))}>Remove criterion</button>
            </div>
          ))}
          {generated.map((item, index) => (
            <div className="form-field" key={`draft-${index}`}>
              <label className="inline-form__label" htmlFor={`${editorId}-draft-${index}`}>AI generated draft (not accepted)</label>
              <textarea id={`${editorId}-draft-${index}`} className="inline-form__textarea" rows={2} required
                value={item.description} onChange={(event) => setGenerated((current) => current.map((value, at) => at === index ? { ...value, description: event.target.value } : value))} />
              {criterionFeedback(item.description) && <small className="text-danger">{criterionFeedback(item.description)}</small>}
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setGenerated((current) => current.filter((_, at) => at !== index))}>Remove draft</button>
            </div>
          ))}
          {questions.length > 0 && (
            <div className="validation-panel">
              <strong>More information is needed before drafting these criteria:</strong>
              <ul>{questions.map((question, index) => <li key={index}>{question}</li>)}</ul>
              <button type="button" className="btn btn--secondary btn--sm" onClick={() => onResolveQuestion(questions[0])}>Answer in Clarifications</button>
            </div>
          )}
          <div className="inline-form__actions">
            <button type="button" className="btn btn--sm" onClick={() => setCriteria((current) => [...current, { description: "", basis: "reviewer_defined" }])}>Add criterion</button>
            {asText(requirement.priority) !== "low" && (
              <button type="button" className="btn btn--secondary btn--sm" disabled={busy || generating} onClick={() => void generate()}>
                {generating ? "Generating drafts…" : "Generate Missing Criteria"}
              </button>
            )}
            <button type="button" className="btn btn--primary btn--sm" disabled={busy || generating || (!allowEmpty && !criteria.length) || criteria.some((item) => !item.description.trim())} onClick={() => void save(false)}>Save changes</button>
            {generated.length > 0 && <button type="button" className="btn btn--success btn--sm" disabled={busy || generating || [...criteria, ...generated].some((item) => !item.description.trim())} onClick={() => void save(true)}>Accept generated criteria and save</button>}
            <button type="button" className="btn btn--ghost btn--sm" disabled={busy || generating} onClick={() => { setEditing(false); setGenerated([]); setQuestions([]); }}>Cancel</button>
          </div>
          <p className="text-muted text-sm">Generated criteria stay as drafts until you accept and save them. ORBIT does not require numeric thresholds.</p>
        </div>
      )}
    </div>
  );
}
