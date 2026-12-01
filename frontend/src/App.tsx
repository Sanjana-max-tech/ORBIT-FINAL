import { lazy, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, ApiError, type Project } from "./api";
import { AppShell } from "./app/AppShell";
import { CreateProjectForm } from "./app/CreateProjectForm";
import { STAGES, type Stage } from "./app/StageNavigation";
import { ThemeProvider } from "./components/theme-provider";
import "./styles.css";
import "./app/AppShell.css";
import "./app/obsidian.css";

const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage").then(module => ({ default: module.DashboardPage })));
const ProjectsPage = lazy(() => import("./features/projects/ProjectsPage").then(module => ({ default: module.ProjectsPage })));
const IntelligencePage = lazy(() => import("./features/intelligence/IntelligencePage").then(module => ({ default: module.IntelligencePage })));
const RequirementsPage = lazy(() => import("./features/requirements/RequirementsPage").then(module => ({ default: module.RequirementsPage })));
const ClarificationsPage = lazy(() => import("./features/clarifications/ClarificationsPage").then(module => ({ default: module.ClarificationsPage })));
const SpecificationPage = lazy(() => import("./features/specifications/SpecificationPage").then(module => ({ default: module.SpecificationPage })));
const DecisionsPage = lazy(() => import("./features/decisions/DecisionsPage").then(module => ({ default: module.DecisionsPage })));
const ArchitecturePage = lazy(() => import("./features/architecture/ArchitecturePage").then(module => ({ default: module.ArchitecturePage })));
const PlanningPage = lazy(() => import("./features/planning/PlanningPage").then(module => ({ default: module.PlanningPage })));
const AllocationPage = lazy(() => import("./features/allocation/AllocationPage").then(module => ({ default: module.AllocationPage })));
const WorkforcePage = lazy(() => import("./features/workforce/WorkforcePage").then(module => ({ default: module.WorkforcePage })));
const DevelopmentPage = lazy(() => import("./features/workspace/DevelopmentPage").then(module => ({ default: module.DevelopmentPage })));
const WorkspacePage = lazy(() => import("./features/workspace/WorkspacePage").then(module => ({ default: module.WorkspacePage })));
const DeliveryPage = lazy(() => import("./features/workspace/DeliveryPage").then(module => ({ default: module.DeliveryPage })));
const ObservabilityPage = lazy(() => import("./features/observability/ObservabilityPage").then(module => ({ default: module.ObservabilityPage })));
const LogManagementPage = lazy(() => import("./features/logs/LogManagementPage").then(module => ({ default: module.LogManagementPage })));
const AgentsPage = lazy(() => import("./features/agents/AgentsPage").then(module => ({ default: module.AgentsPage })));
const McpPage = lazy(() => import("./features/mcp/McpPage").then(module => ({ default: module.McpPage })));
const JobsPage = lazy(() => import("./features/jobs/JobsPage").then(module => ({ default: module.JobsPage })));
const ActivityPage = lazy(() => import("./features/activity/ActivityPage").then(module => ({ default: module.ActivityPage })));
const AiExecutionsPage = lazy(() => import("./features/observability/AiExecutionsPage").then(module => ({ default: module.AiExecutionsPage })));
const EvaluationsPage = lazy(() => import("./features/evaluations/EvaluationsPage").then(module => ({ default: module.EvaluationsPage })));
const GovernancePage = lazy(() => import("./features/governance/GovernancePage").then(module => ({ default: module.GovernancePage })));
const AISettingsPage = lazy(() => import("./features/settings/AISettingsPage").then(module => ({ default: module.AISettingsPage })));

type Props = ReturnType<typeof useSearchParams>[0];
function readStage(value: string | null): Stage {
  const normalized = value?.trim().toLowerCase();
  return STAGES.find((item) => item.toLowerCase() === normalized) ?? "Dashboard";
}

