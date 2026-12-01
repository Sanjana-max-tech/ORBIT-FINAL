import { FormEvent, useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  orbitApi,
  type AcceptanceCriteriaDraft,
  type SpecificationStatus,
  type SpecificationSuggestionDecision,
  type SpecificationVersion,
} from "../../api";
import { RequirementCriteriaEditor, type Criterion } from "../requirements/RequirementCriteriaEditor";
import type { Stage } from "../../app/StageNavigation";
import { useApi } from "../../hooks/useApi";
import { ConfirmationDialog, Empty, ErrorDisplay, FormField, List, StatusBadge } from "../../components/index";
import { ContextInspector } from "../../components/ContextInspector";

type Props = { projectId: number; onNavigateStage?: (stage: Stage) => void };

// Which actions are valid for each status
type Action = "submit" | "approve" | "reject";

const ALLOWED: Partial<Record<SpecificationStatus, readonly Action[]>> = {
  draft: ["submit"],
  updated_draft: ["submit"],
  submitted_for_review: ["approve", "reject"],
  approved: [],
  superseded: [],
  completed: [],
  rejected: [],
  pending_review: [],
};

type JsonRecord = Record<string, unknown>;
type ReviewDecision = "accepted" | "rejected";

function asRecord(value: unknown): JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as JsonRecord)
    : {};
}

function asRecords(value: unknown): JsonRecord[] {
  return Array.isArray(value)
    ? value.filter((item): item is JsonRecord => typeof item === "object" && item !== null && !Array.isArray(item))
    : [];
}

function asText(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function normalizeApiError(value: unknown): ApiError {
  if (value instanceof ApiError) return value;
  return new ApiError(0, value instanceof Error ? value.message : "Unable to load prioritized questions.");
}

function describeItems(value: unknown): string[] {
  if (typeof value === "string") return value.trim() ? [value.trim()] : [];
  if (!Array.isArray(value)) return [];

  return value
    .map((item) => {
      if (typeof item === "string") return item.trim();
      const record = asRecord(item);
      const name = asText(record.name || record.title);
      const description = asText(record.description);
      if (name && description && name !== description) return `${name}: ${description}`;
      return name || description || asText(record.question);
    })
    .filter(Boolean);
}

function criteriaFor(value: unknown): string[] {
  return describeItems(value);
}

function editedRequirement(
  candidate: JsonRecord,
  title: string,
  description: string,
  acceptanceCriteria: string[],
): JsonRecord {
  const suggestionId = asText(candidate.suggestion_id);
  return {
    title,
    description,
    category: asText(candidate.category) || "unclassified",
    priority: asText(candidate.priority) || "medium",
    requirement_kind: asText(candidate.requirement_kind) || "REQ",
    confidence: typeof candidate.confidence === "number" ? candidate.confidence : null,
    source_text: asText(candidate.source_text) || description,
    origin: "confirmed_after_clarification",
    acceptance_criteria: acceptanceCriteria.map((criterion) => ({
      description: criterion,
      basis: "reviewer_defined",
    })),
    dependencies: [],
    workflow_ids: [],
    validation_status: "draft",
    confirmation_note: `Edited from recommendation ${suggestionId} by the reviewer.`,
  };
}

function SuggestionReviewCard({
  candidate,
  label,
  decision,
  canEdit,
  busy,
  onDecision,
  onSaveEdit,
}: {
  candidate: JsonRecord;
  label: string;
  decision?: ReviewDecision;
  canEdit: boolean;
  busy: boolean;
  onDecision: (decision: ReviewDecision) => void;
  onSaveEdit: (title: string, description: string, acceptanceCriteria: string[]) => void;
}) {
  const id = useId().replaceAll(":", "");
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(asText(candidate.title));
  const [description, setDescription] = useState(asText(candidate.description));
  const [criteriaText, setCriteriaText] = useState(criteriaFor(candidate.acceptance_criteria).join("\n"));
  const suggestionId = asText(candidate.suggestion_id);
  const rationale = asText(candidate.rationale);
  const needsCriteria = asText(candidate.requirement_kind) === "FR";

  const submitEdit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const acceptanceCriteria = criteriaText.split("\n").map((item) => item.trim()).filter(Boolean);
    onSaveEdit(title.trim(), description.trim(), acceptanceCriteria);
    setEditing(false);
  };

  return (
    <article className="specification-candidate">
      <div className="specification-candidate__header">
        <div>
          <p className="specification-candidate__kind">{label}</p>
          <h4>{asText(candidate.title) || "Untitled suggestion"}</h4>
        </div>
        {decision && <StatusBadge status={decision} />}
      </div>
      <p>{asText(candidate.description)}</p>
      {rationale && <p className="text-muted text-sm">{rationale}</p>}

      {!suggestionId && <p className="text-danger text-sm">This suggestion has no decision ID and cannot be reviewed.</p>}

      {editing ? (
        <form className="inline-form" onSubmit={submitEdit}>
          <FormField label="Edited requirement title" htmlFor={`${id}-title`}>
            <input id={`${id}-title`} value={title} onChange={(event) => setTitle(event.target.value)} required />
          </FormField>
          <FormField label="Edited requirement description" htmlFor={`${id}-description`}>
            <textarea
              id={`${id}-description`}
              className="inline-form__textarea"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              rows={3}
              required
            />
          </FormField>
          <FormField
            label="Measurable acceptance criteria (one per line)"
            htmlFor={`${id}-criteria`}
            hint={needsCriteria ? "Required for functional requirements before approval." : undefined}
          >
            <textarea
              id={`${id}-criteria`}
              className="inline-form__textarea"
              value={criteriaText}
              onChange={(event) => setCriteriaText(event.target.value)}
              rows={3}
              required={needsCriteria}
            />
          </FormField>
          <div className="inline-form__actions">
            <button className="btn btn--primary btn--sm" type="submit" disabled={busy || !suggestionId}>
              Save edited requirement
            </button>
            <button className="btn btn--ghost btn--sm" type="button" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
          <p className="text-muted text-sm">Saving an edit rejects the original suggestion and records your edited requirement.</p>
        </form>
      ) : canEdit && suggestionId ? (
        <div className="inline-form__actions">
          <button
            className="btn btn--success btn--sm"
            type="button"
            aria-pressed={decision === "accepted"}
            onClick={() => onDecision("accepted")}
          >
            Accept
          </button>
          <button
            className="btn btn--danger btn--sm"
            type="button"
            aria-pressed={decision === "rejected"}
            onClick={() => onDecision("rejected")}
          >
            Reject
          </button>
          <button className="btn btn--ghost btn--sm" type="button" onClick={() => setEditing(true)}>
            Edit
          </button>
        </div>
      ) : null}
    </article>
  );
}

