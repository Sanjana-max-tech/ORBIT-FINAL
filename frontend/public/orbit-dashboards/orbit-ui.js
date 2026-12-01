const phases = [
  ["01 / INITIATIVE DISCOVERY & INTAKE", /portfolio|management|intake|intelligence-report|project-intelligence|attention-queue|command-center/],
  ["02 / FORMAL SPECIFICATION & GOVERNANCE", /requirements|clarifications|specification|project-decisions/],
  ["03 / SYSTEM ARCHITECTURE & BLUEPRINTS", /architecture-studio/],
  ["04 / AUTONOMOUS EXECUTION & CODE", /implementation|allocation|workforce|engineering-studio|ai-agents|mcp-integrations/],
  ["05 / VERIFICATION & INFRASTRUCTURE", /testing|deployment|background-jobs|activity|execution-history|observability|evaluations|governance|settings|log-management/],
];

export function initOrbitUi(api) {
  if (window.ORBIT_UI) return;
  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = "/orbit-dashboards/orbit-ui.css";
  document.head.append(stylesheet);

  const ui = { notify, openDock, closeDock, openDetails, openPalette };
  window.ORBIT_UI = ui;

  let drawer = null;
  let drawerKind = null;
  let drawerController = null;
  let drawerInterval = null;
  let palette = null;
  let paletteFocus = null;
  let loading = null;
  let toastTimer = null;
  let chatHistory = [];
  let currentProject = api.projectId;

  function stop(event) { event.preventDefault(); event.stopPropagation(); event.stopImmediatePropagation(); }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function phaseFor(path) {
    const idx = phases.findIndex(([, pattern]) => pattern.test(path));
    return idx >= 0 ? idx : 0;
  }

  function navigate(path) {
    location.href = api.urlFor(path);
  }

  function setupNavigation() {
    const sidebar = [...document.querySelectorAll("aside")].find((node) => node.classList.contains("left-0") && node.querySelector("nav a[data-path]"));
    if (!sidebar) return;
    sidebar.dataset.orbitUiSidebar = "";
    const nav = sidebar.querySelector("nav");
    if (!nav) return;
    const links = [...nav.querySelectorAll("a[data-path]")];
    const groups = phases.map(([title], index) => {
      const section = el("section", "orbit-ui-nav-group");
      const toggle = el("button", "orbit-ui-nav-toggle", title);
      const list = el("div", "orbit-ui-nav-list");
      const key = `orbit.ui.phase.${index}`;
      let open = true;
      try { open = sessionStorage.getItem(key) !== "closed"; } catch { /* optional storage */ }
      toggle.type = "button";
      toggle.dataset.orbitUi = "";
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-controls", `orbit-ui-phase-${index}`);
      list.id = `orbit-ui-phase-${index}`;
      list.hidden = !open;
      toggle.addEventListener("click", (event) => {
        stop(event);
        list.hidden = !list.hidden;
        toggle.setAttribute("aria-expanded", String(!list.hidden));
        try { sessionStorage.setItem(key, list.hidden ? "closed" : "open"); } catch { /* optional storage */ }
      });
      section.append(toggle, list);
      return { section, list, toggle };
    });
    nav.replaceChildren(...groups.map(({ section }) => section));
    for (const link of links) {
      const label = (link.textContent || "").replace(/\s+/g, " ").trim();
      link.title = label;
      link.setAttribute("aria-label", label);
      link.href = api.urlFor(link.dataset.path);
      const active = location.pathname.includes(`/${api.urlFor(link.dataset.path).split("/").slice(-2, -1)[0]}/`);
      if (active) link.setAttribute("aria-current", "page");
      const phaseIdx = phaseFor(link.dataset.path);
      groups[phaseIdx]?.list.append(link);
    }
    groups.forEach(({ section }) => { if (!section.querySelector("a")) section.hidden = true; });

    function updateBadges() {
      const data = api.data || {};
      const counts = [
        api.projects ? api.projects.length : null,
        Array.isArray(data.requirements) ? data.requirements.length : Array.isArray(data.clarifications) ? data.clarifications.length : null,
        Array.isArray(data.architectures) ? data.architectures.length : null,
        Array.isArray(data.jobs) ? data.jobs.filter((job) => ["queued", "running"].includes(job.status)).length : null,
        null,
      ];
      groups.forEach(({ toggle }, index) => {
        toggle.querySelector(".orbit-ui-count")?.remove();
        if (counts[index] === null || counts[index] === undefined) return;
        toggle.append(el("span", "orbit-ui-count", String(counts[index])));
      });
    }
    window.addEventListener("orbit:data-loaded", updateBadges);
    updateBadges();

    const collapse = [...sidebar.querySelectorAll("button")].find((button) => /first_page|last_page/i.test(button.textContent || "") || /collapse navigation/i.test(button.title || ""));
    if (collapse) {
      collapse.dataset.orbitUi = "";
      collapse.title = "Collapse or expand navigation";
      collapse.setAttribute("aria-label", collapse.title);
      const shell = [...document.querySelectorAll("div")].find((node) => node.classList.contains("pl-60") && node.querySelector("main"));
      if (shell) shell.dataset.orbitUiMain = "";
      document.querySelectorAll("header.fixed").forEach((header) => {
        if (header.className.includes("left-60") || header.className.includes("left-[240px]")) header.dataset.orbitUiHeader = "";
      });
      const iconSpan = collapse.querySelector(".material-symbols-outlined");
      const apply = (closed) => {
        document.body.classList.toggle("orbit-ui-collapsed", closed);
        collapse.setAttribute("aria-expanded", String(!closed));
        collapse.title = closed ? "Expand navigation" : "Collapse navigation";
        if (iconSpan) iconSpan.textContent = closed ? "last_page" : "first_page";
      };
      let initiallyClosed = false;
      try { initiallyClosed = localStorage.getItem("orbit.ui.sidebar") === "closed"; } catch { /* optional storage */ }
      apply(initiallyClosed);
      collapse.addEventListener("click", (event) => {
        stop(event);
        const closed = !document.body.classList.contains("orbit-ui-collapsed");
        try { localStorage.setItem("orbit.ui.sidebar", closed ? "closed" : "open"); } catch { /* optional storage */ }
        apply(closed);
      });
    }
  }

  function setupRail() {
    const rail = [...document.querySelectorAll("aside")].find((node) => node.classList.contains("right-0") && node.classList.contains("w-12"));
    if (!rail) return;
    for (const button of rail.querySelectorAll("button")) {
      const symbol = button.querySelector(".material-symbols-outlined")?.textContent?.trim();
      const kind = symbol === "auto_awesome" ? "copilot" : symbol === "speed" ? "telemetry" : symbol === "hub" ? "traces" : null;
      if (!kind) continue;
      button.onclick = null;
      button.dataset.orbitUi = "";
      button.setAttribute("aria-label", `Toggle ${kind} inspector`);
      button.setAttribute("aria-expanded", "false");
      button.addEventListener("click", (event) => { stop(event); openDock(kind); });
    }
  }

  function notify(message, isError = false) {
    const prior = document.querySelector(".orbit-ui-toast");
    prior?.remove();
    clearTimeout(toastTimer);
    const box = el("div", `orbit-ui-toast${isError ? " orbit-ui-toast-error" : ""}`);
    box.dataset.orbitUi = "";
    box.setAttribute("role", isError ? "alert" : "status");
    box.append(el("span", "orbit-ui-toast-icon", isError ? "!" : "✓"), el("span", "orbit-ui-toast-text", String(message)));
    const close = el("button", "orbit-ui-toast-close", "✕");
    close.type = "button";
    close.setAttribute("aria-label", "Dismiss notification");
    close.addEventListener("click", () => box.remove());
    box.append(close, el("div", "orbit-ui-toast-progress"));
    if (isError) {
      const details = el("button", "orbit-ui-link", "Details");
      details.type = "button";
      details.addEventListener("click", () => openDetails("ORBIT error", String(message)));
      box.insertBefore(details, close);
    }
    document.body.append(box);
    toastTimer = setTimeout(() => box.remove(), 6000);
  }

  function openDetails(title, data) {
    const overlay = el("div", "orbit-ui-overlay");
    overlay.dataset.orbitUi = "";
    const panel = el("section", "orbit-ui-details");
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-modal", "true");
    const heading = el("h2", "orbit-ui-title", title);
    const close = el("button", "orbit-ui-close", "✕");
    close.type = "button";
    close.setAttribute("aria-label", "Close dialog");
    const priorFocus = document.activeElement;
    const dismiss = () => { overlay.remove(); priorFocus?.focus?.(); };
    close.addEventListener("click", dismiss);
    const pre = el("pre", "orbit-ui-json", typeof data === "string" ? data : JSON.stringify(data, null, 2));
    panel.append(heading, close, pre);
    overlay.append(panel);
    overlay.addEventListener("click", (event) => { if (event.target === overlay) dismiss(); });
    overlay.addEventListener("keydown", (event) => { if (event.key === "Escape") dismiss(); });
    document.body.append(overlay);
    close.focus();
  }

  function closeDock() {
    clearInterval(drawerInterval);
    drawerInterval = null;
    drawerController?.abort();
    drawerController = null;
    drawer?.remove();
    drawer = null;
    drawerKind = null;
    document.querySelectorAll('aside button[aria-label^="Toggle "]').forEach((button) => button.setAttribute("aria-expanded", "false"));
  }

  async function openDock(kind, selectedRecord = null) {
    if (drawerKind === kind) return closeDock();
    closeDock();
    drawerKind = kind;
    drawerController = new AbortController();
    const signal = drawerController.signal;
    drawer = el("aside", "orbit-ui-drawer");
    drawer.dataset.orbitUi = "";
    drawer.setAttribute("aria-label", `${kind} inspector`);
    const header = el("div", "orbit-ui-drawer-head");
    header.append(el("h2", "orbit-ui-title", kind === "copilot" ? "ORBIT Copilot Inspector" : kind === "telemetry" ? "Live Operations & Telemetry" : "System Architecture & Traceability"));
    const close = el("button", "orbit-ui-close", "✕");
    close.type = "button";
    close.setAttribute("aria-label", "Close inspector");
    close.addEventListener("click", closeDock);
    header.append(close);
    const content = el("div", "orbit-ui-drawer-body");
    drawer.append(header, content);
    document.body.append(drawer);
    document.querySelectorAll('aside button[aria-label^="Toggle "]').forEach((button) => button.setAttribute("aria-expanded", String(button.getAttribute("aria-label")?.includes(kind))));
    close.focus();

    if (!api.projectId) {
      content.append(el("p", "orbit-ui-muted", "Select a project to inspect live data."));
      return;
    }

    if (kind === "copilot") {
      const chips = el("div", "orbit-ui-chat-chips");
      const suggestions = [
        "Summarize project status",
        "Audit zero-trust architecture risks",
        "Check requirement coverage",
      ];
      const messages = el("div", "orbit-ui-chat");
      const form = el("form", "orbit-ui-chat-form");
      const input = el("textarea", "orbit-ui-input");
      input.placeholder = "Ask Copilot about this project…";
      input.setAttribute("aria-label", "Ask ORBIT Copilot");
      const send = el("button", "orbit-ui-primary", "Send");
      send.type = "submit";
      form.append(input, send);

      const submitMessage = async (text) => {
        const message = text.trim();
        if (!message) return;
        messages.append(el("p", "orbit-ui-chat-user", message));
        send.disabled = true;
        const thinking = el("p", "orbit-ui-chat-reply", "Copilot analyzing project context…");
        thinking.classList.add("animate-pulse");
        messages.append(thinking);
        messages.scrollTop = messages.scrollHeight;
        try {
          const response = await api.request(`/projects/${api.projectId}/chat`, {
            method: "POST",
            body: { message: message.slice(0, 2500), history: chatHistory.slice(-6) },
            timeoutMs: 300000,
            signal,
          });
          if (signal.aborted) return;
          thinking.classList.remove("animate-pulse");
          thinking.textContent = response.reply || "Copilot processed your instruction.";
          chatHistory.push({ role: "user", text: message.slice(0, 1200) }, { role: "assistant", text: response.reply.slice(0, 1200) });
        } catch (error) {
          if (!signal.aborted) {
            thinking.classList.remove("animate-pulse");
            thinking.textContent = `Error: ${error.message || "Copilot unavailable"}`;
            notify(error.message || "Copilot unavailable", true);
          }
        } finally {
          send.disabled = false;
          messages.scrollTop = messages.scrollHeight;
        }
      };

      suggestions.forEach((text) => {
        const chip = el("button", "orbit-ui-chip", text);
        chip.type = "button";
        chip.addEventListener("click", () => submitMessage(text));
        chips.append(chip);
      });

      content.append(chips, messages, form);
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const msg = input.value;
        input.value = "";
        submitMessage(msg);
      });
      input.focus();
      return;
    }

    content.append(el("p", "orbit-ui-muted", "Loading live project telemetry…"));
    const p = `/projects/${api.projectId}`;
    const paths = kind === "telemetry" ? [
      ["Temporal Workflows", `${p}/jobs`],
      ["Autonomous Agent Runs", `${p}/agents/executions`],
      ["Workforce & Slots", `${p}/workforce/summary`],
    ] : [
      ["Requirements Specification", `${p}/requirements`],
      ["Architecture Topology", `${p}/architectures`],
      ["Executive Intelligence Context", `${p}/intelligence/context`],
    ];

    let refreshing = false;
    const refresh = async () => {
      if (refreshing || signal.aborted) return;
      refreshing = true;
      try {
        const results = await Promise.allSettled(paths.map(([, path]) => api.request(path, { signal })));
        if (signal.aborted) return;
        content.replaceChildren();
        if (kind === "traces" && selectedRecord) {
          const selected = el("section", "orbit-ui-inspector-section");
          selected.append(el("h3", "orbit-ui-subtitle", "Selected record"));
          selected.append(el("p", "orbit-ui-metric", String(selectedRecord.requirement_id || selectedRecord.code || selectedRecord.id || "Record")));
          const details = el("button", "orbit-ui-link", "View record details");
          details.type = "button";
          details.addEventListener("click", () => openDetails("Selected record", selectedRecord));
          selected.append(details);
          content.append(selected);
        }

        const topBar = el("div", "flex items-center justify-between mb-2");
        const statusBadge = el("span", "text-xs font-mono text-secondary flex items-center gap-1");
        statusBadge.textContent = results.some((result) => result.status === "fulfilled")
          ? `Updated ${new Date().toLocaleTimeString()}` : "Data unavailable";
        const refreshButton = el("button", "orbit-ui-link", "Refresh now");
        refreshButton.type = "button";
        refreshButton.addEventListener("click", refresh);
        topBar.append(statusBadge, refreshButton);
        content.append(topBar);

        paths.forEach(([name], index) => {
          const result = results[index];
          const section = el("section", "orbit-ui-inspector-section");
          section.append(el("h3", "orbit-ui-subtitle", name));
          if (result.status === "fulfilled") {
            const value = result.value;
            const count = Array.isArray(value) ? `${value.length} records` :
              name === "Workforce & Slots" && value && typeof value.active_employees === "number"
                ? `${value.active_employees} active employees` : value?.status || "Available";
            section.append(el("p", "orbit-ui-metric", count));
            const button = el("button", "orbit-ui-link", "Inspect JSON details");
            button.type = "button";
            button.addEventListener("click", () => openDetails(name, value));
            section.append(button);
          } else {
            section.append(el("p", "orbit-ui-muted", "Endpoint unavailable for this project state."));
          }
          content.append(section);
        });

        if (kind === "telemetry") {
          const workforce = results[2].status === "fulfilled" ? results[2].value : null;
          if (workforce && typeof workforce === "object" && typeof workforce.available_capacity_hours === "number") {
            const slotSection = el("section", "orbit-ui-inspector-section");
            slotSection.append(el("h3", "orbit-ui-subtitle", "Workforce capacity"));
            slotSection.append(el("p", "orbit-ui-metric", `${workforce.available_capacity_hours} hours available`));
            slotSection.append(el("p", "orbit-ui-muted", `${workforce.assigned_tasks ?? 0} assigned tasks in this project`));
            content.append(slotSection);
          }
          content.append(el("p", "orbit-ui-muted", "CPU, memory, and event latency are not exposed by this API."));
        }
      } finally { refreshing = false; }
    };
    await refresh();
    if (kind === "telemetry" && !signal.aborted) drawerInterval = setInterval(refresh, 15000);
  }

  function setupTables() {
    if (!document.querySelector("main")) return;
    for (const table of document.querySelectorAll("main table")) {
      if (table.dataset.orbitUiTable || table.closest("[class*='editor'], [class*='terminal']")) continue;
      const headers = [...table.querySelectorAll("thead th")];
      if (!headers.length) continue;
      table.dataset.orbitUiTable = "";
      const tools = el("div", "orbit-ui-table-tools");
      tools.dataset.orbitUi = "";
      const search = el("input", "orbit-ui-input");
      search.type = "search";
      search.placeholder = "Search every column…";
      search.setAttribute("aria-label", "Search table rows");
      tools.append(search);
      table.parentElement?.insertBefore(tools, table);

      const applySearch = () => {
        const query = search.value.trim().toLocaleLowerCase();
        let visible = 0;
        for (const row of table.tBodies[0]?.rows || []) {
          const show = !query || row.textContent.toLocaleLowerCase().includes(query);
          row.hidden = !show;
          if (show) visible += 1;
        }
        tools.dataset.count = String(visible);
      };
      search.addEventListener("input", applySearch);

      headers.forEach((header, index) => {
        const label = header.textContent.trim();
        if (!label || /actions?|inspect/i.test(label)) return;
        header.textContent = "";
        const button = el("button", "orbit-ui-sort", `${label} ↕`);
        button.type = "button";
        button.dataset.orbitUi = "";
        button.setAttribute("aria-label", `Sort by ${label}`);
        button.addEventListener("click", (event) => {
          stop(event);
          const ascending = header.getAttribute("aria-sort") !== "ascending";
          headers.forEach((item) => item.removeAttribute("aria-sort"));
          header.setAttribute("aria-sort", ascending ? "ascending" : "descending");
          button.textContent = `${label} ${ascending ? "↑" : "↓"}`;
          const body = table.tBodies[0];
          if (!body) return;
          [...body.rows].sort((a, b) => {
            const x = a.cells[index]?.textContent.trim() || "";
            const y = b.cells[index]?.textContent.trim() || "";
            return (ascending ? 1 : -1) * x.localeCompare(y, undefined, { numeric: true, sensitivity: "base" });
          }).forEach((row) => body.append(row));
          applySearch();
        });
        header.append(button);
      });
      table.orbitUiRefresh = applySearch;
    }

    for (const table of document.querySelectorAll("table[data-orbit-live-table]")) {
      for (const row of table.tBodies[0]?.rows || []) {
        if (!row.orbitRecord || row.querySelector(".orbit-ui-row-actions")) continue;
        const cell = row.lastElementChild;
        if (!cell) continue;
        const actions = el("span", "orbit-ui-row-actions");
        actions.dataset.orbitUi = "";
        const inspect = el("button", "orbit-ui-link", "Quick Review");
        inspect.type = "button";
        inspect.addEventListener("click", (event) => { stop(event); openDetails("Record details", row.orbitRecord); });
        const copy = el("button", "orbit-ui-link", "Copy JSON");
        copy.type = "button";
        copy.addEventListener("click", async (event) => {
          stop(event);
          try { await navigator.clipboard.writeText(JSON.stringify(row.orbitRecord, null, 2)); notify("Record copied."); }
          catch { notify("Clipboard is unavailable.", true); }
        });
        const graph = el("button", "orbit-ui-link", "View project trace");
        graph.type = "button";
        graph.addEventListener("click", (event) => { stop(event); openDock("traces", row.orbitRecord); });
        actions.append(inspect, copy, graph);
        cell.append(actions);
      }
      table.orbitUiRefresh?.();
      const empty = table.orbitUiEmpty ||= el("div", "orbit-ui-empty");
      const hasRecords = [...(table.tBodies[0]?.rows || [])].some((row) => Boolean(row.orbitRecord));
      table.hidden = !hasRecords;
      if (table.previousElementSibling?.classList.contains("orbit-ui-table-tools")) table.previousElementSibling.hidden = !hasRecords;
      if (!hasRecords) {
        const decisions = location.pathname.includes("project_decisions");
        const executions = location.pathname.includes("execution_history");
        const unavailable = (decisions && !Array.isArray(api.data.decisions)) || (executions && !Array.isArray(api.data.executions));
        const destination = decisions ? "specification" : executions ? "ai-agents" : "project-intake";
        empty.replaceChildren(
          el("strong", "", unavailable ? "Project data is unavailable" : decisions ? "No decisions recorded yet" : executions ? "No executions recorded yet" : "No records for this project yet"),
          el("p", "orbit-ui-muted", unavailable ? "The backend could not load these records. Try again." : decisions ? "Review the specification before proposing a decision." : executions ? "Open the agent workspace to start an execution." : "Add project information to begin this workflow."),
        );
        const link = el(unavailable ? "button" : "a", "orbit-ui-link", unavailable ? "Retry loading" : decisions ? "Open specification" : executions ? "Open AI Agents" : "Open project intake");
        if (unavailable) link.addEventListener("click", () => void api.refresh());
        else link.href = api.urlFor(destination);
        empty.append(link);
        table.insertAdjacentElement("afterend", empty);
      } else empty.remove();
    }
  }

  function showLoading() {
    loading?.remove();
    loading = el("div", "orbit-ui-loading");
    loading.setAttribute("aria-label", "Loading project data");
    loading.setAttribute("role", "status");
    loading.append(el("span", "orbit-ui-skeleton"), el("span", "orbit-ui-skeleton"), el("span", "orbit-ui-skeleton"));
    document.querySelector("main")?.prepend(loading);
  }
  function hideLoading() { loading?.remove(); loading = null; }

  function openPalette(initial = "") {
    if (palette) return;
    paletteFocus = document.activeElement;
    palette = el("div", "orbit-ui-overlay");
    palette.dataset.orbitUi = "";
    const dialog = el("section", "orbit-ui-palette");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-label", "ORBIT command palette");

    const input = el("input", "orbit-ui-input");
    input.type = "search";
    input.placeholder = "Type to search screens, # for projects, > for actions, ? for Copilot…";
    input.value = initial;

    const list = el("div", "orbit-ui-palette-results");
    const footer = el("div", "orbit-ui-palette-footer");
    footer.innerHTML = `
      <span>↑↓ Navigate · Enter Select · Esc Close</span>
      <span># Projects · ? Copilot · > Actions</span>
    `;

    dialog.append(input, list, footer);
    palette.append(dialog);

    const entries = [...document.querySelectorAll("aside nav a[data-path]")].map((link) => {
      const textSpan = link.querySelector("span:not(.material-symbols-outlined), span[class*='truncate']");
      const cleanLabel = textSpan ? textSpan.textContent.trim() : (link.getAttribute("aria-label") || link.textContent.replace(/^[a-z_0-9-]+\s*/i, "")).trim();
      return {
        label: cleanLabel || link.getAttribute("aria-label") || link.dataset.path,
        run: () => navigate(link.dataset.path),
        group: "Screen",
        tagClass: "orbit-ui-tag-screen",
      };
    });

    if (Array.isArray(api.projects)) {
      entries.push(...api.projects.map((project) => ({
        label: `#${project.id} ${project.name}`,
        run: async () => { await api.selectProject(project.id); closePalette(); notify(`Switched to project #${project.id}`); },
        group: "Project",
        tagClass: "orbit-ui-tag-project",
      })));
    }

    entries.push(
      { label: "? Ask ORBIT Copilot Assistant", run: () => { closePalette(); openDock("copilot"); }, group: "Action", tagClass: "orbit-ui-tag-action" },
      { label: "⚡ View Live Telemetry Stream", run: () => { closePalette(); openDock("telemetry"); }, group: "Action", tagClass: "orbit-ui-tag-action" },
      { label: "⚡ Toggle Navigation Sidebar", run: () => {
        closePalette();
        const collapseBtn = document.querySelector("button[title*='Collapse'], button[title*='Expand']");
        collapseBtn?.click();
      }, group: "Action", tagClass: "orbit-ui-tag-action" },
      { label: "⚡ Export Forensic Activity Log", run: async () => {
        if (!api.projectId) return notify("Select a project first.", true);
        const events = await api.request(`/projects/${api.projectId}/activity`);
        const url = URL.createObjectURL(new Blob([JSON.stringify(events, null, 2)], { type: "application/json" }));
        const link = el("a", ""); link.href = url; link.download = `orbit-project-${api.projectId}-activity.json`; link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        closePalette();
        notify("Activity log exported.");
      }, group: "Action", tagClass: "orbit-ui-tag-action" }
    );

    let selected = 0;
    const render = () => {
      const raw = input.value.trim().toLocaleLowerCase();
      let allowed = entries;
      if (raw.startsWith("#")) allowed = entries.filter((e) => e.group === "Project");
      else if (raw.startsWith("?")) allowed = entries.filter((e) => e.label.startsWith("?"));
      else if (raw.startsWith(">")) allowed = entries.filter((e) => e.group === "Action");
      const clean = raw.replace(/^[#?>]/, "").trim();
      const found = allowed.filter((e) => e.label.toLocaleLowerCase().includes(clean)).slice(0, 30);
      list.replaceChildren();
      selected = Math.min(selected, Math.max(0, found.length - 1));
      found.forEach((entry, index) => {
        const item = el("button", `orbit-ui-palette-item${index === selected ? " selected" : ""}`);
        item.type = "button";
        const titleSpan = el("span", "", entry.label);
        const tagSpan = el("span", `orbit-ui-palette-tag ${entry.tagClass || ""}`, entry.group);
        item.append(titleSpan, tagSpan);
        item.addEventListener("click", () => void Promise.resolve(entry.run()).catch((err) => notify(err.message, true)));
        list.append(item);
      });
    };

    input.addEventListener("input", () => { selected = 0; render(); });
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape") { event.preventDefault(); closePalette(); }
      if (event.key === "Tab") {
        const focusable = [input, ...list.querySelectorAll("button")];
        const first = focusable[0], last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const buttons = [...list.querySelectorAll("button")];
        if (!buttons.length) return;
        selected = (selected + (event.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
        buttons.forEach((btn, index) => btn.classList.toggle("selected", index === selected));
        buttons[selected]?.scrollIntoView({ block: "nearest" });
      }
      if (event.key === "Enter") {
        event.preventDefault();
        list.querySelectorAll("button")[selected]?.click();
      }
    });

    palette.addEventListener("click", (event) => { if (event.target === palette) closePalette(); });
    document.body.append(palette);
    render();
    input.focus();
  }

  function closePalette() {
    palette?.remove();
    palette = null;
    paletteFocus?.focus?.();
    paletteFocus = null;
  }

  function setupPaletteShortcuts() {
    document.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        palette ? closePalette() : openPalette();
      } else if (event.key === "Escape" && drawer) {
        closeDock();
      }
    });

    // Wire header search inputs and Command Palette (terminal) button to open the command palette
    document.querySelectorAll("header [class*='search'], header input[type='text'], header input[placeholder*='Search']").forEach((input) => {
      if (input.tagName === "INPUT") {
        input.addEventListener("focus", (e) => {
          e.preventDefault();
          input.blur();
          openPalette();
        });
      }
    });
    document.querySelectorAll("header button[title*='Command Palette'], header button[title*='Palette']").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        openPalette();
      }, true);
    });
  }

  setupNavigation();
  setupRail();
  setupTables();
  setupPaletteShortcuts();

  document.addEventListener("orbit:data-loading", showLoading);
  window.addEventListener("orbit:data-loaded", () => {
    hideLoading();
    setupTables();
    if (currentProject !== api.projectId) {
      chatHistory = [];
      currentProject = api.projectId;
      closeDock();
    }
  });

  window.addEventListener("orbit:project-changed", () => {
    if (currentProject !== api.projectId) {
      chatHistory = [];
      currentProject = api.projectId;
      closeDock();
    }
  });
}