function Workspace({ stage, projectId, projectName, projects, loadingProjects, selectProject, selectStage, refreshProjects }: {
  stage: Stage; projectId: number; projectName?: string; projects: Project[]; loadingProjects: boolean;
  selectProject: (id: number) => void; selectStage: (stage: Stage) => void; refreshProjects: () => void;
}) {
  const stageProps = { projectId, onNavigateStage: selectStage };
  switch (stage) {
    case "Dashboard": return <DashboardPage projectId={projectId} projects={projects} projectsLoading={loadingProjects} onSelectProject={selectProject} onNavigateStage={selectStage} onProjectCreated={selectProject} />;
    case "Projects": return <ProjectsPage projects={projects} selectedProjectId={projectId} onSelectProject={selectProject} onRefresh={refreshProjects} onContinue={() => selectStage("Requirements")} onIntelligence={() => selectStage("Intelligence")} />;
    case "Intelligence": return <IntelligencePage projectId={projectId} onOpenIntake={() => selectStage("Projects")} onOpenRequirements={() => selectStage("Requirements")} />;
    case "Requirements": return <RequirementsPage {...stageProps} />;
    case "Clarifications": return <ClarificationsPage projectId={projectId} />;
    case "Specification": return <SpecificationPage {...stageProps} />;
    case "Decisions": return <DecisionsPage projectId={projectId} />;
    case "Architecture": return <ArchitecturePage projectId={projectId} projectName={projectName} onOpenPlanning={() => selectStage("Planning")} />;
    case "Planning": return <PlanningPage {...stageProps} />;
    case "Allocation": return <AllocationPage projectId={projectId} />;
    case "Workforce": return <WorkforcePage projectId={projectId} />;
    case "Development": return <DevelopmentPage projectId={projectId} />;
    case "Workspace": return <WorkspacePage projectId={projectId} />;
    case "Testing": return <DeliveryPage projectId={projectId} mode="testing" />;
    case "Deployment": return <DeliveryPage projectId={projectId} mode="deployment" />;
    case "Observability": return <ObservabilityPage projectId={projectId} onNavigateStage={selectStage} />;
    case "LogManagement": return <LogManagementPage projectId={projectId} />;
    case "Agents": return <AgentsPage projectId={projectId} />;
    case "MCP": return <McpPage projectId={projectId} />;
    case "Jobs": return <JobsPage projectId={projectId} />;
    case "Activity": return <ActivityPage projectId={projectId} />;
    case "AIExecutions": return <AiExecutionsPage projectId={projectId} />;
    case "Evaluations": return <EvaluationsPage />;
    case "Governance": return <GovernancePage projectId={projectId} />;
    case "Settings": return <AISettingsPage />;
  }
}

export default function App() {
  const [params, setParams] = useSearchParams();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [projectsError, setProjectsError] = useState<ApiError | null>(null);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const stage = readStage(params.get("stage"));
  const requestedProject = Number(params.get("project") ?? 0);
  const projectId = Number.isSafeInteger(requestedProject) && requestedProject > 0 ? requestedProject : 0;
  const currentProject = projects.find((project) => project.id === projectId);
  const refreshProjects = () => {
    setLoadingProjects(true); setProjectsError(null);
    void api<Project[]>("/projects/").then(setProjects).catch((error: unknown) => {
      setProjectsError(error instanceof ApiError ? error : new ApiError(0, error instanceof Error ? error.message : "Unable to load projects."));
    }).finally(() => setLoadingProjects(false));
  };
  useEffect(() => { refreshProjects(); }, []);
  useEffect(() => {
    if (!projectId || !projects.length || projects.some((project) => project.id === projectId)) return;
    if (!params.has("project")) return;
    setProjectsError(new ApiError(404, `Project ${projectId} is unavailable or you do not have access.`));
  }, [projectId, projects, params]);
  const updateLocation = (updates: { project?: number; stage?: Stage }) => {
    const next = new URLSearchParams(params);
    if (updates.project !== undefined) updates.project > 0 ? next.set("project", String(updates.project)) : next.delete("project");
    if (updates.stage !== undefined) next.set("stage", updates.stage);
    setParams(next);
  };
  const projectForm = <CreateProjectForm onCreated={(id) => { refreshProjects(); updateLocation({ project: id, stage: "Intelligence" }); }} />;
  return <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
    <AppShell projects={projects} projectId={projectId} stage={stage} loadingProjects={loadingProjects} projectsError={projectsError}
      onDismissProjectsError={() => setProjectsError(null)} onSelectProject={(id) => updateLocation({ project: id })}
      onSelectStage={(value) => updateLocation({ stage: value })} onOpenCopilot={() => setCopilotOpen((open) => !open)} projectForm={projectForm}>
      {copilotOpen && <aside className="card" role="dialog" aria-label="ORBIT Copilot"><div className="card__header card__header--split"><h2 className="card__title">ORBIT Copilot</h2><button className="btn btn--ghost btn--sm" onClick={() => setCopilotOpen(false)}>Close</button></div><p>Choose a project workspace to ask project specific questions.</p></aside>}
      {projectId === 0 && ["Architecture", "Requirements", "Specification", "Planning", "Allocation", "Workforce", "Workspace", "Development", "Testing", "Deployment", "Observability", "LogManagement", "Agents", "MCP", "Jobs", "Activity", "AIExecutions", "Clarifications", "Decisions", "Intelligence"].includes(stage)
        ? <section className="card"><h2>Select a project</h2><p>This workspace reads and writes project data. Select a project from the navigation to continue.</p>{projects.length === 0 && !loadingProjects && <p>No projects are available to this session.</p>}</section>
        : <Suspense fallback={<p className="card__meta" role="status">Loading {stage} workspace?</p>}><Workspace stage={stage} projectId={projectId} projectName={currentProject?.name} projects={projects} loadingProjects={loadingProjects} selectProject={(id) => updateLocation({ project: id })} selectStage={(value) => updateLocation({ stage: value })} refreshProjects={refreshProjects} /></Suspense>}
    </AppShell>
  </ThemeProvider>;
}
