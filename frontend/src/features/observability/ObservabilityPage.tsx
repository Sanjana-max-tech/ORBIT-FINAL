import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, Bot, BriefcaseBusiness, CircleAlert, Clock3, RefreshCw, Search, Workflow } from "lucide-react";
import { orbitApi, type AIExecutionTrace, type AuditEvent, type BackgroundJob } from "../../api";
import { Empty } from "../../components/index";
import type { Stage } from "../../app/StageNavigation";
import "./observability.css";

type Props = { projectId: number; onNavigateStage: (stage: Stage) => void };
type Source = "audit" | "ai" | "jobs";
type FeedItem = {
  id: string;
  source: Source;
  title: string;
  detail: string;
  timestamp: string;
  status: string;
  failed: boolean;
};
type FeedState = { events: AuditEvent[]; traces: AIExecutionTrace[]; jobs: BackgroundJob[] };

const EMPTY_FEEDS: FeedState = { events: [], traces: [], jobs: [] };

function readableStatus(value: string) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function toFeedItems(data: FeedState): FeedItem[] {
  const events: FeedItem[] = data.events.map((event) => ({
    id: `audit-${event.id}`,
    source: "audit",
    title: event.action,
    detail: `${event.entity_type || "Project event"}${event.actor_id ? ` · ${event.actor_id}` : " · system"}`,
    timestamp: event.occurred_at,
    status: event.category,
    failed: false,
  }));
  const traces: FeedItem[] = data.traces.map((trace) => {
    const failed = Boolean(trace.error_category) || ["failed", "error"].includes((trace.response_status || "").toLowerCase());
    return {
      id: `ai-${trace.execution_id}`,
      source: "ai",
      title: trace.operation,
      detail: `${trace.provider} · ${trace.model_name}${trace.duration_ms != null ? ` · ${trace.duration_ms} ms` : ""}`,
      timestamp: trace.started_at,
      status: trace.response_status || trace.validation_status || (failed ? "failed" : "completed"),
      failed,
    };
  });
  const jobs: FeedItem[] = data.jobs.map((job) => ({
    id: `job-${job.job_id}`,
    source: "jobs",
    title: job.job_type.replaceAll("_", " "),
    detail: `Job ${job.job_id.slice(0, 8)} · ${job.attempt_count} attempt${job.attempt_count === 1 ? "" : "s"}${job.error ? ` · ${job.error}` : ""}`,
    timestamp: job.completed_at || job.started_at || job.created_at,
    status: job.status,
    failed: job.status === "failed",
  }));
  return [...events, ...traces, ...jobs].sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
}

