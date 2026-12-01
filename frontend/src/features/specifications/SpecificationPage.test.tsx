import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SpecificationPage } from "./SpecificationPage";
import { ApiError } from "../../api";

const apiMocks = vi.hoisted(() => ({
  specifications: vi.fn(),
  questions: vi.fn(),
  analysis: vi.fn(),
  updateSpecificationDraft: vi.fn(),
  submitSpecification: vi.fn(),
  approveSpecification: vi.fn(),
  rejectSpecification: vi.fn(),
  generateSpecification: vi.fn(),
  generateAcceptanceCriteria: vi.fn(),
  analyze: vi.fn(),
}));

vi.mock("../../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../api")>();
  return {
    ...actual,
    orbitApi: { ...actual.orbitApi, ...apiMocks },
  };
});

const baseAnalysis = {
  project_id: 7,
  total_requirements: 1,
  objective_clarity: "clear",
  requirements: [{
    requirement_id: "FR-001",
    title: "Book appointment",
    description: "Patients can book an available appointment.",
    category: "unclassified",
    priority: "high",
    requirement_kind: "FR",
    origin: "user_text",
    acceptance_criteria: [{ description: "One slot is confirmed.", basis: "user_text" }],
  }],
  inferred_requirements: [{
    suggestion_id: "inferred-1",
    title: "Appointment waitlist",
    description: "Patients can join a waitlist when no slots are available.",
    evidence: "inferred",
    category: "unclassified",
    priority: "medium",
    requirement_kind: "FR",
  }],
  recommendations: [{
    suggestion_id: "recommendation-1",
    title: "Appointment reminder",
    description: "Send reminders before an appointment.",
    evidence: "recommendation",
    category: "unclassified",
    priority: "medium",
    requirement_kind: "NFR",
  }],
  review_decisions: {},
  readiness: { status: "needs_clarification", score: 72, rationale: ["Resolve open questions."] },
  specification: {
    project_overview: { project_objective: "Reduce manual clinic scheduling work." },
    user_roles: [{ name: "Patient", description: "Books appointments." }],
    workflows: [],
    requirements: [{
      requirement_id: "FR-001",
      title: "Book appointment",
      description: "Patients can book an available appointment.",
      requirement_kind: "FR",
      priority: "high",
      acceptance_criteria: [{ description: "One slot is confirmed.", basis: "user_text" }],
    }],
    technical_specification: { backend: [{ description: "FastAPI" }] },
    open_questions: ["Should patients receive email reminders?"],
    missing_information: [],
    critical_missing_information: [],
  },
};

const specVersion = {
  project_id: 7,
  specification_id: 11,
  analysis_id: 11,
  version: 1,
  status: "draft" as const,
  analysis_status: "draft" as const,
  readiness: baseAnalysis.readiness,
  specification: baseAnalysis.specification,
  analysis: baseAnalysis,
};

