import { useEffect, useState, type ReactNode } from "react";
import { useTheme } from "next-themes";
import {
  Bell, ChevronDown, ChevronRight, CircleHelp, Command as CommandIcon, FolderOpen, History, Menu, Moon,
  Orbit, PanelLeftClose, PanelLeftOpen, Plus, Search, Sparkles, Sun, UserRound, X,
} from "lucide-react";
import { api, type ApiError, type Project } from "../api";
import { ErrorDisplay } from "../components/index";
import { NAVIGATION_GROUPS, StageNavigation, type Stage } from "./StageNavigation";
import { Button } from "../components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "../components/ui/command";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "../components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "../components/ui/dropdown-menu";

type Props = {
  projects: Project[];
  projectId: number;
  stage: Stage;
  loadingProjects: boolean;
  projectsError: ApiError | null;
  onDismissProjectsError: () => void;
  onSelectProject: (id: number) => void;
  onSelectStage: (stage: Stage) => void;
  onOpenCopilot: () => void;
  projectForm: ReactNode;
  children: ReactNode;
};

const stageItems = NAVIGATION_GROUPS.flatMap(({ items }) => items);
const stageLabels = new Map(stageItems.map((item) => [item.id, item.label]));
const collapseKey = "orbit-sidebar-collapsed";
const recentKey = "orbit-recent-workspaces";

function readRecentStages(): Stage[] {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(recentKey) ?? "[]");
    return Array.isArray(value) ? value.filter((item): item is Stage => stageLabels.has(item)).slice(0, 5) : [];
  } catch {
    return [];
  }
}

