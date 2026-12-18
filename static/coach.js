(function () {
  "use strict";

  var reporting = false;
  var tiles = {};
  var liveOpen = true;
  var conversation = {};
  var learnWait = false;
  var examPassNoted = false;
  var actionNames = {
    approved: "Approve refill",
    appointment: "Book appointment",
    to_doctor: "Send to doctor",
    rejected: "Reject"
  };
  var sourceLabel = {
    voice: "from your words",
    observed: "from what I saw",
    answer: "from your answer",
    feedback: "from your explanation",
    judge: "from the judge"
  };

  function rememberButtons(domain) {
    var buttons = domain && domain.terminal_buttons;
    if (!buttons) return;
    var next = {};
    Object.keys(buttons).forEach(function (name) {
      if (buttons[name]) next[buttons[name]] = name;
    });
    actionNames = next;
  }

  function healthClass(key, value) {
    var perceptUp = key === "percept" && (value === "ready" || value === "configured");
    if (okHealth(value) || perceptUp) return " ok";
    if (value === "untested" || value === "missing" || value === "closed" || value == null || value === "") return " untested";
    return "";
  }

  function setThinking(on) {
    document.getElementById("thinking").hidden = !on;
    var stop = document.querySelector("[data-tool='stop_and_learn']");
    if (stop) stop.disabled = !!on;
  }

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
    var trust = state.trust || {};
    var code = levelCode(trust.level);
    document.querySelectorAll("#levels [data-level]").forEach(function (node) {
      var own = node.getAttribute("data-level");
      node.classList.toggle("on", own === code);
      node.classList.toggle("reached", own < code);
    });
    var streak = trust.streak || 0;
    var need = trust.meister_after || 5;
    var marks = "";
    for (var i = 0; i < need; i++) marks += i < streak ? "●" : "○";
    var meister = trust.level === "Meister";
    document.getElementById("segments").textContent = trust.level === "Geselle" ? marks : "";
    document.getElementById("streak-text").textContent = meister ? "Meister: works without asking within its limit."
      : trust.level === "Geselle" ? Math.min(streak, need) + " of " + need + " approvals in a row toward Meister"
      : "Pass the full exam to become Geselle.";
    var limit = trust.limit_eur;
    document.getElementById("limit").textContent = limit ? "limit €" + limit : "";
    var exam = state.exam || {};
    if (exam.total) document.getElementById("exam-score").textContent = (exam.passed || 0) + "/" + exam.total;
    conversation = state.conversation || {};
    renderNext(state);
    var lesson = state.lesson || {};
    setThinking(learnWait || (conversation.mode === "lesson" && lesson.active === false));
    var answering = conversation.mode === "answering";
    document.getElementById("answer-form").hidden = !answering;
    if (answering) document.getElementById("questions").hidden = false;
    renderWork(state);
  }

  // One plain sentence on what to do now, and the step it belongs to.
  function renderNext(state) {
    var conv = state.conversation || {};
    var mode = conv.mode || "idle";
    var level = (state.trust || {}).level || "Lehrling";
    var rules = (state.skill || {}).rules || 0;
    var exam = state.exam || {};
    var step = "lesson";
    var text = "Start a lesson, then work a few requests in PraxisDesk and say why.";
    if (mode === "lesson") {
      text = "Lesson running: work a request in PraxisDesk and say why. Then press Stop and learn.";
    } else if (mode === "answering") {
      step = "learned"; text = "Lehrling has a question about your lesson. Answer it in step 2.";
    } else if (mode === "teaching") {
      step = exam.failed && exam.failed.length ? "exam" : "work";
      text = "Lehrling got a case wrong or has not seen it before. Explain what to do.";
    } else if (mode === "confirming_rule") {
      step = "rule"; text = "Check which decisions your rule changes, then accept or reject it.";
    } else if (mode === "deciding" || state.pending) {
      step = "work"; text = "Lehrling is waiting for your approval before it clicks.";
    } else if (exam.running) {
      step = "exam"; text = "Exam running in the sandbox.";
    } else if (level === "Lehrling" && rules > 0) {
      step = "exam"; text = "Lehrling knows " + rules + (rules === 1 ? " rule" : " rules") + ". Start the exam.";
    } else if (level !== "Lehrling") {
      step = "work"; text = "Hand Lehrling a real request, or add a practice rule first.";
    }
    var box = document.getElementById("next-step");
    box.innerHTML = "<b>Next</b> ";
    box.appendChild(document.createTextNode(text));
    document.querySelectorAll("[data-step]").forEach(function (node) {
      node.classList.toggle("current", node.getAttribute("data-step") === step);
    });
  }

  var HEALTH_NAMES = {
    grok_text: "Grok", grok_voice: "Grok voice", stt: "Speech in", tts: "Speech out",
    executor_window: "Agent window", db: "Database", percept: "Percept"
  };

  function okHealth(value) {
    return value === "ok" || value === "open";
  }

  function renderHealth(health) {
    var box = document.getElementById("health");
    box.innerHTML = "";
    var down = 0;
    ["grok_text", "grok_voice", "stt", "tts", "executor_window", "db", "percept"].forEach(function (key) {
      var dot = document.createElement("span");
      var value = health[key];
      dot.className = "dot" + healthClass(key, value);
      dot.title = key + ": " + health[key];
      dot.textContent = HEALTH_NAMES[key] || key;
      if (!/\bok\b|untested/.test(dot.className)) down += 1;
      box.appendChild(dot);
    });
    var summary = document.querySelector("details.menu summary");
    if (summary) {
      summary.textContent = down ? "Menu · " + down + " down" : "Menu";
      summary.classList.toggle("warn", down > 0);
    }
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
      card.innerHTML = "<strong></strong><small></small>";
      card.querySelector("strong").textContent = rule.description || rule.id;
      card.querySelector("small").textContent = sourceLabel[rule.source] || "";
      box.appendChild(card);
    });
    var defaults = skill && Array.isArray(skill.default_actions) ? skill.default_actions : [];
    var otherwise = defaults.map(function (step) { return step && step.name ? step.name : ""; }).filter(Boolean);
    if (otherwise.length) {
      var fallback = document.createElement("p");
      fallback.className = "otherwise";
      fallback.textContent = "Otherwise: " + otherwise.join(", ");
      box.appendChild(fallback);
    }
    var questions = skill && Array.isArray(skill.questions) ? skill.questions : [];
    var asks = document.getElementById("questions");
    var list = document.getElementById("question-list");
    list.innerHTML = "";
    asks.hidden = questions.length === 0 && document.getElementById("answer-form").hidden;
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
    tile.className = "tile " + (passed ? "pass" : "fail") + (rechecked ? " rechecked" : "");
    tile.textContent = id;
    tile.title = rechecked ? id + ": re-checked against the new rules, not run live again" : id;
  }

  function renderExam(exam) {
    ensureTiles();
    if (!exam || !exam.total) {
      examPassNoted = false;
      showExamTeach();
      return;
    }
    var score = (exam.passed || 0) + "/" + (exam.total || 12);
    var detail = "";
    if (exam.kind === "recheck" || exam.rechecked) {
      detail = (exam.live_runs || 0) + " run live, " + (exam.rechecked || 0) + " re-checked";
    }
    document.getElementById("exam-score").textContent = score;
    var detailNode = document.getElementById("exam-detail");
    if (detailNode) detailNode.textContent = detail;
    (exam.cases || []).forEach(function (item) {
      paintTile(item.id, !!item.pass, !!item.rechecked);
    });
    var failed = (exam.cases || []).filter(function (item) { return item.pass === false; })[0];
    var box = document.getElementById("exam-fail");
    if (!failed) {
      box.hidden = true;
      showExamTeach();
      noteFullPass(exam);
      return;
    }
    box.hidden = false;
    var fields = failed.snapshot && failed.snapshot.fields ? failed.snapshot.fields : {};
    var did = failed.actual_button || (failed.did || []).map(function (step) { return step.name; }).join(", ");
    var expected = failed.expected_button || "";
    box.innerHTML = "<h3></h3><table class='fail-fields'></table><p class='did'></p><p class='exp'></p><p class='why'></p>";
    box.querySelector("h3").textContent = failed.id + " failed";
    var table = box.querySelector("table");
    Object.keys(fields).forEach(function (label) {
      var row = document.createElement("tr");
      var name = document.createElement("th");
      var value = document.createElement("td");
      name.textContent = label;
      value.textContent = fields[label] == null ? "" : String(fields[label]);
      row.appendChild(name);
      row.appendChild(value);
      table.appendChild(row);
    });
    box.querySelector(".did").textContent = "I did: " + did;
    box.querySelector(".exp").textContent = "Master expected: " + expected;
    box.querySelector(".why").textContent = "Why: " + ((failed.explanation || []).join(" "));
    showExamTeach();
    noteFullPass(exam);
  }

  function noteFullPass(exam) {
    var full = !!(exam && exam.total && exam.passed === exam.total);
    if (!full) {
      examPassNoted = false;
      return;
    }
    if (examPassNoted) return;
    examPassNoted = true;
    var score = document.getElementById("exam-score");
    if (score && score.scrollIntoView) score.scrollIntoView({ block: "center" });
  }

  function showExamTeach() {
    var box = document.getElementById("exam-teach");
    var fail = document.getElementById("exam-fail");
    var show = conversation.mode === "teaching" && conversation.question && fail && !fail.hidden;
    box.hidden = !show;
    if (show) document.getElementById("exam-teach-question").textContent = conversation.question;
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
    var text = ev.text || "";
    if (text === "Page is ready") return;
    var feed = document.getElementById("live-feed");
    var li = document.createElement("li");
    var kind = ev.kind || "";
    li.className = "kind-" + kind;
    if (kind === "result" && actionNames[text]) text = "Done: " + actionNames[text] + ".";
    if (kind === "result") li.className = /fail|✗|error/i.test(text) ? "kind-result-bad" : "kind-result-ok";
    li.textContent = text || kind;
    feed.appendChild(li);
    feed.scrollTop = feed.scrollHeight;
    if (kind === "exam" && ev.case) paintTile(ev.case, ev.pass !== false && !/✗/.test(ev.text || ""), !!ev.rechecked);
    if (kind === "exam" && ev.passed !== undefined && ev.total) {
      document.getElementById("exam-score").textContent = ev.passed + "/" + ev.total;
      // full pass: drop the red "C9 failed" card now, not at the next 2 s refresh
      if (ev.passed === ev.total) {
        document.getElementById("exam-fail").hidden = true;
        document.getElementById("exam-teach").hidden = true;
      }
    }
  }

  function renderWork(state) {
    var level = state.trust && state.trust.level;
    document.getElementById("lock-note").hidden = level !== "Lehrling";
    var proposal = state.proposal;
    var box = document.getElementById("proposal");
    var list = document.getElementById("proposal-changes");
    list.innerHTML = "";
    if (proposal && (proposal.changes || proposal.live_changes)) {
      box.hidden = false;
      var desc = (proposal.rule && proposal.rule.description) || proposal.text || "";
      document.getElementById("proposal-rule").textContent = desc;
      (proposal.changes || []).forEach(function (change) {
        var li = document.createElement("li");
        var fromBtn = change.from_button || change.from || "";
        var toBtn = change.to_button || change.to || "";
        li.textContent = change.case + " " + fromBtn + " → " + toBtn;
        list.appendChild(li);
      });
      (proposal.live_changes || []).forEach(function (change) {
        var li = document.createElement("li");
        var toBtn = change.to_button || change.to || "";
        li.textContent = "Live: " + change.ticket + " → " + toBtn;
        list.appendChild(li);
      });
    } else {
      box.hidden = true;
    }
    var pending = state.pending;
    var decision = document.getElementById("decision");
    if (pending) {
      decision.hidden = false;
      var because = pending.because_text || (pending.because || []).join(", ");
      document.getElementById("decision-text").textContent = "I will " + pending.action + (because ? ", because " + because : "") + ". Should I go ahead?";
    } else {
      decision.hidden = true;
    }
    var conv = state.conversation || {};
    var unknown = document.getElementById("unknown");
    if (conv.mode === "teaching" && conv.question) {
      unknown.hidden = false;
      document.getElementById("unknown-text").textContent = conv.question;
    } else {
      unknown.hidden = true;
    }
  }

  var liveTicketKey = "";

  function liveRows(records, ticketField, customStart) {
    var open = (records || []).filter(function (row) {
      var no = Number(row[ticketField]);
      return no && no < customStart;
    });
    if (!open.length) return [];
    var highest = 0;
    open.forEach(function (row) {
      var band = Math.floor(Number(row[ticketField]) / 1000);
      if (band > highest) highest = band;
    });
    var group = open.filter(function (row) {
      return Math.floor(Number(row[ticketField]) / 1000) === highest;
    });
    if (group.length > 4) return [];
    return group;
  }

  async function renderLiveTickets() {
    var box = document.getElementById("live-tickets");
    try {
      var domainRes = await api("/api/domain");
      if (!domainRes.ok) return;
      var domain = await domainRes.json();
      rememberButtons(domain);
      var listUrl = (domain.records_api || "/api/praxisdesk/requests") + "?mode=live";
      var listRes = await api(listUrl);
      if (!listRes.ok) return;
      var payload = await listRes.json();
      var rows = liveRows(payload.invoices || [], domain.ticket_field || "Request no", Number(domain.custom_ticket_start) || 9001);
      var key = rows.map(function (row) { return String(row[domain.ticket_field || "Request no"]); }).join(",");
      if (key === liveTicketKey && box.childElementCount) return;
      liveTicketKey = key;
      box.innerHTML = "";
      rows.forEach(function (row) {
        var no = String(row[domain.ticket_field || "Request no"]);
        var who = row.Patient || row.Vendor || "";
        var what = row.Medication || "";
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = [no, who, what].filter(Boolean).join(" · ");
        btn.addEventListener("click", function () { callTool("run_ticket", { ticket: no }); });
        box.appendChild(btn);
      });
    } catch (err) {
      await reportClient("ERROR", "coach.live", String(err), { data: {} });
    }
  }

  async function renderJournal() {
    try {
      var res = await api("/api/log?mode=live");
      if (!res.ok) return;
      var payload = await res.json();
      var rows = payload.log || [];
      var list = document.getElementById("journal");
      list.innerHTML = "";
      rows.forEach(function (entry) {
        var li = document.createElement("li");
        if (entry.undone) li.className = "undone";
        var detail = entry.detail || {};
        var action = actionNames[entry.action] || entry.action || "";
        li.textContent = (detail.request_no || detail.invoice_no || "") + " · " + action + " · " + (entry.actor || "");
        if (!entry.undone) {
          var undo = document.createElement("button");
          undo.type = "button";
          undo.textContent = "Undo";
          undo.addEventListener("click", async function () {
            try {
              var undone = await api("/api/log/" + encodeURIComponent(entry.id) + "/undo", { method: "POST" });
              if (undone.ok) await refresh();
            } catch (err) {
              await reportClient("ERROR", "coach.undo", String(err), { data: { id: entry.id } });
            }
          });
          li.appendChild(undo);
        }
        list.appendChild(li);
      });
    } catch (err) {
      await reportClient("ERROR", "coach.journal", String(err), { data: {} });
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
    await renderLiveTickets();
    await renderJournal();
    revealAsks();
  }

  // When Lehrling starts waiting for the human (approve, unknown case, lesson question,
  // failed exam case), bring that box on screen once. The stage never has to scroll for it.
  var shownAsks = {};
  function revealAsks() {
    ["decision", "unknown", "answer-form", "exam-teach"].forEach(function (id) {
      var node = document.getElementById(id);
      if (!node) return;
      var visible = !node.hidden;
      if (visible && !shownAsks[id]) {
        var rect = node.getBoundingClientRect();
        if (rect.top < 0 || rect.bottom > window.innerHeight) {
          var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
          node.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
        }
      }
      shownAsks[id] = visible;
    });
  }

  async function callTool(name, body) {
    var learning = name === "stop_and_learn";
    if (learning) {
      learnWait = true;
      setThinking(true);
    }
    try {
      var res = await api("/api/tools/" + encodeURIComponent(name), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {})
      });
      if (res.ok) await refresh();
    } catch (err) {
      await reportClient("ERROR", "coach.tool", String(err), { data: { name: name } });
    } finally {
      if (learning) {
        learnWait = false;
        setThinking(false);
      }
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

  document.getElementById("send-rule").addEventListener("click", function () {
    callTool("add_rule", { text: document.getElementById("rule-text").value });
  });
  document.getElementById("accept-rule").addEventListener("click", function () {
    callTool("confirm_rule", { approve: true });
  });
  document.getElementById("reject-rule").addEventListener("click", function () {
    callTool("confirm_rule", { approve: false });
  });
  document.getElementById("approve-decision").addEventListener("click", function () {
    callTool("decide", { approve: true });
  });
  document.getElementById("reject-decision").addEventListener("click", function () {
    callTool("decide", { approve: false });
  });
  document.getElementById("teach-send").addEventListener("click", function () {
    callTool("teach", { text: document.getElementById("teach-text").value });
  });
  document.getElementById("exam-teach-send").addEventListener("click", function () {
    var text = document.getElementById("exam-teach-text").value.trim();
    if (!text) return;
    callTool("teach", { text: text });
  });
  document.getElementById("answer-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var text = document.getElementById("answer-text").value.trim();
    if (!text) return;
    callTool("answer_question", { text: text });
  });
  document.getElementById("own-case").addEventListener("submit", async function (ev) {
    ev.preventDefault();
    var form = ev.target;
    var body = { base: form.base.value.trim() };
    ["Age", "Days since last visit", "Other medications", "Dose", "Requested by"].forEach(function (name) {
      if (form[name] && form[name].value) body[name] = form[name].value;
    });
    try {
      var res = await api("/api/praxisdesk/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      if (!res.ok) return;
      var created = await res.json();
      await callTool("run_ticket", { ticket: created.ticket });
    } catch (err) {
      await reportClient("ERROR", "coach.own", String(err), { data: {} });
    }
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
