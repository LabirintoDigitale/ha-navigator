"""Lettori NaviHA: ogni telefono con l'app NaviHA diventa un lettore di Home Assistant (media_player), così Music
Assistant (o chiunque) può farci suonare la musica. Home Assistant passa i comandi al pannello aperto nell'app
(websocket) e fa da ponte per il flusso audio (/api/navigator/stream/<codice>), così si sente anche fuori casa."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================

from __future__ import annotations

import os
import re
import secrets
import time
import unicodedata
from collections.abc import Callable
from typing import Any

import aiohttp
from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN

SIGNAL = "navigator_player_changed"
AUDIO_EXT = (".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".wma", ".alac", ".aiff", ".ape")
STREAMS_MAX = 40


class Players:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = Store(hass, 1, "navigator.players")
        self.players: dict[str, dict[str, Any]] = {}  # id -> {"name"}
        self.subs: dict[str, dict[int, Callable[[dict], None]]] = {}  # id -> {n: invia evento}
        self.states: dict[str, dict[str, Any]] = {}  # id -> ultimo stato mandato dall'app
        self.streams: dict[str, str] = {}  # codice -> indirizzo vero del flusso
        self.files: dict[str, str] = {}  # codice -> percorso vero del file (musica del NAS)
        self._salt = secrets.token_hex(8)
        self.queues: dict[str, list[dict]] = {}  # lettore -> brani nell'ordine mandato a Music Assistant [{id, title}]
        self._fidx: tuple[float, list] | None = None
        self.add_entities: Callable | None = None
        self.entities: dict[str, Any] = {}
        self._seq = 0
        self._n = 0
        self._bases_c: tuple[float, list[str]] | None = None
        self._last_base: str | None = None

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.players = {k: v for k, v in (data.get("players") or {}).items() if isinstance(v, dict)}

    @staticmethod
    def full_name(name: str, user: str | None) -> str:
        """Nome del lettore "App - utente - telefono" (es. "NaviHA - Luca - SM-S918B"): l'app manda "App telefono",
        l'utente è quello di Home Assistant collegato, così due telefoni uguali di persone diverse si distinguono."""
        name = " ".join(name.split())
        if " - " in name:
            return name[:60]
        app, _, model = name.partition(" ")
        user = " ".join((user or "").split())
        return " - ".join(x for x in (app, user, model) if x)[:60]

    @callback
    def make_entity(self, pid: str) -> None:
        if pid in self.entities or self.add_entities is None:
            return
        from .media_player import NaviHAPlayer

        ent = NaviHAPlayer(self, pid)
        self.entities[pid] = ent
        self.add_entities([ent])

    async def register(self, pid: str, name: str, old_name: str | None = None) -> None:
        # stesso telefono registrato due volte (vecchia app con codice casuale, prima di quello fisso del telefono):
        # via il doppione con lo stesso nome (anche quello vecchio "App telefono", senza utente). Solo i codici casuali vecchi: due telefoni uguali hanno lo stesso
        # modello (e magari lo stesso utente) ma codici fissi diversi, e restano entrambi.
        dup = [k for k, v in self.players.items()
               if k != pid and v.get("name") in (name, old_name) and re.fullmatch(r"[a-z]+_[0-9a-f]{10}", k)]
        if dup:
            from homeassistant.helpers import entity_registry as er

            reg = er.async_get(self.hass)
            for k in dup:
                self.players.pop(k, None)
                ent = self.entities.pop(k, None)
                eid = reg.async_get_entity_id("media_player", DOMAIN, f"player_{k}")
                if eid:
                    reg.async_remove(eid)
                elif ent is not None:
                    await ent.async_remove()
            await self._store.async_save({"players": self.players})
        old = self.players.get(pid)
        if not old or old.get("name") != name:
            self.players[pid] = {"name": name}
            await self._store.async_save({"players": self.players})
        self.make_entity(pid)
        if old and old.get("name") != name:
            async_dispatcher_send(self.hass, SIGNAL, pid)

    @callback
    def subscribe(self, pid: str, send: Callable[[dict], None]) -> Callable[[], None]:
        self._n += 1
        n = self._n
        self.subs.setdefault(pid, {})[n] = send
        async_dispatcher_send(self.hass, SIGNAL, pid)

        @callback
        def unsub() -> None:
            self.subs.get(pid, {}).pop(n, None)
            async_dispatcher_send(self.hass, SIGNAL, pid)

        return unsub

    def online(self, pid: str) -> bool:
        return bool(self.subs.get(pid))

    @callback
    def send(self, pid: str, cmd: dict) -> bool:
        """Comando all'app (tutte le sue pagine aperte; l'app esegue una volta sola ogni numero)."""
        self._seq += 1
        cmd = {**cmd, "seq": f"{int(time.time())}-{self._seq}"}
        subs = list(self.subs.get(pid, {}).values())
        for s in subs:
            s(cmd)
        return bool(subs)

    @callback
    def set_state(self, pid: str, st: dict) -> None:
        old = self.states.get(pid, {})
        new = {**old, **st}
        same = all(old.get(k) == new.get(k) for k in ("state", "volume", "duration"))
        if same and abs((new.get("position") or 0) - (old.get("position") or 0)) < 10:
            return  # niente di nuovo: non si riscrive lo stato (meno aggiornamenti a chi lo segue, es. Music Assistant)
        self.states[pid] = {**new, "_t": time.time()}
        if old.get("state") != new.get("state"):
            from . import debuglog

            debuglog.log(self.hass, f"lettore {pid}", f"stato {old.get('state')} → {new.get('state')} "
                         f"(posizione {new.get('position')}, durata {new.get('duration')})")
        async_dispatcher_send(self.hass, SIGNAL, pid)

    def stream_path(self, url: str) -> str:
        """Indirizzo del ponte per un flusso audio: un codice casuale al posto dell'indirizzo (anche di casa)."""
        code = secrets.token_hex(16)
        self.streams[code] = url
        while len(self.streams) > STREAMS_MAX:
            self.streams.pop(next(iter(self.streams)))
        return f"/api/navigator/stream/{code}"

    # --- brano suonato servito come FILE INTERO del NAS (non lo stream a contagocce di Music Assistant) ---
    # Così il telefono può scaricarsi tutto il brano in anticipo (Content-Length + salti) e le gallerie non lo
    # interrompono. Vale solo per i file della libreria (provider "filesystem" di Music Assistant), non per le radio.
    def music_roots(self) -> list[str]:
        """Cartelle dove può stare la musica: le cartelle media di Home Assistant (media_dirs) e /media, dove finiscono
        anche i dischi di rete aggiunti da Impostazioni → Sistema → Archiviazione (/media/<nome>)."""
        roots = list(self.hass.config.media_dirs.values())
        if "/media" not in roots:
            roots.append("/media")
        return [r for r in roots if os.path.isdir(r)]

    def _bases(self) -> list[str]:
        """Punti da cui può partire il percorso di Music Assistant: le cartelle della musica e le loro sottocartelle
        fino a due livelli (es. /media/<disco di rete>/<cartella condivisa>), qualunque nome abbiano. Ricordati 10
        minuti, per non rileggere i dischi di rete a ogni brano."""
        now = time.time()
        if self._bases_c and now - self._bases_c[0] < 600:
            return self._bases_c[1]
        bases: list[str] = []
        level = self.music_roots()
        for _ in range(3):
            bases += level
            nxt: list[str] = []
            for d in level:
                try:
                    nxt += [e.path for e in os.scandir(d) if e.is_dir() and not e.name.startswith(".")]
                except OSError:
                    pass
            level = nxt[:400]  # a questa profondità non ha senso guardare migliaia di cartelle
        self._bases_c = (now, bases)
        return bases

    def resolve_file(self, item_id: str) -> str | None:
        """Percorso assoluto del file che Music Assistant sta suonando (item_id = percorso relativo alla cartella
        condivisa configurata in Music Assistant): si cerca sotto le cartelle della musica di Home Assistant, anche
        un paio di livelli più in basso, con qualunque nome sia stato montato il disco."""
        item_id = (item_id or "").lstrip("/")
        if not item_id or ".." in item_id.split("/"):
            return None
        reals = [os.path.realpath(r) for r in self.music_roots()]
        bases = self._bases()
        if self._last_base in bases:  # di solito i brani stanno tutti sotto la stessa cartella: la si prova per prima
            bases = [self._last_base] + [b for b in bases if b != self._last_base]
        # stesso nome scritto in modi diversi: lettere accentate composte o scomposte (NFC/NFD, es. file copiati da un
        # Mac) e maiuscole/minuscole diverse fra il percorso di Music Assistant e il disco visto da Home Assistant.
        # Prima il percorso esatto ovunque (veloce), poi la ricerca tollerante.
        variants = list(dict.fromkeys(unicodedata.normalize(f, item_id) for f in ("NFC", "NFD")))
        for loose in (False, True):
            for base in bases:
                for rel in variants[:1] if loose else variants:  # la ricerca tollerante copre già NFC/NFD
                    p = os.path.join(base, rel)
                    if not os.path.isfile(p):
                        p = self._find_loose(base, rel) if loose else None
                    if p:
                        real = os.path.realpath(p)
                        if any(real.startswith(r + os.sep) for r in reals):
                            self._last_base = base
                            return real
        return None

    @staticmethod
    def _find_loose(base: str, rel: str) -> str | None:
        """Cerca rel sotto base un pezzo alla volta, senza badare a maiuscole e a come sono scritti gli accenti."""
        def key(n: str) -> str:
            return unicodedata.normalize("NFC", n).casefold()

        cur = base
        for part in rel.split("/"):
            if not part:
                continue
            p = os.path.join(cur, part)
            if os.path.exists(p):
                cur = p
                continue
            try:
                hit = next((e.path for e in os.scandir(cur) if key(e.name) == key(part)), None)
            except OSError:
                return None
            if not hit:
                return None
            cur = hit
        return cur if os.path.isfile(cur) else None

    def file_path(self, abspath: str) -> str:
        """Indirizzo per servire un file locale: un codice al posto del percorso vero. Sempre lo stesso per lo stesso file
        (finché Home Assistant non si riavvia): così il brano scaricato in anticipo dall'app si ritrova nella sua memoria
        quando parte davvero."""
        import hashlib

        code = hashlib.sha256((self._salt + abspath).encode()).hexdigest()[:32]
        self.files.pop(code, None)
        self.files[code] = abspath
        while len(self.files) > STREAMS_MAX:
            self.files.pop(next(iter(self.files)))
        return f"/api/navigator/file/{code}"

    # --- brani successivi della playlist, scaricati in anticipo dall'app ---
    @staticmethod
    def norm(t: str) -> str:
        return "".join(ch for ch in str(t or "").lower() if ch.isalnum())

    def _file_index(self) -> list[tuple[str, str]]:
        """Elenco dei file audio delle cartelle della musica (percorso, nome normalizzato), ricordato 30 minuti."""
        now = time.time()
        if self._fidx and now - self._fidx[0] < 1800:
            return self._fidx[1]
        out: list[tuple[str, str]] = []
        for root in self.music_roots():
            for dirpath, _dirs, files in os.walk(root):
                for f in files:
                    if f.lower().endswith(AUDIO_EXT):
                        out.append((os.path.join(dirpath, f), self.norm(os.path.splitext(f)[0])))
                        if len(out) > 200_000:
                            break
        self._fidx = (now, out)
        return out

    def resolve_ref(self, ref: str, title: str) -> str | None:
        """File di un brano della playlist: dal suo indirizzo di Music Assistant se contiene il percorso
        (es. "filesystem_smb--abc://track/Artista/Album/brano.mp3"), altrimenti cercando il titolo fra i nomi dei file."""
        from urllib.parse import unquote

        if "://track/" in ref and not ref.startswith("library://"):
            got = self.resolve_file(unquote(ref.split("://track/", 1)[1]))
            if got:
                return got
        # il titolo come lo dà l'elenco può essere "Artista - Titolo" o avere aggiunte fra parentesi: si prova anche così
        import re as _re

        base = _re.sub(r"[\(\[].*?[\)\]]", "", title or "")
        variants = [title, base] + [p for p in _re.split(r"\s+[-–—]\s+", base) if p]
        idx = self._file_index()
        for v in sorted({self.norm(x) for x in variants if x}, key=len, reverse=True):
            if len(v) < 3:
                continue
            hits = [p for p, n in idx if v in n]
            if hits:
                return min(hits, key=len)  # il nome più corto che lo contiene: il più simile
        return None


# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

class StreamProxyView(HomeAssistantView):
    """Ponte per l'audio: Home Assistant legge il flusso (es. dal server di Music Assistant, in casa) e lo passa
    all'app. Senza accesso (il lettore di Android non lo saprebbe dare), ma solo con un codice casuale e recente."""

    url = "/api/navigator/stream/{code}"
    name = "api:navigator:stream"
    requires_auth = False

    async def get(self, request: web.Request, code: str) -> web.StreamResponse:
        hass = request.app["hass"]
        entry = hass.data.get(DOMAIN)
        players: Players | None = getattr(getattr(entry, "runtime_data", None), "players", None)
        src = players.streams.get(code) if players else None
        if not src:
            return web.Response(status=404)
        headers = {"Icy-MetaData": "0"}
        if request.headers.get("Range"):
            headers["Range"] = request.headers["Range"]
        try:
            up = await async_get_clientsession(hass).get(
                src, headers=headers, timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=90))
        except (aiohttp.ClientError, TimeoutError):
            return web.Response(status=502)
        try:
            if up.status not in (200, 206):
                return web.Response(status=up.status)
            out = {"Content-Type": up.headers.get("Content-Type", "audio/mpeg"), "Cache-Control": "no-store"}
            for h in ("Content-Length", "Content-Range", "Accept-Ranges"):
                if up.headers.get(h):
                    out[h] = up.headers[h]
            resp = web.StreamResponse(status=up.status, headers=out)
            await resp.prepare(request)
            try:
                async for chunk in up.content.iter_chunked(32768):
                    await resp.write(chunk)
            except (ConnectionResetError, aiohttp.ClientError, TimeoutError):
                pass
            return resp
        finally:
            up.release()


class FileView(HomeAssistantView):
    """Serve un FILE della musica (NAS/disco) all'app, intero e con i salti (Content-Length + Range). Così il telefono
    si scarica tutto il brano in anticipo e le gallerie non lo interrompono. Senza accesso (il lettore Android non lo
    saprebbe dare), ma solo con un codice casuale e recente, e solo file dentro le cartelle della musica."""

    url = "/api/navigator/file/{code}"
    name = "api:navigator:file"
    requires_auth = False

    async def get(self, request: web.Request, code: str) -> web.StreamResponse:
        hass = request.app["hass"]
        entry = hass.data.get(DOMAIN)
        players: Players | None = getattr(getattr(entry, "runtime_data", None), "players", None)
        path = players.files.get(code) if players else None
        if not path:
            return web.Response(status=404)
        import mimetypes

        real = os.path.realpath(path)
        reals = [os.path.realpath(r) for r in players.music_roots()]
        if not any(real.startswith(r + os.sep) for r in reals) or not os.path.isfile(real):
            return web.Response(status=404)
        ctype = mimetypes.guess_type(real)[0] or "audio/mpeg"
        return web.FileResponse(real, headers={"Content-Type": ctype, "Cache-Control": "no-store"})
