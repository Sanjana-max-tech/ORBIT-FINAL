import assert from "node:assert/strict";
import { chromium, request } from "playwright";
import { requireIsolatedBackend } from "./isolated-backend.mjs";

function argumentsFrom(argv) {
  const values = {};
  for (let index = 2; index < argv.length; index += 2) {
    values[argv[index].replace(/^--/, "")] = argv[index + 1];
  }
  return values;
}

const args = argumentsFrom(process.argv);
const frontend = args.frontend;
const backend = args.backend;
const editorKey = args["editor-key"];
const approverKey = args["approver-key"];
const expectedApprover = args["expected-approver"];
assert.ok(frontend && backend && editorKey && approverKey && expectedApprover, "runner arguments are required");

const edgeCandidates = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
];
const { existsSync } = await import("node:fs");
const edge = edgeCandidates.find(existsSync);
assert.ok(edge, "Microsoft Edge is required for the real browser lifecycle test");

let browser;
let adminApi;
const pageErrors = [];
const projectName = `Lifecycle ${new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)} ${Math.random().toString(16).slice(2, 8)}`;

async function editorCall(page, method, path, payload) {
  const result = await page.evaluate(async ({ method, path, payload }) => {
    const response = await fetch(path, {
      method,
      headers: { "content-type": "application/json" },
      ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
    });
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  }, { method, path: `/api/v1${path}`, payload });
  return result;
}

async function requireStatus(response, expected, action) {
  assert.equal(response.status, expected, `${action}: ${JSON.stringify(response.body)}`);
  return response.body;
}

