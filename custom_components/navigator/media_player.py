"""Lettore di Home Assistant per ogni telefono con l'app NaviHA (vedi players.py)."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

_LOGGER = logging.getLogger(__name__)

import yarl

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    BrowseMedia,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    async_process_play_media_url,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.network import is_hass_url

from .const import DOMAIN
from .players import SIGNAL, Players


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    players: Players = entry.runtime_data.players
    players.add_entities = async_add_entities
    # via i lettori NaviHA rimasti da prove vecchie (non più fra quelli registrati)
    from homeassistant.helpers import entity_registry as er

    reg = er.async_get(hass)
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        if e.domain == "media_player" and e.unique_id.startswith("player_") and e.unique_id[7:] not in players.players:
            reg.async_remove(e.entity_id)
    for pid in list(players.players):
        players.make_entity(pid)


# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

# rev ld-c6069ccbac69
class NaviHAPlayer(MediaPlayerEntity):
    _attr_should_poll = False
    _attr_has_entity_name = False
    _attr_media_content_type = MediaType.MUSIC
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(self, players: Players, pid: str) -> None:
        self._p = players
        self._pid = pid
        self._meta: dict[str, Any] = {}
        self._ma_logged = False
        self._play_task = None
        self._active_ma = None
        self._want = ""  # ultimo play_media chiesto (indirizzo di ripiego: lo stream di Music Assistant)
        self._sent = False  # quel brano è arrivato all'app? (se no, "play" lo rimanda invece di riprendere il vecchio)
        self._starting = 0.0  # ora dell'ultimo comando play all'app, finché il brano non parte davvero
        self._fails = 0  # brani di fila che non sono partiti (file mancante): si saltano, ma non all'infinito
        self._played = False  # il brano attuale ha suonato davvero (per riconoscerne la fine)
        self._stopped = False  # fermato apposta (stop): a fine brano non si passa al successivo
        self._nplay = 0  # quante play_media sono arrivate (per sapere se Music Assistant è già passato avanti)
        self._offline: dict[str, float] = {}  # brani che l'app ha suonato da sola senza rete -> ora (da non ripetere)
        self._skips = 0  # brani di fila saltati perché già suonati senza rete
        self._refill_t = 0.0  # ultima ricarica della coda chiesta dall'app
        self._attr_unique_id = f"player_{pid}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, "navigator")})

    @property
    def name(self) -> str:
        return self._p.players.get(self._pid, {}).get("name") or "NaviHA"

    async def async_added_to_hass(self) -> None:
        @callback
        def _changed(pid: str) -> None:
            if pid == self._pid:
                self._check_start()
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL, _changed))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"naviha_id": self._pid}  # per riconoscere nel pannello il lettore di questo telefono

    @property
    def _st(self) -> dict[str, Any]:
        return self._p.states.get(self._pid, {})

    @property
    def available(self) -> bool:
        return self._p.online(self._pid)

    @property
    def state(self) -> MediaPlayerState:
        s = self._st.get("state")
        return {"playing": MediaPlayerState.PLAYING, "paused": MediaPlayerState.PAUSED,
                "buffering": MediaPlayerState.BUFFERING}.get(s, MediaPlayerState.IDLE)

    @property
    def volume_level(self) -> float | None:
        v = self._st.get("volume")
        return float(v) if isinstance(v, (int, float)) else None

    @property
    def media_title(self) -> str | None:
        return self._meta.get("title") or None

    @property
    def media_artist(self) -> str | None:
        return self._meta.get("artist") or None

    @property
    def media_album_name(self) -> str | None:
        return self._meta.get("album") or None

    @property
    def media_image_url(self) -> str | None:
        return self._meta.get("image") or None

    @property
    def media_duration(self) -> int | None:
        d = self._st.get("duration")
        return int(d) if isinstance(d, (int, float)) and d > 0 else None

    @property
    def media_position(self) -> int | None:
        p = self._st.get("position")
        return int(p) if isinstance(p, (int, float)) else None

    @property
    def media_position_updated_at(self):
        from homeassistant.util import dt as dt_util

        t = self._st.get("_t")
        return dt_util.utc_from_timestamp(t) if t else None

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        if media_source.is_media_source_id(media_id):
            item = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
            media_id = item.url
        # indirizzi di Home Assistant (firmati) li apre l'app così come sono; tutti gli altri (es. il server di Music
        # Assistant in casa) passano dal ponte di Navigator, che li rende raggiungibili anche fuori casa
        url = async_process_play_media_url(self.hass, media_id, allow_relative_url=True)
        if url.startswith("/"):
            path = url
        elif is_hass_url(self.hass, url):
            path = str(yarl.URL(url).relative())
        else:
            path = self._p.stream_path(url)
        extra = kwargs.get("extra") or {}
        md = extra.get("metadata") if isinstance(extra.get("metadata"), dict) else {}
        self._meta = {
            "title": md.get("title") or md.get("name") or "",
            "artist": md.get("artist") or (", ".join(md["artists"]) if isinstance(md.get("artists"), list) else ""),
            "album": md.get("album") or md.get("albumName") or "",
            "image": md.get("imageUrl") or md.get("image_url") or md.get("thumb") or "",
        }
        # Il brano di libreria si manda all'app come FILE INTERO (non lo stream a contagocce di Music Assistant), così il
        # telefono lo scarica in anticipo e una galleria non lo interrompe. Ma Music Assistant popola la coda SUBITO DOPO
        # questa chiamata: si risolve in un piccolo task (ritenta per ~2 s) e si manda UN SOLO comando play (il file se è
        # di libreria, altrimenti lo stream). La radio parte subito; un file di libreria dopo un attimo.
        self._dlog("play_media %r (%s)", self._meta.get("title"), url[:80])
        self._want = path
        self._sent = False
        self._starting = 0.0
        self._played = False
        self._stopped = False
        self._nplay += 1
        self._p.set_state(self._pid, {"state": "buffering", "position": 0})
        self._start_play(path)

    def _start_play(self, path: str) -> None:
        if self._play_task and not self._play_task.done():
            self._play_task.cancel()
        self._play_task = self.hass.async_create_task(self._send_play(path))

    async def _send_play(self, fallback: str) -> None:
        # Se il file non si trova fra le cartelle di Home Assistant NON si salta il brano: Music Assistant lo ha
        # trovato (ha i dettagli dello stream), quindi lo si suona dal suo stream. Un brano che davvero non parte
        # (errore dell'app) si salta dopo, in _check_start.
        url = fallback
        try:
            for _ in range(10):
                kind, got = await self._resolve_file()
                if kind == "file" and got:
                    url = got
                    break
                if kind == "other":  # radio, provider non-file o file non trovato qui: stream di Music Assistant
                    break
                await asyncio.sleep(0.3)  # coda non ancora pronta (o ancora sul brano precedente): si riprova
            else:
                self._dlog("coda di Music Assistant mai pronta su %r, uso lo stream",
                                self._meta.get("title"))
        except asyncio.CancelledError:
            return
        if url in self._offline and time.time() - self._offline[url] < 3 * 3600 and self._skips < 12 \
                and self._active_ma:
            # l'app l'ha già suonato da sola in galleria: Music Assistant era rimasto indietro, si passa oltre
            self._offline.pop(url, None)
            self._skips += 1
            self._dlog("%r già suonato senza rete, salto al successivo", self._meta.get("title"))
            await self.hass.services.async_call(
                "media_player", "media_next_track", {"entity_id": self._active_ma}, blocking=False)
            return
        self._skips = 0
        self._dlog("all'app %r → %s", self._meta.get("title"),
                        "file" if url.startswith("/api/navigator/file/") else "stream")
        self._sent = True
        self._starting = time.time()
        self._p.send(self._pid, {"cmd": "play", "url": url, **{k: v for k, v in self._meta.items() if v}})
        if url.startswith("/api/navigator/file/"):
            self.hass.async_create_task(self._prefetch_next())

    @callback
    def app_sync(self, title: str, ready: int, paths: list[str]) -> None:
        """Notizie dall'app (a ogni ricollegamento e quando cambia qualcosa): i brani suonati da sola senza rete si
        ricordano per saltarli; se è andata avanti da sola (titolo diverso da quello mandato) e ha pochi brani pronti,
        appena torna la rete le si manda subito la coda dopo il brano che sta suonando, prima della galleria seguente."""
        now = time.time()
        for p in paths:
            if p not in self._offline:
                self._offline[p] = now
        for p in [k for k, t in self._offline.items() if now - t > 3 * 3600]:
            self._offline.pop(p, None)
        mine = self._p.norm(self._meta.get("title"))
        if title and self._p.norm(title) != mine and ready < 3 and now - self._refill_t > 45:
            self._refill_t = now
            self._dlog("l'app è andata avanti da sola fino a %r (%d brani pronti): ricarico la coda", title, ready)
            self.hass.async_create_task(self._prefetch_next(title))

    async def _prefetch_next(self, title: str | None = None) -> None:
        """I 4 brani dopo quello attuale nella playlist (nell'ordine che il pannello ha mandato a Music Assistant, anche
        casuale): l'app li scarica in anticipo, così partono subito e suonano anche in gallerie lunghe o senza rete
        (4 brani: circa 15 minuti). Si saltano quelli che l'app ha già suonato da sola."""
        q = self._p.queues.get(self._pid) or []
        want = self._p.norm(title or self._meta.get("title"))
        if not q or not want:
            self._dlog("brani successivi: %s", "nessun elenco di brani dal pannello (scegli un brano o una playlist "
                       "dall'elenco della musica)" if not q else "titolo del brano attuale sconosciuto")
            return
        idx = next((i for i, x in enumerate(q) if self._p.norm(x.get("title")) == want), None)
        if idx is None:
            idx = next((i for i, x in enumerate(q) if want in self._p.norm(x.get("title")) or
                        (self._p.norm(x.get("title")) and self._p.norm(x.get("title")) in want)), None)
        if idx is None:
            self._dlog("brani successivi: %r non trovato nell'elenco della playlist", self._meta.get("title"))
            return
        urls, names = [], []
        for x in q[idx + 1: idx + 13]:
            if len(urls) >= 4:
                break
            real = await self.hass.async_add_executor_job(self._p.resolve_ref, x.get("id") or "", x.get("title") or "")
            if real:
                fp = self._p.file_path(real)
                if fp in self._offline:
                    continue
                urls.append(fp)
                names.append(x.get("title"))
            else:
                self._dlog("brano successivo %r (%s): file non trovato nelle cartelle della musica", x.get("title"), x.get("id"))
        self._dlog("brani successivi da scaricare: %s", names or "nessuno trovato")
        if urls:  # con i titoli: senza rete l'app li mostra quando li fa partire da sola
            self._p.send(self._pid, {"cmd": "prefetch", "urls": urls, "titles": names})

    @callback
    def _check_start(self) -> None:
        """Brano mandato all'app che non parte (l'app torna ferma senza aver mai suonato: file mancante o rifiutato):
        si dice a Music Assistant di passare al successivo, invece di restare fermi. Al massimo 5 di fila."""
        s = self._st.get("state")
        if s == "playing":
            self._played = True
        elif s == "idle" and self._played and not self._starting:
            self._played = False
            self._track_ended()
        if not self._starting:
            return
        if s == "playing":
            self._starting = 0.0
            self._fails = 0
            return
        if s != "idle" or time.time() - self._starting < 1.5:
            return
        self._starting = 0.0
        self._fails += 1
        if self._fails > 5 or not self._active_ma:
            _LOGGER.warning("Navigator: brano non partito, troppi di fila: mi fermo")
            return
        self._dlog("brano non partito (%r), passo al successivo", self._meta.get("title"))
        self.hass.async_create_task(self.hass.services.async_call(
            "media_player", "media_next_track", {"entity_id": self._active_ma}, blocking=False))

    def _dlog(self, fmt: str, *args: Any) -> None:
        """Riga nel registro dettagliato di Navigator (solo se acceso dalle opzioni; spento non fa niente)."""
        from . import debuglog

        if debuglog.get(self.hass) is not None:
            debuglog.log(self.hass, f"lettore {self._pid}", fmt % args if args else fmt)

    @staticmethod
    def _norm(t: Any) -> str:
        return "".join(ch for ch in str(t or "").lower() if ch.isalnum())

    def _ma_entities(self) -> list[str]:
        """Le entità di Music Assistant che corrispondono a questo lettore: MA lo espone con lo stesso nome più un
        suffisso, e possono essercene più d'una (doppioni: _2, _3…); solo una ha la coda attiva."""
        from homeassistant.helpers import entity_registry as er

        reg = er.async_get(self.hass)
        ma_ents = [e.entity_id for e in reg.entities.values()
                   if e.platform == "music_assistant" and e.domain == "media_player"]
        mybase = self.entity_id.split(".", 1)[-1]
        cands = [e for e in ma_ents if e.split(".", 1)[-1].startswith(mybase)]
        if not self._ma_logged:
            self._ma_logged = True
            self._dlog("nostra=%s candidati MA=%s (su %s)", self.entity_id, cands, ma_ents)
        return cands

    async def _resolve_file(self) -> tuple[str, str | None]:
        """Ritorna ("file", url) se il brano è un file di libreria servibile, ("other", None) se è radio/non-file o un
        file che qui non si trova (si usa lo stream di Music Assistant), ("empty", None) se la coda non è ancora pronta
        o è ancora sul brano precedente (si può ritentare)."""
        cands = self._ma_entities()
        if not cands:
            return ("other", None)
        want = self._norm(self._meta.get("title"))
        for target in cands:
            try:
                resp = await self.hass.services.async_call(
                    "music_assistant", "get_queue", {"entity_id": target}, blocking=True, return_response=True)
            except Exception:  # noqa: BLE001 - "No active queue found" sui doppioni non attivi: si prova il prossimo
                continue
            q = (resp or {}).get(target) or next(iter((resp or {}).values()), {}) or {}
            ci = q.get("current_item") or {}
            sd = ci.get("stream_details") or {}
            item_id = str(sd.get("item_id") or "")
            prov = str(sd.get("provider") or "")
            self._active_ma = target
            if not item_id and not prov:
                continue  # coda c'è ma non ancora pronta: si riprova
            # la coda deve essere sul brano richiesto: altrimenti è ancora quello di prima, si riprova (così scegliendo
            # un brano preciso dalla lista non parte/non si serve il file sbagliato)
            qtitle = self._norm(ci.get("name") or (ci.get("media_item") or {}).get("name"))
            if want and qtitle and want not in qtitle and qtitle not in want:
                continue
            self._dlog("%s provider=%r item_id=%r titolo=%r", target, prov, item_id, qtitle)
            if item_id and "filesystem" in prov:
                real = await self.hass.async_add_executor_job(self._p.resolve_file, item_id)
                if real:
                    return ("file", self._p.file_path(real))
                self._dlog("file %r non trovato nelle cartelle di Home Assistant, uso lo stream", item_id)
            return ("other", None)
        return ("empty", None)

    @callback
    def _track_ended(self) -> None:
        """Brano finito da solo (l'app torna ferma arrivata in fondo): Music Assistant non se ne accorge, perché il
        brano non è passato dal suo stream ma è stato scaricato come file, quindi si chiede noi il successivo. Si
        aspetta un attimo: se nel frattempo Music Assistant manda già il brano dopo, non si fa niente."""
        st = self._st
        dur, pos = st.get("duration") or 0, st.get("position") or 0
        if self._stopped or not self._active_ma or not dur or pos < dur - 20:
            return
        n = self._nplay
        self._dlog("fine di %r, passo al successivo", self._meta.get("title"))

        async def _next() -> None:
            await asyncio.sleep(2.5)
            if self._nplay != n or self._stopped:
                return  # Music Assistant è già passato avanti (o l'hanno fermato)
            try:
                await self.hass.services.async_call(
                    "media_player", "media_next_track", {"entity_id": self._active_ma}, blocking=False)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Navigator lettore: successivo non riuscito: %s", err)

        self.hass.async_create_task(_next())

    async def async_media_play(self) -> None:
        self._dlog("play (brano arrivato all'app: %s)", self._sent)
        # l'ultimo brano chiesto non è mai arrivato all'app (ancora in preparazione o interrotto): si manda quello,
        # non si riprende il brano vecchio che l'app ha ancora caricato
        if self._want and not self._sent:
            if not (self._play_task and not self._play_task.done()):
                self._start_play(self._want)
            return
        self._p.send(self._pid, {"cmd": "resume"})

    async def async_media_pause(self) -> None:
        self._p.send(self._pid, {"cmd": "pause"})

    async def async_media_stop(self) -> None:
        self._dlog("stop")
        if self._play_task and not self._play_task.done():
            self._play_task.cancel()
        self._starting = 0.0
        self._stopped = True
        self._sent = False  # dopo uno stop, "play" rimanda il brano attuale (l'app ha scaricato quello vecchio)
        self._p.send(self._pid, {"cmd": "stop"})
        self._meta = {}

    async def async_set_volume_level(self, volume: float) -> None:
        self._p.send(self._pid, {"cmd": "volume", "volume": max(0.0, min(1.0, float(volume)))})
        self._p.set_state(self._pid, {"volume": max(0.0, min(1.0, float(volume)))})

    async def async_browse_media(self, media_content_type: MediaType | str | None = None,
                                 media_content_id: str | None = None) -> BrowseMedia:
        return await media_source.async_browse_media(
            self.hass, media_content_id, content_filter=lambda item: item.media_content_type.startswith("audio/"))
