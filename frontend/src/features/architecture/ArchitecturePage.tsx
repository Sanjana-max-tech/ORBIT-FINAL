import { FormEvent, lazy, Suspense, useEffect, useId, useRef, useState } from "react";
import { useTheme } from "next-themes";
import { orbitApi, type Architecture, type ArchitectureIssue, type ArchitectureValidation, type BackgroundJob } from "../../api";
import { useApi } from "../../hooks/useApi";
import { ConfirmationDialog, Empty, ErrorDisplay, Json, StatusBadge } from "../../components/index";
import { PanelBoundary } from "../../components/PanelBoundary";
import { ArchitectureSections } from "./ArchitectureSections";
import type { ArchitectureVisualizationResponse } from "../../api";

const ArchitectureExplorer = lazy(() => import("./ArchitectureExplorer").then(({ ArchitectureExplorer }) => ({ default: ArchitectureExplorer })));

type Props = { projectId: number; projectName?: string; onOpenPlanning?: () => void };

function ArchitectureWorkspace({ architectureId, stale }: { architectureId: number; stale: boolean }) {
  const [payload, setPayload] = useState<ArchitectureVisualizationResponse | null>(null);
  const [selectedView, setSelectedView] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    setPayload(null); setError(""); setLoading(true);
    void orbitApi.architectureVisualizations(architectureId, undefined, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setPayload(result);
      setSelectedView((current) => result.views.some((view) => view.view_id === current) ? current : result.views[0]?.view_id ?? "");
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Could not load saved architecture views.");
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [architectureId]);
  const view = payload?.views.find((item) => item.view_id === selectedView) ?? payload?.views[0];
  const graphReady = Boolean(view?.graph && view.validation.eligible_for_frontend_preview);
  return <section className="architecture-section canonical-studio" aria-labelledby="architecture-studio-heading">
    <div className="architecture-section__body">
      <header className="canonical-studio__header"><div><h3 id="architecture-studio-heading">Architecture Studio</h3><p>Validated, read-only diagrams projected from this saved architecture version.</p></div>
        {payload && <StatusBadge status={payload.source_current ? "source current" : "source changed"} />}</header>
      {stale && <p className="canonical-studio__warning" role="status">This version is based on an outdated specification. Its diagrams are historical and cannot be handed off as current.</p>}
      {loading && <p role="status">Loading saved architecture views…</p>}
      {error && <div role="alert" className="canonical-studio__error"><strong>Architecture views unavailable</strong><p>{error}</p></div>}
      {!loading && payload && <>
        <p className="canonical-studio__review">{payload.architecture_status.replaceAll("_", " ")} · Human review required. Diagram validation does not approve the architecture.</p>
        {payload.views.length > 0 && <label className="form-label" htmlFor={`architecture-view-${architectureId}`}>Architecture view
          <select id={`architecture-view-${architectureId}`} className="form-select" value={view?.view_id ?? ""} onChange={(event) => setSelectedView(event.target.value)}>
            {payload.views.map((item) => <option key={item.view_id} value={item.view_id}>{item.title} · {item.validation.status.replaceAll("_", " ")}</option>)}
          </select>
        </label>}
        {view && <section aria-label={`${view.title} validation`} className="canonical-studio__validation-summary">
          <p><strong>{view.validation.status.replaceAll("_", " ")}</strong> · {view.validation.blocker_count ?? 0} blockers · {view.validation.warning_count ?? 0} warnings · {view.validation.information_count ?? 0} notes</p>
          {view.validation.findings?.length ? <ul>{view.validation.findings.map((finding, index) => <li key={`${finding.code}-${index}`}><strong>{finding.code}</strong> · {finding.message}{finding.recommendation && <p>{finding.recommendation}</p>}</li>)}</ul> : null}
          {graphReady && view.graph ? <Suspense fallback={<p role="status">Loading interactive diagram…</p>}><ArchitectureExplorer key={view.view_id} graph={view.graph} /></Suspense>
            : <p role="status">This view has no graph because backend validation did not mark it eligible for preview.</p>}
        </section>}
        {!view && <p className="empty-state">No views were returned for this architecture version.</p>}
      </>}
    </div>
  </section>;
}

