import { lazy, Suspense, useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, CircleHelp, Folder, Gauge, ListChecks, Network, Orbit, Sparkles, Users, X } from "lucide-react";
import { ApiError, isOpenClarification, orbitApi, type Project } from "../../api";
import { CreateProjectForm } from "../../app/CreateProjectForm";
import type { Stage } from "../../app/StageNavigation";
import { Empty, ErrorDisplay, Loading, StatusBadge } from "../../components/index";
import { PanelBoundary } from "../../components/PanelBoundary";
import { useApi } from "../../hooks/useApi";
import {
  ActiveProjects, AgentOverview, MetricCard, ProjectLifecycle, RecentActivity, recordedTime, type LifecycleStep,
} from "./DashboardPanels";
import { ProjectIntelligenceGraph, type GraphModule } from "./ProjectIntelligenceGraph";
import "./dashboard.css";
import "./dashboard-redesign.css";

const DashboardAnalytics = lazy(() => import("./DashboardAnalytics").then(({ DashboardAnalytics }) => ({ default: DashboardAnalytics })));
const inReview = new Set(["submitted_for_review", "pending_review", "in_review"]);
const inactiveProject = new Set(["approved", "completed", "archived", "cancelled"]);

type Props = {
  projectId: number;
  projects?: Project[];
  projectsLoading?: boolean;
  projectsUnavailable?: boolean;
  onSelectProject?: (id: number) => void;
  onNavigateStage?: (stage: Stage) => void;
  onProjectCreated?: (id: number, intake: boolean) => void;
};

function resultValue<T>(result: PromiseSettledResult<T>) {
  return result.status === "fulfilled" ? result.value : undefined;
}

function latestVersion<T>(result: PromiseSettledResult<T>) {
  if (result.status === "rejected" && result.reason instanceof ApiError && result.reason.status === 404) return null;
  return resultValue(result);
}

async function loadDashboard(projectId: number) {
  const project = await orbitApi.project(projectId);
  const [requirementRows, questionRows, specVersion, archVersion, planRows, agentRows, auditRows, deliveryStatus, intakeVersion, traces, workforce] = await Promise.allSettled([
    orbitApi.requirements(projectId),
    orbitApi.clarifications(projectId),
    orbitApi.latestSpecification(projectId),
    orbitApi.latestArchitecture(projectId),
    orbitApi.plans(projectId),
    orbitApi.agentExecutions(projectId),
    orbitApi.activity(projectId),
    orbitApi.deliveryStatus(projectId),
    project.intake_revision ? orbitApi.intake(projectId) : Promise.resolve(null),
    orbitApi.aiExecutions(projectId),
    orbitApi.workforceSummary(projectId),
  ]);
  return {
    project, requirements: resultValue(requirementRows), clarifications: resultValue(questionRows),
    specification: latestVersion(specVersion), architecture: latestVersion(archVersion), plans: resultValue(planRows),
    agents: resultValue(agentRows), activities: resultValue(auditRows), delivery: resultValue(deliveryStatus),
    intake: resultValue(intakeVersion), traces: resultValue(traces), workforce: resultValue(workforce),
  };
}

type Snapshot = Awaited<ReturnType<typeof loadDashboard>>;
type Status = LifecycleStep["status"];

function reviewStatus(status: string | undefined, validationBlocked = false): Status {
  if (status === "approved") return "complete";
  if (status === "rejected") return "revision required";
  if (validationBlocked) return "blocked";
  return status ? "in progress" : "not started";
}

