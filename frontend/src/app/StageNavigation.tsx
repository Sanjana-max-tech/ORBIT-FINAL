import { useState } from "react";
import {
  Activity, Bot, Boxes, ChevronDown, CircleHelp, ClipboardCheck, CodeXml, FileCheck2, FileText,
  FlaskConical, Folder, FolderOpen, Gauge, GitBranch, History, LayoutDashboard, ListChecks, ListTodo,
  Network, Rocket, Settings, Shield, Users, Workflow, type LucideIcon,
} from "lucide-react";
import { Tooltip, TooltipContent, TooltipTrigger } from "../components/ui/tooltip";

export const STAGES = [
  "Dashboard",
  "Projects",
  "Intelligence",
  "Requirements",
  "Clarifications",
  "Specification",
  "Decisions",
  "Architecture",
  "Planning",
  "Allocation",
  "Workforce",
  "Development",
  "Workspace",
  "Testing",
  "Deployment",
  "Observability",
  "LogManagement",
  "Agents",
  "MCP",
  "Jobs",
  "Activity",
  "AIExecutions",
  "Evaluations",
  "Governance",
  "Settings",
] as const;

export type Stage = (typeof STAGES)[number];

export type NavigationItem = {
  id: Stage;
  label: string;
  requiresProject: boolean;
};

export type NavigationGroup = {
  id: string;
  title: string;
  items: NavigationItem[];
};

export const NAVIGATION_GROUPS: NavigationGroup[] = [
  {
    id: "lifecycle",
    title: "Project Lifecycle",
    items: [
      { id: "Dashboard", label: "Dashboard", requiresProject: false },
      { id: "Projects", label: "Projects", requiresProject: false },
      { id: "Intelligence", label: "Intelligence Report", requiresProject: true },
      { id: "Requirements", label: "Requirements", requiresProject: true },
      { id: "Clarifications", label: "Clarifications", requiresProject: true },
      { id: "Specification", label: "Specification", requiresProject: true },
      { id: "Decisions", label: "Project Decisions", requiresProject: true },
      { id: "Architecture", label: "Architecture", requiresProject: true },
      { id: "Planning", label: "Implementation Planning", requiresProject: true },
      { id: "Allocation", label: "Resource Allocation", requiresProject: true },
      { id: "Workforce", label: "Workforce", requiresProject: true },
    ],
  },
  {
    id: "operate",
    title: "Develop & Operate",
    items: [
      { id: "Workspace", label: "Workspace", requiresProject: true },
      { id: "Development", label: "Development workspace", requiresProject: true },
      { id: "Testing", label: "Testing", requiresProject: true },
      { id: "Deployment", label: "Deployment", requiresProject: true },
      { id: "Observability", label: "Observability & Operations", requiresProject: true },
      { id: "LogManagement", label: "Log Management", requiresProject: true },
      { id: "Activity", label: "Activity", requiresProject: true },
      { id: "AIExecutions", label: "AI Execution History", requiresProject: true },
    ],
  },
  {
    id: "platform",
    title: "Platform",
    items: [
      { id: "Agents", label: "AI Agents", requiresProject: true },
      { id: "MCP", label: "MCP", requiresProject: true },
      { id: "Jobs", label: "Background Jobs", requiresProject: true },
      { id: "Evaluations", label: "Evaluations", requiresProject: false },
      { id: "Governance", label: "Governance", requiresProject: false },
    ],
  },
  {
    id: "system",
    title: "System",
    items: [
      { id: "Settings", label: "Settings", requiresProject: false },
    ],
  },
];

const stageIcons: Record<Stage, LucideIcon> = {
  Dashboard: LayoutDashboard,
  Projects: Folder,
  Intelligence: Gauge,
  Requirements: ListChecks,
  Clarifications: CircleHelp,
  Specification: FileCheck2,
  Decisions: GitBranch,
  Architecture: Network,
  Planning: ListTodo,
  Allocation: Boxes,
  Workforce: Users,
  Workspace: FolderOpen,
  Development: CodeXml,
  Agents: Bot,
  MCP: Workflow,
  Jobs: ClipboardCheck,
  Testing: FlaskConical,
  Deployment: Rocket,
  Observability: Gauge,
  LogManagement: Activity,
  Activity,
  AIExecutions: History,
  Evaluations: FileText,
  Governance: Shield,
  Settings,
};

type Props = {
  activeStage: Stage;
  hasProject: boolean;
  projectId: number;
  onSelect: (stage: Stage) => void;
};

export function StageNavigation({ activeStage, hasProject, projectId, onSelect }: Props) {
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const galleryHref = projectId > 0 ? `/orbit-dashboards/index.html?project=${projectId}` : "/orbit-dashboards/index.html";

  const toggleGroup = (groupId: string) => {
    setCollapsedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
  };

  return (
    <nav className="stage-navigation" aria-label="Project stages and design references">
      {NAVIGATION_GROUPS.map((group) => {
        const isCollapsed = collapsedGroups[group.id] ?? false;
        return (
          <div key={group.id} className="nav-group">
            <button
              type="button"
              className="nav-group__header"
              onClick={() => toggleGroup(group.id)}
              aria-expanded={!isCollapsed}
              aria-controls={`group-${group.id}`}
            >
              <span className="nav-group__title">{group.title}</span>
              <ChevronDown className="nav-group__chevron" size={14} aria-hidden="true" />
            </button>
              <div id={`group-${group.id}`} className="nav-group__items" data-group-collapsed={isCollapsed || undefined}>
                {group.items.map((item) => {
                  const isActive = activeStage === item.id;
                  const isDisabled = item.requiresProject && !hasProject;
                  const Icon = stageIcons[item.id];
                  return (
                    <Tooltip key={item.id}>
                      <TooltipTrigger render={
                        <button
                          type="button"
                          className={`stage-btn${isActive ? " stage-btn--active" : ""}`}
                          onClick={() => onSelect(item.id)}
                          aria-current={isActive ? "page" : undefined}
                          aria-label={item.label}
                          disabled={isDisabled}
                        />
                      }>
                        <Icon className="stage-btn__icon" size={16} aria-hidden="true" />
                        <span className="stage-btn__label">{item.label}</span>
                      </TooltipTrigger>
                      <TooltipContent side="right" className="obsidian-nav-tooltip">{item.label}</TooltipContent>
                    </Tooltip>
                  );
                })}
              </div>
          </div>
        );
      })}
      <div className="nav-group">
        <div className="nav-group__header">
          <span className="nav-group__title">Design references</span>
        </div>
        <a className="stage-btn" href={galleryHref} target="_blank" rel="noreferrer">
          <LayoutDashboard className="stage-btn__icon" size={16} aria-hidden="true" />
          <span className="stage-btn__label">Dashboard prototypes</span>
        </a>
      </div>
    </nav>
  );
}
