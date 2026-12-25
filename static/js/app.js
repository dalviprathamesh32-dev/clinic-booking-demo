(function () {
  "use strict";

  const body = document.body;
  const minDate = body.dataset.minDate;
  const maxDate = body.dataset.maxDate;
  const currency = body.dataset.currency || "₹";

  const state = {
    treatmentId: null,
    treatmentName: null,
    durationMin: 0,
    feeInr: 0,
    date: minDate,
    startTime: null,
    startLabel: null,
  };

  const els = {
    categoryFilters: document.getElementById("category-filters"),
    overviewCards: document.querySelectorAll("#treatments-overview .treatment-card"),
    pickButtons: document.querySelectorAll(".js-pick-treatment"),
    serviceOptions: document.querySelectorAll(".service-option"),
    quickDates: document.getElementById("quick-dates"),
    bookingDate: document.getElementById("booking-date"),
    slotHelper: document.getElementById("slot-helper"),
    slotsContainer: document.getElementById("slots-container"),
    selectionSummary: document.getElementById("selection-summary"),
    ticketService: document.getElementById("ticket-service"),
    ticketDatetime: document.getElementById("ticket-datetime"),
    ticketPrice: document.getElementById("ticket-price"),
    bookingForm: document.getElementById("booking-form"),
    patientName: document.getElementById("patient-name"),
    patientPhone: document.getElementById("patient-phone"),
    formError: document.getElementById("form-error"),
    submitBtn: document.getElementById("submit-btn"),
    submitBtnText: document.getElementById("submit-btn-text"),
    submitSpinner: document.getElementById("submit-spinner"),
    bookingSteps: document.getElementById("booking-steps"),
    stepper: document.getElementById("booking-stepper"),
    confirmationCard: document.getElementById("confirmation-card"),
    confirmRefCode: document.getElementById("confirm-ref-code"),
    confirmDetails: document.getElementById("confirm-details"),
    copyRefBtn: document.getElementById("copy-ref-btn"),
    whatsappLink: document.getElementById("whatsapp-link"),
    trackLink: document.getElementById("track-link"),
    bookAnotherBtn: document.getElementById("book-another-btn"),
    stickyBar: document.getElementById("sticky-bar"),
    stickyService: document.getElementById("sticky-service"),
    stickySlot: document.getElementById("sticky-slot"),
    stickyCta: document.getElementById("sticky-cta"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  function showToast(msg) {
    if (!els.toast) return;
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 2600);
  }

  function extractError(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail[0].msg || fallback;
    }
    return fallback;
  }

  function formatCurrency(val) {
    return currency + Number(val || 0).toLocaleString("en-IN");
  }

  function formatDateShort(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    return dt.toLocaleDateString("en-IN", {
      weekday: "short",
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    });
  }

  function updateStepper() {
    const items = els.stepper.querySelectorAll(".stepper-item");
    const fill1 = document.getElementById("stepper-fill-1");
    const fill2 = document.getElementById("stepper-fill-2");

    const step = !state.treatmentId ? 1 : !state.startTime ? 2 : 3;
    items.forEach((item) => {
      const n = Number(item.dataset.step);
      item.classList.toggle("active", n === step);
      item.classList.toggle("done", n < step);
    });
    if (fill1) fill1.style.width = state.treatmentId ? "100%" : "0%";
    if (fill2) fill2.style.width = state.startTime ? "100%" : "0%";
  }

  function updateSummaryAndSticky() {
    if (state.treatmentId && state.startTime) {
      els.selectionSummary.classList.remove("hidden");
      els.ticketService.textContent = `${state.treatmentName} (${state.durationMin} min)`;
      els.ticketDatetime.textContent = `${formatDateShort(state.date)} at ${state.startLabel}`;
      els.ticketPrice.textContent = formatCurrency(state.feeInr);
    } else {
      els.selectionSummary.classList.add("hidden");
    }

    if (state.treatmentId && els.confirmationCard.classList.contains("hidden")) {
      els.stickyService.textContent = state.treatmentName;
      els.stickySlot.textContent = state.startTime
        ? `${formatDateShort(state.date)} · ${state.startLabel}`
        : "Pick a date & time slot";
      els.stickyCta.setAttribute("href", state.startTime ? "#step-details" : "#step-datetime");
      els.stickyCta.textContent = state.startTime ? "Enter Details →" : "Pick Slot →";
      els.stickyBar.classList.add("visible");
    } else {
      els.stickyBar.classList.remove("visible");
    }
    updateStepper();
  }

  function buildQuickDates() {
    const [y, m, d] = minDate.split("-").map(Number);
    const start = new Date(Date.UTC(y, m - 1, d));
    els.quickDates.textContent = "";

    for (let i = 0; i < 7; i += 1) {
      const dt = new Date(start.getTime() + i * 86400000);
      const iso = dt.toISOString().slice(0, 10);
      if (iso > maxDate) break;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "date-pill";
      btn.dataset.date = iso;
      if (dt.getUTCDay() === 0) btn.classList.add("closed");
      if (iso === state.date) btn.classList.add("active");

      const daySpan = document.createElement("span");
      daySpan.className = "dp-day";
      daySpan.textContent = i === 0 ? "Today" : i === 1 ? "Tmrw" : dt.toLocaleDateString("en-IN", { weekday: "short", timeZone: "UTC" });

      const numSpan = document.createElement("span");
      numSpan.className = "dp-num";
      numSpan.textContent = dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

      btn.appendChild(daySpan);
      btn.appendChild(numSpan);
      btn.addEventListener("click", () => {
        state.date = iso;
        state.startTime = null;
        state.startLabel = null;
        els.bookingDate.value = iso;
        syncQuickDateActive();
        updateSummaryAndSticky();
        loadSlots();
      });
      els.quickDates.appendChild(btn);
    }
  }

  function syncQuickDateActive() {
    els.quickDates.querySelectorAll(".date-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.date === state.date);
    });
  }

  function renderSlotsLoading() {
    els.slotsContainer.textContent = "";
    const grid = document.createElement("div");
    grid.className = "slots-grid";
    for (let i = 0; i < 6; i += 1) {
      const sk = document.createElement("div");
      sk.className = "skeleton-slot";
      grid.appendChild(sk);
    }
    els.slotsContainer.appendChild(grid);
  }

  async function loadSlots() {
    if (!state.treatmentId) {
      els.slotsContainer.textContent = "";
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "Choose a treatment in Step 1 to see open Morning & Evening slots.";
      els.slotsContainer.appendChild(empty);
      return;
    }

    els.slotHelper.textContent = `Showing slots for ${state.treatmentName} (${state.durationMin} min + sanitization buffer).`;
    renderSlotsLoading();

    try {
      const res = await fetch(
        `/api/slots?date=${encodeURIComponent(state.date)}&treatment_id=${encodeURIComponent(state.treatmentId)}`
      );
      const data = await res.json();
      if (!res.ok) {
        throw new Error(extractError(data, "Could not load available slots."));
      }

      els.slotsContainer.textContent = "";
      if (data.closed) {
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.textContent = `${data.reason || "Clinic closed on this day."} Please pick another date.`;
        els.slotsContainer.appendChild(empty);
        return;
      }

      let totalAvailable = 0;
      data.sessions.forEach((session) => {
        const wrap = document.createElement("div");
        const title = document.createElement("h3");
        title.className = "slot-group-title";
        title.textContent = session.label + " ";
        const hours = document.createElement("span");
        hours.textContent = session.display;
        title.appendChild(hours);
        wrap.appendChild(title);

        const grid = document.createElement("div");
        grid.className = "slots-grid";

        session.slots.forEach((slot) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "slot-btn";
          btn.textContent = slot.label;
          if (!slot.available) {
            btn.disabled = true;
            btn.title = slot.reason === "blocked" ? "Blocked by clinic" : "Unavailable";
          } else {
            totalAvailable += 1;
            if (state.startTime === slot.start_time) btn.classList.add("selected");
            btn.addEventListener("click", () => {
              state.startTime = slot.start_time;
              state.startLabel = slot.label;
              els.slotsContainer.querySelectorAll(".slot-btn").forEach((b) => b.classList.remove("selected"));
              btn.classList.add("selected");
              els.formError.classList.add("hidden");
              updateSummaryAndSticky();
              const detailsEl = document.getElementById("step-details");
              if (detailsEl && window.innerWidth < 768) {
                detailsEl.scrollIntoView({ behavior: "smooth", block: "start" });
              }
            });
          }
          grid.appendChild(btn);
        });

        if (session.slots.length === 0) {
          const empty = document.createElement("div");
          empty.className = "empty-state";
          empty.textContent = "No slots fit in this session.";
          wrap.appendChild(empty);
        } else {
          wrap.appendChild(grid);
        }
        els.slotsContainer.appendChild(wrap);
      });

      if (totalAvailable === 0) {
        const note = document.createElement("div");
        note.className = "empty-state";
        note.textContent = "All slots on this date are booked, blocked, or past. Please try another date.";
        els.slotsContainer.appendChild(note);
      }
    } catch (err) {
      els.slotsContainer.textContent = "";
      const errBox = document.createElement("div");
      errBox.className = "alert alert-error";
      errBox.textContent = err.message || "Unable to load slots right now.";
      els.slotsContainer.appendChild(errBox);
    }
  }

  function selectTreatment(btn, shouldScroll) {
    state.treatmentId = btn.dataset.treatmentId;
    state.treatmentName = btn.dataset.treatmentName;
    state.durationMin = Number(btn.dataset.duration || 0);
    state.feeInr = Number(btn.dataset.fee || 0);
    state.startTime = null;
    state.startLabel = null;

    els.serviceOptions.forEach((opt) => {
      opt.classList.toggle("selected", opt.dataset.treatmentId === state.treatmentId);
    });
    els.formError.classList.add("hidden");
    updateSummaryAndSticky();
    loadSlots();
    if (shouldScroll) {
      document.getElementById("step-datetime").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function showFormError(msg) {
    els.formError.textContent = msg;
    els.formError.classList.remove("hidden");
  }

  function renderSummaryRow(label, value) {
    const row = document.createElement("div");
    row.className = "summary-row";
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    row.appendChild(dt);
    row.appendChild(dd);
    return row;
  }

  // Category filter chips
  if (els.categoryFilters) {
    els.categoryFilters.addEventListener("click", (e) => {
      const chip = e.target.closest(".filter-chip");
      if (!chip) return;
      const cat = chip.dataset.category;
      els.categoryFilters.querySelectorAll(".filter-chip").forEach((c) => c.classList.toggle("active", c === chip));
      els.overviewCards.forEach((card) => {
        card.classList.toggle("hidden", cat !== "all" && card.dataset.category !== cat);
      });
    });
  }

  // Overview "Book Slot" buttons
  els.pickButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.dataset.treatmentId;
      const opt = Array.from(els.serviceOptions).find((o) => o.dataset.treatmentId === targetId);
      if (opt) selectTreatment(opt, true);
    });
  });

  // Step 1 options
  els.serviceOptions.forEach((btn) => {
    btn.addEventListener("click", () => selectTreatment(btn, false));
  });

  // Date picker input
  els.bookingDate.addEventListener("change", () => {
    if (!els.bookingDate.value) return;
    state.date = els.bookingDate.value;
    state.startTime = null;
    state.startLabel = null;
    syncQuickDateActive();
    updateSummaryAndSticky();
    loadSlots();
  });

  // Submit booking (strictly name + phone only)
  els.bookingForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.formError.classList.add("hidden");

    if (!state.treatmentId) {
      showFormError("Please choose a treatment in Step 1 first.");
      return;
    }
    if (!state.startTime) {
      showFormError("Please pick an available time slot in Step 2.");
      return;
    }

    const name = els.patientName.value.trim();
    const phone = els.patientPhone.value.trim();
    if (name.length < 2) {
      showFormError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (!phone) {
      showFormError("Please enter your 10-digit mobile number.");
      return;
    }

    els.submitBtn.disabled = true;
    els.submitBtnText.textContent = "Reserving...";
    els.submitSpinner.classList.remove("hidden");

    try {
      const res = await fetch("/api/appointments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          treatment_id: state.treatmentId,
          appt_date: state.date,
          start_time: state.startTime,
          patient_name: name,
          patient_phone: phone,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 409) {
          loadSlots();
        }
        throw new Error(extractError(data, "Could not complete appointment."));
      }

      els.confirmRefCode.textContent = data.reference_code;
      els.confirmDetails.textContent = "";
      els.confirmDetails.appendChild(renderSummaryRow("Treatment", `${data.treatment_name} (${data.duration_min} min)`));
      els.confirmDetails.appendChild(renderSummaryRow("Date", formatDateShort(data.appt_date)));
      els.confirmDetails.appendChild(renderSummaryRow("Time", `${data.start_label} – ${data.end_label}`));
      els.confirmDetails.appendChild(renderSummaryRow("Patient", data.patient_name));
      els.confirmDetails.appendChild(renderSummaryRow("Phone (Masked)", data.patient_phone_masked));
      els.confirmDetails.appendChild(renderSummaryRow("Indicative Fee", formatCurrency(data.fee_inr)));
      els.confirmDetails.appendChild(renderSummaryRow("Status", "Pending Confirmation"));

      els.whatsappLink.href = data.whatsapp_summary_url;
      els.trackLink.href = data.track_path || "/track";

      document.body.classList.add("booking-confirmed");
      els.bookingSteps.classList.add("hidden");
      els.stepper.classList.add("hidden");
      els.confirmationCard.classList.remove("hidden");
      els.stickyBar.classList.remove("visible");
      window.scrollTo({ top: 0, behavior: "smooth" });
      showToast("Appointment reserved (Demo)");
    } catch (err) {
      showFormError(err.message || "Something went wrong. Please try again.");
    } finally {
      els.submitBtn.disabled = false;
      els.submitBtnText.textContent = "Confirm Appointment";
      els.submitSpinner.classList.add("hidden");
    }
  });

  els.copyRefBtn.addEventListener("click", async () => {
    const code = els.confirmRefCode.textContent;
    try {
      await navigator.clipboard.writeText(code);
      showToast(`Copied ${code}`);
    } catch {
      showToast(`Ref: ${code}`);
    }
  });

  els.bookAnotherBtn.addEventListener("click", () => {
    els.bookingForm.reset();
    state.startTime = null;
    state.startLabel = null;
    document.body.classList.remove("booking-confirmed");
    els.confirmationCard.classList.add("hidden");
    els.bookingSteps.classList.remove("hidden");
    els.stepper.classList.remove("hidden");
    updateSummaryAndSticky();
    loadSlots();
    document.getElementById("booking-flow").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  // Init
  buildQuickDates();
  updateStepper();
})();
