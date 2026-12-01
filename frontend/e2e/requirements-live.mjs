import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import { requireIsolatedBackend } from "./isolated-backend.mjs";

const { ORBIT_E2E_EDITOR_URL: editorUrl, ORBIT_E2E_REVIEWER_URL: reviewerUrl } = process.env;
assert.ok(editorUrl && reviewerUrl, "Run this test with python e2e/run-requirements-live.py");
await requireIsolatedBackend(editorUrl, process.env.ORBIT_TEST_DATABASE);
await requireIsolatedBackend(reviewerUrl, process.env.ORBIT_TEST_DATABASE);

const edge = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
].find(existsSync);
const browser = await chromium.launch({ executablePath: edge, headless: true });
const projectName = "Browser leave portal";
const description = "Students can submit leave requests.";
const question = "Who can view a submitted leave request?";
const answer = "Only the student who submitted it and their department head.";
const criterion = "The system creates a leave record and displays its submission status.";

async function action(page, button, path, status, method = "POST", timeout = 30_000) {
  const [response] = await Promise.all([
    page.waitForResponse((response) =>
      response.request().method() === method && new URL(response.url()).pathname === `/api/v1${path}`, { timeout }),
    button.click(),
  ]);
  const data = await response.json();
  assert.equal(response.status(), status, `${method} ${path}: ${JSON.stringify(data)}`);
  return data;
}

async function read(page, path) {
  const response = await page.request.get(new URL(`/api/v1${path}`, page.url()).href);
  assert.equal(response.status(), 200, `GET ${path}: ${await response.text()}`);
  return response.json();
}

function stage(page, name) {
  return page.getByRole("button", { name, exact: true }).click();
}

async function approve(page, path, status) {
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  return action(page, page.getByRole("button", { name: "Confirm approval" }), path, status);
}

async function createProject(page, name, brief) {
  const form = page.locator("#app-create-project");
  if (!await form.isVisible()) await stage(page, "+ New Project");
  await form.getByLabel("Project name", { exact: true }).fill(name);
  await form.getByLabel("Project description").fill(brief);
  return action(page, form.getByRole("button", { name: "Create project", exact: true }), "/projects/", 201);
}

async function answerQuestion(page, card, id, answerText) {
  await card.getByRole("button", { name: "Answer", exact: true }).click();
  await card.getByLabel("Your answer").fill(answerText);
  await action(page, card.getByRole("button", { name: "Save answer" }), `/clarifications/${id}/answer`, 200);
}

async function ask(page, path, prompt) {
  const started = performance.now();
  await page.getByRole("textbox", { name: "Message ORBIT Copilot" }).fill(prompt);
  const reply = await action(page, page.getByRole("button", { name: "Send message" }), `${path}/chat`, 200, "POST", 130_000);
  await expect(page.getByRole("log", { name: "Conversation" }).getByText(reply.reply, { exact: true }).last()).toBeVisible();
  assert.deepEqual([reply.requirements, reply.answers], [[], []]);
  console.log(`Copilot (${Math.round(performance.now() - started)} ms): ${reply.reply}`);
  return reply.reply;
}

