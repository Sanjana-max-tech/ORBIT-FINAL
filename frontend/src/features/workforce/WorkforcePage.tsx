import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  orbitApi,
  type GovernancePermissions,
  type ImplementationPlan,
  type WorkforceAssignment,
  type WorkforceEmployee,
  type WorkforceEvent,
  type WorkforceLeave,
  type WorkforceRecommendation,
  type WorkforceSummary,
} from "../../api";
import { Empty, ErrorDisplay, FormField, Loading, StatusBadge } from "../../components";
import { useApi } from "../../hooks/useApi";

type Props = { projectId: number };
type Tab = "overview" | "team" | "leave" | "allocation" | "my-work" | "reviews" | "history";
type LeaveDraft = { start_date: string; end_date: string; reason: string };

const TABS: Array<{ id: Tab; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "team", label: "Employees & team" },
  { id: "leave", label: "Leave" },
  { id: "allocation", label: "Task allocation" },
  { id: "my-work", label: "My work" },
  { id: "reviews", label: "Manager reviews" },
  { id: "history", label: "Assignment history" },
];

function localDateOffset(days: number) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function splitSkills(value: string) {
  return [...new Set(value.split(",").map((skill) => skill.trim()).filter(Boolean))];
}

function isOverdue(assignment: WorkforceAssignment) {
  return !["completed", "cancelled"].includes(assignment.status) && assignment.end_date < localDateOffset(0);
}

