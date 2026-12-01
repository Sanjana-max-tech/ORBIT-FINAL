import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync } from "node:fs";
import { after, before, test } from "node:test";
import { chromium } from "playwright";

const baseUrl = "http://127.0.0.1:4173";
const stitchRoot = "/orbit-dashboards/source-pack/stitch_orbit_autonomous_engineering_platform";
const commandCenter = "orbit_command_center_project_intelligence_graph";
const planning = "orbit_implementation_planning_strategic_roadmap_critical_path_engine";
const edgePaths = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
];
let vite;
let browser;

async function waitForServer() {
  const deadline = Date.now() + 20_000;
  while (Date.now() < deadline) {
    if (vite.exitCode !== null) throw new Error(`Vite exited with ${vite.exitCode}`);
    try {
      const response = await fetch(baseUrl);
      if (response.ok) return;
    } catch { /* The preview server is still starting. */ }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  throw new Error("Vite did not become ready in 20 seconds");
}

async function mockApi(page) {
  await page.route("**/api/v1/**", async route => {
    const { pathname } = new URL(route.request().url());
    let body;
    if (pathname === "/api/v1/health/") body = { status: "healthy", database: "connected" };
    else if (pathname === "/api/v1/projects/") body = [{ id: 77, name: "Fixture project", description: "Fixture", status: "active" }];
    else if (pathname.startsWith("/api/v1/projects/77/")) body = [];
    else body = { detail: "Unexpected test API request" };
    await route.fulfill({ status: body.detail ? 404 : 200, json: body });
  });
}

before(async () => {
  const edge = edgePaths.find(existsSync);
  if (!edge) throw new Error("Microsoft Edge is required for these browser tests");
  vite = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--configLoader", "runner", "--host", "127.0.0.1", "--port", "4173", "--strictPort",
    "--outDir", process.env.ORBIT_E2E_BUILD_DIR || "dist"], {
    cwd: process.cwd(), stdio: "ignore", windowsHide: true,
  });
  await waitForServer();
  browser = await chromium.launch({ executablePath: edge, headless: true });
});

after(async () => {
  await browser?.close();
  if (vite && vite.exitCode === null) {
    vite.kill();
    await Promise.race([once(vite, "exit"), new Promise(resolve => setTimeout(resolve, 3_000))]);
  }
});

test("default entry opens the single Stitch frontend and connects to the API", async () => {
  const page = await browser.newPage();
  const apiStatuses = [];
  const errors = [];
  await mockApi(page);
  page.on("response", response => {
    if (response.url().includes("/api/v1/")) apiStatuses.push(response.status());
  });
  page.on("pageerror", error => errors.push(error.message));

  await page.goto(baseUrl);
  await page.waitForURL(`**${stitchRoot}/${commandCenter}/code.html*`);
  await page.getByText(/Backend.*Connected/).waitFor();
  assert.ok(apiStatuses.length > 0);
  assert.ok(apiStatuses.every(status => status === 200));
  assert.deepEqual(errors, []);
  await page.close();
});

