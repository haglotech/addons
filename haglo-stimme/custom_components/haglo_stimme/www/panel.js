// HAGLO Stimme – Testseite. Sprechen oder tippen, sehen was passiert, bewerten, korrigieren.
// Bewertungen bleiben lokal auf dem Hub.

const STATUS = {
  done: "geschaltet",
  would: "würde schalten",
  blocked: "gesperrt (Sicherheit)",
};

// Fehler von Home Assistant kommen als Objekt {code, message}; nie „[object Object]“ zeigen.
function errText(e) {
  if (!e) return "unbekannter Fehler";
  if (e === 3 || e?.code === 3 || /connection lost/i.test(e?.message || "")) return "Verbindung zum Hub unterbrochen (startet er gerade neu?). Bitte Seite neu laden.";
  if (e?.code === "unknown_command") return "Die Testseite ist neuer als der Hub. Bitte in einer Minute neu laden.";
  if (typeof e === "string") return e;
  if (e.message) return e.code ? `${e.message} (${e.code})` : e.message;
  if (e.code) return String(e.code);
  try { return JSON.stringify(e); } catch (x) { return String(e); }
}

// Aktion in Klartext: „Heizung Schlafzimmer auf 21 °C“ statt climate.set_temperature {"temperature":21}
function plain(a) {
  const act = String(a.action || "");
  const d = a.data || {};
  const svc = act.includes(".") ? act.split(".")[1] : act;
  const num = (v) => String(v).replace(".", ",");
  const parts = [];
  if (d.temperature != null) parts.push(`auf ${num(d.temperature)} °C`);
  if (d.position != null) parts.push(`auf ${num(d.position)} %`);
  if (d.brightness_pct != null) parts.push(`Helligkeit ${num(d.brightness_pct)} %`);
  if (d.brightness != null && d.brightness_pct == null) parts.push(`Helligkeit ${Math.round(Number(d.brightness) / 2.55)} %`);
  if (d.hvac_mode) parts.push(`Modus ${d.hvac_mode}`);
  if (d.volume_level != null) parts.push(`Lautstärke ${Math.round(Number(d.volume_level) * 100)} %`);
  if (d.color_name) parts.push(`Farbe ${d.color_name}`);
  if (d.percentage != null) parts.push(`Stufe ${num(d.percentage)} %`);
  const verb = {
    turn_on: "an", HassTurnOn: "an", turn_off: "aus", HassTurnOff: "aus", toggle: "umschalten", HassToggle: "umschalten",
    open_cover: "öffnen", close_cover: "schließen", stop_cover: "anhalten", lock: "abschließen", unlock: "aufschließen",
    media_play: "abspielen", media_pause: "pausieren", media_stop: "stoppen", start: "starten", return_to_base: "zur Station",
    HassGetState: "Zustand abfragen", HassClimateGetTemperature: "Temperatur abfragen",
  }[svc];
  let txt = parts.length ? parts.join(", ") : (verb || svc);
  if (parts.length && verb === "an") txt = "an, " + txt;
  return `${a.name || a.entity_id} ${txt}`;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

class HagloStimmePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.dryRun = true;
    this.preferLocal = true;
    this.convId = null;
    this.items = [];
    this.pipelines = [];
    this.pipelineId = null;
    this.recording = null;
    this.built = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.built) {
      this.built = true;
      this.render();
      this.loadPipelines();
      this.loadHistory();
      this.pollFrija();
    }
  }

  set narrow(v) { this._narrow = v; }

  render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                color: var(--primary-text-color); background: var(--primary-background-color); min-height:100vh; }
        .wrap { max-width: 720px; margin: 0 auto; padding: 24px 16px 80px; }
        h1 { font-size: 28px; font-weight: 600; margin: 8px 0 4px; letter-spacing: -0.02em; }
        .sub { color: var(--secondary-text-color); margin: 0 0 20px; font-size: 15px; }
        .row { display:flex; gap:10px; align-items:center; }
        input[type=text], textarea, select { font: inherit; font-size: 17px; padding: 12px 14px; border-radius: 12px;
                border: 1px solid var(--divider-color); background: var(--card-background-color); color: inherit; }
        input[type=text] { flex: 1; min-width: 0; }
        textarea { width: 100%; box-sizing: border-box; min-height: 64px; font-size: 15px; }
        button { font: inherit; font-size: 16px; border: 0; border-radius: 12px; padding: 12px 16px; cursor: pointer;
                 background: var(--primary-color); color: var(--text-primary-color, #fff); }
        button.ghost { background: transparent; color: var(--primary-color); padding: 8px 10px; }
        button.quiet { background: var(--secondary-background-color, #eee); color: inherit; }
        button:disabled { opacity: .5; cursor: default; }
        .mic { width: 52px; height: 52px; border-radius: 26px; padding: 0; display:flex; align-items:center; justify-content:center; flex: none; }
        .mic.rec { background: #d93025; }
        .mic svg { width: 24px; height: 24px; fill: currentColor; }
        .opts { display:flex; flex-wrap:wrap; gap: 18px; margin: 14px 2px 6px; font-size: 15px; color: var(--secondary-text-color); }
        .opts label { display:flex; gap:8px; align-items:center; }
        .live { color: #d93025; font-weight: 600; }
        .item { padding: 18px 0; border-bottom: 1px solid var(--divider-color); }
        .said { font-size: 19px; font-weight: 600; margin-bottom: 6px; }
        .heard { font-size: 14px; color: var(--secondary-text-color); margin-bottom: 6px; }
        .speech { font-size: 17px; margin: 6px 0; }
        .meta { font-size: 13px; color: var(--secondary-text-color); }
        ul.acts { margin: 6px 0; padding-left: 18px; font-size: 15px; }
        ul.acts li { margin: 2px 0; }
        .st-blocked { color: #d93025; }
        .st-rejected { color: var(--secondary-text-color); text-decoration: line-through; }
        .rate { display:flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
        .fix { margin-top: 10px; display:none; }
        .fix.open { display:block; }
        .fix .kinds { display:flex; gap: 14px; flex-wrap: wrap; margin-bottom: 8px; font-size: 15px; }
        .ok { color: #188038; font-weight: 600; }
        .bad { color: #d93025; font-weight: 600; }
        .foot { margin-top: 28px; display:flex; justify-content: space-between; align-items:center; color: var(--secondary-text-color); font-size: 14px; }
        .err { color: #d93025; margin: 8px 0; font-size: 15px; }
        .spin { display:inline-block; width: 14px; height: 14px; border: 2px solid var(--divider-color); border-top-color: var(--primary-color);
                border-radius: 50%; animation: s 0.8s linear infinite; vertical-align: -2px; margin-right: 6px; }
        @keyframes s { to { transform: rotate(360deg); } }
      </style>
      <div class="wrap">
        <h1>HAGLO Stimme</h1>
        <p class="sub">Mikrofon antippen, sprechen, nochmal antippen. Oder tippen. Danach mit Richtig oder Falsch bewerten.</p>
        <div id="info" class="meta" style="margin:0 0 14px"></div>
        <div class="row">
          <button class="mic" id="mic" title="Antippen, sprechen, nochmal antippen">
            <svg viewBox="0 0 24 24"><path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z"/></svg>
          </button>
          <input type="text" id="text" placeholder="z. B. Mach es im Wohnzimmer gemütlich" autocomplete="off">
          <button id="send">Los</button>
        </div>
        <div class="opts">
          <label><input type="checkbox" id="dry" checked> Probemodus (nichts schalten)</label>
          <label><input type="checkbox" id="local" checked> HA-Befehle zuerst</label>
          <label>Spracherkennung <select id="pipe" style="font-size:14px;padding:4px 8px"></select></label>
          <label><input type="checkbox" id="keep"> Gespräch fortsetzen (Frija kennt die Sätze davor)</label>
        </div>
        <div id="status"></div>
        <div id="list"></div>
        <div class="foot">
          <span id="count"></span>
          <button class="ghost" id="dl">Bewertungen herunterladen</button>
        </div>
      </div>`;
    const $ = (id) => this.shadowRoot.getElementById(id);
    $("send").addEventListener("click", () => this.sendText());
    $("text").addEventListener("keydown", (e) => { if (e.key === "Enter") this.sendText(); });
    $("dry").addEventListener("change", (e) => { this.dryRun = e.target.checked; });
    $("local").addEventListener("change", (e) => { this.preferLocal = e.target.checked; });
    $("pipe").addEventListener("change", (e) => { this.pipelineId = e.target.value || null; this.renderInfo(); });
    $("keep").addEventListener("change", (e) => { this.keepConv = e.target.checked; this.convId = null; });
    $("dl").addEventListener("click", () => this.download());
    const mic = $("mic");
    // Antippen statt Halten: auf dem iPhone kommt beim ersten Mal die Mikrofon-Frage dazwischen.
    mic.addEventListener("click", (e) => {
      e.preventDefault();
      if (this.recording && !this.recording.done) this.stopRec(); else this.startRec();
    });
    mic.addEventListener("contextmenu", (e) => e.preventDefault());
  }

  setStatus(html, isErr = false) {
    this.shadowRoot.getElementById("status").innerHTML = html ? `<div class="${isErr ? "err" : "meta"}">${html}</div>` : "";
  }

  async loadPipelines() {
    try {
      const r = await this._hass.callWS({ type: "assist_pipeline/pipeline/list" });
      this.pipelines = r.pipelines.filter((p) => p.stt_engine);
      const sel = this.shadowRoot.getElementById("pipe");
      if (!this.pipelines.length) {
        sel.innerHTML = `<option value="">keine eingerichtet</option>`;
        this.renderInfo();
        return;
      }
      const pref = this.pipelines.find((p) => /stimme/i.test(p.name)) ||
        this.pipelines.find((p) => p.id === r.preferred_pipeline) || this.pipelines[0];
      this.pipelineId = pref.id;
      sel.innerHTML = this.pipelines.map((p) => `<option value="${esc(p.id)}" ${p.id === pref.id ? "selected" : ""}>${esc(p.name)}</option>`).join("");
      this.renderInfo();
    } catch (e) {
      // ohne Sprachassistent geht trotzdem Tippen
    }
  }

  sttName() {
    const p = this.pipelines.find((x) => x.id === this.pipelineId);
    if (!p) return null;
    const st = this._hass.states[p.stt_engine];
    const n = st?.attributes?.friendly_name || p.stt_engine;
    return /qwen/i.test(n) ? `${n}` : /whisper/i.test(n) ? `${n} (vorläufig, Qwen vom Mac folgt)` : n;
  }

  renderInfo() {
    const lines = [];
    const stt = this.sttName();
    if (!stt) lines.push("Spracherkennung wird gerade eingerichtet. Bis dahin: tippen.");
    else lines.push(`Spracherkennung: ${esc(stt)}`);
    if (!window.isSecureContext) {
      const ext = this._hass.config?.external_url;
      lines.push(ext ? `Du bist über http hier, da sperrt das iPhone das Mikrofon. Zum Sprechen hier öffnen: <a href="${esc(ext)}/haglo-stimme" target="_top">${esc(ext.replace(/^https?:\/\//, ""))}/haglo-stimme</a>`
        : "Mikrofon geht nur über https.");
    }
    if (this.frija) lines.push(this.frija);
    this.shadowRoot.getElementById("info").innerHTML = lines.join("<br>");
  }

  async pollFrija() {
    let next = 15000;
    try {
      const r = await this._hass.callWS({ type: "haglo_stimme/status" });
      this.frijaState = r.state;
      const n = r.entities ? ` (${r.entities} Geräte)` : "";
      this.frija = r.state === "ready" ? `Frija bereit${n}` :
        r.state === "warming" ? `<span class="spin"></span>Frija liest gerade die Geräteliste ein${n}. Das dauert auf diesem Hub einmalig ein paar Minuten. Befehle, die Home Assistant selbst kennt, gehen schon.` :
        r.state === "error" ? "Frija ist noch nicht erreichbar (startet vielleicht noch)." :
        r.state === "missing" ? "HAGLO Stimme ist nicht eingerichtet." : `Frija wartet${n}.`;
      next = r.state === "ready" ? 60000 : 5000;
    } catch (e) { this.frija = ""; }
    this.renderInfo();
    setTimeout(() => this.pollFrija(), next);
  }

  async loadHistory() {
    try {
      const r = await this._hass.callWS({ type: "haglo_stimme/feedback_list" });
      this.shadowRoot.getElementById("count").textContent = r.rows.length ? `${r.rows.length} Bewertungen gespeichert` : "";
    } catch (e) { /* noch keine */ }
  }

  // ---------- Sprechen: Audio als 16 kHz PCM an die Spracherkennung des gewählten Assistenten ----------
  async startRec() {
    if (this.recording) return;
    if (!this.pipelineId) { this.setStatus("Spracherkennung ist noch nicht eingerichtet. Tippen geht.", true); return; }
    if (!navigator.mediaDevices?.getUserMedia) { this.setStatus("Mikrofon geht nur über die sichere Adresse (siehe oben).", true); return; }
    // AudioContext noch im Tipp anlegen, sonst bleibt er auf dem iPhone stumm.
    const Ctx = window.AudioContext || window.webkitAudioContext;
    let ctx;
    try { ctx = new Ctx({ sampleRate: 16000 }); } catch (e) { ctx = new Ctx(); }
    const rec = { stream: null, chunks: [], handler: null, done: false, text: null, ctx };
    this.recording = rec;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
    } catch (e) {
      ctx.close();
      this.recording = null;
      this.setStatus("Kein Zugriff aufs Mikrofon. Bitte in den Einstellungen erlauben.", true);
      return;
    }
    if (rec.done) { stream.getTracks().forEach((t) => t.stop()); ctx.close(); this.recording = null; return; }
    rec.stream = stream;
    try { await ctx.resume(); } catch (e) { /* egal */ }
    this.shadowRoot.getElementById("mic").classList.add("rec");
    this.setStatus(`<span class="live">Ich höre zu …</span> zum Senden nochmal aufs Mikrofon tippen`);
    rec.timer = setTimeout(() => { if (this.recording === rec) this.stopRec(); }, 15000);
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const ratio = ctx.sampleRate / 16000;
    proc.onaudioprocess = (ev) => {
      const input = ev.inputBuffer.getChannelData(0);
      const n = Math.floor(input.length / ratio);
      const pcm = new Int16Array(n);
      for (let i = 0; i < n; i++) {
        const v = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
        pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
      }
      this.sendAudio(rec, pcm);
    };
    src.connect(proc);
    proc.connect(ctx.destination);
    rec.proc = proc;

    rec.finished = new Promise((resolve) => { rec.resolve = resolve; });
    try {
      rec.unsub = await this._hass.connection.subscribeMessage((ev) => {
        if (ev.type === "run-start") {
          rec.handler = ev.data.runner_data.stt_binary_handler_id;
          rec.chunks.forEach((c) => this.sendAudio(rec, c));
          rec.chunks = [];
          if (rec.done) this.sendEnd(rec);
        } else if (ev.type === "stt-end") {
          rec.text = ev.data.stt_output.text;
        } else if (ev.type === "error") {
          rec.error = errText(ev.data);
        } else if (ev.type === "run-end") {
          rec.resolve();
        }
      }, { type: "assist_pipeline/run", start_stage: "stt", end_stage: "stt", input: { sample_rate: 16000 }, pipeline: this.pipelineId });
    } catch (e) {
      rec.error = errText(e);
      rec.resolve();
    }
  }

  sendAudio(rec, pcm) {
    if (rec.done && rec.handler === null) { rec.chunks.push(pcm); return; }
    if (rec.handler === null) { rec.chunks.push(pcm); return; }
    if (rec.ended) return;
    const data = new Uint8Array(1 + pcm.length * 2);
    data[0] = rec.handler;
    data.set(new Uint8Array(pcm.buffer), 1);
    this._hass.connection.socket.send(data);
  }

  sendEnd(rec) {
    if (rec.ended || rec.handler === null) return;
    rec.ended = true;
    this._hass.connection.socket.send(new Uint8Array([rec.handler]));
  }

  async stopRec() {
    const rec = this.recording;
    if (!rec || rec.done) return;
    rec.done = true;
    clearTimeout(rec.timer);
    this.shadowRoot.getElementById("mic").classList.remove("rec");
    rec.proc?.disconnect();
    rec.stream?.getTracks().forEach((t) => t.stop());
    rec.ctx?.close();
    this.sendEnd(rec);
    this.setStatus(`<span class="spin"></span>Erkenne Sprache …`);
    const t0 = performance.now();
    await Promise.race([rec.finished, new Promise((r) => setTimeout(r, 30000))]);
    rec.unsub?.();
    this.recording = null;
    const sttMs = Math.round(performance.now() - t0);
    if (rec.error || !rec.text) {
      this.setStatus(rec.error ? `Spracherkennung: ${esc(rec.error)}` : "Nichts verstanden.", true);
      return;
    }
    this.run(rec.text.trim(), { heard: rec.text.trim(), sttMs });
  }

  sendText() {
    const el = this.shadowRoot.getElementById("text");
    const t = el.value.trim();
    if (!t) return;
    el.value = "";
    this.run(t, {});
  }

  async run(text, extra) {
    // Erkannten Text sofort zeigen, dann mitzählen, solange Frija/HA rechnet.
    const t0 = Date.now();
    const heardLine = `<div class="said" style="margin:4px 0">„${esc(text)}“</div>${extra.heard ? `<div class="meta">So hat die Spracherkennung dich verstanden${extra.sttMs ? ` (${(extra.sttMs / 1000).toFixed(1)} s)` : ""}.</div>` : ""}`;
    const tick = () => {
      const sec = Math.round((Date.now() - t0) / 1000);
      const warming = this.frijaState && this.frijaState !== "ready";
      this.setStatus(`${heardLine}<div class="meta"><span class="spin"></span>${this.dryRun ? "Probe" : "Läuft"} … ${sec} s` +
        (warming && sec > 2 ? " · Frija liest noch die Geräteliste ein, danach geht es schnell. Der Satz wird nicht vergessen." : "") + `</div>`);
    };
    tick();
    const timer = setInterval(tick, 1000);
    let res;
    try {
      res = await this._hass.callWS({ type: "haglo_stimme/test", text, dry_run: this.dryRun,
        prefer_local: this.preferLocal, conversation_id: this.keepConv ? this.convId : null });
    } catch (e) {
      clearInterval(timer);
      this.setStatus(`${heardLine}<div class="err">Fehler: ${esc(errText(e))}</div>`);
      return;
    }
    clearInterval(timer);
    this.setStatus("");
    this.convId = res.conversation_id;
    const item = { ...res, ...extra, id: Date.now() };
    this.items.unshift(item);
    this.renderItem(item);
  }

  renderItem(item) {
    const div = document.createElement("div");
    div.className = "item";
    // Bei Home Assistant nur echte Ziele zeigen (gilt auch, bevor der Hub die neue Fassung geladen hat).
    const shown = (item.actions || []).filter((a) => item.who !== "ha" || (
      !String(a.status || "").startsWith("rejected") &&
      !/^(sensor|binary_sensor)\./.test(a.entity_id || "") &&
      !(String(a.action).startsWith("HassClimate") && a.entity_id && !a.entity_id.startsWith("climate."))));
    const acts = shown.map((a) => {
      const st = a.status || "";
      const cls = st === "blocked" ? "st-blocked" : st.startsWith("rejected") ? "st-rejected" : "";
      const label = STATUS[st] || (st.startsWith("rejected") ? "verworfen" : st.startsWith("failed") ? "Fehler" : st);
      const data = a.data && Object.keys(a.data).length ? " " + JSON.stringify(a.data) : "";
      return `<li class="${cls}">${esc(plain(a))} <span class="meta">(${esc(label)})</span>
        <div class="meta" style="font-size:12px">${esc(a.entity_id || "")} · ${esc(a.action)}${esc(data)}</div></li>`;
    }).join("");
    const who = item.who === "ha" ? "Home Assistant" : item.who === "ha_energie" ? "Home Assistant (Energie-Dashboard)" : "Frija";
    const sec = (ms) => (ms / 1000).toFixed(1).replace(".", ",") + " s";
    const times = [item.sttMs ? `Erkennung ${sec(item.sttMs)}` : "", item.ms != null ? `Antwort ${sec(item.ms)}` : "",
      item.waited_ms > 500 ? `vorher ${(item.waited_ms / 1000).toFixed(0)} s auf Geräteliste gewartet` : ""].filter(Boolean).join(" · ");
    div.innerHTML = `
      <div class="meta">${item.heard ? "Du hast gesagt (so verstanden):" : "Du:"}</div>
      <div class="said">„${esc(item.text)}“</div>
      <div class="meta" style="margin-top:8px">Beantwortet von <b>${who}</b>${item.dry_run ? " · Probe, nichts geschaltet" : ""}</div>
      ${acts ? `<ul class="acts">${acts}</ul>` : `<div class="meta">schaltet nichts</div>`}
      ${item.speech ? `<div class="speech">Antwort: „${esc(item.speech)}“</div>` :
        (item.who === "ha" && item.dry_run ? `<div class="meta">Home Assistant sagt seine Antwort erst beim echten Schalten.</div>` : "")}
      ${item.error ? `<div class="err">${esc(item.error)}</div>` : ""}
      <div class="meta">${times}</div>
      <div class="rate">
        <button class="quiet" data-v="ok">Richtig</button>
        <button class="quiet" data-v="bad">Falsch</button>
        ${item.speech ? `<button class="ghost" data-v="say">Vorlesen</button>` : ""}
      </div>
      <div class="fix">
        <div class="kinds">
          ${item.heard ? `<label><input type="radio" name="k${item.id}" value="gehoert"> falsch gehört</label>` : ""}
          <label><input type="radio" name="k${item.id}" value="geschaltet" checked> falsch geschaltet</label>
          <label><input type="radio" name="k${item.id}" value="antwort"> Antwort falsch</label>
        </div>
        ${item.heard ? `<input type="text" class="said-real" placeholder="Was hast du wirklich gesagt?" style="width:100%;box-sizing:border-box;margin-bottom:8px">` : ""}
        <textarea class="should" placeholder="Was hätte passieren sollen? z. B. Licht im Bad an, Rückfrage welches Licht, nichts tun …"></textarea>
        <div class="row" style="margin-top:8px"><button data-v="save">Speichern</button><span class="saved meta"></span></div>
      </div>`;
    div.addEventListener("click", (e) => {
      const v = e.target?.dataset?.v;
      if (!v) return;
      if (v === "ok") this.rate(item, div, "richtig");
      if (v === "bad") div.querySelector(".fix").classList.add("open");
      if (v === "save") this.rate(item, div, "falsch");
      if (v === "say") this.say(item.speech);
    });
    const list = this.shadowRoot.getElementById("list");
    list.insertBefore(div, list.firstChild);
  }

  async rate(item, div, verdict) {
    const kind = div.querySelector(`input[name=k${item.id}]:checked`)?.value || null;
    const entry = {
      verdict, kind: verdict === "falsch" ? kind : null,
      text: item.text, heard: item.heard || null, said_real: div.querySelector(".said-real")?.value || null,
      should: verdict === "falsch" ? div.querySelector(".should").value : null,
      who: item.who, intent: item.intent || null, dry_run: item.dry_run,
      actions: item.actions, raw_calls: item.raw_calls || null, speech: item.speech, raw_speech: item.raw_speech ?? null,
      ms: item.ms, stt_ms: item.sttMs || null, conversation_id: item.conversation_id,
      history: item.history || null, house: item.house || null,
    };
    try {
      const r = await this._hass.callWS({ type: "haglo_stimme/feedback", entry });
      div.querySelector(".rate").innerHTML = `<span class="${verdict === "richtig" ? "ok" : "bad"}">${verdict === "richtig" ? "Richtig" : "Falsch"} gespeichert</span>`;
      div.querySelector(".fix").classList.remove("open");
      this.shadowRoot.getElementById("count").textContent = `${r.count} Bewertungen gespeichert`;
    } catch (e) {
      this.setStatus(`Speichern ging nicht: ${esc(errText(e))}`, true);
    }
  }

  async say(text) {
    const p = this.pipelines.find((x) => x.id === this.pipelineId);
    if (!p?.tts_engine) { this.setStatus("Keine Sprachausgabe im gewählten Assistenten.", true); return; }
    try {
      const r = await this._hass.callApi("POST", "tts_get_url", { engine_id: p.tts_engine, message: text, language: p.tts_language || p.language, options: p.tts_voice ? { voice: p.tts_voice } : undefined });
      new Audio(r.url).play();
    } catch (e) {
      this.setStatus(`Vorlesen ging nicht: ${esc(errText(e))}`, true);
    }
  }

  async download() {
    const r = await this._hass.callWS({ type: "haglo_stimme/feedback_list", all: true });
    const blob = new Blob([r.rows.map((x) => JSON.stringify(x)).join("\n") + "\n"], { type: "application/x-ndjson" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `haglo-stimme-bewertungen-${new Date().toISOString().slice(0, 10)}.jsonl`;
    a.click();
  }
}

customElements.define("haglo-stimme-panel", HagloStimmePanel);
