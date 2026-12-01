import {
  Activity, ArrowUpRight, Bot, Check, Circle, CircleAlert, CircleDot, ClipboardCheck, CodeXml,
  FileCheck2, FlaskConical, Folder, Lightbulb, ListChecks, ListTodo, Network, Rocket, Sparkles,
  type LucideIcon,
} from "lucide-react";
import type { AgentExecution, AuditEvent, Project } from "../../api";
import type { Stage } from "../../app/StageNavigation";
import { Empty, StatusBadge } from "../../components/index";

type MetricProps = {
  icon: LucideIcon;
  label: string;
  value?: string | number;
  detail: string;
  state?: "loading" | "unavailable";
  onOpen?: () => void;
};

export function MetricCard({ icon: Icon, label, value, detail, state, onOpen }: MetricProps) {
  const contents = <>
    <span className="obsidian-metric__top">
      <span className="obsidian-icon"><Icon size={18} aria-hidden="true" /></span>
      {onOpen && <ArrowUpRight size={14} className="obsidian-metric__link" aria-hidden="true" />}
    </span>
    <span className="obsidian-metric__label">{label}</span>
    <strong className="obsidian-metric__value">{value ?? "—"}</strong>
    <small className="obsidian-metric__detail">{state === "loading" ? "Loading…" : detail}</small>
  </>;
  return onOpen ? (
    <button type="button" className="obsidian-metric obsidian-metric--link" onClick={onOpen} data-state={state} data-value-kind={typeof value}>{contents}</button>
  ) : <div className="obsidian-metric" data-state={state} data-value-kind={typeof value}>{contents}</div>;
}

export type LifecycleStatus = "complete" | "in progress" | "not started" | "blocked" | "revision required" | "unavailable" | "not applicable";
export type LifecycleStep = { name: string; destination: Stage; status: LifecycleStatus; detail?: string };

const lifecycleIcons = [Lightbulb, Sparkles, ListChecks, FileCheck2, Network, ListTodo, CodeXml, FlaskConical, Rocket, Activity];

