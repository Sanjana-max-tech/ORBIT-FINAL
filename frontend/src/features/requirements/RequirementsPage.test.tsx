import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { orbitApi, type Requirement, type RequirementsEngineering } from "../../api";
import { RequirementsPage } from "./RequirementsPage";

const item: Requirement = {
  id: 13, title: "Submit a request", description: "Students can submit requests.",
  requirement_kind: "FR", requirement_code: "FR-001", priority: "medium",
  category: "functional", status: "identified", acceptance_criteria: [],
};
const snapshot: RequirementsEngineering = {
  project_id: 17, intake_version: 3, intelligence_report_version: 4,
  catalog: [{ id: "registrar", kind: "stakeholder", text: "Registrar", reference: "Intake v3 / stakeholders" }],
  traceability: [{
    id: 13, code: "FR-001", revision: "r1", version: 1, origin: "user_text",
    source_text: item.description, references: [], linked_ids: [], priority_rationale: "Recorded priority.",
    constraints: [], assumptions: [], dependencies: [],
  }],
  dependencies: [], constraints: [], assumptions: [],
  validation: { status: "READY_WITH_WARNINGS", blockers: [], warnings: ["Review criteria."],
    conflicts: [], missing_dependencies: [], duplicate_candidates: [] },
};

afterEach(() => vi.restoreAllMocks());

it("loads approved versions and explicitly accepts generated criterion drafts", async () => {
  vi.spyOn(orbitApi, "requirements").mockResolvedValue([item]);
  vi.spyOn(orbitApi, "clarifications").mockResolvedValue([]);
  vi.spyOn(orbitApi, "requirementsEngineering").mockResolvedValue(snapshot);
  const revise = vi.spyOn(orbitApi, "reviseRequirement").mockResolvedValue(item);
  vi.spyOn(orbitApi, "generateAcceptanceCriteria").mockResolvedValue({
    requirement_id: 13, requirement_code: "FR-001", clarification_questions: [],
    criteria: [{ description: "The system creates a request record.", basis: item.description, validation_feedback: "" }],
  });
  const navigate = vi.fn();
  render(<RequirementsPage projectId={17} onNavigateStage={navigate} />);
  await screen.findByText("Intake v3 · Intelligence report v4");
  const card = within(screen.getByRole("article").querySelector(".acceptance-criteria-editor")! as HTMLElement);
  fireEvent.click(card.getByRole("button", { name: "Generate Missing Criteria" }));
  expect(await card.findByLabelText(/AI generated draft/)).toHaveValue("The system creates a request record.");
  expect(revise).not.toHaveBeenCalled();
  fireEvent.click(card.getByRole("button", { name: "Accept generated criteria and save" }));
  await waitFor(() => expect(revise).toHaveBeenCalledWith(13, {
    expected_revision: "r1",
    acceptance_criteria: [{ description: "The system creates a request record.", basis: item.description }],
  }));
  fireEvent.click(screen.getByRole("button", { name: "Open specification review" }));
  expect(navigate).toHaveBeenCalledWith("Specification");
});

it("directs the user to intelligence when the approved source is missing", async () => {
  vi.spyOn(orbitApi, "requirements").mockResolvedValue([]);
  vi.spyOn(orbitApi, "clarifications").mockResolvedValue([]);
  vi.spyOn(orbitApi, "requirementsEngineering").mockResolvedValue({
    ...snapshot, intelligence_report_version: undefined,
    source_error: "Approve an Intelligence Report before generating requirements.",
  });
  const navigate = vi.fn();
  render(<RequirementsPage projectId={17} onNavigateStage={navigate} />);
  fireEvent.click(await screen.findByRole("button", { name: "Open source workflow" }));
  expect(navigate).toHaveBeenCalledWith("Intelligence");
  expect(screen.getByRole("button", { name: "Generate requirements" })).toBeDisabled();
});
