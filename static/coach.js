(function () {
  "use strict";

  var reporting = false;
  var tiles = {};
  var liveOpen = true;

  function reportClient(level, event, msg, extra) {
    if (reporting) return Promise.resolve();
    reporting = true;
    return fetch("/api/logs/client", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        level: level,
        component: "client",
        event: event,
        msg: String(msg).slice(0, 2000),
        request_id: extra && extra.request_id ? extra.request_id : null,
        data: extra && extra.data ? extra.data : {}
      })
    }).catch(function (err) {
      var status = document.querySelector("[data-voice='status']");
      if (status) status.textContent = "Client log failed: " + String(err);
    }).then(function () { reporting = false; });
  }

  window.onerror = function (message, source, lineno, colno, error) {
    reportClient("ERROR", "window.onerror", message, {
      data: { source: source, lineno: lineno, colno: colno, stack: error && error.stack ? String(error.stack) : "" }
    });
  };
  window.addEventListener("unhandledrejection", function (ev) {
    var reason = ev.reason;
    reportClient("ERROR", "unhandledrejection", reason && reason.message ? reason.message : String(reason), {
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
      try { snippet = (await res.clone().text()).slice(0, 500); } catch (readErr) {
        await reportClient("ERROR", "fetch.read", String(readErr), { request_id: requestId, data: { url: url } });
      }
      await reportClient("ERROR", "fetch.http", res.status + " " + url, {
        request_id: requestId,
        data: { url: url, status: res.status, body: snippet }
      });
    }
    return res;
  }

  function levelCode(name) {
    if (name === "Geselle") return "L2";
    if (name === "Meister") return "L3";
    return "L1";
  }

  function renderState(state) {
    var role = state.domain && state.domain.agent_role ? state.domain.agent_role : "";
    document.getElementById("role-card").textContent = role;
    document.getElementById("domain-name").textContent = state.domain ? state.domain.name : "";
    var trust = state.trust || {};
    var code = levelCode(trust.level);
    document.querySelectorAll("#levels [data-level]").forEach(function (node) {
      node.classList.toggle("on", node.getAttribute("data-level") === code);
    });
    var streak = trust.streak || 0;
    var need = trust.meister_after || 5;
    var marks = "";
    for (var i = 0; i < need; i++) marks += i < streak ? "●" : "○";
    document.getElementById("segments").textContent = marks;
    var limit = trust.limit_eur;
    document.getElementById("limit").textContent = limit ? "Limit " + limit : "No money limit";
    var exam = state.exam || {};
    if (exam.total) document.getElementById("exam-score").textContent = (exam.passed || 0) + "/" + exam.total;
  }

  function okHealth(value) {
    return value === "ok" || value === "open";
  }

  function renderHealth(health) {
    var box = document.getElementById("health");
    box.innerHTML = "";
    ["grok_text", "grok_voice", "stt", "tts", "executor_window", "db"].forEach(function (key) {
      var dot = document.createElement("span");
      dot.className = "dot" + (okHealth(health[key]) ? " ok" : "");
      dot.title = key + ": " + health[key];
      box.appendChild(dot);
    });
  }

  function renderSkill(skill) {
    var box = document.getElementById("rules");
    box.innerHTML = "";
    var rules = skill && Array.isArray(skill.rules) ? skill.rules : [];
    if (!rules.length) {
      box.textContent = "No rules yet.";
    }
    rules.forEach(function (rule) {
      var card = document.createElement("article");
      card.className = "rule";
      card.innerHTML = "<strong></strong><small></small><span></span>";
      card.querySelector("strong").textContent = rule.description || rule.id;
      card.querySelector("small").textContent = rule.condition || "";
      card.querySelector("span").textContent = rule.source || "";
      box.appendChild(card);
    });
    var questions = skill && Array.isArray(skill.questions) ? skill.questions : [];
    var asks = document.getElementById("questions");
    var list = document.getElementById("question-list");
    list.innerHTML = "";
    asks.hidden = questions.length === 0;
    questions.forEach(function (q) {
      var li = document.createElement("li");
      li.textContent = q;
      list.appendChild(li);
    });
  }

  function ensureTiles() {
    var box = document.getElementById("exam-tiles");
    if (box.childElementCount) return;
    for (var i = 1; i <= 12; i++) {
      var id = "C" + i;
      var tile = document.createElement("div");
      tile.className = "tile";
      tile.id = "tile-" + id;
      tile.textContent = id;
      box.appendChild(tile);
      tiles[id] = tile;
    }
  }

  function paintTile(id, passed, rechecked) {
    ensureTiles();
    var tile = tiles[id] || document.getElementById("tile-" + id);
    if (!tile) return;
    tile.className = "tile " + (passed ? "pass" : "fail");
    tile.textContent = id + (rechecked ? " · re-checked" : "");
  }

  function renderExam(exam) {
    ensureTiles();
    if (!exam || !exam.total) return;
    document.getElementById("exam-score").textContent = (exam.passed || 0) + "/" + exam.total;
    (exam.cases || []).forEach(function (item) {
      paintTile(item.id, !!item.pass, !!item.rechecked);
    });
    var failed = (exam.cases || []).filter(function (item) { return item.pass === false; })[0];
    var box = document.getElementById("exam-fail");
    if (!failed) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    var snap = failed.snapshot && failed.snapshot.fields ? JSON.stringify(failed.snapshot.fields) : "";
    var did = (failed.did || []).map(function (step) { return step.name; }).join(", ");
    box.innerHTML = "<h3></h3><p class='in'></p><p class='did'></p><p class='exp'></p><p class='why'></p>";
    box.querySelector("h3").textContent = failed.id + " failed";
    box.querySelector(".in").textContent = "Input: " + snap;
    box.querySelector(".did").textContent = "I did: " + did;
    box.querySelector(".exp").textContent = "Master expected: " + JSON.stringify(failed.expected || {});
    box.querySelector(".why").textContent = "Why: " + ((failed.explanation || []).join(" "));
  }

  function renderLesson(trace) {
    var feed = document.getElementById("lesson-feed");
    feed.innerHTML = "";
    var events = trace && Array.isArray(trace.events) ? trace.events : [];
    events.forEach(function (ev) {
      var li = document.createElement("li");
      if (ev.op === "say") {
        li.className = "say";
        li.textContent = "🗣 " + ev.text;
      } else if (ev.op === "click") {
        li.textContent = "🖱 " + ev.name;
      } else {
        li.textContent = "⌨ " + (ev.label || "") + " = " + (ev.value || "");
      }
      feed.appendChild(li);
    });
  }

  function addLive(ev) {
    var feed = document.getElementById("live-feed");
    var li = document.createElement("li");
    var kind = ev.kind || "";
    li.className = "kind-" + kind;
    if (kind === "result") li.className = /fail|✗|error/i.test(ev.text || "") ? "kind-result-bad" : "kind-result-ok";
    li.textContent = (ev.text || kind);
    feed.appendChild(li);
    feed.scrollTop = feed.scrollHeight;
    if (kind === "exam" && ev.case) paintTile(ev.case, ev.pass !== false && !/✗/.test(ev.text || ""), !!ev.rechecked);
    if (kind === "exam" && ev.passed !== undefined && ev.total) {
      document.getElementById("exam-score").textContent = ev.passed + "/" + ev.total;
    }
  }

  async function refresh() {
    try {
      var stateRes = await api("/api/state");
      if (stateRes.ok) renderState(await stateRes.json());
    } catch (err) {
      await reportClient("ERROR", "coach.state", String(err), { data: {} });
    }
    try {
      var skillRes = await api("/api/skill");
      if (skillRes.ok) renderSkill(await skillRes.json());
    } catch (err) {
      await reportClient("ERROR", "coach.skill", String(err), { data: {} });
    }
    try {
      var examRes = await api("/api/exam/last");
      if (examRes.ok) renderExam(await examRes.json());
    } catch (err) {
      await reportClient("ERROR", "coach.exam", String(err), { data: {} });
    }
    try {
      var traceRes = await api("/api/trace");
      if (traceRes.ok) renderLesson(await traceRes.json());
    } catch (err) {
      await reportClient("ERROR", "coach.trace", String(err), { data: {} });
    }
    try {
      var healthRes = await api("/api/health");
      if (healthRes.ok) renderHealth(await healthRes.json());
    } catch (err) {
      await reportClient("ERROR", "coach.health", String(err), { data: {} });
    }
    var fallback = document.documentElement.dataset.voiceFallback === "1";
    document.getElementById("fallback-mark").hidden = !fallback;
  }

  async function callTool(name, body) {
    try {
      var res = await api("/api/tools/" + encodeURIComponent(name), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {})
      });
      if (res.ok) await refresh();
    } catch (err) {
      await reportClient("ERROR", "coach.tool", String(err), { data: { name: name } });
    }
  }

  document.querySelectorAll("[data-tool]").forEach(function (button) {
    button.addEventListener("click", function () { callTool(button.getAttribute("data-tool"), {}); });
  });
  document.querySelector("[data-tool-reset='demo']").addEventListener("click", async function () {
    try {
      var res = await api("/api/reset", { method: "POST" });
      if (res.ok) await refresh();
    } catch (err) {
      await reportClient("ERROR", "coach.reset", String(err), { data: {} });
    }
  });
  document.querySelector("[data-tool-reset='cache']").addEventListener("click", async function () {
    try {
      await api("/api/reset/cache", { method: "POST" });
    } catch (err) {
      await reportClient("ERROR", "coach.reset.cache", String(err), { data: {} });
    }
  });

  function setLogs(open) {
    document.getElementById("logs-panel").hidden = !open;
    document.getElementById("live-panel").hidden = open;
    if (open && window.innerWidth <= 760) {
      liveOpen = false;
      document.getElementById("live-panel").classList.add("collapsed");
    }
    if (open) loadLogs();
  }
  document.getElementById("open-logs").addEventListener("click", function () { setLogs(true); });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "l" && ev.key !== "L") return;
    var tag = document.activeElement && document.activeElement.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    setLogs(document.getElementById("logs-panel").hidden);
  });

  async function loadLogs() {
    var component = document.getElementById("log-component").value.trim();
    var level = document.getElementById("log-level").value;
    var url = "/api/logs?limit=200";
    if (component) url += "&component=" + encodeURIComponent(component);
    if (level) url += "&level=" + encodeURIComponent(level);
    try {
      var res = await api(url);
      if (!res.ok) return;
      var payload = await res.json();
      var rows = Array.isArray(payload) ? payload : (payload.lines || payload.logs || []);
      var list = document.getElementById("log-lines");
      list.innerHTML = "";
      rows.forEach(function (row) {
        var li = document.createElement("li");
        if (row.level === "ERROR") li.className = "log-error";
        li.textContent = (row.ts || "") + " " + (row.level || "") + " " + (row.component || "") + " " + (row.msg || "");
        li.addEventListener("click", function () {
          var pre = li.querySelector(".log-data");
          if (pre) { pre.remove(); return; }
          pre = document.createElement("pre");
          pre.className = "log-data";
          pre.textContent = JSON.stringify(row.data || {}, null, 2);
          li.appendChild(pre);
        });
        list.appendChild(li);
      });
    } catch (err) {
      await reportClient("ERROR", "coach.logs", String(err), { data: {} });
    }
  }
  document.getElementById("log-component").addEventListener("change", loadLogs);
  document.getElementById("log-level").addEventListener("change", loadLogs);

  document.getElementById("live-toggle").addEventListener("click", function () {
    if (window.innerWidth > 760) return;
    liveOpen = !liveOpen;
    document.getElementById("live-panel").classList.toggle("collapsed", !liveOpen);
  });

  if (window.innerWidth <= 760) {
    liveOpen = false;
    document.getElementById("live-panel").classList.add("collapsed");
  }
  ensureTiles();
  refresh();
  window.setInterval(refresh, 2000);
  window.setInterval(function () {
    if (!document.getElementById("logs-panel").hidden) loadLogs();
  }, 2000);

  try {
    var source = new EventSource("/api/stream");
    source.onmessage = function (msg) {
      try { addLive(JSON.parse(msg.data)); } catch (err) {
        reportClient("ERROR", "coach.stream.parse", String(err), { data: {} });
      }
    };
    var streamWarned = false;
    source.onerror = function () {
      if (streamWarned) return;
      streamWarned = true;
      reportClient("WARN", "coach.stream", "SSE connection error", { data: {} });
    };
  } catch (err) {
    reportClient("ERROR", "coach.stream.open", String(err), { data: {} });
  }
})();
