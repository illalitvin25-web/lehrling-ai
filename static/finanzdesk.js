(function () {
  "use strict";

  var UID_RE = /^(ATU\d{8}|DE\d{9})$/;
  var params = new URLSearchParams(window.location.search);
  var actor = params.get("actor") || "human";
  var mode = params.get("mode") || "live";

  var invoiceNo = document.getElementById("invoice-no");
  var supplier = document.getElementById("supplier");
  var country = document.getElementById("country");
  var supplierStatus = document.getElementById("supplier-status");
  var uid = document.getElementById("uid");
  var amount = document.getElementById("amount");
  var dueInDays = document.getElementById("due-in-days");
  var category = document.getElementById("category");
  var payTo = document.getElementById("pay-to");
  var invoiceStatus = document.getElementById("invoice-status");
  var uidStatus = document.getElementById("uid-status");
  var appStatus = document.getElementById("app-status");
  var openBody = document.getElementById("open-invoices-body");
  var journalBody = document.getElementById("journal-body");

  var uidChecked = false;
  var loadedInvoice = null;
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
    supplier.value = "";
    country.value = "";
    supplierStatus.value = "";
    uid.value = "";
    amount.value = "";
    dueInDays.value = "";
    loadedInvoice = null;
  }

  function clearForm() {
    invoiceNo.value = "";
    clearReadonly();
    category.selectedIndex = 0;
    payTo.selectedIndex = 0;
    invoiceStatus.textContent = "";
    uidStatus.textContent = "";
    uidChecked = false;
  }

  function pick(obj, keys) {
    for (var i = 0; i < keys.length; i++) {
      if (obj && obj[keys[i]] !== undefined && obj[keys[i]] !== null) return obj[keys[i]];
    }
    return "";
  }

  function invoiceList(payload) {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.invoices)) return payload.invoices;
    if (payload && Array.isArray(payload.items)) return payload.items;
    return [];
  }

  function logList(payload) {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.log)) return payload.log;
    if (payload && Array.isArray(payload.items)) return payload.items;
    if (payload && Array.isArray(payload.entries)) return payload.entries;
    return [];
  }

  function renderOpen(rows) {
    openBody.innerHTML = "";
    if (!rows.length) {
      openBody.innerHTML = '<tr><td colspan="4" class="empty">No open invoices</td></tr>';
      return;
    }
    rows.forEach(function (row) {
      var tr = document.createElement("tr");
      ["invoice_no", "supplier", "amount", "due_in_days"].forEach(function (key, idx) {
        var td = document.createElement("td");
        var aliases = [
          ["invoice_no", "Invoice no", "no"],
          ["supplier", "Supplier"],
          ["amount", "Amount"],
          ["due_in_days", "Due in days"]
        ][idx];
        td.textContent = text(pick(row, aliases));
        tr.appendChild(td);
      });
      openBody.appendChild(tr);
    });
  }

  function detailOf(entry) {
    var detail = entry.detail || entry.detail_json || entry.state || entry.state_json || {};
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
    rows.forEach(function (entry) {
      var detail = detailOf(entry);
      var tr = document.createElement("tr");
      if (entry.undone) tr.style.textDecoration = "line-through";
      var cells = [
        text(pick(entry, ["created", "time", "ts"])),
        text(pick(detail, ["invoice_no", "Invoice no"]) || pick(entry, ["invoice_no"])),
        text(pick(detail, ["supplier", "Supplier"]) || pick(entry, ["supplier"])),
        text(pick(detail, ["amount", "Amount"]) || pick(entry, ["amount"])),
        text(pick(entry, ["action"]) || pick(detail, ["action"])),
        text(pick(entry, ["actor", "who"]) || pick(detail, ["actor"]))
      ];
      cells.forEach(function (value) {
        var td = document.createElement("td");
        td.textContent = value;
        tr.appendChild(td);
      });
      var undoTd = document.createElement("td");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Undo";
      btn.disabled = !!entry.undone;
      btn.addEventListener("click", function () {
        undoEntry(entry.id);
      });
      undoTd.appendChild(btn);
      tr.appendChild(undoTd);
      journalBody.appendChild(tr);
    });
  }

  async function refreshLists() {
    try {
      var openRes = await api("/api/finanzdesk/invoices");
      if (openRes.ok) renderOpen(invoiceList(await openRes.json()));
      else appStatus.textContent = "Open invoices unavailable";
    } catch (err) {
      appStatus.textContent = "Open invoices unavailable";
      await reportClient("ERROR", "invoices.list", String(err), { data: {} });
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

  invoiceNo.addEventListener("change", async function () {
    document.body.dataset.busy = "1";
    uidChecked = false;
    uidStatus.textContent = "";
    try {
      var no = invoiceNo.value.trim();
      if (!no) {
        clearReadonly();
        invoiceStatus.textContent = "Invoice not found";
        return;
      }
      var res = await api("/api/finanzdesk/invoices/" + encodeURIComponent(no));
      if (res.status === 404 || !res.ok) {
        clearReadonly();
        invoiceStatus.textContent = "Invoice not found";
        return;
      }
      var data = await res.json();
      var inv = data.invoice || data;
      supplier.value = text(pick(inv, ["supplier", "Supplier"]));
      country.value = text(pick(inv, ["country", "Country"]));
      supplierStatus.value = text(pick(inv, ["supplier_status", "Supplier status"]));
      uid.value = text(pick(inv, ["uid", "UID"]));
      amount.value = text(pick(inv, ["amount", "Amount"]));
      dueInDays.value = text(pick(inv, ["due_in_days", "Due in days"]));
      loadedInvoice = no;
      invoiceStatus.textContent = "Invoice " + no + " loaded";
    } catch (err) {
      clearReadonly();
      invoiceStatus.textContent = "Invoice not found";
      await reportClient("ERROR", "invoice.load", String(err), { data: { invoice_no: invoiceNo.value } });
    } finally {
      document.body.dataset.busy = "0";
    }
  });

  document.getElementById("check-uid").addEventListener("click", async function () {
    var value = uid.value.trim();
    var ok = UID_RE.test(value);
    uidStatus.textContent = ok ? "UID valid" : "UID invalid";
    uidChecked = true;
    try {
      var res = await api("/api/apps/finanzdesk/log", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          invoice_no: invoiceNo.value.trim(),
          uid: value,
          result: ok ? "UID valid" : "UID invalid",
          actor: actor,
          mode: mode
        })
      });
      if (!res.ok) appStatus.textContent = "UID check log failed";
      else appStatus.textContent = ok ? "UID valid" : "UID invalid";
    } catch (err) {
      appStatus.textContent = "UID check log failed";
      await reportClient("ERROR", "uid.log", String(err), { data: { uid: value } });
    }
  });

  async function commit(action) {
    document.body.dataset.busy = "1";
    try {
      var payload = {
        invoice_no: invoiceNo.value.trim(),
        supplier: supplier.value,
        amount: amount.value,
        category: category.value,
        pay_to: payTo.value,
        action: action,
        uid_checked: uidChecked
      };
      var url = "/api/apps/finanzdesk/commit?actor=" + encodeURIComponent(actor) + "&mode=" + encodeURIComponent(mode);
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

  document.getElementById("book").addEventListener("click", function () { commit("booked"); });
  document.getElementById("send-approval").addEventListener("click", function () { commit("pending_approval"); });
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
