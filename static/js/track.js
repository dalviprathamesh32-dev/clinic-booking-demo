(function () {
  "use strict";

  const state = {
    token: null,
    referenceCode: null,
    phone: null,
  };

  const els = {
    lookupView: document.getElementById("lookup-view"),
    statusView: document.getElementById("status-view"),
    lookupForm: document.getElementById("lookup-form"),
    lookupRef: document.getElementById("lookup-ref"),
    lookupPhone: document.getElementById("lookup-phone"),
    lookupError: document.getElementById("lookup-error"),
    lookupBtn: document.getElementById("lookup-btn"),
    lookupBtnText: document.getElementById("lookup-btn-text"),
    lookupSpinner: document.getElementById("lookup-spinner"),
    trackTreatment: document.getElementById("track-treatment"),
    trackRefLine: document.getElementById("track-ref-line"),
    trackBadge: document.getElementById("track-status-badge"),
    trackStepper: document.getElementById("track-stepper"),
    trackDetails: document.getElementById("track-details"),
    trackMessage: document.getElementById("track-message"),
    cancelBtn: document.getElementById("cancel-appt-btn"),
    anotherBtn: document.getElementById("lookup-another-btn"),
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

  function addRow(label, value) {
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

  function renderAppointment(data) {
    els.trackTreatment.textContent = data.treatment_name;
    els.trackRefLine.textContent = `Ref: ${data.reference_code}`;
    els.trackBadge.textContent = data.status;
    els.trackBadge.className = `status-badge status-${data.status}`;

    const stages = ["pending", "confirmed", "completed"];
    const currentIdx = stages.indexOf(data.status);
    els.trackStepper.querySelectorAll(".lc-step").forEach((el, idx) => {
      el.classList.remove("active", "done");
      if (data.status === "cancelled") return;
      if (idx < currentIdx) el.classList.add("done");
      else if (idx === currentIdx) el.classList.add("active");
    });
    els.trackStepper.classList.toggle("hidden", data.status === "cancelled");

    els.trackDetails.textContent = "";
    els.trackDetails.appendChild(addRow("Date", data.appt_date));
    els.trackDetails.appendChild(addRow("Time", `${data.start_label} – ${data.end_label}`));
    els.trackDetails.appendChild(addRow("Duration", `${data.duration_min} min`));
    els.trackDetails.appendChild(addRow("Indicative Fee", `₹${Number(data.fee_inr).toLocaleString("en-IN")}`));
    els.trackDetails.appendChild(addRow("Patient", data.patient_name));
    els.trackDetails.appendChild(addRow("Phone (Masked)", data.patient_phone_masked));

    const canCancel = data.status === "pending" || data.status === "confirmed";
    els.cancelBtn.classList.toggle("hidden", !canCancel);

    els.trackMessage.classList.add("hidden");
    if (data.status === "cancelled") {
      els.trackMessage.textContent = "This appointment has been cancelled and the chair slot is now free.";
      els.trackMessage.className = "alert alert-error";
    } else if (data.status === "completed") {
      els.trackMessage.textContent = "This visit has been marked completed.";
      els.trackMessage.className = "alert alert-success";
    }

    els.lookupView.classList.add("hidden");
    els.statusView.classList.remove("hidden");
  }

  async function doLookup(payload) {
    els.lookupError.classList.add("hidden");
    els.lookupBtn.disabled = true;
    els.lookupBtnText.textContent = "Checking...";
    els.lookupSpinner.classList.remove("hidden");

    try {
      const res = await fetch("/api/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Appointment not found."));
      renderAppointment(data);
    } catch (err) {
      els.lookupError.textContent = err.message || "Lookup failed.";
      els.lookupError.classList.remove("hidden");
      els.lookupView.classList.remove("hidden");
      els.statusView.classList.add("hidden");
    } finally {
      els.lookupBtn.disabled = false;
      els.lookupBtnText.textContent = "Check Status";
      els.lookupSpinner.classList.add("hidden");
    }
  }

  els.lookupForm.addEventListener("submit", (e) => {
    e.preventDefault();
    state.token = null;
    state.referenceCode = els.lookupRef.value.trim().toUpperCase();
    state.phone = els.lookupPhone.value.trim();
    doLookup({ reference_code: state.referenceCode, patient_phone: state.phone });
  });

  els.cancelBtn.addEventListener("click", async () => {
    if (!window.confirm("Cancel this appointment and free the time slot?")) return;
    els.cancelBtn.disabled = true;
    els.cancelBtn.textContent = "Cancelling...";

    const payload = state.token
      ? { token: state.token }
      : { reference_code: state.referenceCode, patient_phone: state.phone };

    try {
      const res = await fetch("/api/track/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(extractError(data, "Could not cancel appointment."));
      renderAppointment(data);
      showToast("Appointment cancelled. Slot freed.");
    } catch (err) {
      els.trackMessage.textContent = err.message || "Cancellation failed.";
      els.trackMessage.className = "alert alert-error";
    } finally {
      els.cancelBtn.disabled = false;
      els.cancelBtn.textContent = "Cancel Appointment";
    }
  });

  els.anotherBtn.addEventListener("click", () => {
    state.token = null;
    state.referenceCode = null;
    state.phone = null;
    els.lookupForm.reset();
    els.statusView.classList.add("hidden");
    els.lookupView.classList.remove("hidden");
    if (window.location.search) {
      window.history.replaceState({}, "", "/track");
    }
  });

  // Auto-load magic tracking link (?token=...)
  const params = new URLSearchParams(window.location.search);
  const magicToken = params.get("token");
  if (magicToken) {
    state.token = magicToken;
    doLookup({ token: magicToken });
  }
})();
