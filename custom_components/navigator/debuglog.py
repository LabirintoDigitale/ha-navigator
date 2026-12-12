"""Registro dettagliato di Navigator (debug): solo se acceso dalle opzioni dell'integrazione (amministratore).

Spento non fa niente: nessun file, nessuna memoria, e il pannello (anche nell'app NaviHA) non manda niente.
Acceso scrive in <config>/navigator_logs/navigator-AAAA-MM-GG.log un file al giorno; si tengono 4 giorni, i più vecchi
si cancellano. Ci finiscono le righe del pannello (add-on, lettore, guida, messaggi, errori) e quelle del backend.
"""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

DATA = "navigator_debuglog"
KEEP_DAYS = 4
MAX_DAY_BYTES = 50 * 1024 * 1024  # tetto per giorno: un errore che si ripete all'infinito non riempie il disco


class _Handler(logging.Handler):
    """Righe del logger di Navigator (avvisi ed errori del backend) anche nel registro dettagliato."""

    def __init__(self, dl: DebugLog) -> None:
        super().__init__(logging.INFO)
        self._dl = dl

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._dl.add("ha", f"{record.levelname} {record.name.split('.')[-1]}: {record.getMessage()}")
        except Exception:  # noqa: BLE001 - il registro non deve mai far fallire chi scrive
            pass


class DebugLog:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.dir = hass.config.path("navigator_logs")
        self.buf: list[str] = []
        self._unsub = None
        self._handler: _Handler | None = None
        self.app_seen = 0.0  # ultima volta che l'app NaviHA aperta si è fatta sentire (righe o segnale ogni 10 s)

    def app_open(self) -> bool:
        """L'app NaviHA è aperta adesso (si è fatta sentire nell'ultimo minuto)? Solo allora si registra il backend."""
        return time.time() - self.app_seen < 60

    @callback
    def start(self) -> None:
        self._handler = _Handler(self)
        logging.getLogger("custom_components.navigator").addHandler(self._handler)
        self._unsub = async_track_time_interval(self.hass, self._flush, timedelta(seconds=5))
        self.add("ha", "registro dettagliato acceso (scrive solo mentre l'app NaviHA è aperta)", force=True)

    async def stop(self) -> None:
        if self._handler:
            logging.getLogger("custom_components.navigator").removeHandler(self._handler)
            self._handler = None
        if self._unsub:
            self._unsub()
            self._unsub = None
        self.add("ha", "registro dettagliato spento", force=True)
        await self._flush()

    @callback
    def add(self, src: str, msg: str, force: bool = False) -> None:
        # app NaviHA chiusa: non si registra niente, anche con il registro acceso (le righe dell'app arrivano con force)
        if not force and not self.app_open():
            return
        t = time.time()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"
        self.buf.append(f"{stamp} [{src}] {str(msg)[:2000]}")
        if len(self.buf) > 20000:  # scrittura bloccata (disco?): si tengono solo le ultime
            del self.buf[:-20000]

    async def _flush(self, _now=None) -> None:
        if not self.buf:
            return
        lines, self.buf = self.buf, []
        await self.hass.async_add_executor_job(self._write, lines)

    def _write(self, lines: list[str]) -> None:
        os.makedirs(self.dir, exist_ok=True)
        today = datetime.now().date()
        path = os.path.join(self.dir, f"navigator-{today.isoformat()}.log")
        try:
            if os.path.exists(path) and os.path.getsize(path) > MAX_DAY_BYTES:
                return
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        # via i giorni più vecchi di 4 (oggi compreso)
        oldest = today - timedelta(days=KEEP_DAYS - 1)
        for name in os.listdir(self.dir):
            if name.startswith("navigator-") and name.endswith(".log"):
                try:
                    if datetime.strptime(name[10:20], "%Y-%m-%d").date() < oldest:
                        os.remove(os.path.join(self.dir, name))
                except (ValueError, OSError):
                    pass

    def files(self) -> list[dict]:
        try:
            names = sorted((n for n in os.listdir(self.dir) if n.startswith("navigator-") and n.endswith(".log")),
                           reverse=True)
        except OSError:
            return []
        return [{"name": n, "size": os.path.getsize(os.path.join(self.dir, n))} for n in names]

    def path(self, name: str) -> str | None:
        if "/" in name or "\\" in name or not (name.startswith("navigator-") and name.endswith(".log")):
            return None
        p = os.path.join(self.dir, name)
        return p if os.path.isfile(p) else None


