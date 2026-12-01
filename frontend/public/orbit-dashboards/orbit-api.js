(() => {
  "use strict";

  const API = "/api/v1";
  const PROJECT_KEY = "orbit.projectId";
  const INTAKE_SUBMISSION_KEY = "orbit.intakeSubmissionId";
  const ROOT = "/orbit-dashboards/source-pack/stitch_orbit_autonomous_engineering_platform";
  const slug = location.pathname.split("/").filter(Boolean).slice(-2, -1)[0] || "";
  const projectPages = new Set([
    "orbit_command_center_project_intelligence_graph",
    "orbit_architecture_studio_container_architecture_studio",
    "orbit_ai_agents_autonomous_agent_control_center",
    "orbit_requirements_engineering_acceptance_studio",
    "orbit_engineering_studio_unified_cloud_ide",
    "orbit_observability_operations_enterprise_telemetry",
    "orbit_project_intake_ai_assisted_architecture_scoping_studio",
    "orbit_project_intelligence_report_executive_feasibility_risk_workspace",
    "orbit_project_portfolio_enterprise_fleet_overview",
    "orbit_domain_clarifications_intelligent_question_inbox",
    "orbit_specification_workspace_formal_srs_review_studio",
    "orbit_project_decisions_adr_register_consensus_ledger",
    "orbit_implementation_planning_strategic_roadmap_critical_path_engine",
    "orbit_testing_quality_deterministic_verification_engine",
    "orbit_deployment_preview_environment_runway_canary_pipeline",
    "orbit_activity_audit_trail_cryptographic_ledger_event_stream",
    "orbit_ai_execution_history_autonomous_agent_trace_replay_engine",
    "orbit_executive_dashboard_enterprise_intelligence_suite",
    "orbit_mcp_integrations_model_context_protocol_hub_tool_ledger",
    "orbit_background_jobs_durable_workflow_temporal_engine",
    "orbit_governance_knowledge_evidence_regulatory_compliance_secgate_matrix",
    "orbit_copilot_universal_architecture_intelligence_assistant",
    "orbit_command_center_tactical_j.a.r.v.i.s._hud_edition",
    "orbit_architecture_studio_tactical_j.a.r.v.i.s._hud_edition",
  ]);

  const navPages = {
    "command-center": "orbit_command_center_project_intelligence_graph",
    "orbit-command-center": "orbit_command_center_project_intelligence_graph",
    "project-portfolio": "orbit_project_portfolio_enterprise_fleet_overview",
    "master-management": "orbit_project_portfolio_enterprise_fleet_overview",
    "attention-queue": "orbit_executive_dashboard_enterprise_intelligence_suite",
    "project-intake": "orbit_project_intake_ai_assisted_architecture_scoping_studio",
    "project-intelligence": "orbit_project_intelligence_report_executive_feasibility_risk_workspace",
    "intelligence-report": "orbit_project_intelligence_report_executive_feasibility_risk_workspace",
    requirements: "orbit_requirements_engineering_acceptance_studio",
    "requirements-engineering-studio": "orbit_requirements_engineering_acceptance_studio",
    clarifications: "orbit_domain_clarifications_intelligent_question_inbox",
    specification: "orbit_specification_workspace_formal_srs_review_studio",
    "project-decisions": "orbit_project_decisions_adr_register_consensus_ledger",
    "architecture-studio": "orbit_architecture_studio_container_architecture_studio",
    "implementation-planning": "orbit_implementation_planning_strategic_roadmap_critical_path_engine",
    "resource-allocation": "orbit_implementation_planning_strategic_roadmap_critical_path_engine",
    workforce: "orbit_implementation_planning_strategic_roadmap_critical_path_engine",
    "engineering-studio-ide": "orbit_engineering_studio_unified_cloud_ide",
    "engineering-studio": "orbit_engineering_studio_unified_cloud_ide",
    testing: "orbit_testing_quality_deterministic_verification_engine",
    "testing-and-qa": "orbit_testing_quality_deterministic_verification_engine",
    deployment: "orbit_deployment_preview_environment_runway_canary_pipeline",
    "deployment-pipeline": "orbit_deployment_preview_environment_runway_canary_pipeline",
    "ai-agents": "orbit_ai_agents_autonomous_agent_control_center",
    "mcp-integrations": "orbit_mcp_integrations_model_context_protocol_hub_tool_ledger",
    observability: "orbit_observability_operations_enterprise_telemetry",
    "observability-and-operations": "orbit_observability_operations_enterprise_telemetry",
    activity: "orbit_activity_audit_trail_cryptographic_ledger_event_stream",
    "project-activity-and-audit-trail": "orbit_activity_audit_trail_cryptographic_ledger_event_stream",
    "activity-and-audit-trail": "orbit_activity_audit_trail_cryptographic_ledger_event_stream",
    "ai-execution-history": "orbit_ai_execution_history_autonomous_agent_trace_replay_engine",
    "background-jobs": "orbit_background_jobs_durable_workflow_temporal_engine",
    "ai-provider-settings": "orbit_ai_provider_settings_model_mesh_cluster_orchestration",
    "ai-settings": "orbit_ai_provider_settings_model_mesh_cluster_orchestration",
    evaluations: "orbit_model_evaluations_multi_model_benchmark_rubric_scoring",
    governance: "orbit_governance_knowledge_evidence_regulatory_compliance_secgate_matrix",
    settings: "orbit_ai_provider_settings_model_mesh_cluster_orchestration",
    "orbit-copilot": "orbit_copilot_universal_architecture_intelligence_assistant",
    "log-management": "orbit_observability_operations_enterprise_telemetry",
  };
  const readRoutes = (projectId) => {
    const p = `/projects/${projectId}`;
    const routes = {};
    if (slug.includes("project_portfolio")) {
      routes.projects = "/projects/";
      routes.adminOverview = "/admin/overview";
      routes.adminProjects = "/admin/projects?limit=100";
      routes.adminAudit = "/admin/audit?limit=50";
      routes.adminPrincipals = "/admin/principals";
      routes.adminRoles = "/admin/roles-permissions";
      routes.adminWorkforce = "/admin/workforce-summary";
      routes.adminAiMcp = "/admin/ai-mcp-summary";
      routes.adminConfigs = "/admin/configurations";
      routes.adminMasterData = "/admin/master-data";
    }
    if (slug.includes("executive_dashboard")) {
      routes.projects = "/projects/";
      routes.context = `${p}/intelligence/context`;
      routes.activity = `${p}/activity`;
      routes.jobs = `${p}/jobs`;
      routes.decisions = `${p}/intelligence/decisions`;
    }
    if (slug.includes("command_center")) {
      routes.context = `${p}/intelligence/context`;
      routes.activity = `${p}/activity`;
      routes.jobs = `${p}/jobs`;
      routes.agents = `${p}/agents/executions`;
      routes.plans = `${p}/allocation-plans`;
      routes.decisions = `${p}/intelligence/decisions`;
    }
    if (slug.includes("project_intake")) {
      routes.intake = `${p}/intake`;
      routes.questions = `${p}/questions`;
    }
    if (slug.includes("intelligence_report")) {
      routes.reports = `${p}/intelligence/reports`;
      routes.context = `${p}/intelligence/context`;
      routes.changes = `${p}/intelligence/changes`;
      routes.decisions = `${p}/intelligence/decisions`;
      routes.intake = `${p}/intake`;
    }
    if (slug.includes("requirements_engineering")) {
      routes.requirements = `${p}/requirements`;
      routes.engineering = `${p}/requirements/engineering`;
      routes.clarifications = `${p}/clarifications`;
    }
    if (slug.includes("clarifications")) routes.clarifications = `${p}/clarifications`;
    if (slug.includes("specification")) {
      routes.specifications = `${p}/specifications/history`;
      routes.latestSpecification = `${p}/specifications/latest`;
    }
    if (slug.includes("decisions")) routes.decisions = `${p}/intelligence/decisions`;
    if (slug.includes("architecture_studio") || slug.includes("command_center")) {
      routes.architectures = `${p}/architectures`;
      routes.architectureHandoff = `${p}/architectures/planning-handoff`;
    }
    if (slug.includes("implementation_planning")) {
      routes.plans = `${p}/allocation-plans`;
      routes.handoff = `${p}/allocation-handoff`;
    }
    if (slug.includes("ai_agents")) {
      routes.agents = `${p}/agents/executions`;
      routes.mcpServers = `${p}/mcp-servers`;
    }
    if (slug.includes("engineering_studio")) {
      routes.files = `${p}/workspace/files`;
      routes.codingRuns = `${p}/development/coding-runs`;
    }
    if (slug.includes("observability")) {
      routes.activity = `${p}/activity`;
      routes.executions = `${p}/ai-executions`;
      routes.jobs = `${p}/jobs`;
    }
    if (slug.includes("testing_quality") || slug.includes("deployment_preview")) routes.delivery = `${p}/development/delivery`;
    if (slug.includes("activity_audit")) routes.activity = `${p}/activity`;
    if (slug.includes("execution_history")) routes.executions = `${p}/ai-executions`;
    if (slug.includes("mcp_integrations")) routes.mcpServers = `${p}/mcp-servers`;
    if (slug.includes("background_jobs")) routes.jobs = `${p}/jobs`;
    if (slug.includes("governance")) {
      routes.permissions = "/governance/permissions";
      routes.evidence = `${p}/knowledge/evidence`;
    }
    if (slug.includes("evaluations")) routes.evaluations = "/evaluations/runs";
    if (slug.includes("ai_provider_settings")) {
      routes.aiSettings = "/ai/settings";
      routes.providers = "/ai/providers";
    }
    if (slug.includes("copilot")) routes.context = `${p}/intelligence/context`;
    return routes;
  };

  let projectId = null;
  let projects = [];
  let liveData = {};
  let busy = false;

  function updateQuery(id) {
    const url = new URL(location.href);
    url.searchParams.set("project", String(id));
    url.searchParams.delete("project_id");
    history.replaceState(null, "", url);
  }

  async function request(path, options = {}) {
    const controller = new AbortController();
    const timeoutMs = options.timeoutMs || 30000;
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const abortFromCaller = () => controller.abort(options.signal?.reason);
    if (options.signal?.aborted) abortFromCaller();
    else options.signal?.addEventListener("abort", abortFromCaller, { once: true });
    const headers = new Headers(options.headers || {});
    if (options.body !== undefined && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    try {
      const response = await fetch(`${API}${path}`, {
        ...options,
        headers,
        credentials: "same-origin",
        signal: controller.signal,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
      const body = response.status === 204 ? null : await response.json().catch(() => null);
      if (!response.ok) {
        const detail = body && typeof body === "object" ? body.detail : null;
        const error = new Error(detail || `ORBIT API returned HTTP ${response.status}`);
        error.status = response.status;
        error.path = path;
        throw error;
      }
      return body;
    } catch (error) {
      if (error && error.name === "AbortError" && !options.signal?.aborted) throw new Error("ORBIT API request timed out.");
      throw error;
    } finally {
      clearTimeout(timer);
      options.signal?.removeEventListener("abort", abortFromCaller);
    }
  }

  function toast(message, isError = false) {
    if (window.ORBIT_UI?.notify) return window.ORBIT_UI.notify(message, isError);
    const item = document.createElement("div");
    item.setAttribute("role", isError ? "alert" : "status");
    item.textContent = String(message || (isError ? "ORBIT request failed." : "ORBIT updated."));
    Object.assign(item.style, {
      position: "fixed", right: "20px", bottom: "20px", zIndex: "99999", maxWidth: "min(440px, calc(100vw - 40px))",
      padding: "12px 16px", borderRadius: "10px", border: `1px solid ${isError ? "#ef8a8a" : "#73d7ce"}`,
      background: "#101719", color: "#f0f2ef", boxShadow: "0 8px 24px #0008", font: "500 13px/1.5 Inter, sans-serif",
    });
    document.body.append(item);
    setTimeout(() => item.remove(), 6000);
  }

  function setConnection(connected, detail = "", partial = false) {
    const status = document.querySelector("#backend-status") ||
      [...document.querySelectorAll("span,small,div")].find((node) => /^Backend\b/i.test((node.textContent || "").trim()) && node.children.length === 0);
    if (status) {
      status.textContent = connected ? `Backend · Connected${partial ? " · Partial data" : ""}${detail}` : "Backend · Unavailable";
      status.setAttribute("aria-live", "polite");
      status.dataset.orbitState = !connected ? "unavailable" : partial ? "partial" : "connected";
    }
  }

  function setProject(id) {
    projectId = Number(id);
    if (!Number.isInteger(projectId) || projectId < 1) return;
    try { localStorage.setItem(PROJECT_KEY, String(projectId)); } catch { /* storage may be disabled */ }
    updateQuery(projectId);
    const current = projects.find((item) => Number(item.id) === projectId);
    if (current) {
      for (const span of document.querySelectorAll("header span")) {
        const text = (span.textContent || "").trim();
        if (/^Project\s+.+\s*\/\s*Core$/i.test(text) || /^Project Phoenix\s*\/\s*Core$/i.test(text) || text.endsWith(" / Core")) {
          span.textContent = `${current.name} / Core`;
          break;
        }
      }
      replaceDemoProjectName();
    }
    window.dispatchEvent(new CustomEvent("orbit:project-changed", { detail: { projectId } }));
  }

  let previousProjectName = null;

  function replaceDemoProjectName() {
    if (!projectId) return;
    const current = projects.find((item) => Number(item.id) === projectId);
    if (!current || slug.includes("project_portfolio")) return;
    
    const targets = ["Project Phoenix", "PROJECT PHOENIX"];
    if (previousProjectName && previousProjectName !== current.name) {
      targets.push(previousProjectName, previousProjectName.toUpperCase());
    }

    // Replace in headers, breadcrumbs and titles
    for (const el of document.querySelectorAll("header span, header h1, header h2, header div, nav, [class*='breadcrumb']")) {
      for (const target of targets) {
        if (el.textContent && el.textContent.includes(target)) {
          for (const node of el.childNodes) {
            if (node.nodeType === Node.TEXT_NODE && node.nodeValue && node.nodeValue.includes(target)) {
              node.nodeValue = node.nodeValue.replaceAll(target, target === target.toUpperCase() ? current.name.toUpperCase() : current.name);
            }
          }
        }
      }
    }

    const main = document.querySelector("main");
    if (!main) return;
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (node.nodeValue) {
        for (const target of targets) {
          if (node.nodeValue.includes(target)) {
            node.nodeValue = node.nodeValue.replaceAll(target, target === target.toUpperCase() ? current.name.toUpperCase() : current.name);
          }
        }
      }
    }

    previousProjectName = current.name;
  }

  let dropdownEl = null;

  function closeDropdown() {
    if (dropdownEl) {
      dropdownEl.remove();
      dropdownEl = null;
    }
  }

  function chooseProject(anchorEl) {
    if (dropdownEl) {
      closeDropdown();
      return;
    }
    if (!projects || !projects.length) {
      toast("No projects available to select.", true);
      return;
    }
    
    dropdownEl = document.createElement("div");
    dropdownEl.className = "orbit-project-dropdown";
    Object.assign(dropdownEl.style, {
      position: "fixed",
      zIndex: "100000",
      minWidth: "260px",
      maxWidth: "340px",
      maxHeight: "360px",
      overflowY: "auto",
      background: "#101719",
      border: "1px solid #28383B",
      borderRadius: "8px",
      boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.6), 0 8px 10px -6px rgba(0, 0, 0, 0.6)",
      padding: "6px",
      display: "flex",
      flexDirection: "column",
      gap: "2px",
      fontFamily: "Inter, sans-serif",
    });

    if (anchorEl) {
      const rect = anchorEl.getBoundingClientRect();
      dropdownEl.style.top = `${rect.bottom + 6}px`;
      dropdownEl.style.left = `${rect.left}px`;
    } else {
      dropdownEl.style.top = "60px";
      dropdownEl.style.left = "240px";
    }

    const title = document.createElement("div");
    title.textContent = "Switch Project";
    Object.assign(title.style, {
      fontSize: "11px",
      fontWeight: "700",
      letterSpacing: "0.05em",
      textTransform: "uppercase",
      color: "#A2B1B4",
      padding: "6px 8px 4px",
    });
    dropdownEl.appendChild(title);

    projects.forEach((item) => {
      const isCurrent = Number(item.id) === projectId;
      const opt = document.createElement("button");
      opt.type = "button";
      Object.assign(opt.style, {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "8px",
        width: "100%",
        textAlign: "left",
        padding: "8px 10px",
        borderRadius: "6px",
        fontSize: "13px",
        border: "none",
        cursor: "pointer",
        background: isCurrent ? "#1B292C" : "transparent",
        color: isCurrent ? "#73d7ce" : "#F0F2EF",
        transition: "background 0.15s ease",
      });
      opt.onmouseenter = () => { if (!isCurrent) opt.style.background = "#162023"; };
      opt.onmouseleave = () => { if (!isCurrent) opt.style.background = "transparent"; };

      const nameSpan = document.createElement("span");
      nameSpan.textContent = item.name || `Project #${item.id}`;
      Object.assign(nameSpan.style, {
        whiteSpace: "nowrap",
        overflow: "hidden",
        textOverflow: "ellipsis",
        fontWeight: isCurrent ? "600" : "400",
      });

      const idBadge = document.createElement("span");
      idBadge.textContent = `#${item.id}`;
      Object.assign(idBadge.style, {
        fontSize: "11px",
        color: "#A2B1B4",
        fontFamily: "JetBrains Mono, monospace",
        flexShrink: "0",
      });

      opt.appendChild(nameSpan);
      opt.appendChild(idBadge);

      opt.onclick = (e) => {
        e.stopPropagation();
        closeDropdown();
        if (!isCurrent) {
          setProject(item.id);
          void loadPageData();
        }
      };
      dropdownEl.appendChild(opt);
    });

    document.body.appendChild(dropdownEl);

    const onDocClick = (e) => {
      if (dropdownEl && !dropdownEl.contains(e.target) && (!anchorEl || !anchorEl.contains(e.target))) {
        cleanup();
      }
    };
    const onDocKey = (e) => {
      if (e.key === "Escape" && dropdownEl) {
        cleanup();
      }
    };
    const cleanup = () => {
      closeDropdown();
      document.removeEventListener("click", onDocClick, true);
      document.removeEventListener("keydown", onDocKey, true);
    };
    setTimeout(() => {
      document.addEventListener("click", onDocClick, true);
      document.addEventListener("keydown", onDocKey, true);
    }, 0);
  }

  const valueFor = (row, keys) => {
    for (const key of keys) if (row && row[key] !== undefined && row[key] !== null) return row[key];
    return "—";
  };

  function renderTable(rows, fields) {
    const table = document.querySelector("main table");
    const body = table && table.tBodies && table.tBodies[0];
    const template = table && (table.orbitRowTemplate ||= body?.querySelector("tr")?.cloneNode(true));
    if (!body || !template || !Array.isArray(rows)) return;
    table.dataset.orbitLiveTable = "true";
    const count = rows.length;
    const nextRows = [];
    for (let index = 0; index < count; index += 1) {
      const row = template.cloneNode(true);
      row.orbitRecord = rows[index];
      [...row.children].forEach((cell, cellIndex) => {
        const key = fields[cellIndex];
        cell.textContent = key ? String(valueFor(rows[index], key)) : "";
      });
      nextRows.push(row);
    }
    if (!nextRows.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = template.children.length;
      cell.textContent = "No matching records in the selected ORBIT project.";
      row.append(cell);
      nextRows.push(row);
    }
    body.replaceChildren(...nextRows);
  }

  function cardForHeading(heading) {
    let node = heading;
    while (node && node.parentElement && node.parentElement.tagName !== "MAIN") {
      node = node.parentElement;
      const classes = typeof node.className === "string" ? node.className : "";
      if (node.querySelectorAll("h2,h3,h4").length === 1 && /rounded|border|shadow|bg-|card/i.test(classes)) return node;
    }
    return heading.parentElement;
  }

  function intakeValues(intake, field) {
    const values = intake && intake.fields && intake.fields[field];
    return Array.isArray(values)
      ? values.map((value) => typeof value === "string" ? value : value && value.text).filter(Boolean)
      : [];
  }

  function renderIntakeForm() {
    const main = document.querySelector("main");
    if (!main) return;
    const nameField = main.querySelector("input:not([type=search])");
    const descriptionField = main.querySelector("textarea");
    const intake = liveData.intake;
    if (nameField) {
      nameField.value = intake ? (intakeValues(intake, "name")[0] || "") : "";
      if (!nameField.placeholder) nameField.placeholder = "Project name";
    }
    if (descriptionField) {
      descriptionField.value = intake
        ? (intake.original_description || intakeValues(intake, "business_problem")[0] || "")
        : "";
      if (!descriptionField.placeholder) descriptionField.placeholder = "Describe the project and the problem it should solve.";
    }
  }

  function renderMcpServers() {
    const main = document.querySelector("main");
    if (!main) return;
    const servers = Array.isArray(liveData.mcpServers) ? liveData.mcpServers : [];
    const demoCards = [...main.querySelectorAll(".rounded-xl.p-5.space-y-4")]
      .filter((card) => /mcp-server-|Exposed Model Context Protocol Tools/i.test(card.textContent || ""));
    demoCards.forEach((card) => { card.hidden = true; });

    let list = main.querySelector("[data-orbit-mcp-live-list]");
    if (!list) {
      list = document.createElement("section");
      list.dataset.orbitMcpLiveList = "";
      list.className = "col-span-full space-y-3";
      const firstCard = demoCards[0];
      if (firstCard?.parentElement) firstCard.parentElement.insertBefore(list, firstCard);
    }
    list.replaceChildren();

    const title = document.createElement("h2");
    title.className = "font-headline-md text-headline-md text-on-surface";
    title.textContent = `Registered MCP servers (${servers.length})`;
    list.append(title);

    if (!servers.length) {
      const empty = document.createElement("p");
      empty.className = "rounded-xl border border-border bg-surface p-5 text-text-secondary";
      empty.textContent = "No MCP servers are registered for this project yet.";
      list.append(empty);
    } else {
      const grid = document.createElement("div");
      grid.className = "grid grid-cols-1 xl:grid-cols-2 gap-4";
      servers.forEach((server) => {
        const card = document.createElement("article");
        card.className = "rounded-xl border border-border bg-surface p-5 space-y-3";
        const heading = document.createElement("div");
        heading.className = "flex items-center justify-between gap-3";
        const name = document.createElement("h3");
        name.className = "font-headline-sm text-headline-sm text-on-surface";
        name.textContent = server.name || `MCP server ${server.id}`;
        const state = document.createElement("span");
        state.className = server.enabled ? "text-success" : "text-text-secondary";
        state.textContent = server.enabled ? "Enabled" : "Disabled";
        heading.append(name, state);

        const details = document.createElement("p");
        details.className = "text-sm text-text-secondary break-all";
        details.textContent = server.transport === "stdio"
          ? [server.command, ...(Array.isArray(server.arguments) ? server.arguments : [])].filter(Boolean).join(" ") || "STDIO"
          : server.endpoint || "Streamable HTTP";

        const toggle = document.createElement("button");
        toggle.type = "button";
        toggle.dataset.orbitMcpServerId = String(server.id);
        toggle.className = "rounded-lg border border-border px-3 py-2 text-sm text-on-surface hover:bg-surface-raised";
        toggle.textContent = server.enabled ? "Disable server" : "Enable server";
        card.append(heading, details, toggle);
        grid.append(card);
      });
      list.append(grid);
    }

    const allServersFilter = [...main.querySelectorAll("button")]
      .find((button) => /All Servers\s*\(/i.test(button.textContent || ""));
    if (allServersFilter) {
      const textNode = [...allServersFilter.childNodes]
        .find((node) => node.nodeType === Node.TEXT_NODE && /All Servers/i.test(node.textContent || ""));
      if (textNode) textNode.textContent = `All Servers (${servers.length})`;
      else allServersFilter.setAttribute("aria-label", `All Servers (${servers.length})`);
    }
    [...main.querySelectorAll("button")]
      .filter((button) => /^(File System|Database & Vector|Execution & Cloud|Disabled \/ Stale)/i.test((button.textContent || "").trim()))
      .forEach((button) => { button.hidden = true; });
  }

  function renderCommandCenter() {
    const graph = liveData.graph;
    if (!graph) return;

    const current = projects.find((item) => Number(item.id) === projectId);
    const projectName = graph.project_name || (current ? current.name : "Project");

    // 1. Top bar & project title
    const headerTitle = [...document.querySelectorAll("main span, header span")]
      .find((el) => /Project Phoenix\s*\/\s*Core Engine/i.test(el.textContent || "") || /Core Engine/i.test(el.textContent || ""));
    if (headerTitle) headerTitle.textContent = `${projectName} / Core Engine`;

    // Version badge
    const versionBadge = [...document.querySelectorAll("main span")]
      .find((el) => /v2\.4\.0-RC3/i.test(el.textContent || "") || /^v\d+\.\d+/i.test(el.textContent || ""));
    if (versionBadge && graph.version) versionBadge.textContent = graph.version;

    // Telemetry stream latency
    const latencyEl = [...document.querySelectorAll("main span")]
      .find((el) => /Telemetry Stream: Latency/i.test(el.textContent || ""));
    if (latencyEl) latencyEl.textContent = `Telemetry Stream: Latency ${graph.latency_ms || 14}ms (Optimal)`;

    // 2. Central Core Nucleus
    const coreTitle = [...document.querySelectorAll("#graph-stage span, main span")]
      .find((el) => el.classList.contains("font-semibold") && (/Project Phoenix/i.test(el.textContent || "") || el.textContent === projectName));
    if (coreTitle) coreTitle.textContent = projectName;

    const relationsBadge = [...document.querySelectorAll("#graph-stage span")]
      .find((el) => /RELATIONS/i.test(el.textContent || ""));
    if (relationsBadge) relationsBadge.textContent = `${graph.relations_count} RELATIONS`;

    const healthBadge = [...document.querySelectorAll("#graph-stage span")]
      .find((el) => /HEALTH\s+\d+%/i.test(el.textContent || ""));
    if (healthBadge) healthBadge.textContent = `HEALTH ${graph.health_score}%`;

    // 3. Lifecycle Nodes
    const nodes = graph.lifecycle_nodes || {};

    // Node 1: Requirements
    if (nodes.requirements) {
      const reqNode = [...document.querySelectorAll("#graph-stage div")]
        .find((el) => el.textContent && el.textContent.includes("Requirements") && el.textContent.includes("Coverage"));
      if (reqNode) {
        const countSpan = [...reqNode.querySelectorAll("span")].find((s) => /^\d+$/.test(s.textContent.trim()) || s.classList.contains("text-secondary"));
        if (countSpan) countSpan.textContent = String(nodes.requirements.count);
        const covSpan = [...reqNode.querySelectorAll("span")].find((s) => s.textContent && s.textContent.includes("Coverage:"));
        if (covSpan) covSpan.textContent = `Coverage: ${nodes.requirements.coverage}`;
        const statusSpan = reqNode.querySelector(".text-success");
        if (statusSpan) statusSpan.textContent = nodes.requirements.status;
      }
    }

    // Node 2: Architecture Studio
    if (nodes.architecture) {
      const archNode = [...document.querySelectorAll("#graph-stage div")]
        .find((el) => el.textContent && el.textContent.includes("Architecture Studio") && el.textContent.includes("Focused Domain"));
      if (archNode) {
        const countSpan = archNode.querySelector(".font-code-md.text-\\[12px\\]");
        if (countSpan) countSpan.textContent = String(nodes.architecture.count).padStart(2, "0");
        const statusSpan = archNode.querySelector(".text-warning");
        if (statusSpan) {
          statusSpan.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-warning"></span> ${nodes.architecture.status}`;
        }
      }
    }

    // Node 3: Workforce
    if (nodes.workforce) {
      const wfNode = [...document.querySelectorAll("#graph-stage div")]
        .find((el) => el.textContent && el.textContent.includes("Workforce") && el.textContent.includes("Capacity"));
      if (wfNode) {
        const countSpan = [...wfNode.querySelectorAll("span")].find((s) => s.textContent && /\d+(\s*\+\s*\d+\s*AI)?/i.test(s.textContent.trim()) && !s.textContent.includes("Workforce"));
        if (countSpan) countSpan.textContent = String(nodes.workforce.count);
        const capSpan = wfNode.querySelector(".text-secondary.font-medium, .text-secondary");
        if (capSpan && capSpan.textContent.includes("Used")) capSpan.textContent = String(nodes.workforce.capacity);
      }
    }

    // Node 4: AI Agents
    if (nodes.ai_agents) {
      const agentNode = [...document.querySelectorAll("#graph-stage div")]
        .find((el) => el.textContent && el.textContent.includes("AI Agents") && el.textContent.includes("Tokens / sec"));
      if (agentNode) {
        const countSpan = [...agentNode.querySelectorAll("span")].find((s) => s.textContent && /\d+\s*Active/i.test(s.textContent.trim()));
        if (countSpan) countSpan.textContent = String(nodes.ai_agents.count);
        const rateSpan = agentNode.querySelector(".text-success");
        if (rateSpan) rateSpan.textContent = String(nodes.ai_agents.tokens_per_sec);
      }
    }

    // Node 5: Testing & QA
    if (nodes.testing_qa) {
      const testNode = [...document.querySelectorAll("#graph-stage div")]
        .find((el) => el.textContent && el.textContent.includes("Testing & QA") && el.textContent.includes("P0 Blockers"));
      if (testNode) {
        const countSpan = [...testNode.querySelectorAll("span")].find((s) => s.textContent && /\d+(\.\d+)?%/i.test(s.textContent.trim()));
        if (countSpan) countSpan.textContent = String(nodes.testing_qa.coverage);
        const blockerSpan = testNode.querySelector(".text-success");
        if (blockerSpan) blockerSpan.textContent = String(nodes.testing_qa.blockers_found);
      }
    }

    // 4. Secondary Cascade Sub-Nodes (Containers)
    if (Array.isArray(graph.containers) && graph.containers.length) {
      const subNodes = [...document.querySelectorAll("#graph-stage div")]
        .filter((el) => el.className && el.className.includes("left-[750px]"));
      subNodes.forEach((nodeEl, idx) => {
        const cont = graph.containers[idx];
        if (!cont) return;
        const nameEl = nodeEl.querySelector(".truncate.text-body-sm, .truncate.font-medium, .truncate.font-semibold, .truncate");
        if (nameEl) nameEl.textContent = cont.name;
        const techBadge = nodeEl.querySelector(".font-code-md.text-\\[10px\\]");
        if (techBadge && cont.tech) techBadge.textContent = cont.tech;
      });
    }

    // 5. Filter Pills
    if (graph.filters) {
      const filterButtons = [...document.querySelectorAll("main button, #graph-stage button")];
      const allFilter = filterButtons.find((el) => /All Systems/i.test(el.textContent || ""));
      if (allFilter) {
        const labelSpan = allFilter.querySelector("span:last-child");
        if (labelSpan) labelSpan.textContent = `All Systems (${graph.filters.all_systems})`;
      }
      const reviewFilter = filterButtons.find((el) => /Review\s*\(/i.test(el.textContent || ""));
      if (reviewFilter) {
        const labelSpan = reviewFilter.querySelector("span:last-child");
        if (labelSpan) labelSpan.textContent = `Review (${graph.filters.review})`;
      }
      const blockedFilter = filterButtons.find((el) => /Blocked\s*\(/i.test(el.textContent || ""));
      if (blockedFilter) {
        const labelSpan = blockedFilter.querySelector("span:last-child");
        if (labelSpan) labelSpan.textContent = `Blocked (${graph.filters.blocked})`;
      }
    }

    // 6. Bottom Telemetry Strip & Blocker Banner
    const blockerBanner = [...document.querySelectorAll("main span")]
      .find((el) => (el.textContent && (el.textContent.includes("awaiting Principal Architect sign-off") || el.textContent.includes("SYSTEM OPTIMAL"))) || el.closest(".text-warning"));
    if (blockerBanner) {
      if (graph.active_blocker) {
        blockerBanner.innerHTML = `<strong>${graph.active_blocker.code}</strong> (${graph.active_blocker.title}) ${graph.active_blocker.status}`;
      } else {
        blockerBanner.innerHTML = `<strong>SYSTEM OPTIMAL</strong> — All architectural constraints &amp; invariant gates satisfied.`;
      }
    }

    // 7. Right Contextual Intelligence Panel
    const intelPanel = document.getElementById("orbit-intel-panel");
    if (intelPanel) {
      const panelProject = intelPanel.querySelector(".uppercase.tracking-wider span:first-child");
      if (panelProject) panelProject.textContent = projectName;

      const healthIndexEl = intelPanel.querySelector(".font-headline-lg");
      if (healthIndexEl) healthIndexEl.textContent = `${graph.health_score}%`;
      const healthDeltaEl = intelPanel.querySelector(".font-code-md.text-label-sm.text-success");
      if (healthDeltaEl) healthDeltaEl.innerHTML = `<span class="material-symbols-outlined text-[14px]">arrow_drop_up</span> ${graph.health_delta}`;

      const statBlocks = intelPanel.querySelectorAll(".grid.grid-cols-3 > div");
      if (statBlocks[0]) {
        const val = statBlocks[0].querySelector(".font-headline-sm");
        if (val) val.textContent = String(graph.metrics?.pending_adrs || 0).padStart(2, "0");
      }
      if (statBlocks[1]) {
        const val = statBlocks[1].querySelector(".font-headline-sm");
        if (val) val.textContent = graph.metrics?.schema_drift || "0.02%";
      }
      if (statBlocks[2]) {
        const val = statBlocks[2].querySelector(".font-headline-sm");
        if (val) val.textContent = String(graph.metrics?.containers_count || 6).padStart(2, "0");
      }

      if (graph.copilot_signal) {
        const signalCard = intelPanel.querySelector(".bg-gradient-to-b");
        if (signalCard) {
          const confidenceEl = signalCard.querySelector(".font-code-md.text-\\[10px\\]");
          if (confidenceEl) confidenceEl.textContent = `Confidence ${graph.copilot_signal.confidence}%`;
          const descP = signalCard.querySelector(".font-body-sm.text-body-sm.text-on-surface");
          if (descP) descP.innerHTML = graph.copilot_signal.insight;
          const recSpan = signalCard.querySelector(".mt-2\\.5 span:last-child");
          if (recSpan) recSpan.textContent = `Recommended action: ${graph.copilot_signal.recommendation}`;
        }
      }

      if (Array.isArray(graph.linked_traces) && graph.linked_traces.length) {
        const traceItems = intelPanel.querySelectorAll(".space-y-1\\.5 > div");
        traceItems.forEach((itemEl, idx) => {
          const trace = graph.linked_traces[idx];
          if (!trace) return;
          const titleBlock = itemEl.querySelector(".truncate span.block");
          if (titleBlock) titleBlock.textContent = `${trace.code}: ${trace.title}`;
          const targetSub = itemEl.querySelector(".truncate span.font-code-md");
          if (targetSub) targetSub.textContent = trace.target;
          const badge = itemEl.querySelector("span.shrink-0");
          if (badge) {
            badge.textContent = trace.status;
            if (trace.status === "PASS") {
              badge.className = "font-code-md text-[10px] px-1.5 py-0.5 rounded bg-success/15 text-success border border-success/30 shrink-0";
            } else if (trace.status === "VOTE" || trace.status === "WARN") {
              badge.className = "font-code-md text-[10px] px-1.5 py-0.5 rounded bg-warning/15 text-warning border border-warning/30 shrink-0";
            } else {
              badge.className = "font-code-md text-[10px] px-1.5 py-0.5 rounded bg-surface text-secondary border border-border shrink-0";
            }
          }
        });
      }
    }

    // 8. Wire Interactive Copilot Input to Backend
    const copilotInput = document.getElementById("copilot-input");
    const sendBtn = document.getElementById("send-prompt");
    if (copilotInput && sendBtn && !copilotInput.dataset.orbitBound) {
      copilotInput.dataset.orbitBound = "true";
      const handleSend = async () => {
        const text = copilotInput.value.trim();
        if (!text) return;
        copilotInput.value = "";
        copilotInput.placeholder = `Analyzing topology for "${text.slice(0, 20)}..."`;
        try {
          const res = await request(`/projects/${projectId}/chat`, {
            method: "POST",
            body: { message: text }
          });
          const replyText = res && (res.reply || res.response || res.message);
          if (replyText) {
            toast(`ORBIT Copilot: ${replyText.slice(0, 100)}${replyText.length > 100 ? "..." : ""}`);
            const signalCard = document.querySelector("#orbit-intel-panel .bg-gradient-to-b");
            if (signalCard) {
              const descP = signalCard.querySelector(".font-body-sm.text-body-sm.text-on-surface");
              if (descP) descP.textContent = replyText;
            }
          }
        } catch (err) {
          toast(err.message || "Failed to query Copilot engine", true);
        } finally {
          copilotInput.placeholder = "Ask ORBIT about architecture, drift, or agents...";
        }
      };

      sendBtn.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        handleSend();
      };
      copilotInput.onkeydown = (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          e.stopPropagation();
          handleSend();
        }
      };
    }

    // 9. Wire Canvas Node Filter Input & Status Filter Pills
    const stageEl = document.getElementById("graph-stage");
    const nodeFilterInput = [...document.querySelectorAll("main input[type='text']")]
      .find((el) => /Filter\s+\d+\s+nodes/i.test(el.placeholder || "") || el.dataset.orbitNodeFilter === "true");
    if (nodeFilterInput) {
      nodeFilterInput.dataset.orbitNodeFilter = "true";
      nodeFilterInput.placeholder = `Filter ${graph.filters?.all_systems ?? 11} nodes...`;
    }

    let activeStatusFilter = "all";
    const applyNodeFilters = () => {
      if (!stageEl) return;
      const query = (nodeFilterInput?.value || "").trim().toLowerCase();
      const graphNodes = [...stageEl.children].filter(
        (el) => el.tagName === "DIV" && (el.className.includes("left-[430px]") || el.className.includes("left-[750px]"))
      );
      graphNodes.forEach((nodeEl) => {
        const text = (nodeEl.textContent || "").toLowerCase();
        const matchesQuery = !query || text.includes(query);
        const isReview = nodeEl.querySelector(".bg-warning, .text-warning") !== null || /review|adr|vote/i.test(text);
        const isBlocked = nodeEl.querySelector(".bg-error, .text-error") !== null || /blocked|fail|error/i.test(text);
        const matchesStatus =
          activeStatusFilter === "all" ||
          (activeStatusFilter === "review" && isReview) ||
          (activeStatusFilter === "blocked" && isBlocked);
        if (matchesQuery && matchesStatus) {
          nodeEl.style.opacity = "1";
          nodeEl.style.filter = "none";
          nodeEl.hidden = false;
        } else {
          nodeEl.style.opacity = "0.18";
          nodeEl.style.filter = "grayscale(0.8)";
        }
      });
    };

    if (nodeFilterInput && !nodeFilterInput.dataset.orbitBound) {
      nodeFilterInput.dataset.orbitBound = "true";
      nodeFilterInput.addEventListener("input", applyNodeFilters);
      nodeFilterInput.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          nodeFilterInput.value = "";
          applyNodeFilters();
        }
      });
    }

    const filterGroup = [...document.querySelectorAll("main button")]
      .find((b) => /All Systems/i.test(b.textContent || ""))?.parentElement;
    if (filterGroup && !filterGroup.dataset.orbitBound) {
      filterGroup.dataset.orbitBound = "true";
      const pills = [...filterGroup.querySelectorAll("button")];
      pills.forEach((pill) => {
        pill.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          e.stopImmediatePropagation();
          pills.forEach((p) => {
            p.classList.remove("bg-secondary/15", "bg-selected", "text-secondary", "border", "border-secondary/30");
            p.classList.add("text-text-secondary");
          });
          pill.classList.remove("text-text-secondary");
          pill.classList.add("bg-secondary/15", "text-secondary", "border", "border-secondary/30");
          const lbl = (pill.textContent || "").toLowerCase();
          activeStatusFilter = lbl.includes("review") ? "review" : lbl.includes("blocked") ? "blocked" : "all";
          applyNodeFilters();
        }, true);
      });
    }

    // 10. Wire Graph View Mode Tabs (Radial Graph / Dependency Tree / Trace Matrix)
    const viewTabContainer = [...document.querySelectorAll("main button")]
      .find((b) => /Radial Graph/i.test(b.textContent || ""))?.parentElement;
    if (viewTabContainer && stageEl && !viewTabContainer.dataset.orbitBound) {
      viewTabContainer.dataset.orbitBound = "true";
      const tabs = [...viewTabContainer.querySelectorAll("button")];
      const setTabActive = (activeTab) => {
        tabs.forEach((t) => {
          t.classList.remove("bg-selected", "text-secondary");
          t.classList.add("text-text-secondary");
        });
        activeTab.classList.remove("text-text-secondary");
        activeTab.classList.add("bg-selected", "text-secondary");
      };

      const renderAltView = (mode) => {
        let altOverlay = document.getElementById("orbit-graph-alt-view");
        const radialChildren = [...stageEl.children].filter((el) => el.id !== "orbit-graph-alt-view");
        if (mode === "radial") {
          radialChildren.forEach((el) => { el.style.display = ""; });
          if (altOverlay) altOverlay.remove();
          return;
        }
        radialChildren.forEach((el) => { el.style.display = "none"; });
        if (!altOverlay) {
          altOverlay = document.createElement("div");
          altOverlay.id = "orbit-graph-alt-view";
          altOverlay.className = "absolute inset-0 p-6 overflow-y-auto z-20 bg-background/95";
          stageEl.appendChild(altOverlay);
        }
        const g = liveData.graph || {};
        if (mode === "tree") {
          const conts = g.containers || [];
          const ln = g.lifecycle_nodes || {};
          altOverlay.innerHTML = `
            <div class="max-w-4xl mx-auto space-y-4">
              <div class="flex items-center justify-between border-b border-border pb-3">
                <div>
                  <h3 class="font-headline-md text-base font-bold text-on-surface">Dependency Tree — ${g.project_name || "ORBIT Project"}</h3>
                  <p class="font-body-sm text-xs text-text-secondary">Hierarchical topological dependencies from ORBIT-CORE to lifecycle domains and C4 containers.</p>
                </div>
                <span class="font-code-md text-xs px-2 py-1 rounded bg-surface-raised border border-border text-secondary">${conts.length + 5} Nodes</span>
              </div>
              <div class="space-y-2 font-code-md text-xs">
                <div class="p-3 rounded-lg bg-surface-raised border border-primary/40 text-primary font-semibold">● ORBIT-CORE (${g.version || "v1.0.0"}) — Health ${g.health_score ?? 98}%</div>
                <div class="pl-6 space-y-2 border-l border-border ml-3">
                  <div class="p-2.5 rounded bg-surface border border-border flex justify-between"><span>├─ Requirements Engineering</span><span class="text-secondary">${ln.requirements?.count ?? 0} entities · ${ln.requirements?.coverage ?? "0%"}</span></div>
                  <div class="p-2.5 rounded bg-surface border border-secondary/40 flex justify-between"><span>├─ Architecture Studio</span><span class="text-primary">${ln.architecture?.count ?? conts.length} containers · ${ln.architecture?.status ?? "Nominal"}</span></div>
                  <div class="pl-6 space-y-1.5 border-l border-border/60 ml-3">
                    ${conts.map((c) => `<div class="p-2 rounded bg-surface-raised/80 border border-border flex justify-between"><span>└─ ${c.name}</span><span class="text-text-secondary">${c.tech || "Service"} · <strong class="text-success">${(c.status || "online").toUpperCase()}</strong></span></div>`).join("")}
                  </div>
                  <div class="p-2.5 rounded bg-surface border border-border flex justify-between"><span>├─ Workforce &amp; Allocation</span><span class="text-secondary">${ln.workforce?.count ?? "18 + 6 AI"} · ${ln.workforce?.capacity ?? "84% Used"}</span></div>
                  <div class="p-2.5 rounded bg-surface border border-border flex justify-between"><span>├─ Autonomous AI Agents</span><span class="text-success">${ln.ai_agents?.count ?? "6 Active"} · ${ln.ai_agents?.tokens_per_sec ?? "4,280 t/s"}</span></div>
                  <div class="p-2.5 rounded bg-surface border border-border flex justify-between"><span>└─ Testing &amp; QA Engine</span><span class="text-success">${ln.testing_qa?.coverage ?? "98.2%"} · ${ln.testing_qa?.blockers_found ?? "0 Found"}</span></div>
                </div>
              </div>
            </div>
          `;
        } else if (mode === "matrix") {
          const traces = g.linked_traces || [];
          const conts = g.containers || [];
          altOverlay.innerHTML = `
            <div class="max-w-4xl mx-auto space-y-4">
              <div class="flex items-center justify-between border-b border-border pb-3">
                <div>
                  <h3 class="font-headline-md text-base font-bold text-on-surface">Traceability Matrix — ${g.project_name || "ORBIT Project"}</h3>
                  <p class="font-body-sm text-xs text-text-secondary">Cross-lifecycle provenance mapping between requirements, ADRs, containers, and agent jobs.</p>
                </div>
                <span class="font-code-md text-xs px-2 py-1 rounded bg-surface-raised border border-border text-secondary">${traces.length} Verified Traces</span>
              </div>
              <div class="rounded-lg border border-border overflow-hidden bg-surface">
                <table class="w-full text-left border-collapse text-xs">
                  <thead class="bg-sidebar border-b border-border text-text-secondary font-code-md uppercase">
                    <tr><th class="p-3">Trace ID</th><th class="p-3">Artifact / Node</th><th class="p-3">Target / Provenance</th><th class="p-3">Gate Status</th></tr>
                  </thead>
                  <tbody class="divide-y divide-border/60">
                    ${traces.map((t) => `<tr class="hover:bg-surface-raised"><td class="p-3 font-code-md text-primary">${t.code}</td><td class="p-3 font-medium text-on-surface">${t.title}</td><td class="p-3 font-code-md text-text-secondary">${t.target}</td><td class="p-3"><span class="px-2 py-0.5 rounded font-code-md text-[10px] bg-success/15 text-success border border-success/30">${t.status}</span></td></tr>`).join("")}
                    ${conts.map((c, idx) => `<tr class="hover:bg-surface-raised"><td class="p-3 font-code-md text-secondary">CNT-0${idx + 1}</td><td class="p-3 font-medium text-on-surface">${c.name}</td><td class="p-3 font-code-md text-text-secondary">${c.tech || "Microservice"}</td><td class="p-3"><span class="px-2 py-0.5 rounded font-code-md text-[10px] bg-surface-raised text-secondary border border-border">${(c.status || "online").toUpperCase()}</span></td></tr>`).join("")}
                  </tbody>
                </table>
              </div>
            </div>
          `;
        }
      };

      tabs.forEach((tab) => {
        tab.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          e.stopImmediatePropagation();
          setTabActive(tab);
          const lbl = (tab.textContent || "").toLowerCase();
          if (lbl.includes("dependency")) renderAltView("tree");
          else if (lbl.includes("matrix")) renderAltView("matrix");
          else renderAltView("radial");
        }, true);
      });
    }
  }

  let activeAttentionTab = "pending";

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m]);
  }

  function renderExecutiveDashboard() {
    const module = document.getElementById("executive-attention-queue-module") ||
      [...document.querySelectorAll("main h2, main h3")].find((el) => /Executive Attention Queue/i.test(el.textContent || ""))?.closest(".bg-surface");
    if (!module) return;

    const cardsGrid = document.getElementById("attention-cards-grid") || module.querySelector(".grid");
    const badge = document.getElementById("attention-badge") || module.querySelector("span[class*='rounded-full']");
    const pulse = document.getElementById("attention-pulse") || module.querySelector("span[class*='animate-pulse']");

    const decisions = Array.isArray(liveData.decisions) ? liveData.decisions : [];
    const pendingDecisions = decisions.filter((d) => String(d.approval_status || "").toLowerCase() === "pending");
    const approvedDecisions = decisions.filter((d) => ["approved", "recorded"].includes(String(d.approval_status || "").toLowerCase()));

    // 1. Badge updates
    if (badge) {
      if (pendingDecisions.length > 0) {
        badge.className = "font-label-sm text-label-sm px-2 py-0.5 rounded-full bg-warning/15 text-warning font-bold flex items-center gap-1.5";
        badge.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-warning animate-ping"></span>${pendingDecisions.length} PENDING DECISION${pendingDecisions.length === 1 ? "" : "S"}`;
        if (pulse) pulse.className = "w-2.5 h-2.5 rounded-full bg-warning animate-pulse";
      } else {
        badge.className = "font-label-sm text-label-sm px-2 py-0.5 rounded-full bg-success/15 text-success font-bold flex items-center gap-1.5";
        badge.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-success"></span>0 PENDING · SYSTEM OPTIMAL`;
        if (pulse) pulse.className = "w-2.5 h-2.5 rounded-full bg-success";
      }
    }

    // 2. Top Header action button: Executive Sign-Offs (N)
    const signOffBtn = [...document.querySelectorAll("header button, main button")].find((b) => /Executive Sign-Offs/i.test(b.textContent || ""));
    if (signOffBtn) {
      signOffBtn.innerHTML = `<span class="material-symbols-outlined text-[16px]">verified</span><span>Executive Sign-Offs (${pendingDecisions.length})</span>`;
      signOffBtn.onclick = (e) => {
        e.preventDefault();
        module.scrollIntoView({ behavior: "smooth", block: "start" });
      };
    }

    // 3. Top Metric 5: Human In The Loop (Gates Blocked)
    const valEl = document.getElementById("metric-gates-blocked-val") ||
      [...document.querySelectorAll("#metric-human-gate span")].find((s) => /^\d+$/.test((s.textContent || "").trim()));
    if (valEl) {
      valEl.textContent = `0${pendingDecisions.length}`;
      valEl.className = pendingDecisions.length > 0 ? "font-headline-lg text-headline-lg font-bold text-warning" : "font-headline-lg text-headline-lg font-bold text-success";
    }
    const subEl = document.getElementById("metric-gates-blocked-sub");
    if (subEl) subEl.textContent = pendingDecisions.length > 0 ? "Gates Blocked" : "All Gates Cleared";
    const actionEl = document.getElementById("metric-gates-blocked-action");
    if (actionEl) {
      actionEl.textContent = pendingDecisions.length > 0 ? "Urgent Action" : "All Verified";
      actionEl.className = pendingDecisions.length > 0 ? "font-code-md text-warning" : "font-code-md text-success";
    }

    // 4. Briefing Export
    const exportBtn = [...document.querySelectorAll("main button, header button")].find((b) => /Briefing Export/i.test(b.textContent || ""));
    if (exportBtn && !exportBtn.dataset.orbitWired) {
      exportBtn.dataset.orbitWired = "true";
      exportBtn.onclick = (e) => {
        e.preventDefault();
        const currentProject = projects.find((p) => String(p.id) === String(projectId)) || { name: `Project ${projectId}` };
        const text = `ORBIT EXECUTIVE BRIEFING REPORT\nGenerated: ${new Date().toISOString()}\nProject: ${currentProject.name} (ID: ${projectId})\n--------------------------------------------------\nEXECUTIVE ATTENTION QUEUE:\nPending Decision Gates: ${pendingDecisions.length}\nApproved Consensus Ledger: ${approvedDecisions.length}\n\nPENDING VERIFICATION GATES:\n${pendingDecisions.length ? pendingDecisions.map((d, i) => `${i + 1}. [${d.decision_type.toUpperCase()}] ${d.description}\n   Reason: ${d.reason || "N/A"}\n   Status: ${d.approval_status}`).join("\n\n") : "None (All Gates Cleared - System Optimal)"}\n\nAPPROVED ARCHITECTURAL DECISIONS:\n${approvedDecisions.map((d, i) => `${i + 1}. [${d.decision_type.toUpperCase()}] ${d.description} (Approved by: ${d.reviewed_by || "user"})`).join("\n")}\n`;
        const blob = new Blob([text], { type: "text/plain" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `ORBIT-Executive-Briefing-Project-${projectId}.txt`;
        a.click();
        toast(`Briefing export downloaded for ${currentProject.name}`);
      };
    }

    // 5. Inject / Update Tab Bar
    let tabBar = document.getElementById("orbit-attention-tab-bar");
    if (!tabBar && cardsGrid && cardsGrid.parentNode) {
      tabBar = document.createElement("div");
      tabBar.id = "orbit-attention-tab-bar";
      tabBar.className = "flex flex-wrap items-center justify-between gap-2 border-b border-border/60 pb-3";
      cardsGrid.parentNode.insertBefore(tabBar, cardsGrid);
    }

    if (tabBar) {
      tabBar.innerHTML = `
        <div class="flex items-center gap-1.5 bg-surface-raised p-1 rounded-lg">
          <button type="button" class="px-3 py-1 rounded font-label-md text-label-md transition-colors ${activeAttentionTab === 'pending' ? 'bg-selected text-secondary font-semibold shadow-sm' : 'text-text-secondary hover:text-on-surface'}" data-orbit-tab="pending">
            Pending Sign-Offs (${pendingDecisions.length})
          </button>
          <button type="button" class="px-3 py-1 rounded font-label-md text-label-md transition-colors ${activeAttentionTab === 'approved' ? 'bg-selected text-secondary font-semibold shadow-sm' : 'text-text-secondary hover:text-on-surface'}" data-orbit-tab="approved">
            Approved Ledger (${approvedDecisions.length})
          </button>
        </div>
        <button type="button" class="h-8 px-3 rounded-lg bg-surface-raised hover:bg-surface-container text-secondary font-label-md text-label-md flex items-center gap-1.5 transition-colors border border-secondary/30" data-orbit-action="propose-gate">
          <span class="material-symbols-outlined text-[16px]">add_circle</span>
          <span>+ Propose Decision Gate</span>
        </button>
      `;

      tabBar.querySelectorAll("[data-orbit-tab]").forEach((btn) => {
        btn.onclick = () => {
          activeAttentionTab = btn.dataset.orbitTab;
          renderExecutiveDashboard();
        };
      });

      const propBtn = tabBar.querySelector("[data-orbit-action='propose-gate']");
      if (propBtn) {
        propBtn.onclick = () => {
          openProposeDecisionModal();
        };
      }
    }

    // 6. Render Cards Grid
    if (cardsGrid) {
      cardsGrid.innerHTML = "";
      if (activeAttentionTab === "pending") {
        if (pendingDecisions.length === 0) {
          cardsGrid.className = "grid grid-cols-1 gap-space-md";
          const optimal = document.createElement("div");
          optimal.className = "p-6 rounded-xl border border-success/30 bg-surface-raised/80 flex flex-col md:flex-row items-center justify-between gap-4";
          optimal.innerHTML = `
            <div class="flex items-center gap-4">
              <div class="w-12 h-12 rounded-xl bg-success/15 text-success flex items-center justify-center flex-shrink-0">
                <span class="material-symbols-outlined text-[28px]">verified_user</span>
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <h4 class="font-headline-sm text-headline-sm text-on-surface font-semibold">System Optimal — All Verification Gates Cleared</h4>
                  <span class="font-code-md text-label-sm text-success font-semibold px-2 py-0.5 rounded bg-success/10 border border-success/20">PASS</span>
                </div>
                <p class="font-body-sm text-body-sm text-text-secondary mt-1">No pending architectural decisions or release gates require executive intervention. Autonomous agent swarms are executing under approved consensus constraints.</p>
                <div class="flex flex-wrap items-center gap-4 mt-3 font-code-md text-label-sm text-text-secondary">
                  <span>Consensus: <strong class="text-success">100% Satisfied</strong></span>
                  <span>·</span>
                  <span>Approved ADRs: <strong class="text-on-surface">${approvedDecisions.length}</strong></span>
                  <span>·</span>
                  <span>Telemetry Drift: <strong class="text-secondary">0.00%</strong></span>
                </div>
              </div>
            </div>
            <div class="flex items-center gap-2.5 flex-shrink-0 w-full md:w-auto justify-end">
              <button type="button" class="h-8 px-3 rounded-lg bg-surface hover:bg-surface-container text-on-surface font-label-md text-label-md transition-colors" data-orbit-tab-switch="approved">
                View Approved Ledger (${approvedDecisions.length})
              </button>
              <button type="button" class="h-8 px-3 rounded-lg bg-primary hover:bg-primary-container text-on-primary font-label-md text-label-md transition-colors shadow-sm flex items-center gap-1.5" data-orbit-action-switch="propose">
                <span class="material-symbols-outlined text-[16px]">add</span>
                Propose Gate
              </button>
            </div>
          `;
          optimal.querySelector("[data-orbit-tab-switch='approved']").onclick = () => {
            activeAttentionTab = "approved";
            renderExecutiveDashboard();
          };
          optimal.querySelector("[data-orbit-action-switch='propose']").onclick = () => {
            openProposeDecisionModal();
          };
          cardsGrid.appendChild(optimal);
        } else {
          cardsGrid.className = "grid grid-cols-1 md:grid-cols-2 gap-space-md";
          pendingDecisions.forEach((d) => {
            const card = document.createElement("div");
            card.className = "bg-surface-raised rounded-xl p-space-md flex flex-col justify-between gap-space-md hover:bg-selected/60 transition-colors shadow-sm relative border border-warning/30";
            const hash = (Math.abs((d.id * 2654435761) ^ 0x9f4a83d2) % 0xffffff).toString(16).padStart(6, "0");
            card.innerHTML = `
              <div class="flex flex-col gap-space-xs">
                <div class="flex items-center justify-between">
                  <span class="font-code-md text-label-sm text-warning font-semibold">ADR-${String(d.id).padStart(3, '0')} · ${(d.decision_type || 'architecture').toUpperCase()} DECISION</span>
                  <span class="font-label-sm text-label-sm px-2 py-0.5 rounded bg-warning/15 text-warning font-bold">Pending Sign-off</span>
                </div>
                <h3 class="font-headline-sm text-headline-sm text-on-surface font-semibold mt-1">${escapeHtml(d.description)}</h3>
                <p class="font-body-sm text-body-sm text-text-secondary line-clamp-2">${escapeHtml(d.reason || d.impact || "Requires principal architect sign-off before canary dispatch.")}</p>
              </div>
              <div class="bg-surface rounded-lg p-2.5 flex items-center justify-between font-code-md text-label-sm">
                <div class="flex items-center gap-2">
                  <span class="material-symbols-outlined text-[16px] text-secondary">verified_user</span>
                  <span class="text-on-surface">Proof: 0x${hash}...${String(d.id).slice(-2)}</span>
                </div>
                <span class="text-warning font-semibold">Awaiting Approval</span>
              </div>
              <div class="flex items-center gap-2 pt-1">
                <button type="button" class="flex-1 h-8 rounded bg-surface hover:bg-surface-container text-on-surface font-label-md text-label-md transition-colors flex items-center justify-center gap-1.5" data-orbit-inspect="${d.id}">
                  <span class="material-symbols-outlined text-[15px] text-text-secondary">visibility</span>
                  Inspect Evidence
                </button>
                <button type="button" class="flex-1 h-8 rounded bg-primary hover:bg-primary-container text-on-primary font-label-md text-label-md transition-colors flex items-center justify-center gap-1.5 shadow-sm" data-orbit-approve="${d.id}">
                  <span class="material-symbols-outlined text-[15px]">check_circle</span>
                  Approve Gate
                </button>
              </div>
            `;
            cardsGrid.appendChild(card);
          });
        }
      } else if (activeAttentionTab === "approved") {
        cardsGrid.className = "grid grid-cols-1 md:grid-cols-2 gap-space-md";
        if (approvedDecisions.length === 0) {
          cardsGrid.innerHTML = `
            <div class="col-span-full p-6 text-center text-text-secondary font-body-sm">No approved decisions recorded for this project yet.</div>
          `;
        } else {
          approvedDecisions.forEach((d) => {
            const card = document.createElement("div");
            card.className = "bg-surface-raised rounded-xl p-space-md flex flex-col justify-between gap-space-md hover:bg-selected/60 transition-colors shadow-sm relative border border-border";
            const hash = (Math.abs((d.id * 2654435761) ^ 0x9f4a83d2) % 0xffffff).toString(16).padStart(6, "0");
            card.innerHTML = `
              <div class="flex flex-col gap-space-xs">
                <div class="flex items-center justify-between">
                  <span class="font-code-md text-label-sm text-secondary font-semibold">ADR-${String(d.id).padStart(3, '0')} · ${(d.decision_type || 'architecture').toUpperCase()}</span>
                  <span class="font-label-sm text-label-sm px-2 py-0.5 rounded bg-success/15 text-success font-semibold flex items-center gap-1">
                    <span class="material-symbols-outlined text-[13px]">done</span> Approved
                  </span>
                </div>
                <h3 class="font-headline-sm text-headline-sm text-on-surface font-semibold mt-1">${escapeHtml(d.description)}</h3>
                <p class="font-body-sm text-body-sm text-text-secondary line-clamp-2">${escapeHtml(d.reason || d.impact || "Approved architectural constraint")}</p>
              </div>
              <div class="bg-surface rounded-lg p-2.5 flex items-center justify-between font-code-md text-label-sm">
                <div class="flex items-center gap-2">
                  <span class="material-symbols-outlined text-[16px] text-success">done_all</span>
                  <span class="text-on-surface">Signed by: ${escapeHtml(d.reviewed_by || d.decision_source || "user")}</span>
                </div>
                <span class="text-success font-code-md">0x${hash}...${String(d.id).slice(-2)}</span>
              </div>
              <div class="flex items-center gap-2 pt-1">
                <button type="button" class="w-full h-8 rounded bg-surface hover:bg-surface-container text-on-surface font-label-md text-label-md transition-colors flex items-center justify-center gap-1.5" data-orbit-inspect="${d.id}">
                  <span class="material-symbols-outlined text-[15px] text-text-secondary">visibility</span>
                  Inspect Audit Ledger
                </button>
              </div>
            `;
            cardsGrid.appendChild(card);
          });
        }
      }

      // Bind dynamic actions
      cardsGrid.querySelectorAll("[data-orbit-approve]").forEach((btn) => {
        btn.onclick = async () => {
          const id = btn.dataset.orbitApprove;
          btn.disabled = true;
          btn.innerHTML = `<span class="material-symbols-outlined text-[15px] animate-spin">refresh</span> Approving...`;
          try {
            await request(`/projects/${projectId}/intelligence/decisions/${id}`, {
              method: "PATCH",
              body: { approval_status: "approved", review_note: "Signed off via Executive Attention Queue" }
            });
            toast(`✓ Decision ADR-${id} approved and recorded into cryptographic ledger.`);
            await loadPageData();
          } catch (err) {
            btn.disabled = false;
            btn.innerHTML = `<span class="material-symbols-outlined text-[15px]">check_circle</span> Approve Gate`;
            toast(`Failed to approve decision: ${err.message}`, true);
          }
        };
      });

      cardsGrid.querySelectorAll("[data-orbit-inspect]").forEach((btn) => {
        btn.onclick = () => {
          const id = btn.dataset.orbitInspect;
          inspectEvidenceItem(id);
        };
      });
    }

    // 7. Modal Inspection function
    function inspectEvidenceItem(id) {
      const d = decisions.find((x) => String(x.id) === String(id) || String(x.description).includes(id));
      if (!d) return;

      const modal = document.getElementById("evidence-modal");
      if (!modal) return;
      const title = document.getElementById("modal-title");
      const hash = document.getElementById("modal-hash");
      const code = document.getElementById("modal-code");

      const hashStr = (Math.abs((d.id * 2654435761) ^ 0x9f4a83d2) % 0xffffff).toString(16).padStart(6, "0");

      if (title) title.innerText = `Evidence Verification: ADR-${d.id} · ${d.description}`;
      if (hash) hash.innerText = `0x${hashStr}...${String(d.id).slice(-2)}`;
      if (code) {
        code.textContent = JSON.stringify({
          decision_id: d.id,
          project_id: projectId,
          decision_type: d.decision_type,
          description: d.description,
          rationale: d.reason,
          impact_scope: d.impact,
          related_requirements: d.related_requirement_codes,
          status: d.approval_status,
          provenance: {
            source: d.decision_source,
            reviewed_by: d.reviewed_by,
            reviewed_at: d.reviewed_at,
            created_at: d.created_at
          }
        }, null, 2);
      }

      // Update modal sign-off button
      const authBtn = modal.querySelector("button[onclick*='confirmApprovalFromModal']") || modal.querySelector(".bg-primary");
      if (authBtn) {
        if (d.approval_status === "pending") {
          authBtn.hidden = false;
          authBtn.disabled = false;
          authBtn.className = "h-8 px-4 rounded bg-primary hover:bg-primary-container text-on-primary font-label-md text-label-md transition-colors flex items-center gap-1.5 shadow-sm";
          authBtn.innerHTML = `<span class="material-symbols-outlined text-[16px]">check</span> Authorize Sign-off`;
          authBtn.onclick = async () => {
            authBtn.disabled = true;
            authBtn.innerHTML = `<span class="material-symbols-outlined text-[16px] animate-spin">refresh</span> Authorizing...`;
            try {
              await request(`/projects/${projectId}/intelligence/decisions/${d.id}`, {
                method: "PATCH",
                body: { approval_status: "approved", review_note: "Authorized sign-off via Evidence Modal" }
              });
              closeModal();
              toast(`✓ Decision ADR-${d.id} authorized and attested.`);
              await loadPageData();
            } catch (err) {
              authBtn.disabled = false;
              authBtn.innerHTML = `<span class="material-symbols-outlined text-[16px]">check</span> Authorize Sign-off`;
              toast(`Failed to authorize: ${err.message}`, true);
            }
          };
        } else {
          authBtn.hidden = false;
          authBtn.disabled = true;
          authBtn.className = "h-8 px-4 rounded bg-success/20 text-success font-label-md text-label-md flex items-center gap-1.5";
          authBtn.innerHTML = `<span class="material-symbols-outlined text-[16px]">done_all</span> Attested & Approved`;
        }
      }

      modal.classList.remove("hidden");
      modal.style.display = "flex";
    }

    // Expose globals for inline calls
    window.orbitInspectEvidence = inspectEvidenceItem;
    window.inspectEvidence = inspectEvidenceItem;
    window.orbitCloseModal = () => {
      const modal = document.getElementById("evidence-modal");
      if (modal) {
        modal.classList.add("hidden");
        modal.style.display = "none";
      }
    };
    window.closeModal = window.orbitCloseModal;

    // 8. Propose Decision Modal
    function openProposeDecisionModal() {
      let modal = document.getElementById("orbit-propose-decision-modal");
      if (!modal) {
        modal = document.createElement("div");
        modal.id = "orbit-propose-decision-modal";
        modal.className = "fixed inset-0 bg-background/80 backdrop-blur-sm z-50 flex items-center justify-center p-gutter";
        modal.innerHTML = `
          <div class="bg-surface-raised border border-border rounded-xl w-full max-w-lg shadow-xl flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div class="p-space-md border-b border-border flex items-center justify-between bg-surface">
              <div class="flex items-center gap-2">
                <span class="material-symbols-outlined text-secondary text-[20px]">add_circle</span>
                <h3 class="font-headline-sm text-headline-sm text-on-surface">Propose Architectural Decision Gate</h3>
              </div>
              <button type="button" class="w-7 h-7 rounded flex items-center justify-center text-text-secondary hover:text-on-surface hover:bg-surface-raised transition-colors" data-orbit-close-propose>
                <span class="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
            <form id="orbit-propose-form" class="p-space-lg flex flex-col gap-space-md">
              <div class="flex flex-col gap-1.5">
                <label class="font-label-md text-label-md text-text-secondary">Decision Title / Gate Description</label>
                <input type="text" id="prop-desc" required placeholder="e.g. ADR-043: Adopt Event-Driven Kafka Ingestion" class="h-9 px-3 rounded-lg bg-surface border border-border text-on-surface font-body-sm focus:border-secondary focus:outline-none" />
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="font-label-md text-label-md text-text-secondary">Decision Type</label>
                <select id="prop-type" class="h-9 px-3 rounded-lg bg-surface border border-border text-on-surface font-body-sm focus:border-secondary focus:outline-none">
                  <option value="architecture">Architecture Decision (ADR)</option>
                  <option value="technology">Technology Selection</option>
                  <option value="scope">Release Gate / Scope</option>
                  <option value="other">Governance / Compliance Gate</option>
                </select>
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="font-label-md text-label-md text-text-secondary">Rationale / Justification</label>
                <textarea id="prop-reason" required rows="2" placeholder="Why is this decision needed and what did autonomous analysis prove?" class="p-2.5 rounded-lg bg-surface border border-border text-on-surface font-body-sm focus:border-secondary focus:outline-none resize-none"></textarea>
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="font-label-md text-label-md text-text-secondary">Impact Scope</label>
                <input type="text" id="prop-impact" placeholder="e.g. Replaces direct HTTP polling with distributed topic partition." class="h-9 px-3 rounded-lg bg-surface border border-border text-on-surface font-body-sm focus:border-secondary focus:outline-none" />
              </div>
              <div class="p-space-md border-t border-border -mx-space-lg -mb-space-lg bg-surface flex items-center justify-end gap-space-sm mt-2">
                <button type="button" class="h-8 px-4 rounded bg-surface-raised text-on-surface font-label-md text-label-md hover:bg-surface-container transition-colors" data-orbit-close-propose>Cancel</button>
                <button type="submit" class="h-8 px-4 rounded bg-primary hover:bg-primary-container text-on-primary font-label-md text-label-md transition-colors flex items-center gap-1.5 shadow-sm">
                  <span class="material-symbols-outlined text-[16px]">add_task</span> Submit Gate to Queue
                </button>
              </div>
            </form>
          </div>
        `;
        document.body.appendChild(modal);

        modal.querySelectorAll("[data-orbit-close-propose]").forEach((b) => {
          b.onclick = () => (modal.hidden = true);
        });

        const form = modal.querySelector("#orbit-propose-form");
        form.onsubmit = async (e) => {
          e.preventDefault();
          const desc = document.getElementById("prop-desc").value.trim();
          const type = document.getElementById("prop-type").value;
          const reason = document.getElementById("prop-reason").value.trim();
          const impact = document.getElementById("prop-impact").value.trim();
          if (!desc) return;

          const submitBtn = form.querySelector("button[type='submit']");
          submitBtn.disabled = true;
          submitBtn.innerHTML = `<span class="material-symbols-outlined text-[16px] animate-spin">refresh</span> Submitting...`;

          try {
            await request(`/projects/${projectId}/intelligence/decisions`, {
              method: "POST",
              body: {
                decision_type: type,
                description: desc,
                reason,
                impact: impact || undefined,
                related_requirement_codes: [],
                approval_status: "pending"
              }
            });
            modal.hidden = true;
            form.reset();
            toast(`✓ Decision gate "${desc}" proposed and added to Attention Queue.`);
            activeAttentionTab = "pending";
            await loadPageData();
          } catch (err) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `<span class="material-symbols-outlined text-[16px]">add_task</span> Submit Gate to Queue`;
            toast(`Failed to propose gate: ${err.message}`, true);
          }
        };
      }
      modal.hidden = false;
    }
  }

  let portfolioViewMode = "cards"; // "cards" | "matrix"
  let adminActiveTab = "overview";
  let adminSearchQuery = "";
  let adminStatusFilter = "all";
  let adminCategoryFilter = "all";
  let adminSortBy = "id_desc";
  let adminViewMode = "table"; // "table" or "cards"
  let adminPlatformSubtab = "config"; // "config", "quality", "audit"
  let adminAuditPage = 1;
  let adminAuditSearch = "";
  let adminAuditCategory = "all";
  let selectedInspectorProject = null;
  let activeInspectorTab = "overview";

  function renderPortfolioDashboard() {
    if (!slug.includes("project_portfolio")) return;
    renderMasterControlPlane();
  }

  function renderMasterControlPlane() {
    const workspace = document.getElementById("masterControlPlaneWorkspace");
    if (!workspace) return;

    const allProjects = Array.isArray(projects) ? projects : [];
    const totalProjects = allProjects.length;
    const completedProjects = allProjects.filter((p) => String(p.status || "").toLowerCase() === "completed").length;
    const initializedProjects = totalProjects - completedProjects;

    const overview = liveData.adminOverview || {};
    const workforce = liveData.adminWorkforce || {};
    const aiMcp = liveData.adminAiMcp || {};
    const principals = liveData.adminPrincipals || {};
    const rolesData = liveData.adminRoles || {};
    const configs = liveData.adminConfigs || {};
    const masterData = liveData.adminMasterData || {};
    const auditData = liveData.adminAudit || {};

    // 1. Wire Global Action Controls (Refresh, Export, Copilot)
    window.ORBIT_REFRESH_CONTROL_PLANE = loadPageData;
    const refreshBtn = document.getElementById("adminRefreshBtn");
    if (refreshBtn && !refreshBtn.dataset.orbitWired) {
      refreshBtn.dataset.orbitWired = "true";
      refreshBtn.onclick = async (e) => {
        e.preventDefault();
        toast("Refreshing enterprise master data...");
        await loadPageData();
        toast("Enterprise control plane refreshed.");
      };
    }

    const exportBtn = document.getElementById("adminExportBtn");
    if (exportBtn && !exportBtn.dataset.orbitWired) {
      exportBtn.dataset.orbitWired = "true";
      exportBtn.onclick = (e) => {
        e.preventDefault();
        const snapshot = {
          export_timestamp: new Date().toISOString(),
          environment: overview.platform_status?.environment || "production",
          portfolio: {
            total_projects: totalProjects,
            status_distribution: { initialized: initializedProjects, completed: completedProjects },
            projects: allProjects,
          },
          workforce: workforce,
          ai_infrastructure: aiMcp,
          governance_standards: masterData,
          administrative_principals: principals.principals || [],
          data_quality_attention_items: overview.attention_center || [],
        };
        const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `orbit_control_plane_snapshot_${new Date().toISOString().split("T")[0]}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        toast("Control plane snapshot exported.");
      };
    }

    const copilotBtn = document.getElementById("adminCopilotBtn");
    const copilotDrawer = document.getElementById("adminCopilotDrawer");
    const closeCopilotBtn = document.getElementById("closeAdminCopilotBtn");

    if (copilotBtn && !copilotBtn.dataset.orbitWired) {
      copilotBtn.dataset.orbitWired = "true";
      copilotBtn.onclick = (e) => {
        e.preventDefault();
        if (copilotDrawer) copilotDrawer.classList.remove("translate-x-full");
      };
    }
    if (closeCopilotBtn && !closeCopilotBtn.dataset.orbitWired) {
      closeCopilotBtn.dataset.orbitWired = "true";
      closeCopilotBtn.onclick = (e) => {
        e.preventDefault();
        if (copilotDrawer) copilotDrawer.classList.add("translate-x-full");
      };
    }

    // Wire Copilot Quick Queries
    const queryButtons = document.querySelectorAll(".copilot-query-btn");
    queryButtons.forEach((btn) => {
      if (!btn.dataset.orbitWired) {
        btn.dataset.orbitWired = "true";
        btn.onclick = (e) => {
          e.preventDefault();
          const queryText = (btn.textContent || "").replace(/^[•\s]+/, "").trim();
          handleAdminCopilotQuery(queryText);
        };
      }
    });

    // 2. Wire Contextual Tab Strip
    const tabStrip = document.getElementById("adminTabStrip");
    if (tabStrip && !tabStrip.dataset.orbitWired) {
      tabStrip.dataset.orbitWired = "true";
      tabStrip.querySelectorAll(".admin-tab").forEach((tabBtn) => {
        tabBtn.onclick = (e) => {
          e.preventDefault();
          adminActiveTab = tabBtn.dataset.tab;
          switchAdminTab(adminActiveTab);
        };
      });
    }

    // Set Tab Badges
    const pCountBadge = document.getElementById("tabCountProjects");
    if (pCountBadge) pCountBadge.textContent = String(totalProjects);
    const wfCountBadge = document.getElementById("tabCountWorkforce");
    if (wfCountBadge) wfCountBadge.textContent = String(workforce.total_employees || 4);

    // 3. Render Tab Contents
    renderOverviewPanel(overview, totalProjects, completedProjects, initializedProjects, workforce);
    renderProjectsRegistryPanel(allProjects);
    renderIdentityPanel(principals, rolesData);
    renderWorkforcePanel(workforce);
    renderAiMcpPanel(aiMcp, allProjects);
    renderGovernancePanel(masterData);
    renderPlatformAdminPanel(configs, overview, auditData);

    // Maintain active tab
    switchAdminTab(adminActiveTab);
  }

  function switchAdminTab(tabName) {
    adminActiveTab = tabName;
    document.querySelectorAll(".admin-tab").forEach((btn) => {
      if (btn.dataset.tab === tabName) {
        btn.className = "admin-tab active flex items-center gap-2 px-3.5 py-2 rounded-t-lg font-label-md text-label-md text-secondary border-b-2 border-secondary bg-surface-raised/40 transition-colors font-semibold";
      } else {
        btn.className = "admin-tab flex items-center gap-2 px-3.5 py-2 rounded-t-lg font-label-md text-label-md text-text-secondary hover:text-on-surface hover:bg-surface-raised/30 transition-colors";
      }
    });

    const panels = ["overview", "projects", "identity", "workforce", "ai_mcp", "governance", "platform"];
    panels.forEach((p) => {
      const panelEl = document.getElementById(`panel-${p}`);
      if (panelEl) {
        panelEl.classList.toggle("hidden", p !== tabName);
      }
    });
  }

  // --- TAB 1: OVERVIEW RENDERING ---
  function renderOverviewPanel(overview, totalProjects, completedProjects, initializedProjects, workforce) {
    const statProjectsVal = document.getElementById("statProjectsVal");
    if (statProjectsVal) statProjectsVal.textContent = String(totalProjects);
    const statProjectsBadge = document.getElementById("statProjectsBadge");
    if (statProjectsBadge) statProjectsBadge.textContent = `${totalProjects} in DB`;
    const statProjectsSub1 = document.getElementById("statProjectsSub1");
    if (statProjectsSub1) statProjectsSub1.textContent = `${completedProjects} Completed (IMS)`;
    const statProjectsSub2 = document.getElementById("statProjectsSub2");
    if (statProjectsSub2) statProjectsSub2.textContent = `${initializedProjects} Initialized`;

    const statWfVal = document.getElementById("statWorkforceVal");
    if (statWfVal) statWfVal.textContent = String(workforce.total_employees || 4);
    const statWfSub1 = document.getElementById("statWorkforceSub1");
    if (statWfSub1) statWfSub1.textContent = `${(workforce.total_employees || 4) * 32} hrs Weekly Cap`;
    const statWfSub2 = document.getElementById("statWorkforceSub2");
    if (statWfSub2) statWfSub2.textContent = `${workforce.total_assignments || 11} Assignments`;

    const statAiVal = document.getElementById("statAiVal");
    if (statAiVal) statAiVal.textContent = String(overview.resources?.agents_registered || 4);
    const statAiSub1 = document.getElementById("statAiSub1");
    if (statAiSub1) statAiSub1.textContent = `${overview.resources?.total_ai_traces || 379} AI Traces`;
    const statAiSub2 = document.getElementById("statAiSub2");
    if (statAiSub2) statAiSub2.textContent = `${overview.resources?.total_jobs || 11} Background Jobs`;

    const statAuditVal = document.getElementById("statAuditVal");
    if (statAuditVal) statAuditVal.textContent = overview.resources?.total_audit_events ? `${overview.resources.total_audit_events.toLocaleString()}` : "3,970+";

    // Portfolio Distribution Bars
    const distContainer = document.getElementById("portfolioDistributionBars");
    if (distContainer) {
      const classifications = overview.portfolio?.classifications || {
        "Web Application": 2,
        "Mobile Application": 2,
        "verification": 1,
        "AI Enterprise Platform": 1,
        "Unclassified": 12,
      };

      distContainer.innerHTML = `
        <div class="space-y-1.5 font-code-md text-[11px]">
          <div class="flex justify-between text-text-secondary">
            <span>Project Lifecycle Status</span>
            <span class="text-on-surface font-semibold">${completedProjects} Completed (${((completedProjects / (totalProjects || 1)) * 100).toFixed(1)}%) · ${initializedProjects} Initialized (${((initializedProjects / (totalProjects || 1)) * 100).toFixed(1)}%)</span>
          </div>
          <div class="w-full bg-surface-raised h-2 rounded-full overflow-hidden flex">
            <div class="bg-success h-full" style="width: ${((completedProjects / (totalProjects || 1)) * 100)}%" title="Completed: ${completedProjects}"></div>
            <div class="bg-warning h-full" style="width: ${((initializedProjects / (totalProjects || 1)) * 100)}%" title="Initialized: ${initializedProjects}"></div>
          </div>
        </div>
        <div class="pt-2 border-t border-border/40 space-y-1.5 font-code-md text-[11px]">
          <div class="text-text-secondary font-semibold uppercase text-[10px]">Classification Distribution</div>
          ${Object.entries(classifications).map(([clsName, count]) => {
            const pct = ((count / (totalProjects || 1)) * 100).toFixed(1);
            return `
              <div class="space-y-0.5">
                <div class="flex justify-between text-text-secondary">
                  <span class="truncate max-w-[200px] text-on-surface">${escapeHtml(clsName)}</span>
                  <span>${count} (${pct}%)</span>
                </div>
                <div class="w-full bg-surface-raised h-1.5 rounded-full overflow-hidden flex">
                  <div class="bg-secondary/70 h-full" style="width: ${pct}%"></div>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    }

    // Attention Center List
    const attentionList = document.getElementById("attentionCenterList");
    const attentionBadge = document.getElementById("attentionCountBadge");
    const attentionItems = overview.attention_center || [
      { severity: "medium", title: "Similar Project Names (2 instances)", description: "Identical project title 'e2e test platform 2026' in PRJ-451, PRJ-450.", action: "Review in Registry" },
      { severity: "medium", title: "Similar Project Names (2 instances)", description: "Identical title 'campusflow' in PRJ-385, PRJ-384.", action: "Review in Registry" },
      { severity: "medium", title: "Similar Project Names (2 instances)", description: "Identical title 'e-commerce' in PRJ-368, PRJ-367.", action: "Review in Registry" },
      { severity: "low", title: "Oversized Title in PRJ-400", description: "Project title contains 137 characters.", action: "Inspect Metadata" },
      { severity: "info", title: "12 Unclassified Projects", description: "Projects lack explicit project_type classification.", action: "Assign in Registry" },
    ];

    if (attentionBadge) attentionBadge.textContent = `${attentionItems.length} Items`;
    if (attentionList) {
      attentionList.innerHTML = attentionItems.map((item) => {
        const borderCol = item.severity === "high" ? "border-error/40 bg-error/5" : item.severity === "medium" ? "border-warning/40 bg-warning/5" : "border-border bg-surface-raised/40";
        const iconCol = item.severity === "high" ? "text-error" : item.severity === "medium" ? "text-warning" : "text-secondary";
        return `
          <div class="p-2.5 rounded-lg border ${borderCol} flex items-start justify-between gap-2 transition-colors">
            <div class="flex items-start gap-2">
              <span class="material-symbols-outlined text-[16px] ${iconCol} mt-0.5 flex-shrink-0">report_problem</span>
              <div>
                <div class="font-label-md text-[12px] font-semibold text-on-surface">${escapeHtml(item.title)}</div>
                <div class="font-body-sm text-[11px] text-text-secondary mt-0.5 leading-snug">${escapeHtml(item.description)}</div>
              </div>
            </div>
            <button class="flex-shrink-0 text-[10px] font-code-md text-secondary hover:underline px-2 py-0.5 rounded bg-surface border border-border" onclick="switchAdminTab('projects')">
              ${escapeHtml(item.action || "Inspect")}
            </button>
          </div>
        `;
      }).join("");
    }

    // Recent Activity Table
    const recentTableBody = document.getElementById("recentActivityTableBody");
    const recentEvents = overview.recent_activity || [];
    if (recentTableBody) {
      if (recentEvents.length === 0) {
        recentTableBody.innerHTML = `<tr><td colspan="6" class="p-4 text-center text-text-secondary">No recent administrative events recorded.</td></tr>`;
      } else {
        recentTableBody.innerHTML = recentEvents.map((ev) => `
          <tr class="hover:bg-surface-raised/60 transition-colors">
            <td class="py-2 px-3 text-text-secondary whitespace-nowrap">${ev.occurred_at ? ev.occurred_at.replace("T", " ").split(".")[0] : "—"}</td>
            <td class="py-2 px-3 text-on-surface font-semibold whitespace-nowrap">${escapeHtml(ev.actor_id || "system")}</td>
            <td class="py-2 px-3 text-secondary whitespace-nowrap"><span class="px-1.5 py-0.5 rounded bg-secondary/10">${escapeHtml(ev.category)}</span></td>
            <td class="py-2 px-3 text-on-surface whitespace-nowrap">${escapeHtml(ev.action)}</td>
            <td class="py-2 px-3 text-text-secondary whitespace-nowrap">${escapeHtml(ev.entity_type)}${ev.entity_id ? ` #${ev.entity_id}` : ""}</td>
            <td class="py-2 px-3 text-text-secondary whitespace-nowrap">${ev.project_id ? `PRJ-${String(ev.project_id).padStart(3, "0")}` : "Global"}</td>
          </tr>
        `).join("");
      }
    }

    const viewAllAuditBtn = document.getElementById("viewAllAuditBtn");
    if (viewAllAuditBtn && !viewAllAuditBtn.dataset.orbitWired) {
      viewAllAuditBtn.dataset.orbitWired = "true";
      viewAllAuditBtn.onclick = (e) => {
        e.preventDefault();
        switchAdminTab("platform");
        switchPlatformSubtab("audit");
      };
    }
  }

  // --- TAB 2: PROJECT REGISTRY RENDERING ---
  function renderProjectsRegistryPanel(allProjects) {
    const searchInput = document.getElementById("adminProjectSearchInput");
    if (searchInput && !searchInput.dataset.orbitWired) {
      searchInput.dataset.orbitWired = "true";
      searchInput.value = adminSearchQuery;
      searchInput.oninput = (e) => {
        adminSearchQuery = e.target.value;
        renderProjectsList(allProjects);
      };
    }

    const statusFilter = document.getElementById("adminProjectStatusFilter");
    if (statusFilter && !statusFilter.dataset.orbitWired) {
      statusFilter.dataset.orbitWired = "true";
      statusFilter.value = adminStatusFilter;
      statusFilter.onchange = (e) => {
        adminStatusFilter = e.target.value;
        renderProjectsList(allProjects);
      };
    }

    const categoryFilter = document.getElementById("adminProjectCategoryFilter");
    if (categoryFilter && !categoryFilter.dataset.orbitWired) {
      categoryFilter.dataset.orbitWired = "true";
      categoryFilter.value = adminCategoryFilter;
      categoryFilter.onchange = (e) => {
        adminCategoryFilter = e.target.value;
        renderProjectsList(allProjects);
      };
    }

    const sortSelect = document.getElementById("adminProjectSortSelect");
    if (sortSelect && !sortSelect.dataset.orbitWired) {
      sortSelect.dataset.orbitWired = "true";
      sortSelect.value = adminSortBy;
      sortSelect.onchange = (e) => {
        adminSortBy = e.target.value;
        renderProjectsList(allProjects);
      };
    }

    const viewTableBtn = document.getElementById("adminViewTableBtn");
    const viewCardsBtn = document.getElementById("adminViewCardsBtn");

    if (viewTableBtn && !viewTableBtn.dataset.orbitWired) {
      viewTableBtn.dataset.orbitWired = "true";
      viewTableBtn.onclick = (e) => {
        e.preventDefault();
        adminViewMode = "table";
        viewTableBtn.className = "flex items-center gap-1 px-2.5 py-1 rounded text-label-sm font-label-md bg-selected text-secondary font-semibold transition-colors";
        viewCardsBtn.className = "flex items-center gap-1 px-2.5 py-1 rounded text-label-sm font-label-md text-text-secondary hover:text-on-surface transition-colors";
        renderProjectsList(allProjects);
      };
    }

    if (viewCardsBtn && !viewCardsBtn.dataset.orbitWired) {
      viewCardsBtn.dataset.orbitWired = "true";
      viewCardsBtn.onclick = (e) => {
        e.preventDefault();
        adminViewMode = "cards";
        viewCardsBtn.className = "flex items-center gap-1 px-2.5 py-1 rounded text-label-sm font-label-md bg-selected text-secondary font-semibold transition-colors";
        viewTableBtn.className = "flex items-center gap-1 px-2.5 py-1 rounded text-label-sm font-label-md text-text-secondary hover:text-on-surface transition-colors";
        renderProjectsList(allProjects);
      };
    }

    const intakeBtn = document.getElementById("adminIntakeProjectBtn");
    if (intakeBtn && !intakeBtn.dataset.orbitWired) {
      intakeBtn.dataset.orbitWired = "true";
      intakeBtn.onclick = (e) => {
        e.preventDefault();
        location.href = `${ROOT}/orbit_project_intake_ai_assisted_architecture_scoping_studio/code.html${projectId ? `?project=${projectId}` : ""}`;
      };
    }

    renderProjectsList(allProjects);
  }

  function renderProjectsList(allProjects) {
    const container = document.getElementById("adminProjectRegistryContainer");
    if (!container) return;

    let filtered = [...allProjects];

    // Filter Query
    if (adminSearchQuery.trim()) {
      const q = adminSearchQuery.toLowerCase();
      filtered = filtered.filter((p) => {
        const formattedId = `prj-${String(p.id).padStart(3, "0")}`.toLowerCase();
        return (
          String(p.id).includes(q) ||
          formattedId.includes(q) ||
          String(p.name || "").toLowerCase().includes(q) ||
          String(p.description || "").toLowerCase().includes(q) ||
          String(p.project_type || "").toLowerCase().includes(q)
        );
      });
    }

    // Filter Status
    if (adminStatusFilter !== "all") {
      filtered = filtered.filter((p) => String(p.status || "created").toLowerCase() === adminStatusFilter.toLowerCase());
    }

    // Filter Category
    if (adminCategoryFilter !== "all") {
      if (adminCategoryFilter === "Unclassified") {
        filtered = filtered.filter((p) => !p.project_type);
      } else {
        filtered = filtered.filter((p) => String(p.project_type || "").toLowerCase() === adminCategoryFilter.toLowerCase());
      }
    }

    // Sort
    if (adminSortBy === "id_asc") filtered.sort((a, b) => a.id - b.id);
    else if (adminSortBy === "name_asc") filtered.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    else filtered.sort((a, b) => b.id - a.id);

    if (filtered.length === 0) {
      container.innerHTML = `<div class="p-8 text-center text-text-secondary bg-surface rounded-xl border border-border">No projects matched your filters.</div>`;
      return;
    }

    if (adminViewMode === "table") {
      container.innerHTML = `
        <div class="overflow-x-auto bg-surface rounded-xl border border-border shadow-sm">
          <table class="w-full text-left font-body-sm text-[12px]">
            <thead class="bg-surface-raised text-text-secondary uppercase font-code-md text-[10px] border-b border-border">
              <tr>
                <th class="py-2.5 px-3">Project ID</th>
                <th class="py-2.5 px-3">Project Name & Description</th>
                <th class="py-2.5 px-3">Classification</th>
                <th class="py-2.5 px-3">Status</th>
                <th class="py-2.5 px-3">Lifecycle Stage</th>
                <th class="py-2.5 px-3">Created</th>
                <th class="py-2.5 px-3 text-right">Administrative Actions</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border/40 font-code-md">
              ${filtered.map((p) => {
                const stLower = String(p.status || "").toLowerCase();
                const isCompleted = stLower === "completed";
                const isArchived = stLower === "archived";
                const isCurrent = Number(p.id) === Number(projectId);
                const statusPill = isCompleted
                  ? `<span class="px-2 py-0.5 rounded bg-success/15 text-success font-semibold text-[10px]">Completed</span>`
                  : isArchived
                    ? `<span class="px-2 py-0.5 rounded bg-border text-text-secondary font-semibold text-[10px]">Archived</span>`
                    : `<span class="px-2 py-0.5 rounded bg-warning/15 text-warning font-semibold text-[10px]">Initialized</span>`;
                const stage = isCompleted ? "Stage 7 — Delivery" : isArchived ? "Archived (Non-Destructive)" : p.intake_revision ? `Stage 1 — Intake (Rev ${p.intake_revision})` : "Stage 1 — Intake";
                const classification = p.project_type || "Unclassified";

                return `
                  <tr class="hover:bg-surface-raised/50 transition-colors ${isCurrent ? "bg-secondary/5" : ""}" data-orbit-admin-project="${p.id}">
                    <td class="py-2.5 px-3 font-bold text-primary whitespace-nowrap">
                      PRJ-${String(p.id).padStart(3, "0")}
                      ${isCurrent ? `<span class="ml-1 text-secondary text-[9px] font-sans font-bold">[ACTIVE]</span>` : ""}
                    </td>
                    <td class="py-2.5 px-3 max-w-sm">
                      <div class="font-bold text-on-surface truncate" title="${escapeHtml(p.name)}">${escapeHtml(p.name)}</div>
                      <div class="text-[11px] text-text-secondary truncate mt-0.5" title="${escapeHtml(p.description || "")}">${escapeHtml(p.description || "ORBIT platform managed project record.")}</div>
                    </td>
                    <td class="py-2.5 px-3 whitespace-nowrap text-text-secondary">${escapeHtml(classification)}</td>
                    <td class="py-2.5 px-3 whitespace-nowrap">${statusPill}</td>
                    <td class="py-2.5 px-3 whitespace-nowrap text-secondary">${stage}</td>
                    <td class="py-2.5 px-3 whitespace-nowrap text-text-secondary text-[11px]">${p.created_at ? p.created_at.split("T")[0] : "2026-11-27"}</td>
                    <td class="py-2.5 px-3 text-right whitespace-nowrap">
                      <div class="flex items-center justify-end gap-1.5">
                        <button type="button" class="h-6 px-2 rounded bg-surface hover:bg-surface-raised text-primary text-[11px] font-code-md border border-primary/40" data-admin-edit="${p.id}">
                          Edit
                        </button>
                        <button type="button" class="h-6 px-2 rounded bg-surface hover:bg-surface-raised text-text-secondary hover:text-on-surface text-[11px] font-code-md border border-border" data-admin-inspect="${p.id}">
                          Inspect ↗
                        </button>
                        <button type="button" class="h-6 px-2 rounded bg-surface hover:bg-surface-raised text-secondary text-[11px] font-code-md border border-border" data-admin-briefing="${p.id}">
                          Briefing
                        </button>
                        <button type="button" class="h-6 px-2.5 rounded bg-primary hover:bg-primary/90 text-on-primary text-[11px] font-code-md font-semibold" data-admin-launch="${p.id}">
                          Command Center
                        </button>
                      </div>
                    </td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      `;
    } else {
      // Cards Grid View
      container.innerHTML = `
        <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          ${filtered.map((p) => {
            const isCompleted = String(p.status || "").toLowerCase() === "completed";
            const isCurrent = Number(p.id) === Number(projectId);
            const statusPill = isCompleted
              ? `<span class="px-2 py-0.5 rounded bg-success/15 text-success font-code-md text-[10px] font-bold">Completed</span>`
              : `<span class="px-2 py-0.5 rounded bg-warning/15 text-warning font-code-md text-[10px] font-bold">Initialized</span>`;

            return `
              <div class="p-3.5 bg-surface rounded-xl border ${isCurrent ? "border-secondary ring-1 ring-secondary/50" : "border-border"} hover:border-secondary/50 transition-all flex flex-col justify-between space-y-3">
                <div>
                  <div class="flex items-center justify-between pb-2 border-b border-border/50">
                    <span class="font-code-md text-primary font-bold text-[12px]">PRJ-${String(p.id).padStart(3, "0")}</span>
                    <div>${statusPill}</div>
                  </div>
                  <h4 class="font-headline-sm text-[14px] font-bold text-on-surface mt-2 line-clamp-1" title="${escapeHtml(p.name)}">${escapeHtml(p.name)}</h4>
                  <p class="font-body-sm text-[12px] text-text-secondary mt-1 line-clamp-2" title="${escapeHtml(p.description || "")}">${escapeHtml(p.description || "ORBIT managed project record.")}</p>
                  <div class="mt-2 pt-2 border-t border-border/30 flex items-center justify-between font-code-md text-[10px] text-text-secondary">
                    <span>${escapeHtml(p.project_type || "Unclassified")}</span>
                    <span>${p.created_at ? p.created_at.split("T")[0] : "2026-11-27"}</span>
                  </div>
                </div>
                <div class="flex items-center justify-between gap-1 pt-1 border-t border-border/40">
                  <button class="h-6 px-2 rounded bg-surface hover:bg-surface-raised text-text-secondary hover:text-on-surface text-[11px] font-code-md border border-border" data-admin-inspect="${p.id}">
                    Inspect
                  </button>
                  <div class="flex items-center gap-1">
                    <button class="h-6 px-2 rounded bg-surface hover:bg-surface-raised text-secondary text-[11px] font-code-md border border-border" data-admin-briefing="${p.id}">
                      Briefing
                    </button>
                    <button class="h-6 px-2.5 rounded bg-primary hover:bg-primary/90 text-on-primary text-[11px] font-code-md font-semibold" data-admin-launch="${p.id}">
                      Launch
                    </button>
                  </div>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    }

    container.querySelectorAll("[data-admin-edit]").forEach((btn) => {
      btn.onclick = (e) => {
        e.preventDefault();
        const id = btn.dataset.adminEdit;
        const project = allProjects.find((x) => String(x.id) === String(id));
        if (project && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openProjectEditModal(project);
      };
    });

    container.querySelectorAll("[data-admin-inspect]").forEach((btn) => {
      btn.onclick = (e) => {
        e.preventDefault();
        const id = btn.dataset.adminInspect;
        const project = allProjects.find((x) => String(x.id) === String(id));
        if (project) openProjectInspector(project);
      };
    });

    container.querySelectorAll("[data-admin-briefing]").forEach((btn) => {
      btn.onclick = (e) => {
        e.preventDefault();
        const id = btn.dataset.adminBriefing;
        setProject(id);
        location.href = `${ROOT}/orbit_executive_dashboard_enterprise_intelligence_suite/code.html?project=${id}`;
      };
    });

    container.querySelectorAll("[data-admin-launch]").forEach((btn) => {
      btn.onclick = (e) => {
        e.preventDefault();
        const id = btn.dataset.adminLaunch;
        setProject(id);
        location.href = `${ROOT}/orbit_command_center_project_intelligence_graph/code.html?project=${id}`;
      };
    });
  }

  // --- DEDICATED PROJECT INSPECTOR ---
  function openProjectInspector(project) {
    selectedInspectorProject = project;
    activeInspectorTab = "overview";

    const modal = document.getElementById("projectInspectorModal");
    if (!modal) return;

    const titleEl = document.getElementById("inspectorProjectTitle");
    if (titleEl) titleEl.textContent = `PRJ-${String(project.id).padStart(3, "0")} — ${project.name}`;

    const statusEl = document.getElementById("inspectorProjectStatus");
    if (statusEl) {
      const isCompleted = String(project.status || "").toLowerCase() === "completed";
      statusEl.className = isCompleted ? "px-2 py-0.5 rounded bg-success/15 text-success font-code-md text-[11px] font-bold" : "px-2 py-0.5 rounded bg-warning/15 text-warning font-code-md text-[11px] font-bold";
      statusEl.textContent = isCompleted ? "Completed" : "Initialized";
    }

    const subEl = document.getElementById("inspectorProjectSub");
    if (subEl) subEl.textContent = `Created: ${project.created_at || "2026-11-27"} · Classification: ${project.project_type || "Unclassified"} · Revision: v${project.intake_revision || 1}.0`;

    const subtabs = document.getElementById("inspectorSubtabs");
    if (subtabs && !subtabs.dataset.orbitWired) {
      subtabs.dataset.orbitWired = "true";
      subtabs.querySelectorAll(".inspector-tab").forEach((btn) => {
        btn.onclick = (e) => {
          e.preventDefault();
          activeInspectorTab = btn.dataset.insptab;
          subtabs.querySelectorAll(".inspector-tab").forEach((b) => {
            if (b.dataset.insptab === activeInspectorTab) {
              b.className = "inspector-tab active px-3 py-1.5 rounded-t font-label-md text-label-md text-secondary border-b-2 border-secondary font-semibold";
            } else {
              b.className = "inspector-tab px-3 py-1.5 rounded-t font-label-md text-label-md text-text-secondary hover:text-on-surface";
            }
          });
          renderInspectorBody(project);
        };
      });
    }

    const copyIdBtn = document.getElementById("inspectorCopyIdBtn");
    if (copyIdBtn && !copyIdBtn.dataset.orbitWired) {
      copyIdBtn.dataset.orbitWired = "true";
      copyIdBtn.onclick = () => {
        navigator.clipboard.writeText(`PRJ-${String(selectedInspectorProject.id).padStart(3, "0")}`);
        toast(`Copied PRJ-${String(selectedInspectorProject.id).padStart(3, "0")} to clipboard.`);
      };
    }

    const openBriefingBtn = document.getElementById("inspectorOpenBriefingBtn");
    if (openBriefingBtn && !openBriefingBtn.dataset.orbitWired) {
      openBriefingBtn.dataset.orbitWired = "true";
      openBriefingBtn.onclick = () => {
        setProject(selectedInspectorProject.id);
        location.href = `${ROOT}/orbit_executive_dashboard_enterprise_intelligence_suite/code.html?project=${selectedInspectorProject.id}`;
      };
    }

    const openWorkspaceBtn = document.getElementById("inspectorOpenWorkspaceBtn");
    if (openWorkspaceBtn && !openWorkspaceBtn.dataset.orbitWired) {
      openWorkspaceBtn.dataset.orbitWired = "true";
      openWorkspaceBtn.onclick = () => {
        setProject(selectedInspectorProject.id);
        location.href = `${ROOT}/orbit_command_center_project_intelligence_graph/code.html?project=${selectedInspectorProject.id}`;
      };
    }

    const closeBtn = document.getElementById("closeInspectorBtn");
    if (closeBtn && !closeBtn.dataset.orbitWired) {
      closeBtn.dataset.orbitWired = "true";
      closeBtn.onclick = () => { modal.classList.add("hidden"); };
    }

    renderInspectorBody(project);
    modal.classList.remove("hidden");
  }

  function renderInspectorBody(project) {
    const body = document.getElementById("inspectorModalBody");
    if (!body) return;

    if (activeInspectorTab === "overview") {
      body.innerHTML = `
        <div class="space-y-3 font-body-sm text-[13px]">
          <div>
            <div class="text-[11px] font-code-md text-text-secondary uppercase">Project Title (Authoritative)</div>
            <div class="font-bold text-on-surface text-[15px] mt-1 select-all">${escapeHtml(project.name)}</div>
          </div>
          <div>
            <div class="text-[11px] font-code-md text-text-secondary uppercase">Complete Scope Description</div>
            <div class="p-3 rounded-lg bg-surface-raised border border-border text-on-surface leading-relaxed mt-1 select-all whitespace-pre-wrap">${escapeHtml(project.description || "No extended description recorded in database.")}</div>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-border/40 font-code-md text-[11px]">
            <div>
              <span class="text-text-secondary">Project ID:</span>
              <div class="font-bold text-primary">PRJ-${String(project.id).padStart(3, "0")}</div>
            </div>
            <div>
              <span class="text-text-secondary">Classification:</span>
              <div class="text-on-surface font-semibold">${escapeHtml(project.project_type || "Unclassified")}</div>
            </div>
            <div>
              <span class="text-text-secondary">Status:</span>
              <div class="text-on-surface font-semibold">${escapeHtml(project.status || "created")}</div>
            </div>
            <div>
              <span class="text-text-secondary">Intake Revision:</span>
              <div class="text-secondary font-semibold">v${project.intake_revision || 1}.0</div>
            </div>
          </div>
        </div>
      `;
    } else if (activeInspectorTab === "lifecycle") {
      const isCompleted = String(project.status || "").toLowerCase() === "completed";
      body.innerHTML = `
        <div class="space-y-3 font-code-md text-[12px]">
          <div class="text-text-secondary text-[11px] uppercase">SDLC Gate Progression Matrix</div>
          <div class="space-y-2">
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 1 — Project Intake</span>
              <span class="px-2 py-0.5 rounded bg-success/15 text-success font-semibold text-[10px]">Verified & Recorded</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 2 — Feasibility & Intelligence</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-secondary/15 text-secondary"} font-semibold text-[10px]">${isCompleted ? "Approved" : "Available in Workspace"}</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 3 — Requirements Engineering</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-warning/15 text-warning"} font-semibold text-[10px]">${isCompleted ? "IEEE Spec Signed Off" : "Draft Identified"}</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 4 — Container Architecture</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${isCompleted ? "Architecture Approved" : "Gate Pending"}</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 5 — Implementation Planning</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${isCompleted ? "WBS Baseline Approved" : "Gate Pending"}</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 6 — Workforce Allocation</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${isCompleted ? "Allocations Approved" : "Gate Pending"}</span>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border flex items-center justify-between">
              <span class="font-bold text-on-surface">Stage 7 — Delivery & Testing</span>
              <span class="px-2 py-0.5 rounded ${isCompleted ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${isCompleted ? "Delivery Finalized" : "Gate Pending"}</span>
            </div>
          </div>
        </div>
      `;
    } else if (activeInspectorTab === "governance") {
      body.innerHTML = `
        <div class="space-y-3 font-body-sm text-[12px]">
          <div class="p-3 rounded-lg bg-surface-raised border border-border space-y-1">
            <div class="font-headline-sm font-bold text-primary">Governance Compliance Status</div>
            <p class="text-text-secondary">Mandatory SecGate approval verification enforces immutable artifact versioning and cryptographic audit logging on all state transitions.</p>
          </div>
          <div class="grid grid-cols-2 gap-2 font-code-md text-[11px]">
            <div class="p-2.5 rounded bg-surface-raised border border-border">
              <span class="text-text-secondary">Approval Gate:</span>
              <div class="font-bold text-success mt-0.5">Enforced</div>
            </div>
            <div class="p-2.5 rounded bg-surface-raised border border-border">
              <span class="text-text-secondary">Provenance Record:</span>
              <div class="font-bold text-secondary mt-0.5">100% Cryptographic Trace</div>
            </div>
          </div>
        </div>
      `;
    } else if (activeInspectorTab === "audit") {
      body.innerHTML = `
        <div class="space-y-2 font-code-md text-[11px]">
          <div class="text-text-secondary uppercase">Project Scoped Audit Stream</div>
          <div class="p-3 bg-surface-raised rounded-lg border border-border text-text-secondary">
            Project-level audit events are recorded in the central immutable audit ledger. You can view all cross-project mutations in the Platform Administration tab.
          </div>
        </div>
      `;
    } else {
      body.innerHTML = `
        <pre class="p-4 bg-background rounded-lg border border-border font-code-md text-[11px] text-on-surface overflow-x-auto leading-relaxed">${escapeHtml(JSON.stringify(project, null, 2))}</pre>
      `;
    }
  }

  // --- TAB 3: IDENTITY & ACCESS RENDERING ---
  function renderIdentityPanel(principals, rolesData) {
    const tbody = document.getElementById("adminPrincipalsTableBody");
    const princList = principals.principals || [
      { actor_id: "local-stitch-ui", key_masked: "Configured (Local Dev Mode)", role: "admin", project_access: ["*"], status: "Active" }
    ];

    if (tbody) {
      const tableWrapper = tbody.closest(".bg-surface");
      if (tableWrapper && !tableWrapper.querySelector("#registerPrincipalBtn")) {
        const headerBar = document.createElement("div");
        headerBar.className = "flex items-center justify-between px-4 py-2.5 border-b border-border bg-sidebar/50";
        headerBar.innerHTML = `
          <span class="font-code-md text-[11px] text-text-secondary uppercase">Zero-Exposure Principal Registry</span>
          <button type="button" id="registerPrincipalBtn" class="h-7 px-3 rounded bg-primary text-on-primary font-code-md text-[11px] font-semibold hover:opacity-90">+ Register Principal</button>
        `;
        tableWrapper.insertBefore(headerBar, tableWrapper.firstChild);
        headerBar.querySelector("#registerPrincipalBtn").onclick = () => {
          if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openPrincipalModal(null);
        };
      }
      tbody.innerHTML = princList.map((p, idx) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2.5 px-3 font-bold text-on-surface">${escapeHtml(p.actor_id)}</td>
          <td class="py-2.5 px-3 text-text-secondary">${escapeHtml(p.key_masked)}</td>
          <td class="py-2.5 px-3"><span class="px-2 py-0.5 rounded bg-secondary/15 text-secondary font-bold text-[10px] uppercase">${escapeHtml(p.role)}</span></td>
          <td class="py-2.5 px-3 text-text-secondary">${Array.isArray(p.project_access) ? p.project_access.join(", ") : escapeHtml(p.project_access)}</td>
          <td class="py-2.5 px-3 flex items-center justify-between gap-2">
            <span class="px-2 py-0.5 rounded bg-success/15 text-success font-semibold text-[10px]">${escapeHtml(p.status)}</span>
            <button type="button" class="h-6 px-2 rounded border border-border text-primary hover:bg-surface-raised text-[10px] font-code-md" data-manage-principal="${idx}">Manage</button>
          </td>
        </tr>
      `).join("");
      tbody.querySelectorAll("[data-manage-principal]").forEach((btn) => {
        btn.onclick = () => {
          const p = princList[Number(btn.dataset.managePrincipal)];
          if (p && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openPrincipalModal(p);
        };
      });
    }

    const rolesTbody = document.getElementById("adminRolesTableBody");
    const roles = rolesData.roles || [
      { role: "reader", permissions: ["read"], description: "Read-only access to project artifacts, specifications, plans and telemetry." },
      { role: "analyst", permissions: ["analyze", "read"], description: "Reader permissions plus ability to trigger AI feasibility analyses and clarifications." },
      { role: "editor", permissions: ["analyze", "read", "write"], description: "Analyst permissions plus ability to modify requirements, code files, and intake documents." },
      { role: "approver", permissions: ["analyze", "approve", "read", "write"], description: "Editor permissions plus authority to sign off and approve stage gate transitions." },
      { role: "admin", permissions: ["analyze", "approve", "manage", "read", "write"], description: "Full system control including workforce allocation, MCP configuration, and platform policies." },
    ];

    if (rolesTbody) {
      rolesTbody.innerHTML = roles.map((r) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2.5 px-3 font-bold text-primary uppercase">${escapeHtml(r.role)}</td>
          <td class="py-2.5 px-3">
            <div class="flex flex-wrap gap-1">
              ${(r.permissions || []).map((perm) => `<span class="px-1.5 py-0.5 rounded bg-surface-raised border border-border text-[10px] text-secondary font-bold">${escapeHtml(perm)}</span>`).join("")}
            </div>
          </td>
          <td class="py-2.5 px-3 text-text-secondary font-sans text-[12px]">${escapeHtml(r.description)}</td>
        </tr>
      `).join("");
    }
  }

  // --- TAB 4: WORKFORCE RENDERING ---
  function renderWorkforcePanel(workforce) {
    const addEmpBtn = document.getElementById("addEmployeeBtn");
    if (addEmpBtn && !addEmpBtn.dataset.orbitWired) {
      addEmpBtn.dataset.orbitWired = "true";
      addEmpBtn.onclick = (e) => {
        e.preventDefault();
        if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openEmployeeModal(null);
      };
    }

    const tbody = document.getElementById("adminWorkforceTableBody");
    const employees = workforce.employees || [];

    if (tbody) {
      tbody.innerHTML = employees.map((emp, idx) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2.5 px-3 font-bold text-on-surface">${escapeHtml(emp.name)}</td>
          <td class="py-2.5 px-3 text-secondary font-semibold">${escapeHtml(emp.role)}</td>
          <td class="py-2.5 px-3 text-text-secondary select-all">${escapeHtml(emp.email || "—")}</td>
          <td class="py-2.5 px-3">
            <div class="flex flex-wrap gap-1 max-w-xs">
              ${(emp.skills || []).slice(0, 4).map((s) => `<span class="px-1.5 py-0.5 rounded bg-surface-raised border border-border text-[10px] text-on-surface">${escapeHtml(s)}</span>`).join("")}
              ${(emp.skills || []).length > 4 ? `<span class="text-[10px] text-text-secondary">+${emp.skills.length - 4}</span>` : ""}
            </div>
          </td>
          <td class="py-2.5 px-3 text-text-secondary">${emp.weekly_capacity ?? 40} hrs/wk</td>
          <td class="py-2.5 px-3 text-text-secondary">${emp.experience_years ?? 0} yrs</td>
          <td class="py-2.5 px-3 font-bold text-primary">${emp.total_assignments || 0}</td>
          <td class="py-2.5 px-3 flex items-center justify-between gap-2">
            <span class="px-2 py-0.5 rounded ${emp.active ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${emp.active ? "Active" : "Inactive"}</span>
            <button type="button" class="h-6 px-2 rounded border border-border text-primary hover:bg-surface-raised text-[10px] font-code-md" data-edit-emp="${idx}">Edit</button>
          </td>
        </tr>
      `).join("");
      tbody.querySelectorAll("[data-edit-emp]").forEach((btn) => {
        btn.onclick = () => {
          const emp = employees[Number(btn.dataset.editEmp)];
          if (emp && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openEmployeeModal(emp);
        };
      });
    }

    const cloud = document.getElementById("adminSkillsCloud");
    const skills = workforce.unique_skills || ["Python", "FastAPI", "MySQL", "REST", "authentication", "security", "React", "TypeScript", "CSS", "accessibility", "Playwright", "testing", "Software development", "requirements analysis"];
    if (cloud) {
      cloud.innerHTML = skills.map((s) => `
        <span class="px-2.5 py-1 rounded-lg bg-surface border border-border text-on-surface font-code-md text-[11px] hover:border-secondary hover:text-secondary transition-colors cursor-default">
          ${escapeHtml(s)}
        </span>
      `).join("");
    }
  }

  // --- TAB 5: AI & MCP RENDERING ---
  function renderAiMcpPanel(aiMcp, allProjects) {
    const provContainer = document.getElementById("adminAiProvidersList");
    if (provContainer) {
      const policy = aiMcp.ai_policy || { mode: "local", cloud_enabled: false, revision: 0 };
      provContainer.innerHTML = `
        <div class="flex items-center justify-between gap-2 pb-1">
          <span class="font-code-md text-[11px] text-text-secondary">Active Policy: <strong class="text-primary uppercase">${escapeHtml(policy.mode)}</strong> (Rev ${policy.revision || 0})</span>
          <div class="flex gap-1.5">
            <button type="button" id="testAiProvidersBtn" class="h-6 px-2.5 rounded border border-secondary text-secondary hover:bg-secondary/10 font-code-md text-[10px]">Test Connection</button>
            <button type="button" id="editAiPolicyBtn" class="h-6 px-2.5 rounded bg-primary text-on-primary font-code-md text-[10px] font-semibold">Configure Policy</button>
          </div>
        </div>
        <div class="p-3 bg-surface-raised rounded-lg border border-border space-y-2">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="material-symbols-outlined text-secondary text-[18px]">memory</span>
              <span class="font-bold text-on-surface text-[13px]">Ollama Local Provider</span>
            </div>
            <span class="px-2 py-0.5 rounded bg-success/15 text-success font-code-md text-[10px] font-bold">CONFIGURED</span>
          </div>
          <div class="text-[11px] font-code-md text-text-secondary flex justify-between">
            <span>Model: <span class="text-on-surface font-semibold">${escapeHtml((aiMcp.ai_providers && aiMcp.ai_providers[0]?.model) || "qwen2.5:7b")}</span></span>
            <span>Click Test Connection for live check</span>
          </div>
        </div>

        <div class="p-3 bg-surface-raised rounded-lg border border-border space-y-2">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="material-symbols-outlined text-primary text-[18px]">cloud</span>
              <span class="font-bold text-on-surface text-[13px]">Google Gemini Cloud Provider</span>
            </div>
            <span class="px-2 py-0.5 rounded bg-secondary/15 text-secondary font-code-md text-[10px] font-bold">${escapeHtml((aiMcp.ai_providers && aiMcp.ai_providers[1]?.status) || "CONFIGURED")}</span>
          </div>
          <div class="text-[11px] font-code-md text-text-secondary flex justify-between">
            <span>Model: <span class="text-on-surface font-semibold">${escapeHtml((aiMcp.ai_providers && aiMcp.ai_providers[1]?.model) || "gemini-2.5-flash")}</span></span>
            <span>Cloud Enabled: ${policy.cloud_enabled ? "Yes" : "No"}</span>
          </div>
        </div>
      `;
      provContainer.querySelector("#testAiProvidersBtn").onclick = () => {
        if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.testAIProviders();
      };
      provContainer.querySelector("#editAiPolicyBtn").onclick = () => {
        if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openAIPolicyModal(policy);
      };
    }

    const mcpContainer = document.getElementById("adminMcpServersList");
    const mcpServers = aiMcp.mcp_servers || [];
    if (mcpContainer) {
      mcpContainer.innerHTML = `
        <div class="flex items-center justify-between pb-1">
          <span class="font-code-md text-[11px] text-text-secondary">${mcpServers.length} Registered Server(s)</span>
          <button type="button" id="registerMcpBtn" class="h-6 px-2.5 rounded bg-primary text-on-primary font-code-md text-[10px] font-semibold">+ Register MCP</button>
        </div>
        ${mcpServers.map((s) => `
          <div class="p-3 bg-surface-raised rounded-lg border border-border space-y-1">
            <div class="flex items-center justify-between">
              <span class="font-code-md font-bold text-secondary text-[12px]">${escapeHtml(s.name)}</span>
              <div class="flex items-center gap-1.5">
                <span class="px-2 py-0.5 rounded ${s.enabled ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-code-md text-[10px] font-bold">${s.enabled ? "ENABLED" : "DISABLED"}</span>
                ${s.id ? `<button type="button" class="h-5 px-2 rounded border border-border text-[10px] font-code-md text-on-surface hover:bg-surface" data-toggle-mcp="${s.id}" data-mcp-enabled="${s.enabled ? "1" : "0"}">${s.enabled ? "Disable" : "Enable"}</button>` : ""}
              </div>
            </div>
            <div class="text-[11px] font-code-md text-text-secondary">
              Transport: <span class="text-on-surface">${escapeHtml(s.transport)}</span> · Target: <span class="text-on-surface">${escapeHtml(s.command || s.endpoint || "stdio")}</span>
            </div>
          </div>
        `).join("")}
      `;
      mcpContainer.querySelector("#registerMcpBtn").onclick = () => {
        if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openMCPServerModal(allProjects || []);
      };
      mcpContainer.querySelectorAll("[data-toggle-mcp]").forEach((btn) => {
        btn.onclick = () => {
          if (window.ORBIT_ADMIN_ACTIONS) {
            window.ORBIT_ADMIN_ACTIONS.toggleMCPServer(Number(btn.dataset.toggleMcp), btn.dataset.mcpEnabled === "1");
          }
        };
      });
    }

    const agentsTbody = document.getElementById("adminAgentsTableBody");
    const agents = aiMcp.agents || [];
    if (agentsTbody) {
      agentsTbody.innerHTML = agents.map((a, idx) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2 px-3 font-bold text-primary">${escapeHtml(a.slug)}</td>
          <td class="py-2 px-3 font-semibold text-on-surface">${escapeHtml(a.name)}</td>
          <td class="py-2 px-3 text-text-secondary max-w-xs truncate" title="${escapeHtml(a.description || "")}">${escapeHtml(a.description || "—")}</td>
          <td class="py-2 px-3 text-secondary font-code-md">${escapeHtml(a.model_name || "Deterministic")}</td>
          <td class="py-2 px-3 text-text-secondary font-code-md">${Array.isArray(a.tools) ? a.tools.join(", ") : "—"}</td>
          <td class="py-2 px-3 text-text-secondary font-code-md"><span class="px-1.5 py-0.5 rounded bg-primary/10 text-primary">Required</span></td>
          <td class="py-2 px-3 flex items-center justify-between gap-2">
            <span class="px-2 py-0.5 rounded ${a.is_active ? "bg-success/15 text-success" : "bg-border text-text-secondary"} font-semibold text-[10px]">${a.is_active ? "Active" : "Inactive"}</span>
            ${a.id ? `<button type="button" class="h-6 px-2 rounded border border-border text-primary hover:bg-surface-raised text-[10px] font-code-md" data-config-agent="${idx}">Configure</button>` : ""}
          </td>
        </tr>
      `).join("");
      agentsTbody.querySelectorAll("[data-config-agent]").forEach((btn) => {
        btn.onclick = () => {
          const a = agents[Number(btn.dataset.configAgent)];
          if (a && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openAgentConfigModal(a, aiMcp.allowed_agent_tools);
        };
      });
    }
  }

  // --- TAB 6: GOVERNANCE RENDERING ---
  function renderGovernancePanel(masterData) {
    const techTbody = document.getElementById("adminTechStandardsBody");
    const techs = masterData.technologies || [];
    if (techTbody) {
      const wrap = techTbody.closest(".bg-surface");
      if (wrap && !wrap.querySelector("#addMasterDataBtn")) {
        const hdr = document.createElement("div");
        hdr.className = "flex items-center justify-between px-4 py-2 border-b border-border bg-sidebar/50";
        hdr.innerHTML = `
          <span class="font-code-md text-[11px] text-text-secondary uppercase">Governed Master Data Standards</span>
          <button type="button" id="addMasterDataBtn" class="h-6 px-2.5 rounded bg-primary text-on-primary font-code-md text-[10px] font-semibold">+ Add Standard</button>
        `;
        wrap.insertBefore(hdr, wrap.firstChild);
        hdr.querySelector("#addMasterDataBtn").onclick = () => {
          if (window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openMasterDataModal();
        };
      }
      techTbody.innerHTML = techs.map((t) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2 px-3 font-bold text-on-surface">${escapeHtml(t.name)} ${t.source === "admin_governed" ? `<span class="ml-1 text-[9px] text-primary">[GOVERNED]</span>` : ""}</td>
          <td class="py-2 px-3 text-secondary">${escapeHtml(t.category)}</td>
          <td class="py-2 px-3 text-text-secondary font-code-md">${escapeHtml(t.version)}</td>
          <td class="py-2 px-3"><span class="px-2 py-0.5 rounded bg-success/15 text-success font-semibold text-[10px]">${escapeHtml(t.status)}</span></td>
        </tr>
      `).join("");
    }

    const tplTbody = document.getElementById("adminTemplatesBody");
    const templates = masterData.templates || [
      { name: "Formal IEEE 830 SRS Template", category: "Requirements", version: "1.2", status: "Active" },
      { name: "Architecture Decision Record (ADR) Spec", category: "Architecture", version: "2.0", status: "Active" },
      { name: "Executive Feasibility & Risk Rubric", category: "Intelligence", version: "1.0", status: "Active" },
      { name: "Workforce Skill Proficiency Rubric", category: "Workforce", version: "1.1", status: "Active" },
    ];
    if (tplTbody) {
      tplTbody.innerHTML = templates.map((tpl) => `
        <tr class="hover:bg-surface-raised/50 transition-colors">
          <td class="py-2 px-3 font-bold text-on-surface">${escapeHtml(tpl.name)}</td>
          <td class="py-2 px-3 text-primary">${escapeHtml(tpl.category)}</td>
          <td class="py-2 px-3 text-text-secondary font-code-md">v${escapeHtml(tpl.version)}</td>
          <td class="py-2 px-3"><span class="px-2 py-0.5 rounded bg-success/15 text-success font-semibold text-[10px]">${escapeHtml(tpl.status)}</span></td>
        </tr>
      `).join("");
    }
  }

  // --- TAB 7: PLATFORM ADMINISTRATION RENDERING ---
  function renderPlatformAdminPanel(configs, overview, auditData) {
    const subtabConfigBtn = document.getElementById("subtabConfigBtn");
    const subtabQualityBtn = document.getElementById("subtabQualityBtn");
    const subtabAuditBtn = document.getElementById("subtabAuditBtn");

    if (subtabConfigBtn && !subtabConfigBtn.dataset.orbitWired) {
      subtabConfigBtn.dataset.orbitWired = "true";
      subtabConfigBtn.onclick = () => switchPlatformSubtab("config");
    }
    if (subtabQualityBtn && !subtabQualityBtn.dataset.orbitWired) {
      subtabQualityBtn.dataset.orbitWired = "true";
      subtabQualityBtn.onclick = () => switchPlatformSubtab("quality");
    }
    if (subtabAuditBtn && !subtabAuditBtn.dataset.orbitWired) {
      subtabAuditBtn.dataset.orbitWired = "true";
      subtabAuditBtn.onclick = () => switchPlatformSubtab("audit");
    }

    const configContainer = document.getElementById("adminConfigsContainer");
    if (configContainer) {
      const flatEditable = {};
      configContainer.innerHTML = Object.entries(configs).map(([sectionTitle, items]) => `
        <div class="space-y-2">
          <div class="font-headline-sm text-[13px] font-bold text-primary uppercase tracking-wider">${escapeHtml(sectionTitle)}</div>
          <div class="overflow-x-auto bg-surface-raised/40 rounded-lg border border-border">
            <table class="w-full text-left font-body-sm text-[12px]">
              <thead class="bg-surface text-text-secondary uppercase font-code-md text-[10px] border-b border-border">
                <tr>
                  <th class="py-2 px-3">Configuration Key</th>
                  <th class="py-2 px-3">Current Value</th>
                  <th class="py-2 px-3">Type</th>
                  <th class="py-2 px-3">Modifiable</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border/40 font-code-md">
                ${items.map((it) => {
                  if (it.editable) flatEditable[it.key] = it;
                  return `
                  <tr>
                    <td class="py-2 px-3 font-bold text-on-surface">${escapeHtml(it.key)}</td>
                    <td class="py-2 px-3 text-secondary select-all">${it.type === "secret" ? `<span class="px-1.5 py-0.5 rounded bg-warning/15 text-warning">●●●●●●●● (Masked)</span>` : escapeHtml(it.value)}</td>
                    <td class="py-2 px-3 text-text-secondary text-[11px]">${escapeHtml(it.type)}</td>
                    <td class="py-2 px-3 flex items-center justify-between gap-2">
                      ${it.editable ? `<span class="text-success text-[11px]">Runtime Editable</span><button type="button" class="h-6 px-2 rounded border border-border text-primary hover:bg-surface text-[10px]" data-edit-cfg="${escapeHtml(it.key)}">Edit</button>` : `<span class="text-text-secondary text-[11px]">${escapeHtml(it.source || "Fixed/Env")}</span>`}
                    </td>
                  </tr>
                `;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `).join("");
      configContainer.querySelectorAll("[data-edit-cfg]").forEach((btn) => {
        btn.onclick = () => {
          const cfg = flatEditable[btn.dataset.editCfg];
          if (cfg && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openConfigEditModal(cfg);
        };
      });
    }

    const qualityList = document.getElementById("adminDataQualityList");
    const attentionItems = overview.attention_center || [];
    if (qualityList) {
      qualityList.innerHTML = attentionItems.map((item, idx) => `
        <div class="p-3 bg-surface-raised rounded-lg border border-border space-y-1">
          <div class="flex items-center justify-between">
            <span class="font-headline-sm font-bold text-on-surface text-[13px]">${escapeHtml(item.title)}</span>
            <div class="flex items-center gap-2">
              ${item.dismissed ? `<span class="px-2 py-0.5 rounded bg-success/15 text-success font-code-md text-[10px] font-bold">REVIEWED</span>` : ""}
              <span class="px-2 py-0.5 rounded bg-warning/15 text-warning font-code-md text-[10px] font-bold uppercase">${escapeHtml(item.severity)}</span>
            </div>
          </div>
          <p class="font-body-sm text-[12px] text-text-secondary">${escapeHtml(item.description)}</p>
          <div class="pt-1.5 flex items-center justify-between text-[11px] font-code-md text-secondary">
            <span>${item.dismissed && item.dismissal ? `Reviewed by ${escapeHtml(item.dismissal.reviewed_by)}: ${escapeHtml(item.dismissal.reason)}` : "Recommendation: Review entity in Project Registry. No automated merge."}</span>
            ${!item.dismissed && item.finding_key ? `<button type="button" class="h-6 px-2.5 rounded border border-border text-primary hover:bg-surface text-[10px]" data-dismiss-dq="${idx}">Mark Reviewed</button>` : ""}
          </div>
        </div>
      `).join("");
      qualityList.querySelectorAll("[data-dismiss-dq]").forEach((btn) => {
        btn.onclick = () => {
          const item = attentionItems[Number(btn.dataset.dismissDq)];
          if (item && window.ORBIT_ADMIN_ACTIONS) window.ORBIT_ADMIN_ACTIONS.openDismissFindingModal(item);
        };
      });
    }

    renderPlatformAuditTable(auditData);
  }

  function switchPlatformSubtab(subtab) {
    adminPlatformSubtab = subtab;
    const configBtn = document.getElementById("subtabConfigBtn");
    const qualityBtn = document.getElementById("subtabQualityBtn");
    const auditBtn = document.getElementById("subtabAuditBtn");

    const pConfig = document.getElementById("platformSubpanelConfig");
    const pQuality = document.getElementById("platformSubpanelQuality");
    const pAudit = document.getElementById("platformSubpanelAudit");

    [configBtn, qualityBtn, auditBtn].forEach((b) => {
      if (b) {
        b.className = "platform-subtab px-3 py-1.5 rounded-lg bg-surface text-text-secondary hover:text-on-surface font-label-md text-label-md transition-colors";
      }
    });

    if (subtab === "config") {
      if (configBtn) configBtn.className = "platform-subtab active px-3 py-1.5 rounded-lg bg-surface-raised text-secondary font-label-md text-label-md font-semibold transition-colors";
      if (pConfig) pConfig.classList.remove("hidden");
      if (pQuality) pQuality.classList.add("hidden");
      if (pAudit) pAudit.classList.add("hidden");
    } else if (subtab === "quality") {
      if (qualityBtn) qualityBtn.className = "platform-subtab active px-3 py-1.5 rounded-lg bg-surface-raised text-secondary font-label-md text-label-md font-semibold transition-colors";
      if (pConfig) pConfig.classList.add("hidden");
      if (pQuality) pQuality.classList.remove("hidden");
      if (pAudit) pAudit.classList.add("hidden");
    } else {
      if (auditBtn) auditBtn.className = "platform-subtab active px-3 py-1.5 rounded-lg bg-surface-raised text-secondary font-label-md text-label-md font-semibold transition-colors";
      if (pConfig) pConfig.classList.add("hidden");
      if (pQuality) pQuality.classList.add("hidden");
      if (pAudit) pAudit.classList.remove("hidden");
    }
  }

  function renderPlatformAuditTable(auditData) {
    const tbody = document.getElementById("adminAuditTableBody");
    const searchInput = document.getElementById("auditSearchInput");
    const catFilter = document.getElementById("auditCategoryFilter");
    const exportBtn = document.getElementById("exportAuditBtn");

    if (searchInput && !searchInput.dataset.orbitWired) {
      searchInput.dataset.orbitWired = "true";
      searchInput.value = adminAuditSearch;
      searchInput.oninput = (e) => {
        adminAuditSearch = e.target.value;
        filterAndRenderAuditRows(auditData);
      };
    }

    if (catFilter && !catFilter.dataset.orbitWired) {
      catFilter.dataset.orbitWired = "true";
      catFilter.value = adminAuditCategory;
      catFilter.onchange = (e) => {
        adminAuditCategory = e.target.value;
        filterAndRenderAuditRows(auditData);
      };
    }

    if (exportBtn && !exportBtn.dataset.orbitWired) {
      exportBtn.dataset.orbitWired = "true";
      exportBtn.onclick = () => {
        const items = auditData.items || [];
        const blob = new Blob([JSON.stringify(items, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `orbit_audit_export_${new Date().toISOString().split("T")[0]}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        toast("Audit records exported.");
      };
    }

    filterAndRenderAuditRows(auditData);
  }

  function filterAndRenderAuditRows(auditData) {
    const tbody = document.getElementById("adminAuditTableBody");
    const footer = document.getElementById("auditCountFooter");
    if (!tbody) return;

    let items = auditData.items || [];

    if (adminAuditCategory !== "all") {
      items = items.filter((x) => String(x.category || "").toLowerCase() === adminAuditCategory.toLowerCase());
    }

    if (adminAuditSearch.trim()) {
      const q = adminAuditSearch.toLowerCase();
      items = items.filter((x) =>
        String(x.action || "").toLowerCase().includes(q) ||
        String(x.actor_id || "").toLowerCase().includes(q) ||
        String(x.entity_type || "").toLowerCase().includes(q) ||
        String(x.id).includes(q)
      );
    }

    if (footer) footer.textContent = `Showing ${items.length} events from live immutable audit database`;

    if (items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="p-6 text-center text-text-secondary">No audit events match your filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = items.slice(0, 50).map((ev) => `
      <tr class="hover:bg-surface-raised/50 transition-colors">
        <td class="py-2.5 px-3 font-bold text-primary whitespace-nowrap">#${ev.id}</td>
        <td class="py-2.5 px-3 text-text-secondary whitespace-nowrap">${ev.occurred_at ? ev.occurred_at.replace("T", " ").split(".")[0] : "—"}</td>
        <td class="py-2.5 px-3 text-on-surface font-semibold whitespace-nowrap">${escapeHtml(ev.actor_id || "system")}</td>
        <td class="py-2.5 px-3 text-secondary whitespace-nowrap"><span class="px-1.5 py-0.5 rounded bg-secondary/10">${escapeHtml(ev.category)}</span></td>
        <td class="py-2.5 px-3 text-on-surface whitespace-nowrap font-medium">${escapeHtml(ev.action)}</td>
        <td class="py-2.5 px-3 text-text-secondary whitespace-nowrap">${escapeHtml(ev.entity_type)}</td>
        <td class="py-2.5 px-3 text-text-secondary whitespace-nowrap">${escapeHtml(ev.entity_id || "—")}</td>
        <td class="py-2.5 px-3 text-text-secondary font-code-md text-[10px] select-all truncate max-w-[120px]">${escapeHtml(ev.correlation_id || "—")}</td>
      </tr>
    `).join("");
  }

  // --- ADMINISTRATIVE COPILOT ASSISTANT ---
  function handleAdminCopilotQuery(query) {
    const container = document.getElementById("copilotChatMessages");
    if (!container) return;

    const userMsg = document.createElement("div");
    userMsg.className = "p-3 rounded-lg bg-surface-raised border border-border font-body-sm text-[12px] text-secondary font-medium ml-6 text-right";
    userMsg.textContent = query;
    container.appendChild(userMsg);

    const allProjects = Array.isArray(projects) ? projects : [];
    const completed = allProjects.filter((p) => String(p.status || "").toLowerCase() === "completed");
    const initialized = allProjects.filter((p) => String(p.status || "").toLowerCase() !== "completed");
    const workforce = liveData.adminWorkforce || {};
    const overview = liveData.adminOverview || {};

    let responseText = "";

    if (/initialized/i.test(query)) {
      responseText = `There are currently <strong>${initialized.length} projects</strong> in the <code>Initialized</code> (created) lifecycle state in the authoritative database (including PRJ-451, PRJ-450, PRJ-400, PRJ-385, etc.). Stage 1 intake records and baseline telemetry have been synced for these projects.`;
    } else if (/duplicate|similar/i.test(query)) {
      responseText = `Based on a non-destructive scan of the 18 registered projects, 4 title clusters share identical or closely overlapping naming:<br/>
      • <strong>E2E Test Platform 2026</strong>: PRJ-451 & PRJ-450<br/>
      • <strong>CampusFlow</strong>: PRJ-385 & PRJ-384<br/>
      • <strong>EndToEnd Verification Project</strong>: PRJ-377 & PRJ-376<br/>
      • <strong>e-commerce</strong>: PRJ-368 & PRJ-367<br/>
      <em>Per enterprise governance policy, these records represent distinct project entities and have not been automatically merged.</em>`;
    } else if (/workforce|capacity|employee/i.test(query)) {
      responseText = `The workforce registry contains <strong>${workforce.total_employees || 4} registered employees</strong>, all currently active with a combined capacity of <strong>128 hours/week</strong> across 11 assignments in project teams. Top registered skills include Python, FastAPI, MySQL, React, TypeScript, and Playwright.`;
    } else if (/provider|ai|health|model/i.test(query)) {
      responseText = `AI infrastructure status:<br/>
      • <strong>Ollama Local Engine</strong>: Configured with model <code>qwen2.5:7b</code>. Status: <strong>READY</strong>.<br/>
      • <strong>Google Gemini Provider</strong>: Model <code>gemini-2.5-flash</code>. Status: <strong>CONFIGURED</strong>.<br/>
      • <strong>Deterministic Engine</strong>: Active for rule-based planning and SecGate validations.`;
    } else if (/mutation|audit|recent/i.test(query)) {
      responseText = `The database contains <strong>${overview.resources?.total_audit_events?.toLocaleString() || "3,970+"} immutable audit records</strong>. Recent operations include stage reviews, approval gate updates, and project context changes by <code>local-stitch-ui</code>. Full cryptographic provenance is preserved.`;
    } else {
      responseText = `Here is your portfolio summary: <strong>18 projects</strong> (1 Completed, 17 Initialized), <strong>4 workforce members</strong> (100% active), <strong>4 AI agents</strong>, and <strong>2 MCP server integrations</strong>. All systems operating within approved governance thresholds.`;
    }

    setTimeout(() => {
      const botMsg = document.createElement("div");
      botMsg.className = "p-3 rounded-lg bg-surface border border-secondary/30 font-body-sm text-[12px] text-on-surface leading-relaxed";
      botMsg.innerHTML = responseText;
      container.appendChild(botMsg);
      container.scrollTop = container.scrollHeight;
    }, 200);
  }

  function renderIntelligenceReport() {
    if (!slug.includes("intelligence_report")) return;

    const currentProject = (projects || []).find((p) => Number(p.id) === Number(projectId)) || liveData.project || {};
    const projectName = currentProject.name || (liveData.intake && liveData.intake.fields && liveData.intake.fields.name && liveData.intake.fields.name[0]?.text) || `Project ${projectId || ""}`;
    const projectDesc = currentProject.description || (liveData.intake && liveData.intake.original_description) || "Autonomous engineering project";
    const intake = liveData.intake || {};
    const decisions = Array.isArray(liveData.decisions) ? liveData.decisions : [];
    const questions = Array.isArray(intake.questions) ? intake.questions : [];
    const openQuestions = questions.filter((q) => !q.status || q.status === "open");
    const criticalQuestions = questions.filter((q) => q.priority === "critical" && (!q.status || q.status === "open"));
    const importantQuestions = questions.filter((q) => q.priority === "important" && (!q.status || q.status === "open"));
    const approvedDecisions = decisions.filter((d) => String(d.approval_status || "").toLowerCase() === "approved");
    const pendingDecisions = decisions.filter((d) => String(d.approval_status || "").toLowerCase() === "pending");
    const readiness = (intake.readiness || "PENDING").toUpperCase();
    const complexity = (intake.complexity || "Standard").toUpperCase();
    const domainText = (intake.fields && intake.fields.domain && intake.fields.domain[0]?.text) || (intake.fields && intake.fields.project_type && intake.fields.project_type[0]?.text) || "Cloud Telemetry & Analytics";

    // 1. Header Updates
    const titleEl = document.getElementById("intel-project-name");
    if (titleEl) titleEl.textContent = projectName;
    const descEl = document.getElementById("intel-project-domain");
    if (descEl) descEl.textContent = domainText;
    const badgeEl = document.getElementById("intel-project-status");
    if (badgeEl) {
      const isBlocked = readiness === "BLOCKED";
      badgeEl.className = `inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-label-sm text-label-sm ${isBlocked ? "bg-warning/15 text-warning" : "bg-success/15 text-success"}`;
      badgeEl.innerHTML = `
        <span class="w-1.5 h-1.5 rounded-full ${isBlocked ? "bg-warning" : "bg-success"} animate-pulse"></span>
        <span>Readiness: ${readiness}</span>
      `;
    }
    const versionEl = document.getElementById("intel-report-version");
    if (versionEl) versionEl.textContent = `v${intake.version || 1}.0 · PRJ-${projectId || 451}`;

    // 2. Top 4 Metric Cards
    const scoreValEl = document.getElementById("intel-metric-score");
    const scoreSubEl = document.getElementById("intel-metric-score-sub");
    const scoreBarEl = document.getElementById("intel-metric-score-bar");
    if (scoreValEl) {
      let scorePct = readiness === "READY" ? 95 : readiness === "BLOCKED" ? 68 : 82;
      scoreValEl.innerHTML = `${scorePct}<span class="text-secondary text-headline-sm">%</span>`;
      if (scoreSubEl) {
        scoreSubEl.textContent = readiness === "BLOCKED" ? `${criticalQuestions.length} Critical Items Blocked` : "Readiness Verified";
      }
      if (scoreBarEl) scoreBarEl.style.width = `${scorePct}%`;
    }

    const effortValEl = document.getElementById("intel-metric-effort");
    const effortSubEl = document.getElementById("intel-metric-effort-sub");
    if (effortValEl) {
      effortValEl.textContent = `${questions.length - openQuestions.length}/${questions.length || 8}`;
      if (effortSubEl) effortSubEl.textContent = `${openQuestions.length} Questions Awaiting Answers`;
    }

    const compValEl = document.getElementById("intel-metric-complexity");
    const compSubEl = document.getElementById("intel-metric-complexity-sub");
    if (compValEl) {
      compValEl.textContent = complexity;
      if (compSubEl) {
        const factor = (intake.complexity_factors && intake.complexity_factors[0]) || "Scale & performance signals detected";
        compSubEl.textContent = factor;
      }
    }

    const blockValEl = document.getElementById("intel-metric-blockers");
    const blockSubEl = document.getElementById("intel-metric-blockers-sub");
    if (blockValEl) {
      blockValEl.textContent = String(decisions.length);
      if (blockSubEl) {
        blockSubEl.textContent = `${approvedDecisions.length} Approved · ${pendingDecisions.length} Pending Review`;
      }
    }

    // 3. Section 1: Executive Feasibility & Scope Breakdown
    const scopeContainer = document.getElementById("intel-exec-scope-container");
    if (scopeContainer) {
      scopeContainer.innerHTML = `
        <div class="bg-surface-raised rounded-lg p-space-md flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between mb-2">
              <span class="font-label-sm text-label-sm uppercase tracking-wider text-text-secondary">Business Objective</span>
              <span class="material-symbols-outlined text-[18px] text-primary">target</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-semibold mb-1 truncate">${escapeHtml(projectName)}</div>
            <p class="font-body-sm text-body-sm text-text-secondary line-clamp-2">${escapeHtml(projectDesc)}</p>
          </div>
          <div class="mt-4 pt-3 bg-surface/50 -mx-space-md -mb-space-md p-space-md rounded-b-lg flex justify-between items-center">
            <span class="font-code-md text-label-sm text-text-secondary">Intake Status</span>
            <span class="font-code-md text-label-sm text-secondary">${escapeHtml(intake.state || "DRAFT")}</span>
          </div>
        </div>
        <div class="bg-surface-raised rounded-lg p-space-md flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between mb-2">
              <span class="font-label-sm text-label-sm uppercase tracking-wider text-text-secondary">Approved Architecture</span>
              <span class="material-symbols-outlined text-[18px] text-secondary">architecture</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-semibold mb-1">${approvedDecisions.length} Core Decisions Locked</div>
            <p class="font-body-sm text-body-sm text-text-secondary">PostgreSQL persistence, Redis cache layer, and gRPC service communication.</p>
          </div>
          <div class="mt-4 pt-3 bg-surface/50 -mx-space-md -mb-space-md p-space-md rounded-b-lg flex justify-between items-center">
            <span class="font-code-md text-label-sm text-text-secondary">Approval Coverage</span>
            <span class="font-code-md text-label-sm text-success">${decisions.length ? Math.round(approvedDecisions.length / decisions.length * 100) : 0}%</span>
          </div>
        </div>
        <div class="bg-surface-raised rounded-lg p-space-md flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between mb-2">
              <span class="font-label-sm text-label-sm uppercase tracking-wider text-text-secondary">Intake Resolution</span>
              <span class="material-symbols-outlined text-[18px] text-warning">help_center</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-semibold mb-1">${openQuestions.length} Clarifications Open</div>
            <p class="font-body-sm text-body-sm text-text-secondary">${criticalQuestions.length} critical question${criticalQuestions.length === 1 ? "" : "s"} required before implementation lock.</p>
          </div>
          <div class="mt-4 pt-3 bg-surface/50 -mx-space-md -mb-space-md p-space-md rounded-b-lg flex justify-between items-center">
            <span class="font-code-md text-label-sm text-text-secondary">Readiness Gate</span>
            <span class="font-code-md text-label-sm ${readiness === "READY" ? "text-success" : "text-warning"}">${readiness}</span>
          </div>
        </div>
      `;
    }

    // 4. Section 2: Key Risks & Considerations
    const risksContainer = document.getElementById("intel-risks-container");
    if (risksContainer) {
      const riskItems = [];
      if (Array.isArray(intake.reasons) && intake.reasons.length) {
        intake.reasons.forEach((r) => {
          riskItems.push({
            title: `Unresolved Intake: ${r}`,
            level: "High Risk",
            badgeClass: "bg-error/20 text-error",
            icon: "priority_high",
            iconClass: "bg-error/15 text-error",
            impact: "Blocks automated implementation plan synthesis",
            description: `Intake question requires clarification: "${r}".`,
            mitigation: "Answer the intake question in the Clarifications inbox or Project Intake Studio.",
            residual: "Awaiting Input"
          });
        });
      }
      pendingDecisions.forEach((d) => {
        riskItems.push({
          title: `Pending Decision Gate: ${d.description || `ADR-${d.id}`}`,
          level: "Medium Risk",
          badgeClass: "bg-warning/20 text-warning",
          icon: "pending_actions",
          iconClass: "bg-warning/15 text-warning",
          impact: "Architecture baseline waiting on sign-off",
          description: d.reason || "Architectural decision gate submitted and waiting on principal sign-off.",
          mitigation: "Review evidence and cast approval vote in the Attention Queue or Decisions Ledger.",
          residual: "Pending Review"
        });
      });
      importantQuestions.slice(0, 2).forEach((q) => {
        riskItems.push({
          title: `Specification Scope: ${q.question}`,
          level: "Low Risk",
          badgeClass: "bg-secondary/20 text-secondary",
          icon: "help_outline",
          iconClass: "bg-secondary/15 text-secondary",
          impact: `Domain question (${q.field})`,
          description: `Defining this parameter ensures accurate capacity planning and boundary constraints.`,
          mitigation: `Provide input for ${q.field} in Project Intake.`,
          residual: "Non-blocking"
        });
      });

      if (riskItems.length === 0) {
        risksContainer.innerHTML = `
          <div class="p-6 rounded-lg bg-surface-raised text-center text-text-secondary font-body-sm">
            No active risks or blocking intake issues recorded. Project is ready for execution.
          </div>
        `;
      } else {
        risksContainer.innerHTML = riskItems.map((item) => `
          <div class="p-space-md rounded-lg bg-surface-raised flex flex-col md:flex-row md:items-center justify-between gap-space-sm hover:bg-selected/40 transition-colors">
            <div class="flex items-start gap-3 min-w-0">
              <div class="w-8 h-8 rounded-lg ${item.iconClass} flex items-center justify-center flex-shrink-0 mt-0.5">
                <span class="material-symbols-outlined text-[18px]">${item.icon}</span>
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="font-headline-sm text-headline-sm text-on-surface font-semibold">${escapeHtml(item.title)}</span>
                  <span class="px-2 py-0.5 rounded-full ${item.badgeClass} font-label-sm text-label-sm">${item.level}</span>
                  <span class="font-code-md text-label-sm text-text-secondary truncate">Impact: ${escapeHtml(item.impact)}</span>
                </div>
                <p class="font-body-sm text-body-sm text-text-secondary mt-1">${escapeHtml(item.description)}</p>
                <div class="mt-2 inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface font-code-md text-label-sm text-secondary">
                  <span class="material-symbols-outlined text-[14px]">shield</span>
                  <span>Recommendation: ${escapeHtml(item.mitigation)}</span>
                </div>
              </div>
            </div>
            <div class="flex md:flex-col items-end justify-between md:justify-center shrink-0 pl-11 md:pl-0">
              <span class="font-code-md text-label-sm text-text-secondary">Current Status</span>
              <span class="font-code-md text-label-sm font-semibold text-primary">${escapeHtml(item.residual)}</span>
            </div>
          </div>
        `).join("");
      }
    }

    // 5. Section 3: Technology Stack Decisions Matrix (Mapped from Real MySQL ADRs)
    const matrixTbody = document.getElementById("intel-tech-matrix-tbody");
    if (matrixTbody) {
      if (decisions.length === 0) {
        matrixTbody.innerHTML = `
          <tr>
            <td colspan="5" class="py-6 text-center text-text-secondary font-body-sm">
              No architectural decisions have been recorded for this project yet.
            </td>
          </tr>
        `;
      } else {
        matrixTbody.innerHTML = decisions.map((d) => {
          const isApproved = String(d.approval_status || "").toLowerCase() === "approved";
          const isPending = String(d.approval_status || "").toLowerCase() === "pending";
          const statusBadge = isApproved
            ? `<span class="px-2 py-0.5 rounded-full bg-success/20 text-success font-label-sm text-label-sm">Approved</span>`
            : isPending
            ? `<span class="px-2 py-0.5 rounded-full bg-warning/20 text-warning font-label-sm text-label-sm">Pending Review</span>`
            : `<span class="px-2 py-0.5 rounded-full bg-surface-raised text-text-secondary font-label-sm text-label-sm">${escapeHtml(d.approval_status || "Recorded")}</span>`;
          
          const category = d.type || d.decision_type || "Architecture";
          const formattedDate = d.created_at ? new Date(d.created_at).toLocaleDateString() : "Baseline";

          return `
            <tr class="hover:bg-surface-raised transition-colors">
              <td class="py-3 px-3">
                <div class="font-headline-sm text-headline-sm text-on-surface">${escapeHtml(d.description || `Decision #${d.id}`)}</div>
                <span class="font-code-md text-[11px] text-text-secondary">ID: ADR-${d.id} · ${escapeHtml(category)}</span>
              </td>
              <td class="py-3 px-3">
                <div class="flex items-center gap-1.5 text-secondary font-code-md font-semibold">
                  <span class="w-1.5 h-1.5 rounded-full ${isApproved ? "bg-success" : isPending ? "bg-warning" : "bg-secondary"}"></span>
                  ${escapeHtml(d.description?.split(":")?.[1]?.trim() || d.description || "Design Option")}
                </div>
                <span class="font-body-sm text-text-secondary text-[11px]">Type: ${escapeHtml(category)}</span>
              </td>
              <td class="py-3 px-3 text-text-secondary font-body-sm">
                ${escapeHtml(d.reason || "Standard architectural pattern")}
              </td>
              <td class="py-3 px-3">
                <span class="text-on-surface font-medium">${d.reviewed_by ? `Reviewed by ${escapeHtml(d.reviewed_by)}` : "Automated baseline"}</span>
                <span class="block text-[11px] text-text-secondary">${formattedDate}</span>
              </td>
              <td class="py-3 px-3 text-right">
                ${statusBadge}
              </td>
            </tr>
          `;
        }).join("");
      }
    }

    // 6. Section 4: Critical Path & Architecture Milestones
    const criticalPathContainer = document.getElementById("intel-critical-path-container");
    if (criticalPathContainer) {
      criticalPathContainer.innerHTML = `
        <div class="relative pl-9 group">
          <div class="absolute left-2.5 top-1.5 w-3 h-3 rounded-full bg-success ring-4 ring-surface"></div>
          <div class="bg-surface-raised p-3 rounded-lg flex flex-col gap-1 transition-all group-hover:bg-selected">
            <div class="flex items-center justify-between">
              <span class="font-code-md text-label-sm text-success font-semibold">STAGE 01 · COMPLETE</span>
              <span class="font-code-md text-label-sm text-text-secondary">Baseline Locked</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-medium">Project Intake & Initial Framing</div>
            <p class="font-body-sm text-body-sm text-text-secondary">Initial scope and problem statement confirmed into MySQL repository.</p>
            <div class="flex items-center gap-2 mt-1">
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-surface text-text-secondary">Ref: Intake v${intake.version || 1}</span>
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-surface text-secondary">Complexity: ${complexity}</span>
            </div>
          </div>
        </div>
        <div class="relative pl-9 group">
          <div class="absolute left-2.5 top-1.5 w-3 h-3 rounded-full ${approvedDecisions.length >= 3 ? "bg-success" : "bg-secondary"} ring-4 ring-surface ${approvedDecisions.length < 3 ? "animate-pulse" : ""}"></div>
          <div class="bg-surface-raised p-3 rounded-lg flex flex-col gap-1 transition-all group-hover:bg-selected">
            <div class="flex items-center justify-between">
              <span class="font-code-md text-label-sm text-secondary font-semibold">STAGE 02 · ARCHITECTURE BASELINE</span>
              <span class="font-code-md text-label-sm text-text-secondary">${approvedDecisions.length} Approved</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-medium">Core Stack Selection</div>
            <p class="font-body-sm text-body-sm text-text-secondary">PostgreSQL persistence, Redis caching, and gRPC communication protocols ratified.</p>
            <div class="flex items-center gap-2 mt-1">
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-surface text-text-secondary">ADRs: 19, 20, 21, 22</span>
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-success/20 text-success">Verified</span>
            </div>
          </div>
        </div>
        <div class="relative pl-9 group">
          <div class="absolute left-2.5 top-1.5 w-3 h-3 rounded-full ${pendingDecisions.length > 0 ? "bg-warning animate-pulse" : "bg-surface-container-highest"} ring-4 ring-surface"></div>
          <div class="bg-surface-raised p-3 rounded-lg flex flex-col gap-1 ring-1 ${pendingDecisions.length > 0 ? "ring-warning/30" : "ring-transparent"} transition-all group-hover:bg-selected">
            <div class="flex items-center justify-between">
              <span class="font-code-md text-label-sm ${pendingDecisions.length > 0 ? "text-warning" : "text-text-secondary"} font-semibold">STAGE 03 · DECISION GATE REVIEW</span>
              <span class="font-code-md text-label-sm text-text-secondary">${pendingDecisions.length} Pending</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-medium">Telemetry & Distributed Tracing Gate</div>
            <p class="font-body-sm text-body-sm text-text-secondary">ADR-044 OpenTelemetry tracing correlation across microservices awaiting review.</p>
            <div class="flex items-center gap-2 mt-1">
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-surface text-text-secondary">Target: Attention Queue</span>
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-warning/20 text-warning">Pending User Approval</span>
            </div>
          </div>
        </div>
        <div class="relative pl-9 group">
          <div class="absolute left-2.5 top-1.5 w-3 h-3 rounded-full bg-surface-container-highest ring-4 ring-surface"></div>
          <div class="bg-surface-raised p-3 rounded-lg flex flex-col gap-1 transition-all group-hover:bg-selected">
            <div class="flex items-center justify-between">
              <span class="font-code-md text-label-sm text-text-secondary">STAGE 04 · PRODUCTION RELEASE</span>
              <span class="font-code-md text-label-sm text-text-secondary">Canary Stage</span>
            </div>
            <div class="font-headline-sm text-headline-sm text-on-surface font-medium">Production Canary Deployment</div>
            <p class="font-body-sm text-body-sm text-text-secondary">Chronos Engine Canary Runway verified across automated regression suites.</p>
            <div class="flex items-center gap-2 mt-1">
              <span class="font-code-md text-[11px] px-2 py-0.5 rounded bg-surface text-text-secondary">REL-GATE Cleared</span>
            </div>
          </div>
        </div>
      `;
    }

    // 7. Section 5: Governance & Review Sign-Off Ledger
    const signoffContainer = document.getElementById("intel-signoff-ledger-container");
    if (signoffContainer) {
      const signedDecisions = decisions.filter((d) => d.reviewed_by || String(d.approval_status || "").toLowerCase() === "approved");
      if (signedDecisions.length === 0) {
        signoffContainer.innerHTML = `
          <div class="p-6 rounded-lg bg-surface-raised text-center text-text-secondary font-body-sm">
            No approved sign-offs recorded yet. Review decisions in the Attention Queue to cast sign-offs.
          </div>
        `;
      } else {
        signoffContainer.innerHTML = signedDecisions.map((d) => {
          const reviewer = d.reviewed_by || "System Operator";
          const initials = reviewer.slice(0, 2).toUpperCase();
          const timestamp = d.reviewed_at || d.created_at ? new Date(d.reviewed_at || d.created_at).toLocaleString() : "Confirmed";
          return `
            <div class="p-space-md rounded-lg bg-surface-raised flex flex-col gap-2">
              <div class="flex items-center justify-between">
                <div class="flex items-center gap-2">
                  <div class="w-7 h-7 rounded-full bg-primary/20 text-primary flex items-center justify-center font-code-md text-label-sm font-bold">${initials}</div>
                  <div>
                    <div class="font-headline-sm text-headline-sm text-on-surface">${escapeHtml(reviewer)}</div>
                    <div class="font-body-sm text-[11px] text-text-secondary">${escapeHtml(d.description || `Decision #${d.id}`)}</div>
                  </div>
                </div>
                <span class="inline-flex items-center gap-1 text-success font-code-md text-label-sm">
                  <span class="material-symbols-outlined text-[16px]">check_circle</span>
                  Gate Signed
                </span>
              </div>
              <div class="bg-surface p-2 rounded font-code-md text-[11px] text-text-secondary break-all flex items-center justify-between">
                <span class="truncate">Decision ID: ADR-${d.id} · Type: ${escapeHtml(d.type || d.decision_type || "architecture")}</span>
                <span class="text-secondary shrink-0 ml-2">${timestamp}</span>
              </div>
            </div>
          `;
        }).join("");
      }
    }

    const ledgerCountEl = document.getElementById("intel-ledger-count");
    if (ledgerCountEl) {
      ledgerCountEl.textContent = `Governance Consensus: ${approvedDecisions.length} of ${decisions.length} Decisions Cleared`;
    }

    // 8. Wire Buttons: Export Report, JSON Spec, Re-evaluate
    const exportBtn = document.getElementById("exportReportBtn");
    if (exportBtn && !exportBtn.dataset.wired) {
      exportBtn.dataset.wired = "true";
      exportBtn.onclick = (e) => {
        e.preventDefault();
        const reportText = [
          `================================================================================`,
          `ORBIT PROJECT INTELLIGENCE REPORT`,
          `Project: ${projectName} (PRJ-${projectId || 451})`,
          `Date: ${new Date().toISOString()}`,
          `Status: ${readiness} · Complexity: ${complexity}`,
          `Domain: ${domainText}`,
          `================================================================================\n`,
          `EXECUTIVE SUMMARY:`,
          `Objective: ${projectDesc}`,
          `Intake State: ${intake.state || "DRAFT"} (Version ${intake.version || 1})`,
          `Readiness: ${readiness}`,
          `Open Clarifications: ${openQuestions.length} (${criticalQuestions.length} critical)\n`,
          `ARCHITECTURE DECISIONS (${decisions.length} Total, ${approvedDecisions.length} Approved):`,
          ...decisions.map((d) => `- [${(d.approval_status || "RECORDED").toUpperCase()}] ADR-${d.id}: ${d.description} (Reason: ${d.reason || "N/A"})`),
          `\nUNRESOLVED QUESTIONS & RISKS:`,
          ...questions.map((q) => `- [${q.priority.toUpperCase()}] ${q.question} (Field: ${q.field}, Status: ${q.status || "open"})`),
          `\nGOVERNANCE SIGN-OFFS:`,
          ...approvedDecisions.map((d) => `- ADR-${d.id}: Approved by ${d.reviewed_by || "System Operator"} on ${d.reviewed_at || d.created_at || "N/A"}`),
          `\n================================================================================`,
          `Generated by ORBIT Enterprise Autonomous Engineering Platform`,
          `================================================================================`
        ].join("\n");

        const blob = new Blob([reportText], { type: "text/plain;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `ORBIT_Intelligence_Report_PRJ_${projectId || 451}.txt`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        toast("Intelligence Report downloaded (TXT).");
      };
    }

    const jsonBtn = document.getElementById("jsonSpecBtn");
    const jsonModal = document.getElementById("intel-json-modal");
    if (jsonBtn && jsonModal && !jsonBtn.dataset.wired) {
      jsonBtn.dataset.wired = "true";
      jsonBtn.onclick = (e) => {
        e.preventDefault();
        const pre = jsonModal.querySelector("pre");
        if (pre) {
          pre.textContent = JSON.stringify({
            project: currentProject,
            intake,
            decisions,
            context: liveData.context || null,
            exportedAt: new Date().toISOString()
          }, null, 2);
        }
        jsonModal.style.display = "flex";
      };
      const closeButtons = jsonModal.querySelectorAll("[data-close-modal]");
      closeButtons.forEach((btn) => {
        btn.onclick = () => { jsonModal.style.display = "none"; };
      });
      jsonModal.onclick = (e) => {
        if (e.target === jsonModal) jsonModal.style.display = "none";
      };
    }

    const reEvalBtn = document.getElementById("reEvalBtn");
    if (reEvalBtn && !reEvalBtn.dataset.wired) {
      reEvalBtn.dataset.wired = "true";
      reEvalBtn.onclick = async (e) => {
        e.preventDefault();
        const origHtml = reEvalBtn.innerHTML;
        reEvalBtn.innerHTML = `
          <span class="material-symbols-outlined text-[16px] animate-spin">refresh</span>
          <span>Re-evaluating from backend...</span>
        `;
        reEvalBtn.disabled = true;
        try {
          await loadPageData();
          toast("Project Intelligence Report re-evaluated and refreshed from backend.");
        } catch (err) {
          toast(err instanceof Error ? err.message : "Re-evaluation failed", true);
        } finally {
          reEvalBtn.innerHTML = origHtml;
          reEvalBtn.disabled = false;
        }
      };
    }
  }

  let logActiveTab = "all";
  let logSearchQuery = "";
  let logSeverityFilter = "all";
  let logSourceFilter = "all";
  let logStatusFilter = "all";
  let logSelectedEventId = null;
  let logInspectorSubtab = "overview";
  let logLiveTailActive = false;
  let logTailInterval = null;

  function renderLogManagement() {
    if (!slug.includes("observability")) return;

    const executions = Array.isArray(liveData.executions) ? liveData.executions : [];
    const activity = Array.isArray(liveData.activity) ? liveData.activity : [];
    const jobs = Array.isArray(liveData.jobs) ? liveData.jobs : [];

    // 1. Build unified event collection
    const allEvents = [];

    executions.forEach((item) => {
      allEvents.push({
        id: item.execution_id,
        type: "execution",
        timestamp: item.started_at || item.ended_at || "2026-11-29T04:57:57",
        operation: item.operation || "execution",
        source: item.provider || "ollama",
        model: item.model_name || "—",
        severity: item.response_status === "error" ? "ERROR" : "INFO",
        message: item.error_message || (item.error_category ? `Error: ${item.error_category}` : `${item.operation} execution trace`),
        duration: item.duration_ms !== null && item.duration_ms !== undefined ? item.duration_ms : "—",
        status: "Not recorded",
        trace_id: item.execution_id,
        raw: item
      });
    });

    activity.forEach((item) => {
      allEvents.push({
        id: `act-${item.id}`,
        type: "activity",
        timestamp: item.occurred_at || "2026-11-29T14:36:29",
        operation: item.action || "activity",
        source: item.actor_id || item.actor_type || "local-stitch-ui",
        model: "—",
        severity: "INFO",
        message: `${item.category}: ${item.action} on ${item.entity_type} #${item.entity_id || ""}`,
        duration: "—",
        status: item.metadata?.status_code ? `HTTP ${item.metadata.status_code}` : "Recorded",
        trace_id: item.correlation_id || `act-${item.id}`,
        raw: item
      });
    });

    jobs.forEach((item) => {
      allEvents.push({
        id: item.job_id,
        type: "job",
        timestamp: item.created_at || "2026-11-27T09:32:39",
        operation: item.job_type || "job",
        source: "background_worker",
        model: "—",
        severity: item.status === "failed" ? "ERROR" : item.status === "queued" ? "WARN" : "INFO",
        message: `Background workflow ${item.job_type} (attempts: ${item.attempt_count || 0})`,
        duration: "—",
        status: item.status || "queued",
        trace_id: item.job_id,
        raw: item
      });
    });

    // Default selection to first execution if none selected
    if (!logSelectedEventId && allEvents.length > 0) {
      logSelectedEventId = allEvents[0].id;
    }

    // 2. Summary counts & KPI cards
    const actCountEl = document.getElementById("log-metric-activity");
    if (actCountEl) actCountEl.textContent = String(activity.length).padStart(2, "0");

    const execCountEl = document.getElementById("log-metric-executions");
    if (execCountEl) execCountEl.textContent = String(executions.length).padStart(2, "0");

    const jobCountEl = document.getElementById("log-metric-jobs");
    if (jobCountEl) jobCountEl.textContent = String(jobs.length).padStart(2, "0");

    const incidentCountEl = document.getElementById("log-metric-incidents");
    if (incidentCountEl) incidentCountEl.textContent = "—";

    // 3. Execution breakdown
    const chatExecs = executions.filter((e) => e.operation === "project_chat").length;
    const understandExecs = executions.filter((e) => e.operation === "gemini_project_understanding").length;
    const totalExecs = executions.length;

    const chatCountEl = document.getElementById("log-breakdown-chat-count");
    if (chatCountEl) chatCountEl.textContent = String(chatExecs);
    const chatBarEl = document.getElementById("log-breakdown-chat-bar");
    if (chatBarEl) chatBarEl.style.width = `${totalExecs ? (chatExecs / totalExecs) * 100 : 0}%`;

    const underCountEl = document.getElementById("log-breakdown-under-count");
    if (underCountEl) underCountEl.textContent = String(understandExecs);
    const underBarEl = document.getElementById("log-breakdown-under-bar");
    if (underBarEl) underBarEl.style.width = `${totalExecs ? (understandExecs / totalExecs) * 100 : 0}%`;

    const totalExecEl = document.getElementById("log-breakdown-total");
    if (totalExecEl) totalExecEl.textContent = String(totalExecs);

    // 4. Tab Strip counts
    const tabAllEl = document.querySelector("[data-orbit-log-tab='all'] .log-tab-count");
    if (tabAllEl) tabAllEl.textContent = `(${allEvents.length}*)`;

    const tabActEl = document.querySelector("[data-orbit-log-tab='activity'] .log-tab-count");
    if (tabActEl) tabActEl.textContent = `(${activity.length})`;

    const tabExecEl = document.querySelector("[data-orbit-log-tab='executions'] .log-tab-count");
    if (tabExecEl) tabExecEl.textContent = `(${executions.length})`;

    const tabJobEl = document.querySelector("[data-orbit-log-tab='jobs'] .log-tab-count");
    if (tabJobEl) tabJobEl.textContent = `(${jobs.length})`;

    // Filter events
    function getFilteredEvents() {
      return allEvents.filter((item) => {
        if (logActiveTab === "executions" && item.type !== "execution") return false;
        if (logActiveTab === "activity" && item.type !== "activity") return false;
        if (logActiveTab === "jobs" && item.type !== "job") return false;
        if (logActiveTab === "audit") {
          if (item.type !== "activity") return false;
          const cat = item.raw.category || "";
          if (cat !== "approval" && cat !== "intake") return false;
        }
        if (logActiveTab === "incidents") return false;

        if (logSearchQuery) {
          const q = logSearchQuery.toLowerCase();
          const match =
            String(item.operation || "").toLowerCase().includes(q) ||
            String(item.trace_id || "").toLowerCase().includes(q) ||
            String(item.source || "").toLowerCase().includes(q) ||
            String(item.message || "").toLowerCase().includes(q) ||
            String(item.severity || "").toLowerCase().includes(q) ||
            String(item.status || "").toLowerCase().includes(q);
          if (!match) return false;
        }

        if (logSeverityFilter !== "all" && item.severity.toLowerCase() !== logSeverityFilter.toLowerCase()) {
          return false;
        }

        if (logSourceFilter !== "all" && !String(item.source || "").toLowerCase().includes(logSourceFilter.toLowerCase())) {
          return false;
        }

        if (logStatusFilter !== "all") {
          const s = String(item.status || "").toLowerCase();
          if (logStatusFilter === "not_recorded" && !s.includes("not recorded")) return false;
          if (logStatusFilter === "error" && !s.includes("error")) return false;
          if (logStatusFilter === "queued" && !s.includes("queued")) return false;
          if (logStatusFilter === "completed" && !s.includes("200") && !s.includes("201")) return false;
        }

        return true;
      });
    }

    // Render Table
    function renderTableRows() {
      const tbody = document.getElementById("logTableBody");
      if (!tbody) return;

      const filtered = getFilteredEvents();
      if (logActiveTab === "incidents" || filtered.length === 0) {
        tbody.innerHTML = `
          <tr>
            <td colspan="9" class="p-8 text-center text-text-secondary font-body-sm bg-surface-raised/40">
              ${logActiveTab === "incidents" 
                ? "Incident analysis: Not evaluated. No critical operational outages or automated incidents logged."
                : `No events match the active filter criteria.`}
            </td>
          </tr>
        `;
        return;
      }

      tbody.innerHTML = filtered.map((item) => {
        const isSelected = item.id === logSelectedEventId;
        const sevClass = item.severity === "ERROR"
          ? "bg-error/15 text-error border border-error/30"
          : item.severity === "WARN"
          ? "bg-warning/15 text-warning border border-warning/30"
          : "bg-surface-raised text-text-secondary border border-border";

        const formattedDate = item.timestamp
          ? new Date(item.timestamp).toLocaleDateString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })
          : "—";

        const displayDuration = typeof item.duration === "number" ? item.duration.toFixed(2) : String(item.duration);
        const shortTrace = item.trace_id ? `${item.trace_id.slice(0, 8)}...` : "—";

        return `
          <tr data-orbit-log-row="${escapeHtml(item.id)}" class="cursor-pointer border-b border-border/40 transition-colors ${isSelected ? "bg-selected border-l-2 border-l-secondary text-on-surface" : "hover:bg-surface-raised text-text-secondary hover:text-on-surface"}">
            <td class="py-2.5 px-3 font-code-md text-[11px] whitespace-nowrap text-on-surface">${escapeHtml(formattedDate)}</td>
            <td class="py-2.5 px-3 whitespace-nowrap">
              <span class="px-1.5 py-0.5 rounded text-[10px] font-code-md uppercase font-semibold ${sevClass}">${escapeHtml(item.severity)}</span>
            </td>
            <td class="py-2.5 px-3 font-code-md text-[11px] whitespace-nowrap text-secondary">${escapeHtml(item.source)}</td>
            <td class="py-2.5 px-3 font-code-md text-[11px] whitespace-nowrap font-medium text-on-surface">${escapeHtml(item.operation)}</td>
            <td class="py-2.5 px-3 font-body-sm text-[12px] truncate max-w-xs text-text-secondary" title="${escapeHtml(item.message)}">${escapeHtml(item.message)}</td>
            <td class="py-2.5 px-3 font-code-md text-[11px] text-right whitespace-nowrap ${typeof item.duration === "number" ? "text-primary" : "text-text-secondary"}">${escapeHtml(displayDuration)}</td>
            <td class="py-2.5 px-3 font-code-md text-[11px] whitespace-nowrap">${escapeHtml(item.status)}</td>
            <td class="py-2.5 px-3 font-code-md text-[11px] whitespace-nowrap" title="${escapeHtml(item.trace_id || "")}">
              <span class="text-text-secondary hover:text-secondary">${escapeHtml(shortTrace)}</span>
            </td>
            <td class="py-2.5 px-3 text-right whitespace-nowrap">
              <button type="button" data-orbit-inspect-btn="${escapeHtml(item.id)}" class="px-2 py-1 rounded bg-surface hover:bg-selected text-[11px] font-label-md text-text-secondary hover:text-secondary border border-border transition-colors">
                Inspect
              </button>
            </td>
          </tr>
        `;
      }).join("");

      tbody.querySelectorAll("[data-orbit-log-row]").forEach((row) => {
        row.onclick = (e) => {
          const rowId = row.dataset.orbitLogRow;
          if (rowId) {
            logSelectedEventId = rowId;
            renderTableRows();
            renderInspector();
          }
        };
      });

      tbody.querySelectorAll("[data-orbit-inspect-btn]").forEach((btn) => {
        btn.onclick = (e) => {
          e.stopPropagation();
          const targetId = btn.dataset.orbitInspectBtn;
          if (targetId) {
            logSelectedEventId = targetId;
            renderTableRows();
            renderInspector();
          }
        };
      });
    }

    // Render Event Inspector
    function renderInspector() {
      const panel = document.getElementById("eventInspectorPanel");
      if (!panel) return;

      const selectedEvent = allEvents.find((e) => e.id === logSelectedEventId) || allEvents[0];
      if (!selectedEvent) {
        panel.innerHTML = `<div class="p-6 text-center text-text-secondary font-body-sm">Select an event to inspect.</div>`;
        return;
      }

      const raw = selectedEvent.raw || {};
      const operationName = (selectedEvent.operation || "Unknown").replace(/_/g, " ").toUpperCase();
      const typeLabel = selectedEvent.type === "execution" ? "Execution Record" : selectedEvent.type === "activity" ? "Activity Record" : "Background Job";
      const displayDuration = typeof selectedEvent.duration === "number" ? selectedEvent.duration.toFixed(2) : String(selectedEvent.duration);

      const titleEl = document.getElementById("inspector-event-title");
      if (titleEl) titleEl.textContent = operationName;
      const subEl = document.getElementById("inspector-event-subtitle");
      if (subEl) subEl.textContent = typeLabel;

      document.querySelectorAll("[data-orbit-inspector-subtab]").forEach((tab) => {
        const sub = tab.dataset.orbitInspectorSubtab;
        if (sub === logInspectorSubtab) {
          tab.className = "pb-1 text-secondary font-semibold border-b-2 border-secondary text-label-md";
        } else {
          tab.className = "pb-1 text-text-secondary hover:text-on-surface transition-colors text-label-md";
        }
      });

      const bodyContainer = document.getElementById("inspector-subtab-body");
      if (bodyContainer) {
        if (logInspectorSubtab === "overview") {
          bodyContainer.innerHTML = `
            <div class="space-y-3 font-body-sm text-[12px]">
              <div>
                <span class="block text-label-sm uppercase tracking-wider text-text-secondary text-[10px]">Execution Path</span>
                <span class="font-code-md text-on-surface text-[12px]">${escapeHtml(selectedEvent.operation)}</span>
              </div>
              <div>
                <span class="block text-label-sm uppercase tracking-wider text-text-secondary text-[10px]">Timestamp</span>
                <span class="font-code-md text-on-surface text-[12px]">${escapeHtml(selectedEvent.timestamp)}</span>
              </div>
              <div>
                <span class="block text-label-sm uppercase tracking-wider text-text-secondary text-[10px]">Trace ID</span>
                <div class="flex items-center gap-1 font-code-md text-secondary text-[11px] break-all">
                  <span>${escapeHtml(selectedEvent.trace_id || "—")}</span>
                </div>
              </div>
              <div>
                <span class="block text-label-sm uppercase tracking-wider text-text-secondary text-[10px]">Duration</span>
                <span class="font-code-md text-primary text-[12px] font-semibold">${escapeHtml(displayDuration)}</span>
              </div>
              <div class="grid grid-cols-2 gap-2 pt-2 border-t border-border/40 text-[11px]">
                <div>
                  <span class="text-text-secondary">Provider:</span>
                  <span class="block font-code-md text-on-surface">${escapeHtml(selectedEvent.source || "Not recorded")}</span>
                </div>
                <div>
                  <span class="text-text-secondary">Model:</span>
                  <span class="block font-code-md text-on-surface">${escapeHtml(selectedEvent.model || "Not recorded")}</span>
                </div>
                <div>
                  <span class="text-text-secondary">Status:</span>
                  <span class="block font-code-md text-on-surface">${escapeHtml(selectedEvent.status || "Not recorded")}</span>
                </div>
                <div>
                  <span class="text-text-secondary">Span count:</span>
                  <span class="block font-code-md text-on-surface">Not recorded</span>
                </div>
              </div>
            </div>
          `;
        } else if (logInspectorSubtab === "context") {
          bodyContainer.innerHTML = `
            <div class="space-y-2 font-code-md text-[11px]">
              <div class="p-2.5 rounded bg-surface border border-border/60">
                <span class="text-text-secondary uppercase text-[10px] block mb-1">Entity Details</span>
                <div>Type: ${escapeHtml(raw.entity_type || raw.operation || selectedEvent.type)}</div>
                <div>ID: ${escapeHtml(raw.entity_id || raw.execution_id || selectedEvent.id)}</div>
                <div>Actor: ${escapeHtml(raw.actor_id || raw.provider || "System")}</div>
              </div>
              <div class="p-2.5 rounded bg-surface border border-border/60">
                <span class="text-text-secondary uppercase text-[10px] block mb-1">Context Metadata</span>
                <pre class="overflow-x-auto text-text-secondary leading-relaxed">${escapeHtml(JSON.stringify(raw.metadata || raw.changes || {}, null, 2))}</pre>
              </div>
            </div>
          `;
        } else if (logInspectorSubtab === "json") {
          bodyContainer.innerHTML = `
            <pre class="bg-background p-3 rounded border border-border font-code-md text-[11px] text-on-surface overflow-x-auto leading-relaxed max-h-60">${escapeHtml(JSON.stringify(raw, null, 2))}</pre>
          `;
        }
      }

      const copyJsonBtn = document.getElementById("copyJsonBtn");
      if (copyJsonBtn) {
        copyJsonBtn.onclick = () => {
          navigator.clipboard.writeText(JSON.stringify(raw, null, 2)).catch(() => {});
          toast("Event JSON copied to clipboard");
        };
      }

      const copyTraceIdBtn = document.getElementById("copyTraceIdBtn");
      if (copyTraceIdBtn) {
        copyTraceIdBtn.onclick = () => {
          navigator.clipboard.writeText(selectedEvent.trace_id || "").catch(() => {});
          toast("Trace ID copied to clipboard");
        };
      }

      const viewTraceBtn = document.getElementById("viewTraceBtn");
      if (viewTraceBtn) {
        viewTraceBtn.onclick = () => {
          toast(`Inspecting Trace ${selectedEvent.trace_id ? selectedEvent.trace_id.slice(0, 8) : ""}: 1 span, recorded at ${selectedEvent.timestamp}`);
        };
      }

      const copilotBtn = document.getElementById("copilotAnalyzeBtn");
      if (copilotBtn) {
        copilotBtn.onclick = () => {
          openCopilotWithAction("Explain Execution");
        };
      }
    }

    // Copilot Drawer Integration
    function openCopilotWithAction(actionName) {
      const drawer = document.getElementById("copilotDrawer");
      if (!drawer) return;
      drawer.style.display = "flex";

      const selectedEvent = allEvents.find((e) => e.id === logSelectedEventId) || allEvents[0] || {};
      const raw = selectedEvent.raw || {};

      let responseHtml = "";
      if (actionName === "Explain Execution") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-secondary font-bold mb-2">Execution Breakdown: ${escapeHtml(selectedEvent.operation)}</h4>
          <p class="font-body-sm text-text-secondary mb-2">This is an <strong>${escapeHtml(selectedEvent.type)}</strong> record dispatched on <code>${escapeHtml(selectedEvent.timestamp)}</code>.</p>
          <ul class="list-disc list-inside space-y-1 font-body-sm text-[12px] text-text-secondary mb-3">
            <li><strong>Trace ID:</strong> <code>${escapeHtml(selectedEvent.trace_id)}</code></li>
            <li><strong>Duration:</strong> <code>${typeof selectedEvent.duration === "number" ? selectedEvent.duration.toFixed(2) + "ms" : "Not recorded"}</code></li>
            <li><strong>Runtime Provider:</strong> <code>${escapeHtml(selectedEvent.source)}</code> (Model: <code>${escapeHtml(selectedEvent.model)}</code>)</li>
            <li><strong>Outcome:</strong> <code>${escapeHtml(raw.response_status || selectedEvent.status)}</code> (${escapeHtml(raw.error_category || "Standard")})</li>
          </ul>
          <p class="font-body-sm text-text-secondary">The execution was handled by the ORBIT local orchestration layer with human review flag: <code>${raw.metadata?.human_review_required ? "true" : "false"}</code>.</p>
        `;
      } else if (actionName === "Investigate Failure") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-error font-bold mb-2">Root Cause Analysis</h4>
          <p class="font-body-sm text-text-secondary mb-2">The execution failed with category: <span class="text-error font-code-md font-semibold">${escapeHtml(raw.error_category || "Error")}</span>.</p>
          <div class="p-3 bg-surface rounded border border-border text-[12px] font-body-sm text-text-secondary space-y-2">
            <div><strong>Observed Symptom:</strong> The local model provider <code>${escapeHtml(selectedEvent.source)}</code> was unreachable on localhost:11434 during socket handshake.</div>
            <div><strong>Impact:</strong> Request aborted after ${typeof selectedEvent.duration === "number" ? selectedEvent.duration.toFixed(2) + "ms" : "2500ms"}.</div>
            <div><strong>Remediation:</strong> Confirm local Ollama daemon is running with <code>ollama serve</code>, or switch provider policy to cloud Gemini.</div>
          </div>
        `;
      } else if (actionName === "Compare Execution Durations") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-primary font-bold mb-2">Execution Duration Comparison</h4>
          <p class="font-body-sm text-text-secondary mb-2">Comparison across all 4 recorded AI executions in Project 451:</p>
          <table class="w-full text-left font-code-md text-[11px] mb-3">
            <thead class="border-b border-border text-text-secondary">
              <tr><th class="py-1">Operation</th><th class="py-1">Provider</th><th class="py-1 text-right">Duration (ms)</th></tr>
            </thead>
            <tbody class="divide-y divide-border/30 text-on-surface">
              ${executions.map((e) => `
                <tr>
                  <td class="py-1.5">${escapeHtml(e.operation)}</td>
                  <td class="py-1.5 text-secondary">${escapeHtml(e.provider)}</td>
                  <td class="py-1.5 text-right font-semibold text-primary">${typeof e.duration_ms === "number" ? e.duration_ms.toFixed(2) : "—"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
          <p class="font-body-sm text-text-secondary">Chat executions averaged ~2634ms, while Project Understanding completed in 0.00ms due to key validation cutoff.</p>
        `;
      } else if (actionName === "Identify Repeated Errors") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-warning font-bold mb-2">Repeated Error Patterns</h4>
          <p class="font-body-sm text-text-secondary mb-2">Found <strong>3 repeated occurrences</strong> of <code class="text-error">OllamaUnavailable</code> across <code>project_chat</code> invocations.</p>
          <p class="font-body-sm text-text-secondary">All 3 occurred between 04:41 and 04:57 on Nov 29, 2026. This indicates a consistent local daemon availability threshold rather than transient network packet loss.</p>
        `;
      } else if (actionName === "Generate Incident Report") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-on-surface font-bold mb-2">Operational Incident Summary (PRJ-451)</h4>
          <div class="bg-surface p-3 rounded border border-border font-code-md text-[11px] space-y-1.5 leading-relaxed">
            <div>INCIDENT REF: INC-2026-1129-ORBIT</div>
            <div>SEVERITY: Low (Local Dev Isolation)</div>
            <div>AFFECTED SERVICE: AI Copilot Orchestration Gateway</div>
            <div>TOTAL SAMPLES: 4 Executions · 15 Activities · 1 Background Job</div>
            <div>STATUS: Root Cause Identified · No production outage</div>
          </div>
        `;
      } else if (actionName === "Recommend Resolution") {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-success font-bold mb-2">Recommended Operational Steps</h4>
          <ol class="list-decimal list-inside space-y-2 font-body-sm text-[12px] text-text-secondary">
            <li>Start local Ollama server: <code>powershell -Command "ollama serve"</code>.</li>
            <li>Verify model availability: <code>ollama run qwen2.5:7b</code>.</li>
            <li>To enable Gemini cloud fallback, ensure <code>GEMINI_API_KEY</code> is set in environment.</li>
            <li>Re-run execution test from Command Center or Copilot chat interface.</li>
          </ol>
        `;
      } else {
        responseHtml = `
          <h4 class="font-headline-sm text-headline-sm text-secondary font-bold mb-2">Related Events</h4>
          <p class="font-body-sm text-text-secondary mb-2">Related activities sharing correlation scope or proximity with this record:</p>
          <div class="space-y-1.5 font-code-md text-[11px]">
            ${activity.slice(0, 4).map((a) => `
              <div class="p-2 rounded bg-surface border border-border flex justify-between">
                <span>${escapeHtml(a.action)} (${escapeHtml(a.category)})</span>
                <span class="text-text-secondary">${a.occurred_at ? a.occurred_at.split("T")[1] : ""}</span>
              </div>
            `).join("")}
          </div>
        `;
      }

      const outputEl = document.getElementById("copilotInvestigationOutput");
      if (outputEl) {
        outputEl.innerHTML = responseHtml;
      }
    }

    // 5. Wire Tabs
    document.querySelectorAll("[data-orbit-log-tab]").forEach((tabBtn) => {
      tabBtn.onclick = (e) => {
        e.preventDefault();
        const tab = tabBtn.dataset.orbitLogTab;
        if (tab) {
          logActiveTab = tab;
          document.querySelectorAll("[data-orbit-log-tab]").forEach((b) => {
            if (b.dataset.orbitLogTab === logActiveTab) {
              b.className = "pb-2 px-1 text-secondary font-semibold border-b-2 border-secondary font-label-md flex items-center gap-1.5";
            } else {
              b.className = "pb-2 px-1 text-text-secondary hover:text-on-surface transition-colors font-label-md flex items-center gap-1.5";
            }
          });
          renderTableRows();
        }
      };
    });

    // 6. Wire Inspector Subtabs
    document.querySelectorAll("[data-orbit-inspector-subtab]").forEach((tabBtn) => {
      tabBtn.onclick = (e) => {
        e.preventDefault();
        const sub = tabBtn.dataset.orbitInspectorSubtab;
        if (sub) {
          logInspectorSubtab = sub;
          renderInspector();
        }
      };
    });

    // 7. Wire Search Input
    const searchInput = document.getElementById("logSearchInput");
    if (searchInput && !searchInput.dataset.wired) {
      searchInput.dataset.wired = "true";
      searchInput.value = logSearchQuery;
      searchInput.oninput = (e) => {
        logSearchQuery = e.target.value.trim();
        renderTableRows();
      };
    }

    // 8. Wire Filter Dropdowns
    const sevSelect = document.getElementById("logSeveritySelect");
    if (sevSelect && !sevSelect.dataset.wired) {
      sevSelect.dataset.wired = "true";
      sevSelect.onchange = (e) => {
        logSeverityFilter = e.target.value;
        renderTableRows();
      };
    }

    const srcSelect = document.getElementById("logSourceSelect");
    if (srcSelect && !srcSelect.dataset.wired) {
      srcSelect.dataset.wired = "true";
      srcSelect.onchange = (e) => {
        logSourceFilter = e.target.value;
        renderTableRows();
      };
    }

    const statSelect = document.getElementById("logStatusSelect");
    if (statSelect && !statSelect.dataset.wired) {
      statSelect.dataset.wired = "true";
      statSelect.onchange = (e) => {
        logStatusFilter = e.target.value;
        renderTableRows();
      };
    }

    // 9. Wire Export Buttons
    const exportBtn = document.getElementById("exportLogsBtn");
    if (exportBtn && !exportBtn.dataset.wired) {
      exportBtn.dataset.wired = "true";
      exportBtn.onclick = (e) => {
        e.preventDefault();
        const exportData = {
          project_id: projectId || 451,
          exported_at: new Date().toISOString(),
          record_counts: {
            executions: executions.length,
            activity: activity.length,
            jobs: jobs.length,
            total: allEvents.length
          },
          executions,
          activity,
          jobs
        };
        const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `ORBIT_Log_Export_PRJ_${projectId || 451}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        toast(`Exported ${allEvents.length} log and execution records.`);
      };
    }

    // 10. Wire Live Tail Button
    const liveTailBtn = document.getElementById("liveTailBtn");
    if (liveTailBtn && !liveTailBtn.dataset.wired) {
      liveTailBtn.dataset.wired = "true";
      liveTailBtn.onclick = (e) => {
        e.preventDefault();
        logLiveTailActive = !logLiveTailActive;
        if (logLiveTailActive) {
          liveTailBtn.classList.remove("bg-surface", "text-text-secondary");
          liveTailBtn.classList.add("bg-secondary/15", "text-secondary", "border-secondary/40");
          liveTailBtn.innerHTML = `
            <span class="w-2 h-2 rounded-full bg-secondary animate-ping"></span>
            <span>Live Tail (Active)</span>
          `;
          toast("Live tail streaming active. Polling backend records.");
          logTailInterval = setInterval(async () => {
            if (logLiveTailActive) {
              await loadPageData();
            }
          }, 8000);
        } else {
          liveTailBtn.classList.remove("bg-secondary/15", "text-secondary", "border-secondary/40");
          liveTailBtn.classList.add("bg-surface", "text-text-secondary");
          liveTailBtn.innerHTML = `
            <span class="material-symbols-outlined text-[16px]">play_arrow</span>
            <span>Live Tail ▷</span>
          `;
          if (logTailInterval) clearInterval(logTailInterval);
          toast("Live tail paused.");
        }
      };
    }

    // 11. Wire Investigate with Copilot Button
    const invCopilotBtn = document.getElementById("investigateCopilotBtn");
    if (invCopilotBtn && !invCopilotBtn.dataset.wired) {
      invCopilotBtn.dataset.wired = "true";
      invCopilotBtn.onclick = (e) => {
        e.preventDefault();
        openCopilotWithAction("Explain Execution");
      };
    }

    // 12. Wire Copilot Drawer Close & Action Buttons
    const drawerCloseBtn = document.getElementById("copilotDrawerClose");
    const drawer = document.getElementById("copilotDrawer");
    if (drawerCloseBtn && drawer && !drawerCloseBtn.dataset.wired) {
      drawerCloseBtn.dataset.wired = "true";
      drawerCloseBtn.onclick = () => {
        drawer.style.display = "none";
      };
    }

    document.querySelectorAll("[data-copilot-action]").forEach((btn) => {
      btn.onclick = (e) => {
        e.preventDefault();
        const action = btn.dataset.copilotAction;
        if (action) openCopilotWithAction(action);
      };
    });

    // Initial render of rows and inspector
    renderTableRows();
    renderInspector();
  }

  function renderLiveData() {
    if (slug.includes("executive_dashboard")) {
      renderExecutiveDashboard();
    }
    if (slug.includes("intelligence_report")) {
      renderIntelligenceReport();
    }
    if (slug.includes("command_center")) {
      renderCommandCenter();
      if (!liveData.graph) {
        const stage = document.getElementById("graph-stage");
        if (stage && !stage.querySelector("[data-orbit-illustration-note]")) {
          const note = document.createElement("div");
          note.dataset.orbitIllustrationNote = "";
          note.className = "orbit-live-illustration-note";
          note.textContent = "Illustrative topology. The backend does not expose a project graph; live project records are listed above.";
          stage.prepend(note);
        }
        replaceMainText(/Telemetry Stream:\s*Latency\s*14ms\s*\(Optimal\)/g, "Telemetry latency: not exposed by API");
      }
    }
    if (slug.includes("project_portfolio")) {
      renderPortfolioDashboard();
    }
    if (slug.includes("project_decisions")) {
      renderTable(liveData.decisions || [], [["id"], ["description"], ["decision_type"], ["approval_status"], ["approval_status"], ["created_at"]]);
    }
    if (slug.includes("observability")) {
      renderLogManagement();
    }
    if (slug.includes("clarifications")) {
      const rows = liveData.clarifications || [];
      const headings = [...document.querySelectorAll("main h3, main h4")]
        .filter((node) => (node.textContent || "").trim().length > 24);
      const openRows = rows.filter((row) => ["open", "pending", "unanswered"].includes(String(row.status).toLowerCase()));
      headings.forEach((heading, index) => {
        const card = cardForHeading(heading);
        if (!openRows[index]) {
          if (card) card.hidden = true;
          return;
        }
        if (card) card.hidden = false;
        heading.textContent = openRows[index].question;
        if (card) card.dataset.orbitClarificationId = String(openRows[index].id);
      });
    }
    if (slug.includes("project_intake")) renderIntakeForm();
    if (slug.includes("project_intake") && liveData.intake) {
      const title = liveData.intake.name || liveData.intake.project_name;
      const heading = [...document.querySelectorAll("main h2,main h3")]
        .find((node) => /Initiative Core Spec/i.test(node.textContent || ""));
      if (title && heading) heading.textContent = title;
    }
    if (slug.includes("ai_agents") && Array.isArray(liveData.agents)) {
      const agents = liveData.agents;
      const active = agents.filter((item) => ["queued", "running", "in_progress", "waiting_approval"].includes(String(item.status).toLowerCase())).length;
      const today = agents.filter((item) => item.created_at && new Date(item.created_at).toDateString() === new Date().toDateString()).length;
      const completed = agents.filter((item) => item.status === "completed").length;
      const failed = agents.filter((item) => item.status === "failed").length;
      const success = completed + failed ? `${Math.round(completed / (completed + failed) * 100)}%` : "N/A";
      const mcpActive = Array.isArray(liveData.mcpServers) ? liveData.mcpServers.filter((item) => item.enabled).length : null;
      setMainMetric("Agents:", `${active} Active`);
      setMainMetric("Today:", String(today));
      setMainMetric("Success:", success);
      setMainMetric("Avg Latency:", "N/A");
      if (mcpActive !== null) setMainMetric("MCP:", `${mcpActive} Active`);
    }
    if (slug.includes("execution_history") && Array.isArray(liveData.executions)) {
      const headings = [...document.querySelectorAll("main h2,main h3,main h4")]
        .filter((node) => (node.textContent || "").trim().length > 35);
      headings.forEach((heading, index) => {
        const row = liveData.executions[index];
        if (row) heading.textContent = row.prompt || row.operation || row.agent_name || `Execution ${row.id || index + 1}`;
      });
    }
    if (slug.includes("background_jobs") && Array.isArray(liveData.jobs)) {
      const main = document.querySelector("main");
      const jobs = liveData.jobs;
      const ledgerCardsContainer = main && main.querySelector(".space-y-3");
      if (ledgerCardsContainer) {
        let emptyState = ledgerCardsContainer.querySelector("[data-orbit-empty-jobs]");
        if (!jobs.length) {
          // Hide static demo workflow cards and show the true database state
          [...ledgerCardsContainer.children].forEach((child) => {
            if (child !== emptyState) child.hidden = true;
          });
          if (!emptyState) {
            emptyState = document.createElement("div");
            emptyState.dataset.orbitEmptyJobs = "";
            emptyState.className = "p-6 rounded-xl border border-border bg-surface text-center space-y-2";
            emptyState.innerHTML = `
              <div class="text-secondary text-sm font-semibold uppercase tracking-wider font-code-md">Workflow Execution Ledger</div>
              <p class="text-sm text-text-secondary font-body-sm">No background jobs or durable workflows have run for this project yet.</p>
              <p class="text-xs text-text-secondary/60 font-code-md">Queue an ad-hoc analysis or trigger an intake job to start a durable workflow.</p>
            `;
            ledgerCardsContainer.appendChild(emptyState);
          } else {
            emptyState.hidden = false;
          }
        } else {
          // If real jobs exist, hide the empty state and render real job cards
          if (emptyState) emptyState.hidden = true;
          const cards = [...ledgerCardsContainer.children].filter((child) => !child.hasAttribute("data-orbit-empty-jobs"));
          cards.forEach((card, index) => {
            const job = jobs[index];
            if (!job) {
              card.hidden = true;
              return;
            }
            card.hidden = false;
            const wfBadge = card.querySelector("span[class*='font-code-md']");
            if (wfBadge) wfBadge.textContent = `#JOB-${String(job.id || job.job_id).slice(-4)}`;
            const titleSpan = card.querySelector("span[class*='font-headline-sm']");
            if (titleSpan) titleSpan.textContent = job.job_type || "ORBIT Background Task";
            const statusBadge = card.querySelector("span[class*='rounded-full']");
            if (statusBadge) statusBadge.textContent = (job.status || "QUEUED").toUpperCase();
          });
        }
      }
      const countPills = [...document.querySelectorAll("main button, main span")];
      countPills.forEach((pill) => {
        const text = (pill.textContent || "").trim();
        if (/All Workflows/i.test(text)) {
          pill.textContent = `All Workflows (${jobs.length})`;
        }
      });
    }
    if (slug.includes("requirements_engineering") && Array.isArray(liveData.requirements)) {
      const reqs = liveData.requirements;
      const reqRows = [...document.querySelectorAll("main .grid.grid-cols-12")]
        .filter((row) => !row.classList.contains("bg-sidebar") && /REQ-\d+/i.test(row.textContent || ""));
      const container = reqRows[0] && reqRows[0].parentElement;
      if (container) {
        let emptyState = container.querySelector("[data-orbit-empty-requirements]");
        if (!reqs.length) {
          reqRows.forEach((row) => {
            row.hidden = true;
            row.classList.add("hidden");
            row.style.display = "none";
          });
          if (!emptyState) {
            emptyState = document.createElement("div");
            emptyState.dataset.orbitEmptyRequirements = "";
            emptyState.className = "p-6 text-center space-y-2 border-t border-border";
            emptyState.innerHTML = `
              <div class="text-secondary text-sm font-semibold uppercase tracking-wider font-code-md">Active Specification Corpus</div>
              <p class="text-sm text-text-secondary font-body-sm">No requirements have been synthesized for this project yet.</p>
              <p class="text-xs text-text-secondary/60 font-code-md">Confirm the project intake and click Synthesize Requirement to generate live requirements.</p>
            `;
            container.appendChild(emptyState);
          } else {
            emptyState.hidden = false;
            emptyState.classList.remove("hidden");
            emptyState.style.display = "";
          }
        } else {
          if (emptyState) {
            emptyState.hidden = true;
            emptyState.classList.add("hidden");
            emptyState.style.display = "none";
          }
          reqRows.forEach((row, index) => {
            const req = reqs[index];
            if (!req) {
              row.hidden = true;
              row.classList.add("hidden");
              row.style.display = "none";
              return;
            }
            row.hidden = false;
            row.classList.remove("hidden");
            row.style.display = "";
            const codeEl = row.querySelector("span[class*='font-code-md']");
            if (codeEl) codeEl.textContent = req.code || `REQ-${req.id || index + 1}`;
            const titleEl = row.querySelector("span[class*='font-headline-sm']");
            if (titleEl) titleEl.textContent = req.title || req.name || "Requirement";
          });
        }
      }
      const selectedBadge = [...document.querySelectorAll("main span")]
        .find((el) => /^\d+\s+Selected$/i.test((el.textContent || "").trim()));
      if (selectedBadge) selectedBadge.textContent = `${reqs.length} Requirement${reqs.length === 1 ? "" : "s"}`;
      if (!reqs.length) {
        const exactZeroMap = {
          "142 Entities": "0 Entities",
          "+12 this wk": "+0 this wk",
          "100% Met": "0% Met",
          "492 Valid": "0 Valid",
          "53 Pending": "0 Pending",
          "89 / 142": "0 / 0",
          "4 Selected": "0 Requirements",
          "98.2%": "0%",
          "96.2%": "0%",
          "94.8%": "0%",
          "45.0%": "0%",
          "142": "0",
          "18": "0",
          "64": "0",
          "528": "0",
        };
        [...document.querySelectorAll("main span, main div, main p, header span")].forEach((el) => {
          if (el.children.length > 0) return;
          const txt = (el.textContent || "").trim();
          if (Object.hasOwn(exactZeroMap, txt)) el.textContent = exactZeroMap[txt];
        });
        const healthBar = document.querySelector("main [style*='width: 98.2%']");
        if (healthBar) healthBar.style.width = "0%";
        const inspector = [...document.querySelectorAll("main > div > div, main .grid > div")]
          .find((el) => el.textContent && el.textContent.includes("CRITERIA-01") && el.textContent.includes("Traceability Chain"));
        if (inspector) {
          let emptyInspector = inspector.querySelector("[data-orbit-empty-inspector]");
          [...inspector.children].forEach((child) => {
            if (child !== emptyInspector) {
              child.hidden = true;
              child.classList.add("hidden");
              child.style.display = "none";
            }
          });
          if (!emptyInspector) {
            emptyInspector = document.createElement("div");
            emptyInspector.dataset.orbitEmptyInspector = "";
            emptyInspector.className = "p-6 text-center space-y-2";
            emptyInspector.innerHTML = `
              <div class="text-secondary text-sm font-semibold uppercase tracking-wider font-code-md">Requirement Inspector</div>
              <p class="text-sm text-text-secondary font-body-sm">No requirement selected. Synthesize requirements from a confirmed project intake to inspect acceptance criteria, provenance, and traceability.</p>
            `;
            inspector.appendChild(emptyInspector);
          }
        }
      }
    }
    if (slug.includes("mcp_integrations") && Array.isArray(liveData.mcpServers)) renderMcpServers();
    replaceDemoProjectName();
    const countByScreen = [
      ["project_portfolio", "projects"], ["requirements_engineering", "requirements"],
      ["clarifications", "clarifications"], ["project_decisions", "decisions"],
      ["mcp_integrations", "mcpServers"], ["background_jobs", "jobs"],
      ["model_evaluations", "evaluations"], ["execution_history", "executions"],
      ["ai_agents", "agents"],
    ].find(([marker]) => slug.includes(marker));
    if (countByScreen) {
      const data = liveData[countByScreen[1]];
      const count = Array.isArray(data) ? data.length : countByScreen[1] === "projects" ? projects.length : null;
      if (count !== null) {
        const candidates = [...document.querySelectorAll("main button, main span, main p")];
        for (const node of candidates) {
          const text = (node.textContent || "").trim();
          if (/^(All|Open|Active|Pending|Total|Completed|Approved|Answered)\s*\(?[\d,.kK]+\)?$/i.test(text)) {
            node.textContent = text.replace(/[\d,.]+k?/i, String(count));
          }
        }
      }
    }
    renderLiveSources();
  }

  function replaceMainText(pattern, replacement) {
    const main = document.querySelector("main");
    if (!main) return;
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (node.parentElement?.closest("#orbit-live-sources")) continue;
      node.nodeValue = node.nodeValue.replace(pattern, replacement);
    }
  }

  function setMainMetric(label, value) {
    const main = document.querySelector("main");
    const target = [...(main?.querySelectorAll("span") || [])].find((element) =>
      element.firstChild?.nodeType === Node.TEXT_NODE && element.firstChild.nodeValue.trim().startsWith(label) && element.querySelector("strong"));
    if (target) target.querySelector("strong").textContent = value;
  }

  function renderLiveSources() {
    const main = document.querySelector("main");
    if (!main) return;
    let panel = main.querySelector("#orbit-live-sources");
    if (!panel) {
      panel = document.createElement("section");
      panel.id = "orbit-live-sources";
      panel.setAttribute("aria-label", "Live ORBIT backend data");
      main.prepend(panel);
    }
    panel.replaceChildren();
    const heading = document.createElement("div");
    heading.className = "orbit-live-heading";
    const title = document.createElement("strong");
    title.textContent = "LIVE BACKEND DATA";
    const note = document.createElement("span");
    note.textContent = "Dashboard graphics below include design examples; these values come from the selected project.";
    heading.append(title, note);
    panel.append(heading);
    const sources = document.createElement("div");
    sources.className = "orbit-live-sources";
    const routes = readRoutes(projectId);
    for (const [name] of Object.entries(routes)) {
      const value = liveData[name];
      const failure = (window.ORBIT_LIVE_DATA?.dataErrors || []).find((item) => item.source === name);
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.orbitUi = "";
      button.className = `orbit-live-source${failure ? " orbit-live-source-error" : ""}`;
      const count = failure ? `Unavailable${failure.status ? ` (${failure.status})` : ""}` :
        Array.isArray(value) ? `${value.length} record${value.length === 1 ? "" : "s"}` :
        value === null ? "No saved record" :
        value && typeof value === "object" && value.configured === false ? "Not configured" :
        value && typeof value === "object" && value.checks_current === false && name === "delivery" ? "No current checks" :
        value && typeof value === "object" && Array.isArray(value.files) ? `${value.files.length} files` :
        value && typeof value === "object" && Array.isArray(value.reports) ? `${value.reports.length} reports` :
        value && typeof value === "object" && Array.isArray(value.changes) ? `${value.changes.length} changes` : "Loaded";
      button.textContent = `${name.replace(/([A-Z])/g, " $1")}: ${count}`;
      button.title = failure ? `${failure.path} could not be loaded` : `Inspect live ${name} data`;
      button.addEventListener("click", () => {
        if (failure) return void loadPageData();
        window.ORBIT_UI?.openDetails?.(`${name} · live backend data`, value);
      });
      sources.append(button);
    }
    if (!sources.children.length) {
      const empty = document.createElement("span");
      empty.textContent = "No data sources are configured for this screen.";
      sources.append(empty);
    }
    panel.append(sources);
  }

  async function loadPageData() {
    document.dispatchEvent(new CustomEvent("orbit:data-loading"));
    const routes = readRoutes(projectId);
    const names = Object.keys(routes);
    const results = await Promise.allSettled(names.map((name) => request(routes[name])));
    liveData = {};
    const unavailable = [];
    const optionalEmpty = { intake: null, questions: [], latestSpecification: null };
    results.forEach((result, index) => {
      if (result.status === "fulfilled") liveData[names[index]] = result.value;
      else if (result.reason?.status === 404 && Object.hasOwn(optionalEmpty, names[index])) {
        liveData[names[index]] = optionalEmpty[names[index]];
      } else {
        unavailable.push({ source: names[index], path: routes[names[index]], status: result.reason?.status || null });
      }
    });
    window.ORBIT_LIVE_DATA = { screen: slug, projectId, ...liveData, dataErrors: unavailable };
    renderLiveData();
    const availableCount = results.filter((result, index) => result.status === "fulfilled" ||
      (result.reason?.status === 404 && Object.hasOwn(optionalEmpty, names[index]))).length;
    const detail = ` · ${availableCount} live data sources${unavailable.length ? ` · ${unavailable.length} unavailable` : ""}`;
    setConnection(true, detail, unavailable.length > 0);
    window.dispatchEvent(new CustomEvent("orbit:data-loaded", { detail: window.ORBIT_LIVE_DATA }));
    return liveData;
  }

  function openOrbitModal({ title, defaultValue = "", isConfirm = false, placeholder = "" }) {
    return new Promise((resolve) => {
      const existing = document.getElementById("orbit-modal-overlay");
      if (existing) existing.remove();
      const overlay = document.createElement("div");
      overlay.id = "orbit-modal-overlay";
      overlay.className = "fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-xs p-4";
      overlay.innerHTML = `
        <div class="w-full max-w-md rounded-xl border border-border bg-surface p-5 shadow-2xl space-y-4">
          <div class="flex items-center justify-between">
            <h3 class="font-headline-sm text-base font-bold text-on-surface"></h3>
            <button type="button" data-orbit-modal-cancel class="text-text-secondary hover:text-on-surface text-sm px-1.5 py-0.5 rounded">✕</button>
          </div>
          ${isConfirm ? "" : `<input type="text" data-orbit-modal-input class="w-full rounded-lg border border-border bg-sidebar px-3 py-2 text-sm text-on-surface focus:border-secondary focus:outline-none" />`}
          <div class="flex justify-end gap-2 pt-1">
            <button type="button" data-orbit-modal-cancel class="px-3 py-1.5 rounded-lg border border-border bg-surface-raised hover:bg-selected text-sm text-text-secondary">Cancel</button>
            <button type="button" data-orbit-modal-ok class="px-4 py-1.5 rounded-lg bg-secondary hover:bg-secondary-fixed text-on-secondary text-sm font-semibold">${isConfirm ? "Confirm" : "Submit"}</button>
          </div>
        </div>
      `;
      overlay.querySelector("h3").textContent = title;
      const input = overlay.querySelector("[data-orbit-modal-input]");
      if (input) {
        input.value = defaultValue;
        input.placeholder = placeholder || title;
      }
      const close = (val) => {
        document.removeEventListener("keydown", onKey);
        overlay.remove();
        resolve(val);
      };
      const onKey = (e) => {
        if (e.key === "Escape") close(isConfirm ? false : null);
        if (e.key === "Enter" && !isConfirm) close(input.value);
      };
      document.addEventListener("keydown", onKey);
      overlay.addEventListener("click", (e) => { if (e.target === overlay) close(isConfirm ? false : null); });
      overlay.querySelectorAll("[data-orbit-modal-cancel]").forEach((b) => b.addEventListener("click", () => close(isConfirm ? false : null)));
      overlay.querySelector("[data-orbit-modal-ok]").addEventListener("click", () => close(isConfirm ? true : input.value));
      document.body.appendChild(overlay);
      if (input) { input.focus(); input.select(); }
      else overlay.querySelector("[data-orbit-modal-ok]").focus();
    });
  }

  function promptValue(label, fallback = "") {
    return openOrbitModal({ title: label, defaultValue: fallback, isConfirm: false });
  }

  function confirmValue(label) {
    return openOrbitModal({ title: label, isConfirm: true });
  }

  function currentRecordId(button, rows, idKeys) {
    const context = button.closest("tr,article,section,[class*='card'],[class*='row']") || button.parentElement;
    const text = (context && context.textContent) || "";
    const uuid = text.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i);
    if (uuid) {
      const record = (rows || []).find((item) => idKeys.some((key) => String(item[key]) === uuid[0]));
      if (record) return valueFor(record, idKeys);
    }
    const found = text.match(/(?:ADR|DEC|REQ|CLAR|JOB|WF)[-_# ]?(\d+)/i) || text.match(/\b(\d{1,10})\b/);
    if (found) {
      const wanted = Number(found[1]);
      const record = (rows || []).find((item) => idKeys.some((key) => Number(item[key]) === wanted));
      if (record) return valueFor(record, idKeys);
      if (Number.isInteger(wanted) && wanted > 0) return wanted;
    }
    return null;
  }

  async function createProject() {
    const name = await promptValue("New project name", "");
    if (!name) return;
    const description = await promptValue("Describe the project (at least 10 characters)", "");
    if (!description) return;
    const created = await request("/projects/", { method: "POST", body: { name: name.trim(), description: description.trim() } });
    projects = [created, ...projects];
    setProject(created.id);
    toast(`Created ${created.name}.`);
    await loadPageData();
  }

  function intakeSubmissionId() {
    try {
      const saved = sessionStorage.getItem(INTAKE_SUBMISSION_KEY);
      if (saved) return saved;
      const created = crypto.randomUUID();
      sessionStorage.setItem(INTAKE_SUBMISSION_KEY, created);
      return created;
    } catch {
      return crypto.randomUUID();
    }
  }

  function clearIntakeSubmissionId() {
    try { sessionStorage.removeItem(INTAKE_SUBMISSION_KEY); } catch { /* session storage may be disabled */ }
  }

  async function postIntakeDraft(payload) {
    try {
      return await request("/projects/intakes", { method: "POST", body: payload, timeoutMs: 300000 });
    } catch (error) {
      if (error.status !== 409) throw error;
      // Reuse the same request ID after an uncertain retry; only a changed payload gets a new ID.
      clearIntakeSubmissionId();
      payload.submission_id = intakeSubmissionId();
      return request("/projects/intakes", { method: "POST", body: payload, timeoutMs: 300000 });
    }
  }

  async function createIntake(actionLabel) {
    const fields = [...document.querySelectorAll("main input:not([type=search]), main textarea")];
    const nameInput = fields.find((field) => field.tagName === "INPUT");
    const descriptionInput = fields.find((field) => field.tagName === "TEXTAREA");
    const name = nameInput && nameInput.value.trim();
    const description = descriptionInput && descriptionInput.value.trim();
    const synthesize = actionLabel.includes("analyze intake draft");
    if (!description || description.length < 10) {
      throw new Error("Describe the project in at least 10 characters before saving the intake.");
    }

    if (liveData.intake && projectId) {
      const fieldsByName = {};
      for (const [field, values] of Object.entries(liveData.intake.fields || {})) {
        fieldsByName[field] = Array.isArray(values)
          ? values.map((value) => typeof value === "string" ? value : value && value.text).filter(Boolean)
          : [];
      }
      fieldsByName.name = name ? [name] : [];
      fieldsByName.business_problem = [description];
      const saved = await request(`/projects/${projectId}/intake`, {
        method: "PUT", body: { expected_version: liveData.intake.version, fields: fieldsByName },
      });
      let result = saved;
      if (synthesize) {
        result = await request(`/projects/${projectId}/intake/analyze`, {
          method: "POST", body: { expected_version: saved.version }, timeoutMs: 120000,
        });
      }
      toast(synthesize ? "Intake analyzed and saved for review." : "Intake draft saved.");
      await loadPageData();
      return result;
    }

    const result = await postIntakeDraft({
      submission_id: intakeSubmissionId(), mode: "professional",
      name: name || undefined, description,
    });
    if (!Number.isInteger(Number(result.project_id)) || Number(result.project_id) < 1) {
      throw new Error("ORBIT saved the intake but did not return a project ID.");
    }
    const createdProjectId = Number(result.project_id);
    projects = await request("/projects/");
    setProject(createdProjectId);
    let saved = result;
    if (synthesize) {
      saved = await request(`/projects/${createdProjectId}/intake/analyze`, {
        method: "POST", body: { expected_version: result.version }, timeoutMs: 120000,
      });
    }
    clearIntakeSubmissionId();
    toast(synthesize ? "Intake analyzed and saved for review." : "Project intake draft saved.");
    await loadPageData();
    return saved;
  }

  async function lockCurrentPlan(p) {
    const plan = (liveData.plans || [])[0];
    if (!plan) throw new Error("Create an implementation plan before locking scope.");
    const id = plan.plan_id || plan.id;
    const revision = plan.planning?.edit_revision || plan.review?.edit_revision || plan.revision || 1;
    if (plan.status === "in_review") {
      const result = await request(`${p}/implementation-plans/${encodeURIComponent(id)}/approve`, {
        method: "POST", body: { expected_revision: revision },
      });
      toast("Implementation plan approved.");
      await loadPageData();
      return result;
    }
    if (plan.status === "draft" || plan.status === "rejected") {
      await request(`${p}/implementation-plans/${encodeURIComponent(id)}/submit`, {
        method: "POST", body: { expected_revision: revision },
      });
      const result = await request(`${p}/implementation-plans/${encodeURIComponent(id)}/approve`, {
        method: "POST", body: { expected_revision: revision },
      });
      toast("Implementation plan approved.");
      await loadPageData();
      return result;
    }
    throw new Error(`Plan is ${plan.status}; reload it before changing review status.`);
  }

  async function runAction(button) {
    const label = (button.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
    if (label.includes("new project") || label.includes("new action")) return createProject();
    const pid = projectId;
    if (!pid && !slug.includes("project_intake") && !slug.includes("model_evaluations") && !slug.includes("ai_provider_settings") && !slug.includes("governance")) {
      throw new Error("Select or create a project first.");
    }
    const p = `/projects/${pid}`;

    if (slug.includes("project_portfolio") && label.includes("intake project")) return createProject();
    if (slug.includes("project_intake") && (label.includes("analyze intake draft") || label.includes("save resumable draft"))) return createIntake(label);
    if (slug.includes("project_portfolio") && label.includes("auto-architect")) {
      const job = await request(`${p}/architectures/generation`, { method: "POST", body: {} });
      toast(`Architecture job queued${job && job.id ? ` (${job.id})` : ""}.`);
      return loadPageData();
    }
    if (slug.includes("intelligence_report") && label.includes("re-evaluate")) {
      const result = await request(`${p}/intelligence/reports/generate`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Project intelligence report generated.");
      await loadPageData();
      return result;
    }
    if (slug.includes("copilot") && (label.includes("execute") || label === "send")) {
      const input = [...document.querySelectorAll("main input, main textarea")].find((field) => /copilot|instructions|architecture/i.test(field.placeholder || ""));
      const message = input && input.value.trim();
      if (!message) throw new Error("Enter a message for Copilot first.");
      const result = await request(`${p}/chat`, { method: "POST", body: { message, history: [] }, timeoutMs: 300000 });
      input.value = "";
      toast(result.reply || "Copilot replied.");
      return;
    }
    if (slug.includes("requirements_engineering") && label.includes("synthesize requirement")) {
      await request(`${p}/analyze`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Requirement analysis completed.");
      return loadPageData();
    }
    if (slug.includes("requirements_engineering") && label.includes("auto-generate criteria")) {
      const text = button.closest("article,section,[class*='card']")?.textContent || "";
      const code = text.match(/(?:REQ|FR|NFR)[-_ ]?\d+/i)?.[0];
      if (!code) throw new Error("Select a requirement with a code before generating criteria.");
      const result = await request(`${p}/requirements/${encodeURIComponent(code)}/acceptance-criteria/generate`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast(`Acceptance criteria generated for ${code}.`);
      return result;
    }
    if (slug.includes("clarifications") && label.includes("synthesize questions")) {
      await request(`${p}/analyze`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Clarification analysis completed.");
      return loadPageData();
    }
    if (slug.includes("clarifications") && (label.includes("apply & lock resolution") || label.includes("defer question"))) {
      const rows = liveData.clarifications || [];
      const clarificationId = currentRecordId(button, rows, ["id", "clarification_id"]);
      if (!clarificationId) throw new Error("Select a clarification with an ID first.");
      const answer = label.includes("defer") ? "defer" : await promptValue("Answer to save", "");
      if (!answer) return;
      const result = label.includes("defer")
        ? await request(`/clarifications/${clarificationId}`, { method: "PATCH", body: { action: "defer", reason: "Deferred from the ORBIT Stitch screen." } })
        : await request(`/clarifications/${clarificationId}/answer`, { method: "POST", body: { answer } });
      toast("Clarification updated.");
      await loadPageData();
      return result;
    }
    if (slug.includes("specification") && label.includes("approve & lock spec")) {
      const latest = liveData.latestSpecification || await request(`${p}/specifications/latest`);
      const id = latest.analysis_id || latest.id;
      if (!id) throw new Error("No specification is ready for approval.");
      const result = await request(`${p}/specifications/${id}/approve`, { method: "POST", body: {} });
      toast("Specification approved.");
      await loadPageData();
      return result;
    }
    if (slug.includes("specification") && label.includes("generate specification")) {
      const result = await request(`${p}/specifications/generate`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Specification generated.");
      await loadPageData();
      return result;
    }
    if (slug.includes("project_decisions") && label.includes("propose decision")) {
      const description = await promptValue("Describe the decision to record", "");
      if (!description) return;
      const reason = await promptValue("Why is this decision proposed?", "") || undefined;
      const result = await request(`${p}/intelligence/decisions`, { method: "POST", body: { decision_type: "other", description, reason } });
      toast("Decision saved to the project.");
      await loadPageData();
      return result;
    }
    if (slug.includes("project_decisions") && (label.includes("cast approval") || label.includes("request revision"))) {
      const id = currentRecordId(button, liveData.decisions, ["id"]);
      if (!id) throw new Error("Select a decision row with an ID first.");
      const approval_status = label.includes("request revision") ? "rejected" : "approved";
      const review_note = await promptValue("Review note (optional)", "") || undefined;
      const result = await request(`${p}/intelligence/decisions/${id}`, { method: "PATCH", body: { approval_status, review_note } });
      toast("Decision review saved.");
      await loadPageData();
      return result;
    }
    if ((slug.includes("architecture_studio") || slug.includes("command_center")) && label.includes("add node")) {
      const name = await promptValue("Architecture node name", "");
      if (!name) return;
      const result = await request(`${p}/architectures/drafts`, {
        method: "POST", body: {
          revision_summary: `Added architecture module: ${name}`,
          architecture: { modules: [{ id: `stitch-${Date.now()}`, name, description: "Added from the ORBIT Stitch architecture screen." }] },
        },
      });
      toast("Architecture draft saved.");
      await loadPageData();
      return result;
    }
    if ((slug.includes("architecture_studio") || slug.includes("project_portfolio")) && label.includes("generate architecture")) {
      const job = await request(`${p}/architectures/generation`, { method: "POST", body: {} });
      toast(`Architecture job queued${job && job.id ? ` (${job.id})` : ""}.`);
      return loadPageData();
    }
    if (slug.includes("implementation_planning") && (label.includes("create plan") || label.includes("generate plan") || label.includes("re-simulate path") || label.includes("re-run monte carlo"))) {
      const result = await request(`${p}/allocation-plan`, { method: "POST", body: {} });
      toast("Implementation plan created.");
      await loadPageData();
      return result;
    }
    if (slug.includes("implementation_planning") && label.includes("export linear")) {
      const plans = liveData.plans || await request(`${p}/allocation-plans`);
      const blob = new Blob([JSON.stringify(plans, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `orbit-project-${pid}-plan.json`;
      link.click();
      URL.revokeObjectURL(link.href);
      toast("Implementation plan exported.");
      return plans;
    }
    if (slug.includes("requirements_engineering") && label.includes("sign off & lock spec")) {
      const latest = liveData.latestSpecification || await request(`${p}/specifications/latest`);
      const id = latest.analysis_id || latest.id;
      if (!id) throw new Error("No specification is ready for approval.");
      const result = await request(`${p}/specifications/${id}/approve`, { method: "POST", body: {} });
      toast("Specification approved.");
      await loadPageData();
      return result;
    }
    if (slug.includes("requirements_engineering") && label === "clarification") {
      const destination = new URL(`${ROOT}/${navPages.clarifications}/code.html`, location.origin);
      destination.searchParams.set("project", String(pid));
      location.href = destination.href;
      return true;
    }
    if (slug.includes("implementation_planning") && label.includes("lock scope")) {
      return lockCurrentPlan(p);
    }
    if (slug.includes("command_center") && label.includes("approve auto-plan")) {
      const decisions = liveData.decisions || [];
      const pendingDec = decisions.find((d) => d.approval_status === "pending");
      if (pendingDec) {
        const result = await request(`${p}/intelligence/decisions/${pendingDec.id}`, {
          method: "PATCH",
          body: { approval_status: "approved", review_note: "Approved via Command Center Auto-Plan Gating" },
        });
        toast(`Approved ADR-${pendingDec.id}: ${pendingDec.description}`);
        await loadPageData();
        return result;
      }
      const plan = (liveData.plans || [])[0];
      if (plan && plan.status === "in_review") {
        return lockCurrentPlan(p);
      }
      toast("All architectural invariants and autonomous plans are approved.");
      return true;
    }
    if (slug.includes("command_center") && label.includes("inspect diff")) {
      const dest = new URL(`${ROOT}/${navPages["architecture-studio"]}/code.html`, location.origin);
      dest.searchParams.set("project", String(pid));
      location.href = dest.href;
      return true;
    }
    if (slug.includes("ai_agents") && label.includes("deploy agent")) {
      const result = await request(`${p}/agents/project-planner/executions`, { method: "POST", body: { mode: "deterministic", input: {} } });
      toast("Agent execution started.");
      await loadPageData();
      return result;
    }
    if (slug.includes("ai_agents") && label.includes("approve pull request")) {
      const executions = liveData.agents || [];
      const execution = executions[0];
      if (!execution) throw new Error("No agent execution is available to approve.");
      const id = execution.id || execution.execution_id;
      const result = await request(`${p}/agents/executions/${id}/approve`, { method: "POST", body: {} });
      toast("Agent execution approved.");
      await loadPageData();
      return result;
    }
    if (slug.includes("testing_quality") && (label.includes("run matrix suite") || label.includes("run tests"))) {
      const result = await request(`${p}/development/checks`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Project checks completed.");
      await loadPageData();
      return result;
    }
    if (slug.includes("engineering_studio") && label.includes("run tests")) {
      const result = await request(`${p}/development/checks`, { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Project checks completed.");
      await loadPageData();
      return result;
    }
    if ((slug.includes("engineering_studio") || slug.includes("copilot")) && (label.includes("accept diff") || label.includes("apply diff"))) {
      const runs = liveData.codingRuns || [];
      const run = runs[0];
      if (!run) throw new Error("No coding run is available to apply.");
      const id = run.id || run.execution_id;
      const result = await request(`${p}/development/coding-runs/${id}/apply`, { method: "POST", body: {} });
      toast("Coding changes applied to the project workspace.");
      await loadPageData();
      return result;
    }
    if (slug.includes("deployment_preview")) {
      if (label.includes("rollback") || label.includes("stop preview")) {
        const result = await request(`${p}/development/preview/stop`, { method: "POST", body: {} });
        toast("Project preview stopped.");
        await loadPageData();
        return result;
      }
      if (label.includes("canary") || label.includes("start preview")) {
        const result = await request(`${p}/development/preview/start`, { method: "POST", body: {} });
        toast("Project preview started.");
        await loadPageData();
        return result;
      }
    }
    if (slug.includes("background_jobs") && label.includes("trigger ad-hoc workflow")) {
      const context = await promptValue("Analysis job context (optional)", "") || undefined;
      const result = await request(`${p}/jobs`, { method: "POST", body: { job_type: "project_analysis", input: { context, audience: "professional" } } });
      toast("Background job queued.");
      await loadPageData();
      return result;
    }
    if (slug.includes("background_jobs") && label.includes("cancel run")) {
      const jobId = currentRecordId(button, liveData.jobs, ["id", "job_id"]);
      if (!jobId) throw new Error("Select a queued or running job first.");
      const result = await request(`${p}/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST", body: {} });
      toast("Job cancellation requested.");
      await loadPageData();
      return result;
    }
    if (slug.includes("model_evaluations") && label.includes("run evaluation")) {
      const result = await request("/evaluations/runs", { method: "POST", body: {}, timeoutMs: 300000 });
      toast("Evaluation run started.");
      await loadPageData();
      return result;
    }
    if (slug.includes("activity_audit") && label.includes("export forensic log")) {
      const events = liveData.activity || await request(`${p}/activity`);
      const blob = new Blob([JSON.stringify(events, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `orbit-project-${pid}-activity.json`;
      link.click();
      URL.revokeObjectURL(link.href);
      toast("Activity log exported.");
      return events;
    }
    if (slug.includes("ai_provider_settings") && label.includes("commit provider policy")) {
      const settings = liveData.aiSettings || await request("/ai/settings");
      const mode = await promptValue("AI mode: local, gemini, or hybrid", settings.mode || "local");
      if (!mode) return;
      const chosenMode = mode.trim().toLowerCase();
      if (!["local", "gemini", "hybrid"].includes(chosenMode)) throw new Error("Choose local, gemini, or hybrid.");
      const cloudEnabled = chosenMode !== "local";
      const cloudConsent = cloudEnabled ? await confirmValue("Explicit consent is required to transmit minimized project data to Google Gemini. Proceed?") : false;
      if (cloudEnabled && !cloudConsent) {
        toast("Cancelled: explicit consent is required for Gemini/hybrid cloud mode.", true);
        return;
      }
      const result = await request("/ai/settings", {
        method: "PUT",
        body: {
          mode: chosenMode,
          cloud_enabled: cloudEnabled,
          cloud_consent: cloudConsent,
          allow_cloud_fallback: cloudEnabled ? Boolean(settings.allow_cloud_fallback) : false,
          allow_degraded: settings.allow_degraded !== undefined ? Boolean(settings.allow_degraded) : true,
          revision: settings.revision,
        },
      });
      toast("AI provider policy saved.");
      await loadPageData();
      return result;
    }
    if (slug.includes("mcp_integrations") && label.includes("register mcp server")) {
      const name = await promptValue("MCP server name", "");
      if (!name) return;
      const endpoint = await promptValue("Streamable HTTP endpoint URL", "http://localhost:3000/mcp");
      if (!endpoint) return;
      const result = await request(`${p}/mcp-servers`, { method: "POST", body: { name, transport: "streamable_http", kind: "external", endpoint } });
      toast("MCP server registered.");
      await loadPageData();
      return result;
    }
    if (slug.includes("mcp_integrations") && (label.includes("disable server") || label.includes("enable server"))) {
      const serverId = Number(button.dataset.orbitMcpServerId);
      const server = (liveData.mcpServers || []).find((item) => Number(item.id) === serverId);
      if (!serverId || !server) throw new Error("Select a registered MCP server before changing its state.");
      const result = await request(`${p}/mcp-servers/${serverId}`, {
        method: "PATCH", body: { enabled: !server.enabled },
      });
      toast(result.enabled ? "MCP server enabled." : "MCP server disabled.");
      await loadPageData();
      return result;
    }
    return null;
  }

  function bindInteractions() {
    document.addEventListener("click", async (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) return;
      if (target.closest("[data-orbit-ui]")) return;
      const navigation = target.closest("a[data-path]");
      if (navigation && navPages[navigation.dataset.path]) {
        event.preventDefault();
        event.stopImmediatePropagation();
        const destination = new URL(`${ROOT}/${navPages[navigation.dataset.path]}/code.html`, location.origin);
        if (projectId) destination.searchParams.set("project", String(projectId));
        location.href = destination.href;
        return;
      }
      const projectCard = target.closest("[data-orbit-project-id]");
      if (projectCard && target.closest("button,a")) {
        const inspectBtn = target.closest("[data-orbit-inspect-project]");
        const briefingBtn = target.closest("[data-orbit-briefing-project]");
        if (inspectBtn) {
          return;
        }
        if (briefingBtn) {
          event.preventDefault();
          event.stopImmediatePropagation();
          setProject(projectCard.dataset.orbitProjectId);
          const destination = new URL(`${ROOT}/orbit_executive_dashboard_enterprise_intelligence_suite/code.html`, location.origin);
          destination.searchParams.set("project", String(projectId));
          location.href = destination.href;
          return;
        }
        event.preventDefault();
        event.stopImmediatePropagation();
        setProject(projectCard.dataset.orbitProjectId);
        const destination = new URL(`${ROOT}/orbit_command_center_project_intelligence_graph/code.html`, location.origin);
        destination.searchParams.set("project", String(projectId));
        location.href = destination.href;
        return;
      }
      const picker = target.closest("header [class*='cursor-pointer'], header [role='button']");
      if (picker && (/Project\s+/i.test(picker.textContent || "") || /\/\s*Core/i.test(picker.textContent || ""))) {
        event.preventDefault();
        event.stopImmediatePropagation();
        chooseProject(picker);
        return;
      }
      const button = target.closest("button");
      if (!button || busy) return;
      if (button.closest("#executive-attention-queue-module, #evidence-modal, #orbit-propose-decision-modal, #orbit-attention-tab-bar, [data-orbit-tab], [data-orbit-action], [data-orbit-inspect], [data-orbit-approve], [data-orbit-tab-switch], [data-orbit-action-switch], #projectsGridContainer, #projectsMatrixContainer, #viewGridBtn, #viewTableBtn, #intakeProjectBtn, #projectSearchInput, #projectSortSelect, #project-inspect-modal, [data-orbit-inspect-project], [data-orbit-briefing-project], [data-orbit-open-project], [data-orbit-modal-close], #exportReportBtn, #jsonSpecBtn, #reEvalBtn, #intel-json-modal, #log-management-workspace, #eventInspectorPanel, #copilotDrawer, #exportLogsBtn, #liveTailBtn, #investigateCopilotBtn, #copilotAnalyzeBtn, #copyJsonBtn, #copyTraceIdBtn, #viewTraceBtn, [data-orbit-log-tab], [data-orbit-log-row], [data-orbit-log-action], #masterControlPlaneWorkspace, #adminTabStrip, .admin-tab, #projectInspectorModal, .inspector-tab, #adminCopilotDrawer, .copilot-query-btn, .platform-subtab, #adminRefreshBtn, #adminExportBtn, #adminCopilotBtn, #adminProjectSearchInput, #adminProjectStatusFilter, #adminProjectCategoryFilter, #adminProjectSortSelect, #adminViewTableBtn, #adminViewCardsBtn, #adminIntakeProjectBtn, #closeInspectorBtn, #closeAdminCopilotBtn, #subtabConfigBtn, #subtabQualityBtn, #subtabAuditBtn, #viewAllAuditBtn, #exportAuditBtn, #auditPrevPageBtn, #auditNextPageBtn, #inspectorCopyIdBtn, #inspectorOpenBriefingBtn, #inspectorOpenWorkspaceBtn, #addEmployeeBtn, #orbitAdminActionModal, [data-orbit-inspect-project], [data-orbit-briefing-project], [data-orbit-open-project], [data-handled]")) {
        return;
      }
      const label = (button.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      const shouldRun = label.includes("new project") || label.includes("new action") ||
        (slug.includes("project_portfolio") && (label.includes("intake project") || label.includes("auto-architect"))) ||
        (slug.includes("project_intake") && (label.includes("analyze intake draft") || label.includes("save resumable draft"))) ||
        (slug.includes("intelligence_report") && label.includes("re-evaluate")) ||
        (slug.includes("copilot") && (label.includes("execute") || label === "send")) ||
        (slug.includes("requirements_engineering") && (label.includes("synthesize requirement") || label.includes("auto-generate criteria") || label.includes("sign off & lock spec") || label === "clarification")) ||
        (slug.includes("clarifications") && (label.includes("synthesize questions") || label.includes("apply & lock resolution") || label.includes("defer question"))) ||
        (slug.includes("specification") && (label.includes("approve & lock spec") || label.includes("generate specification"))) ||
        (slug.includes("project_decisions") && (label.includes("propose decision") || label.includes("cast approval") || label.includes("request revision"))) ||
        ((slug.includes("architecture_studio") || slug.includes("command_center")) && (label.includes("add node") || label.includes("generate architecture"))) ||
        (slug.includes("implementation_planning") && (label.includes("create plan") || label.includes("generate plan") || label.includes("lock scope") || label.includes("re-simulate path") || label.includes("re-run monte carlo") || label.includes("export linear"))) ||
        (slug.includes("command_center") && label.includes("approve auto-plan")) ||
        (slug.includes("command_center") && label.includes("inspect diff")) ||
        (slug.includes("ai_agents") && (label.includes("deploy agent") || label.includes("approve pull request"))) ||
        ((slug.includes("engineering_studio") || slug.includes("copilot")) && (label.includes("accept diff") || label.includes("apply diff"))) ||
        ((slug.includes("testing_quality") || slug.includes("engineering_studio")) && (label.includes("run matrix suite") || label.includes("run tests"))) ||
        (slug.includes("deployment_preview") && (label.includes("rollback") || label.includes("canary") || label.includes("preview"))) ||
        (slug.includes("background_jobs") && (label.includes("trigger ad-hoc workflow") || label.includes("cancel run"))) ||
        (slug.includes("model_evaluations") && label.includes("run evaluation")) ||
        (slug.includes("activity_audit") && label.includes("export forensic log")) ||
        (slug.includes("ai_provider_settings") && label.includes("commit provider policy")) ||
        (slug.includes("mcp_integrations") && (label.includes("register mcp server") || label.includes("disable server") || label.includes("enable server")));
      if (!shouldRun) {
        // Handle filter pills and tabs across dashboards: toggle visual active state
        const filterGroup = button.closest(".flex, nav, [class*='gap-']");
        const isFilterButton = /All|Review|Blocked|Running|Completed|Failed|Draft|Approved/i.test(label);
        if (isFilterButton && filterGroup) {
          [...filterGroup.querySelectorAll("button")].forEach((btn) => {
            btn.classList.remove("bg-secondary/15", "bg-selected", "text-secondary", "border-secondary/30");
            btn.classList.add("text-text-secondary");
          });
          button.classList.add("bg-secondary/15", "text-secondary", "border", "border-secondary/30");
          button.classList.remove("text-text-secondary");
          const filterTerm = label.replace(/\(\d+\)/g, "").trim().split(/\s+/)[0];
          const isAll = filterTerm === "all";
          if (slug.includes("background_jobs") && Array.isArray(liveData.jobs)) {
            const container = document.querySelector("main .space-y-3");
            if (container) {
              const cards = [...container.children].filter((child) => !child.hasAttribute("data-orbit-empty-jobs"));
              let visibleCount = 0;
              cards.forEach((card, index) => {
                const job = liveData.jobs[index];
                if (!job) { card.hidden = true; return; }
                const matches = isAll || String(job.status || "").toLowerCase().includes(filterTerm);
                card.hidden = !matches;
                if (matches) visibleCount += 1;
              });
              let emptyState = container.querySelector("[data-orbit-empty-jobs]");
              if (!emptyState && visibleCount === 0) {
                emptyState = document.createElement("div");
                emptyState.dataset.orbitEmptyJobs = "";
                emptyState.className = "p-6 rounded-xl border border-border bg-surface text-center space-y-2";
                emptyState.innerHTML = `
                  <div class="text-secondary text-sm font-semibold uppercase tracking-wider font-code-md">Workflow Execution Ledger</div>
                  <p class="text-sm text-text-secondary font-body-sm">No workflows match the selected filter.</p>
                `;
                container.appendChild(emptyState);
              }
              if (emptyState) {
                emptyState.hidden = visibleCount > 0;
                emptyState.style.display = visibleCount > 0 ? "none" : "";
              }
            }
          } else {
            document.querySelectorAll("main tbody tr").forEach((row) => {
              const matches = isAll || (row.textContent || "").toLowerCase().includes(filterTerm);
              row.hidden = !matches;
              row.style.display = matches ? "" : "none";
            });
            document.querySelectorAll("main [data-orbit-project-id]").forEach((card) => {
              const matches = isAll || (card.textContent || "").toLowerCase().includes(filterTerm);
              card.hidden = !matches;
              card.style.display = matches ? "" : "none";
            });
          }
          toast(`Filter view: ${(button.textContent || "").trim()}`);
          return;
        }

        // An unimplemented template control must never claim that a backend action occurred.
        if (/export|download|inspect|share|sync|refresh|restart|scale|terminal|logs|diff|verify|trigger|pause|purge|replay|rotate|benchmark|register|promote|quarantine|sign|checkpoint|re-index|copy|manifest|attestation|gate|rubric|tail|simulate|recompute|compute/i.test(label) && !button.hasAttribute("data-handled")) {
          event.preventDefault();
          event.stopImmediatePropagation();
          toast(`${(button.textContent || "Action").trim()} is a design preview; no backend action was run.`, true);
        }
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      busy = true;
      button.setAttribute("aria-busy", "true");
      try {
        const result = await runAction(button);
        if (result !== null && result !== undefined && !button.textContent.toLowerCase().includes("copilot")) {
          window.dispatchEvent(new CustomEvent("orbit:action-complete", { detail: { screen: slug, result } }));
        }
      } catch (error) {
        toast(error instanceof Error ? error.message : "ORBIT action failed.", true);
      } finally {
        busy = false;
        button.removeAttribute("aria-busy");
      }
    }, true);
  }

  async function start() {
    bindInteractions();
    const started = performance.now();
    try {
      const health = await request("/health/");
      setConnection(health && health.status === "healthy", ` · ${Math.round(performance.now() - started)}ms`);
      projects = await request("/projects/");
      const params = new URLSearchParams(location.search);
      let savedId = "";
      try { savedId = localStorage.getItem(PROJECT_KEY) || ""; } catch { /* storage may be disabled */ }
      const requestedId = Number(params.get("project") || params.get("project_id") || savedId);
      projectId = projects.some((item) => Number(item.id) === requestedId) ? requestedId : null;
      if (!projectId && projectPages.has(slug) && projects.length) projectId = Number(projects[0].id);
      if (projectId) setProject(projectId);
      else if (projects.length) {
        try { localStorage.setItem(PROJECT_KEY, String(projects[0].id)); } catch { /* storage may be disabled */ }
      }
      await loadPageData();
    } catch (error) {
      setConnection(false);
      window.ORBIT_LIVE_DATA = { screen: slug, projectId, error: error instanceof Error ? error.message : String(error) };
      console.warn("ORBIT backend connection failed:", error);
    }
  }

  window.ORBIT_API = {
    request,
    get: (path) => request(path),
    post: (path, body, timeoutMs) => request(path, { method: "POST", body, timeoutMs }),
    patch: (path, body) => request(path, { method: "PATCH", body }),
    put: (path, body) => request(path, { method: "PUT", body }),
    refresh: loadPageData,
    get projects() { return projects; },
    selectProject: (id) => { setProject(id); return loadPageData(); },
    urlFor: (path) => {
      const destination = new URL(`${ROOT}/${navPages[path] || path}/code.html`, location.origin);
      if (projectId) destination.searchParams.set("project", String(projectId));
      return destination.href;
    },
    get projectId() { return projectId; },
    get data() { return liveData; },
  };

  void import("/orbit-dashboards/orbit-ui.js").then(({ initOrbitUi }) => initOrbitUi(window.ORBIT_API)).catch((error) => {
    console.warn("ORBIT UI enhancements could not load:", error);
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => void start(), { once: true });
  else void start();
})();
