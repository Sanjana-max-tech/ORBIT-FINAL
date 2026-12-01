import { useMemo, useRef, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node, type ReactFlowInstance } from "@xyflow/react";
import { Maximize, Network, PanelRightOpen, Search, Target } from "lucide-react";
import type { ArchitectureVisualizationGraph, ArchitectureVisualizationNode } from "../../api";
import { ContextInspector } from "../../components/ContextInspector";
import "@xyflow/react/dist/style.css";

const requirementIds = (graph: ArchitectureVisualizationGraph) => [...new Set([
  ...graph.nodes.flatMap(({ data }) => data.related_requirement_ids ?? []),
  ...graph.edges.flatMap(({ data }) => data?.related_requirement_ids ?? []),
])].sort();

export function ArchitectureExplorer({ graph }: { graph: ArchitectureVisualizationGraph }) {
  const [selectedId, setSelectedId] = useState<string | undefined>(() => graph.nodes[0]?.id);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [requirement, setRequirement] = useState("all");
  const [canvasNotice, setCanvasNotice] = useState("");
  const canvas = useRef<HTMLDivElement>(null);
  const flow = useRef<ReactFlowInstance | null>(null);
  const selected = graph.nodes.find(({ id }) => id === selectedId);
  const selectedData = selected?.data;
  const categories = useMemo(() => [...new Set(graph.nodes.map(({ data }) => data.category).filter((value): value is string => Boolean(value)))].sort(), [graph.nodes]);
  const requirements = useMemo(() => requirementIds(graph), [graph]);
  const relatedIds = useMemo(() => {
    if (!selectedId) return new Set<string>();
    const related = new Set([selectedId]);
    graph.edges.forEach(({ source, target }) => {
      if (source === selectedId) related.add(target);
      if (target === selectedId) related.add(source);
    });
    return related;
  }, [graph.edges, selectedId]);
  const nodes = useMemo<Node[]>(() => {
    const query = search.trim().toLocaleLowerCase();
    const graphNodes: Node[] = graph.nodes.map((node) => {
      const { data } = node;
      const matchesSearch = !query || [data.label, data.description, data.source_element_id, ...(data.technologies ?? []), ...(data.related_requirement_ids ?? [])]
        .some((value) => value?.toLocaleLowerCase().includes(query));
      const matchesCategory = category === "all" || data.category === category;
      const matchesRequirement = requirement === "all" || data.related_requirement_ids?.includes(requirement);
      const dim = !matchesSearch || !matchesCategory || !matchesRequirement
        || (selectedId !== undefined && selectedId !== node.id && !relatedIds.has(node.id));
      return {
        id: node.id,
        type: "default",
        position: node.position,
        width: node.width ?? 220,
        height: node.height ?? 76,
        data: { source: data, label: <div className={`canonical-node__content canonical-node__content--${(data.category ?? "system").replaceAll("_", "-")}`}>
          <span className="canonical-node__type">{(data.element_type ?? data.category ?? "architecture element").replaceAll("_", " ")}</span>
          <strong>{data.label}</strong>
          {data.technologies?.length ? <small>{data.technologies.join(" · ")}</small> : null}
        </div> },
        className: `canonical-architecture__node${dim ? " canonical-architecture__node--dim" : ""}${node.id === selectedId ? " canonical-architecture__node--selected" : ""}`,
        ariaLabel: `${data.label}, ${data.category ?? "architecture element"}`,
        style: { width: node.width ?? 220, minHeight: node.height },
      };
    });
    const boundaries: Node[] = graph.boundaries.flatMap((boundary) => boundary.bounds ? [{
      id: `boundary:${boundary.boundary_id}`,
      type: "default",
      position: { x: boundary.bounds.x, y: boundary.bounds.y },
      width: boundary.bounds.width,
      height: boundary.bounds.height,
      zIndex: -1,
      selectable: false,
      draggable: false,
      data: { label: <div className="canonical-boundary"><span>{boundary.label}</span><small>{boundary.boundary_type.replaceAll("_", " ")}</small></div> },
      className: "canonical-architecture__boundary",
      style: { width: boundary.bounds.width, height: boundary.bounds.height },
    }] : []);
    return [...boundaries, ...graphNodes];
  }, [category, graph.boundaries, graph.nodes, relatedIds, requirement, search, selectedId]);
  const edges = useMemo<Edge[]>(() => {
    const query = search.trim().toLocaleLowerCase();
    return graph.edges.map((edge) => {
      const matchesRequirement = requirement === "all" || edge.data?.related_requirement_ids?.includes(requirement)
        || graph.nodes.some(({ id, data }) => (id === edge.source || id === edge.target) && data.related_requirement_ids?.includes(requirement));
      const dim = !matchesRequirement || (query.length > 0 && ![edge.label, edge.data?.relationship_type ?? "", String(edge.data?.protocol ?? "")]
        .some((value) => value.toLocaleLowerCase().includes(query)))
        || (selectedId !== undefined && edge.source !== selectedId && edge.target !== selectedId);
      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.label,
        className: dim ? "canonical-architecture__edge canonical-architecture__edge--dim" : "canonical-architecture__edge canonical-architecture__edge--related",
        labelStyle: { fill: "var(--orbit-text-secondary)", fontSize: 11 },
        labelBgStyle: { fill: "var(--orbit-surface)", fillOpacity: .94 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "var(--orbit-gold)" },
        ariaLabel: `${edge.label}: ${graph.nodes.find(({ id }) => id === edge.source)?.data.label ?? edge.source} to ${graph.nodes.find(({ id }) => id === edge.target)?.data.label ?? edge.target}`,
      };
    });
  }, [graph.edges, graph.nodes, requirement, search, selectedId]);
  const connected = graph.edges.filter(({ source, target }) => source === selectedId || target === selectedId);
  const selectNode = (id: string, center = false) => {
    const selectedNode = graph.nodes.find(({ id: nodeId }) => nodeId === id);
    if (!selectedNode) return;
    setSelectedId(id);
    setInspectorOpen(true);
    if (center && flow.current) {
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      void flow.current.setCenter(selectedNode.position.x + (selectedNode.width ?? 210) / 2,
        selectedNode.position.y + (selectedNode.height ?? 64) / 2, { zoom: Math.max(.75, flow.current.getZoom()), duration: reduced ? 0 : 260 });
    }
  };

  return <section className="obsidian-architecture" aria-label={`${graph.title} architecture graph`}>
    <header className="obsidian-studio-header">
      <div><h3><Network size={17} aria-hidden="true" /> {graph.title}</h3>
        <p>{graph.nodes.length} elements · {graph.edges.length} relationships · {graph.boundaries.length} boundaries</p></div>
      <div className="page-actions">
        {!inspectorOpen && <button type="button" className="obsidian-icon-button" aria-label="Open element inspector" onClick={() => setInspectorOpen(true)}><PanelRightOpen size={17} aria-hidden="true" /></button>}
        <button type="button" className="obsidian-icon-button" aria-label="Fit architecture graph to view" onClick={() => void flow.current?.fitView({ padding: .16, duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 220 })}><Target size={17} aria-hidden="true" /></button>
        <button type="button" className="obsidian-icon-button" aria-label="Fullscreen architecture graph" onClick={() => {
          const operation = document.fullscreenElement ? document.exitFullscreen() : canvas.current?.requestFullscreen();
          void operation?.catch(() => setCanvasNotice("Fullscreen is unavailable in this browser."));
        }}><Maximize size={17} aria-hidden="true" /></button>
      </div>
    </header>
    {graph.description && <p className="canonical-architecture__description">{graph.description}</p>}
    <div className="canonical-architecture__filters" aria-label="Architecture graph filters">
      <label className="canonical-architecture__search"><Search size={15} aria-hidden="true" /><span className="sr-only">Search architecture elements</span>
        <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search elements, technologies, requirements…" /></label>
      <label><span className="sr-only">Filter by element type</span><select className="form-select" value={category} onChange={(event) => setCategory(event.target.value)}>
        <option value="all">All element types</option>{categories.map((item) => <option key={item} value={item}>{item.replaceAll("_", " ")}</option>)}
      </select></label>
      <label><span className="sr-only">Highlight requirement</span><select className="form-select" value={requirement} onChange={(event) => setRequirement(event.target.value)}>
        <option value="all">All requirements</option>{requirements.map((item) => <option key={item} value={item}>{item}</option>)}
      </select></label>
      <span className="canonical-architecture__hint">Select a node to inspect · drag canvas to pan</span>
    </div>
    {canvasNotice && <p role="status">{canvasNotice}</p>}
    <div className="obsidian-architecture__layout">
      <div className="obsidian-architecture__canvas canonical-architecture__canvas" ref={canvas}>
        <ReactFlow<Node, Edge> nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: .16 }} minZoom={.15} maxZoom={2.5}
          nodesDraggable={false} nodesConnectable={false} deleteKeyCode={null} panOnDrag selectionOnDrag={false}
          aria-label={`${graph.title} graph with backend calculated node positions`}
          onInit={(instance) => { flow.current = instance; }} onNodeClick={(_, node) => selectNode(node.id)}>
          <Background gap={24} size={1} color="var(--orbit-border)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      {inspectorOpen && <ContextInspector title={selectedData?.label ?? graph.title} context={graph.title} onClose={() => setInspectorOpen(false)}>
        {selectedData ? <>
          <p>{selectedData.description || "No description was provided for this element."}</p>
          <dl className="obsidian-inspector__facts">
            <div><dt>Type</dt><dd>{selectedData.element_type ?? selectedData.category ?? "Unspecified"}</dd></div>
            {selectedData.layer && <div><dt>Layer</dt><dd>{String(selectedData.layer)}</dd></div>}
            {selectedData.criticality != null && <div><dt>Criticality</dt><dd>{String(selectedData.criticality)}</dd></div>}
            {selectedData.sensitivity != null && <div><dt>Data sensitivity</dt><dd>{String(selectedData.sensitivity)}</dd></div>}
            <div><dt>Source element</dt><dd><code>{selectedData.source_element_id}</code></dd></div>
          </dl>
          {!!selectedData.responsibilities?.length && <div><strong>Responsibilities</strong><ul>{selectedData.responsibilities.map((value) => <li key={value}>{value}</li>)}</ul></div>}
          {!!selectedData.technologies?.length && <div><strong>Technologies</strong><ul>{selectedData.technologies.map((value) => <li key={value}>{value}</li>)}</ul></div>}
          {!!selectedData.related_requirement_ids?.length && <div><strong>Requirements</strong><ul>{selectedData.related_requirement_ids.map((value) => <li key={value}><button className="obsidian-outline" onClick={() => setRequirement(value)}>{value}</button></li>)}</ul></div>}
          {!!connected.length && <div><strong>Relationships ({connected.length})</strong><ul>{connected.map((edge) => {
            const relatedId = edge.source === selected.id ? edge.target : edge.source;
            const related = graph.nodes.find(({ id }) => id === relatedId);
            return <li key={edge.id}><button className="obsidian-outline" type="button" onClick={() => selectNode(relatedId, true)}>{edge.label} · {related?.data.label ?? relatedId}</button></li>;
          })}</ul></div>}
        </> : <p>Select a graph element to inspect its canonical details.</p>}
      </ContextInspector>}
    </div>
    {(graph.findings.length > 0 || graph.layout?.findings?.length) ? <details className="obsidian-architecture__findings">
      <summary>Canonical graph findings ({graph.findings.length + (graph.layout?.findings?.length ?? 0)})</summary>
      <ul>{[...graph.findings, ...(graph.layout?.findings ?? [])].map((finding, index) => <li key={`${finding.code}-${index}`}><strong>{finding.code}</strong> · {finding.message}{finding.recommendation && <p>{finding.recommendation}</p>}</li>)}</ul>
    </details> : null}
  </section>;
}

