// Navigator senza Home Assistant, per l'app NaviHA.
/* © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
 * https://github.com/LabirintoDigitale/ha-navigator */
//
// Di solito il pannello vive dentro la pagina di Home Assistant, che senza collegamento non parte proprio. L'app NaviHA
// tiene sul telefono una copia dei file del pannello (elenco in offline.json) e, quando il server non risponde, apre
// questa pagina: fa le veci di Home Assistant per il pannello (l'oggetto "hass") con gli ultimi dati salvati, e intanto
// prova a collegarsi. Appena ci riesce il pannello ha i dati veri, anche a guida in corso; poi, senza guida e senza
// nessuno che tocca lo schermo, si torna alla pagina normale di Home Assistant.

window.__navihaOffline = true; // lo legge il pannello

const PANEL_PATH = "/navigator";
const APP = window.NaviHAApp;
const ERR_LOST = 3; // stesso codice di home-assistant-js-websocket (collegamento perso)
const born = Date.now();

// ----------------------------------------------------------------- collegamento (websocket di Home Assistant)

const lost = () => ({ code: ERR_LOST, message: "Senza collegamento a Home Assistant" });

class Conn {
  constructor() {
    this.connected = false;
    this.haVersion = "";
    this._id = 1;
    this._wait = new Map(); // id -> { ok, ko, cb }
    this._subs = new Set(); // iscrizioni da rifare a ogni collegamento
    this._ev = {};
    this._delay = 2000;
    window.addEventListener("online", () => { this._delay = 2000; this.open(); });
  }

  addEventListener(t, f) { (this._ev[t] ||= new Set()).add(f); }

  removeEventListener(t, f) { this._ev[t]?.delete(f); }

  _fire(t) { for (const f of [...(this._ev[t] || [])]) { try { f(this, t); } catch (e) { console.error(e); } } }

  _retry() {
    clearTimeout(this._t);
    this._t = setTimeout(() => this.open(), this._delay);
    this._delay = Math.min(15000, this._delay * 1.5);
  }

  // token nuovo dal refresh token che l'app ha messo in hassTokens
  async _token() {
    const saved = JSON.parse(localStorage.getItem("hassTokens") || "null");
    if (!saved?.refresh_token) throw new Error("nessun accesso salvato");
    if (saved.access_token && saved.expires > Date.now() + 60000) return saved.access_token;
    const ab = new AbortController();
    const tm = setTimeout(() => ab.abort(), 12000);
    try {
      const r = await fetch("/auth/token", { method: "POST", signal: ab.signal, body: new URLSearchParams({
        grant_type: "refresh_token", refresh_token: saved.refresh_token, client_id: saved.clientId || `${location.origin}/` }) });
      if (r.status === 400 || r.status === 403) {
        const j = await r.json().catch(() => null);
        if (j?.error === "invalid_grant") this.denied = true; // accesso revocato: ci pensa l'app (login)
      }
      if (!r.ok) throw new Error(`token: ${r.status}`);
      const t = await r.json();
      localStorage.setItem("hassTokens", JSON.stringify({ ...saved, ...t, expires: Date.now() + t.expires_in * 1000 }));
      return t.access_token;
    } finally { clearTimeout(tm); }
  }

  async open() {
    if (this._ws || this._opening) return;
    this._opening = true;
    clearTimeout(this._t);
    let token = null;
    try { token = await this._token(); } catch (e) { /* server ancora irraggiungibile */ }
    this._opening = false;
    if (this.denied) { goOnline(); return; }
    if (!token) { this._retry(); return; }
    const ws = new WebSocket(`${location.origin.replace(/^http/, "ws")}/api/websocket`);
    this._ws = ws;
    const hang = setTimeout(() => ws.close(), 15000);
    ws.onmessage = (e) => {
      let list;
      try { list = JSON.parse(e.data); } catch (err) { return; }
      for (const m of Array.isArray(list) ? list : [list]) {
        this._seen = Date.now();
        if (m.type === "auth_required") ws.send(JSON.stringify({ type: "auth", access_token: token }));
        else if (m.type === "auth_invalid") {
          try { // il token salvato non va più bene: al prossimo giro se ne chiede uno nuovo
            const s = JSON.parse(localStorage.getItem("hassTokens"));
            localStorage.setItem("hassTokens", JSON.stringify({ ...s, access_token: "", expires: 0 }));
          } catch (err) { /* niente */ }
          ws.close();
        } else if (m.type === "auth_ok") {
          clearTimeout(hang);
          this.haVersion = m.ha_version;
          this._delay = 2000;
          this.connected = true;
          this.since = Date.now();
          for (const s of this._subs) this._subscribe(s).catch(() => { /* si rifà al prossimo collegamento */ });
          this._fire("ready");
        } else this._got(m);
      }
    };
    ws.onclose = () => {
      clearTimeout(hang);
      if (this._ws !== ws) return;
      this._ws = null;
      const was = this.connected;
      this.connected = false;
      const wait = [...this._wait.values()];
      this._wait.clear();
      for (const w of wait) w.ko?.(lost());
      if (was) this._fire("disconnected");
      this._retry();
    };
  }

