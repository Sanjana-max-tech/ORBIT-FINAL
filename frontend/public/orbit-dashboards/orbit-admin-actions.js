(function () {
  "use strict";

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg, isError) {
    if (typeof window.showOrbitToast === "function") {
      window.showOrbitToast(msg, isError ? "error" : "success");
      return;
    }
    const existing = document.getElementById("orbitAdminActionToast");
    if (existing) existing.remove();
    const el = document.createElement("div");
    el.id = "orbitAdminActionToast";
    el.className = `fixed bottom-5 right-5 z-[100] px-4 py-2.5 rounded-lg border text-xs font-medium shadow-xl flex items-center gap-2 ${
      isError
        ? "bg-[#2A1517] border-[#D46A70] text-[#F5B7BA]"
        : "bg-[#132623] border-[#48B8AA] text-[#A8EBE2]"
    }`;
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  }

  async function apiRequest(method, path, body) {
    const opts = {
      method,
      headers: { "Content-Type": "application/json" },
    };
    if (body !== undefined) {
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(`/api/v1${path}`, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = data.detail || `HTTP ${res.status}`;
      const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    if (typeof window.ORBIT_REFRESH_CONTROL_PLANE === "function") {
      setTimeout(() => window.ORBIT_REFRESH_CONTROL_PLANE(), 50);
    }
    return data;
  }

  function ensureModalRoot() {
    let modal = document.getElementById("orbitAdminActionModal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "orbitAdminActionModal";
      modal.className = "fixed inset-0 bg-black/75 z-[80] flex items-center justify-center p-4 hidden";
      document.body.appendChild(modal);
    }
    return modal;
  }

  function closeModal() {
    const modal = document.getElementById("orbitAdminActionModal");
    if (modal) {
      modal.classList.add("hidden");
      modal.innerHTML = "";
    }
  }

  function openModal(title, subtitle, bodyHtml, onMount) {
    const modal = ensureModalRoot();
    modal.innerHTML = `
      <div class="bg-[#15171A] border border-[#292C31] rounded-xl w-full max-w-xl max-h-[90vh] flex flex-col overflow-hidden shadow-2xl text-[#E8EAED]">
        <div class="px-5 py-4 border-b border-[#292C31] flex items-center justify-between bg-[#101114]">
          <div>
            <h3 class="text-sm font-semibold text-white">${escapeHtml(title)}</h3>
            ${subtitle ? `<p class="text-xs text-[#9AA0A6] mt-0.5">${escapeHtml(subtitle)}</p>` : ""}
          </div>
          <button type="button" id="orbitAdminModalCloseBtn" class="text-[#9AA0A6] hover:text-white p-1 rounded">
            <span class="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>
        <div class="p-5 overflow-y-auto space-y-4 text-xs" id="orbitAdminModalBody">
          ${bodyHtml}
        </div>
      </div>
    `;
    modal.classList.remove("hidden");
    document.getElementById("orbitAdminModalCloseBtn").onclick = closeModal;
    modal.onclick = (e) => {
      if (e.target === modal) closeModal();
    };
    if (typeof onMount === "function") onMount();
  }

  // 1. Project Metadata Edit & Non-Destructive Archive/Restore
  function openProjectEditModal(project) {
    const isArchived = String(project.status).toLowerCase() === "archived";
    const body = `
      <form id="adminProjectEditForm" class="space-y-3">
        <div>
          <label class="block text-[#9AA0A6] mb-1">Project Name *</label>
          <input id="editPrjName" type="text" maxlength="150" required value="${escapeHtml(project.name)}" ${isArchived ? "disabled" : ""}
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none disabled:opacity-50" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Classification</label>
          <input id="editPrjType" type="text" maxlength="100" value="${escapeHtml(project.project_type === "Unclassified" ? "" : (project.project_type || ""))}" ${isArchived ? "disabled" : ""}
            placeholder="e.g. Web Application, AI Enterprise Platform"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none disabled:opacity-50" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Scope Description *</label>
          <textarea id="editPrjDesc" rows="3" required ${isArchived ? "disabled" : ""}
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none disabled:opacity-50">${escapeHtml(project.description || "")}</textarea>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Administrative Change Reason *</label>
          <input id="editPrjReason" type="text" required minlength="3" value="Metadata governance update"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none" />
        </div>
        <div id="editPrjError" class="text-[#D46A70] hidden"></div>
        <div class="flex items-center justify-between pt-3 border-t border-[#292C31]">
          <button type="button" id="toggleArchivePrjBtn"
            class="px-3 py-2 rounded border ${isArchived ? "border-[#48B8AA] text-[#48B8AA] hover:bg-[#48B8AA]/10" : "border-[#D6A34A] text-[#D6A34A] hover:bg-[#D6A34A]/10"} font-medium">
            ${isArchived ? "Restore Project" : "Archive Project (Non-Destructive)"}
          </button>
          <div class="flex gap-2">
            <button type="button" id="cancelPrjEditBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6] hover:text-white">Cancel</button>
            ${!isArchived ? `<button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold hover:opacity-90">Save Changes</button>` : ""}
          </div>
        </div>
      </form>
    `;
    openModal(`Manage ${project.code || "PRJ-" + project.id}`, `Current Status: ${project.status}`, body, () => {
      document.getElementById("cancelPrjEditBtn").onclick = closeModal;
      const errBox = document.getElementById("editPrjError");

      document.getElementById("adminProjectEditForm").onsubmit = async (e) => {
        e.preventDefault();
        errBox.classList.add("hidden");
        try {
          await apiRequest("PATCH", `/admin/projects/${project.id}`, {
            name: document.getElementById("editPrjName").value,
            project_type: document.getElementById("editPrjType").value,
            description: document.getElementById("editPrjDesc").value,
            reason: document.getElementById("editPrjReason").value,
          });
          showToast(`Updated ${project.code || "PRJ-" + project.id} metadata`);
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };

      document.getElementById("toggleArchivePrjBtn").onclick = async () => {
        const reason = document.getElementById("editPrjReason").value.trim() || "Administrative lifecycle action";
        errBox.classList.add("hidden");
        try {
          if (isArchived) {
            await apiRequest("POST", `/admin/projects/${project.id}/restore`, { reason });
            showToast(`Restored ${project.code || "PRJ-" + project.id} to active status`);
          } else {
            await apiRequest("POST", `/admin/projects/${project.id}/archive`, { reason });
            showToast(`Archived ${project.code || "PRJ-" + project.id} non-destructively`);
          }
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  // 2. Identity & Access: Principal Registration, Update, Key Rotation, Revocation
  function openPrincipalModal(existing) {
    const isEdit = Boolean(existing);
    const body = `
      <form id="adminPrincipalForm" class="space-y-3">
        <div>
          <label class="block text-[#9AA0A6] mb-1">Principal Actor ID *</label>
          <input id="prinActorId" type="text" required pattern="[a-zA-Z0-9._-]+" value="${escapeHtml(existing ? existing.actor_id : "")}" ${isEdit ? "readonly" : ""}
            placeholder="e.g. ci-pipeline-runner"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none ${isEdit ? "opacity-60" : ""}" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Assigned Role *</label>
          <select id="prinRole" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
            ${["reader", "analyst", "editor", "approver", "admin"].map((r) =>
              `<option value="${r}" ${(existing && existing.role === r) ? "selected" : ""}>${r.toUpperCase()}</option>`
            ).join("")}
          </select>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Project Scope (comma-separated IDs or * for global) *</label>
          <input id="prinScope" type="text" required value="${escapeHtml(existing && Array.isArray(existing.project_access) ? existing.project_access.join(",") : "*")}"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Audit Reason *</label>
          <input id="prinReason" type="text" required minlength="3" value="${isEdit ? "Principal access policy updated" : "Service principal provisioned"}"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white focus:border-[#C5A572] outline-none" />
        </div>
        <div class="p-2.5 rounded bg-[#101114] border border-[#292C31] text-[11px] text-[#9AA0A6]">
          Security Policy: Credentials are generated server-side and never transmitted or stored in plaintext in the UI or audit log.
        </div>
        <div id="prinError" class="text-[#D46A70] hidden"></div>
        <div class="flex items-center justify-between pt-3 border-t border-[#292C31]">
          <div class="flex gap-2">
            ${isEdit ? `
              <button type="button" id="rotatePrinKeyBtn" class="px-3 py-2 rounded border border-[#C5A572] text-[#C5A572] hover:bg-[#C5A572]/10">Rotate Key</button>
              <button type="button" id="revokePrinBtn" class="px-3 py-2 rounded border border-[#D46A70] text-[#D46A70] hover:bg-[#D46A70]/10">Revoke</button>
            ` : ""}
          </div>
          <div class="flex gap-2">
            <button type="button" id="cancelPrinBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6] hover:text-white">Cancel</button>
            <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold hover:opacity-90">${isEdit ? "Update Policy" : "Provision Principal"}</button>
          </div>
        </div>
      </form>
    `;
    openModal(isEdit ? `Manage Principal: ${existing.actor_id}` : "Register API Principal", "Zero-Exposure Credential Governance", body, () => {
      document.getElementById("cancelPrinBtn").onclick = closeModal;
      const errBox = document.getElementById("prinError");

      document.getElementById("adminPrincipalForm").onsubmit = async (e) => {
        e.preventDefault();
        errBox.classList.add("hidden");
        const scope = document.getElementById("prinScope").value.split(",").map((s) => s.trim()).filter(Boolean);
        try {
          if (isEdit) {
            await apiRequest("PATCH", `/admin/principals/${encodeURIComponent(existing.actor_id)}`, {
              role: document.getElementById("prinRole").value,
              project_scope: scope,
              reason: document.getElementById("prinReason").value,
            });
            showToast(`Updated principal ${existing.actor_id}`);
          } else {
            const res = await apiRequest("POST", "/admin/principals", {
              actor_id: document.getElementById("prinActorId").value.trim(),
              role: document.getElementById("prinRole").value,
              project_scope: scope,
              reason: document.getElementById("prinReason").value,
            });
            showToast(`Provisioned ${res.actor_id} (${res.fingerprint})`);
          }
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };

      if (isEdit) {
        document.getElementById("rotatePrinKeyBtn").onclick = async () => {
          errBox.classList.add("hidden");
          try {
            const res = await apiRequest("POST", `/admin/principals/${encodeURIComponent(existing.actor_id)}/rotate`);
            showToast(`Rotated credential for ${existing.actor_id} (${res.fingerprint})`);
            closeModal();
          } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove("hidden");
          }
        };
        document.getElementById("revokePrinBtn").onclick = async () => {
          errBox.classList.add("hidden");
          try {
            await apiRequest("DELETE", `/admin/principals/${encodeURIComponent(existing.actor_id)}`);
            showToast(`Revoked principal ${existing.actor_id}`);
            closeModal();
          } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove("hidden");
          }
        };
      }
    });
  }

  // 3. Workforce Administration: Create, Edit, Toggle Active with Safeguard, Leave
  function openEmployeeModal(existing) {
    const isEdit = Boolean(existing);
    const body = `
      <form id="adminEmpForm" class="space-y-3">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Full Name *</label>
            <input id="empName" type="text" required value="${escapeHtml(existing ? existing.name : "")}"
              class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Role / Title *</label>
            <input id="empRole" type="text" required value="${escapeHtml(existing ? existing.role : "Software Engineer")}"
              class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
        </div>
        <div class="grid grid-cols-3 gap-3">
          <div class="col-span-1">
            <label class="block text-[#9AA0A6] mb-1">Email</label>
            <input id="empEmail" type="email" value="${escapeHtml(existing ? (existing.email || "") : "")}"
              class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Weekly Capacity (0-80h)</label>
            <input id="empCap" type="number" min="0" max="80" required value="${existing ? existing.weekly_capacity : 40}"
              class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Experience (Yrs)</label>
            <input id="empExp" type="number" min="0" max="80" required value="${existing ? existing.experience_years : 3}"
              class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Skills (comma-separated)</label>
          <input id="empSkills" type="text" value="${escapeHtml(existing && Array.isArray(existing.skills) ? existing.skills.join(", ") : "")}"
            placeholder="Python, FastAPI, React, SQL"
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
        </div>
        <div id="empConfirmBox" class="hidden p-3 rounded bg-[#2A1D12] border border-[#D6A34A] text-[#F5D69D] space-y-2">
          <div id="empConfirmMsg"></div>
          <label class="flex items-center gap-2 cursor-pointer">
            <input id="empConfirmCheck" type="checkbox" />
            <span>Confirm deactivation while preserving existing task assignments</span>
          </label>
        </div>
        <div id="empError" class="text-[#D46A70] hidden"></div>
        <div class="flex items-center justify-between pt-3 border-t border-[#292C31]">
          <div>
            ${isEdit ? `
              <button type="button" id="toggleEmpActiveBtn" class="px-3 py-2 rounded border ${existing.active ? "border-[#D6A34A] text-[#D6A34A]" : "border-[#48B8AA] text-[#48B8AA]"}">
                ${existing.active ? "Deactivate Employee" : "Reactivate Employee"}
              </button>
            ` : ""}
          </div>
          <div class="flex gap-2">
            <button type="button" id="cancelEmpBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6] hover:text-white">Cancel</button>
            <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold hover:opacity-90">${isEdit ? "Save Profile" : "Register Employee"}</button>
          </div>
        </div>
      </form>
    `;
    openModal(isEdit ? `Edit Staff: ${existing.name}` : "Register Workforce Employee", "Preserves active allocations & capacity rules", body, () => {
      document.getElementById("cancelEmpBtn").onclick = closeModal;
      const errBox = document.getElementById("empError");

      document.getElementById("adminEmpForm").onsubmit = async (e) => {
        e.preventDefault();
        errBox.classList.add("hidden");
        const skills = document.getElementById("empSkills").value.split(",").map((s) => s.trim()).filter(Boolean);
        const payload = {
          name: document.getElementById("empName").value.trim(),
          email: document.getElementById("empEmail").value.trim() || null,
          role: document.getElementById("empRole").value.trim(),
          weekly_capacity: parseInt(document.getElementById("empCap").value, 10),
          relevant_experience_years: parseInt(document.getElementById("empExp").value, 10),
          skills,
        };
        try {
          if (isEdit) {
            await apiRequest("PATCH", `/admin/workforce/employees/${existing.id}`, payload);
            showToast(`Updated employee ${payload.name}`);
          } else {
            await apiRequest("POST", "/admin/workforce/employees", payload);
            showToast(`Registered employee ${payload.name}`);
          }
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };

      if (isEdit) {
        document.getElementById("toggleEmpActiveBtn").onclick = async () => {
          errBox.classList.add("hidden");
          const confirmCheck = document.getElementById("empConfirmCheck");
          try {
            await apiRequest("POST", `/admin/workforce/employees/${existing.id}/toggle-active`, {
              active: !existing.active,
              confirm_with_active_assignments: Boolean(confirmCheck && confirmCheck.checked),
              reason: existing.active ? "Administrative deactivation" : "Administrative reactivation",
            });
            showToast(`${existing.name} is now ${!existing.active ? "Active" : "Inactive"}`);
            closeModal();
          } catch (err) {
            if (err.status === 409) {
              document.getElementById("empConfirmMsg").textContent = err.message;
              document.getElementById("empConfirmBox").classList.remove("hidden");
            } else {
              errBox.textContent = err.message;
              errBox.classList.remove("hidden");
            }
          }
        };
      }
    });
  }

  // 4. AI Agent Runtime Configuration Modal
  function openAgentConfigModal(agent, allowedTools) {
    const currentTools = new Set(agent.tools || []);
    const toolsList = allowedTools || ["project_context", "workspace_file", "git_read_only", "playwright_testing"];
    const body = `
      <form id="adminAgentForm" class="space-y-3">
        <div class="p-2.5 rounded bg-[#101114] border border-[#292C31] text-[11px] text-[#9AA0A6]">
          Runtime Slug: <strong class="text-white">${escapeHtml(agent.slug)}</strong> (Code-defined Python execution handler; runtime bindings below are mutable).
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Provider</label>
            <select id="agentProvider" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
              ${["deterministic", "ollama", "gemini"].map((p) => `<option value="${p}" ${agent.provider === p ? "selected" : ""}>${p}</option>`).join("")}
            </select>
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Model Name</label>
            <input id="agentModel" type="text" value="${escapeHtml(agent.model_name || "")}" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Allowed Tools (Allowlist Policy)</label>
          <div class="grid grid-cols-2 gap-2 p-2.5 rounded bg-[#0C0D0F] border border-[#292C31]">
            ${toolsList.map((t) => `
              <label class="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" class="agent-tool-chk" value="${escapeHtml(t)}" ${currentTools.has(t) ? "checked" : ""} />
                <span>${escapeHtml(t)}</span>
              </label>
            `).join("")}
          </div>
        </div>
        <label class="flex items-center gap-2 cursor-pointer">
          <input id="agentActive" type="checkbox" ${agent.is_active ? "checked" : ""} />
          <span>Agent Active</span>
        </label>
        <div id="agentErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelAgentBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Save Runtime Config</button>
        </div>
      </form>
    `;
    openModal(`Configure Agent: ${agent.name}`, `Agent ID #${agent.id}`, body, () => {
      document.getElementById("cancelAgentBtn").onclick = closeModal;
      document.getElementById("adminAgentForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("agentErr");
        errBox.classList.add("hidden");
        const selectedTools = Array.from(document.querySelectorAll(".agent-tool-chk:checked")).map((c) => c.value);
        try {
          await apiRequest("PATCH", `/admin/agents/${agent.id}`, {
            provider: document.getElementById("agentProvider").value,
            model_name: document.getElementById("agentModel").value.trim() || null,
            is_active: document.getElementById("agentActive").checked,
            allowed_tools: selectedTools,
            reason: "Updated agent runtime policy via Control Plane",
          });
          showToast(`Updated agent ${agent.slug}`);
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  // 5. AI Provider Connection Test & Policy Modal
  async function testAIProviders() {
    try {
      showToast("Running bounded provider connectivity checks...");
      const res = await apiRequest("POST", "/admin/ai-providers/test-connection");
      openModal("AI Provider Connectivity Check", `Checked at ${res.checked_at}`, `
        <div class="space-y-3">
          <div class="p-3 rounded bg-[#0C0D0F] border border-[#292C31] flex items-center justify-between">
            <div>
              <div class="font-semibold text-white">Ollama Local Engine</div>
              <div class="text-[#9AA0A6]">Model: ${escapeHtml(res.ollama.model)}</div>
            </div>
            <span class="px-2 py-0.5 rounded text-[11px] font-medium ${res.ollama.status === "operational" ? "bg-[#132623] text-[#48B8AA]" : "bg-[#2A1517] text-[#D46A70]"}">${escapeHtml(res.ollama.status.toUpperCase())}</span>
          </div>
          <div class="p-3 rounded bg-[#0C0D0F] border border-[#292C31] flex items-center justify-between">
            <div>
              <div class="font-semibold text-white">Google Gemini Cloud</div>
              <div class="text-[#9AA0A6]">Model: ${escapeHtml(res.gemini.model)} · Configured: ${res.gemini.configured ? "Yes" : "No"}</div>
            </div>
            <span class="px-2 py-0.5 rounded text-[11px] font-medium ${res.gemini.status === "available" ? "bg-[#132623] text-[#48B8AA]" : "bg-[#2A1D12] text-[#D6A34A]"}">${escapeHtml(String(res.gemini.status).toUpperCase())}</span>
          </div>
        </div>
      `);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function openAIPolicyModal(policy) {
    const rev = policy ? (policy.revision || 0) : 0;
    const body = `
      <form id="aiPolicyForm" class="space-y-3">
        <div>
          <label class="block text-[#9AA0A6] mb-1">Orchestration Mode</label>
          <select id="aiPolicyMode" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
            ${["local", "hybrid", "gemini"].map((m) => `<option value="${m}" ${policy && policy.mode === m ? "selected" : ""}>${m.toUpperCase()}</option>`).join("")}
          </select>
        </div>
        <label class="flex items-center gap-2 cursor-pointer">
          <input id="aiCloudEnabled" type="checkbox" ${policy && policy.cloud_enabled ? "checked" : ""} />
          <span>Enable Google Gemini Cloud AI</span>
        </label>
        <label class="flex items-center gap-2 cursor-pointer">
          <input id="aiCloudConsent" type="checkbox" ${policy && policy.cloud_enabled ? "checked" : ""} />
          <span>Confirm explicit consent for minimized project data transmission to Gemini</span>
        </label>
        <label class="flex items-center gap-2 cursor-pointer">
          <input id="aiAllowDegraded" type="checkbox" ${!policy || policy.allow_degraded ? "checked" : ""} />
          <span>Allow deterministic degraded fallback if LLM is unreachable</span>
        </label>
        <div id="aiPolicyErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelAiPolBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Update AI Policy (Rev ${rev})</button>
        </div>
      </form>
    `;
    openModal("Global AI Orchestration Policy", "Optimistic concurrency & explicit cloud consent enforced", body, () => {
      document.getElementById("cancelAiPolBtn").onclick = closeModal;
      document.getElementById("aiPolicyForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("aiPolicyErr");
        errBox.classList.add("hidden");
        try {
          await apiRequest("PUT", "/admin/ai-providers/policy", {
            mode: document.getElementById("aiPolicyMode").value,
            cloud_enabled: document.getElementById("aiCloudEnabled").checked,
            cloud_consent: document.getElementById("aiCloudConsent").checked,
            allow_cloud_fallback: false,
            allow_degraded: document.getElementById("aiAllowDegraded").checked,
            revision: rev,
          });
          showToast("Global AI policy updated");
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  // 6. MCP Server Registration & Toggle
  function openMCPServerModal(projects) {
    const projOpts = (projects || []).map((p) => `<option value="${p.id}">PRJ-${String(p.id).padStart(3, "0")} — ${escapeHtml(p.name)}</option>`).join("");
    const body = `
      <form id="mcpRegisterForm" class="space-y-3">
        <div>
          <label class="block text-[#9AA0A6] mb-1">Target Project *</label>
          <select id="mcpProjId" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">${projOpts}</select>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Server Name *</label>
            <input id="mcpName" type="text" required placeholder="e.g. docs_indexer" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Transport *</label>
            <select id="mcpTransport" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
              <option value="streamable_http">streamable_http</option>
              <option value="stdio">stdio</option>
            </select>
          </div>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Endpoint URL (for streamable_http)</label>
          <input id="mcpEndpoint" type="url" placeholder="https://mcp.internal.example/v1" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Allowed Command Binary (for stdio: python, node, npx, uvx, git)</label>
          <input id="mcpCommand" type="text" placeholder="python" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
        </div>
        <div id="mcpErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelMcpBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Register MCP Server</button>
        </div>
      </form>
    `;
    openModal("Register MCP Server", "Strict executable allowlist & SSRF validation enforced", body, () => {
      document.getElementById("cancelMcpBtn").onclick = closeModal;
      document.getElementById("mcpRegisterForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("mcpErr");
        errBox.classList.add("hidden");
        const transport = document.getElementById("mcpTransport").value;
        try {
          await apiRequest("POST", "/admin/mcp-servers", {
            project_id: parseInt(document.getElementById("mcpProjId").value, 10),
            name: document.getElementById("mcpName").value.trim(),
            transport,
            endpoint: transport === "streamable_http" ? document.getElementById("mcpEndpoint").value.trim() : null,
            command: transport === "stdio" ? document.getElementById("mcpCommand").value.trim() : null,
          });
          showToast("Registered MCP server");
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  async function toggleMCPServer(serverId, currentEnabled) {
    try {
      await apiRequest("PATCH", `/admin/mcp-servers/${serverId}`, {
        enabled: !currentEnabled,
        reason: "Toggled MCP server status via Control Plane",
      });
      showToast(`MCP server ${!currentEnabled ? "enabled" : "disabled"}`);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // 7. Master Data Standard Modal
  function openMasterDataModal() {
    const body = `
      <form id="masterDataForm" class="space-y-3">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Registry</label>
            <select id="mdReg" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
              <option value="technologies">Technology Standards</option>
              <option value="templates">Document Templates</option>
              <option value="standards">Governance Standards</option>
            </select>
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Identifier (slug) *</label>
            <input id="mdId" type="text" required pattern="[a-z0-9_-]+" placeholder="e.g. postgresql_16" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Display Name *</label>
            <input id="mdName" type="text" required placeholder="PostgreSQL" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Category *</label>
            <input id="mdCat" type="text" required placeholder="Relational Database" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[#9AA0A6] mb-1">Version</label>
            <input id="mdVer" type="text" required value="1.0" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
          </div>
          <div>
            <label class="block text-[#9AA0A6] mb-1">Governance Status</label>
            <select id="mdStatus" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none">
              <option value="Approved Standard">Approved Standard</option>
              <option value="Active">Active</option>
              <option value="Mandatory">Mandatory</option>
            </select>
          </div>
        </div>
        <div id="mdErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelMdBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Save Master Entry</button>
        </div>
      </form>
    `;
    openModal("Add Governed Master Data Entry", "Distinguished from code-defined defaults", body, () => {
      document.getElementById("cancelMdBtn").onclick = closeModal;
      document.getElementById("masterDataForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("mdErr");
        errBox.classList.add("hidden");
        try {
          await apiRequest("POST", "/admin/master-data/items", {
            registry: document.getElementById("mdReg").value,
            id: document.getElementById("mdId").value.trim(),
            name: document.getElementById("mdName").value.trim(),
            category: document.getElementById("mdCat").value.trim(),
            version: document.getElementById("mdVer").value.trim(),
            status: document.getElementById("mdStatus").value,
          });
          showToast("Saved master data entry");
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  // 8. Platform Runtime Configuration Edit Modal
  function openConfigEditModal(cfg) {
    const body = `
      <form id="cfgEditForm" class="space-y-3">
        <div class="p-2.5 rounded bg-[#101114] border border-[#292C31] space-y-1">
          <div class="text-white font-semibold">${escapeHtml(cfg.key)}</div>
          <div class="text-[#9AA0A6]">${escapeHtml(cfg.description || "")}</div>
          <div class="text-[11px] text-[#C5A572]">Type: ${escapeHtml(cfg.type)} · Constraints: ${escapeHtml(cfg.constraints || "")} · Restart Required: ${cfg.restart_required ? "Yes" : "No"}</div>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">New Value *</label>
          <input id="cfgNewVal" type="text" required value="${escapeHtml(cfg.value)}" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Change Reason *</label>
          <input id="cfgReason" type="text" required minlength="3" value="Runtime configuration tuning" class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none" />
        </div>
        <div id="cfgErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelCfgBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Apply Setting</button>
        </div>
      </form>
    `;
    openModal(`Edit Configuration: ${cfg.key}`, "Validated runtime parameter", body, () => {
      document.getElementById("cancelCfgBtn").onclick = closeModal;
      document.getElementById("cfgEditForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("cfgErr");
        errBox.classList.add("hidden");
        try {
          await apiRequest("PATCH", "/admin/configurations", {
            key: cfg.key,
            value: document.getElementById("cfgNewVal").value,
            reason: document.getElementById("cfgReason").value,
          });
          showToast(`Updated ${cfg.key}`);
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  // 9. Data Quality Finding Review/Dismissal Modal
  function openDismissFindingModal(finding) {
    const body = `
      <form id="dqDismissForm" class="space-y-3">
        <div class="p-3 rounded bg-[#101114] border border-[#292C31]">
          <div class="font-semibold text-white">${escapeHtml(finding.title)}</div>
          <div class="text-[#9AA0A6] mt-1">${escapeHtml(finding.description)}</div>
        </div>
        <div>
          <label class="block text-[#9AA0A6] mb-1">Review / Acknowledgement Reason *</label>
          <textarea id="dqReason" rows="2" required minlength="5" placeholder="e.g. Intentional parallel test project baseline; do not merge."
            class="w-full px-3 py-2 rounded bg-[#0C0D0F] border border-[#292C31] text-white outline-none"></textarea>
        </div>
        <div id="dqErr" class="text-[#D46A70] hidden"></div>
        <div class="flex justify-end gap-2 pt-3 border-t border-[#292C31]">
          <button type="button" id="cancelDqBtn" class="px-3 py-2 rounded border border-[#292C31] text-[#9AA0A6]">Cancel</button>
          <button type="submit" class="px-4 py-2 rounded bg-[#C5A572] text-[#0C0D0F] font-semibold">Mark Reviewed</button>
        </div>
      </form>
    `;
    openModal("Review Data Quality Finding", "Non-destructive audit acknowledgement", body, () => {
      document.getElementById("cancelDqBtn").onclick = closeModal;
      document.getElementById("dqDismissForm").onsubmit = async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("dqErr");
        errBox.classList.add("hidden");
        try {
          await apiRequest("POST", "/admin/data-quality/findings/dismiss", {
            finding_key: finding.finding_key,
            reason: document.getElementById("dqReason").value.trim(),
          });
          showToast("Finding marked as reviewed");
          closeModal();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      };
    });
  }

  window.ORBIT_ADMIN_ACTIONS = {
    openProjectEditModal,
    openPrincipalModal,
    openEmployeeModal,
    openAgentConfigModal,
    testAIProviders,
    openAIPolicyModal,
    openMCPServerModal,
    toggleMCPServer,
    openMasterDataModal,
    openConfigEditModal,
    openDismissFindingModal,
  };
})();
