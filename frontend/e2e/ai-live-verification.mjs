// Explicitly invoked against the disposable authenticated backend and Vite proxy.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { chromium } from "playwright";
import { requireIsolatedBackend } from "./isolated-backend.mjs";

const origin = "http://127.0.0.1:5179";
const projectId = Number(process.env.ORBIT_AI_LIVE_PROJECT_ID);
assert.ok(projectId > 0);
await requireIsolatedBackend(origin, process.env.ORBIT_TEST_DATABASE);
const edge = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
].find(existsSync);
assert.ok(edge, "Installed Edge browser is required");
const browser = await chromium.launch({ executablePath: edge, headless: true });
try {
  const page = await browser.newPage();
  page.on("request", request => {
    assert.equal(request.headers()["x-orbit-api-key"], undefined, "API identity must be injected by the server proxy");
  });
  await page.goto(`${origin}/?project=${projectId}&stage=Settings`);
  await page.getByLabel("AI mode", { exact: true }).waitFor();
  const verifiedModes = [];
  for (const mode of ["local", "gemini", "hybrid"]) {
    await page.getByLabel("AI mode", { exact: true }).selectOption(mode);
    const cloud = page.getByLabel("Enable cloud processing", { exact: true });
    await cloud.setChecked(mode !== "local");
    if (mode !== "local") {
      await page.getByRole("note").waitFor();
      assert.equal(await page.getByRole("button", { name: "Save AI settings" }).isDisabled(), true);
      await page.getByLabel("I authorize cloud processing of the necessary project data").check();
    }
    const saved = page.waitForResponse(response => response.url().endsWith("/api/v1/ai/settings") && response.request().method() === "PUT");
    await page.getByRole("button", { name: "Save AI settings" }).click();
    const response = await saved;
    assert.equal(response.status(), 200);
    const settings = await response.json();
    assert.equal(settings.mode, mode);
    assert.equal(settings.cloud_enabled, mode !== "local");
    assert.equal(settings.can_manage, true);
    assert.equal(JSON.stringify(settings).toLowerCase().includes("api_key"), false);
    await page.getByRole("status").filter({ hasText: "AI settings saved" }).waitFor();
    await page.getByRole("button", { name: "Refresh settings" }).waitFor({ state: "visible" });
    // Availability checks complete after the update, before the next change.
    await page.waitForFunction(() => ![...document.querySelectorAll("button")].find(button => button.textContent === "Refresh settings")?.disabled);
    verifiedModes.push(mode);
  }
  await page.getByText("Gemini — Available", { exact: false }).waitFor();
  await page.goto(`${origin}/?project=${projectId}&stage=AIExecutions`);
  await page.getByRole("heading", { name: "AI Execution History & LLM Telemetry" }).waitFor();
  await page.getByText("gemini_project_understanding", { exact: true }).first().waitFor();
  await page.getByText("Human review required", { exact: true }).first().waitFor();
  console.log(JSON.stringify({ status: "passed", modes: verifiedModes,
    authenticated_proxy: true, cloud_consent: true, live_execution_history: true,
    credentials_absent_from_settings: true }));
} finally {
  await browser.close();
}