function workflow(data: Snapshot): LifecycleStep[] {
  const { project, intake, requirements, clarifications, specification, architecture, plans, delivery } = data;
  const currentPlan = plans?.reduce<(NonNullable<typeof plans>)[number] | undefined>(
    (latest, candidate) => !latest || candidate.revision > latest.revision ? candidate : latest, undefined);
  const tasks = currentPlan?.tasks ?? [];
  const verified = requirements?.filter((row) => row.status === "validated").length ?? 0;
  const hasQuestions = clarifications?.some(isOpenClarification);
  const finished = project.status === "completed";

  const intakeStatus = intake === null ? "not applicable" : intake === undefined ? "unavailable"
    : intake.state === "CONFIRMED" ? "complete" : intake.readiness === "BLOCKED" ? "blocked" : "in progress";
  const requirementsStatus = !requirements ? "unavailable" : requirements.length && verified === requirements.length ? "complete"
    : hasQuestions ? "blocked" : requirements.length ? "in progress" : "not started";
  const developmentStatus = plans === undefined ? "unavailable" : tasks.some((task) => task.task_status === "blocked") ? "blocked"
    : tasks.length && tasks.every((task) => task.task_status === "completed") ? "complete"
    : tasks.some((task) => ["in_progress", "running", "completed"].includes(task.task_status)) ? "in progress" : "not started";

  return [
    { name: "Idea", destination: "Projects", status: "complete", detail: "Project registered" },
    { name: "AI Intake", destination: "Projects", status: intakeStatus, detail: intake === null ? "Standard project entry" : undefined },
    { name: "Requirements", destination: "Requirements", status: requirementsStatus },
    { name: "Specification", destination: "Specification", status: specification === undefined ? "unavailable"
      : reviewStatus(specification?.status, Boolean(specification && !inReview.has(specification.status) && specification.readiness?.status === "needs_clarification")) },
    { name: "Architecture", destination: "Architecture", status: architecture === undefined ? "unavailable"
      : reviewStatus(architecture?.status, Boolean(architecture?.validation?.errors?.length)) },
    { name: "Planning", destination: "Planning", status: plans === undefined ? "unavailable"
      : reviewStatus(currentPlan?.status, currentPlan?.planning?.validation.ready === false) },
    { name: "Development", destination: "Development", status: developmentStatus },
    { name: "Testing", destination: "Testing", status: !delivery ? "unavailable" : !delivery.configured ? "not started"
      : delivery.checks_current && delivery.checks?.passed ? "complete" : delivery.checks?.passed === false ? "blocked" : "in progress" },
    { name: "Deployment", destination: "Deployment", status: finished ? "complete" : !delivery ? "unavailable"
      : delivery.checks_current || delivery.preview?.running ? "in progress" : "not started",
      detail: delivery?.preview?.current && delivery.preview.running ? "Verified local preview is running" : undefined },
    { name: "Operations", destination: "Activity", status: finished ? "in progress" : "not started", detail: "Open project audit activity" },
  ];
}

