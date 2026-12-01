import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ApiError, type Architecture } from "../../api";
import { ArchitecturePage } from "./ArchitecturePage";

const api = vi.hoisted(() => ({
  architectures: vi.fn(), submitArchitecture: vi.fn(), approveArchitecture: vi.fn(),
  rejectArchitecture: vi.fn(), reviseArchitecture: vi.fn(), architectureVisualizations: vi.fn(),
}));
vi.mock("../../api", async importOriginal => {
  const original = await importOriginal<typeof import("../../api")>();
  return { ...original, orbitApi: { ...original.orbitApi, ...api } };
});

const draft: Architecture = {
  id: 8, project_id: 7, version: 2, status: "draft", source_current: true, source_specification_id: 5,
  architecture: { drivers: [{ id: "DRV-1", name: "Auditable changes", description: "Record all approvals.",
    implications: "Persist actor evidence.", constraints: [], priority: "high", related_requirement_ids: ["NFR-1"] }] },
  validation: { ready_for_review: true, errors: [], warnings: [], recommendations: [], uncovered_requirement_ids: [],
    source: { specification_version: 4, intake_version: 3, intelligence_report_version: 2 },
    traceability: { "NFR-1": { components: ["APP-1"], objectives: ["objective-1"] } } },
};

beforeEach(() => {
  vi.clearAllMocks();
  api.architectures.mockResolvedValue([draft]);
  api.architectureVisualizations.mockResolvedValue({ model: {}, human_review_required: true, source_current: true, architecture_status: "draft", views: [
    { view_id: "system_context", title: "System context", validation: { status: "ready", eligible_for_frontend_preview: false, blocker_count: 0, warning_count: 0, information_count: 0, findings: [] }, graph: null },
    { view_id: "containers", title: "Container view", validation: { status: "blocked", eligible_for_frontend_preview: false, blocker_count: 1, warning_count: 0, information_count: 0, findings: [{ code: "NO_GRAPH", message: "A required element is missing.", severity: "BLOCKER" }] }, graph: null },
  ] });
});

it("renders provenance, structured design, coverage and historical change impact", async () => {
  api.architectures.mockResolvedValue([draft, { ...draft, id: 6, version: 1, status: "approved", source_current: false,
    change_impact: { changed: ["NFR-1"], affected: { components: ["APP-1"] } } }]);
  render(<ArchitecturePage projectId={7} projectName="Leave portal" />);
  expect(await screen.findByText("SRS v4 #5")).toBeVisible();
  expect(screen.getByText("Leave portal")).toBeVisible();
  expect(screen.getByText("Intake v3")).toBeVisible();
  fireEvent.click(screen.getByText("Architecture drivers"));
  expect(screen.getByText("Auditable changes")).toBeVisible();
  fireEvent.click(screen.getByText("Requirement traceability"));
  expect(screen.getByText("objective-1")).toBeVisible();
  fireEvent.change(screen.getByLabelText("Version history"), { target: { value: "6" } });
  expect(screen.getByText("Source requires reassessment")).toBeVisible();
  expect(screen.getByText(/Affected components.*APP-1/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Revise Architecture" })).toBeNull();
});

it("submits, approves and shows the exact project planning action", async () => {
  const inReview = { ...draft, status: "in_review", review_note: "Scope checked." };
  const approved = { ...draft, status: "approved", reviewer_id: "reviewer" };
  api.architectures.mockResolvedValueOnce([draft]).mockResolvedValueOnce([inReview]).mockResolvedValue([approved]);
  api.submitArchitecture.mockResolvedValue(inReview);
  api.approveArchitecture.mockResolvedValue(approved);
  const onOpenPlanning = vi.fn();
  render(<ArchitecturePage projectId={7} onOpenPlanning={onOpenPlanning} />);
  await screen.findByText("Ready for human review");
  fireEvent.change(screen.getByLabelText("Review note (optional)"), { target: { value: "Scope checked." } });
  fireEvent.click(screen.getByRole("button", { name: "Submit for review" }));
  expect(api.submitArchitecture).toHaveBeenCalledWith(8, "Scope checked.");
  fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve architecture" }));
  await screen.findByText("Reviewed by reviewer");
  fireEvent.click(screen.getByRole("button", { name: "Open project planning" }));
  expect(onOpenPlanning).toHaveBeenCalledOnce();
});

it("disables review for blockers and surfaces a rejected revision request", async () => {
  api.architectures.mockResolvedValue([{ ...draft, validation: { ...draft.validation!, ready_for_review: false,
    errors: [{ code: "runtime_mapping_missing", message: "Map APP-1 to a deployment service.", requirement_ids: [] }] } }]);
  api.reviseArchitecture.mockRejectedValue(new ApiError(409, "Reload the latest version."));
  render(<ArchitecturePage projectId={7} />);
  expect(await screen.findByText("Blockers (1)")).toBeVisible();
  expect(screen.getByRole("button", { name: "Submit for review" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Revise Architecture" }));
  fireEvent.change(screen.getByLabelText(/Revision Change Summary/), { target: { value: "Add missing runtime mapping." } });
  fireEvent.click(screen.getByRole("button", { name: "Submit Architecture Revision" }));
  expect(await screen.findByText("Reload the latest version.")).toBeVisible();
});

it("requires a rejection note and shows the saved review outcome", async () => {
  const queued = { ...draft, status: "in_review" };
  const rejected = { ...draft, status: "rejected", review_note: "Review retention controls." };
  api.architectures.mockResolvedValueOnce([queued]).mockResolvedValue([rejected]);
  api.rejectArchitecture.mockResolvedValue(rejected);
  render(<ArchitecturePage projectId={7} />);
  fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
  expect(screen.getByRole("button", { name: "Confirm rejection" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Rejection note (required)"), { target: { value: "Review retention controls." } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm rejection" }));
  expect(api.rejectArchitecture).toHaveBeenCalledWith(8, "Review retention controls.");
  expect(await screen.findByText(/Review note.*Review retention controls/)).toBeVisible();
});


it("loads backend visualization data, switches views, shows blockers, and keeps approval separate", async () => {
  render(<ArchitecturePage projectId={7} />);
  const viewPicker = await screen.findByLabelText("Architecture view");
  expect(api.architectureVisualizations).toHaveBeenCalledWith(8, undefined, expect.any(AbortSignal));
  expect(viewPicker).toHaveValue("system_context");
  fireEvent.change(viewPicker, { target: { value: "containers" } });
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(viewPicker).toHaveValue("containers");
  expect(screen.getByText("blocked")).toBeVisible();
  expect(screen.getByText(/1 blockers.*0 warnings.*0 notes/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Submit for review" })).toBeEnabled();
});

it("shows a visualization loading state and handles API errors without replacing lifecycle controls", async () => {
  let rejectRequest!: (error: Error) => void;
  api.architectureVisualizations.mockReturnValueOnce(new Promise((_resolve, reject) => { rejectRequest = reject; }));
  render(<ArchitecturePage projectId={7} />);
  expect(await screen.findByText(/Loading saved architecture views/)).toBeVisible();
  rejectRequest(new Error("Permission denied"));
  expect(await screen.findByText("Permission denied")).toBeVisible();
  expect(screen.getByRole("button", { name: "Submit for review" })).toBeEnabled();
});

