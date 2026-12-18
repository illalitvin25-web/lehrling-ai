// Stage hints: the exact texts the Grok cache knows, so a run can be filmed without typing.
// Coach: a "Use:" chip under each field fills it with the exact text; you still press the button.
// PraxisDesk: the lesson plan as plain text, in the master's tab only (never in the agent window,
// which opens with ?actor=agent and clicks buttons by name).
// Hide or show: press H outside a text field, or Menu → Hide hints. Texts come from /api/domain
// (stage_hints) and the domain's phrases file; nothing domain-specific lives here.
(function () {
  "use strict";
  if (new URLSearchParams(location.search).get("actor") === "agent") return;

  var KEY = "lehrling.hints";
  var PAGE = location.pathname.indexOf("/coach") === 0 ? "coach" : "desk";
  var data = null;

  function isOn() { return localStorage.getItem(KEY) !== "off"; }

  function apply() {
    document.documentElement.classList.toggle("lh-off", !isOn());
    var t = document.getElementById("lh-toggle");
    if (t) t.textContent = isOn() ? "Hide hints (H)" : "Show hints (H)";
  }

  function toggle() {
    localStorage.setItem(KEY, isOn() ? "off" : "on");
    apply();
  }

  var css = document.createElement("style");
  css.textContent =
    ".lh-off .lh{display:none!important}" +
    ".lh{font:13px/1.4 system-ui,-apple-system,sans-serif;color:#5b4300}" +
    "button.lh-fill{display:block;width:100%;margin:6px 0 4px;padding:6px 10px;text-align:left;" +
    "border:1px dashed #d4a017;border-radius:8px;background:#fff8e1;color:#5b4300;cursor:pointer;font-weight:400}" +
    "button.lh-fill:hover{background:#ffefb3}" +
    ".lh-note{margin:8px 0 0;padding:6px 10px;border-radius:8px;background:#fff8e1;border:1px dashed #d4a017}" +
    ".lh-plan{margin:10px auto;max-width:1100px;padding:10px 14px;border-radius:10px;background:#fff8e1;border:1px solid #d4a017}" +
    ".lh-plan ol{margin:4px 0 0 18px;padding:0}" +
    ".lh b{font-weight:600}";
  document.head.appendChild(css);

  function bold(text) {
    var b = document.createElement("b");
    b.textContent = text;
    return b;
  }

  function append(el, parts) {
    parts.forEach(function (p) {
      el.appendChild(typeof p === "string" ? document.createTextNode(p) : p);
    });
    return el;
  }

  function short(text, words) {
    var all = String(text || "").split(/\s+/);
    return all.length > words ? all.slice(0, words).join(" ") + " …" : all.join(" ");
  }

  function chipFor(ticket) {
    var hit = data.chips.filter(function (c) { return String(c.request_no) === String(ticket); })[0];
    return hit ? hit.text : "";
  }

  function ensureFill(id, text) {
    var input = document.getElementById(id);
    if (!input || !text) return;
    if (document.querySelector('.lh-fill[data-lh-for="' + id + '"]')) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "lh lh-fill";
    b.setAttribute("data-lh-for", id);
    append(b, ["Use: ", bold(text)]);
    b.addEventListener("click", function () {
      input.value = text;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
    });
    (input.closest("label") || input).insertAdjacentElement("afterend", b);
  }

  function ensureNote(id, anchor, parts) {
    if (!anchor || document.getElementById(id)) return;
    var p = document.createElement("p");
    p.id = id;
    p.className = "lh lh-note";
    append(p, parts);
    anchor.insertAdjacentElement("afterend", p);
  }

  function lessonParts() {
    var parts = ["In PraxisDesk: "];
    data.lesson.forEach(function (step, i) {
      if (i) parts.push(" · ");
      parts.push(bold(step.ticket), " → chip → " + (step.buttons || []).join(" → "));
    });
    parts.push(". Then Stop and learn.");
    return parts;
  }

  function ensureMenuToggle() {
    if (document.getElementById("lh-toggle")) return;
    var body = document.querySelector("details.menu .menu-body") || document.querySelector("details.menu");
    if (!body) return;
    var b = document.createElement("button");
    b.type = "button";
    b.id = "lh-toggle";
    b.addEventListener("click", toggle);
    body.appendChild(b);
    apply();
  }

  function ensureCoach() {
    ensureFill("answer-text", data.answer);
    ensureFill("exam-teach-text", data.explanation);
    ensureFill("rule-text", data.rule);
    ensureFill("teach-text", data.unknown);
    var start = document.querySelector("[data-tool='start_lesson']");
    if (start && data.lesson.length) ensureNote("lh-lesson", start.closest(".actions") || start.parentElement, lessonParts());
    var voice = document.querySelector(".voice-controls");
    if (!voice) {
      var vb = document.querySelector("[data-voice='start']");
      voice = vb && vb.parentElement;
    }
    if (data.voice) ensureNote("lh-voice", voice, ["After Accept, say: ", bold(data.voice)]);
    ensureMenuToggle();
  }

  function ensureDesk() {
    if (document.getElementById("lh-plan") || !data.lesson.length) return;
    var box = document.createElement("div");
    box.id = "lh-plan";
    box.className = "lh lh-plan";
    append(box, [bold("Lesson plan"), " (press H to hide)"]);
    var ol = document.createElement("ol");
    var items = [["Coach → ", bold("Start lesson")]];
    data.lesson.forEach(function (step) {
      var chip = chipFor(step.ticket);
      var line = [bold(step.ticket), " in " + data.field + ", Tab"];
      if (chip) line.push(" → chip «" + short(chip, 6) + "»");
      line.push(" → ", bold((step.buttons || []).join(" → ")));
      items.push(line);
    });
    items.push(["Coach → ", bold("Stop and learn")]);
    items.forEach(function (parts) {
      ol.appendChild(append(document.createElement("li"), parts));
    });
    box.appendChild(ol);
    document.body.insertAdjacentElement("afterbegin", box);
  }

  function ensure() {
    if (!data) return;
    if (PAGE === "coach") ensureCoach();
    else ensureDesk();
  }

  async function load() {
    var dom = await (await fetch("/api/domain")).json();
    var phrases = {};
    if (dom.phrases) {
      var res = await fetch("/" + String(dom.phrases).replace(/^\/+/, ""));
      if (res.ok) phrases = await res.json();
    }
    var h = dom.stage_hints || {};
    data = {
      answer: phrases.answer || "",
      explanation: phrases.explanation || "",
      chips: phrases.lesson || [],
      lesson: h.lesson || [],
      rule: h.rule || "",
      unknown: h.unknown || "",
      voice: h.voice || "",
      field: dom.ticket_field || "Request no",
    };
    ensure();
    setInterval(ensure, 1500); // the coach re-renders some parts; put a missing hint back
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "h" && ev.key !== "H") return;
    if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
    var el = document.activeElement;
    var tag = el && el.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el && el.isContentEditable)) return;
    toggle();
  });

  apply();
  load().catch(function (err) { console.warn("hints:", err); });
})();