  // la rete mobile può sparire senza chiudere il collegamento: se tace si prova con un ping, poi si chiude
  watch() {
    setInterval(() => {
      if (!this.connected || Date.now() - this._seen < 20000) return;
      if (Date.now() - this._seen > 35000) {
        const ws = this._ws;
        try { ws.close(); } catch (e) { /* già chiuso */ }
        ws.onclose?.(); // close() aspetta la risposta del server, che non arriverà
        return;
      }
      this.sendMessagePromise({ type: "ping" }).catch(() => { /* chiuso nel frattempo */ });
    }, 5000);
  }

  _got(m) {
    const w = this._wait.get(m.id);
    if (!w) return;
    if (m.type === "event") { w.cb?.(m.event); return; }
    if (m.type !== "result" && m.type !== "pong") return;
    if (!w.cb || m.success === false) this._wait.delete(m.id);
    if (m.success === false) w.ko(m.error);
    else w.ok(m.result);
  }

  _send(msg, cb) {
    if (!this.connected || !this._ws) return Promise.reject(lost());
    const id = ++this._id;
    return new Promise((ok, ko) => {
      this._wait.set(id, { ok: (r) => ok(cb ? id : r), ko, cb });
      this._ws.send(JSON.stringify({ ...msg, id }));
    });
  }

  sendMessagePromise(msg) { return this._send(msg); }

  sendMessage(msg) { this._send(msg).catch(() => { /* senza risposta */ }); }

  async _subscribe(s) { s.id = await this._send(s.msg, s.cb); }

  async subscribeMessage(cb, msg) {
    const s = { cb, msg, id: null };
    if (this.connected) await this._subscribe(s);
    this._subs.add(s);
    return async () => {
      this._subs.delete(s);
      if (s.id == null || !this.connected) return;
      this._wait.delete(s.id);
      await this._send({ type: "unsubscribe_events", subscription: s.id }).catch(() => { /* niente */ });
    };
  }

  subscribeEvents(cb, type) { return this.subscribeMessage(cb, { type: "subscribe_events", ...(type ? { event_type: type } : {}) }); }
}

const conn = new Conn();

// ----------------------------------------------------------------- "hass" per il pannello

