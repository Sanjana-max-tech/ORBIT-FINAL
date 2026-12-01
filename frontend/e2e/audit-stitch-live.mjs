import { chromium } from "playwright";
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const base = process.env.ORBIT_AUDIT_URL || "http://127.0.0.1:5179";
const root = "/orbit-dashboards/source-pack/stitch_orbit_autonomous_engineering_platform";
const edge = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
].find(existsSync);
if (!edge) throw new Error("Microsoft Edge is required for the live dashboard audit");
const projectsResponse = await fetch(`${base}/api/v1/projects/`);
if (!projectsResponse.ok) throw new Error(`Project list returned ${projectsResponse.status}`);
const projects = await projectsResponse.json();
const projectId = Number(process.env.ORBIT_AUDIT_PROJECT) || projects[0]?.id;
const screens = [
  "orbit_activity_audit_trail_cryptographic_ledger_event_stream",
  "orbit_ai_agents_autonomous_agent_control_center",
  "orbit_ai_execution_history_autonomous_agent_trace_replay_engine",
  "orbit_ai_provider_settings_model_mesh_cluster_orchestration",
  "orbit_ai_provider_settings_tactical_j.a.r.v.i.s._edition",
  "orbit_architecture_studio_container_architecture_studio",
  "orbit_architecture_studio_tactical_j.a.r.v.i.s._hud_edition",
  "orbit_background_jobs_durable_workflow_temporal_engine",
  "orbit_command_center_project_intelligence_graph",
  "orbit_command_center_tactical_j.a.r.v.i.s._hud_edition",
  "orbit_copilot_universal_architecture_intelligence_assistant",
  "orbit_deployment_preview_environment_runway_canary_pipeline",
  "orbit_domain_clarifications_intelligent_question_inbox",
  "orbit_engineering_studio_unified_cloud_ide",
  "orbit_executive_dashboard_enterprise_intelligence_suite",
  "orbit_governance_knowledge_evidence_regulatory_compliance_secgate_matrix",
  "orbit_implementation_planning_strategic_roadmap_critical_path_engine",
  "orbit_mcp_integrations_model_context_protocol_hub_tool_ledger",
  "orbit_model_evaluations_multi_model_benchmark_rubric_scoring",
  "orbit_observability_operations_enterprise_telemetry",
  "orbit_project_decisions_adr_register_consensus_ledger",
  "orbit_project_intake_ai_assisted_architecture_scoping_studio",
  "orbit_project_intelligence_report_executive_feasibility_risk_workspace",
  "orbit_project_portfolio_enterprise_fleet_overview",
  "orbit_requirements_engineering_acceptance_studio",
  "orbit_specification_workspace_formal_srs_review_studio",
  "orbit_testing_quality_deterministic_verification_engine",
];
const browser = await chromium.launch({ executablePath: edge, headless: true });
const page = await browser.newPage();
await page.route(/^https?:\/\/(?!127\.0\.0\.1|localhost)/, (route) => route.abort());
const report = [];
try {
  for (const slug of screens) {
    const errors = [];
    const onError = (error) => { if (error.message !== "tailwind is not defined") errors.push(error.message); };
    page.on("pageerror", onError);
    try {
      await page.goto(`${base}${root}/${slug}/code.html${projectId ? `?project=${projectId}` : ""}`, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForFunction(() => window.ORBIT_LIVE_DATA !== undefined, null, { timeout: 20000 });
      await page.locator("#orbit-live-sources").waitFor({ timeout: 20000 });
      const result = await page.evaluate(() => {
        const data = window.ORBIT_LIVE_DATA || {};
        const summary = Object.fromEntries(Object.entries(data).filter(([key]) => !["screen", "projectId", "dataErrors", "error"].includes(key)).map(([key, value]) => [key, Array.isArray(value) ? value.length : value === null ? "null" : typeof value]));
        return {
          projectId: data.projectId,
          sources: summary,
          dataErrors: data.dataErrors || [],
          connection: document.querySelector("[data-orbit-state]")?.dataset.orbitState || "missing",
          livePanelSources: document.querySelectorAll("#orbit-live-sources .orbit-live-source").length,
          bindingChecks: {
            agentCount: !data.screen.includes("ai_agents") || document.querySelector("main")?.innerText.includes(`Agents: ${(data.agents || []).filter((item) => ["queued", "running", "in_progress", "waiting_approval"].includes(String(item.status).toLowerCase())).length} Active`),
            agentLatency: !data.screen.includes("ai_agents") || document.querySelector("main")?.innerText.includes("Avg Latency: N/A"),
            graphDisclosure: !data.screen.includes("command_center") || Boolean(document.querySelector("[data-orbit-illustration-note]")),
          },
        };
      });
      report.push({ slug, ...result, pageErrors: errors });
      console.log(`${slug}: ${result.connection}; ${Object.keys(result.sources).length} sources; ${result.dataErrors.length} API errors; ${errors.length} page errors`);
    } catch (error) {
      report.push({ slug, fatal: error.message, pageErrors: errors });
      console.log(`${slug}: FATAL ${error.message.split("\n")[0]}`);
    } finally { page.off("pageerror", onError); }
  }
} finally { await browser.close(); }
const output = join(process.cwd(), "e2e", "artifacts", `stitch-live-audit-${projectId}.json`);
writeFileSync(output, JSON.stringify({ projectId, report }, null, 2));
console.log(`Audit saved: ${output}`);
const failures = report.filter((item) => item.fatal || item.pageErrors.length || item.dataErrors.length || item.livePanelSources !== Object.keys(item.sources || {}).length || Object.values(item.bindingChecks || {}).includes(false));
if (failures.length) {
  console.error(`${failures.length} dashboard(s) failed the live source audit`);
  process.exitCode = 1;
}
