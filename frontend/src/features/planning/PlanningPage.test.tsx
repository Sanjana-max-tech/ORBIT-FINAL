import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { orbitApi, type ImplementationPlan } from "../../api";
import { PlanningPage } from "./PlanningPage";

const makePlan = (status: string, edit_revision: number): ImplementationPlan => ({
  plan_id: "plan-1", revision: 1, analysis_id: 2, project_name: "Leave portal", status,
  execution_order: ["TASK-1"], architecture: null,
  tasks: [{ task_id: "TASK-1", name: "Build API", description: "Implement the API", requirement_ids: [1],
    category: "backend", acceptance_criteria: [{ description: "Returns a request id", basis: "Approved API" }],
    dependencies: [], priority: "medium", complexity: "low", task_status: "planned", approval_status: "pending" }],
  planning: { title: "Implementation plan", edit_revision, source_current: true,
    validation: { ready: true, findings: [] }, scheduling_assumptions: [], work_packages: [],
    milestones: [{ id: "build", name: "Build", task_ids: ["TASK-1"], effort: { minimum_hours: 2, maximum_hours: 5 } }],
    critical_path: { task_ids: ["TASK-1"] }, risks: [], dependencies: [], change_impact: {} },
});

afterEach(() => vi.restoreAllMocks());

it("edits a generated plan, completes review, and opens Requirements", async () => {
  const draft = makePlan("draft", 1);
  const edited = makePlan("draft", 2);
  const submitted = makePlan("in_review", 2);
  const approved = makePlan("approved", 2);
  vi.spyOn(orbitApi, "plans").mockResolvedValueOnce([draft]).mockResolvedValueOnce([edited])
    .mockResolvedValueOnce([submitted]).mockResolvedValueOnce([approved]);
  vi.spyOn(orbitApi, "architectureHandoff").mockResolvedValue({ required: true, source_specification_id: null, architecture: null });
  vi.spyOn(orbitApi, "editPlan").mockResolvedValue(edited);
  vi.spyOn(orbitApi, "reviewPlan").mockResolvedValueOnce(submitted).mockResolvedValueOnce(approved);
  const navigate = vi.fn();
  render(<PlanningPage projectId={17} onNavigateStage={navigate} />);
  expect((await screen.findAllByText("TASK-1")).length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole("button", { name: "View" }));
  fireEvent.change(screen.getByLabelText("Task title"), { target: { value: "Build reviewed API" } });
  fireEvent.click(screen.getByRole("button", { name: "Save task changes" }));
  await waitFor(() => expect(orbitApi.editPlan).toHaveBeenCalledWith(17, "plan-1", expect.objectContaining({ expected_revision: 1 })));
  fireEvent.click(await screen.findByRole("button", { name: "Submit for review" }));
  await waitFor(() => expect(orbitApi.reviewPlan).toHaveBeenCalledWith(17, "plan-1", "submit", 2, undefined));
  fireEvent.click(await screen.findByRole("button", { name: "Approve plan" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Open Requirements" })).toBeTruthy());
  fireEvent.click(screen.getByRole("button", { name: "Open Requirements" }));
  expect(navigate).toHaveBeenCalledWith("Requirements");
});