export function ObservabilityPage({ projectId, onNavigateStage }: Props) {
  const [feeds, setFeeds] = useState<FeedState>(EMPTY_FEEDS);
  const [failedFeeds, setFailedFeeds] = useState<string[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<"all" | Source>("all");
  const [query, setQuery] = useState("");
  const requestId = useRef(0);

  const refresh = useCallback(async () => {
    const currentRequest = ++requestId.current;
    setBusy(true);
    setError(null);
    const results = await Promise.allSettled([
      orbitApi.activity(projectId),
      orbitApi.aiExecutions(projectId),
      orbitApi.jobs(projectId),
    ]);
    if (currentRequest !== requestId.current) return;

    const names = ["Audit events", "AI traces", "Background jobs"];
    const next: FeedState = { ...EMPTY_FEEDS };
    const failures: string[] = [];
    results.forEach((result, index) => {
      if (result.status === "rejected") {
        failures.push(names[index]);
        return;
      }
      if (index === 0) next.events = result.value as AuditEvent[];
      if (index === 1) next.traces = result.value as AIExecutionTrace[];
      if (index === 2) next.jobs = result.value as BackgroundJob[];
    });
    setFeeds(next);
    setFailedFeeds(failures);
    setLoaded(true);
    if (failures.length === results.length) setError("ORBIT could not load any telemetry sources. Check the connection and try again.");
    setBusy(false);
  }, [projectId]);

  useEffect(() => {
    void refresh();
    return () => { requestId.current += 1; };
  }, [refresh]);

  const items = useMemo(() => toFeedItems(feeds), [feeds]);
  const visibleItems = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return items.filter((item) => (source === "all" || item.source === source)
      && (!normalized || `${item.title} ${item.detail} ${item.status}`.toLowerCase().includes(normalized)));
  }, [items, query, source]);
  const failedRuns = feeds.traces.filter((trace) => Boolean(trace.error_category)
    || ["failed", "error"].includes((trace.response_status || "").toLowerCase())).length;
  const failedJobs = feeds.jobs.filter((job) => job.status === "failed").length;
  const activeJobs = feeds.jobs.filter((job) => job.status === "queued" || job.status === "running").length;
  const availableSources = 3 - failedFeeds.length;

  return (
    <main className="observability-view" aria-labelledby="observability-title">
      <header className="observability-heading">
        <div>
          <p className="observability-eyebrow"><Activity size={14} aria-hidden="true" /> Project operations</p>
          <h2 id="observability-title">Observability &amp; Operations</h2>
          <p className="observability-subtitle">A project-scoped view of recorded audit events, AI executions, and background work.</p>
        </div>
        <button type="button" className="btn btn--secondary" onClick={() => void refresh()} disabled={busy}>
          <RefreshCw size={15} className={busy ? "observability-spin" : undefined} aria-hidden="true" />
          {busy ? "Refreshing" : "Refresh data"}
        </button>
      </header>

      <section className="observability-source-status" aria-label="Telemetry source status">
        <div className="observability-live-indicator" aria-hidden="true" />
        <div className="observability-source-copy">
          <strong>{loaded ? `${availableSources} of 3 data sources available` : "Loading project telemetry"}</strong>
          <span>Values are drawn from the selected project’s ORBIT APIs.</span>
        </div>
        <span className={`observability-source-pill ${failedFeeds.length ? "is-warning" : "is-ready"}`}>
          {failedFeeds.length ? `${failedFeeds.length} source${failedFeeds.length === 1 ? "" : "s"} unavailable` : "Project scope"}
        </span>
      </section>

      {error && <div className="observability-error" role="alert"><CircleAlert size={17} aria-hidden="true" /><span>{error}</span></div>}
      {failedFeeds.length > 0 && !error && (
        <div className="observability-partial" role="status">
          Partial data: {failedFeeds.join(", ")} could not be loaded. Other sources remain available.
        </div>
      )}

      <section className="observability-metrics" aria-label="Project telemetry summary">
        <article className="observability-metric">
          <span className="observability-metric__label"><Activity size={15} aria-hidden="true" /> Audit events</span>
          <strong>{loaded && !failedFeeds.includes("Audit events") ? feeds.events.length : "—"}</strong>
          <span>Recent records returned</span>
        </article>
        <article className="observability-metric">
          <span className="observability-metric__label"><Bot size={15} aria-hidden="true" /> AI executions</span>
          <strong>{loaded && !failedFeeds.includes("AI traces") ? feeds.traces.length : "—"}</strong>
          <span>{failedRuns} failed in loaded history</span>
        </article>
        <article className="observability-metric">
          <span className="observability-metric__label"><Workflow size={15} aria-hidden="true" /> Active jobs</span>
          <strong>{loaded && !failedFeeds.includes("Background jobs") ? activeJobs : "—"}</strong>
          <span>{failedJobs} failed in loaded history</span>
        </article>
        <article className="observability-metric">
          <span className="observability-metric__label"><BriefcaseBusiness size={15} aria-hidden="true" /> Loaded signals</span>
          <strong>{loaded ? items.length.toLocaleString() : "—"}</strong>
          <span>Across available project sources</span>
        </article>
      </section>

      <section className="observability-panel" aria-labelledby="observability-feed-title">
        <div className="observability-panel__heading">
          <div>
            <h3 id="observability-feed-title">Project signal stream</h3>
            <p>Latest recorded activity, model traces, and job state changes.</p>
          </div>
          <div className="observability-shortcuts" aria-label="Open detailed views">
            <button type="button" onClick={() => onNavigateStage("Activity")}>Audit trail</button>
            <button type="button" onClick={() => onNavigateStage("AIExecutions")}>Execution history</button>
            <button type="button" onClick={() => onNavigateStage("Jobs")}>Background jobs</button>
          </div>
        </div>

        <div className="observability-filters">
          <label className="observability-search">
            <Search size={15} aria-hidden="true" />
            <span className="sr-only">Search project signals</span>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search actions, services, or status" />
          </label>
          <label className="observability-select-label" htmlFor="observability-source">Source</label>
          <select id="observability-source" value={source} onChange={(event) => setSource(event.target.value as "all" | Source)}>
            <option value="all">All sources</option>
            <option value="audit">Audit</option>
            <option value="ai">AI executions</option>
            <option value="jobs">Background jobs</option>
          </select>
          <span className="observability-result-count">{visibleItems.length} signals</span>
        </div>

        {!loaded || (busy && items.length === 0) ? <Empty>Loading project telemetry…</Empty>
          : visibleItems.length === 0 ? <Empty>{items.length ? "No signals match these filters." : "No project telemetry has been recorded yet."}</Empty>
            : (
              <div className="table-responsive">
                <table className="data-table observability-table">
                  <thead><tr><th>Source</th><th>Event</th><th>Details</th><th>Status</th><th><Clock3 size={13} aria-label="Time" /></th></tr></thead>
                  <tbody>{visibleItems.map((item) => (
                    <tr key={item.id}>
                      <td><span className={`observability-tag observability-tag--${item.source}`}>{item.source === "ai" ? "AI trace" : item.source === "jobs" ? "Job" : "Audit"}</span></td>
                      <td><strong>{item.title}</strong></td>
                      <td className="observability-detail">{item.detail}</td>
                      <td><span className={`observability-state ${item.failed ? "is-failed" : ""}`}>{readableStatus(item.status)}</span></td>
                      <td className="mono text-sm"><time dateTime={item.timestamp}>{Number.isNaN(Date.parse(item.timestamp)) ? "Unknown" : new Date(item.timestamp).toLocaleString()}</time></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
      </section>
    </main>
  );
}
