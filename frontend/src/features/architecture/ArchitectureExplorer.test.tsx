import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { ArchitectureVisualizationGraph } from "../../api";

vi.mock("@xyflow/react", async () => {
  const React = await import("react");
  return {
    Background: () => null,
    Controls: () => null,
    MarkerType: { ArrowClosed: "arrowclosed" },
    ReactFlow: ({ nodes, onNodeClick, children }: { nodes: Array<{ id: string; data: { label: React.ReactNode }; className?: string }>; onNodeClick?: (event: unknown, node: { id: string }) => void; children?: React.ReactNode }) => React.createElement("div", { "aria-label": "Mock graph" },
      ...nodes.map((node) => React.createElement("button", { key: node.id, className: node.className, onClick: () => onNodeClick?.({}, node) }, node.data.label), children),
    ),
  };
});

import { ArchitectureExplorer } from "./ArchitectureExplorer";

const graph: ArchitectureVisualizationGraph = {
  view_id: "containers", view_type: "container", title: "Container view", description: "Saved layout", direction: "LR", status: "ready", canonical_fingerprint: "abc",
  nodes: [
    { id: "web", position: { x: 0, y: 0 }, width: 220, height: 76, data: { label: "Web client", source_element_id: "WEB-1", element_type: "container", category: "application", layer: "presentation", related_requirement_ids: ["REQ-1"] } },
    { id: "api", position: { x: 300, y: 0 }, width: 220, height: 76, data: { label: "Application API", source_element_id: "API-1", element_type: "container", category: "application", layer: "application", related_requirement_ids: ["REQ-2"] } },
  ],
  edges: [{ id: "web-api", source: "web", target: "api", label: "HTTPS request", data: { related_requirement_ids: ["REQ-1"] } }],
  boundaries: [], findings: [], layout: { canvas: { width: 700, height: 400 } },
};

it("selects a graph node and highlights its adjacent relationship", () => {
  const { container } = render(<ArchitectureExplorer graph={graph} />);
  fireEvent.click(screen.getAllByRole("button", { name: /Application API/ })[0]);
  expect(container.querySelector(".canonical-architecture__node--selected")).toBeTruthy();
  expect(screen.getAllByText("Application API")[0]).toBeVisible();
  expect(screen.getByText("Relationships (1)")).toBeVisible();
});

it("filters by requirement and retains accessible graph selection", () => {
  const { container } = render(<ArchitectureExplorer graph={graph} />);
  fireEvent.change(screen.getByLabelText("Highlight requirement"), { target: { value: "REQ-1" } });
  const nodes = container.querySelectorAll(".canonical-architecture__node");
  expect(nodes[0]).not.toHaveClass("canonical-architecture__node--dim");
  expect(nodes[1]).toHaveClass("canonical-architecture__node--dim");
  fireEvent.click(screen.getAllByRole("button", { name: /Application API/ })[0]);
  expect(container.querySelector(".canonical-architecture__node--selected")).toBeTruthy();
});