function RejectForm({
  onReject,
  onCancel,
  busy,
}: {
  onReject: (note: string) => void;
  onCancel: () => void;
  busy: boolean;
}) {
  const [note, setNote] = useState("");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (note.trim()) onReject(note.trim());
  };
  return (
    <form className="inline-form" onSubmit={submit}>
      <label className="inline-form__label" htmlFor="reject-note">
        Rejection note (required)
      </label>
      <textarea
        id="reject-note"
        className="inline-form__textarea"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        required
      />
      <div className="inline-form__actions">
        <button className="btn btn--danger btn--sm" type="submit" disabled={busy || !note.trim()}>
          {busy ? "Rejecting…" : "Confirm rejection"}
        </button>
        <button className="btn btn--ghost btn--sm" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function SpecificationDetails({
  specification,
  requirements: requirementValues,
  canEditCriteria,
  busy,
  onGenerateCriteria,
  onSaveCriteria,
  onResolveInformation,
}: {
  specification: JsonRecord;
  requirements?: JsonRecord[];
  canEditCriteria: boolean;
  busy: boolean;
  onGenerateCriteria: (requirementCode: string) => Promise<AcceptanceCriteriaDraft | undefined>;
  onSaveCriteria: (requirement: JsonRecord, criteria: Criterion[], note: string) => Promise<boolean>;
  onResolveInformation?: (value: string) => void;
}) {
  const overview = asRecord(specification.project_overview);
  const requirements = requirementValues || asRecords(specification.requirements);
  const roles = describeItems(specification.user_roles);
  const workflows = describeItems(specification.workflows);
  const objectives = describeItems(overview.business_objectives);
  const questions = describeItems(specification.open_questions);
  const answeredClarifications = asRecords(specification.clarification_answers)
    .map((item) => ({ id: item.clarification_id, question: asText(item.question), answer: asText(item.answer) }))
    .filter((item) => item.question && item.answer);
  const missingInformation = describeItems(specification.missing_information);
  const criticalMissing = describeItems(specification.critical_missing_information);
  const technicalSections = Object.entries(asRecord(specification.technical_specification))
    .flatMap(([name, values]) => describeItems(values).map((description) => ({ name, description })));
  const sectionId = useId();
  const sections = [
    { key: "overview", label: "Overview", visible: true },
    { key: "requirements", label: "Requirements", visible: true },
    { key: "technical", label: "Technical constraints", visible: technicalSections.length > 0 },
    { key: "answers", label: "Clarification answers", visible: answeredClarifications.length > 0 },
    { key: "open", label: "Open items", visible: criticalMissing.length + missingInformation.length + questions.length > 0 },
  ];

  return (
    <section className="specification-details" aria-label="Specification contents">
      <nav className="obsidian-document-nav" aria-label="Specification sections">
        {sections.filter((section) => section.visible).map((section) => (
          <a key={section.key} href={`#${sectionId}-${section.key}`}>{section.label}</a>
        ))}
      </nav>
      <div className="specification-details__section" id={`${sectionId}-overview`}>
        <h3>Project overview</h3>
        <p><strong>Objective:</strong> {asText(overview.project_objective) || "Not specified"}</p>
        {asText(overview.problem_statement) && <p><strong>Problem:</strong> {asText(overview.problem_statement)}</p>}
        {objectives.length > 0 && <ul>{objectives.map((item, index) => <li key={index}>{item}</li>)}</ul>}
      </div>

      {roles.length > 0 && (
        <div className="specification-details__section">
          <h3>User roles</h3>
          <ul>{roles.map((role, index) => <li key={index}>{role}</li>)}</ul>
        </div>
      )}

      {workflows.length > 0 && (
        <div className="specification-details__section">
          <h3>Workflows</h3>
          <ul>{workflows.map((workflow, index) => <li key={index}>{workflow}</li>)}</ul>
        </div>
      )}

      <div className="specification-details__section" id={`${sectionId}-requirements`}>
        <h3>Requirements ({requirements.length})</h3>
        {requirements.length === 0 ? (
          <p className="text-muted">No requirements have been recorded yet.</p>
        ) : (
          <div className="specification-requirement-list">
            {requirements.map((requirement, index) => {
              const requirementId = asText(requirement.requirement_id);
              const title = asText(requirement.title) || "Untitled requirement";
              const criteria = criteriaFor(requirement.acceptance_criteria);
              return (
                <article className="specification-requirement" key={`${requirementId}-${title}-${index}`}>
                  <div className="specification-candidate__header">
                    <h4>{requirementId ? `${requirementId}: ${title}` : title}</h4>
                    <span className="badge badge--gray">
                      {[asText(requirement.requirement_kind), asText(requirement.priority)].filter(Boolean).join(" · ") || "Requirement"}
                    </span>
                  </div>
                  {asText(requirement.description) && <p>{asText(requirement.description)}</p>}
                  {asText(requirement.requirement_kind) === "FR" ? (
                    <RequirementCriteriaEditor
                      requirement={requirement}
                      canEdit={canEditCriteria}
                      busy={busy}
                      onGenerate={onGenerateCriteria}
                      onSave={onSaveCriteria}
                      onResolveQuestion={(value) => onResolveInformation?.(value)}
                    />
                  ) : criteria.length > 0 ? (
                    <div><strong>Acceptance criteria</strong><ul>{criteria.map((criterion, criterionIndex) => <li key={criterionIndex}>{criterion}</li>)}</ul></div>
                  ) : null}
                </article>
              );
            })}
          </div>
        )}
      </div>

      {technicalSections.length > 0 && (
        <div className="specification-details__section" id={`${sectionId}-technical`}>
          <h3>Technical constraints and preferences</h3>
          <ul>{technicalSections.map((item, index) => <li key={`${item.name}-${index}`}><strong>{item.name.replaceAll("_", " ")}:</strong> {item.description}</li>)}</ul>
        </div>
      )}

      {answeredClarifications.length > 0 && (
        <div className="specification-details__section" id={`${sectionId}-answers`}>
          <h3>Answered clarifications</h3>
          <dl>
            {answeredClarifications.map(({ id, question, answer }) => (
              <div key={typeof id === "number" ? id : question} className="missing-information-item">
                <dt><strong>{question}</strong></dt>
                <dd>{answer}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {(criticalMissing.length > 0 || missingInformation.length > 0 || questions.length > 0) && (
        <div className="specification-details__section" id={`${sectionId}-open`}>
          <h3>Open items</h3>
          {[...criticalMissing, ...missingInformation].map((item, index) => (
            <div className="missing-information-item" key={`${item}-${index}`}>
              <strong>{criticalMissing.includes(item) ? "Critical information" : "Missing information"}:</strong> {item}
              <p className="text-muted text-sm">This detail affects whether the related requirement can be specified and checked without guessing.</p>
              {onResolveInformation && <button type="button" className="btn btn--secondary btn--sm" onClick={() => onResolveInformation(item)}>Answer this information gap</button>}
            </div>
          ))}
          {questions.length > 0 && <ul>{questions.map((question, index) => (
            <li key={index}>
              {onResolveInformation
                ? <button type="button" className="readiness-action" onClick={() => onResolveInformation(question)}>{question}</button>
                : question}
            </li>
          ))}</ul>}
        </div>
      )}
    </section>
  );
}

function SpecCard({
  spec,
  isLatest,
  projectId,
  onRefresh,
  onNavigateStage,
}: {
  spec: SpecificationVersion;
  isLatest: boolean;
  projectId: number;
  onRefresh: () => void;
  onNavigateStage?: (stage: Stage) => void;
}) {
  const [{ busy, error, clearError }, run] = useApi();
  const [rejecting, setRejecting] = useState(false);
  const [confirmingApproval, setConfirmingApproval] = useState(false);
  const [editingDraft, setEditingDraft] = useState(false);
  const [draftContent, setDraftContent] = useState("");
  const [draftError, setDraftError] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [decisions, setDecisions] = useState<Record<string, ReviewDecision>>({});

  const analysisId = spec.specification_id ?? spec.analysis_id;
  const statusKey = spec.analysis_status ?? spec.status;
  const allowed = isLatest ? ALLOWED[statusKey] ?? [] : [];
  const analysis = asRecord(spec.analysis);
  const specification = asRecord(spec.specification || analysis.specification);
  const managed = Boolean(spec.intelligence_report_version);
  const editable = isLatest && !managed && ["draft", "updated_draft", "rejected"].includes(statusKey);
  const canEditCriteria = editable || (isLatest && !managed && statusKey === "approved");
  const suggestions = [
    ...asRecords(analysis.inferred_requirements).map((candidate) => ({ candidate, label: "Inferred requirement" })),
    ...asRecords(analysis.recommendations).map((candidate) => ({ candidate, label: "Recommendation" })),
  ];

  const selectedDecisions = (): SpecificationSuggestionDecision[] =>
    Object.entries(decisions).map(([suggestion_id, decision]) => ({ suggestion_id, decision }));

  const doSubmit = async () => {
    const submitted = await run(() => managed
      ? orbitApi.submitSpecification(projectId, analysisId, reviewNotes.trim() || undefined)
      : orbitApi.submitSpecification(projectId, analysisId));
    if (submitted) onRefresh();
  };

  const doApprove = async () => {
    const approved = await run(() => managed
      ? orbitApi.approveSpecification(projectId, analysisId, reviewNotes.trim() || undefined)
      : orbitApi.approveSpecification(projectId, analysisId));
    setConfirmingApproval(false);
    if (approved) onRefresh();
  };

  const doReject = async (note: string) => {
    const rejected = await run(() => orbitApi.rejectSpecification(projectId, analysisId, note));
    if (rejected) {
      setRejecting(false);
      onRefresh();
    }
  };

  const handleEditDraft = async () => {
    const stored = await run(() => orbitApi.analysis(analysisId));
    if (stored) {
      setDraftContent(JSON.stringify(stored.analysis_result, null, 2));
      setDraftError("");
      setEditingDraft(true);
    }
  };

  const handleSaveDraft = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const parsed = JSON.parse(draftContent);
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
        throw new Error("The analysis payload must be a JSON object.");
      }
      const saved = await run(() => orbitApi.updateSpecificationDraft(
        projectId,
        analysisId,
        parsed as Record<string, unknown>,
        selectedDecisions(),
        reviewNotes.trim() || undefined,
      ));
      if (saved) {
        setEditingDraft(false);
        setDraftError("");
        onRefresh();
      }
    } catch (error) {
      if (error instanceof Error && error.message !== "") {
        setDraftError(error.message === "The analysis payload must be a JSON object."
          ? error.message
          : "Enter valid JSON before saving the draft.");
        return;
      }
      setDraftError("Enter valid JSON before saving the draft.");
    }
  };

  const saveSuggestionDecisions = async () => {
    if (Object.keys(decisions).length !== suggestions.length || !spec.analysis) return;
    const saved = await run(() => orbitApi.updateSpecificationDraft(
      projectId,
      analysisId,
      analysis,
      selectedDecisions(),
      reviewNotes.trim() || "Reviewed generated inferences and recommendations.",
    ));
    if (saved) {
      setDecisions({});
      onRefresh();
    }
  };

  const saveEditedSuggestion = async (
    candidate: JsonRecord,
    title: string,
    description: string,
    acceptanceCriteria: string[],
  ) => {
    const suggestionId = asText(candidate.suggestion_id);
    if (!suggestionId || !spec.analysis) return;

    const existingRequirements = asRecords(analysis.requirements);
    const originalTitle = asText(candidate.title).toLocaleLowerCase();
    const originalDescription = asText(candidate.description).toLocaleLowerCase();
    const index = existingRequirements.findIndex((requirement) =>
      asText(requirement.title).toLocaleLowerCase() === originalTitle
      && asText(requirement.description).toLocaleLowerCase() === originalDescription,
    );
    const replacement = editedRequirement(candidate, title, description, acceptanceCriteria);
    const revisedRequirements = [...existingRequirements];
    if (index >= 0) revisedRequirements[index] = replacement;
    else revisedRequirements.push(replacement);

    const revisedAnalysis = { ...analysis, requirements: revisedRequirements };
    const decisionPayload = [
      ...selectedDecisions().filter((item) => item.suggestion_id !== suggestionId),
      { suggestion_id: suggestionId, decision: "rejected" as const },
    ];
    const saved = await run(() => orbitApi.updateSpecificationDraft(
      projectId,
      analysisId,
      revisedAnalysis,
      decisionPayload,
      reviewNotes.trim() || `Edited recommendation ${suggestionId} into a project requirement.`,
    ));
    if (saved) {
      setDecisions({});
      onRefresh();
    }
  };

  const generateCriteria = async (requirementCode: string) =>
    run(() => orbitApi.generateAcceptanceCriteria(projectId, requirementCode));

  const saveRequirementCriteria = async (requirement: JsonRecord, values: Criterion[], note: string) => {
    if (!analysis) return false;
    const requirementCode = asText(requirement.requirement_id);
    const sourceRequirements = asRecords(analysis.requirements).length
      ? asRecords(analysis.requirements)
      : asRecords(specification.requirements);
    let matched = false;
    const revisedRequirements = sourceRequirements.map((item) => {
      if (asText(item.requirement_id) !== requirementCode) return item;
      matched = true;
      return {
        ...item,
        acceptance_criteria: values.map((value) => ({
          description: value.description.trim(),
          basis: value.basis || "reviewer_defined",
        })),
      };
    });
    if (!matched) return false;
    const revisedSpecification = { ...specification, requirements: revisedRequirements };
    const revisedAnalysis = {
      ...analysis,
      requirements: revisedRequirements,
      specification: revisedSpecification,
      total_requirements: revisedRequirements.length,
    };
    const saved = await run(() => orbitApi.updateSpecificationDraft(
      projectId, analysisId, revisedAnalysis, selectedDecisions(), note,
    ));
    if (saved) {
      onRefresh();
      return true;
    }
    return false;
  };

  const resolveInformation = async (value: string) => {
    const clean = value.trim().replace(/[?.]+$/, "");
    const question = value.trim().endsWith("?")
      ? value.trim()
      : /^what needs to be decided about\b/i.test(clean)
      ? `${clean}?`
      : `What needs to be decided about ${clean}?`;
    const created = await run(() => orbitApi.createClarification(projectId, {
      question,
      category: "missing_information",
    }));
    if (created) onNavigateStage?.("Clarifications");
  };

  const followRationale = (text: string) => {
    if (!isLatest) return text;
    const ids = [...text.matchAll(/\bFR-\d{3}\b/g)].map((match) => match[0]);
    if (!ids.length && /clarification|missing information|unresolved information|question/i.test(text)) {
      return <button type="button" className="readiness-action" onClick={() => onNavigateStage?.("Clarifications")}>{text}</button>;
    }
    if (!ids.length) return text;
    const parts = text.split(/\bFR-\d{3}\b/g);
    return parts.flatMap((part, index) => index < ids.length
      ? [part, <button key={`${ids[index]}-${index}`} type="button" className="readiness-action" onClick={(event) => {
        if (managed) {
          onNavigateStage?.("Requirements");
          return;
        }
        const target = event.currentTarget.closest(".specification-card")
          ?.querySelector(`[data-criteria-for="${ids[index]}"]`);
        target?.scrollIntoView?.({ behavior: "smooth", block: "center" });
        target?.querySelector<HTMLButtonElement>("[data-edit-criteria]")?.click();
      }}>{ids[index]}</button>]
      : [part]);
  };

  return (
    <article className="card specification-card">
      <div className="card__header">
        <div className="specification-card__title-row">
          <span className="card__code">Version {spec.version ?? spec.analysis_id}</span>
          <StatusBadge status={statusKey} />
        </div>
        {spec.created_at && (
          <span className="text-muted text-sm mono">
            {new Date(spec.created_at).toLocaleDateString()}
          </span>
        )}
      </div>

      {managed && <div className="intelligence-stack">
        <p>Intake v{spec.intake_version} · Intelligence report v{spec.intelligence_report_version}</p>
        {spec.engineering && <p>Recorded validation · {spec.engineering.validation.status.replaceAll("_", " ").toLowerCase()}</p>}
        {spec.workflow?.reviewer && <p>Reviewed by {spec.workflow.reviewer}</p>}
        {spec.workflow?.review_note && <p>{spec.workflow.review_note}</p>}
        {(allowed.includes("submit") || allowed.includes("approve")) && (
          <FormField label="SRS review note" htmlFor={`srs-note-${analysisId}`}>
            <textarea id={`srs-note-${analysisId}`} className="form-textarea" maxLength={2000}
              value={reviewNotes} onChange={(event) => setReviewNotes(event.target.value)} />
          </FormField>
        )}
      </div>}
      {spec.readiness && (
        <div className="readiness-meter">
          <div className="readiness-meter__bar">
            <div
              className="readiness-meter__fill"
              style={{ width: `${Math.min(100, Math.max(0, spec.readiness.score ?? 0))}%` }}
            />
          </div>
          <p className="card__meta">
            Readiness: <strong>{spec.readiness.status.replace(/_/g, " ")}</strong>
            {spec.readiness.score !== undefined && ` (${spec.readiness.score}%)`}
          </p>
          {spec.readiness.rationale && spec.readiness.rationale.length > 0 && (
            <ul className="readiness-rationale">
              {spec.readiness.rationale.map((r, i) => (
                <li key={i}>{followRationale(r)}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {spec.approved_at && (
        <p className="card__meta">Approved: {new Date(spec.approved_at).toLocaleString()}</p>
      )}

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      <SpecificationDetails
        specification={specification}
        requirements={asRecords(analysis.requirements).length ? asRecords(analysis.requirements) : undefined}
        canEditCriteria={canEditCriteria}
        busy={busy}
        onGenerateCriteria={generateCriteria}
        onSaveCriteria={saveRequirementCriteria}
        onResolveInformation={isLatest ? (value) => void resolveInformation(value) : undefined}
      />

      {suggestions.length > 0 && (
        <section className="specification-review" aria-labelledby={`suggestion-review-${analysisId}`}>
          <div className="specification-details__section">
            <h3 id={`suggestion-review-${analysisId}`}>Review inferred requirements and recommendations</h3>
            <p className="text-muted text-sm">
              Accept, reject, or edit each item. The original suggestions stay unconfirmed until you save your decisions.
            </p>
          </div>
          <div className="specification-candidate-list">
            {suggestions.map(({ candidate, label }, index) => {
              const suggestionId = asText(candidate.suggestion_id);
              return (
                <SuggestionReviewCard
                  key={suggestionId || `${label}-${index}`}
                  candidate={candidate}
                  label={label}
                  decision={suggestionId ? decisions[suggestionId] : undefined}
                  canEdit={editable}
                  busy={busy}
                  onDecision={(decision) => {
                    if (suggestionId) setDecisions((current) => ({ ...current, [suggestionId]: decision }));
                  }}
                  onSaveEdit={(title, description, criteria) => {
                    void saveEditedSuggestion(candidate, title, description, criteria);
                  }}
                />
              );
            })}
          </div>
          {editable ? (
            <div className="inline-form__actions">
              <span className="text-muted text-sm">
                Decisions selected: {Object.keys(decisions).length} of {suggestions.length}
              </span>
              <button
                className="btn btn--primary btn--sm"
                type="button"
                onClick={() => void saveSuggestionDecisions()}
                disabled={busy || suggestions.some(({ candidate }) => !asText(candidate.suggestion_id)) || Object.keys(decisions).length !== suggestions.length}
              >
                {busy ? "Saving decisions…" : "Save review decisions"}
              </button>
            </div>
          ) : (
            <p className="text-muted text-sm">This version is not editable in its current workflow state.</p>
          )}
        </section>
      )}

      {suggestions.length === 0 && Object.keys(asRecord(analysis.review_decisions)).length > 0 && (
        <p className="validation-panel validation-panel--ready">
          All generated inferences and recommendations have recorded reviewer decisions.
        </p>
      )}

      {isLatest && (rejecting ? (
        <RejectForm
          onReject={doReject}
          onCancel={() => {
            setRejecting(false);
            clearError();
          }}
          busy={busy}
        />
      ) : editingDraft ? (
        <form onSubmit={handleSaveDraft} className="draft-edit-form">
          {draftError && <p role="alert" className="form-error">{draftError}</p>}
          <FormField label="Edit Specification Draft Payload (JSON)" htmlFor="spec-json">
            <textarea
              id="spec-json"
              className="form-textarea mono"
              rows={8}
              value={draftContent}
              onChange={(e) => setDraftContent(e.target.value)}
              required
            />
          </FormField>
          <FormField label="Review notes" htmlFor="spec-review-notes">
            <textarea id="spec-review-notes" className="form-textarea" value={reviewNotes} onChange={event => setReviewNotes(event.target.value)} rows={3} placeholder="Explain the scope and acceptance criteria you reviewed." />
          </FormField>
          <div className="inline-form__actions">
            <button className="btn btn--primary btn--sm" type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save Draft"}
            </button>
            <button
              className="btn btn--ghost btn--sm"
              type="button"
              onClick={() => setEditingDraft(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="card__actions">
          {allowed.includes("submit") && (
            <button className="btn btn--primary btn--sm" onClick={doSubmit} disabled={busy}>
              Submit for review
            </button>
          )}
          {allowed.includes("approve") && (
            <button
              className="btn btn--success btn--sm"
              onClick={() => setConfirmingApproval(true)}
              disabled={busy}
            >
              Approve
            </button>
          )}
          {allowed.includes("reject") && (
            <button
              className="btn btn--danger btn--sm"
              onClick={() => setRejecting(true)}
              disabled={busy}
            >
              Reject
            </button>
          )}
            {managed ? <button type="button" className="btn btn--ghost btn--sm" onClick={() => onNavigateStage?.("Requirements")}>
              Edit Requirements
            </button> : ["draft", "updated_draft", "approved", "rejected"].includes(statusKey) && !editingDraft && (
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={handleEditDraft}
            >
                {statusKey === "approved" || statusKey === "rejected" ? "Revise Specification" : "Edit Draft"}
            </button>
          )}
        </div>
      ))}

      {spec.status === "rejected" && (
        <p className="card__meta text-danger">
          This version was rejected. Create a revised specification before submitting again.
        </p>
      )}

      <ConfirmationDialog
        open={isLatest && confirmingApproval}
        title="Approve specification?"
        description={`Approve specification version ${spec.version}? This records the reviewer decision.`}
        confirmLabel="Confirm approval"
        busy={busy}
        onConfirm={() => void doApprove()}
        onCancel={() => setConfirmingApproval(false)}
      />
    </article>
  );
}

export function SpecificationPage({ projectId, onNavigateStage }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [specs, setSpecs] = useState<SpecificationVersion[]>([]);
  const [questions, setQuestions] = useState<unknown[]>([]);
  const [questionsError, setQuestionsError] = useState<ApiError | null>(null);
  const [activeTab, setActiveTab] = useState<"history" | "questions">("history");
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const requestId = useRef(0);
  const currentProjectId = useRef(projectId);
  currentProjectId.current = projectId;

  const load = async () => {
    const requestedProjectId = projectId;
    const currentRequestId = ++requestId.current;
    const data = await run(async () => {
      const [versionsResult, questionsResult] = await Promise.allSettled([
        orbitApi.specifications(requestedProjectId),
        orbitApi.questions(requestedProjectId),
      ]);
      if (versionsResult.status === "rejected") throw versionsResult.reason;
      return {
        versions: versionsResult.value,
        prioritizedQuestions: questionsResult.status === "fulfilled" ? questionsResult.value : [],
        questionsError: questionsResult.status === "rejected" ? normalizeApiError(questionsResult.reason) : null,
      };
    });
    if (data && currentRequestId === requestId.current && requestedProjectId === currentProjectId.current) {
      setSpecs(data.versions);
      setQuestions(data.prioritizedQuestions);
      setQuestionsError(data.questionsError);
    }
  };

  useEffect(() => {
    requestId.current += 1;
    setSpecs([]);
    setQuestions([]);
    setQuestionsError(null);
    setActiveTab("history");
    void load();
    return () => {
      requestId.current += 1;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const refresh = async () => {
    const requestedProjectId = projectId;
    const result = await run(() => orbitApi.analyze(requestedProjectId));
    if (result && requestedProjectId === currentProjectId.current) await load();
  };

  const handleGenerate = async () => {
    const requestedProjectId = projectId;
    const result = await run(() => orbitApi.generateSpecification(requestedProjectId));
    if (result && requestedProjectId === currentProjectId.current) await load();
  };

  if (busy && specs.length === 0) return <Empty>Loading…</Empty>;
  const latest = specs[0];

  return (
    <div className="obsidian-specification-layout">
    <div className="specification-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">System Specification & Readiness Gating</h2>
            <p className="card__subtitle">
              Formal project analysis and verification milestones. Approved specifications gate architectural design.
            </p>
          </div>
          <div className="page-actions">
            {latest && !inspectorOpen && <button type="button" className="obsidian-outline" onClick={() => setInspectorOpen(true)}>Open review inspector</button>}
            <button className="btn btn--secondary btn--sm" onClick={handleGenerate} disabled={busy}>
              {busy ? "Generating…" : "Generate Specification"}
            </button>
            <button className="btn btn--primary btn--sm" onClick={refresh} disabled={busy}>
              {busy ? "Analyzing…" : "Refresh analysis"}
            </button>
          </div>
        </div>

        <div className="tab-bar">
          <button
            type="button"
            className={`tab-btn${activeTab === "history" ? " tab-btn--active" : ""}`}
            onClick={() => setActiveTab("history")}
          >
            Version History ({specs.length})
          </button>
          <button
            type="button"
            className={`tab-btn${activeTab === "questions" ? " tab-btn--active" : ""}`}
            onClick={() => setActiveTab("questions")}
          >
            Prioritized Intake Questions ({questions.length})
          </button>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {activeTab === "questions" && questionsError && (
        <ErrorDisplay error={questionsError} onDismiss={() => setQuestionsError(null)} />
      )}

      {activeTab === "history" ? (
        specs.length === 0 ? (
          <Empty>No specifications generated yet. Click "Generate Specification" or "Refresh analysis" to start.</Empty>
        ) : (
          <List
            items={specs}
            render={(s: SpecificationVersion, index) => (
              <SpecCard key={s.specification_id || s.analysis_id} spec={s} isLatest={index === 0}
                projectId={projectId} onRefresh={load} onNavigateStage={onNavigateStage} />
            )}
          />
        )
      ) : questions.length === 0 ? (
        questionsError ? null : <Empty>No prioritized intake questions pending for this project.</Empty>
      ) : (
        <div className="card-stack">
          {questions.map((item, idx) => {
            const question = asRecord(item);
            const answered = question.answered === true;
            const text = asText(question.question || question.text);
            const basis = asText(question.basis);
            return (
              <div key={idx} className="card question-card">
                <div className="card__header">
                  <span className="card__code">Question #{idx + 1}</span>
                  <span className={`badge ${answered ? "badge--green" : "badge--gray"}`}>
                    {answered ? "Answered" : "Unanswered"}
                  </span>
                </div>
                <p className="card__title">{text || "Question text is unavailable."}</p>
                {basis && <p className="text-muted text-sm">Rationale: {basis}</p>}
              </div>
            );
          })}
        </div>
      )}
    </div>
    {latest && inspectorOpen && <ContextInspector title={`Specification v${latest.version}`} context="Review inspector" onClose={() => setInspectorOpen(false)}>
      <StatusBadge status={latest.status} />
      <dl className="obsidian-inspector__facts">
        <div><dt>Readiness</dt><dd>{latest.readiness?.status.replaceAll("_", " ") ?? "Unavailable"}</dd></div>
        {latest.intake_version && <div><dt>Intake version</dt><dd>{latest.intake_version}</dd></div>}
        {latest.workflow?.reviewer && <div><dt>Reviewer</dt><dd>{latest.workflow.reviewer}</dd></div>}
        {latest.approved_at && <div><dt>Approved</dt><dd>{new Date(latest.approved_at).toLocaleDateString()}</dd></div>}
      </dl>
      {latest.readiness?.rationale?.length ? <ul>{latest.readiness.rationale.map((line, index) => <li key={index}>{line}</li>)}</ul> : null}
      {latest.workflow?.review_note && <p>{latest.workflow.review_note}</p>}
    </ContextInspector>}
    </div>
  );
}
