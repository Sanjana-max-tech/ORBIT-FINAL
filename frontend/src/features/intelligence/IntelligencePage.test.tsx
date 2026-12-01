import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../api";
import { IntelligencePage } from "./IntelligencePage";
import { businessReportsApi as api, type Finding, type IntelligenceReport } from "./businessReportsApi";

const evidence: Finding = { text: "Registrar", origin: "confirmed_intake", reference: "Intake v3 / stakeholders" };
const report: IntelligenceReport = {
  project_id: 17, project_name: "Enrollment", version: 1, intake_version: 3, status: "DRAFT",
  created_at: "2026-11-20T00:00:00Z", updated_at: "2026-11-20T00:00:00Z",
  executive_summary: { ...evidence, text: "Assess enrollment workflow." },
  business: {
    business_problem: [], challenges: [], objectives: [], outcomes: [], stakeholders: [evidence],
    users: [], processes: [], scope: [], success_metrics: [],
  },
  feasibility: {
    technical: { status: "FEASIBLE_WITH_CONDITIONS", explanation: "Confirm access.", evidence: [evidence],
      risks: [], assumptions: [], recommendations: [], missing_information: [] },
    operational: { status: "INSUFFICIENT_INFORMATION", explanation: "Confirm ownership.", evidence: [],
      risks: [], assumptions: [], recommendations: [], missing_information: [] },
    financial: { status: "INSUFFICIENT_INFORMATION", explanation: "Confirm funding.", evidence: [],
      risks: [], assumptions: [], recommendations: [], missing_information: [] },
    schedule: { status: "INSUFFICIENT_INFORMATION", explanation: "Confirm staffing.", evidence: [],
      risks: [], assumptions: [], recommendations: [], missing_information: [] },
  },
  risks: [{
    id: "RISK-1", description: "Campus access may delay testing.", category: "integration", likelihood: "medium",
    impact: "high", severity: "high", rationale: "Review risk.", evidence: [evidence], related: [evidence.reference],
    mitigation: { ...evidence, text: "Request a test account." }, owner: null, status: "open",
  }],
  dependencies: [{
    id: "DEP-1", name: "Enrollment API", kind: "external_api", confirmed: true, evidence, impact: "Confirm access.",
  }],
  constraints: [], assumptions: [], missing_information: [], recommendations: [], context_evidence: [],
  overall: "INSUFFICIENT_INFORMATION", overall_reason: "Information gaps remain.", ai_status: "not_requested",
  reviewer: null, review_note: null, outdated: false, change_impact: [],
};

afterEach(() => vi.restoreAllMocks());

it("loads a report, edits it, approves it, opens Requirements, and reads history", async () => {
  vi.spyOn(api, "history").mockResolvedValue({ confirmed_intake_version: 3, approved_report_version: null, reports: [report] });
  const read = vi.spyOn(api, "read").mockResolvedValue(report);
  const edit = vi.spyOn(api, "edit").mockResolvedValue({
    ...report, version: 2, executive_summary: { ...evidence, text: "Revised summary" },
  });
  const review = vi.spyOn(api, "review").mockResolvedValueOnce({ ...report, version: 3, status: "IN_REVIEW" })
    .mockResolvedValueOnce({ ...report, version: 4, status: "APPROVED", reviewer: "reviewer" });
  const requirements = vi.fn();
  render(<IntelligencePage projectId={17} onOpenIntake={vi.fn()} onOpenRequirements={requirements} />);

  expect(screen.getByText("Loading project intelligence…")).toBeInTheDocument();
  expect(await screen.findByRole("heading", { name: "Business analysis" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Financial feasibility" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Campus access may delay testing." })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Enrollment API" })).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /^Edit report$/ }));
  fireEvent.change(screen.getByLabelText("Executive summary"), { target: { value: "Revised summary" } });
  fireEvent.click(screen.getByRole("button", { name: "Save report draft" }));
  await screen.findByText("Revised summary");
  expect(edit).toHaveBeenCalledWith(17, 1, expect.objectContaining({ executive_summary: "Revised summary" }));
  fireEvent.click(screen.getByRole("button", { name: "Submit for review" }));
  await screen.findByRole("button", { name: "Approve report" });
  fireEvent.change(screen.getByLabelText("Review notes"), { target: { value: "Checked by reviewer" } });
  fireEvent.click(screen.getByRole("button", { name: "Approve report" }));
  fireEvent.click(await screen.findByRole("button", { name: "Open Requirements" }));
  expect(requirements).toHaveBeenCalledOnce();
  expect(review).toHaveBeenLastCalledWith(17, 3, "approve", "Checked by reviewer");
  fireEvent.change(screen.getByLabelText("Version history"), { target: { value: "1" } });
  await waitFor(() => expect(read).toHaveBeenLastCalledWith(17, 1));
});

it("shows a review API error and preserves the note for retry", async () => {
  const submitted = { ...report, status: "IN_REVIEW" as const };
  vi.spyOn(api, "history").mockResolvedValue({ confirmed_intake_version: 3, approved_report_version: null, reports: [submitted] });
  vi.spyOn(api, "read").mockResolvedValue(submitted);
  const review = vi.spyOn(api, "review").mockRejectedValueOnce(new ApiError(403, "Permission denied"))
    .mockResolvedValueOnce({ ...report, version: 2, status: "REJECTED", review_note: "Check ownership" });
  render(<IntelligencePage projectId={17} onOpenIntake={vi.fn()} onOpenRequirements={vi.fn()} />);
  const reject = await screen.findByRole("button", { name: "Reject report" });
  expect(reject).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Review notes"), { target: { value: "Check ownership" } });
  fireEvent.click(reject);
  expect(within(await screen.findByRole("alert")).getAllByText(/Permission denied/i).length).toBeGreaterThan(0);
  expect(screen.getByLabelText("Review notes")).toHaveValue("Check ownership");
  fireEvent.click(reject);
  await screen.findByText("Review note · Check ownership");
  expect(review).toHaveBeenLastCalledWith(17, 1, "reject", "Check ownership");
});
