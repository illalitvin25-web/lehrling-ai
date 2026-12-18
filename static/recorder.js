(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var actor = params.get("actor") || "human";
  var lessonActive = false;
  var lastFill = { label: "", value: "" };
  var eventQueue = Promise.resolve();
  var phrases = [];
  var lastPollError = "";
  var widget = null;

  function reportClient(level, event, msg, extra) {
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
      var bar = document.getElementById("app-status");
      if (bar) bar.textContent = "Client log failed: " + String(err);
    });
  }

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

  function inWidget(node) {
    return !!(node && node.closest && node.closest("[data-lehrling-widget]"));
  }

  function visible(el) {
    if (!el || el.hidden) return false;
    var style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden") return false;
    return el.getClientRects().length > 0;
  }

  function labelText(label) {
    return (label.textContent || "").replace(/\s+/g, " ").trim();
  }

  window.__lehrlingSnapshot = function () {
    var fields = {};
    var labels = document.querySelectorAll("label[for]");
    for (var i = 0; i < labels.length; i++) {
      var label = labels[i];
      if (inWidget(label)) continue;
      var control = document.getElementById(label.htmlFor);
      if (!control) continue;
      fields[labelText(label)] = control.value == null ? "" : String(control.value);
    }
    var status = [];
    var nodes = document.querySelectorAll('[role="status"]');
    for (var j = 0; j < nodes.length; j++) {
      var node = nodes[j];
      if (inWidget(node) || !visible(node)) continue;
      var text = (node.textContent || "").replace(/\s+/g, " ").trim();
      if (text) status.push(text);
    }
    return { fields: fields, status: status };
  };

  function recordingNow() {
    return lessonActive && actor !== "agent";
  }

  function waitUntilIdle() {
    return new Promise(function (resolve) {
      var started = Date.now();
      function tick() {
        if (document.body.dataset.busy !== "1" || Date.now() - started > 8000) {
          resolve();
          return;
        }
        window.setTimeout(tick, 20);
      }
      tick();
    });
  }

  function enqueue(task) {
    eventQueue = eventQueue.then(task).catch(function (err) {
      return reportClient("ERROR", "lesson.queue", String(err), { data: {} });
    });
    return eventQueue;
  }

  async function postEvent(payload) {
    try {
      var res = await api("/api/lesson/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        var bar = document.getElementById("app-status");
        if (bar) bar.textContent = "Lesson event failed";
      }
    } catch (err) {
      await reportClient("ERROR", "lesson.event", String(err), { data: { op: payload.op } });
    }
  }

  function labelForControl(control) {
    if (!control || !control.id || inWidget(control)) return "";
    var label = document.querySelector('label[for="' + control.id + '"]');
    return label ? labelText(label) : "";
  }

  document.addEventListener("change", function (ev) {
    if (!recordingNow()) return;
    var control = ev.target;
    if (!control || (control.tagName !== "INPUT" && control.tagName !== "SELECT")) return;
    var label = labelForControl(control);
    if (!label) return;
    var value = control.value == null ? "" : String(control.value);
    enqueue(async function () {
      if (label === "Invoice no" || label === "Request no" || document.body.dataset.busy === "1") await waitUntilIdle();
      if (!recordingNow()) return;
      if (lastFill.label === label && lastFill.value === value) return;
      lastFill = { label: label, value: value };
      await postEvent({
        t: Date.now(),
        op: "fill",
        label: label,
        value: value,
        snapshot: window.__lehrlingSnapshot()
      });
    });
  });

  document.addEventListener("click", function (ev) {
    if (!recordingNow()) return;
    var button = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!button || inWidget(button)) return;
    var name = (button.textContent || "").replace(/\s+/g, " ").trim();
    if (!name) return;
    var snapshot = window.__lehrlingSnapshot();
    var event = {
      t: Date.now(),
      op: "click",
      name: name,
      snapshot: snapshot
    };
    enqueue(function () {
      if (name === "Book" || name === "Send to approval" || name === "Reject" || name === "Approve refill" || name === "Book appointment" || name === "Send to doctor") {
        lastFill = { label: "", value: "" };
      }
      return postEvent(event);
    });
  }, true);

  function lessonIsActive(payload) {
    if (payload === true) return true;
    if (!payload || typeof payload !== "object") return false;
    if (payload.active === true) return true;
    if (payload.lesson && payload.lesson.active === true) return true;
    return false;
  }

  async function pollLesson() {
    var res;
    try {
      res = await fetch("/api/lesson/status");
    } catch (err) {
      var msg = String(err);
      if (msg !== lastPollError) {
        lastPollError = msg;
        await reportClient("ERROR", "lesson.status", msg, { data: { url: "/api/lesson/status" } });
      }
      setLessonActive(false);
      return;
    }
    if (!res.ok) {
      var requestId = res.headers.get("X-Request-ID");
      var key = "status " + res.status + " " + (requestId || "");
      if (key !== lastPollError) {
        lastPollError = key;
        await reportClient("ERROR", "fetch.http", res.status + " /api/lesson/status", {
          request_id: requestId,
          data: { url: "/api/lesson/status", status: res.status }
        });
      }
      setLessonActive(false);
      return;
    }
    try {
      var payload = await res.json();
      lastPollError = "";
      setLessonActive(lessonIsActive(payload));
    } catch (err) {
      await reportClient("ERROR", "lesson.status.parse", String(err), {
        request_id: res.headers.get("X-Request-ID"),
        data: {}
      });
      setLessonActive(false);
    }
  }

  function setLessonActive(active) {
    lessonActive = !!active;
    if (!widget) return;
    widget.hidden = !(lessonActive && actor !== "agent");
    var rec = widget.querySelector("[data-rec]");
    if (rec) rec.textContent = lessonActive ? "REC" : "";
  }

  function renderChips() {
    var box = widget.querySelector("[data-chips]");
    box.innerHTML = "";
    phrases.forEach(function (phrase) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip";
      btn.textContent = phrase.text;
      btn.addEventListener("click", function () {
        if (!recordingNow()) return;
        postEvent({
          t: Date.now(),
          op: "say",
          text: phrase.text,
          source: "chip"
        });
      });
      box.appendChild(btn);
    });
  }

  async function loadPhrases() {
    try {
      var phrasesUrl = "/golden/erp_phrases.json";
      try {
        var domainRes = await api("/api/domain");
        if (domainRes.ok) {
          var domain = await domainRes.json();
          if (domain && domain.phrases) phrasesUrl = "/" + String(domain.phrases).replace(/^\/+/, "");
        }
      } catch (domainErr) {
        await reportClient("ERROR", "domain.load", String(domainErr), { data: {} });
      }
      var res = await api(phrasesUrl);
      if (!res.ok) return;
      var data = await res.json();
      phrases = Array.isArray(data.lesson) ? data.lesson : [];
      renderChips();
    } catch (err) {
      await reportClient("ERROR", "phrases.load", String(err), { data: {} });
    }
  }

  function buildWidget() {
    widget = document.createElement("section");
    widget.className = "lehrling-widget";
    widget.setAttribute("data-lehrling-widget", "1");
    widget.hidden = true;
    widget.innerHTML =
      '<table class="block" role="presentation">' +
        "<caption>Lehrling is watching</caption>" +
        "<tr><td><span data-rec class=\"rec\">REC</span> <span data-voice=\"hint\">Hold SPACE and explain why</span></td></tr>" +
        "<tr><td data-chips></td></tr>" +
        "<tr><td class=\"widget-actions\">" +
          '<button type="button" id="lehrling-mic" data-voice="mic" data-mic>Microphone</button> ' +
          '<button type="button" data-stop>Stop &amp; Learn</button>' +
        "</td></tr>" +
      "</table>";
    document.body.appendChild(widget);

    widget.querySelector("[data-stop]").addEventListener("click", function () {
      (async function () {
        try {
          var res = await api("/api/tools/stop_and_learn", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}"
          });
          var bar = document.getElementById("app-status");
          if (!res.ok) {
            if (bar) bar.textContent = "Stop & Learn failed";
            return;
          }
          if (bar) bar.textContent = "Lesson stopped";
          setLessonActive(false);
        } catch (err) {
          await reportClient("ERROR", "lesson.stop", String(err), { data: {} });
        }
      })();
    });
  }

  buildWidget();
  loadPhrases();
  pollLesson();
  window.setInterval(pollLesson, 1000);
})();
