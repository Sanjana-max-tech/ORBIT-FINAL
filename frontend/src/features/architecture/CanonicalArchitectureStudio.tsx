import { useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { Maximize, Search } from "lucide-react";
import type { ArchitectureVisualizationGraph } from "../../api";
import "@xyflow/react/dist/style.css";

type Props = { graphs: Array<ArchitectureVisualizationGraph & { validationStatus?: string }>; loading: boolean; error?: string; stale?: boolean };

export function CanonicalArchitectureStudio({ graphs, loading, error, stale }: Props) {
  const [viewId, setViewId] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string>();
  const [selectedEdgeId, setSelectedEdgeId] = useState<string>();
  const [requirement, setRequirement] = useState("");
  const [search, setSearch] = useState("");
  const [notice, setNotice] = useState("");
  const activeGraph = graphs.find(graph => graph.view_id === viewId && graph.status === "ready" && graph.validationStatus !== "blocked") ?? graphs.find(graph => graph.status === "ready" && graph.validationStatus !== "blocked");
  const nodes = activeGraph?.nodes ?? [];
  const selected = nodes.find(node => node.id === selectedNodeId);
  const matchingIds = useMemo(() => {
    const query = search.trim().toLowerCase();
    return new Set(nodes.filter(node => (!requirement || node.data.related_requirement_ids?.includes(requirement))
      && (!query || `${node.data.label} ${node.data.description ?? ""} ${node.data.element_type}`.toLowerCase().includes(query)))
      .map(node => node.id));
  }, [nodes, requirement, search]);
  const flowNodes = useMemo<Node[]>(() => nodes.map(node => ({
    id: node.id,
    position: node.position,
    style: { width: node.width ?? 210, minHeight: node.height ?? 64 },
    data: { label: <div className="canonical-node-label">
      <small>{node.data.element_type.replaceAll("_", " ")}</small><strong>{node.data.label}</strong>
      {!!node.data.technologies?.length && <span>{node.data.technologies.slice(0, 2).join(" · ")}</span>}
    </div> },
    className: `${node.id === selectedNodeId ? "canonical-node-selected " : ""}${matchingIds.has(node.id) ? "" : "canonical-node-dimmed"}`,
    ariaLabel: `${node.data.label}, ${node.data.element_type}`,
  })), [nodes, selectedNodeId, matchingIds]);
  const flowEdges = useMemo<Edge[]>(() => (activeGraph?.edges ?? []).map(edge => ({
    id: edge.id, source: edge.source, target: edge.target, label: edge.label,
    labelStyle: { fill: "var(--orbit-text-secondary)", fontSize: 11 },
    labelBgStyle: { fill: "var(--orbit-surface)", fillOpacity: .9 },
    markerEnd: { type: MarkerType.ArrowClosed, color: edge.id === selectedEdgeId ? "var(--orbit-champagne)" : "var(--orbit-teal)" },
    style: { stroke: edge.id === selectedEdgeId ? "var(--orbit-champagne)" : "var(--orbit-teal)", strokeWidth: edge.id === selectedEdgeId ? 2.5 : 1.5 },
    animated: false,
  })), [activeGraph, selectedEdgeId]);
  const requirements = [...new Set(nodes.flatMap(node => node.data.related_requirement_ids ?? []))].sort();

  if (loading) return <section className="card" aria-live="polite"><h3>Architecture Studio</h3><p>Loading saved architecture views…</p></section>;
  if (error) return <section className="card" role="alert"><h3>Architecture Studio unavailable</h3><p>{error}</p></section>;
  if (!graphs.length) return <section className="card"><h3>Architecture Studio</h3><p>No saved canonical views are available for this architecture version.</p></section>;
  if (!activeGraph) return <section className="card"><h3>Architecture Studio</h3><p>The saved architecture did not pass visualization validation. Review its validation findings before viewing the graph.</p>
    {graphs.map(graph => <p key={graph.view_id}>{graph.title}: {String(graph.status || "unavailable")}</p>)}</section>;

  return <section className="obsidian-architecture canonical-studio" aria-label="Canonical architecture visualization studio">
    <header className="obsidian-studio-header"><div><h3>Architecture Studio</h3><p>{activeGraph.title} · {nodes.length} elements · {activeGraph.edges.length} relationships</p></div>
      <button className="btn btn--ghost btn--sm" type="button" onClick={() => {
        const canvas = document.querySelector<HTMLElement>(".canonical-studio__canvas");
        const operation = document.fullscreenElement ? document.exitFullscreen() : canvas?.requestFullscreen();
        void operation?.catch(() => setNotice("Fullscreen is unavailable in this browser."));
      }}><Maximize size={15} aria-hidden="true" /> Fullscreen</button>
    </header>
    {stale && <p role="status" className="canonical-studio__warning">This architecture uses an outdated approved specification. The diagram is historical and cannot be handed off as current.</p>}
    {notice && <p role="status">{notice}</p>}
    <div className="canonical-studio__toolbar">
      <label>Architecture view <select className="form-select" value={activeGraph.view_id} onChange={event => { setViewId(event.target.value); setSelectedNodeId(undefined); setSelectedEdgeId(undefined); }}>
        {graphs.map(graph => <option key={graph.view_id} value={graph.view_id} disabled={graph.status !== "ready" || graph.validationStatus === "blocked"}>{graph.title}{graph.status !== "ready" || graph.validationStatus === "blocked" ? " · unavailable" : ""}</option>)}
      </select></label>
      <label className="canonical-studio__search"><Search size={15} aria-hidden="true" /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search architecture elements" aria-label="Search architecture elements" /></label>
      <label>Requirement <select className="form-select" value={requirement} onChange={event => setRequirement(event.target.value)}><option value="">All requirements</option>{requirements.map(id => <option key={id}>{id}</option>)}</select></label>
    </div>
    <div className="canonical-studio__layout">
      <div className="canonical-studio__canvas" aria-label="Validated architecture graph">
        <ReactFlow<Node, Edge> nodes={flowNodes} edges={flowEdges} fitView fitViewOptions={{ padding: .2 }} minZoom={.12} maxZoom={2.5}
          nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, node) => { setSelectedNodeId(node.id); setSelectedEdgeId(undefined); }}
          onEdgeClick={(_, edge) => { setSelectedEdgeId(edge.id); setSelectedNodeId(undefined); }}>
          <Background gap={24} size={1} color="var(--orbit-border)" /><Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <aside className="canonical-studio__inspector" aria-live="polite">
        {selected ? <><small>{selected.data.element_type.replaceAll("_", " ")}</small><h4>{selected.data.label}</h4>
          <p>{selected.data.description || "No description was recorded for this element."}</p>
          {selected.data.responsibilities?.length ? <><strong>Responsibilities</strong><ul>{selected.data.responsibilities.map(item => <li key={item}>{item}</li>)}</ul></> : null}
          {selected.data.technologies?.length ? <p><strong>Technology</strong><br />{selected.data.technologies.join(" · ")}</p> : null}
          {selected.data.related_requirement_ids?.length ? <p><strong>Related requirements</strong><br />{selected.data.related_requirement_ids.map(id => <button className="obsidian-outline" key={id} type="button" onClick={() => setRequirement(id)}>{id}</button>)}</p> : null}
          {selected.data.boundary_ids?.length ? <p><strong>Architecture boundaries</strong><br />{selected.data.boundary_ids.join(" · ")}</p> : null}
        </> : selectedEdgeId ? (() => { const edge = activeGraph.edges.find(item => item.id === selectedEdgeId); return edge ? <><small>Relationship</small><h4>{edge.label || edge.data?.relationship_type || "Architecture relationship"}</h4><p>{edge.data?.description || "No additional relationship detail was recorded."}</p><p>{edge.source} → {edge.target}</p></> : null; })()
          : <p>Select an element or relationship to inspect its saved source details.</p>}
      </aside>
    </div>
    {activeGraph.boundaries.length > 0 && <p className="canonical-studio__legend"><strong>Boundaries:</strong> {activeGraph.boundaries.map(boundary => `${boundary.label} (${boundary.boundary_type})`).join(" · ")}</p>}
    {activeGraph.findings.length > 0 && <details><summary>Visualization findings ({activeGraph.findings.length})</summary><ul>{activeGraph.findings.map(finding => <li key={finding.code}>{finding.message}</li>)}</ul></details>}
    <details><summary>Graph legend</summary><p>Teal arrows show saved architecture relationships. Champagne highlights the selected relationship. Dimmed elements are outside the current search or requirement filter.</p></details>
  </section>;
}
