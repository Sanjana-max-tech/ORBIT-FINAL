import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { orbitApi, type ImplementationPlan, type WorkforceAssignment, type WorkforceRecommendation } from "../../api";
import { WorkforcePage } from "./WorkforcePage";

const task = {
  task_id: "TASK-001", task_record_id: 101, name: "Implement API", description: "Build the API",
  requirement_ids: [1], category: "backend", acceptance_criteria: [{ description: "API responds", basis: "Approved plan" }], dependencies: [],
  priority: "high", complexity: "medium", task_status: "planned", approval_status: "approved",
  required_skills: ["python"],
};
const plan: ImplementationPlan = {
  plan_id: "plan-current", revision: 3, analysis_id: 2, project_name: "Orbit fixture", status: "approved",
  execution_order: ["TASK-001"], tasks: [task], planning: undefined,
};
const person: WorkforceRecommendation = {
  employee_id: 8, employee_name: "Riya", role: "Backend engineer", score: 88,
  skill_score: 80, availability_score: 90, experience_score: 50, workload_score: 80,
  task_familiarity_score: 0, available_hours: 24, reason: "Matches recorded skills and has capacity.",
  eligible: true, eligibility_status: "eligible", required_skills: ["python"],
  matching_skills: ["python"], missing_skills: [], proficiency_gaps: [], validation_findings: [],
  dependency_readiness: { state: "ready", ready: true },
};
const proposal: WorkforceAssignment = {
  assignment_id: 44, task_id: 101, task_code: "TASK-001", task_title: "Implement API",
  employee_id: 8, employee_name: "Riya", status: "proposed", progress_percent: 0,
  start_date: "2026-11-23", end_date: "2026-11-27", estimated_hours: 16,
  dependency_readiness: { state: "ready", ready: true },
};

afterEach(() => vi.restoreAllMocks());

it("proposes an eligible allocation and approves it from the human review queue", async () => {
  vi.spyOn(orbitApi, "permissions").mockResolvedValue({ authenticated: true, authorization_enabled: true, actor_id: "manager", projects: { "71": ["editor", "approver"] } });
  vi.spyOn(orbitApi, "workforceEmployees").mockResolvedValue([]);
  vi.spyOn(orbitApi, "workforceAssignments").mockResolvedValue([]);
  vi.spyOn(orbitApi, "workforceAssignmentHistoryList").mockResolvedValue([]);
  vi.spyOn(orbitApi, "workforcePlans").mockResolvedValue([plan]);
  vi.spyOn(orbitApi, "allocationHandoff").mockResolvedValue({ required: true, plan });
  vi.spyOn(orbitApi, "workforceSummary").mockResolvedValue({
    total_employees: 0, active_employees: 0, available_employees: 0, assigned_tasks: 0, pending_assignments: 0,
    active_work: 0, blocked_tasks: 0, pending_reviews: 0, completed_tasks: 0, overdue_tasks: 0,
    unassigned_task_count: 1, overloaded_employees: 0, allocation_conflicts: 0, pending_proposals: 0, available_capacity_hours: 0,
    capacity_estimate_period: { start_date: "2026-11-20", end_date: "2026-11-27", weekdays_only: true },
    unassigned_tasks: [{ task_id: 101, task_code: "TASK-001", title: "Implement API", priority: "high" }], team_workload: [],
  });
  vi.spyOn(orbitApi, "workforceProposals").mockResolvedValueOnce([]).mockResolvedValueOnce([proposal]).mockResolvedValueOnce([]);
  vi.spyOn(orbitApi, "workforceStage7Handoff").mockResolvedValue({
    project_id: 71, plan_id: "plan-current", plan_version: 3, assignments: [],
    execution_started: false, autonomous_execution_enabled: false,
  });
  vi.spyOn(orbitApi, "workforceRecommendations").mockResolvedValue([person]);
  const propose = vi.spyOn(orbitApi, "proposeWorkforceAssignment").mockResolvedValue(proposal);
  const review = vi.spyOn(orbitApi, "reviewWorkforceProposal").mockResolvedValue({ ...proposal, status: "assigned" });

  render(<WorkforcePage projectId={71} />);
  fireEvent.click(await screen.findByRole("button", { name: "Task allocation" }));
  fireEvent.change(screen.getByLabelText("Approved-plan task"), { target: { value: "101" } });
  fireEvent.click(screen.getByRole("button", { name: "Get ranked recommendations" }));
  fireEvent.click(await screen.findByRole("button", { name: "Propose allocation for review" }));
  await waitFor(() => expect(propose).toHaveBeenCalledWith(71, 101, expect.objectContaining({ employee_id: 8 })));

  fireEvent.click(await screen.findByRole("button", { name: "Manager reviews" }));
  expect(await screen.findByText("Riya")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Approve" }));
  fireEvent.change(screen.getByLabelText("Allocation review note"), { target: { value: "Capacity and fit confirmed." } });
  fireEvent.click(screen.getByRole("button", { name: "Approve allocation" }));
  await waitFor(() => expect(review).toHaveBeenCalledWith(71, 44, "approve", "Capacity and fit confirmed.", undefined));
});