class LogView(HomeAssistantView):
    """Scarica un giorno del registro (solo amministratori; il pannello usa un indirizzo firmato)."""

    url = "/api/navigator/log/{name}"
    name = "api:navigator:log"
    requires_auth = True

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        hass = request.app["hass"]
        user = request.get("hass_user")
        if user is None or not user.is_admin:
            return web.Response(status=403)
        dl = get(hass)
        if dl is not None:
            await dl._flush()  # le ultime righe ancora in memoria
        path = (dl or DebugLog(hass)).path(name)
        if not path:
            return web.Response(status=404)
        # nome con l'ora dello scarico (navigator-2026-12-08-1614.log): scaricato più volte nello stesso giorno, sul
        # telefono non si confonde con la copia di prima (che aveva lo stesso nome)
        fname = f"{name[:-4]}-{time.strftime('%H%M')}.log"
        return web.FileResponse(path, headers={"Content-Type": "text/plain; charset=utf-8",
                                               "Content-Disposition": f'attachment; filename="{fname}"'})


def get(hass: HomeAssistant) -> DebugLog | None:
    """Il registro se acceso, altrimenti None (chi scrive non fa niente)."""
    return hass.data.get(DATA)


@callback
def log(hass: HomeAssistant, src: str, msg: str) -> None:
    """Riga nel registro dettagliato; spento non fa niente."""
    dl = hass.data.get(DATA)
    if dl is not None:
        dl.add(src, msg)


# ---------------------------------------------------------------- accesso remoto ai registri (assistenza)
# Spento di base. Acceso dal pannello (solo amministratori) per un tempo scelto (1, 3 o 7 giorni): si crea una chiave
# lunga e casuale; con quella, e solo in lettura, si possono elencare e scaricare i file del registro da
#   GET /api/navigator/remote-log            (elenco, JSON)
#   GET /api/navigator/remote-log/<nome>     (un giorno del registro, testo)
# con l'intestazione "X-Navigator-Key: <chiave>". Scaduto il tempo o spento, la chiave non vale più. Dopo 5 chiavi
# sbagliate in 10 minuti ogni richiesta viene rifiutata per 10 minuti. Nient'altro di Home Assistant è raggiungibile.
REMOTE_KEY = "navigator_remote_log"
_FAILS: list[float] = []


async def remote_load(hass: HomeAssistant) -> dict:
    from homeassistant.helpers.storage import Store

    st = hass.data.get(REMOTE_KEY)
    if st is None:
        store = Store(hass, 1, "navigator_remote_log")
        data = await store.async_load() or {}
        st = {"store": store, "data": data}
        hass.data[REMOTE_KEY] = st
    return st


async def remote_set(hass: HomeAssistant, on: bool, days: int) -> dict:
    import secrets

    st = await remote_load(hass)
    if on:
        st["data"] = {"key": secrets.token_urlsafe(32), "until": time.time() + max(1, min(7, days)) * 86400}
    else:
        st["data"] = {}
    await st["store"].async_save(st["data"])
    return st["data"]


def _remote_ok(hass: HomeAssistant, request: web.Request) -> web.Response | None:
    """None se la chiave va bene, altrimenti la risposta di rifiuto."""
    import hmac

    now = time.time()
    while _FAILS and now - _FAILS[0] > 600:
        _FAILS.pop(0)
    if len(_FAILS) >= 5:
        return web.Response(status=429, text="troppi tentativi, riprova fra 10 minuti")
    st = hass.data.get(REMOTE_KEY) or {}
    d = st.get("data") or {}
    key = request.headers.get("X-Navigator-Key", "")
    if not d.get("key") or now > d.get("until", 0):
        return web.Response(status=403, text="accesso remoto spento")
    if not key or not hmac.compare_digest(key, d["key"]):
        _FAILS.append(now)
        return web.Response(status=401, text="chiave sbagliata")
    return None


class RemoteLogView(HomeAssistantView):
    """Registro dettagliato in sola lettura con la chiave dell'accesso remoto (vedi sopra)."""

    url = "/api/navigator/remote-log"
    extra_urls = ["/api/navigator/remote-log/{name}"]
    name = "api:navigator:remote-log"
    requires_auth = False
    cors_allowed = False

    async def get(self, request: web.Request, name: str | None = None) -> web.StreamResponse:
        hass = request.app["hass"]
        name = name or request.match_info.get("name")
        await remote_load(hass)
        bad = _remote_ok(hass, request)
        if bad is not None:
            return bad
        dl = get(hass)
        if dl is not None:
            await dl._flush()
        dl = dl or DebugLog(hass)
        if not name:
            files = await hass.async_add_executor_job(dl.files)
            return web.json_response({"enabled": get(hass) is not None, "files": files,
                                      "until": hass.data[REMOTE_KEY]["data"].get("until")})
        path = dl.path(name)
        if not path:
            return web.Response(status=404)
        return web.FileResponse(path, headers={"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"})
