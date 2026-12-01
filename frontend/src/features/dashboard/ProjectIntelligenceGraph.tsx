import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  ArrowUpRight, Boxes, CheckCircle2, CircleHelp, ClipboardCheck, Clock3, CodeXml, FileCheck2,
  FlaskConical, Focus, GitFork, List, ListChecks, ListTodo, Maximize, Minus, Network,
  Orbit, PanelRightOpen, Plus, Search, Shield, Sparkles, TriangleAlert, Users, type LucideIcon,
} from "lucide-react";
import type { Project } from "../../api";
import type { Stage } from "../../app/StageNavigation";
import { ContextInspector } from "../../components/ContextInspector";
import { StatusBadge } from "../../components/index";

export type GraphModuleId = "intake" | "requirements" | "criteria" | "clarifications" | "specification" | "architecture" |
  "planning" | "workforce" | "development" | "testing" | "governance";
export type GraphModule = { id: GraphModuleId; status: string; detail?: string; content?: ReactNode };

const width = 1000;
const height = 650;
const center = { x: 496, y: 320 };
const nodes: Record<GraphModuleId, {
  label: string; stage: Stage; x: number; y: number; group: string; icon: LucideIcon; parent?: GraphModuleId;
}> = {
  intake: { label: "Project Intake", stage: "Projects", x: 237, y: 141, group: "discovery", icon: Sparkles },
  requirements: { label: "Requirements", stage: "Requirements", x: 199, y: 307, group: "discovery", icon: ListChecks },
  criteria: { label: "Acceptance Criteria", stage: "Requirements", x: 293, y: 448, group: "discovery", icon: ClipboardCheck, parent: "requirements" },
  clarifications: { label: "Clarifications", stage: "Clarifications", x: 99, y: 453, group: "discovery", icon: CircleHelp, parent: "requirements" },
  specification: { label: "Specification", stage: "Specification", x: 485, y: 104, group: "design", icon: FileCheck2 },
  architecture: { label: "Architecture", stage: "Architecture", x: 711, y: 135, group: "design", icon: Network },
  planning: { label: "Planning", stage: "Planning", x: 787, y: 306, group: "delivery", icon: ListTodo },
  workforce: { label: "Workforce", stage: "Workforce", x: 897, y: 448, group: "delivery", icon: Users, parent: "planning" },
  development: { label: "Development", stage: "Development", x: 687, y: 470, group: "delivery", icon: CodeXml, parent: "planning" },
  testing: { label: "Testing", stage: "Testing", x: 766, y: 566, group: "delivery", icon: FlaskConical, parent: "development" },
  governance: { label: "Governance", stage: "Governance", x: 440, y: 548, group: "control", icon: Shield },
};

const branches = [
  { id: "discovery", label: "Discovery" }, { id: "design", label: "Design" },
  { id: "delivery", label: "Delivery" }, { id: "control", label: "Control" },
];

type GraphPosition = { x: number; y: number };
type GraphView = { view: "graph" | "list"; selected: GraphModuleId | null; zoom: number; offset: GraphPosition };
const origin = { x: 0, y: 0 };

function storedView(projectId?: number): Partial<GraphView> {
  if (!projectId) return {};
  try {
    const value = JSON.parse(sessionStorage.getItem(`orbit-graph-${projectId}`) ?? "{}") as Partial<GraphView>;
    return {
      view: value.view === "graph" || value.view === "list" ? value.view : undefined,
      selected: value.selected && Object.hasOwn(nodes, value.selected) ? value.selected : null,
      zoom: typeof value.zoom === "number" ? Math.min(2.25, Math.max(.65, value.zoom)) : 1,
      offset: Number.isFinite(value.offset?.x) && Number.isFinite(value.offset?.y) ? value.offset : origin,
    };
  } catch {
    return {};
  }
}

type Props = {
  project?: Project;
  projects: Project[];
  modules: GraphModule[];
  overview?: ReactNode;
  onOpen: (stage: Stage) => void;
  onSelectProject: (id: number) => void;
};