async function verifyCopilot(page, firstProject) {
  await stage(page, "Open ORBIT Copilot");
  const firstBase = `/projects/${firstProject.id}`;
  const firstReply = await ask(page, firstBase, "Who can view a submitted leave request? Use the recorded clarification answer.");
  assert.match(firstReply, /department head/i);

  await stage(page, "Close ORBIT Copilot");
  const second = await createProject(page, "Coral archive", "Archive coral survey records for the marine inventory team.");
  const secondBase = `/projects/${second.id}`;
  assert.notEqual(second.id, firstProject.id);
  await expect(page.getByRole("combobox", { name: "Select project" })).toHaveValue(String(second.id));
  await stage(page, "Clarifications");
  await stage(page, "+ Ask Question");
  const query = "Who can export coral survey records?";
  const form = page.getByRole("dialog", { name: "Record Clarification Question" });
  await form.getByRole("textbox").fill(query);
  const clarification = await action(page, form.getByRole("button", { name: "Add Clarification" }), `${secondBase}/clarifications`, 201);
  const card = page.getByRole("article").filter({ hasText: query });

  await stage(page, "Open ORBIT Copilot");
  const conversation = page.getByRole("log", { name: "Conversation" });
  await expect(conversation).not.toContainText(firstReply);
  const prompt = "Who can export coral survey records according to the saved clarification? If it has no answer, say PENDING.";
  const pending = await ask(page, secondBase, prompt);
  assert.match(pending, /\bpending\b|unanswered|no (?:saved |recorded )?answer/i);
  assert.doesNotMatch(pending, /department head/i);
  assert.equal((await read(page, `${secondBase}/clarifications`))[0].answer, null);

  await stage(page, "Close ORBIT Copilot");
  await answerQuestion(page, card, clarification.id, "Only the Cobalt Adviser can export coral survey records.");
  await stage(page, "Open ORBIT Copilot");
  await expect(conversation).toContainText(pending);
  const updated = await ask(page, secondBase, prompt);
  assert.match(updated, /Cobalt Adviser/i);
  assert.doesNotMatch(updated, /department head/i);

  const denied = await fetch(`${process.env.ORBIT_E2E_API_URL}/api/v1${secondBase}/chat`, {
    method: "POST",
    headers: { "x-orbit-api-key": process.env.ORBIT_E2E_OUTSIDER_KEY, "content-type": "application/json" },
    body: JSON.stringify({ message: prompt, history: [] }),
  });
  assert.equal(denied.status, 404);
  const traces = (await read(page, `${secondBase}/ai-executions`)).filter((item) => item.operation === "project_chat");
  assert.equal(traces.length, 2);
  assert.ok(traces.every((item) => item.provider === "ollama" && item.response_status === "success"));
  await stage(page, "Close ORBIT Copilot");
  await stage(page, "AI Execution History");
  await expect(page.getByRole("row").filter({ hasText: "project_chat" }).first()).toContainText(traces[0].model_name);
  console.log(`Live Copilot verified with ${traces[0].provider}/${traces[0].model_name}. Project isolation, fresh answers, session continuity, and access denial passed.`);
}