export function WorkforcePage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [permissions, setPermissions] = useState<GovernancePermissions | null>(null);
  const [employees, setEmployees] = useState<WorkforceEmployee[]>([]);
  const [directory, setDirectory] = useState<WorkforceEmployee[]>([]);
  const [assignments, setAssignments] = useState<WorkforceAssignment[]>([]);
  const [proposals, setProposals] = useState<WorkforceAssignment[]>([]);
  const [historyRows, setHistoryRows] = useState<WorkforceAssignment[]>([]);
  const [myAssignments, setMyAssignments] = useState<WorkforceAssignment[]>([]);
  const [myWorkError, setMyWorkError] = useState("");
  const [plans, setPlans] = useState<ImplementationPlan[]>([]);
  const [planningHandoff, setPlanningHandoff] = useState<Awaited<ReturnType<typeof orbitApi.allocationHandoff>> | null>(null);
  const [stage7Handoff, setStage7Handoff] = useState<Awaited<ReturnType<typeof orbitApi.workforceStage7Handoff>> | null>(null);
  const [summary, setSummary] = useState<WorkforceSummary | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [employeeSearch, setEmployeeSearch] = useState("");
  const [directorySearch, setDirectorySearch] = useState("");
  const [employeeDraft, setEmployeeDraft] = useState({ name: "", email: "", actorId: "", role: "", skills: "", proficiency: "{}", capacity: 40, experience: "" });
  const [employeeFormError, setEmployeeFormError] = useState("");
  const [editingEmployee, setEditingEmployee] = useState<number | null>(null);
  const [employeeProjects, setEmployeeProjects] = useState<{ employeeId: number; projectIds: number[] } | null>(null);
  const [employeeHistory, setEmployeeHistory] = useState<{ employeeId: number; rows: Array<{ assignment_id: number; project_id: number; task_code: string; task_title: string; status: string; progress_percent: number; start_date: string; end_date: string }> } | null>(null);
  const [leaveEmployeeId, setLeaveEmployeeId] = useState<number | "">("");
  const [leaveRows, setLeaveRows] = useState<WorkforceLeave[]>([]);
  const [leaveDraft, setLeaveDraft] = useState<LeaveDraft>({ start_date: localDateOffset(7), end_date: localDateOffset(8), reason: "" });
  const [editingLeaveId, setEditingLeaveId] = useState<number | null>(null);
  const [cancelLeave, setCancelLeave] = useState<{ leaveId: number; reason: string } | null>(null);
  const [taskId, setTaskId] = useState<number | "">("");
  const [startDate, setStartDate] = useState(localDateOffset(1));
  const [endDate, setEndDate] = useState(localDateOffset(8));
  const [hours, setHours] = useState(16);
  const [recommendations, setRecommendations] = useState<WorkforceRecommendation[]>([]);
  const [selectedEmployee, setSelectedEmployee] = useState<number | "">("");
  const [progress, setProgress] = useState<Record<number, { percent: number; note: string; actual_hours: number }>>({});
  const [blockerDraft, setBlockerDraft] = useState<{ assignmentId: number; action: "report" | "resolve"; text: string } | null>(null);
  const [reviewForm, setReviewForm] = useState<{ assignmentId: number; action: "approve" | "request-changes"; reason: string } | null>(null);
  const [cancelAssignment, setCancelAssignment] = useState<{ assignmentId: number; reason: string } | null>(null);
  const [reassignForm, setReassignForm] = useState<{
    assignment: WorkforceAssignment; candidates: WorkforceRecommendation[]; employeeId: number | ""; reason: string;
  } | null>(null);
  const [history, setHistory] = useState<{ assignmentId: number; events: WorkforceEvent[] } | null>(null);
  const [proposalReview, setProposalReview] = useState<{ assignmentId: number; action: "approve" | "reject"; reason: string; capacityReason: string } | null>(null);
  const loadRequestId = useRef(0);

  const projectRoles = permissions?.projects?.[String(projectId)] ?? permissions?.projects?.["*"] ?? [];
  const isLocalMode = permissions?.authorization_enabled === false;
  const hasRole = (...roles: string[]) => isLocalMode || roles.some((role) => projectRoles.includes(role));
  const canWrite = hasRole("editor", "approver", "admin");
  const canAssign = hasRole("approver", "admin");
  const canReview = hasRole("approver", "admin");
  const canManageProject = hasRole("admin");
  const canManageDirectory = isLocalMode || (permissions?.projects?.["*"] ?? []).includes("admin");

  const load = useCallback(async () => {
    const requestId = ++loadRequestId.current;
    const access = await run(() => orbitApi.permissions());
    if (!access || requestId !== loadRequestId.current) return;
    setPermissions(access);
    const roles = access.projects?.[String(projectId)] ?? access.projects?.["*"] ?? [];
    const local = access.authorization_enabled === false;
    const hasAdmin = local || roles.includes("admin");
    const [people, active, all, projectPlans, handoff, totals, directoryRows, pendingProposals] = await Promise.all([
      run(() => orbitApi.workforceEmployees(projectId)),
      run(() => orbitApi.workforceAssignments(projectId)),
      run(() => orbitApi.workforceAssignmentHistoryList(projectId)),
      run(() => orbitApi.workforcePlans(projectId)),
      run(() => orbitApi.allocationHandoff(projectId)),
      run(() => orbitApi.workforceSummary(projectId)),
      hasAdmin ? run(() => orbitApi.workforceDirectory()) : Promise.resolve(undefined),
      run(() => orbitApi.workforceProposals(projectId)),
    ]);
    let ownRows: WorkforceAssignment[] | undefined;
    let ownError = "";
    if (access.actor_id) {
      try {
        ownRows = await orbitApi.myWorkforceAssignments(projectId);
      } catch (cause) {
        ownError = cause instanceof ApiError && cause.status === 404
          ? "No workforce employee profile is linked to this ORBIT identity."
          : cause instanceof Error ? cause.message : "Could not load actor assignments.";
      }
    }
    if (requestId !== loadRequestId.current) return;
    if (people) setEmployees(people);
    if (active) setAssignments(active);
    if (all) setHistoryRows(all);
    if (projectPlans) setPlans(projectPlans);
    if (handoff) setPlanningHandoff(handoff);
    if (totals) setSummary(totals);
    if (directoryRows) setDirectory(directoryRows);
    if (pendingProposals) setProposals(pendingProposals);
    if (ownRows) setMyAssignments(ownRows);
    setMyWorkError(ownError);
  }, [projectId, run]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => () => { loadRequestId.current += 1; }, []);

  const approvedPlan = planningHandoff?.required
    ? planningHandoff.plan ?? undefined
    : plans.find((plan) => plan.status === "approved");
  const tasks = approvedPlan?.tasks ?? [];
  useEffect(() => {
    let active = true;
    if (!approvedPlan) { setStage7Handoff(null); return () => { active = false; }; }
    void orbitApi.workforceStage7Handoff(projectId).then((value) => { if (active) setStage7Handoff(value); }).catch(() => { if (active) setStage7Handoff(null); });
    return () => { active = false; };
  }, [projectId, approvedPlan?.plan_id]);
  const selectedTask = tasks.find((task) => task.task_record_id === taskId);
  const activeEmployeeIds = new Set(employees.map((employee) => employee.id));
  const filteredEmployees = useMemo(() => employees.filter((employee) =>
    `${employee.name} ${employee.role ?? ""} ${employee.skills.join(" ")}`.toLowerCase().includes(employeeSearch.toLowerCase())
  ), [employees, employeeSearch]);
  const availableDirectory = directory.filter((employee) =>
    !activeEmployeeIds.has(employee.id) && `${employee.name} ${employee.role ?? ""} ${employee.skills.join(" ")}`.toLowerCase().includes(directorySearch.toLowerCase())
  );

  const refreshDirectory = async () => {
    if (!canManageDirectory) return;
    const rows = await run(() => orbitApi.workforceDirectory());
    if (rows) setDirectory(rows);
  };

  const loadLeave = async (employeeId: number) => {
    const rows = await run(() => orbitApi.workforceLeave(projectId, employeeId));
    if (rows) setLeaveRows(rows);
  };

  const submitEmployee = async (event: FormEvent) => {
    event.preventDefault();
    if (!canManageDirectory) return;
    let proficiency: Record<string, number>;
    try {
      proficiency = JSON.parse(employeeDraft.proficiency || "{}");
      if (!proficiency || Array.isArray(proficiency) || typeof proficiency !== "object") throw new Error("Expected an object");
    } catch (cause) {
      setEmployeeFormError(cause instanceof Error ? `Invalid skill proficiency JSON: ${cause.message}` : "Invalid skill proficiency JSON.");
      return;
    }
    setEmployeeFormError("");
    const skills = splitSkills(employeeDraft.skills);
    const common = {
      name: employeeDraft.name.trim(),
      email: employeeDraft.email.trim() || undefined,
      actor_id: employeeDraft.actorId.trim() || undefined,
      role: employeeDraft.role.trim() || undefined,
      skills,
      skill_proficiency: proficiency,
      relevant_experience_years: employeeDraft.experience === "" ? null : Number(employeeDraft.experience),
      weekly_capacity: Number(employeeDraft.capacity),
      active: true,
    };
    if (editingEmployee !== null) {
      const profile = await run(() => orbitApi.updateDirectoryEmployee(editingEmployee, common));
      if (!profile) return;
      const updatedSkills = await run(() => orbitApi.updateDirectoryEmployeeSkills(editingEmployee, skills, proficiency));
      if (!updatedSkills) return;
      setEditingEmployee(null);
    } else {
      const created = await run(() => orbitApi.createDirectoryEmployee(common));
      if (!created) return;
      const member = await run(() => orbitApi.addWorkforceMember(projectId, created.id));
      if (!member) {
        await refreshDirectory();
        return;
      }
    }
    setEmployeeDraft({ name: "", email: "", actorId: "", role: "", skills: "", proficiency: "{}", capacity: 40, experience: "" });
    await load();
  };

  const editEmployee = (employee: WorkforceEmployee) => {
    setEditingEmployee(employee.id);
    setEmployeeDraft({
      name: employee.name, email: employee.email ?? "", actorId: employee.actor_id ?? "", role: employee.role ?? "",
      skills: employee.skills.join(", "), proficiency: JSON.stringify(employee.skill_proficiency ?? {}, null, 2),
      capacity: employee.weekly_capacity,
      experience: employee.relevant_experience_years === null || employee.relevant_experience_years === undefined ? "" : String(employee.relevant_experience_years),
    });
  };

  const toggleEmployee = async (employee: WorkforceEmployee) => {
    const result = await run(() => orbitApi.updateDirectoryEmployee(employee.id, { active: !employee.active }));
    if (result) await load();
  };

  const addMember = async (employeeId: number) => {
    const result = await run(() => orbitApi.addWorkforceMember(projectId, employeeId));
    if (result) {
      setDirectorySearch("");
      await load();
    }
  };

  const removeMember = async (employeeId: number) => {
    const result = await run(() => orbitApi.removeWorkforceMember(projectId, employeeId));
    if (result) await load();
  };

  const showEmployeeProjects = async (employeeId: number) => {
    const result = await run(() => orbitApi.workforceEmployeeProjects(employeeId));
    if (result) setEmployeeProjects({ employeeId, projectIds: result.map((item) => item.project_id) });
  };

  const showEmployeeHistory = async (employeeId: number) => {
    const result = await run(() => orbitApi.workforceEmployeeHistory(employeeId));
    if (result) setEmployeeHistory({ employeeId, rows: result });
  };

  const saveLeave = async (event: FormEvent) => {
    event.preventDefault();
    if (typeof leaveEmployeeId !== "number") return;
    const result = editingLeaveId === null
      ? await run(() => orbitApi.createWorkforceLeave(projectId, leaveEmployeeId, leaveDraft))
      : await run(() => orbitApi.updateWorkforceLeave(projectId, leaveEmployeeId, editingLeaveId, leaveDraft));
    if (result) {
      setLeaveDraft({ start_date: localDateOffset(7), end_date: localDateOffset(8), reason: "" });
      setEditingLeaveId(null);
      await loadLeave(leaveEmployeeId);
      await load();
    }
  };

  const cancelLeavePeriod = async (leaveId: number) => {
    if (typeof leaveEmployeeId !== "number" || !cancelLeave || cancelLeave.leaveId !== leaveId) return;
    const result = await run(() => orbitApi.cancelWorkforceLeave(projectId, leaveEmployeeId, leaveId, cancelLeave.reason));
    setCancelLeave(null);
    if (result) {
      await loadLeave(leaveEmployeeId);
      await load();
    }
  };

  const requestRecommendations = async (event: FormEvent) => {
    event.preventDefault();
    if (typeof taskId !== "number") return;
    const result = await run(() => orbitApi.workforceRecommendations(projectId, taskId, {
      start_date: startDate, end_date: endDate, estimated_hours: hours,
    }));
    if (result) {
      setRecommendations(result);
      setSelectedEmployee(result[0]?.employee_id ?? "");
    }
  };

  const assignTask = async () => {
    if (typeof taskId !== "number" || typeof selectedEmployee !== "number") return;
    const result = await run(() => orbitApi.assignWorkforceTask(projectId, taskId, {
      employee_id: selectedEmployee, start_date: startDate, end_date: endDate, estimated_hours: hours,
    }));
    if (result) {
      setRecommendations([]);
      setTaskId("");
      await load();
    }
  };

  const proposeTask = async () => {
    if (typeof taskId !== "number" || typeof selectedEmployee !== "number") return;
    const result = await run(() => orbitApi.proposeWorkforceAssignment(projectId, taskId, {
      employee_id: selectedEmployee, start_date: startDate, end_date: endDate, estimated_hours: hours,
    }));
    if (result) {
      setRecommendations([]);
      setTaskId("");
      await load();
    }
  };

  const reviewProposal = async () => {
    const form = proposalReview;
    if (!form || form.reason.trim().length < 3) return;
    const result = await run(() => orbitApi.reviewWorkforceProposal(
      projectId, form.assignmentId, form.action, form.reason.trim(),
      form.capacityReason.trim() || undefined,
    ));
    setProposalReview(null);
    if (result) await load();
  };

  const startWork = async (assignment: WorkforceAssignment) => {
    const result = await run(() => orbitApi.startWorkforceAssignment(projectId, assignment.assignment_id));
    if (result) await load();
  };

  const saveProgress = async (assignment: WorkforceAssignment) => {
    const value = progress[assignment.assignment_id] ?? { percent: assignment.progress_percent, note: "Progress update", actual_hours: assignment.actual_hours ?? 0 };
    const result = await run(() => orbitApi.updateWorkforceProgress(projectId, assignment.assignment_id, value.percent, value.note, value.actual_hours));
    if (result) {
      await load();
      if (permissions?.actor_id) await loadMyWork();
    }
  };

  const loadMyWork = async () => {
    setMyWorkError("");
    if (!permissions?.actor_id) {
      setMyAssignments([]);
      setMyWorkError("This session has no linked employee identity. Contact a workforce administrator to link the ORBIT actor to an employee profile.");
      return;
    }
    try {
      const rows = await orbitApi.myWorkforceAssignments(projectId);
      setMyAssignments(rows);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) {
        setMyWorkError("No workforce employee profile is linked to this ORBIT identity.");
      } else if (cause instanceof ApiError && cause.status === 403) {
        setMyWorkError("This identity cannot view its workforce assignments for the selected project.");
      } else {
        setMyWorkError(cause instanceof Error ? cause.message : "Could not load your assignments.");
      }
      setMyAssignments([]);
    }
  };

  const submitForReview = async (assignment: WorkforceAssignment) => {
    const result = await run(() => orbitApi.submitWorkforceAssignment(projectId, assignment.assignment_id));
    if (result) {
      await load();
      await loadMyWork();
    }
  };

  const submitBlocker = async () => {
    if (!blockerDraft || blockerDraft.text.trim().length < 10) return;
    const result = blockerDraft.action === "report"
      ? await run(() => orbitApi.reportWorkforceBlocker(projectId, blockerDraft.assignmentId, blockerDraft.text.trim()))
      : await run(() => orbitApi.resolveWorkforceBlocker(projectId, blockerDraft.assignmentId, blockerDraft.text.trim()));
    setBlockerDraft(null);
    if (result) {
      await load();
      await loadMyWork();
    }
  };

  const submitReview = async (assignmentId: number) => {
    if (!reviewForm || reviewForm.assignmentId !== assignmentId || reviewForm.reason.trim().length < 3) return;
    const result = await run(() => orbitApi.reviewWorkforceAssignment(projectId, assignmentId, reviewForm.action, reviewForm.reason.trim()));
    setReviewForm(null);
    if (result) await load();
  };

  const cancelTask = async (assignmentId: number) => {
    if (!cancelAssignment || cancelAssignment.assignmentId !== assignmentId || cancelAssignment.reason.trim().length < 3) return;
    const result = await run(() => orbitApi.cancelWorkforceAssignment(projectId, assignmentId, cancelAssignment.reason.trim()));
    setCancelAssignment(null);
    if (result) await load();
  };

  const beginReassign = async (assignment: WorkforceAssignment) => {
    const candidates = await run(() => orbitApi.workforceRecommendations(projectId, assignment.task_id, {
      start_date: assignment.start_date, end_date: assignment.end_date, estimated_hours: assignment.estimated_hours,
    }));
    if (candidates) {
      const eligible = candidates.filter((item) => item.eligible && item.employee_id !== assignment.employee_id);
      setReassignForm({ assignment, candidates: eligible, employeeId: eligible[0]?.employee_id ?? "", reason: "" });
    }
  };

  const reassignTask = async () => {
    const form = reassignForm;
    if (!form || typeof form.employeeId !== "number" || form.reason.trim().length < 10) return;
    const result = await run(() => orbitApi.reassignWorkforceAssignment(projectId, form.assignment.assignment_id, {
      employee_id: form.employeeId as number,
      start_date: form.assignment.start_date,
      end_date: form.assignment.end_date,
      estimated_hours: form.assignment.estimated_hours,
      reason: form.reason.trim(),
    }));
    setReassignForm(null);
    if (result) await load();
  };

  const showHistory = async (assignmentId: number) => {
    const events = await run(() => orbitApi.workforceHistory(projectId, assignmentId));
    if (events) setHistory({ assignmentId, events });
  };

  const navToTab = (next: Tab) => {
    setTab(next);
    if (next === "my-work") void loadMyWork();
    if (next === "leave" && leaveEmployeeId !== "") void loadLeave(leaveEmployeeId);
  };

  return (
    <div className="workforce-page">
      <header className="card workforce-header">
        <div>
          <h2 className="card__title">Workforce management</h2>
          <p className="card__subtitle">Project staffing, estimated capacity, assignment execution, and manager review.</p>
          <small className="text-muted">Capacity is a weekday-based estimate for the displayed seven-day window, not a calendar guarantee.</small>
        </div>
        <nav className="workforce-tabs" aria-label="Workforce screens">
          {TABS.map((item) => <button key={item.id} type="button" className={`btn btn--sm ${tab === item.id ? "btn--primary" : "btn--ghost"}`} aria-current={tab === item.id ? "page" : undefined} onClick={() => navToTab(item.id)}>{item.label}</button>)}
        </nav>
      </header>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      {tab === "overview" && <>
        <section className="workforce-summary" aria-label="Workforce metrics">
          {[
            ["Total employees", summary?.total_employees], ["Active employees", summary?.active_employees], ["Available employees", summary?.available_employees],
            ["Assigned tasks", summary?.assigned_tasks], ["Estimated available hours", summary?.available_capacity_hours],
            ["Overloaded employees", summary?.overloaded_employees], ["Allocation conflicts", summary?.allocation_conflicts], ["Pending allocation proposals", summary?.pending_proposals], ["Blocked assignments", summary?.blocked_tasks],
            ["Pending reviews", summary?.pending_reviews], ["Overdue tasks", summary?.overdue_tasks],
            ["Unassigned tasks", summary?.unassigned_task_count],
          ].map(([label, value]) => <article className="metric-card" key={String(label)}><span className="metric-card__label">{label}</span><strong className="metric-card__value">{value ?? "—"}</strong></article>)}
        </section>
        <section className="card">
          <h3 className="card__title">Team workload estimate</h3>
          <p className="card__subtitle">{summary?.capacity_estimate_period ? `${summary.capacity_estimate_period.start_date} to ${summary.capacity_estimate_period.end_date} · weekdays only` : "Waiting for capacity summary"}</p>
          {!summary ? <Loading label="Loading workload" /> : summary.team_workload.length === 0 ? <Empty>No active project employees to report.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Employee</th><th>Role</th><th>Resource status</th><th>Estimated capacity</th><th>Assigned hours</th><th>Remaining hours</th><th>Utilization</th></tr></thead><tbody>{summary.team_workload.map((item) => <tr key={item.employee_id}><td>{item.employee_name}</td><td>{item.role || "—"}</td><td><StatusBadge status={item.resource_status} /></td><td>{item.capacity_hours}h</td><td>{item.allocated_hours}h</td><td>{item.available_hours}h</td><td><progress max={100} value={Math.min(item.utilization_percent, 100)} aria-label={`${item.employee_name} utilization`} /> {item.utilization_percent}%</td></tr>)}</tbody></table></div>}
        </section>
        <section className="card">
          <h3 className="card__title">Task monitoring</h3>
          <div className="workforce-summary">
            <span>{summary?.pending_assignments ?? 0} pending assignment</span><span>{summary?.active_work ?? 0} active work</span>
            <span>{summary?.blocked_tasks ?? 0} blocked</span><span>{summary?.pending_reviews ?? 0} awaiting review</span>
            <span>{summary?.completed_tasks ?? 0} completed</span><span>{summary?.unassigned_task_count ?? 0} unassigned</span>
          </div>
          {(summary?.unassigned_tasks.length ?? 0) > 0 && <ul className="workforce-unassigned">{summary?.unassigned_tasks.map((task) => <li key={task.task_id}><strong>{task.task_code}</strong> {task.title} <StatusBadge status={task.priority} /></li>)}</ul>}
        </section>
        {stage7Handoff && <section className="card"><h3 className="card__title">Approved allocation handoff</h3><p>Plan {stage7Handoff.plan_id} · version {stage7Handoff.plan_version} · {stage7Handoff.assignments.length} approved assignments.</p><p className="text-muted">Execution readiness is available for future orchestration; autonomous execution is disabled.</p></section>}
        <ActiveAssignmentTable
          assignments={assignments} busy={busy} progress={progress} setProgress={setProgress}
          canReview={canReview} canWrite={canWrite} canAssign={canAssign} onStart={startWork}
          onSaveProgress={saveProgress} onSubmit={submitForReview} onBlocker={(item, action) => setBlockerDraft({ assignmentId: item.assignment_id, action, text: "" })}
          onReview={(item, action) => setReviewForm({ assignmentId: item.assignment_id, action, reason: "" })}
          onCancel={(item) => setCancelAssignment({ assignmentId: item.assignment_id, reason: "" })}
          onReassign={beginReassign} onHistory={(item) => void showHistory(item.assignment_id)}
          myAssignmentIds={new Set(myAssignments.map((item) => item.assignment_id))}
        />
      </>}

      {tab === "team" && <section className="card workforce-section">
        <div className="card__header card__header--split"><div><h3 className="card__title">Employees and project team</h3><p className="card__subtitle">Profiles are shared across projects. Membership changes affect only this project.</p></div><input className="form-input workforce-search" aria-label="Search employees" placeholder="Search name, role, or skill" value={employeeSearch} onChange={(event) => setEmployeeSearch(event.target.value)} /></div>
        {!canManageDirectory && <p className="action-notice" role="status">Employee directory edits and membership changes require a global administrator identity.</p>}
        {filteredEmployees.length === 0 ? <Empty>No matching project members.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Name</th><th>Role</th><th>Skills and proficiency</th><th>Experience</th><th>Capacity</th><th>Status</th><th>Actions</th></tr></thead><tbody>{filteredEmployees.map((employee) => <tr key={employee.id}>
          <td>{employee.name}<br /><small>{employee.email || "No email linked"}</small></td><td>{employee.role || "—"}</td><td>{employee.skills.map((skill) => `${skill} (${employee.skill_proficiency?.[skill] ?? "basic"})`).join(", ") || "—"}</td><td>{employee.relevant_experience_years ?? "Not recorded"}</td><td>{employee.weekly_capacity}h/week</td><td><StatusBadge status={employee.active ? "active" : "inactive"} /></td><td className="workforce-actions">
            {canManageDirectory && <><button className="btn btn--secondary btn--sm" onClick={() => editEmployee(employee)}>Edit profile</button><button className="btn btn--ghost btn--sm" onClick={() => void toggleEmployee(employee)} disabled={busy}>{employee.active ? "Deactivate" : "Activate"}</button></>}
            {canManageDirectory && <button className="btn btn--ghost btn--sm" onClick={() => void showEmployeeProjects(employee.id)}>Projects</button>}
            <button className="btn btn--ghost btn--sm" onClick={() => void showEmployeeHistory(employee.id)}>Assignments</button>
            {canManageProject && <button className="btn btn--danger btn--sm" onClick={() => void removeMember(employee.id)} disabled={busy}>Remove from project</button>}
          </td>
        </tr>)}</tbody></table></div>}

        {canManageDirectory && <>
          <h4>{editingEmployee === null ? "Add employee profile" : `Edit employee #${editingEmployee}`}</h4>
          <form className="workforce-form-grid" onSubmit={(event) => void submitEmployee(event)}>
            <FormField label="Name" htmlFor="wf-employee-name"><input id="wf-employee-name" className="form-input" value={employeeDraft.name} onChange={(e) => setEmployeeDraft({ ...employeeDraft, name: e.target.value })} required maxLength={120} /></FormField>
            <FormField label="Email" htmlFor="wf-employee-email"><input id="wf-employee-email" className="form-input" type="email" value={employeeDraft.email} onChange={(e) => setEmployeeDraft({ ...employeeDraft, email: e.target.value })} /></FormField>
            <FormField label="ORBIT actor ID" htmlFor="wf-employee-actor" hint="Must match the authenticated principal actor_id for the employee to access My Work."><input id="wf-employee-actor" className="form-input" value={employeeDraft.actorId} onChange={(e) => setEmployeeDraft({ ...employeeDraft, actorId: e.target.value })} maxLength={160} /></FormField>
            <FormField label="Role" htmlFor="wf-employee-role"><input id="wf-employee-role" className="form-input" value={employeeDraft.role} onChange={(e) => setEmployeeDraft({ ...employeeDraft, role: e.target.value })} /></FormField>
            <FormField label="Skills (comma separated)" htmlFor="wf-employee-skills"><input id="wf-employee-skills" className="form-input" value={employeeDraft.skills} onChange={(e) => setEmployeeDraft({ ...employeeDraft, skills: e.target.value })} placeholder="Python, MySQL" /></FormField>
            <FormField label="Skill proficiency JSON (1–5)" htmlFor="wf-employee-proficiency"><textarea id="wf-employee-proficiency" className="form-textarea" rows={2} value={employeeDraft.proficiency} onChange={(e) => setEmployeeDraft({ ...employeeDraft, proficiency: e.target.value })} /></FormField>
            <FormField label="Weekly capacity hours" htmlFor="wf-employee-capacity"><input id="wf-employee-capacity" className="form-input" type="number" min={0} max={80} value={employeeDraft.capacity} onChange={(e) => setEmployeeDraft({ ...employeeDraft, capacity: Number(e.target.value) })} required /></FormField>
            <FormField label="Relevant experience (years)" htmlFor="wf-employee-experience"><input id="wf-employee-experience" className="form-input" type="number" min={0} max={80} value={employeeDraft.experience} onChange={(e) => setEmployeeDraft({ ...employeeDraft, experience: e.target.value })} /></FormField>
            {employeeFormError && <p className="error-box__message" role="alert">{employeeFormError}</p>}
            <div className="workforce-actions"><button className="btn btn--primary" disabled={busy}>{busy ? "Saving…" : editingEmployee === null ? "Create profile and add to project" : "Save employee profile"}</button>{editingEmployee !== null && <button type="button" className="btn btn--ghost" onClick={() => { setEditingEmployee(null); setEmployeeDraft({ name: "", email: "", actorId: "", role: "", skills: "", proficiency: "{}", capacity: 40, experience: "" }); }}>Cancel edit</button>}</div>
          </form>
          <h4>Add an existing employee</h4>
          <input className="form-input workforce-search" aria-label="Search directory" placeholder="Search employee directory" value={directorySearch} onChange={(e) => setDirectorySearch(e.target.value)} />
          {availableDirectory.length === 0 ? <Empty>No available directory profiles. Search requires global administrator permission.</Empty> : <ul className="workforce-directory">{availableDirectory.map((employee) => <li key={employee.id}><span><strong>{employee.name}</strong> · {employee.role || "No role"} · {employee.skills.join(", ") || "No skills"}</span><button className="btn btn--secondary btn--sm" onClick={() => void addMember(employee.id)} disabled={busy || !employee.active}>Add to project</button></li>)}</ul>}
        </>}
        {employeeProjects && <p role="status">Employee #{employeeProjects.employeeId} belongs to projects: {employeeProjects.projectIds.join(", ") || "none"}.</p>}
        {employeeHistory && <div><h4>Employee assignment history</h4>{employeeHistory.rows.length === 0 ? <Empty>No assignments for this employee.</Empty> : <ul className="workforce-history">{employeeHistory.rows.map((row) => <li key={row.assignment_id}><StatusBadge status={row.status} /> {row.task_code} · {row.task_title} · project {row.project_id} · {row.start_date}–{row.end_date} · {row.progress_percent}%</li>)}</ul>}</div>}
      </section>}

      {tab === "leave" && <section className="card workforce-section">
        <h3 className="card__title">Leave and availability</h3>
        <p className="card__subtitle">Approved leave reduces estimated weekday capacity. Leave overlapping an active assignment is rejected by the API.</p>
        <FormField label="Project employee" htmlFor="wf-leave-employee"><select id="wf-leave-employee" className="form-select" value={leaveEmployeeId} onChange={(event) => { const id = event.target.value ? Number(event.target.value) : ""; setLeaveEmployeeId(id); setLeaveRows([]); if (typeof id === "number") void loadLeave(id); }}><option value="">Select an employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name}</option>)}</select></FormField>
        {canWrite && <form className="workforce-form-grid" onSubmit={(event) => void saveLeave(event)}>
          <FormField label="Start date" htmlFor="wf-leave-start"><input id="wf-leave-start" className="form-input" type="date" value={leaveDraft.start_date} onChange={(e) => setLeaveDraft({ ...leaveDraft, start_date: e.target.value })} required /></FormField>
          <FormField label="End date" htmlFor="wf-leave-end"><input id="wf-leave-end" className="form-input" type="date" value={leaveDraft.end_date} onChange={(e) => setLeaveDraft({ ...leaveDraft, end_date: e.target.value })} required /></FormField>
          <FormField label="Reason" htmlFor="wf-leave-reason"><input id="wf-leave-reason" className="form-input" value={leaveDraft.reason} onChange={(e) => setLeaveDraft({ ...leaveDraft, reason: e.target.value })} minLength={3} maxLength={500} required /></FormField>
          <div className="workforce-actions"><button className="btn btn--primary" disabled={busy || typeof leaveEmployeeId !== "number"}>{editingLeaveId === null ? "Add approved leave" : "Save leave changes"}</button>{editingLeaveId !== null && <button className="btn btn--ghost" type="button" onClick={() => { setEditingLeaveId(null); setLeaveDraft({ start_date: localDateOffset(7), end_date: localDateOffset(8), reason: "" }); }}>Cancel edit</button>}</div>
        </form>}
        {typeof leaveEmployeeId === "number" && (leaveRows.length === 0 ? <Empty>No leave periods for this project employee.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Dates</th><th>Status</th><th>Reason</th><th>Added by</th><th>Actions</th></tr></thead><tbody>{leaveRows.map((leave) => <tr key={leave.id}><td>{leave.start_date}–{leave.end_date}</td><td><StatusBadge status={leave.status} /></td><td>{leave.reason || "—"}</td><td>{leave.created_by || "—"}</td><td className="workforce-actions">{canWrite && leave.status === "approved" && <><button className="btn btn--secondary btn--sm" onClick={() => { setEditingLeaveId(leave.id); setLeaveDraft({ start_date: leave.start_date, end_date: leave.end_date, reason: leave.reason || "" }); }}>Edit</button><button className="btn btn--ghost btn--sm" onClick={() => setCancelLeave({ leaveId: leave.id, reason: "" })}>Cancel leave</button></>}{cancelLeave?.leaveId === leave.id && <div className="workforce-review"><input className="form-input" aria-label="Leave cancellation reason" value={cancelLeave.reason} onChange={(e) => setCancelLeave({ ...cancelLeave, reason: e.target.value })} placeholder="Cancellation reason" /><button className="btn btn--danger btn--sm" onClick={() => void cancelLeavePeriod(leave.id)} disabled={busy || cancelLeave.reason.trim().length < 3}>Confirm</button></div>}</td></tr>)}</tbody></table></div>)}
      </section>}

      {tab === "allocation" && <>
        <section className="card workforce-section">
          <h3 className="card__title">Recommend and assign work</h3>
          {!canAssign && <p className="text-muted">Assignment creation requires an approver or administrator role.</p>}
          {!approvedPlan ? <Empty>Approve an implementation plan before assigning work.</Empty> : tasks.length === 0 ? <Empty>The approved plan has no tasks.</Empty> : <form onSubmit={(event) => void requestRecommendations(event)} className="workforce-form-grid">
            <FormField label="Approved-plan task" htmlFor="wf-task"><select id="wf-task" className="form-select" value={taskId} onChange={(event) => { setTaskId(event.target.value ? Number(event.target.value) : ""); setRecommendations([]); }} required><option value="">Select a task</option>{tasks.filter((task) => task.task_record_id).map((task) => <option key={task.task_record_id} value={task.task_record_id}>{task.task_id} · {task.name}</option>)}</select></FormField>
            <FormField label="Start date" htmlFor="wf-start"><input id="wf-start" className="form-input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} required /></FormField>
            <FormField label="End date" htmlFor="wf-end"><input id="wf-end" className="form-input" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} required /></FormField>
            <FormField label="Estimated hours" htmlFor="wf-hours"><input id="wf-hours" className="form-input" type="number" min={1} max={1000} value={hours} onChange={(e) => setHours(Number(e.target.value))} required /></FormField>
            <button className="btn btn--secondary" disabled={busy || !taskId}>Get ranked recommendations</button>
          </form>}
          {recommendations.length > 0 && <div className="workforce-recommendations"><div className="table-responsive"><table className="data-table"><thead><tr><th>Employee</th><th>Eligibility</th><th>Skill match</th><th>Capacity estimate</th><th>Explanation</th></tr></thead><tbody>{recommendations.map((person) => <tr key={person.employee_id}><td>{person.employee_name}<br /><small>{person.role || "—"}</small></td><td><StatusBadge status={person.eligibility_status} /></td><td>Matched: {person.matching_skills.join(", ") || "none"}<br />Missing: {person.missing_skills.join(", ") || "none"}{person.proficiency_gaps.length > 0 && <><br />Proficiency review: {person.proficiency_gaps.join(", ")}</>}</td><td>{person.available_hours}h available · {hours}h requested</td><td>{person.reason}</td></tr>)}</tbody></table></div>
            {canWrite && recommendations.some((person) => person.eligibility_status !== "ineligible") && <><FormField label="Proposed resource" htmlFor="wf-candidate"><select id="wf-candidate" className="form-select" value={selectedEmployee} onChange={(event) => setSelectedEmployee(Number(event.target.value))}>{recommendations.filter((person) => person.eligibility_status !== "ineligible").map((person) => <option key={person.employee_id} value={person.employee_id}>{person.employee_name} · {person.eligibility_status} · {person.available_hours} estimated available hours</option>)}</select></FormField><button className="btn btn--primary" onClick={() => void proposeTask()} disabled={busy || selectedEmployee === ""}>Propose allocation for review</button>{canAssign && recommendations.some((person) => person.eligible) && <button className="btn btn--secondary" onClick={() => void assignTask()} disabled={busy || selectedEmployee === "" || !recommendations.find((person) => person.employee_id === selectedEmployee)?.eligible}>Assign directly as approver</button>}</>}
          </div>}
          {recommendations.length === 0 && taskId !== "" && <p className="text-muted">No eligible employee recommendation has been returned for this schedule.</p>}
          {selectedTask && <p className="text-muted">Planned effort range: {selectedTask.estimated_effort ? `${selectedTask.estimated_effort.minimum_hours}–${selectedTask.estimated_effort.maximum_hours}h` : "not estimated"} (planning range, not a calendar guarantee). Required skills: {selectedTask.required_skills?.join(", ") || "none recorded"}. Acceptance criteria: {selectedTask.acceptance_criteria.map((criterion) => criterion.description).join("; ") || "none recorded"}. Dependencies: {selectedTask.dependencies.length ? selectedTask.dependencies.join(", ") : "none"}. Assignments may be prepared while dependencies are pending; execution waits until they are complete.</p>}
        </section>
        <ActiveAssignmentTable
          assignments={assignments} busy={busy} progress={progress} setProgress={setProgress}
          canReview={canReview} canWrite={canWrite} canAssign={canAssign} onStart={startWork}
          onSaveProgress={saveProgress} onSubmit={submitForReview} onBlocker={(item, action) => setBlockerDraft({ assignmentId: item.assignment_id, action, text: "" })}
          onReview={(item, action) => setReviewForm({ assignmentId: item.assignment_id, action, reason: "" })}
          onCancel={(item) => setCancelAssignment({ assignmentId: item.assignment_id, reason: "" })}
          onReassign={beginReassign} onHistory={(item) => void showHistory(item.assignment_id)}
          myAssignmentIds={new Set(myAssignments.map((item) => item.assignment_id))}
        />
      </>}

      {tab === "my-work" && <section className="card workforce-section">
        <div className="card__header card__header--split"><div><h3 className="card__title">My assigned work</h3><p className="card__subtitle">Assignments are selected by the authenticated actor-to-employee link.</p></div><button className="btn btn--secondary" onClick={() => void loadMyWork()} disabled={busy}>Refresh</button></div>
        {myWorkError && <div className="error-box" role="alert"><p className="error-box__message">{myWorkError}</p></div>}
        {myAssignments.length === 0 ? <Empty>No active assignments are linked to this identity.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Task</th><th>Priority</th><th>Due</th><th>Status</th><th>Progress</th><th>Dependencies / feedback</th><th>Actions</th></tr></thead><tbody>{myAssignments.map((assignment) => {
          const value = progress[assignment.assignment_id] ?? { percent: assignment.progress_percent, note: assignment.progress_note || "Progress update", actual_hours: assignment.actual_hours ?? 0 };
          return <tr key={assignment.assignment_id}><td>{assignment.task_code}<br />{assignment.task_title}</td><td><StatusBadge status={assignment.priority || "medium"} /></td><td>{assignment.end_date}{isOverdue(assignment) && <strong className="workforce-overdue">Overdue</strong>}</td><td><StatusBadge status={assignment.status} /></td><td>{assignment.status === "in_progress" ? <div className="workforce-progress"><input aria-label={`Progress ${assignment.task_code}`} type="number" min={0} max={100} value={value.percent} onChange={(e) => setProgress((old) => ({ ...old, [assignment.assignment_id]: { ...value, percent: Number(e.target.value) } }))} /><input aria-label={`Progress note ${assignment.task_code}`} value={value.note} onChange={(e) => setProgress((old) => ({ ...old, [assignment.assignment_id]: { ...value, note: e.target.value } }))} /><input aria-label={`Actual hours ${assignment.task_code}`} type="number" min={0} value={value.actual_hours} onChange={(e) => setProgress((old) => ({ ...old, [assignment.assignment_id]: { ...value, actual_hours: Number(e.target.value) } }))} /><button className="btn btn--secondary btn--sm" onClick={() => void saveProgress(assignment)} disabled={busy}>Save</button></div> : `${assignment.progress_percent}% · ${assignment.actual_hours ?? 0}h actual`}</td><td>{assignment.dependency_readiness.ready ? "Ready" : assignment.dependency_readiness.state}{assignment.progress_note && <p>{assignment.progress_note}</p>}{assignment.blocker_description && <p className="workforce-overdue">{assignment.blocker_description}</p>}</td><td className="workforce-actions">{assignment.status === "assigned" && <button className="btn btn--secondary btn--sm" onClick={() => void startWork(assignment)} disabled={busy || !assignment.dependency_readiness.ready}>Start</button>}{assignment.status === "changes_requested" && <button className="btn btn--secondary btn--sm" onClick={() => void startWork(assignment)} disabled={busy || !assignment.dependency_readiness.ready}>Resume changes</button>}{assignment.status === "in_progress" && <><button className="btn btn--ghost btn--sm" onClick={() => setBlockerDraft({ assignmentId: assignment.assignment_id, action: "report", text: "" })}>Report blocker</button>{assignment.progress_percent === 100 && <button className="btn btn--primary btn--sm" onClick={() => void submitForReview(assignment)} disabled={busy}>Submit for review</button>}</>}{assignment.status === "blocked" && <button className="btn btn--secondary btn--sm" onClick={() => setBlockerDraft({ assignmentId: assignment.assignment_id, action: "resolve", text: "" })}>Resolve blocker</button>}<button className="btn btn--ghost btn--sm" onClick={() => void showHistory(assignment.assignment_id)}>History</button></td></tr>;
        })}</tbody></table></div>}
      </section>}

      {tab === "reviews" && <section className="card workforce-section">
        <h3 className="card__title">Manager review queue</h3>
        {!canReview && <p className="text-muted">Review, cancellation, and reassignment actions require an approver or administrator role.</p>}
        <h4>Allocation proposals</h4>
        {proposals.length === 0 ? <Empty>No allocation proposals are awaiting review.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Task</th><th>Proposed resource</th><th>Schedule and effort</th><th>Dependency readiness</th><th>Review</th></tr></thead><tbody>{proposals.map((proposal) => <tr key={proposal.assignment_id}><td>{proposal.task_code} · {proposal.task_title}</td><td>{proposal.employee_name}</td><td>{proposal.start_date}–{proposal.end_date} · {proposal.estimated_hours}h</td><td>{proposal.dependency_readiness.state}</td><td>{canReview && (proposalReview?.assignmentId === proposal.assignment_id ? <div className="workforce-review"><input className="form-input" aria-label="Allocation review note" value={proposalReview.reason} onChange={(event) => setProposalReview({ ...proposalReview, reason: event.target.value })} placeholder="Required review note" /><input className="form-input" aria-label="Capacity exception justification" value={proposalReview.capacityReason} onChange={(event) => setProposalReview({ ...proposalReview, capacityReason: event.target.value })} placeholder="Required only when capacity is exceeded" /><button className="btn btn--success btn--sm" onClick={() => void reviewProposal()} disabled={busy || proposalReview.reason.trim().length < 3}>{proposalReview.action === "approve" ? "Approve allocation" : "Reject proposal"}</button><button className="btn btn--ghost btn--sm" onClick={() => setProposalReview(null)}>Cancel</button></div> : <><button className="btn btn--success btn--sm" onClick={() => setProposalReview({ assignmentId: proposal.assignment_id, action: "approve", reason: "", capacityReason: "" })}>Approve</button><button className="btn btn--secondary btn--sm" onClick={() => setProposalReview({ assignmentId: proposal.assignment_id, action: "reject", reason: "", capacityReason: "" })}>Reject</button><button className="btn btn--ghost btn--sm" onClick={() => void showHistory(proposal.assignment_id)}>History</button></>)}</td></tr>)}</tbody></table></div>}
        {assignments.filter((item) => item.status === "in_review").length === 0 ? <Empty>No assignments are awaiting review.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Task</th><th>Assignee</th><th>Submitted progress</th><th>Actions</th></tr></thead><tbody>{assignments.filter((item) => item.status === "in_review").map((assignment) => <tr key={assignment.assignment_id}><td>{assignment.task_code} · {assignment.task_title}</td><td>{assignment.employee_name}</td><td>{assignment.progress_percent}%<br />{assignment.progress_note}</td><td className="workforce-actions">{canReview && (reviewForm?.assignmentId === assignment.assignment_id ? <><input className="form-input" aria-label="Manager review note" value={reviewForm.reason} onChange={(e) => setReviewForm({ ...reviewForm, reason: e.target.value })} placeholder="Review note" /><button className="btn btn--success btn--sm" onClick={() => void submitReview(assignment.assignment_id)} disabled={busy || reviewForm.reason.trim().length < 3}>{reviewForm.action === "approve" ? "Approve completion" : "Request changes"}</button><button className="btn btn--ghost btn--sm" onClick={() => setReviewForm(null)}>Cancel</button></> : <><button className="btn btn--success btn--sm" onClick={() => setReviewForm({ assignmentId: assignment.assignment_id, action: "approve", reason: "" })}>Approve</button><button className="btn btn--secondary btn--sm" onClick={() => setReviewForm({ assignmentId: assignment.assignment_id, action: "request-changes", reason: "" })}>Request changes</button><button className="btn btn--ghost btn--sm" onClick={() => void showHistory(assignment.assignment_id)}>History</button></>)}</td></tr>)}</tbody></table></div>}
      </section>}

      {tab === "history" && <section className="card workforce-section">
        <h3 className="card__title">Assignment history</h3>
        {historyRows.length === 0 ? <Empty>No workforce assignments have been recorded.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Task</th><th>Employee</th><th>Status</th><th>Schedule</th><th>Progress</th><th>History</th></tr></thead><tbody>{historyRows.map((assignment) => <tr key={assignment.assignment_id}><td>{assignment.task_code} · {assignment.task_title}</td><td>{assignment.employee_name}</td><td><StatusBadge status={assignment.status} /></td><td>{assignment.start_date}–{assignment.end_date}</td><td>{assignment.progress_percent}%</td><td><button className="btn btn--secondary btn--sm" onClick={() => void showHistory(assignment.assignment_id)}>View events</button></td></tr>)}</tbody></table></div>}
      </section>}

      {blockerDraft && <InlineNoteForm title={blockerDraft.action === "report" ? "Report a blocker" : "Resolve blocker"} label={blockerDraft.action === "report" ? "Describe the blocker" : "Resolution note"} value={blockerDraft.text} onChange={(text) => setBlockerDraft({ ...blockerDraft, text })} minLength={10} busy={busy} submitLabel={blockerDraft.action === "report" ? "Report blocker" : "Resolve blocker"} onCancel={() => setBlockerDraft(null)} onSubmit={() => void submitBlocker()} />}
      {cancelAssignment && <InlineNoteForm title="Cancel assignment" label="Cancellation reason" value={cancelAssignment.reason} onChange={(reason) => setCancelAssignment({ ...cancelAssignment, reason })} minLength={3} busy={busy} submitLabel="Confirm cancellation" onCancel={() => setCancelAssignment(null)} onSubmit={() => void cancelTask(cancelAssignment.assignmentId)} />}
      {reassignForm && <section className="card workforce-dialog" role="dialog" aria-labelledby="wf-reassign-title"><h3 id="wf-reassign-title">Reassign {reassignForm.assignment.task_code}</h3>{reassignForm.candidates.length === 0 ? <Empty>No eligible replacement employee is available for this schedule.</Empty> : <><FormField label="Recommended replacement" htmlFor="wf-reassign-person"><select id="wf-reassign-person" className="form-select" value={reassignForm.employeeId} onChange={(e) => setReassignForm({ ...reassignForm, employeeId: Number(e.target.value) })}>{reassignForm.candidates.map((candidate) => <option key={candidate.employee_id} value={candidate.employee_id}>{candidate.employee_name} ? {candidate.available_hours} estimated available hours</option>)}</select></FormField><p>{reassignForm.candidates.find((candidate) => candidate.employee_id === reassignForm.employeeId)?.reason}</p><FormField label="Reassignment reason" htmlFor="wf-reassign-reason"><textarea id="wf-reassign-reason" className="form-textarea" minLength={10} value={reassignForm.reason} onChange={(e) => setReassignForm({ ...reassignForm, reason: e.target.value })} required /></FormField></>}<div className="confirm-dialog__actions"><button className="btn btn--ghost" onClick={() => setReassignForm(null)}>Close</button>{reassignForm.candidates.length > 0 && <button className="btn btn--primary" onClick={() => void reassignTask()} disabled={busy || reassignForm.reason.trim().length < 10}>Manager approve reassignment</button>}</div></section>}
      {reviewForm && tab !== "reviews" && <InlineNoteForm title={reviewForm.action === "approve" ? "Approve completion" : "Request changes"} label="Reviewer note" value={reviewForm.reason} onChange={(reason) => setReviewForm({ ...reviewForm, reason })} minLength={3} busy={busy} submitLabel={reviewForm.action === "approve" ? "Approve completion" : "Request changes"} onCancel={() => setReviewForm(null)} onSubmit={() => void submitReview(reviewForm.assignmentId)} />}
      {history && <section className="card"><div className="card__header card__header--split"><h3 className="card__title">Assignment events · #{history.assignmentId}</h3><button className="btn btn--ghost btn--sm" onClick={() => setHistory(null)}>Close history</button></div>{history.events.length === 0 ? <Empty>No lifecycle events are recorded.</Empty> : <ol className="workforce-history">{history.events.map((event, index) => <li key={`${event.id ?? index}-${event.event_type}`}><StatusBadge status={event.event_type} /> <time>{new Date(event.created_at).toLocaleString()}</time><span>Actor: {event.actor_id || "system / unlinked"}</span>{event.from_status && <small>{event.from_status} → {event.to_status}</small>}{event.reason && <p>{event.reason}</p>}{event.note && <p>{event.note}</p>}{event.progress_percent !== null && event.progress_percent !== undefined && <small>{event.progress_percent}%</small>}</li>)}</ol>}</section>}
    </div>
  );
}

