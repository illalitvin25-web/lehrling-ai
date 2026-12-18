// Lehrling voice. Frontend includes exactly one of:
//   <script src="/static/voice.js" data-mode="lesson"></script>
//   <script src="/static/voice.js" data-mode="coach"></script>
// Start voice (coach) or the first hold (lesson) joins the LiveKit room as
// "coach": microphone plus a screen share so Percept can see the desk.
// SPACE mutes. When Percept is configured, a failed join stays on Mazed.
// Grok /ws/voice and the lesson WAV path run only when LiveKit is not configured.
// coach fallback: Space or the PTT button streams PCM16 at 24 kHz. Playback
// is a gapless buffer queue. If the socket fails, Web Speech posts
// /api/voice/fallback and speaks /api/voice/tts or speechSynthesis.
(function () {
  const script = document.currentScript;
  const MODE = (script && script.dataset && script.dataset.mode) || "coach";
  const CHUNK = 2400;

  let audioCtx = null;
  let media = null;
  let worklet = null;
  let mute = null;
  let source = null;
  let ws = null;
  let started = false;
  let fallback = false;
  let ptt = false;
  let held = false; // SPACE or the button is still down
  let arming = false; // waiting for the microphone after a press
  let status = "ready";
  let nextPlay = 0;
  const pcmQueue = [];
  let pcmSamples = 0;
  const lessonParts = [];
  const lines = [];
  let recognition = null;
  let viaPercept = false;
  let joining = false;
  let perceptFailed = false;
  let perceptAvailable = false; // set from /api/health; no screen picker or lost hold when LiveKit is not configured
  let lkRoom = null;
  let lkMuted = false;
  const LK_SRC = "https://cdn.jsdelivr.net/npm/livekit-client@2.15.14/dist/livekit-client.umd.min.js";

  function loadLivekit() {
    if (window.LivekitClient) return Promise.resolve(window.LivekitClient);
    return new Promise(function (resolve, reject) {
      const script = document.createElement("script");
      script.src = LK_SRC;
      script.onload = function () {
        if (window.LivekitClient) resolve(window.LivekitClient);
        else reject(new Error("livekit-client did not load"));
      };
      script.onerror = function () { reject(new Error("livekit-client failed to load")); };
      document.head.appendChild(script);
    });
  }

  function stopStream(stream) {
    if (!stream) return;
    stream.getTracks().forEach(function (track) {
      try { track.stop(); } catch (err) { /* already stopped */ }
    });
  }

  function previewEl() {
    let node = document.querySelector("[data-voice='preview']");
    if (node) return node;
    node = document.createElement("video");
    node.setAttribute("data-voice", "preview");
    node.autoplay = true;
    node.muted = true;
    node.playsInline = true;
    node.hidden = true;
    const widget = document.querySelector("[data-lehrling-widget]") || document.body;
    widget.appendChild(node);
    return node;
  }

  function setProvider(name) {
    document.documentElement.dataset.voiceProvider = name;
    const label = name === "mazed" ? "voice · Mazed" : "voice · Grok";
    document.querySelectorAll("[data-voice='provider']").forEach(function (node) {
      node.textContent = label;
    });
    document.querySelectorAll("[data-voice='hint']").forEach(function (node) {
      if (name === "mazed") node.textContent = "SPACE mutes. The shared window is what Lehrling sees.";
      else node.textContent = MODE === "lesson" ? "Hold SPACE and explain why" : "hold SPACE";
    });
    document.querySelectorAll("[data-voice='ptt'], [data-voice='mic']").forEach(function (button) {
      if (name === "mazed") button.textContent = lkMuted ? "Unmute" : "Mute";
      else if (button.getAttribute("data-voice") === "mic") button.textContent = "Microphone";
      else button.textContent = "Hold to talk";
    });
    document.querySelectorAll("[data-voice='screen']").forEach(function (button) {
      button.hidden = name !== "mazed";
    });
  }

  function teardownPercept() {
    viaPercept = false;
    lkMuted = false;
    const room = lkRoom;
    lkRoom = null;
    if (room) {
      try { room.disconnect(); } catch (err) { /* already gone */ }
    }
    document.querySelectorAll("audio[data-percept-audio]").forEach(function (el) { el.remove(); });
    const preview = document.querySelector("[data-voice='preview']");
    if (preview) {
      preview.srcObject = null;
      preview.hidden = true;
    }
  }

  async function toggleMute() {
    if (!lkRoom) return;
    lkMuted = !lkMuted;
    try {
      await lkRoom.localParticipant.setMicrophoneEnabled(!lkMuted);
    } catch (err) {
      report(err && err.message ? err.message : err);
    }
    setProvider("mazed");
    setStatus(lkMuted ? "muted" : "listening");
  }

  async function shareScreen() {
    if (!lkRoom) {
      const ok = await startPercept();
      if (!ok || !lkRoom) return;
    }
    const LK = window.LivekitClient;
    if (!LK) return;
    try {
      const on = lkRoom.localParticipant.isScreenShareEnabled;
      if (on) {
        await lkRoom.localParticipant.setScreenShareEnabled(false);
        const preview = document.querySelector("[data-voice='preview']");
        if (preview) {
          preview.srcObject = null;
          preview.hidden = true;
        }
        return;
      }
      await lkRoom.localParticipant.setScreenShareEnabled(true, {
        audio: false,
        resolution: { width: 1280, height: 720, frameRate: 15 },
      });
      const pub = lkRoom.localParticipant.getTrackPublication(LK.Track.Source.ScreenShare);
      const preview = previewEl();
      if (pub && pub.track && pub.track.mediaStreamTrack) {
        preview.srcObject = new MediaStream([pub.track.mediaStreamTrack]);
        preview.hidden = false;
      }
    } catch (err) {
      report(err && err.message ? err.message : err);
      remember("error", "screen share off");
    }
  }

  function askForAgentWindow() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) return Promise.resolve(null);
    const plain = { video: { frameRate: 15, width: 1280, height: 720 }, audio: false };
    const windowsOnly = {
      video: { displaySurface: "window", frameRate: 15, width: 1280, height: 720 },
      audio: false,
      selfBrowserSurface: "exclude",
      monitorTypeSurfaces: "exclude",
    };
    return navigator.mediaDevices.getDisplayMedia(windowsOnly).catch(function () {
      return navigator.mediaDevices.getDisplayMedia(plain);
    }).catch(function () { return null; });
  }

  async function startPercept() {
    if (viaPercept) return true;
    if (joining) return false;
    if (!perceptAvailable) return false;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return false;
    joining = true;
    let micStream = null;
    let screenStream = null;
    let room = null;
    try {
      const micPromise = navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false,
      });
      const screenPromise = askForAgentWindow();
      micStream = await micPromise;
      screenStream = await screenPromise;
      const res = await fetch("/api/voice/livekit_token");
      if (!res.ok) throw new Error("percept token " + res.status);
      const payload = await res.json();
      const LK = await loadLivekit();
      room = new LK.Room({ adaptiveStream: true, dynacast: true });
      room.on(LK.RoomEvent.TrackSubscribed, function (track) {
        if (track.kind !== LK.Track.Kind.Audio) return;
        const el = track.attach();
        el.autoplay = true;
        el.setAttribute("data-percept-audio", "1");
        document.body.appendChild(el);
        el.play().catch(function () {});
      });
      room.on(LK.RoomEvent.TrackUnsubscribed, function (track) {
        track.detach().forEach(function (el) { el.remove(); });
      });
      room.on(LK.RoomEvent.TranscriptionReceived, function (segments, participant) {
        const finals = (segments || []).filter(function (segment) { return segment && segment.final && segment.text; });
        if (!finals.length) return;
        const text = finals.map(function (segment) { return segment.text; }).join(" ").trim();
        if (!text) return;
        const identity = participant && participant.identity ? participant.identity : "";
        const who = identity.indexOf("percept") === 0 ? "agent" : "you";
        remember(who, text);
      });
      room.on(LK.RoomEvent.ActiveSpeakersChanged, function (speakers) {
        if (!viaPercept) return;
        if (lkMuted) {
          setStatus("muted");
          return;
        }
        const remote = (speakers || []).some(function (person) { return person && !person.isLocal; });
        setStatus(remote ? "speaking" : "listening");
      });
      room.on(LK.RoomEvent.Disconnected, function () {
        if (!viaPercept) return;
        teardownPercept();
        started = false;
        setProvider("mazed");
        setStatus("ready");
        remember("error", "Mazed room closed. Press Start voice again.");
      });
      await room.connect(payload.url, payload.token);
      try { await room.startAudio(); } catch (err) { report("audio playback locked"); }
      const micTrack = new LK.LocalAudioTrack(micStream.getAudioTracks()[0], undefined, true);
      micTrack.source = LK.Track.Source.Microphone;
      await room.localParticipant.publishTrack(micTrack);
      if (screenStream && screenStream.getVideoTracks().length) {
        const screenTrack = new LK.LocalVideoTrack(screenStream.getVideoTracks()[0], undefined, true);
        screenTrack.source = LK.Track.Source.ScreenShare;
        await room.localParticipant.publishTrack(screenTrack);
        const preview = previewEl();
        preview.srcObject = screenStream;
        preview.hidden = false;
        screenStream.getVideoTracks()[0].addEventListener("ended", function () {
          preview.srcObject = null;
          preview.hidden = true;
        });
      }
      lkRoom = room;
      viaPercept = true;
      started = true;
      joining = false;
      setProvider("mazed");
      setStatus("listening");
      return true;
    } catch (err) {
      joining = false;
      if (room) {
        try { room.disconnect(); } catch (ignore) { /* not connected */ }
      }
      stopStream(micStream);
      stopStream(screenStream);
      report(err && err.message ? err.message : err);
      return false;
    }
  }

  function typingTarget(el) {
    if (!el) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || el.isContentEditable;
  }

  function setStatus(next) {
    status = next;
    document.documentElement.dataset.voiceStatus = next;
    document.documentElement.dataset.voiceMode = MODE;
    if (fallback) document.documentElement.dataset.voiceFallback = "1";
    document.querySelectorAll("[data-voice='status']").forEach(function (node) {
      node.textContent = fallback ? next + " · fallback" : next;
    });
  }

  function remember(who, text) {
    if (!text) return;
    lines.push(who + ": " + text);
    while (lines.length > 3) lines.shift();
    document.querySelectorAll("[data-voice='log']").forEach(function (node) {
      node.textContent = lines.join("\n");
    });
  }

  function report(msg, data) {
    fetch("/api/logs/client", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        component: "client",
        event: "voice.error",
        level: "ERROR",
        msg: String(msg),
        data: data || {},
      }),
    }).catch(function () {});
  }

  function ctx() {
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AC();
    }
    return audioCtx;
  }

  function bytesToBase64(bytes) {
    let binary = "";
    const step = 0x8000;
    for (let i = 0; i < bytes.length; i += step) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
    }
    return btoa(binary);
  }

  function base64ToBytes(b64) {
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  function base64PCM16ToFloat32(b64) {
    const bytes = base64ToBytes(b64);
    const pcm16 = new Int16Array(bytes.buffer, bytes.byteOffset, Math.floor(bytes.byteLength / 2));
    const floats = new Float32Array(pcm16.length);
    for (let i = 0; i < pcm16.length; i++) {
      floats[i] = pcm16[i] / (pcm16[i] < 0 ? 0x8000 : 0x7fff);
    }
    return floats;
  }

  function playPcm16(b64) {
    if (!b64) return;
    const context = ctx();
    const floats = base64PCM16ToFloat32(b64);
    const buffer = context.createBuffer(1, floats.length, 24000);
    buffer.copyToChannel(floats, 0);
    const node = context.createBufferSource();
    node.buffer = buffer;
    node.connect(context.destination);
    const startAt = Math.max(context.currentTime + 0.02, nextPlay);
    node.start(startAt);
    nextPlay = startAt + buffer.duration;
    setStatus("speaking");
    node.onended = function () {
      if (context.currentTime + 0.05 >= nextPlay) setStatus(started ? "ready" : status);
    };
  }

  function concatInt16(parts) {
    let total = 0;
    parts.forEach(function (part) { total += part.length; });
    const out = new Int16Array(total);
    let offset = 0;
    parts.forEach(function (part) {
      out.set(part, offset);
      offset += part.length;
    });
    return out;
  }

  function wavFromPcm(pcm) {
    const buffer = new ArrayBuffer(44 + pcm.byteLength);
    const view = new DataView(buffer);
    function write(offset, text) {
      for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
    }
    write(0, "RIFF");
    view.setUint32(4, 36 + pcm.byteLength, true);
    write(8, "WAVE");
    write(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, 24000, true);
    view.setUint32(28, 24000 * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    write(36, "data");
    view.setUint32(40, pcm.byteLength, true);
    new Uint8Array(buffer, 44).set(new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength));
    return buffer;
  }

  function takeChunk() {
    const out = new Int16Array(CHUNK);
    let offset = 0;
    while (offset < CHUNK && pcmQueue.length) {
      const head = pcmQueue[0];
      const need = CHUNK - offset;
      if (head.length <= need) {
        out.set(head, offset);
        offset += head.length;
        pcmQueue.shift();
      } else {
        out.set(head.subarray(0, need), offset);
        pcmQueue[0] = head.subarray(need);
        offset += need;
      }
    }
    pcmSamples -= CHUNK;
    return out;
  }

  function onPcm(arrayBuffer) {
    if (!ptt) return;
    const pcm = new Int16Array(arrayBuffer);
    if (!pcm.length) return;
    if (MODE === "lesson") lessonParts.push(pcm);
    pcmQueue.push(pcm);
    pcmSamples += pcm.length;
    if (MODE !== "coach" || fallback || !ws || ws.readyState !== 1) return;
    while (pcmSamples >= CHUNK) {
      const chunk = takeChunk();
      const bytes = new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.byteLength);
      ws.send(JSON.stringify({ type: "audio", pcm16: bytesToBase64(bytes) }));
    }
  }

  async function ensureMic() {
    const context = ctx();
    if (worklet || source) {
      if (context.state === "suspended") await context.resume();
      return;
    }
    const streamPromise = navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    if (context.state === "suspended") await context.resume();
    media = await streamPromise;
    source = context.createMediaStreamSource(media);
    mute = context.createGain();
    mute.gain.value = 0;
    try {
      await context.audioWorklet.addModule("/static/pcm-worklet.js");
      worklet = new AudioWorkletNode(context, "pcm-worklet");
      worklet.port.onmessage = function (event) { onPcm(event.data); };
      source.connect(worklet);
      worklet.connect(mute);
      mute.connect(context.destination);
    } catch (err) {
      report("pcm worklet failed, using script processor", { error: String(err) });
      const ratio = context.sampleRate / 24000;
      const processor = context.createScriptProcessor(4096, 1, 1);
      processor.onaudioprocess = function (event) {
        const input = event.inputBuffer.getChannelData(0);
        const count = Math.floor(input.length / ratio);
        const pcm = new Int16Array(count);
        for (let i = 0; i < count; i++) {
          const pos = i * ratio;
          const left = Math.floor(pos);
          const right = Math.min(left + 1, input.length - 1);
          const mix = input[left] * (1 - (pos - left)) + input[right] * (pos - left);
          const sample = Math.max(-1, Math.min(1, mix));
          pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
        }
        onPcm(pcm.buffer);
      };
      source.connect(processor);
      processor.connect(mute);
      mute.connect(context.destination);
      worklet = processor;
    }
  }

  function send(obj) {
    if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj));
  }

  function connectSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(proto + "://" + location.host + "/ws/voice");
    ws.onopen = function () { send({ type: "start" }); };
    ws.onmessage = function (event) {
      let message;
      try { message = JSON.parse(event.data); } catch (err) { return; }
      if (!message || !message.type) return;
      if (message.type === "audio") playPcm16(message.pcm16);
      else if (message.type === "agent_text") remember("agent", message.text);
      else if (message.type === "tool") remember("tool", (message.name || "") + " " + (message.say || ""));
      else if (message.type === "status") {
        if (message.session === "fallback") enableFallback("server asked for fallback");
        else if (message.speaking) setStatus("speaking");
        else if (!ptt) setStatus("ready");
      } else if (message.type === "error") {
        remember("error", message.text);
        report(message.text || "voice error");
        if (!started) enableFallback(message.text || "voice error");
      }
    };
    ws.onerror = function () { report("voice websocket error"); };
    ws.onclose = function () {
      if (started && !fallback) enableFallback("voice websocket closed");
    };
  }

  async function startLocal() {
    try {
      await ensureMic();
      if (MODE === "coach" && !fallback) connectSocket();
      started = true;
      setProvider("grok");
      setStatus("ready");
    } catch (err) {
      report(err && err.message ? err.message : err);
      enableFallback(String(err));
    }
  }

  async function refreshPercept() {
    try {
      const res = await fetch("/api/health");
      if (!res.ok) return false;
      const data = await res.json();
      if (data && (data.percept === "configured" || data.percept === "ready")) {
        perceptAvailable = true;
        if (!viaPercept) setProvider("mazed");
        return true;
      }
    } catch (err) { /* leave the current provider */ }
    return false;
  }

  async function startVoice() {
    if (viaPercept || joining) return;
    if (!perceptAvailable) await refreshPercept();
    if (perceptAvailable) {
      const ok = await startPercept();
      if (!ok) {
        setProvider("mazed");
        setStatus("ready");
        remember("error", "Mazed did not join. Press Start voice again.");
      }
      return;
    }
    if (started) return;
    return startLocal();
  }

  function enableFallback(reason) {
    fallback = true;
    started = true;
    setStatus("ready");
    report(reason || "fallback voice");
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) return;
    recognition = new Rec();
    recognition.lang = "en-US";
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = function (event) {
      const text = event.results && event.results[0] && event.results[0][0] ? event.results[0][0].transcript : "";
      if (text) fallbackText(text);
    };
    recognition.onerror = function (event) { report("speech recognition error", { error: event.error }); };
  }

  async function fallbackText(text) {
    remember("you", text);
    setStatus("thinking");
    try {
      const res = await fetch("/api/voice/fallback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text }),
      });
      const data = await res.json();
      const say = data.say || "";
      remember("agent", say);
      if (!say) {
        setStatus("ready");
        return;
      }
      const audioRes = await fetch("/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: say }),
      });
      if (audioRes.ok) {
        const blob = await audioRes.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        setStatus("speaking");
        audio.onended = function () { setStatus("ready"); URL.revokeObjectURL(url); };
        await audio.play();
      } else if (window.speechSynthesis) {
        window.speechSynthesis.speak(new SpeechSynthesisUtterance(say));
        setStatus("speaking");
      } else {
        setStatus("ready");
      }
    } catch (err) {
      report(err && err.message ? err.message : err);
      setStatus("ready");
    }
  }

  async function finishLesson() {
    const parts = lessonParts.splice(0, lessonParts.length);
    pcmQueue.length = 0;
    pcmSamples = 0;
    if (!parts.length) {
      setStatus("ready");
      return;
    }
    setStatus("thinking");
    const wav = wavFromPcm(concatInt16(parts));
    try {
      const res = await fetch("/api/voice/transcribe", {
        method: "POST",
        headers: { "Content-Type": "audio/wav" },
        body: wav,
      });
      const data = await res.json().catch(function () { return {}; });
      if (!res.ok) throw new Error(data.detail || ("transcribe " + res.status));
      remember("you", data.text || "");
      if (!data.recorded && data.text) {
        await fetch("/api/lesson/event", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ t: Date.now(), op: "say", text: data.text, source: "stt" }),
        });
      }
    } catch (err) {
      report(err && err.message ? err.message : err);
    }
    setStatus("ready");
  }

  async function pttDown() {
    if (ptt || arming) return;
    held = true;
    if (viaPercept) {
      toggleMute();
      return;
    }
    if (MODE === "coach" && !started) return;
    if (MODE === "lesson" && !started && !fallback && !perceptFailed) {
      if (!perceptAvailable) await refreshPercept();
      if (perceptAvailable) {
        const ok = await startPercept();
        if (!ok) {
          setProvider("mazed");
          setStatus("ready");
          remember("error", "Mazed did not join. Hold SPACE again.");
        }
        return;
      }
    }
    arming = true;
    try {
      if (MODE === "lesson" || !fallback) await ensureMic();
    } catch (err) {
      report(err && err.message ? err.message : err);
      if (MODE === "coach") enableFallback(String(err));
      else return;
    } finally {
      arming = false;
    }
    // Released while the browser was still asking for the microphone (first press):
    // do not start a recording that nothing will stop. The next press records.
    if (!held) {
      setStatus("ready");
      return;
    }
    ptt = true;
    lessonParts.length = 0;
    pcmQueue.length = 0;
    pcmSamples = 0;
    setStatus("listening");
    if (MODE === "coach" && fallback && recognition) {
      try { recognition.start(); } catch (err) { report(String(err)); }
      return;
    }
    if (MODE === "coach") send({ type: "ptt_down" });
  }

  function pttUp() {
    held = false;
    if (viaPercept) return;
    if (!ptt) return;
    ptt = false;
    if (MODE === "lesson") {
      finishLesson();
      return;
    }
    if (fallback && recognition) {
      try { recognition.stop(); } catch (err) { /* already stopped */ }
      setStatus("thinking");
      return;
    }
    setStatus("thinking");
    send({ type: "ptt_up" });
  }

  function bindHold(button) {
    button.addEventListener("pointerdown", function (event) {
      event.preventDefault();
      pttDown();
    });
    button.addEventListener("pointerup", pttUp);
    button.addEventListener("pointercancel", pttUp);
    button.addEventListener("pointerleave", function () { if (ptt) pttUp(); });
  }

  function wire() {
    document.querySelectorAll("[data-voice='start'], #start-voice, #voice-start").forEach(function (button) {
      button.addEventListener("click", startVoice);
    });
    document.querySelectorAll("[data-voice='screen']").forEach(function (button) {
      button.addEventListener("click", shareScreen);
    });
    document.querySelectorAll("[data-voice='ptt'], [data-voice='mic'], #ptt, #voice-ptt, #lehrling-mic").forEach(bindHold);
    document.addEventListener("keydown", function (event) {
      if (event.code !== "Space" && event.key !== " ") return;
      if (event.repeat) return;
      if (typingTarget(document.activeElement)) return;
      event.preventDefault();
      if (viaPercept) {
        toggleMute();
        return;
      }
      pttDown();
    });
    document.addEventListener("keyup", function (event) {
      if (event.code !== "Space" && event.key !== " ") return;
      if (typingTarget(document.activeElement)) return;
      event.preventDefault();
      if (viaPercept) return;
      pttUp();
    });
    const hooks = document.querySelector("[data-voice], #start-voice, #ptt, #lehrling-mic");
    if (hooks) return;
    const root = document.createElement("div");
    root.id = "lehrling-voice-root";
    if (MODE === "coach") {
      const start = document.createElement("button");
      start.type = "button";
      start.textContent = "Start voice";
      start.setAttribute("data-voice", "start");
      start.addEventListener("click", startVoice);
      root.appendChild(start);
    }
    const hold = document.createElement("button");
    hold.type = "button";
    hold.textContent = "Hold to talk";
    hold.setAttribute("data-voice", "ptt");
    bindHold(hold);
    const label = document.createElement("span");
    label.setAttribute("data-voice", "status");
    root.appendChild(hold);
    root.appendChild(label);
    document.body.appendChild(root);
    setStatus("ready");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
    refreshPercept();
    document.documentElement.dataset.voiceMode = MODE;
})();
