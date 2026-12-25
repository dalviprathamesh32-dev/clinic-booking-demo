(function () {
  "use strict";

  const body = document.body;
  const currency = body.dataset.currency || "₹";

  const els = {
    loginView: document.getElementById("login-view"),
    dashboardView: document.getElementById("dashboard-view"),
    logoutBtn: document.getElementById("logout-btn"),
    loginForm: document.getElementById("login-form"),
    loginUser: document.getElementById("login-username"),
    loginPass: document.getElementById("login-password"),
    togglePwBtn: document.getElementById("toggle-pw-btn"),
    loginError: document.getElementById("login-error"),
    loginBtn: document.getElementById("login-btn"),
    loginBtnText: document.getElementById("login-btn-text"),
    loginSpinner: document.getElementById("login-spinner"),
    resetMeta: document.getElementById("reset-meta"),
    statToday: document.getElementById("stat-today"),
    statPending: document.getElementById("stat-pending"),
    statConfirmed: document.getElementById("stat-confirmed"),
    statCompleted: document.getElementById("stat-completed"),
    filterDate: document.getElementById("filter-date"),
    clearDateBtn: document.getElementById("clear-date-btn"),
    filterStatus: document.getElementById("filter-status"),
    refreshBtn: document.getElementById("refresh-btn"),
    resetDemoBtn: document.getElementById("reset-demo-btn"),
    appointmentsList: document.getElementById("appointments-list"),
    segTabs: document.querySelectorAll(".seg-tab"),
    blockSingleForm: document.getElementById("block-single-form"),
    blockMultiForm: document.getElementById("block-multi-form"),
    blockDate: document.getElementById("block-date"),
    scopePills: document.querySelectorAll(".scope-pill"),
    multiSlotPicker: document.getElementById("multi-slot-picker"),
    selectedSlotCount: document.getElementById("selected-slot-count"),
    pickAllMorning: document.getElementById("pick-all-morning"),
    pickAllEvening: document.getElementById("pick-all-evening"),
    clearPickedSlots: document.getElementById("clear-picked-slots"),
    adminSlotsGrid: document.getElementById("admin-slots-grid"),
    blockReason: document.getElementById("block-reason"),
    blockError: document.getElementById("block-error"),
    leaveStart: document.getElementById("leave-start"),
    leaveEnd: document.getElementById("leave-end"),
    leavePreview: document.getElementById("leave-preview"),
    leaveReason: document.getElementById("leave-reason"),
    leaveError: document.getElementById("leave-error"),
    blocksList: document.getElementById("blocks-list"),
    openWalkinBtn: document.getElementById("open-walkin-btn"),
    closeWalkinBtn: document.getElementById("close-walkin-btn"),
    walkinModal: document.getElementById("walkin-modal"),
    walkinForm: document.getElementById("walkin-form"),
    wiTreatment: document.getElementById("wi-treatment"),
    wiDate: document.getElementById("wi-date"),
    wiSlot: document.getElementById("wi-slot"),
    wiName: document.getElementById("wi-name"),
    wiPhone: document.getElementById("wi-phone"),
    walkinError: document.getElementById("walkin-error"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 2600);
  }

  function extractError(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) return data.detail[0].msg || fallback;
    return fallback;
  }

  function showAuthState(authenticated) {
    els.loginView.classList.toggle("hidden", authenticated);
    els.dashboardView.classList.toggle("hidden", !authenticated);
    els.logoutBtn.classList.toggle("hidden", !authenticated);
  }

  function makeLinkBtn(text, href, className) {
    const a = document.createElement("a");
    a.textContent = text;
    a.href = href;
    a.className = className;
    if (href.startsWith("https://")) {
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
    return a;
  }

  function makeActionBtn(text, className, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = text;
    b.className = className;
    b.addEventListener("click", onClick);
    return b;
  }

  async function updateStatus(refCode, newStatus) {
    try {
      const res = await fetch(`/api/admin/appointments/${encodeURIComponent(refCode)}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus }),
      });
      const data = await res.json();
      if (res.status === 401) {
        showAuthState(false);
        return;
      }
      if (!res.ok) throw new Error(extractError(data, "Update failed."));
      showToast(`${refCode} marked ${newStatus}.`);
      loadOverview();
    } catch (err) {
      showToast(err.message || "Could not update status.");
    }
  }

  function renderAppointments(items) {
    els.appointmentsList.textContent = "";
    if (!items.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "No appointments match this filter.";
      els.appointmentsList.appendChild(empty);
      return;
    }

    items.forEach((item) => {
      const card = document.createElement("div");
      card.className = "appt-item";

      const top = document.createElement("div");
      top.className = "appt-top";

      const left = document.createElement("div");
      const titleRow = document.createElement("div");
      titleRow.className = "appt-title-row";
      const name = document.createElement("span");
      name.className = "appt-name";
      name.textContent = item.patient_name;
      const src = document.createElement("span");
      src.className = "source-chip";
      src.textContent = item.source === "walk_in" ? "Walk-in" : "Online";
      titleRow.appendChild(name);
      titleRow.appendChild(src);

      const treatment = document.createElement("div");
      treatment.style.fontSize = "0.86rem";
      treatment.style.color = "var(--ink-body)";
      treatment.style.marginTop = "2px";
      treatment.textContent = `${item.treatment_name} (${item.duration_min} min · ${currency}${Number(item.fee_inr).toLocaleString("en-IN")})`;

      left.appendChild(titleRow);
      left.appendChild(treatment);

      const badge = document.createElement("span");
      badge.className = `status-badge status-${item.status}`;
      badge.textContent = item.status;

      top.appendChild(left);
      top.appendChild(badge);
      card.appendChild(top);

      const meta = document.createElement("div");
      meta.className = "appt-meta";
      const refCode = document.createElement("code");
      refCode.textContent = item.reference_code;
      const dtSpan = document.createElement("span");
      dtSpan.textContent = `${item.appt_date} · ${item.start_label}–${item.end_label}`;
      const phSpan = document.createElement("span");
      phSpan.textContent = item.patient_phone_masked;
      meta.appendChild(refCode);
      meta.appendChild(dtSpan);
      meta.appendChild(phSpan);
      card.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "appt-actions";

      if (item.status === "pending") {
        actions.appendChild(
          makeActionBtn("Confirm", "btn btn-primary btn-xs", () => updateStatus(item.reference_code, "confirmed"))
        );
      }
      if (item.status === "confirmed") {
        actions.appendChild(
          makeActionBtn("Complete", "btn btn-success-outline btn-xs", () => updateStatus(item.reference_code, "completed"))
        );
      }
      if (item.status === "pending" || item.status === "confirmed") {
        actions.appendChild(
          makeActionBtn("Cancel", "btn btn-danger-outline btn-xs", () => {
            if (window.confirm(`Cancel ${item.reference_code}? The chair slot will be freed immediately.`)) {
              updateStatus(item.reference_code, "cancelled");
            }
          })
        );
      }

      actions.appendChild(makeLinkBtn("Call", item.call_url, "btn btn-secondary btn-xs"));
      actions.appendChild(makeLinkBtn("WhatsApp", item.admin_whatsapp_url, "btn btn-whatsapp btn-xs"));
      actions.appendChild(
        makeLinkBtn(
          item.status === "cancelled" ? "Send Cancel Msg (WA)" : "Cancel Msg (WA)",
          item.cancel_whatsapp_url,
          "btn btn-danger-outline btn-xs"
        )
      );

      card.appendChild(actions);
      els.appointmentsList.appendChild(card);
    });
  }

  const availState = {
    scope: "full_day",
    selectedSlots: new Set(),
    sessionSlots: { morning: [], evening: [] },
  };

  const BLOCK_LABELS = {
    full_day: "Full Day Off",
    morning: "Morning",
    evening: "Evening",
    slots: "Slots",
    multi_day: "Multi-Day Leave",
  };

  function updateSelectedSlotCount() {
    const n = availState.selectedSlots.size;
    els.selectedSlotCount.textContent = `${n} slot${n === 1 ? "" : "s"} selected`;
  }

  function updateLeavePreview() {
    const s = els.leaveStart.value;
    const e = els.leaveEnd.value;
    if (!s || !e) {
      els.leavePreview.textContent = "Pick start and end dates.";
      return;
    }
    const [sy, sm, sd] = s.split("-").map(Number);
    const [ey, em, ed] = e.split("-").map(Number);
    const startDt = new Date(Date.UTC(sy, sm - 1, sd));
    const endDt = new Date(Date.UTC(ey, em - 1, ed));
    if (endDt < startDt) {
      els.leavePreview.textContent = "End date must be on or after start date.";
      return;
    }
    let openDays = 0;
    let sundays = 0;
    for (let t = startDt.getTime(); t <= endDt.getTime(); t += 86400000) {
      if (new Date(t).getUTCDay() === 0) sundays += 1;
      else openDays += 1;
    }
    els.leavePreview.textContent =
      `Blocks ${openDays} open day${openDays === 1 ? "" : "s"} (${s} → ${e})` +
      (sundays ? ` · skips ${sundays} Sunday${sundays === 1 ? "" : "s"}.` : ".");
  }

  async function loadAdminBlockSlots() {
    const dt = els.blockDate.value;
    availState.selectedSlots.clear();
    availState.sessionSlots = { morning: [], evening: [] };
    updateSelectedSlotCount();
    els.adminSlotsGrid.textContent = "";
    if (!dt) return;

    try {
      const res = await fetch(`/api/admin/block-slots?date=${encodeURIComponent(dt)}`);
      if (res.status === 401) {
        showAuthState(false);
        return;
      }
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Could not load slots."));

      if (data.closed) {
        const msg = document.createElement("div");
        msg.className = "muted-small";
        msg.textContent = data.reason || "Clinic closed on this date.";
        els.adminSlotsGrid.appendChild(msg);
        return;
      }

      data.sessions.forEach((session) => {
        const group = document.createElement("div");
        const title = document.createElement("h4");
        title.className = "admin-slots-group-title";
        title.textContent = `${session.label} (${session.display})`;
        group.appendChild(title);

        const grid = document.createElement("div");
        grid.className = "admin-slots-grid";
        session.slots.forEach((slot) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "admin-slot-chip";
          btn.textContent = slot.label;
          btn.title = slot.note;
          btn.dataset.time = slot.start_time;

          if (slot.status === "booked") {
            btn.disabled = true;
            btn.classList.add("is-booked");
          } else if (slot.status === "blocked") {
            btn.disabled = true;
            btn.classList.add("is-blocked");
          } else {
            availState.sessionSlots[session.id].push(slot.start_time);
            btn.addEventListener("click", () => {
              if (availState.selectedSlots.has(slot.start_time)) {
                availState.selectedSlots.delete(slot.start_time);
                btn.classList.remove("selected");
              } else {
                availState.selectedSlots.add(slot.start_time);
                btn.classList.add("selected");
              }
              updateSelectedSlotCount();
            });
          }
          grid.appendChild(btn);
        });
        group.appendChild(grid);
        els.adminSlotsGrid.appendChild(group);
      });
    } catch (err) {
      const box = document.createElement("div");
      box.className = "alert alert-error";
      box.textContent = err.message;
      els.adminSlotsGrid.appendChild(box);
    }
  }

  function renderBlocks(blockGroups) {
    els.blocksList.textContent = "";
    if (!blockGroups.length) {
      const li = document.createElement("li");
      li.className = "muted-small";
      li.textContent = "No active blocks or leave.";
      els.blocksList.appendChild(li);
      return;
    }

    blockGroups.forEach((b) => {
      const li = document.createElement("li");
      li.className = "block-item";
      const info = document.createElement("div");

      const badge = document.createElement("span");
      badge.className = `block-badge block-badge-${b.block_type}`;
      badge.textContent = BLOCK_LABELS[b.block_type] || "Blocked";

      const dateLine = document.createElement("strong");
      dateLine.textContent = `${b.date_label} · ${b.time_label}`;

      const reason = document.createElement("span");
      reason.textContent = b.reason;

      info.appendChild(badge);
      info.appendChild(dateLine);
      info.appendChild(reason);

      const delBtn = makeActionBtn("Unblock", "btn btn-secondary btn-xs", async () => {
        try {
          const url = b.group_id
            ? `/api/admin/blocks/group/${encodeURIComponent(b.group_id)}`
            : `/api/admin/blocks/${b.id}`;
          const res = await fetch(url, { method: "DELETE" });
          if (!res.ok) throw new Error("Failed to remove block.");
          showToast(b.block_type === "multi_day" ? "Leave removed." : "Slot block removed.");
          loadOverview();
          if (availState.scope === "slots") loadAdminBlockSlots();
        } catch (err) {
          showToast(err.message);
        }
      });

      li.appendChild(info);
      li.appendChild(delBtn);
      els.blocksList.appendChild(li);
    });
  }

  async function loadOverview() {
    const params = new URLSearchParams();
    if (els.filterDate.value) params.set("date", els.filterDate.value);
    if (els.filterStatus.value) params.set("status", els.filterStatus.value);

    const res = await fetch(`/api/admin/overview?${params.toString()}`);
    if (res.status === 401) {
      showAuthState(false);
      return;
    }
    const data = await res.json();
    if (!res.ok) {
      showToast(extractError(data, "Failed to load dashboard."));
      return;
    }

    els.statToday.textContent = data.stats.today;
    els.statPending.textContent = data.stats.pending;
    els.statConfirmed.textContent = data.stats.confirmed;
    els.statCompleted.textContent = data.stats.completed;

    if (data.demo_mode) {
      els.resetMeta.textContent = `Demo auto-resets every ${data.demo_reset_minutes} min · Phone numbers displayed masked.`;
    } else {
      els.resetMeta.textContent = "Phone numbers displayed masked.";
    }

    renderAppointments(data.appointments);
    renderBlocks(data.block_groups || data.blocks);
  }

  async function loadWalkinSlots() {
    const trId = els.wiTreatment.value;
    const dt = els.wiDate.value;
    els.wiSlot.textContent = "";
    if (!trId || !dt) return;

    const res = await fetch(`/api/slots?date=${encodeURIComponent(dt)}&treatment_id=${encodeURIComponent(trId)}`);
    const data = await res.json();
    if (!res.ok || data.closed) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = data.closed ? "Clinic closed (Sunday)" : "Unavailable";
      els.wiSlot.appendChild(opt);
      return;
    }

    let count = 0;
    data.sessions.forEach((s) => {
      s.slots.forEach((slot) => {
        if (!slot.available) return;
        count += 1;
        const opt = document.createElement("option");
        opt.value = slot.start_time;
        opt.textContent = `${slot.label} (${s.label})`;
        els.wiSlot.appendChild(opt);
      });
    });
    if (count === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No open slots on this date";
      els.wiSlot.appendChild(opt);
    }
  }

  // Login handlers
  els.togglePwBtn.addEventListener("click", () => {
    const isPw = els.loginPass.type === "password";
    els.loginPass.type = isPw ? "text" : "password";
    els.togglePwBtn.textContent = isPw ? "Hide" : "Show";
  });

  els.loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.loginError.classList.add("hidden");
    els.loginBtn.disabled = true;
    els.loginBtnText.textContent = "Signing in...";
    els.loginSpinner.classList.remove("hidden");

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: els.loginUser.value.trim(),
          password: els.loginPass.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Invalid credentials."));
      showAuthState(true);
      els.loginForm.reset();
      await loadOverview();
    } catch (err) {
      els.loginError.textContent = err.message || "Sign in failed.";
      els.loginError.classList.remove("hidden");
    } finally {
      els.loginBtn.disabled = false;
      els.loginBtnText.textContent = "Sign In";
      els.loginSpinner.classList.add("hidden");
    }
  });

  els.logoutBtn.addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    showAuthState(false);
    showToast("Signed out.");
  });

  // Filters & actions
  els.filterDate.addEventListener("change", loadOverview);
  els.filterStatus.addEventListener("change", loadOverview);
  els.clearDateBtn.addEventListener("click", () => {
    els.filterDate.value = "";
    loadOverview();
  });
  els.refreshBtn.addEventListener("click", loadOverview);

  if (els.resetDemoBtn) {
    els.resetDemoBtn.addEventListener("click", async () => {
      if (!window.confirm("Reset all demo appointments and blocks back to clean sample data?")) return;
      const res = await fetch("/api/admin/reset-demo", { method: "POST" });
      if (res.ok) {
        showToast("Demo data restored.");
        loadOverview();
      } else {
        showToast("Reset failed.");
      }
    });
  }

  // Availability tabs (One Day vs Multi-Day Leave)
  els.segTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      els.segTabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", active ? "true" : "false");
      });
      els.blockSingleForm.classList.toggle("hidden", target !== "single");
      els.blockMultiForm.classList.toggle("hidden", target !== "multi");
      if (target === "multi") updateLeavePreview();
    });
  });

  // Scope pills (Full Day / Morning / Evening / Specific Slots)
  els.scopePills.forEach((pill) => {
    pill.addEventListener("click", () => {
      availState.scope = pill.dataset.scope;
      els.scopePills.forEach((p) => p.classList.toggle("active", p === pill));
      const showPicker = availState.scope === "slots";
      els.multiSlotPicker.classList.toggle("hidden", !showPicker);
      els.blockError.classList.add("hidden");
      if (showPicker) loadAdminBlockSlots();
    });
  });

  els.blockDate.addEventListener("change", () => {
    if (availState.scope === "slots") loadAdminBlockSlots();
  });

  els.pickAllMorning.addEventListener("click", () => {
    availState.sessionSlots.morning.forEach((t) => availState.selectedSlots.add(t));
    els.adminSlotsGrid.querySelectorAll(".admin-slot-chip:not(:disabled)").forEach((btn) => {
      if (availState.selectedSlots.has(btn.dataset.time)) btn.classList.add("selected");
    });
    updateSelectedSlotCount();
  });

  els.pickAllEvening.addEventListener("click", () => {
    availState.sessionSlots.evening.forEach((t) => availState.selectedSlots.add(t));
    els.adminSlotsGrid.querySelectorAll(".admin-slot-chip:not(:disabled)").forEach((btn) => {
      if (availState.selectedSlots.has(btn.dataset.time)) btn.classList.add("selected");
    });
    updateSelectedSlotCount();
  });

  els.clearPickedSlots.addEventListener("click", () => {
    availState.selectedSlots.clear();
    els.adminSlotsGrid.querySelectorAll(".admin-slot-chip.selected").forEach((b) => b.classList.remove("selected"));
    updateSelectedSlotCount();
  });

  els.leaveStart.addEventListener("change", updateLeavePreview);
  els.leaveEnd.addEventListener("change", updateLeavePreview);

  // Submit One-Day Block
  els.blockSingleForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.blockError.classList.add("hidden");

    const reason = els.blockReason.value.trim();
    if (reason.length < 2) {
      els.blockError.textContent = "Please enter a short reason.";
      els.blockError.classList.remove("hidden");
      return;
    }

    const payload = {
      mode: availState.scope,
      block_date: els.blockDate.value,
      reason,
    };
    if (availState.scope === "slots") {
      if (availState.selectedSlots.size === 0) {
        els.blockError.textContent = "Please select at least one time slot to block.";
        els.blockError.classList.remove("hidden");
        return;
      }
      payload.slot_times = Array.from(availState.selectedSlots).sort();
    }

    try {
      const res = await fetch("/api/admin/blocks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Could not apply block."));
      els.blockReason.value = "";
      showToast("Availability updated.");
      await loadOverview();
      if (availState.scope === "slots") await loadAdminBlockSlots();
    } catch (err) {
      els.blockError.textContent = err.message || "Could not apply block.";
      els.blockError.classList.remove("hidden");
    }
  });

  // Submit Multi-Day Leave
  els.blockMultiForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.leaveError.classList.add("hidden");

    const reason = els.leaveReason.value.trim();
    if (reason.length < 2) {
      els.leaveError.textContent = "Please enter a short reason for leave.";
      els.leaveError.classList.remove("hidden");
      return;
    }

    try {
      const res = await fetch("/api/admin/blocks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: "multi_day",
          start_date: els.leaveStart.value,
          end_date: els.leaveEnd.value,
          reason,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Could not apply multi-day leave."));
      els.leaveReason.value = "";
      showToast(`Leave applied (${data.created_count} open day${data.created_count === 1 ? "" : "s"}).`);
      await loadOverview();
    } catch (err) {
      els.leaveError.textContent = err.message || "Could not apply multi-day leave.";
      els.leaveError.classList.remove("hidden");
    }
  });

  updateLeavePreview();

  // Walk-in modal
  els.openWalkinBtn.addEventListener("click", () => {
    els.walkinError.classList.add("hidden");
    els.walkinModal.classList.remove("hidden");
    loadWalkinSlots();
  });
  els.closeWalkinBtn.addEventListener("click", () => els.walkinModal.classList.add("hidden"));
  els.walkinModal.addEventListener("click", (e) => {
    if (e.target === els.walkinModal) els.walkinModal.classList.add("hidden");
  });
  els.wiTreatment.addEventListener("change", loadWalkinSlots);
  els.wiDate.addEventListener("change", loadWalkinSlots);

  els.walkinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.walkinError.classList.add("hidden");
    if (!els.wiSlot.value) {
      els.walkinError.textContent = "Please choose an available slot.";
      els.walkinError.classList.remove("hidden");
      return;
    }

    try {
      const res = await fetch("/api/admin/appointments/walk-in", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          treatment_id: els.wiTreatment.value,
          appt_date: els.wiDate.value,
          start_time: els.wiSlot.value,
          patient_name: els.wiName.value.trim(),
          patient_phone: els.wiPhone.value.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Could not add walk-in."));
      els.walkinForm.reset();
      els.wiDate.value = body.dataset.today;
      els.walkinModal.classList.add("hidden");
      showToast(`Walk-in saved (${data.reference_code}).`);
      loadOverview();
    } catch (err) {
      els.walkinError.textContent = err.message || "Could not save walk-in.";
      els.walkinError.classList.remove("hidden");
    }
  });

  // Boot auth check
  (async () => {
    const res = await fetch("/api/auth/me");
    const data = await res.json();
    if (data.authenticated) {
      showAuthState(true);
      await loadOverview();
    } else {
      showAuthState(false);
    }
  })();
})();