test("Stitch enhancements keep navigation, inspector, palette, and live table usable", async () => {
  const page = await browser.newPage();
  const errors = [];
  const requests = [];
  const chatMessages = [];
  let decisions = [
    { id: 9, description: "Alpha decision", decision_type: "architecture", approval_status: "approved", created_at: "2026-01-01" },
    { id: 2, description: "Beta decision", decision_type: "architecture", approval_status: "pending", created_at: "2026-02-01" },
  ];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/api/v1/**", async route => {
    const { pathname } = new URL(route.request().url());
    requests.push(pathname);
    let body = [];
    if (pathname === "/api/v1/health/") body = { status: "healthy", database: "connected" };
    if (pathname === "/api/v1/projects/") body = [{ id: 77, name: "Fixture project", status: "active" }];
    if (pathname === "/api/v1/projects/77/chat") {
      chatMessages.push(route.request().postDataJSON());
      body = { reply: "Project snapshot is ready.", requirements: [], answers: [] };
    }
    if (pathname === "/api/v1/projects/77/intelligence/decisions") body = decisions;
    await route.fulfill({ status: 200, json: body });
  });
  await page.goto(`${baseUrl}${stitchRoot}/${commandCenter}/code.html?project=77`);
  await page.locator(".orbit-ui-nav-group").first().waitFor();
  assert.equal(await page.locator(".orbit-ui-nav-group").count(), 5);
  await page.getByRole("button", { name: "Collapse or expand navigation" }).click();
  assert.equal(await page.locator("body.orbit-ui-collapsed").count(), 1);
  await page.keyboard.press("Control+k");
  await page.getByRole("dialog", { name: "ORBIT command palette" }).getByRole("searchbox").fill("? Copilot");
  await page.getByRole("button", { name: /Ask ORBIT Copilot/ }).click();
  await page.getByRole("heading", { name: "ORBIT Copilot" }).waitFor();
  await page.getByRole("textbox", { name: "Ask ORBIT Copilot" }).fill("Summarize this project");
  await page.locator(".orbit-ui-drawer").getByRole("button", { name: "Send", exact: true }).click();
  await page.getByText("Project snapshot is ready.").waitFor();
  assert.equal(chatMessages[0].message, "Summarize this project");
  await page.getByRole("button", { name: "Close inspector" }).click();
  await page.getByRole("button", { name: "Toggle telemetry inspector" }).click();
  await page.getByRole("heading", { name: "Live operations" }).waitFor();
  await page.getByText("CPU, memory, and event latency are not exposed by this API.").waitFor();
  assert.ok(requests.includes("/api/v1/projects/77/jobs"));
  const jobReads = requests.filter(path => path === "/api/v1/projects/77/jobs").length;
  const refreshedJobs = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/projects/77/jobs");
  await page.getByRole("button", { name: "Refresh now" }).click();
  await refreshedJobs;
  assert.ok(requests.filter(path => path === "/api/v1/projects/77/jobs").length > jobReads);
  await page.goto(`${baseUrl}${stitchRoot}/orbit_project_decisions_adr_register_consensus_ledger/code.html?project=77`);
  await page.locator("table[data-orbit-live-table] tbody tr").first().waitFor();
  assert.equal(await page.locator("table[data-orbit-live-table] tbody tr").count(), 2);
  await page.getByRole("searchbox", { name: "Search table rows" }).first().fill("Beta decision");
  assert.equal(await page.locator("table[data-orbit-live-table] tbody tr:visible").count(), 1);
  await page.getByRole("button", { name: "Quick Review" }).click();
  await page.getByRole("dialog").getByText(/Beta decision/).waitFor();
  decisions = [];
  await page.reload();
  await page.getByText("No decisions recorded yet").waitFor();
  assert.ok((await page.getByRole("link", { name: "Open specification" }).getAttribute("href")).includes("orbit_specification_workspace"));
  assert.deepEqual(errors.filter(error => error !== "tailwind is not defined"), []);
  await page.close();
});

test("live source strip distinguishes backend data from unsupported prototype actions", async () => {
  const page = await browser.newPage();
  const writes = [];
  await mockApi(page);
  page.on("request", request => { if (request.url().includes("/api/v1/") && request.method() !== "GET") writes.push(request.url()); });
  await page.goto(`${baseUrl}${stitchRoot}/orbit_activity_audit_trail_cryptographic_ledger_event_stream/code.html?project=77`);
  await page.getByRole("region", { name: "Live ORBIT backend data" }).getByRole("button", { name: /activity: 0 records/i }).waitFor();
  await page.getByRole("button", { name: /Verify Merkle Proofs/i }).click();
  await page.getByRole("alert").getByText(/design preview; no backend action was run/i).waitFor();
  assert.deepEqual(writes, []);
  await page.close();
});

test("legacy frontend query still resolves to Stitch, and unsupported stages stay in Stitch", async () => {
  const page = await browser.newPage();
  await mockApi(page);

  await page.goto(`${baseUrl}/?frontend=react`);
  await page.waitForURL(`**${stitchRoot}/${commandCenter}/code.html*`);
  assert.equal(new URL(page.url()).searchParams.has("frontend"), false);

  for (const stage of ["Workforce", "Resource Allocation"]) {
    await page.goto(`${baseUrl}/?stage=${encodeURIComponent(stage)}&project=77`);
    await page.waitForURL(`**${stitchRoot}/${planning}/code.html?project=77`);
  }
  await page.close();
});

test("Workforce navigation stays in the Stitch planning screen", async () => {
  const page = await browser.newPage();
  await mockApi(page);
  await page.goto(`${baseUrl}${stitchRoot}/${commandCenter}/code.html?project=77`);
  await page.locator('a[data-path="workforce"]').click();
  await page.waitForURL(`**${stitchRoot}/${planning}/code.html?project=77`);
  assert.equal(new URL(page.url()).searchParams.has("frontend"), false);
  await page.close();
});

test("MCP screen replaces demo servers with the backend empty state", async () => {
  const page = await browser.newPage();
  await mockApi(page);
  await page.goto(`${baseUrl}${stitchRoot}/orbit_mcp_integrations_model_context_protocol_hub_tool_ledger/code.html?project=77`);
  await page.waitForFunction(() => Array.isArray(window.ORBIT_LIVE_DATA?.mcpServers));
  await page.getByText("No MCP servers are registered for this project yet.").waitFor();
  assert.equal(await page.locator("main span").filter({ hasText: /^ast_parse_symbol$/ }).isHidden(), true);
  assert.equal(await page.getByText("mcp-server-milvus-vector", { exact: true }).isHidden(), true);
  assert.deepEqual(await page.evaluate(() => window.ORBIT_LIVE_DATA?.dataErrors), []);
  await page.close();
});

test("MCP screen renders registrations and updates enabled state through the API", async () => {
  const page = await browser.newPage();
  let server = { id: 41, project_id: 77, name: "Fixture MCP", transport: "streamable_http", endpoint: "https://mcp.example.test", arguments: [], enabled: true };
  const mutations = [];
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (pathname === "/api/v1/health/") return route.fulfill({ status: 200, json: { status: "healthy", database: "connected" } });
    if (pathname === "/api/v1/projects/") return route.fulfill({ status: 200, json: [{ id: 77, name: "Fixture project", description: "Fixture", status: "active" }] });
    if (pathname === "/api/v1/projects/77/mcp-servers" && request.method() === "GET") return route.fulfill({ status: 200, json: [server] });
    if (pathname === "/api/v1/projects/77/mcp-servers/41" && request.method() === "PATCH") {
      const payload = request.postDataJSON();
      mutations.push(payload);
      server = { ...server, enabled: payload.enabled };
      return route.fulfill({ status: 200, json: server });
    }
    if (pathname.startsWith("/api/v1/projects/77/")) return route.fulfill({ status: 200, json: [] });
    return route.fulfill({ status: 404, json: { detail: "Unexpected test API request" } });
  });

  await page.goto(`${baseUrl}${stitchRoot}/orbit_mcp_integrations_model_context_protocol_hub_tool_ledger/code.html?project=77`);
  await page.getByRole("heading", { name: "Fixture MCP" }).waitFor();
  await page.getByRole("button", { name: "Disable server" }).click();
  await page.getByRole("button", { name: "Enable server" }).waitFor();
  assert.deepEqual(mutations, [{ enabled: false }]);
  assert.equal(await page.getByText("mcp-server-git-ast", { exact: true }).isHidden(), true);
  await page.close();
});

test("saving a new intake creates one draft with a retry-safe submission ID", async () => {
  const page = await browser.newPage();
  const projects = [{ id: 77, name: "Fixture project", description: "Fixture", status: "active" }];
  const submissions = [];
  let savedIntake = null;
  await page.route("**/api/v1/**", async route => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (pathname === "/api/v1/health/") {
      return route.fulfill({ status: 200, json: { status: "healthy", database: "connected" } });
    }
    if (pathname === "/api/v1/projects/" && request.method() === "GET") {
      return route.fulfill({ status: 200, json: projects });
    }
    if (pathname === "/api/v1/projects/intakes" && request.method() === "POST") {
      const payload = request.postDataJSON();
      submissions.push(payload);
      if (!savedIntake) {
        savedIntake = {
          project_id: 88, version: 1, mode: "professional", state: "DRAFT",
          original_description: payload.description,
          fields: { name: [{ text: payload.name, origin: "user_explicit" }] },
          questions: [], missing_information: [], deferred_assumptions: [], readiness: "BLOCKED",
          reasons: [], complexity: "simple", complexity_factors: [], risks: [], advisory_issues: [],
          analysis_status: "pending", confirmed_version: null,
        };
        projects.push({ id: 88, name: payload.name, description: payload.description, status: "created" });
        return route.fulfill({ status: 503, json: { detail: "Simulated lost response after saving." } });
      }
      return route.fulfill({ status: 201, json: savedIntake });
    }
    if (pathname === "/api/v1/projects/88/intake" && request.method() === "GET" && savedIntake) {
      return route.fulfill({ status: 200, json: savedIntake });
    }
    if (pathname === "/api/v1/projects/88/questions") return route.fulfill({ status: 200, json: { questions: [] } });
    if (pathname === "/api/v1/projects/77/intake" || pathname === "/api/v1/projects/77/questions") {
      return route.fulfill({ status: 404, json: { detail: "No intake draft exists" } });
    }
    if (pathname.startsWith("/api/v1/projects/")) return route.fulfill({ status: 200, json: [] });
    return route.fulfill({ status: 404, json: { detail: "Unexpected test API request" } });
  });

  await page.goto(`${baseUrl}${stitchRoot}/orbit_project_intake_ai_assisted_architecture_scoping_studio/code.html?project=77`);
  const nameField = page.locator("main input:not([type=search])").first();
  const descriptionField = page.locator("main textarea").first();
  await page.waitForFunction(() => Boolean(window.ORBIT_LIVE_DATA?.screen));
  assert.equal(await nameField.inputValue(), "");
  assert.equal(await descriptionField.inputValue(), "");
  await page.getByRole("button", { name: /Analyze Intake Draft/i }).waitFor();
  await nameField.fill("Duplicate-safe sample");
  await descriptionField.fill("A short project brief used to verify that draft intake creation works.");
  const saveButton = page.getByRole("button", { name: /Save Resumable Draft/i });
  await saveButton.click();
  await page.getByText("Simulated lost response after saving.").waitFor();
  await saveButton.click();
  await page.waitForURL("**/orbit_project_intake_ai_assisted_architecture_scoping_studio/code.html?project=88");
  await page.waitForFunction(() => window.ORBIT_LIVE_DATA?.intake?.project_id === 88);
  assert.equal(submissions.length, 2);
  assert.equal(new Set(submissions.map(item => item.submission_id)).size, 1);
  assert.equal(projects.filter(project => project.id === 88).length, 1);
  assert.match(submissions[0].submission_id, /^[0-9a-f-]{36}$/i);
  assert.equal(submissions[0].name, "Duplicate-safe sample");
  assert.equal(submissions[0].description, "A short project brief used to verify that draft intake creation works.");
  await page.close();
});