describe("SpecificationPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.specifications.mockResolvedValue([specVersion]);
    apiMocks.questions.mockResolvedValue([{ question: "Should patients receive email reminders?", answered: false }]);
    apiMocks.analysis.mockResolvedValue({ analysis_result: baseAnalysis });
    apiMocks.updateSpecificationDraft.mockResolvedValue(specVersion);
    apiMocks.submitSpecification.mockResolvedValue(specVersion);
    apiMocks.approveSpecification.mockResolvedValue(specVersion);
    apiMocks.rejectSpecification.mockResolvedValue(specVersion);
    apiMocks.generateSpecification.mockResolvedValue(specVersion);
    apiMocks.generateAcceptanceCriteria.mockResolvedValue({
      requirement_id: 8,
      requirement_code: "FR-001",
      criteria: [{
        description: "The system displays the booked appointment in the patient's schedule.",
        basis: "Patients can book an available appointment.",
        validation_feedback: "",
      }],
      clarification_questions: [],
    });
    apiMocks.analyze.mockResolvedValue(baseAnalysis);
  });

  it("shows the specification and records explicit decisions with the complete analysis payload", async () => {
    render(<SpecificationPage projectId={7} />);

    expect(await screen.findByText("Reduce manual clinic scheduling work.")).toBeInTheDocument();
    expect(screen.getByText("FR-001: Book appointment")).toBeInTheDocument();
    expect(screen.getByText("Resolve open questions.")).toBeInTheDocument();

    const inferred = screen.getByRole("heading", { name: "Appointment waitlist" }).closest("article");
    const recommended = screen.getByRole("heading", { name: "Appointment reminder" }).closest("article");
    expect(inferred).not.toBeNull();
    expect(recommended).not.toBeNull();
    fireEvent.click(within(inferred as HTMLElement).getByRole("button", { name: "Accept" }));
    fireEvent.click(within(recommended as HTMLElement).getByRole("button", { name: "Reject" }));
    fireEvent.click(screen.getByRole("button", { name: "Save review decisions" }));

    await waitFor(() => expect(apiMocks.updateSpecificationDraft).toHaveBeenCalledOnce());
    expect(apiMocks.updateSpecificationDraft).toHaveBeenCalledWith(
      7,
      11,
      baseAnalysis,
      [
        { suggestion_id: "inferred-1", decision: "accepted" },
        { suggestion_id: "recommendation-1", decision: "rejected" },
      ],
      "Reviewed generated inferences and recommendations.",
    );
  });

  it("saves edited analysis data in the shape required by the backend review endpoint", async () => {
    render(<SpecificationPage projectId={7} />);
    await screen.findByRole("button", { name: "Edit Draft" });
    fireEvent.click(screen.getByRole("button", { name: "Edit Draft" }));

    const editor = await screen.findByLabelText("Edit Specification Draft Payload (JSON)");
    const revised = { ...baseAnalysis, review_notes: "Reviewed for the demo." };
    fireEvent.change(editor, { target: { value: JSON.stringify(revised) } });
    fireEvent.click(screen.getByRole("button", { name: "Save Draft" }));

    await waitFor(() => expect(apiMocks.updateSpecificationDraft).toHaveBeenCalledOnce());
    expect(apiMocks.updateSpecificationDraft).toHaveBeenCalledWith(
      7,
      11,
      revised,
      [],
      undefined,
    );
  });

  it("keeps structured generation blockers visible without replacing the dashboard", async () => {
    apiMocks.generateSpecification.mockRejectedValue(new ApiError(409, {
      blockers: ["Add measurable acceptance criteria to FR-001."],
    }));
    render(<SpecificationPage projectId={7} />);

    await screen.findByText("Appointment waitlist");
    fireEvent.click(screen.getByRole("button", { name: "Generate Specification" }));

    expect(await screen.findByText("Add measurable acceptance criteria to FR-001.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "System Specification & Readiness Gating" })).toBeInTheDocument();
  });

  it("generates criteria as drafts and saves them only when the reviewer accepts", async () => {
    render(<SpecificationPage projectId={7} />);
    await screen.findByText("FR-001: Book appointment");
    fireEvent.click(screen.getByRole("button", { name: "Edit criteria" }));
    fireEvent.click(screen.getByRole("button", { name: "Generate Missing Criteria" }));

    expect(await screen.findByLabelText("AI generated draft (not accepted)")).toHaveValue(
      "The system displays the booked appointment in the patient's schedule.",
    );
    expect(apiMocks.updateSpecificationDraft).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Accept generated criteria and save" }));

    await waitFor(() => expect(apiMocks.updateSpecificationDraft).toHaveBeenCalledOnce());
    const savedAnalysis = apiMocks.updateSpecificationDraft.mock.calls[0][2] as typeof baseAnalysis;
    expect(savedAnalysis.requirements[0].acceptance_criteria).toHaveLength(2);
    expect(savedAnalysis.specification.requirements[0].acceptance_criteria).toEqual(
      savedAnalysis.requirements[0].acceptance_criteria,
    );
  });

  it("turns a missing-criteria blocker ID into a direct criteria editor action", async () => {
    const blocked = {
      ...specVersion,
      readiness: { status: "needs_clarification", score: 60, rationale: ["Add measurable acceptance criteria for: FR-001"] },
      analysis: { ...baseAnalysis, readiness: { status: "needs_clarification", score: 60, rationale: ["Add measurable acceptance criteria for: FR-001"] } },
    };
    apiMocks.specifications.mockResolvedValue([blocked]);
    render(<SpecificationPage projectId={7} />);
    await screen.findByRole("button", { name: "FR-001" });
    fireEvent.click(screen.getByRole("button", { name: "FR-001" }));
    expect(await screen.findByLabelText("Criterion 1")).toBeInTheDocument();
  });
});