try {
  const page = await browser.newPage();
  await page.goto(editorUrl);
  const project = await createProject(page, projectName, description);
  const base = `/projects/${project.id}`;
  assert.ok(Number.isInteger(project.id) && project.id > 0);
  await expect(page).toHaveURL(new RegExp(`project=${project.id}(?:&|$)`));
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Select project" })).toHaveValue(String(project.id));
  await expect(page.getByRole("heading", { name: projectName, exact: true })).toBeVisible();
  assert.equal((await read(page, base)).name, projectName);
  console.log(`Project creation and reload passed (project ${project.id}).`);

  await stage(page, "Requirements");
  const generate = page.getByRole("button", { name: "Generate requirements" });
  await action(page, generate, `${base}/analyze`, 201);
  const requirementCard = page.getByRole("article").filter({ has: page.getByRole("heading", { name: /Submit leave requests/ }) });
  await expect(requirementCard).toHaveCount(1);
  const [requirement] = await read(page, `${base}/requirements`);
  assert.equal(requirement.requirement_kind, "FR");
  await action(page, generate, `${base}/analyze`, 201);
  assert.deepEqual((await read(page, `${base}/requirements`)).map((row) => row.id), [requirement.id]);
  console.log(`Requirements generation and deduplication passed (${requirement.requirement_code}).`);

  await stage(page, "Specification");
  const initial = await read(page, `${base}/specifications/latest`);
  await expect(page.getByRole("button", { name: "Submit for review" })).toHaveCount(1);
  const blocked = await action(page, page.getByRole("button", { name: "Submit for review" }),
    `${base}/specifications/${initial.specification_id}/submit`, 409);
  const blocker = blocked.detail.submission_blockers.find((message) => /open clarification/i.test(message));
  assert.ok(blocker, "The active clarification must block submission");
  await expect(page.getByRole("alert")).toContainText(blocker);
  console.log("Blocked submission displayed the server's open-clarification reason.");

  await stage(page, "Clarifications");
  const card = page.getByRole("article").filter({ hasText: question });
  await expect(card).toHaveCount(1);
  const [clarification] = await read(page, `${base}/clarifications`);
  assert.equal(clarification.question, question);
  await answerQuestion(page, card, clarification.id, answer);
  await page.getByLabel("Filter:").selectOption("open");
  await expect(card).toHaveCount(0);
  await page.reload();
  await expect(card).toContainText(answer);
  await expect(page.getByRole("option", { name: "Awaiting Answer (0)" })).toBeAttached();
  console.log("Clarification answer persisted and was removed from the open filter.");

  await stage(page, "Requirements");
  const drafted = await action(page, requirementCard.getByRole("button", { name: "Generate Missing Criteria" }),
    `${base}/requirements/${requirement.requirement_code}/acceptance-criteria/generate`, 200);
  assert.equal(drafted.requirement_id, requirement.id);
  assert.deepEqual(drafted.clarification_questions, []);
  assert.deepEqual((await read(page, `${base}/clarifications`)).map((row) => row.id), [clarification.id]);
  assert.deepEqual((await read(page, `/requirements/${requirement.id}`)).acceptance_criteria ?? [], []);
  await expect(requirementCard.getByLabel(/AI generated draft/)).toHaveValue(criterion);
  const saved = await action(page, requirementCard.getByRole("button", { name: "Accept generated criteria and save" }),
    `/requirements/${requirement.id}`, 200, "PATCH");
  await expect(requirementCard.getByText(criterion, { exact: true })).toBeVisible();
  await action(page, generate, `${base}/analyze`, 201);
  assert.deepEqual((await read(page, `${base}/requirements`)).map((row) => [row.id, row.acceptance_criteria]),
    [[requirement.id, saved.acceptance_criteria]]);
  console.log("Criteria were accepted for the correct requirement and survived reanalysis.");

  await stage(page, "Specification");
  const specification = await action(page, page.getByRole("button", { name: "Generate Specification" }),
    `${base}/specifications/generate`, 201);
  assert.equal(specification.readiness.status, "ready_for_review");
  assert.ok(specification.specification.clarification_answers.some((item) => item.answer === answer));
  assert.deepEqual(specification.specification.requirements[0].acceptance_criteria, saved.acceptance_criteria);
  const latest = page.getByRole("article").filter({ has: page.getByText(`Version ${specification.version}`, { exact: true }) });
  await expect(latest).toContainText("ready for review");
  await expect(latest.getByText(criterion, { exact: true })).toBeVisible();
  await expect(latest.getByText(answer, { exact: true })).toBeVisible();
  const route = `${base}/specifications/${specification.specification_id}`;
  const submitted = await action(page, latest.getByRole("button", { name: "Submit for review" }), `${route}/submit`, 200);
  assert.equal(submitted.status, "submitted_for_review");
  await approve(page, `${route}/approve`, 403);
  await expect(latest.getByRole("alert")).toContainText("Permission denied");
  assert.equal((await read(page, `${base}/specifications/latest`)).status, "submitted_for_review");

  const reviewer = await browser.newPage();
  await reviewer.goto(`${reviewerUrl}/?project=${project.id}&stage=Specification`);
  const approved = await approve(reviewer, `${route}/approve`, 200);
  assert.equal(approved.status, "approved");
  assert.ok(approved.approved_at);
  assert.equal(approved.workflow.reviewer, "frontend-e2e-reviewer");
  console.log(`Specification readiness, submission, and approval authorization passed (v${approved.version}).`);

  await page.reload();
  await expect(latest).toContainText(/Approved/);
  assert.equal((await read(page, `${base}/specifications/latest`)).specification_id, approved.specification_id);
  await stage(page, "Requirements");
  await expect(requirementCard.getByText(criterion, { exact: true })).toBeVisible();
  await stage(page, "Clarifications");
  await expect(card).toContainText(answer);
  console.log("Approved version, accepted criterion, and clarification answer survived browser reload.");
  if (process.env.ORBIT_E2E_LIVE_COPILOT === "1") await verifyCopilot(page, project);
} finally {
  await browser.close();
}