export function DashboardPage({
  projectId, projects = [], projectsLoading = false, projectsUnavailable = false,
  onSelectProject, onNavigateStage, onProjectCreated,
}: Props) {
  const [{ error, clearError }, run] = useApi();
  const [data, setData] = useState<Snapshot>();
  const [revision, setRevision] = useState(0);
  const [working, setWorking] = useState(false);
  const [showMap, setShowMap] = useState(false);
  const [actionMessage, setActionMessage] = useState("");
  const go = (stage: Stage) => onNavigateStage?.(stage);

  useEffect(() => {
    const refresh = (event: Event) => {
      if ((event as CustomEvent<number>).detail === projectId) setRevision((current) => current + 1);
    };
    window.addEventListener("orbit-project-updated", refresh);
    return () => window.removeEventListener("orbit-project-updated", refresh);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    void run(() => loadDashboard(projectId)).then((result) => {
      if (current && result) setData(result);
    });
    return () => { current = false; };
  }, [projectId, revision, run]);

  async function runAction(name: string, action: () => Promise<unknown>) {
    if (working) return;
    setWorking(true);
    setActionMessage(name + "…");
    try {
      await action();
      setActionMessage(name + " complete.");
      setRevision((current) => current + 1);
    } catch (failure) {
      setActionMessage(failure instanceof Error ? failure.message : "The project action failed.");
    } finally {
      setWorking(false);
    }
  }

  if (projectId && error) return <ErrorDisplay error={error} onDismiss={clearError} />;
  if (projectId && data?.project.id !== projectId) return <Loading label="Loading project dashboard…" />;

  const project = data?.project;
  const activeProjects = projects.filter((row) => !inactiveProject.has(row.status));
  const steps = data ? workflow(data) : [];
  const applicable = steps.filter((step) => step.status !== "not applicable");
  const current = applicable.find((step) => step.status !== "complete");
  const finishedSteps = applicable.filter((step) => step.status === "complete").length;
  const openQuestions = data?.clarifications?.filter(isOpenClarification) ?? [];
  const plans = [...(data?.plans ?? [])].sort((left, right) => right.revision - left.revision);
  const tasks = plans[0]?.tasks ?? [];
  const blockedTasks = tasks.filter((task) => task.task_status === "blocked");
  const taskReviews = tasks.filter((task) => inReview.has(task.approval_status));
  const specReview = inReview.has(data?.specification?.status ?? "");
  const archReview = inReview.has(data?.architecture?.status ?? "");
  const planReview = inReview.has(plans[0]?.status ?? "");
  const approvals = Number(specReview) + Number(archReview) + Number(planReview) + taskReviews.length;
  const reviewDataAvailable = Boolean(data && data.specification !== undefined && data.architecture !== undefined && data.plans !== undefined);
  const agents = data?.agents ?? [];
  const failedAgents = agents.filter((agent) => agent.status === "failed" && !agents.some((other) =>
    other.id > agent.id && agent.definition_id !== undefined && other.definition_id === agent.definition_id));
  const architecture = data?.architecture;
  const team = data?.workforce?.team_workload ?? [];
  const capacity = team.reduce((total, person) => total + person.capacity_hours, 0);
  const allocated = team.reduce((total, person) => total + person.allocated_hours, 0);
  const health = !data ? "—" : architecture === undefined || architecture && !architecture.validation && architecture.status !== "approved"
    ? "Unavailable" : architecture?.status === "approved" ? "Approved" : architecture?.validation?.ready_for_review ? "Ready for review"
    : architecture?.validation?.errors?.length ? "Needs review" : architecture ? "Draft" : "No design";
  const portfolioState = projectsLoading ? "loading" : projectsUnavailable ? "unavailable" : undefined;
  const partial = data ? [
    ["Requirements", data.requirements], ["Clarifications", data.clarifications], ["Specification", data.specification],
    ["Architecture", data.architecture], ["Planning", data.plans], ["Agent activity", data.agents], ["Recent activity", data.activities],
    ["Delivery", data.delivery], ["Intake", data.intake],
  ].filter(([, value]) => value === undefined).map(([label]) => `${label} could not be loaded.`) : [];

  const attention: Array<{ label: string; stage: Stage }> = [];
  if (data?.intake && data.intake.state !== "CONFIRMED") attention.push({ label: "Review and confirm project intake", stage: "Projects" });
  openQuestions.forEach(({ question }) => attention.push({ label: `Clarification: ${question}`, stage: "Clarifications" }));
  if (specReview) attention.push({ label: "Specification review is waiting for a decision", stage: "Specification" });
  if (archReview) attention.push({ label: "Architecture review is waiting for a decision", stage: "Architecture" });
  if (planReview) attention.push({ label: "Implementation plan review is waiting for a decision", stage: "Planning" });
  blockedTasks.forEach(({ name }) => attention.push({ label: `Blocked task: ${name}`, stage: "Planning" }));
  taskReviews.forEach(({ name }) => attention.push({ label: `Task review: ${name}`, stage: "Allocation" }));
  failedAgents.forEach(({ id }) => attention.push({ label: `Agent execution #${id} failed`, stage: "Agents" }));
  const timeline = [...(data?.activities ?? [])].sort((left, right) => recordedTime(right.occurred_at) - recordedTime(left.occurred_at));
  const selectedRow = project ? {
    currentStage: current?.name, finishedSteps, applicableSteps: applicable.length,
    health: applicable.some((step) => ["blocked", "revision required"].includes(step.status)) ? "Needs attention" : health,
    lastUpdated: timeline[0]?.occurred_at,
  } : undefined;

  const latestRunCount = data?.traces?.length;
  const statusFor = (name: string) => steps.find((step) => step.name === name)?.status ?? "unavailable";
  const modules: GraphModule[] = !data ? [] : [
    { id: "intake", status: statusFor("AI Intake"), detail: data.intake?.state?.replaceAll("_", " ") ?? steps[1]?.detail },
    { id: "requirements", status: statusFor("Requirements"), detail: data.requirements ? `${data.requirements.length} recorded requirements` : undefined,
      content: data.requirements?.slice(0, 6).map((item) => <details key={item.id}>
        <summary>{item.requirement_code} {item.title}</summary>
        <p><StatusBadge status={item.status} /> · {item.priority} · {item.category}</p>
        <p>{item.description}</p>
      </details>) },
    { id: "criteria", status: !data.requirements ? "unavailable" : "review criteria",
      detail: data.requirements ? `${data.requirements.reduce((sum, item) => sum + (item.acceptance_criteria?.length ?? 0), 0)} saved criteria` : undefined,
      content: data.requirements?.filter((item) => item.requirement_kind === "FR" || item.acceptance_criteria?.length).slice(0, 6).map((item) => (
        <details key={item.id}><summary>{item.requirement_code} {item.title}</summary>
          {item.acceptance_criteria?.length ? <ul>{item.acceptance_criteria.map((criterion, index) => (
            <li key={index}>{criterion.description}</li>
          ))}</ul> : <p>Missing acceptance criteria.</p>}
        </details>
      )) },
    { id: "clarifications", status: data.clarifications ? openQuestions.length ? "open questions" : "no open questions" : "unavailable",
      detail: data.clarifications ? `${openQuestions.length} awaiting answers` : undefined,
      content: openQuestions.slice(0, 6).map(({ id, question }) => <p key={id}>{question}</p>) },
    { id: "specification", status: statusFor("Specification"),
      detail: data.specification ? `Version ${data.specification.version} · ${data.specification.status.replaceAll("_", " ")}` : undefined,
      content: data.specification?.readiness?.rationale?.map((line) => <p key={line}>{line}</p>) },
    { id: "architecture", status: statusFor("Architecture"),
      detail: architecture ? `Version ${architecture.version} · ${health}` : undefined,
      content: architecture?.validation?.errors?.slice(0, 4).map((line, index) => <p key={index}>{typeof line === "string" ? line : line.message}</p>) },
    { id: "planning", status: statusFor("Planning"), detail: data.plans ? `${tasks.length} tasks · ${blockedTasks.length} blocked` : undefined,
      content: tasks.slice(0, 6).map((task) => <p key={task.task_id}>{task.name} <StatusBadge status={task.task_status} /></p>) },
    { id: "workforce", status: !data.workforce ? "unavailable" : "capacity estimate",
      detail: capacity > 0 ? `${Math.round(allocated / capacity * 100)}% estimated utilization` : "No current capacity total." },
    { id: "development", status: statusFor("Development"), detail: "Project development and file workspace." },
    { id: "testing", status: statusFor("Testing"),
      detail: data.delivery?.checks ? `${data.delivery.checks.count} recorded tests · ${data.delivery.checks.passed ? "passed" : "failed"}` : undefined },
    { id: "governance", status: "workspace available", detail: "Review policy, authorization, and approval controls." },
  ];
  const graph = <ProjectIntelligenceGraph key={project?.id ?? 0} project={project} projects={projects} modules={modules} onOpen={go}
        onSelectProject={(id) => onSelectProject?.(id)} overview={project && <>
          <dl className="obsidian-inspector__facts">
            <div><dt>Current stage</dt><dd>{current?.name ?? "Complete"}</dd></div>
            <div><dt>Verified milestones</dt><dd>{finishedSteps} of {applicable.length}</dd></div>
            <div><dt>Specification readiness</dt><dd>{data?.specification?.readiness?.status.replaceAll("_", " ") ?? "Unavailable"}</dd></div>
            <div><dt>Pending approvals</dt><dd>{reviewDataAvailable ? approvals : "Unavailable"}</dd></div>
            <div><dt>Open clarifications</dt><dd>{data?.clarifications ? openQuestions.length : "Unavailable"}</dd></div>
            <div><dt>Architecture</dt><dd>{health}</dd></div>
          </dl>
          <details><summary>Project brief</summary><p>{project.description}</p></details>
          {attention.length > 0 && <div className="obsidian-inspector__attention">
            <h4>Needs attention</h4>
            {attention.slice(0, 3).map((item, index) => <button type="button" key={index} onClick={() => go(item.stage)}>
              {item.label}<ArrowUpRight size={14} aria-hidden="true" />
            </button>)}
          </div>}
          <details className="obsidian-workflow-actions">
            <summary>Workflow actions</summary>
            <div>
              <button type="button" disabled={working} onClick={() => void runAction("Project analysis", () => orbitApi.analyze(projectId))}>Re-analyze project</button>
              <button type="button" disabled={working} onClick={() => go("Architecture")}>Open architecture generation</button>
              <button type="button" disabled={working} onClick={() => void runAction("Plan generation", () => orbitApi.createPlan(projectId))}>Generate plan</button>
              <button type="button" onClick={() => go("Workspace")}>Open IDE</button>
            </div>
          </details>
        </>} />;

  return (
    <div className="obsidian-dashboard">
      <header className="obsidian-dashboard__hero">
        <div className="obsidian-dashboard__hero-content">
          <p className="obsidian-dashboard__eyebrow"><Orbit size={17} aria-hidden="true" /> ORBIT / PROJECT INTELLIGENCE</p>
          <h2>Welcome back<span className="obsidian-dashboard__hero-accent">.</span></h2>
          <p className="obsidian-dashboard__lead">{project ? <>Your workspace for <strong>{project.name.replace(/\*\*([^*]+)\*\*/g, "$1")}</strong></>
            : "Your project engineering workspace. Select a project to see its live progress."}</p>
          <div className="obsidian-dashboard__quicklinks" aria-label="Dashboard shortcuts">
            <button type="button" onClick={() => go("Projects")}><Folder size={17} aria-hidden="true" /> {portfolioState ? "Projects" : `${activeProjects.length} active projects`} <ArrowUpRight size={14} aria-hidden="true" /></button>
            {project && <button type="button" onClick={() => go("Architecture")}><Network size={17} aria-hidden="true" /> {current?.name ?? "Architecture"} <ArrowUpRight size={14} aria-hidden="true" /></button>}
            {project && reviewDataAvailable && <button type="button" onClick={() => go("Architecture")}><ListChecks size={17} aria-hidden="true" /> {approvals} pending approvals <ArrowUpRight size={14} aria-hidden="true" /></button>}
            {project && <button type="button" onClick={() => go("AIExecutions")}><Sparkles size={17} aria-hidden="true" /> {latestRunCount === undefined ? "AI activity" : `${latestRunCount} AI executions`} <ArrowUpRight size={14} aria-hidden="true" /></button>}
          </div>
        </div>
        <div className="obsidian-dashboard__hero-art" aria-hidden="true"><span className="obsidian-dashboard__orbit" /><p>From idea to<br /><strong>enterprise solution</strong></p><small>PLAN · DESIGN · BUILD · TEST · OPERATE</small></div>
      </header>

      {actionMessage && <div className="obsidian-notice" role="status"><span>{actionMessage}</span>
        <button type="button" aria-label="Dismiss action status" onClick={() => setActionMessage("")}><X size={16} aria-hidden="true" /></button>
      </div>}
      {partial.length > 0 && <div className="obsidian-notice" role="status"><strong>Some dashboard information is unavailable.</strong><span>{partial.join(" ")}</span></div>}

      <div className="obsidian-metrics" aria-label="Executive metrics">
        <MetricCard icon={Folder} label="Active Projects" value={portfolioState ? undefined : activeProjects.length}
          state={portfolioState} detail={projectsUnavailable ? "Project list unavailable" : "In your project registry"} onOpen={() => go("Projects")} />
        <MetricCard icon={Sparkles} label="AI Executions" value={latestRunCount}
          detail={project ? latestRunCount === undefined ? "Execution history unavailable" : "Recorded for this project" : "Select a project"}
          onOpen={project ? () => go("AIExecutions") : undefined} />
        <MetricCard icon={Gauge} label="Architecture Health" value={project ? health : undefined}
          detail={project ? "Latest saved architecture" : "Select a project"}
          onOpen={project ? () => go("Architecture") : undefined} />
        <MetricCard icon={Users} label="Resource Utilization" value={capacity > 0 ? `${Math.round(allocated / capacity * 100)}%` : undefined}
          detail={capacity > 0 ? "Estimated allocated capacity" : data?.workforce ? "No capacity recorded" : project ? "Capacity unavailable" : "Select a project"}
          onOpen={project ? () => go("Workforce") : undefined} />
      </div>

      {data ? <ProjectLifecycle steps={steps} onOpen={go} /> : (
        <div className="obsidian-dashboard__columns">
          <section className="obsidian-panel"><div className="obsidian-panel__header"><h3>Project Lifecycle</h3></div>
            <Empty>Select a project to view its workflow.</Empty>
          </section>
          <section className="obsidian-panel obsidian-intake">
            <CreateProjectForm initialMode="quick" onCreated={(id, intake) => onProjectCreated?.(id, intake)} />
          </section>
        </div>
      )}

      <div className="obsidian-dashboard__insights">
        <PanelBoundary label="Dashboard analytics">
          <Suspense fallback={<div className="obsidian-analytics"><div className="obsidian-panel obsidian-dashboard__chart-placeholder" /><div className="obsidian-panel obsidian-dashboard__chart-placeholder" /></div>}>
            <DashboardAnalytics projects={projects} traces={data?.traces} projectName={project?.name} />
          </Suspense>
        </PanelBoundary>
        <AgentOverview agents={data?.agents} projectId={projectId} onOpen={() => go("Agents")} />
      </div>

      <div className="obsidian-dashboard__columns">
        <ActiveProjects projects={activeProjects} projectId={projectId} selected={selectedRow}
          onSelect={(id) => onSelectProject?.(id)} onViewAll={() => go("Projects")} />
        <RecentActivity events={data?.activities} project={project} onOpen={go} />
      </div>

      {project && <div className="obsidian-dashboard__columns">
        <section className="obsidian-panel" aria-labelledby="obsidian-attention-title">
          <div className="obsidian-panel__header">
            <h3 id="obsidian-attention-title"><CircleHelp size={18} aria-hidden="true" /> My Attention Queue</h3>
            {attention.length > 0 && <span className="obsidian-panel__count">{attention.length} to review</span>}
          </div>
          {attention.length ? (
            <ul className="obsidian-attention">
              {attention.map((item, index) => <li key={`${item.stage}-${index}`}>
                <button type="button" onClick={() => go(item.stage)}>{item.label}<ArrowUpRight size={15} aria-hidden="true" /></button>
              </li>)}
            </ul>
          ) : partial.length ? (
            <Empty>Attention items could not be confirmed because some project data failed to load.</Empty>
          ) : <Empty>No pending reviews, blocked tasks, or failed agent executions were returned.</Empty>}
        </section>
        <div className="obsidian-dashboard__stack">
          <section className="obsidian-panel" aria-labelledby="obsidian-requirement-title">
            <div className="obsidian-panel__header">
              <h3 id="obsidian-requirement-title"><ListChecks size={18} aria-hidden="true" /> Requirements</h3>
              <button type="button" className="obsidian-link" onClick={() => go("Requirements")}>Open <ArrowRight size={14} aria-hidden="true" /></button>
            </div>
            <dl className="obsidian-requirement-health">
              <div><dt>Validated</dt><dd>{data?.requirements ? `${data.requirements.filter((row) => row.status === "validated").length} of ${data.requirements.length}` : "—"}</dd></div>
              <div><dt>Open clarifications</dt><dd>{data?.clarifications ? openQuestions.length : "—"}</dd></div>
            </dl>
          </section>
        </div>
      </div>}
      <details className="obsidian-dashboard__map" onToggle={(event) => setShowMap(event.currentTarget.open)}>
        <summary><span><Network size={18} aria-hidden="true" /> Explore project intelligence map</span><span>Inspect lifecycle modules and relationships <ArrowRight size={16} aria-hidden="true" /></span></summary>
        {showMap && graph}
      </details>
    </div>
  );
}