export function AppShell({
  projects, projectId, stage, loadingProjects, projectsError, onDismissProjectsError,
  onSelectProject, onSelectStage, onOpenCopilot, projectForm, children,
}: Props) {
  const [createOpen, setCreateOpen] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try { return localStorage.getItem(collapseKey) === "true"; } catch { return false; }
  });
  const [commandOpen, setCommandOpen] = useState(false);
  const [recentStages, setRecentStages] = useState(readRecentStages);
  const [backend, setBackend] = useState<"checking" | "connected" | "unavailable">("checking");
  const { resolvedTheme, setTheme } = useTheme();
  const currentProject = projects.find((project) => project.id === projectId);
  const recentWorkspaces = recentStages.filter((item) => item !== stage
    && (projectId > 0 || !stageItems.find(({ id }) => id === item)?.requiresProject));

  useEffect(() => {
    setRecentStages((current) => [stage, ...current.filter((item) => item !== stage)].slice(0, 5));
  }, [stage]);

  useEffect(() => {
    try {
      sessionStorage.setItem(recentKey, JSON.stringify(recentStages));
    } catch {
      // Recent workspaces can still be tracked while the shell is open.
    }
  }, [recentStages]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.key === "Escape") setSidebarOpen(false);
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !target?.closest(".monaco-editor")) {
        event.preventDefault();
        setCommandOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => { setCreateOpen(false); }, [projectId]);
  useEffect(() => {
    const controller = new AbortController();
    void api<{ status: string; database: string }>("/health/", { signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setBackend(result.status === "healthy" && result.database === "connected" ? "connected" : "unavailable");
    }).catch(() => { if (!controller.signal.aborted) setBackend("unavailable"); });
    return () => controller.abort();
  }, []);

  const toggleSidebar = () => {
    const collapsed = !sidebarCollapsed;
    setSidebarCollapsed(collapsed);
    try { localStorage.setItem(collapseKey, String(collapsed)); } catch { /* Storage may be disabled. */ }
  };

  const selectStage = (nextStage: Stage) => {
    onSelectStage(nextStage);
    setSidebarOpen(false);
    setCommandOpen(false);
  };

  const selectProject = (id: number) => {
    onSelectProject(id);
    setSidebarOpen(false);
    setCommandOpen(false);
  };

  return (
    <div className="app-layout obsidian-shell" data-sidebar-collapsed={sidebarCollapsed || undefined}>
      <a className="obsidian-skip" href="#stage-title">Skip to workspace</a>
      <header className="app-header">
        <div className="app-header__left">
          <button type="button" className="app-header__menu-btn" onClick={() => setSidebarOpen((open) => !open)}
            aria-label="Toggle navigation menu" aria-expanded={sidebarOpen} aria-controls="orbit-navigation">
            {sidebarOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
          </button>
          <a className="app-brand" href="/">
            <Orbit className="app-brand__logo" size={31} strokeWidth={1.45} aria-hidden="true" />
            <span className="app-brand__name">ORBIT</span>
          </a>
        </div>

        <div className="app-header__center">
          <div className="obsidian-header-search">
            <Button variant="outline" className="orbit-search-trigger" aria-label="Search ORBIT" aria-keyshortcuts="Control+K Meta+K"
              onClick={() => setCommandOpen(true)}>
              <Search aria-hidden="true" /><span>Search ORBIT</span>
            </Button>
            <kbd aria-hidden="true">Ctrl K</kbd>
          </div>
        </div>

        <div className="app-header__right">
          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogTrigger render={<Button className="obsidian-primary obsidian-new-project" aria-label="+ New Project" />}>
              <Plus aria-hidden="true" /><span>New Project</span>
            </DialogTrigger>
            <DialogContent id="app-create-project" className="obsidian-dialog obsidian-create-project">
              <DialogTitle className="sr-only">New Project</DialogTitle>
              {projectForm}
            </DialogContent>
          </Dialog>
          <Button variant="ghost" size="icon" className="obsidian-topbar-copilot" aria-label="Open ORBIT Copilot" onClick={onOpenCopilot}>
            <Sparkles aria-hidden="true" />
          </Button>
          <Button variant="ghost" size="icon" className="obsidian-theme-toggle"
            aria-label={`Switch to ${resolvedTheme === "light" ? "dark" : "light"} theme`}
            onClick={() => setTheme(resolvedTheme === "light" ? "dark" : "light")}>
            {resolvedTheme === "light" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="ghost" size="icon" className="obsidian-notifications" aria-label="Notifications" />}>
              <Bell aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="obsidian-menu orbit-notifications">
              <DropdownMenuGroup>
                <DropdownMenuLabel>Notifications</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem disabled>No notifications are available.</DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="ghost" size="icon" className="obsidian-help" aria-label="Help" />}>
              <CircleHelp aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="obsidian-menu">
              <DropdownMenuGroup>
                <DropdownMenuLabel>ORBIT Help</DropdownMenuLabel>
                <DropdownMenuItem onClick={() => setCommandOpen(true)}>Open command palette</DropdownMenuItem>
                <DropdownMenuItem onClick={() => selectStage("Settings")}>Open AI settings</DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="outline" className="orbit-profile-trigger" aria-label="Session" />}>
              <span className="orbit-avatar"><UserRound size={14} aria-hidden="true" /></span>
              <span>Session</span><ChevronDown aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="obsidian-menu">
              <DropdownMenuGroup>
                <DropdownMenuLabel>ORBIT session</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem disabled>Account identity is supplied by the configured API session.</DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </header>

      {projectsError && <div className="app-global-error"><ErrorDisplay error={projectsError} onDismiss={onDismissProjectsError} /></div>}

      <div className="app-body">
        {sidebarOpen && <button type="button" className="obsidian-drawer-backdrop" tabIndex={-1} aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
        <aside id="orbit-navigation" className={`app-sidebar${sidebarOpen ? " app-sidebar--open" : ""}`}>
          <div className="obsidian-project-picker">
            <FolderOpen size={17} aria-hidden="true" />
            <select id="project-select" className="project-picker__select" value={projectId}
              onChange={(event) => selectProject(Number(event.target.value))} aria-label="Select project">
              <option value={0}>All projects</option>
              {projectId > 0 && !currentProject && <option value={projectId}>Project #{projectId}</option>}
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </div>
          <Button variant="ghost" size="icon" className="obsidian-compact-projects" aria-label="Search for a project" onClick={() => setCommandOpen(true)}>
            <FolderOpen aria-hidden="true" />
          </Button>

          <div className="app-sidebar__nav-container">
            <StageNavigation activeStage={stage} hasProject={projectId > 0} projectId={projectId} onSelect={selectStage} />
          </div>
          <div className="app-sidebar__footer">
            <span className="obsidian-project-count">{loadingProjects ? "Loading projects…" : `${projects.length} ${projects.length === 1 ? "project" : "projects"}`}</span>
            <Button variant="ghost" size="icon-sm" className="obsidian-collapse" aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-controls="orbit-navigation" aria-expanded={!sidebarCollapsed} onClick={toggleSidebar}>
              {sidebarCollapsed ? <PanelLeftOpen aria-hidden="true" /> : <PanelLeftClose aria-hidden="true" />}
            </Button>
          </div>
        </aside>

        <main className="app-main">
          <div className="app-main__toolbar">
            <div className="breadcrumb">
              <span className="breadcrumb__project" title={currentProject?.name}>{currentProject?.name ?? "Workspace"}</span>
              <ChevronRight size={13} aria-hidden="true" />
              <h1 id="stage-title" tabIndex={-1} className="breadcrumb__current">{stageLabels.get(stage)}</h1>
            </div>
            {recentWorkspaces.length > 0 && <DropdownMenu>
              <DropdownMenuTrigger render={<Button className="obsidian-recent-trigger" variant="outline" size="sm" title="Recently visited workspaces" />}>
                <History aria-hidden="true" /> Recent
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="obsidian-menu">
                <DropdownMenuGroup>
                  <DropdownMenuLabel>Recently visited</DropdownMenuLabel>
                  {recentWorkspaces.map((item) => <DropdownMenuItem key={item} onClick={() => selectStage(item)}>{stageLabels.get(item)}</DropdownMenuItem>)}
                </DropdownMenuGroup>
              </DropdownMenuContent>
            </DropdownMenu>}
          </div>

          <div className="obsidian-workspace-layout">
            <div className="app-main__content" aria-labelledby="stage-title">
              {children}
            </div>
          </div>
          <footer className="obsidian-status" aria-label="Workspace status">
            <span data-connection={backend}><i aria-hidden="true" />{backend === "checking" ? "Checking backend…" : backend === "connected" ? "Backend connected" : "Backend unavailable"}</span>
            <span>{stageLabels.get(stage)}</span>
          </footer>

          <Dialog open={commandOpen} onOpenChange={setCommandOpen}>
            <DialogContent className="obsidian-dialog orbit-command-dialog">
              <DialogHeader>
                <DialogTitle><CommandIcon aria-hidden="true" /> Search ORBIT</DialogTitle>
                <DialogDescription>Find a project or jump to a workspace.</DialogDescription>
              </DialogHeader>
              <Command>
                <CommandInput placeholder="Search projects and workspaces…" aria-label="Search projects and workspaces" />
                <CommandList>
                  <CommandEmpty>No matches found.</CommandEmpty>
                  <CommandGroup heading="Actions">
                    <CommandItem value="new project create intake" onSelect={() => { setCommandOpen(false); setCreateOpen(true); }}>
                      <Plus aria-hidden="true" /> New Project
                    </CommandItem>
                  </CommandGroup>
                  {projects.length > 0 && <CommandGroup heading="Projects">
                    {projects.map((project) => <CommandItem key={project.id} value={`${project.name} ${project.id}`}
                      keywords={[project.description ?? ""]} onSelect={() => selectProject(project.id)}>
                      <FolderOpen aria-hidden="true" /> {project.name}
                    </CommandItem>)}
                  </CommandGroup>}
                  {NAVIGATION_GROUPS.map((group) => (
                    <CommandGroup key={group.id} heading={group.title}>
                      {group.items.map((item) => (
                        <CommandItem key={item.id} value={item.label} disabled={item.requiresProject && !projectId} onSelect={() => selectStage(item.id)}>
                          {item.label}
                        </CommandItem>
                      ))}
                    </CommandGroup>
                  ))}
                </CommandList>
              </Command>
            </DialogContent>
          </Dialog>
        </main>
      </div>
    </div>
  );
}
