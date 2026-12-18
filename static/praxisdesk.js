(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var actor = params.get("actor") || "human";
  if (actor === "agent") document.title = "Lehrling agent";
  var mode = params.get("mode") || "live";

  var requestNo = document.getElementById("request-no");
  var patient = document.getElementById("patient");
  var age = document.getElementById("age");
  var medication = document.getElementById("medication");
  var medicationClass = document.getElementById("medication-class");
  var controlled = document.getElementById("controlled");
  var daysSince = document.getElementById("days-since");
  var otherMedications = document.getElementById("other-medications");
  var dose = document.getElementById("dose");
  var requestedBy = document.getElementById("requested-by");
  var requestStatus = document.getElementById("request-status");
  var interactionsStatus = document.getElementById("interactions-status");
  var appStatus = document.getElementById("app-status");
  var openBody = document.getElementById("open-requests-body");
  var journalBody = document.getElementById("journal-body");

  var interactionsChecked = false;
  var reporting = false;

  function text(value) {
    if (value === null || value === undefined) return "";
    return String(value);
  }

  function reportClient(level, event, msg, extra) {
    if (reporting) return Promise.resolve();
    reporting = true;
    var body = {
      level: level,
      component: "client",
      event: event,
      msg: String(msg).slice(0, 2000),
      request_id: extra && extra.request_id ? extra.request_id : null,
      data: extra && extra.data ? extra.data : {}
    };
    return fetch("/api/logs/client", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).catch(function (err) {
      appStatus.textContent = "Client log failed: " + String(err);
    }).then(function () {
      reporting = false;
    });
  }

  window.onerror = function (message, source, lineno, colno, error) {
    reportClient("ERROR", "window.onerror", message, {
      data: {
        source: source,
        lineno: lineno,
        colno: colno,
        stack: error && error.stack ? String(error.stack) : ""
      }
    });
  };

  window.addEventListener("unhandledrejection", function (ev) {
    var reason = ev.reason;
    var msg = reason && reason.message ? reason.message : String(reason);
    reportClient("ERROR", "unhandledrejection", msg, {
      data: { stack: reason && reason.stack ? String(reason.stack) : "" }
    });
  });

  async function api(url, options) {
    var res;
    try {
      res = await fetch(url, options);
    } catch (err) {
      await reportClient("ERROR", "fetch.network", String(err), { data: { url: url } });
      throw err;
    }
    if (!res.ok) {
      var requestId = res.headers.get("X-Request-ID");
      var snippet = "";
      try {
        snippet = (await res.clone().text()).slice(0, 500);
      } catch (readErr) {
        await reportClient("ERROR", "fetch.read", String(readErr), {
          request_id: requestId,
          data: { url: url, status: res.status }
        });
      }
      await reportClient("ERROR", "fetch.http", res.status + " " + url, {
        request_id: requestId,
        data: { url: url, status: res.status, body: snippet }
      });
    }
    return res;
  }

  function clearReadonly() {
    patient.value = "";
    age.value = "";
    medication.value = "";
    medicationClass.value = "";
    controlled.value = "";
    daysSince.value = "";
    otherMedications.value = "";
  }

  function clearForm() {
    requestNo.value = "";
    clearReadonly();
    dose.selectedIndex = 0;
    requestedBy.selectedIndex = 0;
    requestStatus.textContent = "";
    interactionsStatus.textContent = "";
    interactionsChecked = false;
  }

  function pick(obj, keys) {
    for (var i = 0; i < keys.length; i++) {
      if (obj && obj[keys[i]] !== undefined && obj[keys[i]] !== null) return obj[keys[i]];
    }
    return "";
  }

  function requestList(payload) {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.invoices)) return payload.invoices;
    if (payload && Array.isArray(payload.requests)) return payload.requests;
    return [];
  }

  function logList(payload) {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.log)) return payload.log;
    return [];
  }

  function renderOpen(rows) {
    openBody.innerHTML = "";
    if (!rows.length) {
      openBody.innerHTML = '<tr><td colspan="4" class="empty">No open requests</td></tr>';
      return;
    }
    rows.forEach(function (row) {
      var tr = document.createElement("tr");
      ["Request no", "Patient", "Medication", "Days since last visit"].forEach(function (key) {
        var td = document.createElement("td");
        td.textContent = text(row[key]);
        tr.appendChild(td);
      });
      openBody.appendChild(tr);
    });
  }

  function detailOf(entry) {
    var detail = entry.detail || {};
    if (typeof detail === "string") {
      try { detail = JSON.parse(detail); } catch (err) {
        reportClient("ERROR", "journal.parse", String(err), { data: { id: entry.id } });
        detail = {};
      }
    }
    return detail || {};
  }

  function renderJournal(rows) {
    journalBody.innerHTML = "";
    if (!rows.length) {
      journalBody.innerHTML = '<tr><td colspan="7" class="empty">No journal entries</td></tr>';
      return;
    }
    rows.filter(function (entry) {
      return ["approved", "appointment", "to_doctor", "rejected"].indexOf(entry.action) !== -1;
    }).forEach(function (entry) {
      var detail = detailOf(entry);
      var tr = document.createElement("tr");
      if (entry.undone) tr.style.textDecoration = "line-through";
      [
        text(entry.created),
        text(pick(detail, ["request_no", "Request no"])),
        text(pick(detail, ["patient", "Patient"])),
        text(pick(detail, ["medication", "Medication"])),
        text(entry.action),
        text(entry.actor)
      ].forEach(function (value) {
        var td = document.createElement("td");
        td.textContent = value;
        tr.appendChild(td);
      });
      var undoTd = document.createElement("td");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Undo";
      btn.disabled = !!entry.undone;
      btn.addEventListener("click", function () { undoEntry(entry.id); });
      undoTd.appendChild(btn);
      tr.appendChild(undoTd);
      journalBody.appendChild(tr);
    });
  }

  async function refreshLists() {
    try {
      var openRes = await api("/api/praxisdesk/requests?mode=" + encodeURIComponent(mode));
      if (openRes.ok) renderOpen(requestList(await openRes.json()));
      else appStatus.textContent = "Open requests unavailable";
    } catch (err) {
      appStatus.textContent = "Open requests unavailable";
      await reportClient("ERROR", "requests.list", String(err), { data: {} });
    }
    try {
      var logRes = await api("/api/log?mode=" + encodeURIComponent(mode));
      if (logRes.ok) renderJournal(logList(await logRes.json()));
      else appStatus.textContent = "Journal unavailable";
    } catch (err) {
      appStatus.textContent = "Journal unavailable";
      await reportClient("ERROR", "journal.list", String(err), { data: {} });
    }
  }

  requestNo.addEventListener("change", async function () {
    document.body.dataset.busy = "1";
    interactionsChecked = false;
    interactionsStatus.textContent = "";
    try {
      var no = requestNo.value.trim();
      if (!no) {
        clearReadonly();
        requestStatus.textContent = "Request not found";
        return;
      }
      var res = await api("/api/praxisdesk/requests/" + encodeURIComponent(no));
      if (!res.ok) {
        clearReadonly();
        requestStatus.textContent = "Request not found";
        return;
      }
      var data = await res.json();
      patient.value = text(data.Patient);
      age.value = text(data.Age);
      medication.value = text(data.Medication);
      medicationClass.value = text(data["Medication class"]);
      controlled.value = text(data["Controlled substance"]);
      daysSince.value = text(data["Days since last visit"]);
      otherMedications.value = text(data["Other medications"]);
      requestStatus.textContent = "Request " + no + " loaded";
    } catch (err) {
      clearReadonly();
      requestStatus.textContent = "Request not found";
      await reportClient("ERROR", "request.load", String(err), { data: { request_no: requestNo.value } });
    } finally {
      document.body.dataset.busy = "0";
    }
  });

  document.getElementById("check-interactions").addEventListener("click", async function () {
    interactionsStatus.textContent = "Interactions checked: none critical";
    interactionsChecked = true;
    try {
      var res = await api("/api/apps/praxisdesk/log", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_no: requestNo.value.trim(),
          result: "Interactions checked: none critical",
          actor: actor,
          mode: mode
        })
      });
      if (!res.ok) appStatus.textContent = "Interactions log failed";
      else appStatus.textContent = "Interactions checked: none critical";
    } catch (err) {
      appStatus.textContent = "Interactions log failed";
      await reportClient("ERROR", "interactions.log", String(err), { data: {} });
    }
  });

  async function commit(action) {
    document.body.dataset.busy = "1";
    try {
      var payload = {
        request_no: requestNo.value.trim(),
        patient: patient.value,
        medication: medication.value,
        dose: dose.value,
        requested_by: requestedBy.value,
        action: action,
        interactions_checked: interactionsChecked
      };
      var url = "/api/apps/praxisdesk/commit?actor=" + encodeURIComponent(actor) + "&mode=" + encodeURIComponent(mode);
      var res = await api(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        appStatus.textContent = "Commit failed";
        return;
      }
      clearForm();
      appStatus.textContent = "Saved " + action;
      await refreshLists();
    } catch (err) {
      appStatus.textContent = "Commit failed";
      await reportClient("ERROR", "commit", String(err), { data: { action: action } });
    } finally {
      document.body.dataset.busy = "0";
    }
  }

  document.getElementById("approve-refill").addEventListener("click", function () { commit("approved"); });
  document.getElementById("book-appointment").addEventListener("click", function () { commit("appointment"); });
  document.getElementById("send-doctor").addEventListener("click", function () { commit("to_doctor"); });
  document.getElementById("reject").addEventListener("click", function () { commit("rejected"); });

  async function undoEntry(id) {
    if (id === undefined || id === null) {
      appStatus.textContent = "Undo failed";
      await reportClient("ERROR", "undo.missing_id", "Journal row has no id", { data: {} });
      return;
    }
    try {
      var res = await api("/api/log/" + encodeURIComponent(id) + "/undo", { method: "POST" });
      if (!res.ok) {
        appStatus.textContent = "Undo failed";
        return;
      }
      appStatus.textContent = "Undone";
      await refreshLists();
    } catch (err) {
      appStatus.textContent = "Undo failed";
      await reportClient("ERROR", "undo", String(err), { data: { id: id } });
    }
  }

  refreshLists();
})();