function InlineNoteForm({
  title, label, value, onChange, minLength, busy, submitLabel, onCancel, onSubmit,
}: {
  title: string; label: string; value: string; onChange: (value: string) => void;
  minLength: number; busy: boolean; submitLabel: string; onCancel: () => void; onSubmit: () => void;
}) {
  return <section className="card workforce-dialog" role="dialog" aria-labelledby="wf-note-title"><h3 id="wf-note-title">{title}</h3><FormField label={label} htmlFor="wf-action-note"><textarea id="wf-action-note" className="form-textarea" value={value} onChange={(event) => onChange(event.target.value)} minLength={minLength} required /></FormField><div className="confirm-dialog__actions"><button className="btn btn--ghost" onClick={onCancel}>Cancel</button><button className="btn btn--primary" onClick={onSubmit} disabled={busy || value.trim().length < minLength}>{submitLabel}</button></div></section>;
}

function ActiveAssignmentTable({
  assignments, busy, progress, setProgress, canReview, canWrite, canAssign, onStart, onSaveProgress,
  onSubmit, onBlocker, onReview, onCancel, onReassign, onHistory, myAssignmentIds,
}: {
  assignments: WorkforceAssignment[]; busy: boolean; progress: Record<number, { percent: number; note: string; actual_hours: number }>;
  setProgress: React.Dispatch<React.SetStateAction<Record<number, { percent: number; note: string; actual_hours: number }>>>;
  canReview: boolean; canWrite: boolean; canAssign: boolean;
  onStart: (assignment: WorkforceAssignment) => void; onSaveProgress: (assignment: WorkforceAssignment) => void;
  onSubmit: (assignment: WorkforceAssignment) => void;
  onBlocker: (assignment: WorkforceAssignment, action: "report" | "resolve") => void;
  onReview: (assignment: WorkforceAssignment, action: "approve" | "request-changes") => void;
  onCancel: (assignment: WorkforceAssignment) => void; onReassign: (assignment: WorkforceAssignment) => void;
  onHistory: (assignment: WorkforceAssignment) => void; myAssignmentIds: Set<number>;
}) {
  return <section className="card workforce-section"><h3 className="card__title">Active assignments</h3>{assignments.length === 0 ? <Empty>No active assignments.</Empty> : <div className="table-responsive"><table className="data-table"><thead><tr><th>Task</th><th>Employee</th><th>Status / due date</th><th>Dependencies</th><th>Progress</th><th>Actions</th></tr></thead><tbody>{assignments.map((assignment) => {
    const value = progress[assignment.assignment_id] ?? { percent: assignment.progress_percent, note: assignment.progress_note || "Progress update", actual_hours: assignment.actual_hours ?? 0 };
    const isOwner = myAssignmentIds.has(assignment.assignment_id);
    return <tr key={assignment.assignment_id}><td><strong>{assignment.task_code}</strong><br />{assignment.task_title}<br /><StatusBadge status={assignment.priority || "medium"} /></td><td>{assignment.employee_name}</td><td><StatusBadge status={assignment.status} /><br />Due {assignment.end_date}{isOverdue(assignment) && <strong className="workforce-overdue">Overdue</strong>}</td><td>{assignment.dependency_readiness.ready ? "Ready" : assignment.dependency_readiness.state}</td><td>{assignment.status === "in_progress" && (isOwner || canReview) ? <div className="workforce-progress"><input aria-label={`Progress ${assignment.task_code}`} type="number" min={0} max={100} value={value.percent} onChange={(event) => setProgress((old) => ({ ...old, [assignment.assignment_id]: { ...value, percent: Number(event.target.value) } }))} /><input aria-label={`Progress note ${assignment.task_code}`} value={value.note} onChange={(event) => setProgress((old) => ({ ...old, [assignment.assignment_id]: { ...value, note: event.target.value } }))} /><button className="btn btn--secondary btn--sm" onClick={() => onSaveProgress(assignment)} disabled={busy}>Save</button></div> : `${assignment.progress_percent}%`}{assignment.blocker_description && <p className="workforce-overdue">{assignment.blocker_description}</p>}</td><td className="workforce-actions">{(isOwner || canReview) && assignment.status === "assigned" && <button className="btn btn--secondary btn--sm" onClick={() => onStart(assignment)} disabled={busy || !assignment.dependency_readiness.ready}>Start</button>}{(isOwner || canReview) && assignment.status === "changes_requested" && <button className="btn btn--secondary btn--sm" onClick={() => onStart(assignment)} disabled={busy || !assignment.dependency_readiness.ready}>Resume</button>}{(isOwner || canReview) && assignment.status === "in_progress" && <><button className="btn btn--ghost btn--sm" onClick={() => onBlocker(assignment, "report")}>Blocker</button>{assignment.progress_percent === 100 && <button className="btn btn--primary btn--sm" onClick={() => onSubmit(assignment)} disabled={busy}>Submit</button>}</>}{(isOwner || canReview) && assignment.status === "blocked" && <button className="btn btn--secondary btn--sm" onClick={() => onBlocker(assignment, "resolve")}>Resolve blocker</button>}{canReview && assignment.status === "in_review" && <><button className="btn btn--success btn--sm" onClick={() => onReview(assignment, "approve")}>Approve</button><button className="btn btn--secondary btn--sm" onClick={() => onReview(assignment, "request-changes")}>Changes</button></>}{canAssign && !["completed", "cancelled", "in_review"].includes(assignment.status) && <><button className="btn btn--ghost btn--sm" onClick={() => onReassign(assignment)} disabled={busy}>Reassign</button><button className="btn btn--danger btn--sm" onClick={() => onCancel(assignment)}>Cancel assignment</button></>}{canWrite && <button className="btn btn--ghost btn--sm" onClick={() => onHistory(assignment)}>History</button>}</td></tr>;
  })}</tbody></table></div>}</section>;
}