export function ProjectIntelligenceGraph({ project, projects, modules, overview, onOpen, onSelectProject }: Props) {
  const [saved] = useState(() => storedView(project?.id));
  const compact = window.matchMedia("(max-width: 600px)").matches;
  const [view, setView] = useState<GraphView["view"]>(() => project && !compact ? saved.view ?? "graph" : "list");
  const [selected, setSelected] = useState<GraphModuleId | null>(saved.selected ?? null);
  const [inspect, setInspect] = useState(Boolean(project));
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [focused, setFocused] = useState(false);
  const [query, setQuery] = useState("");
  const [zoom, setZoom] = useState(saved.zoom ?? 1);
  const [offset, setOffset] = useState(saved.offset ?? origin);
  const [focusOffset, setFocusOffset] = useState(origin);
  const [fit, setFit] = useState(1);
  const viewport = useRef<HTMLDivElement>(null);
  const world = useRef<HTMLDivElement>(null);
  const dragging = useRef<{ x: number; y: number; offset: GraphPosition; latest: GraphPosition } | null>(null);
  const animationFrame = useRef<number>(0);
  const edgeId = useId();
  const projectName = project?.name.replace(/\*\*([^*]+)\*\*/g, "$1");

  useEffect(() => {
    if (!project?.id) return;
    try {
      sessionStorage.setItem(`orbit-graph-${project.id}`, JSON.stringify({ view, selected, zoom, offset }));
    } catch {
      // The graph remains usable when browser storage is unavailable.
    }
  }, [project?.id, view, selected, zoom, offset]);

  useEffect(() => () => cancelAnimationFrame(animationFrame.current), []);

  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      setFit(Math.min(entry.contentRect.width / width, entry.contentRect.height / height));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [view]);

  const selectedModule = modules.find((module) => module.id === selected);
  const selectedNode = selected ? nodes[selected] : undefined;
  const search = query.trim().toLowerCase();
  const visible = modules.filter((module) => {
    const node = nodes[module.id];
    return !collapsed.includes(node.group) && (!search || `${node.label} ${module.status}`.toLowerCase().includes(search));
  });
  const isRelated = (id: GraphModuleId) => !selectedNode || nodes[id].group === selectedNode.group;
  const focusedOn = focused && selectedNode ? selectedNode : center;
  const pan = focused ? focusOffset : offset;
  const setPan = focused ? setFocusOffset : setOffset;
  const position = (point: GraphPosition) => `translate(calc(-50% + ${point.x + (center.x - focusedOn.x) * fit * zoom}px), calc(-50% + ${point.y + (center.y - focusedOn.y) * fit * zoom}px)) scale(${fit * zoom})`;
  const adjustedZoom = (value: number) => setZoom(Math.min(2.25, Math.max(.65, value)));
  const resetView = () => { setZoom(1); setOffset(origin); setFocusOffset(origin); setFocused(false); };
  const choose = (id: GraphModuleId | null) => {
    setSelected(id);
    setInspect(true);
    setFocusOffset(origin);
    if (!id) setFocused(false);
  };

  const nodeButton = (module: GraphModule, inGraph: boolean, hidden = false) => {
    const node = nodes[module.id];
    const Icon = node.icon;
    return (
      <button key={module.id} type="button" className={inGraph ? "obsidian-graph__node" : "obsidian-module-list__row"}
        style={inGraph ? { left: node.x, top: node.y } : undefined}
        title={`${node.label} · ${module.detail ?? module.status}`}
        aria-pressed={selected === module.id} data-related={isRelated(module.id) || undefined} data-hidden={hidden || undefined}
        inert={hidden || undefined} aria-hidden={hidden || undefined}
        data-status={module.status} onClick={() => choose(module.id)}>
        <span className="obsidian-graph__glyph"><Icon size={23} aria-hidden="true" /></span>
        <span className="obsidian-graph__label"><strong>{node.label}</strong><small><i aria-hidden="true" />{module.status}</small></span>
      </button>
    );
  };

  return (
    <section className="obsidian-command" aria-labelledby="obsidian-command-title">
      <div className="obsidian-command__heading">
        <div>
          <div className="obsidian-command__context"><Orbit size={16} aria-hidden="true" /> Project intelligence</div>
          <h2 id="obsidian-command-title" title={projectName}>{projectName ?? "Command Center"}</h2>
          {project && <StatusBadge status={project.status} />}
        </div>
        <div className="obsidian-command__actions">
          {project && <button type="button" className="obsidian-outline" onClick={() => onOpen("Architecture")}><Network size={16} aria-hidden="true" /> Open Architecture Studio</button>}
          <button type="button" className="obsidian-outline" onClick={() => onOpen("Projects")}>Project registry <ArrowUpRight size={16} aria-hidden="true" /></button>
        </div>
      </div>

      <div className="obsidian-command__body">
        <div className="obsidian-graph">
          <div className="obsidian-graph__toolbar" aria-label="Intelligence graph controls">
            <div className="obsidian-segmented" role="group" aria-label="Project view">
              <button type="button" aria-pressed={view === "graph"} disabled={!project} onClick={() => { setView("graph"); setQuery(""); }}>
                <GitFork size={15} aria-hidden="true" /> Graph
              </button>
              <button type="button" aria-pressed={view === "list"} onClick={() => { setView("list"); setQuery(""); }}>
                <List size={15} aria-hidden="true" /> List
              </button>
            </div>
            <label className="obsidian-graph__search">
              <Search size={15} aria-hidden="true" />
              <input type="search" aria-label={view === "graph" ? "Filter graph modules" : "Filter projects and modules"}
                placeholder={view === "graph" ? "Filter modules" : "Find a project"} value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
            {view === "graph" && <div className="obsidian-graph__tools">
              <button type="button" aria-label="Zoom out" title="Zoom out" onClick={() => adjustedZoom(zoom - .2)} disabled={zoom <= .65}><Minus size={16} aria-hidden="true" /></button>
              <button type="button" aria-label="Fit to view" title="Fit to view (Home)" onClick={resetView}><Maximize size={15} aria-hidden="true" /></button>
              <button type="button" aria-label="Zoom in" title="Zoom in" onClick={() => adjustedZoom(zoom + .2)} disabled={zoom >= 2.25}><Plus size={16} aria-hidden="true" /></button>
              <button type="button" aria-pressed={focused} aria-label="Focus selected branch" title="Focus selected branch"
                disabled={!selected} onClick={() => { setFocusOffset(origin); setFocused((value) => !value); }}><Focus size={16} aria-hidden="true" /></button>
            </div>}
            {!inspect && project && <button type="button" className="obsidian-icon-button" aria-label="Open inspector" onClick={() => setInspect(true)}><PanelRightOpen size={17} aria-hidden="true" /></button>}
          </div>

          {view === "graph" ? (
            <>
              <div className="obsidian-graph__viewport" ref={viewport} role="region" tabIndex={0} aria-label="Project lifecycle navigation graph"
                onPointerDown={(event) => {
                  if (event.button !== 0 || (event.target as HTMLElement).closest("button")) return;
                  dragging.current = { x: event.clientX, y: event.clientY, offset: pan, latest: pan };
                  if (world.current) world.current.dataset.dragging = "true";
                  event.currentTarget.setPointerCapture(event.pointerId);
                }}
                onPointerMove={(event) => {
                  if (!dragging.current) return;
                  const start = dragging.current;
                  start.latest = { x: start.offset.x + event.clientX - start.x, y: start.offset.y + event.clientY - start.y };
                  if (!animationFrame.current) animationFrame.current = requestAnimationFrame(() => {
                    animationFrame.current = 0;
                    if (dragging.current && world.current) world.current.style.transform = position(dragging.current.latest);
                  });
                }}
                onLostPointerCapture={() => {
                  if (!dragging.current) return;
                  cancelAnimationFrame(animationFrame.current);
                  animationFrame.current = 0;
                  const next = dragging.current.latest;
                  if (world.current) {
                    world.current.style.transform = position(next);
                    delete world.current.dataset.dragging;
                  }
                  setPan(next);
                  dragging.current = null;
                }}
                onKeyDown={(event) => {
                  if (event.target !== event.currentTarget || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "+", "=", "-"].includes(event.key)) return;
                  event.preventDefault();
                  if (event.key === "Home") { resetView(); return; }
                  if (["+", "=", "-"].includes(event.key)) { adjustedZoom(zoom + (event.key === "-" ? -.2 : .2)); return; }
                  setPan(({ x, y }) => ({ x: x + (event.key === "ArrowLeft" ? 24 : event.key === "ArrowRight" ? -24 : 0),
                    y: y + (event.key === "ArrowUp" ? 24 : event.key === "ArrowDown" ? -24 : 0) }));
                }}
              >
                <div ref={world} className="obsidian-graph__world" data-focused={focused || undefined}
                  style={{ width, height, transform: position(pan) }}>
                  <svg className="obsidian-graph__edges" width={width} height={height} aria-hidden="true">
                    <defs>
                      <linearGradient id={`${edgeId}-metal`}>
                        <stop offset="0%" stopColor="var(--orbit-teal)" />
                        <stop offset="48%" stopColor="var(--orbit-gold)" />
                        <stop offset="100%" stopColor="var(--orbit-gold-light)" />
                      </linearGradient>
                    </defs>
                    <circle cx={center.x} cy={center.y} r="79" className="obsidian-graph__orbit obsidian-graph__orbit--ticks" />
                    <circle cx={center.x} cy={center.y} r="112" className="obsidian-graph__orbit" />
                    <circle cx={center.x} cy={center.y} r="181" className="obsidian-graph__orbit obsidian-graph__orbit--outer" />
                    {modules.map(({ id }) => {
                      const node = nodes[id];
                      const from = node.parent ? nodes[node.parent] : center;
                      const middleX = from.x + (node.x - from.x) * .5;
                      const path = `M ${from.x} ${from.y} C ${middleX} ${from.y}, ${middleX} ${node.y}, ${node.x} ${node.y}`;
                      const shown = visible.some((item) => item.id === id) && (!node.parent || visible.some((item) => item.id === node.parent));
                      return <path key={id} d={path} stroke={`url(#${edgeId}-metal)`} data-shown={shown || undefined}
                        data-selected={selected === id || undefined} data-related={isRelated(id) || undefined} />;
                    })}
                  </svg>
                  <button type="button" className="obsidian-graph__core" style={{ left: center.x, top: center.y }}
                    aria-pressed={selected === null} aria-label={`${projectName ?? "Project"} · Inspect project overview`} onClick={() => choose(null)}>
                    <span><Orbit size={38} strokeWidth={1.25} aria-hidden="true" /></span>
                    <strong title={projectName}>{projectName}</strong>
                  </button>
                  {modules.map((module) => nodeButton(module, true, !visible.includes(module)))}
                </div>
              </div>
              <div className="obsidian-graph__footer">
                <span><GitFork size={14} aria-hidden="true" /> Workflow navigation</span>
                <div role="group" aria-label="Visible graph branches">
                  {branches.map(({ id, label }) => <button type="button" key={id} aria-pressed={!collapsed.includes(id)}
                    onClick={() => {
                      if (selectedNode?.group === id && !collapsed.includes(id)) choose(null);
                      setCollapsed((current) => current.includes(id) ? current.filter((group) => group !== id) : [...current, id]);
                    }}>{label}</button>)}
                </div>
              </div>
              {visible.length === 0 && <p className="obsidian-graph__empty" role="status">No modules match the current filter.</p>}
            </>
          ) : (
            <div className="obsidian-module-list">
              <div>
                <h3>Projects</h3>
                <ul>{projects.filter((row) => `${row.name} ${row.id} ${row.description ?? ""}`.toLowerCase().includes(search)).map((row) => (
                  <li key={row.id}><button type="button" className="obsidian-module-list__row" aria-pressed={project?.id === row.id} onClick={() => onSelectProject(row.id)}>
                    <Boxes size={18} aria-hidden="true" /><strong>{row.name}</strong><StatusBadge status={row.status} />
                  </button></li>
                ))}</ul>
                {!projects.some((row) => `${row.name} ${row.id} ${row.description ?? ""}`.toLowerCase().includes(search)) && <p>No matching projects.</p>}
              </div>
              {project && <div>
                <h3>Project workspaces</h3>
                <button type="button" className="obsidian-module-list__row" aria-pressed={selected === null} onClick={() => choose(null)}>
                  <Orbit size={19} aria-hidden="true" /> Project overview
                </button>
                {modules.filter(({ id, status }) => `${nodes[id].label} ${status}`.toLowerCase().includes(search)).map((module) => nodeButton(module, false))}
              </div>}
            </div>
          )}
        </div>
        {inspect && project && <ContextInspector title={selectedNode?.label ?? "Project overview"} context={projectName} onClose={() => setInspect(false)}>
          {selectedModule ? <>
            <div className="obsidian-inspector__status" data-status={selectedModule.status}>
              {selectedModule.status === "complete" ? <CheckCircle2 size={16} aria-hidden="true" />
                : ["blocked", "revision required", "unavailable"].includes(selectedModule.status) ? <TriangleAlert size={16} aria-hidden="true" />
                : <Clock3 size={16} aria-hidden="true" />} {selectedModule.status}
            </div>
            {selectedModule.detail && <p>{selectedModule.detail}</p>}
            {selectedModule.content}
            {selectedNode && <button className="obsidian-outline" type="button" onClick={() => onOpen(selectedNode.stage)}>
              Open workspace <ArrowUpRight size={15} aria-hidden="true" />
            </button>}
          </> : overview}
        </ContextInspector>}
      </div>
    </section>
  );
}