export function ProjectLifecycle({ steps, onOpen }: { steps: LifecycleStep[]; onOpen: (stage: Stage) => void }) {
  const current = steps.find((step) => !["complete", "not applicable"].includes(step.status));
  return (
    <section className="obsidian-panel obsidian-lifecycle" aria-labelledby="obsidian-lifecycle-title">
      <div className="obsidian-panel__header">
        <h3 id="obsidian-lifecycle-title">Project Lifecycle</h3>
        {current && <span className="obsidian-lifecycle__current">{current.name} · {current.status}</span>}
      </div>
      <ol className="obsidian-lifecycle__track">
        {steps.map((step, index) => {
          const Icon = step.status === "complete" ? Check
            : step.status === "blocked" || step.status === "revision required" ? CircleAlert
            : step.status === "unavailable" ? Circle : lifecycleIcons[index];
          return (
            <li key={step.name} data-status={step.status} data-current={step === current || undefined}>
              <button type="button" onClick={() => onOpen(step.destination)} aria-current={step === current ? "step" : undefined}
                title={step.detail ?? `${step.name}: ${step.status}`}>
                <span className="obsidian-lifecycle__icon"><Icon size={17} aria-hidden="true" /></span>
                <span>{step.name}</span>
                <span className="sr-only">{step.status}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function recordedTime(value?: string | null) {
  if (!value) return NaN;
  const timestamp = /T.*(?:Z|[+-]\d\d:\d\d)$/i.test(value) ? value : `${value}Z`;
  return Date.parse(timestamp);
}

function formatDate(value?: string | null, includeTime = false) {
  const timestamp = recordedTime(value);
  if (!Number.isFinite(timestamp)) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", ...(includeTime ? { timeStyle: "short" } : {}),
  }).format(timestamp);
}

type ProjectSummary = {
  currentStage?: string;
  finishedSteps: number;
  applicableSteps: number;
  health: string;
  lastUpdated?: string;
};

export function ActiveProjects({
  projects, projectId, selected, onSelect, onViewAll,
}: {
  projects: Project[];
  projectId: number;
  selected?: ProjectSummary;
  onSelect: (id: number) => void;
  onViewAll: () => void;
}) {
  const rows = [...projects].sort((left, right) => {
    if (left.id === projectId) return -1;
    if (right.id === projectId) return 1;
    return recordedTime(right.created_at) - recordedTime(left.created_at) || right.id - left.id;
  }).slice(0, 6);
  return (
    <section className="obsidian-panel obsidian-projects" aria-labelledby="obsidian-projects-title">
      <div className="obsidian-panel__header">
        <h3 id="obsidian-projects-title"><Folder size={18} aria-hidden="true" /> Active Projects</h3>
        <button type="button" className="obsidian-link" onClick={onViewAll}>View all <ArrowUpRight size={14} aria-hidden="true" /></button>
      </div>
      {rows.length === 0 ? <Empty>No active projects.</Empty> : (
        <div className="obsidian-table-scroll" role="region" tabIndex={0} aria-label="Active project details">
          <table className="obsidian-table">
            <thead><tr>
              <th scope="col">Project</th><th scope="col">Current stage</th><th scope="col">Progress</th>
              <th scope="col">Health</th><th scope="col">Last updated</th><th scope="col"><span className="sr-only">Actions</span></th>
            </tr></thead>
            <tbody>{rows.map((row) => {
              const summary = row.id === projectId ? selected : undefined;
              return (
                <tr key={row.id} data-selected={row.id === projectId || undefined}>
                  <th scope="row"><span className="obsidian-table__name">{row.name}</span><StatusBadge status={row.status} /></th>
                  <td>{summary?.currentStage ?? "—"}</td>
                  <td>{summary ? <span className="obsidian-table__progress">
                    <progress value={summary.finishedSteps} max={summary.applicableSteps} aria-label={`${row.name} verified lifecycle milestones`} />
                    <small>{summary.finishedSteps}/{summary.applicableSteps} verified</small>
                  </span> : "—"}</td>
                  <td>{summary?.health ?? "—"}</td>
                  <td>{summary?.lastUpdated ? <time dateTime={summary.lastUpdated}>{formatDate(summary.lastUpdated)}</time> : "—"}</td>
                  <td><button type="button" className="obsidian-link" aria-label={`Open ${row.name}`} onClick={() => onSelect(row.id)}>
                    <ArrowUpRight size={17} aria-hidden="true" />
                  </button></td>
                </tr>
              );
            })}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function RecentActivity({
  events, project, onOpen,
}: { events?: AuditEvent[]; project?: Project; onOpen: (stage: Stage) => void }) {
  const items = events?.slice().sort((a, b) => recordedTime(b.occurred_at) - recordedTime(a.occurred_at)).slice(0, 5);
  return (
    <section className="obsidian-panel" aria-labelledby="obsidian-activity-title">
      <div className="obsidian-panel__header">
        <h3 id="obsidian-activity-title"><Activity size={18} aria-hidden="true" /> Recent Activity</h3>
        {project && <button className="obsidian-link" type="button" onClick={() => onOpen("Activity")}>View audit trail <ArrowUpRight size={14} aria-hidden="true" /></button>}
      </div>
      {!items?.length ? (
        <Empty>{!project ? "Select a project to view its activity."
          : events === undefined ? "Recent activity could not be loaded." : "No recent audit events recorded for this project."}</Empty>
      ) : (
        <ul className="obsidian-activity">
          {items.map((item) => (
            <li key={item.id}>
              <span className="obsidian-icon"><ClipboardCheck size={15} aria-hidden="true" /></span>
              <div>
                <strong>{item.action.replaceAll("_", " ").replaceAll(".", " · ")}</strong>
                <small>{project?.name} · {item.actor_id ?? item.actor_type}</small>
              </div>
              <time dateTime={item.occurred_at}>{formatDate(item.occurred_at, true)}</time>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function AgentOverview({ agents, projectId, onOpen }: { agents?: AgentExecution[]; projectId: number; onOpen: () => void }) {
  return (
    <section className="obsidian-panel obsidian-agent-panel" aria-labelledby="obsidian-agents-title">
      <div className="obsidian-panel__header">
        <h3 id="obsidian-agents-title"><Bot size={18} aria-hidden="true" /> Multi-Agent Orchestration</h3>
        {projectId > 0 && <button type="button" className="obsidian-link" onClick={onOpen}>Explore agents <ArrowUpRight size={14} aria-hidden="true" /></button>}
      </div>
      {!agents?.length ? (
        <Empty>{!projectId ? "Select a project to view its agent runs."
          : agents === undefined ? "Agent activity could not be loaded." : "No agent executions have been recorded for this project."}</Empty>
      ) : (
        <ul className="obsidian-agents">
          {agents.slice(0, 4).map((agent) => (
            <li key={agent.id}>
              <CircleDot size={14} aria-hidden="true" />
              <span>Agent execution #{agent.id}</span>
              <StatusBadge status={agent.status} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
