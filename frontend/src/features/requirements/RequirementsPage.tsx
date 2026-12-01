import { useEffect, useState, type FormEvent } from "react";
import {
  isOpenClarification, orbitApi, type Clarification, type Requirement, type RequirementCreate,
  type RequirementsEngineering, type RequirementRevision, type RequirementTrace, type SpecificationVersion,
} from "../../api";
import type { Stage } from "../../app/StageNavigation";
import { Empty, ErrorDisplay, FormField, StatusBadge } from "../../components/index";
import { ContextInspector } from "../../components/ContextInspector";
import { useApi } from "../../hooks/useApi";
import { RequirementCriteriaEditor } from "./RequirementCriteriaEditor";

const categories = [
  ["functional", "Functional"], ["non_functional", "Non-functional"], ["business", "Business rule"],
  ["security", "Security"], ["technical", "Technical"], ["infrastructure", "Infrastructure"],
  ["unclassified", "Unclassified"],
];
const priorities = ["high", "medium", "low"];

function RequirementForm({ item, trace, catalog, busy, onCancel, onSave }: {
  item?: Requirement; trace?: RequirementTrace; catalog: RequirementsEngineering["catalog"]; busy: boolean;
  onCancel: () => void;
  onSave: (fields: RequirementCreate, links: string[]) => void;
}) {
  const [title, setTitle] = useState(item?.title ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [category, setCategory] = useState(item?.category ?? "functional");
  const [priority, setPriority] = useState(item?.priority ?? "medium");
  const [links, setLinks] = useState(trace?.linked_ids ?? []);
  return (
    <form className="intelligence-stack" onSubmit={(event) => {
      event.preventDefault();
      const kinds: Record<string, string> = { functional: "FR", business: "BR", non_functional: "NFR", security: "NFR", infrastructure: "NFR" };
      onSave({ title: title.trim(), description: description.trim(), category, priority,
        requirement_kind: item?.category === category ? item.requirement_kind : (kinds[category] ?? "REQ") }, links);
    }}>
      <FormField label="Requirement Title" htmlFor="req-editor-title">
        <input id="req-editor-title" className="form-input" required minLength={3} maxLength={255}
          value={title} onChange={(event) => setTitle(event.target.value)} />
      </FormField>
      <FormField label="Specification Description" htmlFor="req-editor-description">
        <textarea id="req-editor-description" className="form-textarea" required maxLength={2000}
          value={description} onChange={(event) => setDescription(event.target.value)} />
      </FormField>
      <div className="intelligence-grid">
        <FormField label="Category" htmlFor="req-editor-category">
          <select id="req-editor-category" className="form-select" value={category} onChange={(event) => setCategory(event.target.value)}>
            {categories.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </FormField>
        <FormField label="Priority" htmlFor="req-editor-priority">
          <select id="req-editor-priority" className="form-select" value={priority} onChange={(event) => setPriority(event.target.value)}>
            {priorities.map((key) => <option key={key} value={key}>{key}</option>)}
          </select>
        </FormField>
      </div>
      {item && catalog.length > 0 && (
        <details>
          <summary>Link approved evidence</summary>
          <div className="intelligence-stack">
            {catalog.filter((ref) => ref.kind !== "source").map((ref) =>
              <label key={ref.id} className="checkbox-label">
                <input type="checkbox" checked={links.includes(ref.id)} onChange={(event) =>
                  setLinks((current) => event.target.checked ? [...current, ref.id] : current.filter((id) => id !== ref.id))} />
                {ref.kind.replaceAll("_", " ")} · {ref.text} · {ref.reference}
              </label>)}
          </div>
        </details>
      )}
      {item?.description !== undefined && item.description !== description && <p>Review acceptance criteria again after changing the behavior.</p>}
      <div className="intake-actions">
        <button type="submit" className="btn btn--primary" disabled={busy || title.trim().length < 3 || !description.trim()}>Save Requirement</button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function RequirementQuestion({ question, code, busy, onSubmit }: {
  question: Clarification; code?: string; busy: boolean;
  onSubmit: (kind: "answer" | "defer" | "reopen", value: string) => Promise<boolean>;
}) {
  const [answer, setAnswer] = useState("");
  const open = isOpenClarification(question);
  const critical = question.priority === "critical";
  const send = async (kind: "answer" | "defer" | "reopen") => {
    if (await onSubmit(kind, answer.trim())) setAnswer("");
  };
  return (
    <article className="intelligence-assessment">
      <h4>{question.question}</h4>
      <p>#{question.id} · {code ?? "Project"} · {question.priority ?? "important"} · {question.status}</p>
      {question.answer && <p>{question.answer}</p>}
      {(open || ["answered", "closed", "deferred"].includes(question.status)) && (
        <form onSubmit={(event) => { event.preventDefault(); void send(open ? "answer" : "reopen"); }}>
          <FormField label={open ? "Answer or deferral reason" : "Reason to reopen"} htmlFor={`req-question-${question.id}`}>
            <textarea id={`req-question-${question.id}`} className="form-textarea" rows={2} required
              maxLength={2000} value={answer} onChange={(event) => setAnswer(event.target.value)} />
          </FormField>
          <div className="intake-actions">
            <button className="btn btn--primary btn--sm" disabled={busy || !answer.trim()}>
              {open ? "Save answer" : "Reopen question"}
            </button>
            {open && !critical && <button type="button" className="btn btn--ghost btn--sm"
              disabled={busy || !answer.trim()} onClick={() => void send("defer")}>Defer</button>}
          </div>
        </form>
      )}
    </article>
  );
}

export function RequirementsPage({ projectId, onNavigateStage }: {
  projectId: number; onNavigateStage?: (stage: Stage) => void;
}) {
  const [{ busy, error, clearError }, run] = useApi();
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [questions, setQuestions] = useState<Clarification[]>([]);
  const [engineering, setEngineering] = useState<RequirementsEngineering>();
  const [preview, setPreview] = useState<SpecificationVersion>();
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("all");
  const [priority, setPriority] = useState("all");
  const [includeSuperseded, setIncludeSuperseded] = useState(false);
  const [editor, setEditor] = useState<number>();
  const [dependency, setDependency] = useState({ from: "", to: "" });
  const [retiring, setRetiring] = useState<number>();
  const [inspectedId, setInspectedId] = useState<number>();

  const load = async () => {
    const result = await run(() => Promise.all([
      orbitApi.requirements(projectId, includeSuperseded), orbitApi.clarifications(projectId),
      orbitApi.requirementsEngineering(projectId),
    ]));
    if (result) {
      setRequirements(result[0]);
      setQuestions(result[1]);
      setEngineering(result[2]);
    }
  };
  useEffect(() => {
    void load();
    // The application remounts the workspace on project changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, includeSuperseded]);

  const mutate = async <T,>(operation: () => Promise<T>) => {
    const done = await run(async () => { await operation(); return true; });
    if (done) {
      await load();
      return true;
    }
    return false;
  };
  const apply = async (item: Requirement, update: Omit<RequirementRevision, "expected_revision">) => {
    const current = engineering?.traceability.find((candidate) => candidate.id === item.id);
    return current ? mutate(() => orbitApi.reviseRequirement(item.id, { ...update, expected_revision: current.revision })) : false;
  };
  const generateSrs = async () => {
    const result = await run(() => orbitApi.generateSpecification(projectId));
    if (result) { setPreview(result); await load(); }
  };
  const traces = new Map(engineering?.traceability.map((item) => [item.id, item]));
  const byCode = new Map(requirements.map((item) => [item.requirement_code, item]));
  const active = requirements.filter((item) => item.status !== "superseded");
  const sourceReady = engineering !== undefined && !engineering.source_error;
  const filtered = requirements.filter((item) =>
    (kind === "all" || item.requirement_kind === kind) && (priority === "all" || item.priority === priority)
    && `${item.requirement_code ?? ""} ${item.title} ${item.description}`.toLowerCase().includes(search.trim().toLowerCase()));
  const impact = engineering?.impact;
  const inspected = requirements.find((item) => item.id === inspectedId);
  const inspectedTrace = inspected && traces.get(inspected.id);

  return (
    <div className="obsidian-requirements-layout">
    <div className="requirements-view intelligence-stack">
      <section className="card intelligence-stack" aria-labelledby="req-overview">
        <div className="card__header card__header--split">
          <div><h2 id="req-overview" className="card__title">Requirements Specification</h2>
            <p>Project #{projectId} · {active.length} active requirements</p>
            {engineering?.intelligence_report_version && (
              <p>Intake v{engineering.intake_version} · Intelligence report v{engineering.intelligence_report_version}</p>
            )}
          </div>
          {engineering && <StatusBadge status={engineering.validation.status.toLowerCase()} />}
        </div>
        {error && <><ErrorDisplay error={error} onDismiss={clearError} />
          <button className="btn btn--ghost" type="button" onClick={() => void load()}>Reload workspace</button></>}
        {engineering?.source_error && <p role="status">{engineering.source_error}</p>}
        {engineering?.latest_specification?.outdated && <p role="status">SRS v{engineering.latest_specification.version} needs reassessment.</p>}
        {impact && (impact.source_changed || impact.review_criteria_for.length > 0 || impact.removed.length > 0) && (
          <div><h3>Change impact</h3>
            {impact.source_changed && <p>Source versions changed since the recorded specification.</p>}
            {impact.added.length > 0 && <p>Added · {impact.added.join(", ")}</p>}
            {impact.removed.length > 0 && <p>Retired · {impact.removed.join(", ")}</p>}
            {impact.review_criteria_for.length > 0 && <p>Review criteria for {impact.review_criteria_for.join(", ")}.</p>}
          </div>
        )}
        {engineering && engineering.validation.blockers.length > 0 && (
          <div><h3>Approval blockers</h3><ul className="intelligence-evidence">
            {engineering.validation.blockers.map((value) => <li key={value}>{value}</li>)}
          </ul></div>
        )}
        {engineering && engineering.validation.warnings.length > 0 && (
          <details><summary>Review warnings ({engineering.validation.warnings.length})</summary>
            <ul className="intelligence-evidence">{engineering.validation.warnings.map((value, index) => <li key={index}>{value}</li>)}</ul>
          </details>
        )}
        <div className="intake-actions">
          {!sourceReady && engineering?.source_error && <button type="button" className="btn btn--secondary"
            onClick={() => onNavigateStage?.(engineering.source_error?.startsWith("Confirm") ? "Projects" : "Intelligence")}>Open source workflow</button>}
          <button type="button" className="btn btn--primary" disabled={busy || !sourceReady}
            onClick={() => void mutate(() => orbitApi.analyze(projectId))}>Generate requirements</button>
          <button type="button" className="btn btn--secondary" disabled={busy || !sourceReady} onClick={() => setEditor(0)}>+ Add Requirement</button>
          <button type="button" className="btn btn--secondary" disabled={busy || !sourceReady} onClick={() => void generateSrs()}>Generate SRS</button>
          <button type="button" className="btn btn--ghost" onClick={() => onNavigateStage?.("Specification")}>Open specification review</button>
          {engineering?.approved_specification && (
            <button type="button" className="btn btn--ghost" onClick={() => onNavigateStage?.("Architecture")}>Open Architecture</button>
          )}
        </div>
        {preview && <p role="status">SRS v{preview.version} · {preview.status.replaceAll("_", " ")}. Open specification review to inspect it.</p>}
      </section>

      <section className="card intelligence-stack" aria-labelledby="req-list">
        <h3 id="req-list">Functional and non-functional requirements</h3>
        <div className="filter-bar">
          <input aria-label="Search requirements" className="form-input" type="search" placeholder="Search by ID, title or description"
            value={search} onChange={(event) => setSearch(event.target.value)} />
          <select aria-label="Requirement kind" className="form-select" value={kind} onChange={(event) => setKind(event.target.value)}>
            <option value="all">All kinds</option><option value="FR">Functional</option><option value="NFR">Non-functional</option>
            <option value="BR">Business</option><option value="API">Integration</option><option value="DATA">Data</option><option value="REQ">Other</option>
          </select>
          <select aria-label="Priority filter" className="form-select" value={priority} onChange={(event) => setPriority(event.target.value)}>
            <option value="all">All priorities</option>{priorities.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
          <label className="checkbox-label"><input type="checkbox" checked={includeSuperseded}
            onChange={(event) => setIncludeSuperseded(event.target.checked)} />Include superseded</label>
        </div>
      </section>

      {editor === 0 && <section className="card intelligence-stack" aria-label="Add requirement">
        <RequirementForm catalog={engineering?.catalog ?? []} busy={busy} onCancel={() => setEditor(undefined)}
          onSave={async (data) => { if (await mutate(() => orbitApi.createRequirement(projectId, data))) setEditor(undefined); }} />
      </section>}

      {filtered.length === 0 && <Empty>{busy ? "Loading requirements…" : "No requirements match."}</Empty>}
      {filtered.map((item) => {
        const trace = traces.get(item.id);
        return (
          <article key={item.id} className="card requirement-card intelligence-stack">
            <div className="card__header card__header--split">
              <h4>{item.requirement_code} · {item.title}</h4>
              <div className="requirement-card__badges">
                <span className="badge badge--gray">{item.requirement_kind ?? item.category}</span>
                <span className={`badge badge--priority-${item.priority}`}>{item.priority}</span><StatusBadge status={item.status} />
              </div>
            </div>
            <p>{item.description}</p>
            <button type="button" className="obsidian-outline obsidian-requirement-inspect" onClick={() => setInspectedId(item.id)}>
              Inspect requirement
            </button>
            {trace && <details>
              <summary>Traceability and history · v{trace.version}</summary>
              <p>{trace.priority_rationale}</p>
              <p>Evidence origin · {trace.origin.replaceAll("_", " ")}</p>
              {trace.source_text && <p>{trace.source_text}</p>}
              <ul className="intelligence-evidence">
                {trace.references.map((ref) => <li key={ref.id}>{ref.text} · {ref.reference}</li>)}
                {trace.dependencies.map((target) => <li key={target}>Depends on {target}</li>)}
                {trace.specifications?.map((version) => <li key={version.id}>SRS v{version.version} · {version.status}</li>)}
                {trace.architecture?.map((link) => <li key={`${link.id}-${link.component}`}>Architecture v{link.version} · {link.component}</li>)}
                {trace.history?.map((entry) => <li key={entry.version}><details>
                  <summary>Revision {entry.version} · {entry.actor ?? "Reviewer"}</summary>
                  <pre className="intake-original">{JSON.stringify(entry.changes, null, 2)}</pre>
                </details></li>)}
              </ul>
            </details>}
            {editor === item.id ? (
              <RequirementForm item={item} trace={trace} catalog={engineering?.catalog ?? []} busy={busy}
                onCancel={() => setEditor(undefined)} onSave={async (fields, links) => {
                  if (await apply(item, { ...fields, links })) setEditor(undefined);
                }} />
            ) : trace && sourceReady && <div className="intake-actions">
              <button type="button" className="btn btn--secondary btn--sm" disabled={busy} onClick={() => setEditor(item.id)}>Edit requirement</button>
              {retiring === item.id ? <button type="button" className="btn btn--danger btn--sm" disabled={busy}
                onClick={async () => { if (await apply(item, { retire: true })) setRetiring(undefined); }}>Confirm retirement</button>
                : <button type="button" className="btn btn--ghost btn--sm" onClick={() => setRetiring(item.id)}>Retire requirement</button>}
            </div>}
            {(item.requirement_kind === "FR" || item.acceptance_criteria?.length) ? (
              <RequirementCriteriaEditor requirement={{ ...item, requirement_id: item.requirement_code }}
                allowEmpty canEdit={Boolean(trace && sourceReady)} busy={busy}
                onGenerate={async (code) => {
                  const draft = await run(() => orbitApi.generateAcceptanceCriteria(projectId, code));
                  if (draft?.clarification_questions.length) await load();
                  return draft;
                }}
                onSave={(_, criteria) => apply(item, { acceptance_criteria: criteria.map(({ description, basis }) => ({ description, basis })) })}
                onResolveQuestion={() => document.getElementById("engineering-clarifications")?.scrollIntoView?.()} />
            ) : null}
          </article>
        );
      })}

      <section className="card intelligence-stack">
        <h3>Business rules and traceability</h3>
        {engineering?.catalog.filter((ref) => ["business_rule", "objective", "stakeholder"].includes(ref.kind)).map((ref) => (
          <div key={ref.id}><strong>{ref.text}</strong>
            <p>{ref.reference} · {engineering.traceability.filter((trace) => trace.linked_ids.includes(ref.id)).map((trace) => trace.code).join(", ") || "Coverage to review"}</p>
          </div>
        ))}
        {engineering?.constraints.map((value) => <p key={value}>Constraint · {value}</p>)}
        {engineering?.assumptions.map((value) => <p key={value}>Assumption · {value}</p>)}
        {engineering?.validation.duplicate_candidates.map((pair) => {
          const first = traces.get(pair.left_id);
          const second = traces.get(pair.right_id);
          return first && second && <div key={`${pair.left_id}-${pair.right_id}`} className="intake-actions">
            <span>Duplicate candidate · {pair.codes.join(" / ")}</span>
            <button type="button" className="btn btn--ghost btn--sm" disabled={busy || !sourceReady}
              onClick={() => void mutate(() => orbitApi.mergeRequirements(first.id, second.id, first.revision, second.revision))}>
              Keep {first.code} and merge {second.code}</button>
          </div>;
        })}
      </section>

      <section id="engineering-clarifications" className="card intelligence-stack">
        <h3>Clarifications</h3>
        {questions.length === 0 && <p>No clarification records.</p>}
        {questions.map((item) => <RequirementQuestion key={item.id} question={item} busy={busy}
          code={item.requirement_id ? traces.get(item.requirement_id)?.code : undefined}
          onSubmit={(action, body) => mutate(() => action === "answer"
            ? orbitApi.answerClarification(item.id, body) : orbitApi.reviseClarification(item.id, action, body))} />)}
      </section>

      <section className="card intelligence-stack">
        <h3>Dependencies</h3>
        {!engineering?.dependencies.length && <p>No requirement dependencies recorded.</p>}
        {engineering?.dependencies.map((edge) => (
          <div key={edge.id} className="intake-actions">
            <strong>{edge.source}</strong><span>depends on</span><strong>{edge.target ?? "Missing requirement"}</strong>
            {byCode.get(edge.source) && <button type="button" className="btn btn--ghost btn--sm" disabled={busy || !sourceReady}
              onClick={() => void mutate(() => orbitApi.removeRequirementDependency(byCode.get(edge.source)!.id, edge.id))}>Remove dependency</button>}
          </div>
        ))}
        {engineering?.validation.missing_dependencies.map((entry, index) => (
          <p key={index}>Missing prerequisite for {entry.requirement}{entry.prerequisite ? ` · ${entry.prerequisite}` : ""}</p>
        ))}
        {active.length > 1 && sourceReady && (
          <form className="intake-actions" onSubmit={async (event: FormEvent) => {
            event.preventDefault();
            if (await mutate(() => orbitApi.addRequirementDependency(Number(dependency.from), Number(dependency.to)))) {
              setDependency({ from: "", to: "" });
            }
          }}>
            <FormField label="Requirement" htmlFor="engineering-from"><select id="engineering-from" className="form-select"
              value={dependency.from} onChange={(event) => setDependency({ ...dependency, from: event.target.value })}>
              <option value="">Select requirement</option>
              {active.map((item) => <option key={item.id} value={item.id}>{item.requirement_code}</option>)}
            </select></FormField>
            <FormField label="Depends on" htmlFor="engineering-to"><select id="engineering-to" className="form-select"
              value={dependency.to} onChange={(event) => setDependency({ ...dependency, to: event.target.value })}>
              <option value="">Select prerequisite</option>
              {active.map((item) => <option key={item.id} value={item.id}>{item.requirement_code}</option>)}
            </select></FormField>
            <button className="btn btn--secondary" disabled={busy || !dependency.from || !dependency.to || dependency.from === dependency.to}>Add dependency</button>
          </form>
        )}
      </section>
    </div>
    {inspected && <ContextInspector title={inspected.title} context={inspected.requirement_code ?? "Requirement"} onClose={() => setInspectedId(undefined)}>
      <StatusBadge status={inspected.status} />
      <p>{inspected.description}</p>
      <dl className="obsidian-inspector__facts">
        <div><dt>Priority</dt><dd>{inspected.priority}</dd></div>
        <div><dt>Category</dt><dd>{inspected.category.replaceAll("_", " ")}</dd></div>
        {inspectedTrace && <div><dt>Provenance</dt><dd>{inspectedTrace.origin.replaceAll("_", " ")}</dd></div>}
      </dl>
      {inspectedTrace?.source_text && <details><summary>Source evidence</summary><p>{inspectedTrace.source_text}</p></details>}
      <details open><summary>Accepted criteria</summary>
        {inspected.acceptance_criteria?.length ? <ul>{inspected.acceptance_criteria.map((item, index) => <li key={index}>{item.description}</li>)}</ul>
          : <p>No criteria saved.</p>}
      </details>
      {questions.some((item) => item.requirement_id === inspected.id) && <details><summary>Related clarifications</summary>
        {questions.filter((item) => item.requirement_id === inspected.id).map((item) => <p key={item.id}>{item.question} <StatusBadge status={item.status} /></p>)}
      </details>}
      {inspectedTrace?.references?.length ? <details><summary>Traceability</summary>
        <ul>{inspectedTrace.references.map((reference) => <li key={reference.id}>{reference.text}</li>)}</ul>
      </details> : null}
    </ContextInspector>}
    </div>
  );
}