function MermaidPreview({ source }: { source: string }) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const { resolvedTheme } = useTheme();
  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  const [zoom, setZoom] = useState(100);
  const preview = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let active = true;
    setSvg("");
    setFailed(false);
    void import("mermaid").then(async ({ default: mermaid }) => {
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict",
        theme: resolvedTheme === "light" ? "default" : "dark",
        suppressErrorRendering: true });
      const result = await mermaid.render(`architecture-${id}`, source);
      if (active) setSvg(result.svg);
    }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [id, source, resolvedTheme]);
  if (failed) return <p role="alert">Diagram could not be rendered. Review the Mermaid source below.</p>;
  if (!svg) return <p role="status">Rendering diagramâ€¦</p>;
  return <>
    <div className="page-actions" aria-label="Diagram controls">
      <button className="btn btn--ghost btn--sm" type="button" aria-label="Zoom out" disabled={zoom <= 50} onClick={() => setZoom(zoom - 25)}>âˆ’</button>
      <button className="btn btn--ghost btn--sm" type="button" aria-label={`${zoom}% Â· Reset diagram zoom`} onClick={() => setZoom(100)}>{zoom}%</button>
      <button className="btn btn--ghost btn--sm" type="button" aria-label="Zoom in" disabled={zoom >= 250} onClick={() => setZoom(zoom + 25)}>+</button>
      <a className="btn btn--ghost btn--sm" download="orbit-architecture.svg" href={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`}>Download SVG</a>
      {document.fullscreenEnabled && <button type="button" className="btn btn--ghost btn--sm" onClick={() => {
        void preview.current?.requestFullscreen().catch(() => {});
      }}>Fullscreen</button>}
    </div>
    <div ref={preview} className="architecture-scroll diagram-svg-container" role="region" tabIndex={0} aria-label="Scroll architecture diagram">
      <div style={{ width: `${zoom}%` }} dangerouslySetInnerHTML={{ __html: svg }} />
    </div>
  </>;
}

const ALLOWED: Record<Architecture["status"], string[]> = {
  draft: ["submit"],
  in_review: ["approve", "reject"],
  approved: [],
  rejected: [],
};

function ArchitectureDiagrams({ diagrams }: { diagrams: NonNullable<Architecture["diagrams"]> }) {
  const [index, setIndex] = useState(0);
  const [renderPreview, setRenderPreview] = useState(false);
  const section = useRef<HTMLElement>(null);
  const id = useId();
  const active = diagrams[index] ?? diagrams[0];
  const labels: Record<string, string> = {
    system: "System context", component: "Components", database: "Entity relationships",
    deployment: "Deployment", sequence: "API sequence",
  };
  useEffect(() => {
    if (!section.current || typeof IntersectionObserver === "undefined") {
      setRenderPreview(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      setRenderPreview(true);
      observer.disconnect();
    }, { rootMargin: "180px" });
    observer.observe(section.current);
    return () => observer.disconnect();
  }, []);
  return <section className="architecture-section" ref={section}>
    <div className="architecture-section__body">
      <h3>Architecture diagrams</h3>
      <label className="form-label" htmlFor={id}>Diagram type</label>
      <select className="form-select" id={id} value={index} onChange={event => {
        setIndex(Number(event.target.value));
        setRenderPreview(true);
      }}>
        {diagrams.map((diagram, position) => <option key={position} value={position}>
          {diagram.title ?? labels[diagram.diagram_type] ?? diagram.diagram_type}
        </option>)}
      </select>
      {renderPreview ? <MermaidPreview key={index} source={active.source} /> : <div className="obsidian-diagram-placeholder" aria-hidden="true" />}
      <details><summary>Mermaid source</summary><pre className="json">{active.source}</pre></details>
    </div>
  </section>;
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
      <label className="inline-form__label" htmlFor="arch-reject-note">
        Rejection note (required)
      </label>
      <textarea
        id="arch-reject-note"
        className="inline-form__textarea"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={3}
        required
      />
      <div className="inline-form__actions">
        <button className="btn btn--danger btn--sm" type="submit" disabled={busy || !note.trim()}>
          {busy ? "Rejectingâ€¦" : "Confirm rejection"}
        </button>
        <button className="btn btn--ghost btn--sm" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function ReviseForm({
  architecture,
  onRevise,
  onCancel,
  busy,
}: {
  architecture: Record<string, unknown>;
  onRevise: (summary: string, architecture: Record<string, unknown>) => void;
  onCancel: () => void;
  busy: boolean;
}) {
  const [summary, setSummary] = useState("");
  const [document, setDocument] = useState(JSON.stringify(architecture, null, 2));
  const [jsonError, setJsonError] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    try {
      const parsed = JSON.parse(document);
      if (summary.trim()) onRevise(summary.trim(), parsed);
    } catch { setJsonError("Enter a valid architecture JSON document."); }
  };
  return (
    <form className="inline-form" onSubmit={submit}>
      <label htmlFor="arch-revise-document">Revised architecture document (JSON)</label>
      <textarea id="arch-revise-document" className="form-textarea mono" rows={12} value={document} onChange={event => setDocument(event.target.value)} required />
      {jsonError && <p role="alert">{jsonError}</p>}
      <label className="inline-form__label" htmlFor="arch-revise-summary">
        Revision Change Summary (required)
      </label>
      <textarea
        id="arch-revise-summary"
        className="inline-form__textarea"
        value={summary}
        onChange={(e) => setSummary(e.target.value)}
        rows={3}
        placeholder="Detail what architectural decisions, boundaries, or constraints have been changed..."
        required
      />
      <div className="inline-form__actions">
        <button className="btn btn--primary btn--sm" type="submit" disabled={busy || !summary.trim()}>
          {busy ? "Revisingâ€¦" : "Submit Architecture Revision"}
        </button>
        <button className="btn btn--ghost btn--sm" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function ArchCard({
  arch,
  onRefresh,
  newest,
  onOpenPlanning,
}: {
  arch: Architecture;
  onRefresh: () => void;
  newest: boolean;
  onOpenPlanning?: () => void;
}) {
  const [{ busy, error, clearError }, run] = useApi();
  const [rejecting, setRejecting] = useState(false);
  const [revising, setRevising] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [note, setNote] = useState("");
  const [checkedValidation, setCheckedValidation] = useState<ArchitectureValidation | null>(null);
  const source = arch.validation?.source;
  const current = arch.source_current !== false;
  const allowed = newest ? ALLOWED[arch.status] : [];

  const doSubmit = async () => {
    const result = await run(() => orbitApi.submitArchitecture(arch.id, note.trim() || undefined));
    if (result) onRefresh();
  };
  const doApprove = async () => {
    const result = await run(() => orbitApi.approveArchitecture(arch.id, note.trim() || undefined));
    setConfirming(false);
    if (result) onRefresh();
  };
  const doReject = async (note: string) => {
    const result = await run(() => orbitApi.rejectArchitecture(arch.id, note));
    if (result) {
      setRejecting(false);
      onRefresh();
    }
  };
  const doRevise = async (summary: string, architecture: Record<string, unknown>) => {
    const result = await run(() =>
      orbitApi.reviseArchitecture(arch.id, { change_summary: summary, architecture })
    );
    if (result) {
      setRevising(false);
      onRefresh();
    }
  };

  const validation = checkedValidation ?? arch.validation;
  const validate = async () => {
    const checked = await run(() => orbitApi.architectureValidation(arch.id));
    if (checked) setCheckedValidation(checked);
  };

  return (
    <article className="card architecture-card">
      <div className="card__header">
        <div className="architecture-card__title-row">
          <span className="card__code">Architecture v{arch.version}</span>
          <StatusBadge status={arch.status} />
        </div>
        {arch.source_specification_id && (
          <span className="text-muted text-sm mono">
            SRS {source?.specification_version ? `v${source.specification_version} ` : ""}#{arch.source_specification_id}
          </span>
        )}
      </div>
      <div className="architecture-source">
        {source?.intake_version != null && <span>Intake v{source.intake_version}</span>}
        {source?.intelligence_report_version != null && <span>Intelligence v{source.intelligence_report_version}</span>}
        {source?.requirement_fingerprint && <details><summary>Requirement fingerprint</summary><code>{source.requirement_fingerprint}</code></details>}
      </div>
      <section className="architecture-overview" aria-label="Architecture overview">
        <div><span>Lifecycle</span><strong>{arch.status.replaceAll("_", " ")}</strong></div>
        <div><span>Source SRS</span><strong>{arch.source_specification_id ? `#${arch.source_specification_id}` : "Unavailable"}</strong></div>
        <div><span>Freshness</span><strong>{current ? "Current" : "Outdated"}</strong></div>
        <div><span>Requirement references</span><strong>{Object.keys(validation?.traceability ?? {}).length}</strong></div>
        <div><span>Review readiness</span><strong>{current && validation?.ready_for_review ? "Ready for review" : "Needs attention"}</strong></div>
      </section>
      {source?.architecture_v2_advisory && <AdvisorySummary report={source.architecture_v2_advisory} />}
      {arch.revision_summary && <p>{arch.revision_summary}</p>}
      {!current && <section className="architecture-section__body" role="status">
        <strong>Source requires reassessment</strong>
        <p>Approve the current SRS and create a design version from it.</p>
        {!!arch.change_impact?.added?.length && <p>Added requirements Â· {arch.change_impact.added.join(", ")}</p>}
        {!!arch.change_impact?.changed?.length && <p>Changed requirements Â· {arch.change_impact.changed.join(", ")}</p>}
        {!!arch.change_impact?.removed?.length && <p>Removed requirements Â· {arch.change_impact.removed.join(", ")}</p>}
        {Object.entries(arch.change_impact?.affected ?? {}).filter(([, ids]) => ids.length > 0).map(([group, ids]) =>
          <p key={group}>Affected {group.replaceAll("_", " ")} Â· {ids.join(", ")}</p>)}
      </section>}

      {/* Validation Panel */}
      {validation && (
        <div className={`validation-panel ${validation.ready_for_review ? "validation-panel--ready" : "validation-panel--blocked"}`}>
          <div className="validation-panel__header">
            <strong>Architecture validation </strong>
            <span>{current && validation.ready_for_review ? "Ready for human review" : "Action required before approval"}</span>
            <button className="btn btn--ghost btn--sm" type="button" disabled={busy} onClick={validate}>Run architecture validation</button>
          </div>

          {validation.errors && validation.errors.length > 0 && (
            <div className="validation-panel__issues validation-panel__issues--errors">
              <strong className="issue-heading">Blockers ({validation.errors.length})</strong>
              <ul>
                {validation.errors.map((e: ArchitectureIssue, i: number) => (
                  <li key={i}>
                    <strong>{e.code}</strong>{e.path ? ` (${e.path})` : ""}: {e.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {validation.warnings && validation.warnings.length > 0 && (
            <div className="validation-panel__issues validation-panel__issues--warnings">
              <strong className="issue-heading">Warnings ({validation.warnings.length})</strong>
              <ul>
                {validation.warnings.map((w: ArchitectureIssue, i: number) => (
                  <li key={i}>
                    <strong>{w.code}</strong>{w.path ? ` (${w.path})` : ""}: {w.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!!validation.recommendations?.length && <details>
            <summary>Recommendations ({validation.recommendations.length})</summary>
            <ul>{validation.recommendations.map((item, index) => <li key={index}>{item.message}</li>)}</ul>
          </details>}

          {validation.uncovered_requirement_ids && validation.uncovered_requirement_ids.length > 0 && (
            <p className="card__meta">
              Uncovered Requirements: {validation.uncovered_requirement_ids.join(", ")}
            </p>
          )}
        </div>
      )}

      {arch.review_note && (
        <p className="card__meta">Review note Â· {arch.review_note}</p>
      )}
      {arch.reviewer_id && <p className="card__meta">Reviewed by {arch.reviewer_id}</p>}

      {arch.status === "rejected" && (
        <p className="card__meta text-danger">
          This architecture was rejected. Generate a new version after revising the project context.
        </p>
      )}

      <details className="diagram-details">
        <summary>Architecture document</summary>
        <Json value={arch.architecture} />
      </details>

      <ArchitectureWorkspace key={arch.id} architectureId={arch.id} stale={!current} />
      <ArchitectureSections arch={{ ...arch, validation }} />
      {!!arch.diagrams?.length && <ArchitectureDiagrams diagrams={arch.diagrams} />}

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {rejecting ? (
        <RejectForm
          onReject={doReject}
          onCancel={() => {
            setRejecting(false);
            clearError();
          }}
          busy={busy}
        />
      ) : revising ? (
        <ReviseForm
          architecture={arch.architecture ?? {}}
          onRevise={doRevise}
          onCancel={() => {
            setRevising(false);
            clearError();
          }}
          busy={busy}
        />
      ) : (
        <>
        {current && (allowed.includes("submit") || allowed.includes("approve")) && <div>
          <label htmlFor="architecture-review-note" className="form-label">Review note (optional)</label>
          <textarea id="architecture-review-note" className="form-textarea" rows={2} maxLength={10000}
            value={note} onChange={event => setNote(event.target.value)} />
        </div>}
        <div className="card__actions">
          {current && allowed.includes("submit") && (
            <button className="btn btn--primary btn--sm" onClick={doSubmit} disabled={busy || !validation?.ready_for_review}>
              Submit for review
            </button>
          )}
          {current && allowed.includes("approve") && (
            <button
              className="btn btn--success btn--sm"
              onClick={() => setConfirming(true)}
              disabled={busy || !validation?.ready_for_review}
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
          {current && newest && arch.status !== "in_review" && (
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={() => setRevising(true)}
              disabled={busy}
            >
              Revise Architecture
            </button>
          )}
          {current && arch.status === "approved" && onOpenPlanning &&
            <button type="button" className="btn btn--secondary btn--sm" onClick={onOpenPlanning}>Open project planning</button>}
        </div>
        </>
      )}

      <ConfirmationDialog
        open={confirming}
        title="Approve architecture?"
        description={`Approve architecture version ${arch.version} for this project?`}
        confirmLabel="Approve architecture"
        busy={busy}
        onConfirm={() => void doApprove()}
        onCancel={() => setConfirming(false)}
      />
    </article>
  );
}

function AdvisorySummary({ report }: { report: Record<string, unknown> }) {
  const advisory = report as { mode?: string; status?: string; stages?: Record<string, { status?: string; fingerprint?: string }>; review?: { status?: string; critic?: Record<string, unknown>; repair?: Record<string, unknown>; repair_applied?: boolean } };
  return <details className="architecture-advisory"><summary>Architecture intelligence Â· {advisory.status ?? "recorded"}</summary>
    <p>Advisory output requires human review and does not approve or modify the architecture.</p>
    {advisory.stages && <dl>{Object.entries(advisory.stages).map(([name, stage]) => <div key={name}><dt>{name.replaceAll("_", " ")}</dt><dd>{stage.status ?? "unavailable"}</dd></div>)}</dl>}
    {advisory.review?.status && <p>Semantic review: {advisory.review.status}</p>}
    {advisory.review?.repair && <p>A bounded repair proposal was generated; automatic application: {advisory.review.repair_applied ? "yes" : "no"}.</p>}
  </details>;
}

const failureMessages: Record<string, string> = {
  OllamaRequestTimeout: "The configured model reached its request deadline.",
  OllamaModelNotFound: "The configured model is unavailable.",
  OllamaResourceError: "The local model could not load with the available memory.",
  OllamaUnavailable: "The local model service was unavailable.",
  timeout: "The configured provider timed out.",
  section_validation_failed: "The proposed design failed section validation.",
  invalid_section_output: "The model returned invalid structured output.",
  output_truncated: "The model reached its output limit.",
  section_context_too_large: "The section's approved context exceeded the supported size.",
  component_placement_missing: "A component needs a module, type and runtime boundary.",
  invalid_component_placement: "A placement references an unknown or duplicate component.",
  invalid_interface_owner: "An interface needs a declared owning component and a contract.",
  invalid_module_design: "A module needs a concrete responsibility and cannot depend on itself.",
  module_self_dependency: "A module cannot declare itself as a dependency.",
  invalid_api_authorization_binding: "An authorization binding references an unknown or unprotected endpoint.",
  database_deployment_missing: "The database needs deployment and storage details.",
};

function GenerationPanel({ job, onCancel, onRetry, busy, disconnected }: {
  job: BackgroundJob; onCancel: () => void; onRetry: () => void; busy: boolean; disconnected: boolean;
}) {
  const [now, setNow] = useState(Date.now);
  const active = job.status === "queued" || job.status === "running";
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  const timestamp = (value: string) => Date.parse(value.endsWith("Z") ? value : `${value}Z`);
  const elapsed = job.started_at ? Math.max(0, Math.floor(((job.completed_at ? timestamp(job.completed_at) : now)
    - timestamp(job.started_at)) / 1000)) : null;
  const status = job.cancellation_requested && active ? "Cancellation requested"
    : job.status === "queued" ? "Waiting for an architecture worker"
    : job.status === "running" ? "Generating architecture"
    : job.status === "completed" ? "Draft saved" : job.status === "cancelled" ? "Generation cancelled" : "Generation needs attention";
  return <section className="card architecture-generation" aria-labelledby="architecture-generation-title">
    <div className="card__header card__header--split">
      <div>
        <h3 id="architecture-generation-title" className="card__title">Architecture generation</h3>
        <p className="card__meta" role="status">{status}{job.generation?.current_stage ? ` Â· ${job.generation.current_stage}` : ""}</p>
        {elapsed !== null && <p className="card__meta">Elapsed {Math.floor(elapsed / 60)}m {elapsed % 60}s</p>}
      </div>
      <div className="page-actions">
        {active && <button type="button" className="btn btn--secondary btn--sm" disabled={busy || job.cancellation_requested}
          onClick={onCancel}>Cancel generation</button>}
        {(job.status === "failed" || job.status === "cancelled") && <button type="button" className="btn btn--secondary btn--sm"
          disabled={busy} onClick={onRetry}>Resume generation</button>}
      </div>
    </div>
    {disconnected && <p role="status" className="card__meta">Progress is temporarily unavailable. ORBIT will check again automatically.</p>}
    {job.error && <p className="text-danger">{job.error}</p>}
    {job.generation?.validation_status && <p className="card__meta">Validation Â· {job.generation.validation_status.replaceAll("_", " ")}</p>}
    {job.generation && <ul className="architecture-generation__sections">
      {Object.entries(job.generation.sections).map(([name, section]) => <li key={name}>
        <strong>{name === "api" ? "API" : name}</strong>
        <span>{section.reused ? "Completed Â· reused" : section.status}</span>
        {section.category && <p>{(section.issues ?? []).map(code => failureMessages[code]).filter(Boolean).join(" ")
          || failureMessages[section.category] || "This section could not be completed."}</p>}
        {!!section.blocked_by.length && <p>Waiting for {section.blocked_by.join(", ")}</p>}
      </li>)}
    </ul>}
  </section>;
}

export function ArchitecturePage({ projectId, projectName, onOpenPlanning }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [archs, setArchs] = useState<Architecture[]>([]);
  const [manualOpen, setManualOpen] = useState(false);
  const [manualContent, setManualContent] = useState("{}");
  const [manualNote, setManualNote] = useState("");
  const [manualError, setManualError] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [job, setJob] = useState<BackgroundJob | null>(null);
  const [progressUnavailable, setProgressUnavailable] = useState(false);
  const jobActive = job?.status === "queued" || job?.status === "running";
  const active = archs.find(item => item.id === selectedId) ?? archs[0];

  const saveManual = async (event: FormEvent) => {
    event.preventDefault();
    let document: Record<string, unknown>;
    try { document = JSON.parse(manualContent); }
    catch { setManualError("Enter a valid architecture JSON document."); return; }
    const saved = await run(() => orbitApi.createArchitectureDraft(projectId, document, manualNote));
    if (saved) { setManualOpen(false); setManualError(""); setSelectedId(null); await load(); }
  };

  const load = async () => {
    const data = await run(() => orbitApi.architectures(projectId));
    if (data) setArchs(data);
  };

  useEffect(() => {
    setSelectedId(null);
    setArchs([]);
    setJob(null);
    const controller = new AbortController();
    void orbitApi.architectureGeneration(projectId, controller.signal).then(value => {
      if (!controller.signal.aborted && value?.job_id) setJob(current => current ?? value);
    }).catch(() => {});
    void load();
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const activeJobId = jobActive ? job.job_id : undefined;
  useEffect(() => {
    if (!activeJobId) return;
    const controller = new AbortController();
    let timer: number;
    const poll = async () => {
      try {
        const latest = await orbitApi.architectureGeneration(projectId, controller.signal);
        if (controller.signal.aborted) return;
        setProgressUnavailable(false);
        setJob(latest);
        if (latest?.status === "completed") { setSelectedId(null); void load(); }
      } catch {
        if (!controller.signal.aborted) setProgressUnavailable(true);
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(poll, 2000);
      }
    };
    timer = window.setTimeout(poll, 1000);
    return () => { controller.abort(); window.clearTimeout(timer); };
    // Poll for the lifetime of the active job, including across its status updates.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, activeJobId]);

  const generate = async (resumeJobId?: string) => {
    const queued = await run(() => orbitApi.queueArchitecture(projectId, resumeJobId));
    if (queued) { setProgressUnavailable(false); setJob(queued); }
  };

  const cancelGeneration = async (jobId: string) => {
    const cancelled = await run(() => orbitApi.cancelJob(projectId, jobId));
    if (cancelled) setJob(cancelled);
  };

  return (
    <div className="architecture-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Software Architecture & System Design</h2>
            {projectName && <p className="card__subtitle">{projectName}</p>}
            <p className="card__subtitle">
              Component topologies, service boundaries, data pipelines, and validation constraints.
            </p>
          </div>
          <div className="page-actions">
            <button className="btn btn--secondary btn--sm" onClick={() => { setManualOpen(true); clearError(); }} disabled={busy || jobActive}>Add architecture draft</button>
            <button className="btn btn--primary btn--sm" onClick={() => void generate()} disabled={busy || jobActive}>
              Generate architecture
            </button>
          </div>
        </div>
      </div>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}
      {job && <GenerationPanel job={job} busy={busy} disconnected={progressUnavailable}
        onCancel={() => void cancelGeneration(job.job_id)} onRetry={() => void generate(job.job_id)} />}

      {manualOpen && <section className="card">
        <h3>Reviewable architecture draft</h3>
        <p>Enter a design linked to the approved requirement IDs. The same validation and approval steps apply to manually entered designs.</p>
        {manualError && <p role="alert" className="form-error">{manualError}</p>}
        <form onSubmit={saveManual}>
          <label className="form-label" htmlFor="manual-architecture">Architecture document (JSON)</label>
          <textarea id="manual-architecture" className="form-textarea mono" rows={12} value={manualContent} onChange={event => setManualContent(event.target.value)} required />
          <label className="form-label" htmlFor="manual-architecture-note">Design notes</label>
          <textarea id="manual-architecture-note" className="form-textarea" rows={3} value={manualNote} onChange={event => setManualNote(event.target.value)} minLength={10} required />
          <div className="page-actions"><button className="btn btn--primary" disabled={busy}>Save architecture draft</button><button type="button" className="btn btn--ghost" onClick={() => setManualOpen(false)}>Cancel draft</button></div>
        </form>
      </section>}

      {busy && archs.length === 0 ? (
        <Empty>Loadingâ€¦</Empty>
      ) : archs.length === 0 ? (
        <Empty>{jobActive ? "A draft will appear when all architecture sections finish."
          : job && (job.status === "failed" || job.status === "cancelled")
            ? "Resume generation to keep the completed sections."
            : 'No architecture designs created yet. Click "Generate architecture" to design a system based on your approved specification.'}</Empty>
      ) : active && (
        <>
          <div className="card">
            <label className="form-label" htmlFor="architecture-version">Version history</label>
            <select className="form-select" id="architecture-version" value={selectedId ?? ""} onChange={event =>
              setSelectedId(event.target.value ? Number(event.target.value) : null)}>
              <option value="">Latest Â· v{archs[0].version} Â· {archs[0].status.replace("_", " ")}</option>
              {archs.slice(1).map(item => <option key={item.id} value={item.id}>v{item.version} Â· {item.status.replace("_", " ")}</option>)}
            </select>
          </div>
          <ArchCard key={active.id} arch={active} newest={active.id === archs[0].id} onOpenPlanning={onOpenPlanning} onRefresh={load} />
        </>
      )}
    </div>
  );
}