async function main() {
  await requireIsolatedBackend(backend, process.env.ORBIT_TEST_DATABASE, editorKey);
  await requireIsolatedBackend(frontend, process.env.ORBIT_TEST_DATABASE);
  browser = await chromium.launch({ executablePath: edge, headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();
  page.on("pageerror", error => pageErrors.push(error.message));
  await page.goto(frontend, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Dashboard" }).waitFor();

  const intake = await requireStatus(await editorCall(page, "POST", "/projects/intakes", {
    submission_id: crypto.randomUUID(),
    mode: "quick",
    name: projectName,
    description: "Students need a task list where they can create tasks, set priorities and deadlines, and track completion.",
    details: {
      name: [projectName],
      project_type: ["Web application"],
      domain: ["Education"],
      business_problem: ["Students need one place to organize academic tasks and track completion."],
      objectives: ["Help students organize academic tasks and track completion."],
      users: ["Students"],
      stakeholders: ["Student users"],
      features: ["Students can create tasks, assign priorities, set deadlines, and track completion."],
      scope: ["Task creation, priority assignment, due dates, and completion tracking."],
      outcomes: ["Students can see which academic tasks remain incomplete."],
      processes: ["Students create a task, set its priority and due date, and mark it complete."],
    },
  }), 201, "create project from the real browser");
  const projectId = intake.project_id;
  assert.ok(projectId > 0);
  assert.equal(intake.state, "DRAFT");
  adminApi = await request.newContext({ baseURL: backend, extraHTTPHeaders: { "x-orbit-api-key": approverKey } });

  const reviewedIntake = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/intake/review`, {
    expected_version: intake.version,
  }), 200, "review intake");
  const confirmationResponse = await adminApi.post(`/api/v1/projects/${projectId}/intake/confirm`, {
    data: { expected_version: reviewedIntake.version },
  });
  const confirmedIntake = await requireStatus({
    status: confirmationResponse.status(), body: await confirmationResponse.json(),
  }, 200, "authorized intake confirmation");
  assert.equal(confirmedIntake.state, "CONFIRMED");

  const report = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/intelligence/reports/generate`, {
    expected_version: 0, ai_assistance: false,
  }), 201, "generate intelligence report");
  const inReview = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/intelligence/reports/submit`, {
    expected_version: report.version,
  }), 200, "submit intelligence report");
  const approvedReportResponse = await adminApi.post(`/api/v1/projects/${projectId}/intelligence/reports/approve`, {
    data: { expected_version: inReview.version },
  });
  const approvedReport = await requireStatus({ status: approvedReportResponse.status(), body: await approvedReportResponse.json() }, 200,
    "authorized report approval");
  assert.equal(approvedReport.status, "APPROVED");

  let analysis = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/analyze`, {}), 201,
    "generate requirements from approved evidence");
  let requirements = await requireStatus(await editorCall(page, "GET", `/projects/${projectId}/requirements`), 200,
    "review generated requirements");
  const requirement = requirements.find(item => item.requirement_kind === "FR" && item.priority !== "low");
  assert.ok(requirement, "an approved intake feature should produce a reviewable functional requirement");

  const clarification = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/clarifications`, {
    requirement_id: requirement.id,
    question: "Should the student's selected due date be shown on the task?",
    category: "acceptance_criteria",
  }), 201, "record clarification");
  const answered = await requireStatus(await editorCall(page, "POST", `/clarifications/${clarification.id}/answer`, {
    answer: "Yes. Show the due date selected by the student on the task.",
  }), 200, "answer clarification");
  assert.equal(answered.status, "answered");
  analysis = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/analyze`, {}), 201,
    "reanalyze after clarification");

  const criterionDraft = await requireStatus(await editorCall(page, "POST",
    `/projects/${projectId}/requirements/${encodeURIComponent(requirement.requirement_code)}/acceptance-criteria/generate`, {}), 200,
    "generate deterministic acceptance criteria");
  assert.equal(criterionDraft.criteria.length, 1);
  assert.match(criterionDraft.criteria[0].description, /task list/i);
  assert.match(criterionDraft.criteria[0].description, /due date/i);
  const engineering = await requireStatus(await editorCall(page, "GET", `/projects/${projectId}/requirements/engineering`), 200,
    "load current requirement review revision");
  const trace = engineering.traceability.find(item => item.code === requirement.requirement_code);
  assert.ok(trace?.revision, "requirements API should return its current revision token");
  const acceptedCriteria = await requireStatus(await editorCall(page, "PATCH", `/requirements/${requirement.id}`, {
    expected_revision: trace.revision,
    acceptance_criteria: criterionDraft.criteria.map(item => ({
      description: item.description,
      basis: item.basis,
    })),
  }), 200, "human review and save of acceptance criteria");
  assert.equal(acceptedCriteria.acceptance_criteria.length, 1);

  analysis = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/analyze`, {}), 201,
    "reanalyze after accepted criteria");
  let specification = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/specifications/generate`, {}), 201,
    "generate reviewable specification");
  assert.equal(specification.readiness.status, "ready_for_review",
    `specification readiness blockers: ${JSON.stringify(specification.readiness.rationale)}`);

  const lateClarification = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/clarifications`, {
    requirement_id: requirement.id,
    question: "Should completed tasks remain visible in the task list?",
    category: "scope",
  }), 201, "change source after specification generation");
  const staleSubmit = await editorCall(page, "POST",
    `/projects/${projectId}/specifications/${specification.specification_id}/submit`, { review_note: "Attempt stale submission" });
  assert.equal(staleSubmit.status, 409, "stale specification submission must be rejected");
  assert.match(JSON.stringify(staleSubmit.body), /changed|outdated/i);

  const lateAnswer = await requireStatus(await editorCall(page, "POST", `/clarifications/${lateClarification.id}/answer`, {
    answer: "Yes. Completed tasks remain visible and are marked complete.",
  }), 200, "resolve changed source clarification");
  assert.equal(lateAnswer.status, "answered");
  analysis = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/analyze`, {}), 201,
    "reanalyze after resolving stale source change");
  specification = await requireStatus(await editorCall(page, "POST", `/projects/${projectId}/specifications/generate`, {}), 201,
    "regenerate current specification");
  assert.equal(specification.readiness.status, "ready_for_review");
  const submitted = await requireStatus(await editorCall(page, "POST",
    `/projects/${projectId}/specifications/${specification.specification_id}/submit`, {
      review_note: "Reviewed in the isolated browser-to-MySQL lifecycle test.",
    }), 200, "submit current specification");
  assert.equal(submitted.status, "submitted_for_review");

  const unauthorizedApproval = await editorCall(page, "POST",
    `/projects/${projectId}/specifications/${specification.specification_id}/approve`, {
      review_note: "An editor must not approve this specification.",
    });
  assert.equal(unauthorizedApproval.status, 403, "editor approval must be denied by authorization policy");

  const approvalResponse = await adminApi.post(
    `/api/v1/projects/${projectId}/specifications/${specification.specification_id}/approve`,
    { data: { review_note: "Approved by the authorized lifecycle reviewer." } },
  );
  const approvedSpecification = await requireStatus({
    status: approvalResponse.status(), body: await approvalResponse.json(),
  }, 200, "authorized specification approval");
  assert.equal(approvedSpecification.status, "approved");
  assert.equal(approvedSpecification.workflow.reviewer, expectedApprover);

  await page.goto(`${frontend}/?project=${projectId}&stage=Specification`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Specification" }).waitFor();
  await page.getByText(projectName, { exact: false }).first().waitFor();
  await page.getByText(/approved/i).first().waitFor();
  const latestOnReload = await page.evaluate(async projectId => {
    const response = await fetch(`/api/v1/projects/${projectId}/specifications/latest`);
    return { status: response.status, body: await response.json() };
  }, projectId);
  assert.equal(latestOnReload.status, 200);
  assert.equal(latestOnReload.body.status, "approved", "real React reload must show the persisted approved version");
  assert.deepEqual(pageErrors, [], `browser runtime errors: ${pageErrors.join(" | ")}`);

  const result = {
    project_id: projectId,
    project_name: projectName,
    approved_report_version: approvedReport.version,
    analysis_version: analysis.analysis_version,
    requirement_code: requirement.requirement_code,
    reviewed_criteria: acceptedCriteria.acceptance_criteria.length,
    answered_clarifications: 2,
    stale_submission_status: staleSubmit.status,
    unauthorized_approval_status: unauthorizedApproval.status,
    approved_specification_id: specification.specification_id,
    final_status: latestOnReload.body.status,
    reload_status: latestOnReload.status,
  };
  await context.close();
  return result;
}

try {
  const result = await main();
  console.log(`LIFECYCLE_RESULT=${JSON.stringify(result)}`);
} finally {
  await adminApi?.dispose();
  await browser?.close();
}