// ultimi dati salvati dal pannello (stesso database: vedi "copia per l'app NaviHA" in navigator-panel.js)
function readSnap() {
  return new Promise((ok) => {
    try {
      const r = indexedDB.open("navigator-offline", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("k");
      r.onerror = () => ok(null);
      r.onsuccess = () => {
        const q = r.result.transaction("k").objectStore("k").get("hass");
        q.onsuccess = () => { ok(q.result || null); r.result.close(); };
        q.onerror = () => { ok(null); r.result.close(); };
      };
    } catch (e) { ok(null); }
  });
}

let hass = null;
let panel = null;
let pushT = null;

// il pannello riceve un oggetto nuovo a ogni cambiamento, come fa Home Assistant (al più 4 volte al secondo)
function update(part) {
  hass = { ...hass, ...part };
  if (pushT) return;
  pushT = setTimeout(() => { pushT = null; if (panel) panel.hass = hass; }, 250);
}

// stati nel formato compatto di "subscribe_entities": a = aggiunti, c = cambiati, r = tolti
function applyStates(ev, fresh) {
  const st = fresh ? {} : { ...hass.states };
  const iso = (t) => new Date(t * 1000).toISOString();
  for (const [id, e] of Object.entries(ev.a || {})) {
    st[id] = { entity_id: id, state: e.s, attributes: e.a || {}, last_changed: iso(e.lc), last_updated: iso(e.lu ?? e.lc),
      context: typeof e.c === "string" ? { id: e.c, parent_id: null, user_id: null } : e.c };
  }
  for (const [id, d] of Object.entries(ev.c || {})) {
    const o = st[id];
    if (!o) continue;
    const n = { ...o, attributes: { ...o.attributes } };
    const p = d["+"];
    if (p) {
      if (p.s !== undefined) n.state = p.s;
      Object.assign(n.attributes, p.a);
      if (p.lc !== undefined) n.last_changed = n.last_updated = iso(p.lc);
      else if (p.lu !== undefined) n.last_updated = iso(p.lu);
    }
    for (const k of d["-"]?.a || []) delete n.attributes[k];
    st[id] = n;
  }
  for (const id of ev.r || []) delete st[id];
  update({ states: st });
}

async function sync() {
  const ask = (type) => conn.sendMessagePromise({ type }).catch(() => null);
  const [config, user, panels, services] = await Promise.all([ask("get_config"), ask("auth/current_user"), ask("get_panels"), ask("get_services")]);
  update({ connected: true, ...(config ? { config } : {}), ...(user ? { user } : {}), ...(panels ? { panels } : {}), ...(services ? { services } : {}) });
}

function makeHass(s) {
  const callWS = (msg) => conn.sendMessagePromise(msg);
  return {
    connection: conn, connected: false,
    states: s?.states || {}, services: s?.services || {}, panels: s?.panels || {}, entities: {}, devices: {}, areas: {},
    config: s?.config || { latitude: 42.5, longitude: 12.5, location_name: "Casa", components: [] },
    user: s?.user || { id: "", name: "", is_admin: false },
    themes: { darkMode: !!s?.dark }, language: s?.language || "it", locale: s?.locale || { language: "it" },
    auth: { data: { hassUrl: location.origin } },
    hassUrl: (p = "") => new URL(p, location.origin).toString(),
    localize: (k) => k,
    callWS,
    sendWS: (msg) => conn.sendMessage(msg),
    callService: (domain, service, data = {}, target) =>
      callWS({ type: "call_service", domain, service, service_data: data, ...(target ? { target } : {}) }),
  };
}

// ----------------------------------------------------------------- avviso e ritorno alla pagina normale

let pill = null;
function say(text, ms) {
  pill?.remove();
  const el = document.createElement("div");
  el.id = "stato";
  el.textContent = text;
  document.body.append(el);
  pill = el;
  setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 600); }, ms);
}

let leaving = false;
function goOnline() {
  if (leaving) return;
  leaving = true;
  setTimeout(() => { leaving = false; }, 30000); // non riuscito: più tardi si riprova
  // aperta da un po': tornando alla pagina normale la musica non deve ripartire da sola (vedi _musicAutoStart)
  if (Date.now() - born > 180000) { try { localStorage.setItem("navigator-panel-state-musauto", String(Date.now())); } catch (e) { /* niente */ } }
  if (typeof APP?.goOnline === "function") APP.goOnline();
  else location.replace(PANEL_PATH);
}

let touched = 0;
for (const t of ["pointerdown", "keydown", "wheel"]) window.addEventListener(t, () => { touched = Date.now(); }, true);

function maybeBack() {
  const now = Date.now();
  if (!conn.connected || now - conn.since < 5000 || now - touched < 15000 || document.hidden) return;
  if (!panel || panel._nav || panel._offBusy?.()) return; // in guida si resta qui: il collegamento c'è già
  goOnline();
}

(async () => {
  const snap = await readSnap();
  for (const [k, v] of Object.entries(snap?.css || {})) if (v) document.documentElement.style.setProperty(k, v);
  hass = makeHass(snap);
  await import("./navigator-panel.js");
  panel = document.createElement("navigator-panel");
  panel.narrow = window.innerWidth < 870;
  panel.hass = hass;
  document.body.append(panel);
  conn.addEventListener("ready", () => { sync(); });
  conn.addEventListener("disconnected", () => update({ connected: false }));
  let first = false;
  conn.addEventListener("ready", () => { first = true; }); // il primo messaggio dopo il collegamento ha tutti gli stati
  conn.subscribeMessage((ev) => { applyStates(ev, first); first = false; }, { type: "subscribe_entities" });
  conn.watch();
  conn.open();
  setTimeout(() => { if (!conn.connected) say("📵 Home Assistant non raggiungibile: uso i dati salvati", 7000); }, 1500);
  setInterval(maybeBack, 2000);
})();
