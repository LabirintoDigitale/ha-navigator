"""Luoghi nelle vicinanze: distributori, autovelox fissi e parcheggi.

- Distributori in Italia: anagrafica ufficiale degli impianti attivi del MIMIT (dati aperti Osservaprezzi), con la marca;
  scaricata una volta al giorno e cercata in locale. Carburanti venduti e prezzi dal file "prezzo alle 8" del MIMIT,
  scaricato due volte al giorno. Fuori dall'Italia: OpenStreetMap tramite Overpass (carburanti dai tag fuel:*, senza prezzi).
- Autovelox fissi: OpenStreetMap (highway=speed_camera) dell'intero paese, scaricati una volta alla settimana.
- Parcheggi: OpenStreetMap tramite Overpass, su richiesta, con una cache di mezz'ora.

I server pubblici di Overpass sono spesso carichi: si provano in sequenza e i dati scaricati restano in cache.
"""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)

MIMIT_URL = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
PRICES_URL = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
# pausa (secondi) per un server di Overpass dopo un errore: in pausa non si interroga, così un server che ha appena
# risposto "troppe richieste" non riceve subito altre richieste (che allungherebbero il blocco)
OVERPASS_PAUSE_429 = 120     # troppe richieste (o il valore di Retry-After, fino a 10 minuti)
OVERPASS_PAUSE_BUSY = 30     # 502/503/504 o nessuna risposta in tempo: server carico
OVERPASS_PAUSE_NET = 60      # connessione non riuscita
OVERPASS_PAUSE_BAD = 300     # risposta non valida (non JSON) o altro errore: il server non è adatto per un po'
FUEL_MAX_AGE = 24 * 3600
POI_TILE = 0.02          # punti di interesse a riquadri di 0,02° (circa 2 km x 1,5 km)
POI_TILE_MAX_AGE = 24 * 3600
POI_TILE_CACHE = 400
PRICES_MAX_AGE = 12 * 3600
CAMERAS_MAX_AGE = 7 * 24 * 3600
RETRY_AFTER = 900  # dopo un errore si riprova fra 15 minuti


JUNC_ROADS = ("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|road|"
              "motorway_link|trunk_link|primary_link|secondary_link|tertiary_link")
JUNC_STUB_M = 50.0  # metri di ogni strada alternativa disegnati in grigio
JUNC_LONG_M = 100.0  # alle uscite, rampe e bivi (strade veloci, rami quasi paralleli): più lunghi, se no si sovrappongono


def _m(a: tuple, b: tuple) -> float:
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742000 * math.asin(min(1, math.sqrt(h)))


def _bear(a: tuple, b: tuple) -> float:
    import math
    la1, la2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dl) * math.cos(la2)
    y = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _stub(geo: list[tuple], j: int, step: int, length: float = JUNC_STUB_M, ctx: tuple | None = None) -> list[list[float]]:
    """Tratto di strada lungo length metri che parte dal punto j e va nella direzione step (+1 o -1). In OpenStreetMap una
    strada è spesso fatta di più tratti (ponti, cambi di corsie…): finito un tratto si prosegue su quello che continua
    più dritto (ctx = (strade, indice della strada, nodo -> [(strada, posizione)]))."""
    out = [[geo[j][0], geo[j][1]]]
    left = length
    k = j
    wi = ctx[1] if ctx else None
    used = {wi}
    while left > 0:
        if not 0 <= k + step < len(geo):
            if not ctx or k - step < 0 or k - step >= len(geo):
                break
            ways, _w, nmap = ctx
            node = ways[wi][0][k]
            hdg = _bear(geo[k - step], geo[k])
            best = None
            for wj, idx in nmap.get(node, ()):
                if wj in used:
                    continue
                g2 = ways[wj][1]
                for s2 in (1, -1):
                    if 0 <= idx + s2 < len(g2):
                        diff = abs((_bear(g2[idx], g2[idx + s2]) - hdg + 180) % 360 - 180)
                        if diff < 50 and (best is None or diff < best[0]):
                            best = (diff, wj, idx, s2)
            if best is None:
                break
            _d, wi, k, step = best
            used.add(wi)
            geo = ways[wi][1]
            continue
        a, b = geo[k], geo[k + step]
        dd = _m(a, b)
        if dd >= left:
            t = left / dd if dd else 0
            out.append([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t])
            break
        out.append([b[0], b[1]])
        left -= dd
        k += step
    return out if len(out) > 1 else []


def _junction_lines(els: list[dict], lat: float, lon: float, round_: bool = False,
                    length: float = JUNC_STUB_M) -> tuple[list[list[list[float]]], int]:
    """Linee grigie dell'incrocio. Rotatoria (vicina alla svolta): l'anello intero e i primi metri di ogni strada che
    ci entra o ne esce. Incrocio: il nodo comune a più strade più vicino alla svolta e i primi metri di ogni ramo."""
    p = (lat, lon)
    ways = []
    for e in els:
        if e.get("type") != "way" or not e.get("geometry") or not e.get("nodes"):
            continue
        geo = [(g["lat"], g["lon"]) for g in e["geometry"] if g]
        if len(geo) != len(e["nodes"]) or len(geo) < 2:
            continue
        ring = (e.get("tags") or {}).get("junction") in ("roundabout", "circular")
        ways.append((e["nodes"], geo, ring))
    lines: list[list[list[float]]] = []
    nmap: dict = {}
    for wi, (nodes, _g, _r) in enumerate(ways):
        for j, n in enumerate(nodes):
            nmap.setdefault(n, []).append((wi, j))
    # la rotatoria si cerca solo se la svolta è una rotatoria (entro 60 m); per le altre svolte solo se il punto è proprio
    # sull'anello: prima un'uscita o un bivio vicino a una rotatoria mostrava la rotatoria al posto dei rami veri
    rings = [w for w in ways if w[2] and min(_m(p, g) for g in w[1]) < (60 if round_ else 8)]
    if rings:
        # in OpenStreetMap una rotatoria è spesso fatta di più tratti (uno fra un'uscita e l'altra): si prendono tutti
        # quelli collegati fra loro, non solo quello vicino al punto della svolta
        rnodes = {n for w in rings for n in w[0]}
        grown = True
        while grown:
            grown = False
            for w in ways:
                if w[2] and w not in rings and rnodes.intersection(w[0]):
                    rings.append(w)
                    rnodes.update(w[0])
                    grown = True
        for nodes, geo, _r in rings:
            lines.append([[a, b] for a, b in geo])
        nring = len(lines)
        for wi, (nodes, geo, ring) in enumerate(ways):
            if ring:
                continue
            for j, n in enumerate(nodes):
                if n not in rnodes:
                    continue
                for step in (1, -1):
                    if 0 <= j + step < len(nodes) and nodes[j + step] not in rnodes:
                        st = _stub(geo, j, step, length, (ways, wi, nmap))
                        if st:
                            lines.append(st)
        return lines, nring
    # incrocio normale: il nodo in comune fra più strade più vicino alla svolta (entro 35 m)
    count: dict = {}
    where: dict = {}
    for nodes, geo, _r in ways:
        for j, n in enumerate(nodes):
            count[n] = count.get(n, 0) + (1 if 0 < j < len(nodes) - 1 else 0.5) * 2  # nodo interno = 2 rami, estremo = 1
            where[n] = geo[j]
    cand = [(n, _m(p, where[n])) for n, c in count.items() if c >= 3]
    cand = [x for x in cand if x[1] < 35]
    if not cand:
        return lines, 0
    node = min(cand, key=lambda x: x[1])[0]
    for wi, (nodes, geo, _r) in enumerate(ways):
        for j, n in enumerate(nodes):
            if n != node:
                continue
            for step in (1, -1):
                if not 0 <= j + step < len(geo):
                    continue  # da quel lato la strada finisce qui (il seguito è un'altra strada, già contata)
                st = _stub(geo, j, step, length, (ways, wi, nmap))
                if st:
                    lines.append(st)
    return lines, 0


class PoiError(Exception):
    """Errore comprensibile da mostrare all'utente."""


def _dist_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    kx = 111320 * math.cos(math.radians(lat1))
    return math.hypot((lon2 - lon1) * kx, (lat2 - lat1) * 110540)


def _seg_dist_m(lat: float, lon: float, a: list[float], b: list[float]) -> float:
    kx = 111320 * math.cos(math.radians(lat))
    ax, ay = (a[1] - lon) * kx, (a[0] - lat) * 110540
    bx, by = (b[1] - lon) * kx, (b[0] - lat) * 110540
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    t = max(0.0, min(1.0, -(ax * vx + ay * vy) / l2)) if l2 > 0 else 0.0
    return math.hypot(ax + t * vx, ay + t * vy)


def _near_line(items: list[dict], line: list[list[float]], radius: float) -> list[dict]:
    """Elementi entro radius metri dalla linea: prima un riquadro per tratto, poi la distanza vera."""
    if not line:
        return []
    if len(line) == 1:
        line = [line[0], line[0]]
    pad_lat = radius / 110540
    out = []
    # tratti di linea raggruppati a blocchi per un primo filtro veloce
    block = 20
    boxes = []
    for i in range(0, len(line) - 1, block):
        chunk = line[i:i + block + 1]
        lat0 = sum(p[0] for p in chunk) / len(chunk)
        pad_lon = radius / (111320 * max(0.2, math.cos(math.radians(lat0))))
        boxes.append((min(p[0] for p in chunk) - pad_lat, max(p[0] for p in chunk) + pad_lat,
                      min(p[1] for p in chunk) - pad_lon, max(p[1] for p in chunk) + pad_lon, i, chunk))
    for it in items:
        lat, lon = it["lat"], it["lon"]
        best = None
        for la0, la1, lo0, lo1, _, chunk in boxes:
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                for a, b in zip(chunk, chunk[1:]):
                    d = _seg_dist_m(lat, lon, a, b)
                    if best is None or d < best:
                        best = d
        if best is not None and best <= radius:
            out.append({**it, "off": round(best)})
    return out


def _bbox_chunks(line: list[list[float]], radius: float, step_km: float = 4) -> list[tuple]:
    """Riquadri (sud, ovest, nord, est) lungo la linea, per le richieste a Overpass."""
    out, cur, acc = [], [line[0]], 0.0
    for a, b in zip(line, line[1:]):
        acc += _dist_m(a[0], a[1], b[0], b[1]) / 1000
        cur.append(b)
        if acc >= step_km:
            out.append(cur)
            cur, acc = [b], 0.0
    if len(cur) > 1 or not out:
        out.append(cur)
    res = []
    for c in out:
        lat0 = sum(p[0] for p in c) / len(c)
        pl, po = radius / 110540, radius / (111320 * max(0.2, math.cos(math.radians(lat0))))
        res.append((min(p[0] for p in c) - pl, min(p[1] for p in c) - po, max(p[0] for p in c) + pl, max(p[1] for p in c) + po))
    return res


# rif. sorgente ld-c6069ccbac69
class Pois:
    def __init__(self, session: aiohttp.ClientSession, cache_dir: Path, country: str | None, executor,
                 photon_url: str = "https://photon.komoot.io") -> None:
        self._session = session
        self._photon = photon_url.rstrip("/")
        self._dir = cache_dir
        self.country = (country or "IT").upper()
        self._exec = executor  # hass.async_add_executor_job
        self._fuel: list[dict] | None = None
        self._fuel_time = 0.0
        self._cams: list[dict] | None = None
        self._cams_time = 0.0
        self._fail: dict[str, float] = {}
        self._prices: dict[str, list] | None = None
        self._prices_time = 0.0
        self._locks = {k: asyncio.Lock() for k in ("fuel", "prices", "cams", "overpass", "junc")}
        self._ovp_lock = {u: asyncio.Lock() for u in OVERPASS_URLS}  # una richiesta alla volta per ogni server
        self._ovp_off: dict[str, float] = {}  # server di Overpass in pausa dopo un errore: fino a quando (monotonic)
        self._junc: dict = {}  # incroci delle svolte già chiesti (linee grigie delle strade alternative)
        self._cache: dict[str, tuple[float, list]] = {}
        self._poi_tiles: OrderedDict[tuple[int, int], tuple[float, list]] = OrderedDict()

    # ------------------------------------------------------------------ file di cache

    def _read(self, name: str) -> dict | None:
        try:
            return json.loads((self._dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, name: str, data: dict) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        tmp = self._dir / f"{name}.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self._dir / name)

    # ------------------------------------------------------------------ Overpass

    def _ovp_ok(self, url: str) -> bool:
        return self._ovp_off.get(url, 0.0) <= time.monotonic()

    def _ovp_pause(self, url: str, secs: float) -> None:
        self._ovp_off[url] = max(self._ovp_off.get(url, 0.0), time.monotonic() + secs)

    def _ovp_pause_status(self, url: str, resp: aiohttp.ClientResponse) -> None:
        if resp.status == 429:
            ra = (resp.headers.get("Retry-After") or "").strip()
            self._ovp_pause(url, min(max(OVERPASS_PAUSE_429, int(ra)), 600) if ra.isdigit() else OVERPASS_PAUSE_429)
        elif resp.status in (502, 503, 504):
            self._ovp_pause(url, OVERPASS_PAUSE_BUSY)
        else:
            self._ovp_pause(url, OVERPASS_PAUSE_BAD)

    def _ovp_urls(self) -> list[str]:
        """Server di Overpass non in pausa; se lo sono tutti, errore subito (senza richieste)."""
        urls = [u for u in OVERPASS_URLS if self._ovp_ok(u)]
        if not urls:
            wait = min(self._ovp_off.values()) - time.monotonic()
            raise PoiError("I server di OpenStreetMap (Overpass) sono in pausa dopo troppe richieste o errori, "
                           f"riprovo fra {max(1, round(wait))} s")
        return urls

    async def _overpass(self, query: str, timeout: int = 60) -> list[dict]:
        last = None
        async with self._locks["overpass"]:  # una richiesta alla volta (regole d'uso dei server pubblici)
            for url in self._ovp_urls():
                host = url.split("/")[2]
                try:
                    async with self._ovp_lock[url]:
                        if not self._ovp_ok(url):  # messo in pausa mentre si aspettava
                            last = f"{host}: in pausa"
                            continue
                        async with self._session.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT},
                                                      timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                            if resp.status != 200:
                                self._ovp_pause_status(url, resp)
                                last = f"{host}: errore {resp.status}"
                                continue
                            data = await resp.json(content_type=None)
                            return data.get("elements", [])
                except asyncio.TimeoutError:
                    self._ovp_pause(url, OVERPASS_PAUSE_BUSY)
                    last = f"{host}: nessuna risposta in {timeout} s"
                except aiohttp.ClientError as err:
                    self._ovp_pause(url, OVERPASS_PAUSE_NET)
                    last = f"{host}: {err.__class__.__name__}"
                except ValueError:
                    self._ovp_pause(url, OVERPASS_PAUSE_BAD)
                    last = f"{host}: risposta non valida"
        raise PoiError(f"I server di OpenStreetMap (Overpass) non rispondono, riprova fra poco ({last})")

    async def _overpass_race(self, query: str, timeout: float) -> list[dict]:
        """Richiesta interattiva: tutti i server non in pausa insieme, vince la prima risposta valida (entro timeout
        secondi). Ogni server riceve una richiesta alla volta: se è già occupato si aspetta il proprio turno."""
        async def one(url: str) -> list[dict]:
            host = url.split("/")[2]
            async with self._ovp_lock[url]:
                if not self._ovp_ok(url):
                    raise PoiError(f"{host}: in pausa dopo un errore")
                try:
                    async with self._session.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT},
                                                  timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                        if resp.status != 200:
                            self._ovp_pause_status(url, resp)
                            raise PoiError(f"{host}: errore {resp.status}")
                        data = await resp.json(content_type=None)
                except asyncio.TimeoutError as err:
                    self._ovp_pause(url, OVERPASS_PAUSE_BUSY)
                    raise PoiError(f"{host}: nessuna risposta in {int(timeout)} s") from err
                except aiohttp.ClientError as err:
                    self._ovp_pause(url, OVERPASS_PAUSE_NET)
                    raise PoiError(f"{host}: {err.__class__.__name__}") from err
                except ValueError as err:
                    self._ovp_pause(url, OVERPASS_PAUSE_BAD)
                    raise PoiError(f"{host}: risposta non valida") from err
            if data.get("remark") and not data.get("elements"):
                raise PoiError(data["remark"][:80])
            return data.get("elements", [])

        async def named(url: str) -> list[dict]:
            try:
                async with asyncio.timeout(timeout + 5):  # anche l'attesa del turno conta
                    return await one(url)
            except TimeoutError as err:
                raise PoiError(f"{url.split('/')[2]}: occupato da un'altra richiesta") from err

        tasks = [asyncio.ensure_future(named(u)) for u in self._ovp_urls()]
        errs: list[str] = []
        try:
            for fut in asyncio.as_completed(tasks):
                try:
                    return await fut
                except PoiError as err:
                    errs.append(str(err).replace("errore 429", "errore 429 (troppe richieste)").replace("errore 504", "errore 504 (server sovraccarico)"))
        finally:
            for t in tasks:
                t.cancel()
        raise PoiError("I server di OpenStreetMap (Overpass) non rispondono" + (f" ({'; '.join(errs)})" if errs else ""))

    @staticmethod
    def _osm_item(e: dict) -> dict | None:
        lat = e.get("lat", (e.get("center") or {}).get("lat"))
        lon = e.get("lon", (e.get("center") or {}).get("lon"))
        if lat is None or lon is None:
            return None
        return {"lat": lat, "lon": lon, "tags": e.get("tags", {}), "id": f"{e.get('type', 'n')[0]}{e.get('id')}"}

    # ------------------------------------------------------------------ lavori e strade chiuse

    async def roadworks(self, line: list[list[float]], radius: float) -> dict:
        """Lavori in corso e strade chiuse al traffico lungo il percorso, da OpenStreetMap (Overpass).

        kind: "lavori" (highway=construction) o "chiusa" (access/motor_vehicle/motorcar = no, oppure strada chiusa).
        """
        if not line:
            return {"items": [], "source": "OpenStreetMap", "updated": int(time.time())}
        boxes = _bbox_chunks(line, radius)
        parts = []
        for s_, w, n, e in boxes:
            bb = f"{s_:.4f},{w:.4f},{n:.4f},{e:.4f}"
            parts.append(f'way["highway"="construction"]({bb});')
            parts.append(f'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service)$"]["access"="no"]({bb});')
            parts.append(f'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service)$"]["motor_vehicle"="no"]({bb});')
            parts.append(f'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service)$"]["motorcar"="no"]({bb});')
        q = "[out:json][timeout:25];(" + "".join(parts) + ");out center tags;"
        try:
            els = await self._overpass_race(q, 25)
        except PoiError:
            return {"items": [], "source": "OpenStreetMap", "updated": int(time.time()), "error": "Overpass non risponde"}
        items = []
        seen = set()
        for e in els:
            it = self._osm_item(e)
            if not it or it["id"] in seen:
                continue
            seen.add(it["id"])
            t = it.pop("tags")
            closed = t.get("access") == "no" or t.get("motor_vehicle") == "no" or t.get("motorcar") == "no"
            kind = "lavori" if t.get("highway") == "construction" and not closed else "chiusa"
            # dettagli per il popup (verifica): cosa dice OpenStreetMap su questi lavori/questa chiusura
            info = {k: str(t[k])[:120] for k in ("highway", "construction", "ref", "access", "motor_vehicle", "motorcar",
                                                  "opening_date", "start_date", "construction:start_date", "check_date",
                                                  "note", "description", "fixme") if t.get(k)}
            items.append({"lat": it["lat"], "lon": it["lon"], "id": it["id"], "kind": kind,
                          "name": t.get("name") or t.get("ref") or t.get("construction") or "", "info": info})
        near = await self._exec(_near_line, items, line, radius)
        return {"items": near, "source": "OpenStreetMap", "updated": int(time.time())}

    # ------------------------------------------------------------------ distributori

    async def _load_fuel(self) -> list[dict]:
        async with self._locks["fuel"]:
            now = time.time()
            if self._fuel is not None and now - self._fuel_time < FUEL_MAX_AGE:
                return self._fuel
            if self._fuel is None:
                saved = await self._exec(self._read, "impianti.json")
                if saved and saved.get("items"):
                    self._fuel, self._fuel_time = saved["items"], saved.get("time", 0)
                    if now - self._fuel_time < FUEL_MAX_AGE:
                        return self._fuel
            if now - self._fail.get("fuel", 0) < RETRY_AFTER and self._fuel is not None:
                return self._fuel
            try:
                async with self._session.get(MIMIT_URL, headers={"User-Agent": USER_AGENT},
                                             timeout=aiohttp.ClientTimeout(total=120)) as resp:
                    resp.raise_for_status()
                    raw = await resp.read()
                items = await self._exec(_parse_mimit, raw)
                if len(items) < 1000:
                    raise ValueError("anagrafica incompleta")
                self._fuel, self._fuel_time = items, now
                await self._exec(self._write, "impianti.json", {"time": now, "items": items})
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                self._fail["fuel"] = now
                _LOGGER.warning("Anagrafica distributori MIMIT non scaricata: %s", err)
                if self._fuel is None:
                    raise PoiError("Elenco dei distributori non disponibile ora (sito del MIMIT non raggiungibile)") from err
            return self._fuel

    async def _load_prices(self) -> dict[str, list]:
        """Carburanti e prezzi per impianto; se il file non arriva si tengono gli ultimi scaricati (o nessuno)."""
        async with self._locks["prices"]:
            now = time.time()
            if self._prices is not None and now - self._prices_time < PRICES_MAX_AGE:
                return self._prices
            if self._prices is None:
                saved = await self._exec(self._read, "prezzi.json")
                if saved and saved.get("items"):
                    self._prices, self._prices_time = saved["items"], saved.get("time", 0)
                    if now - self._prices_time < PRICES_MAX_AGE:
                        return self._prices
            if now - self._fail.get("prices", 0) < RETRY_AFTER:
                return self._prices or {}
            try:
                async with self._session.get(PRICES_URL, headers={"User-Agent": USER_AGENT},
                                             timeout=aiohttp.ClientTimeout(total=120)) as resp:
                    resp.raise_for_status()
                    raw = await resp.read()
                items = await self._exec(_parse_prices, raw)
                if len(items) < 1000:
                    raise ValueError("file dei prezzi incompleto")
                self._prices, self._prices_time = items, now
                await self._exec(self._write, "prezzi.json", {"time": now, "items": items})
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                self._fail["prices"] = now
                _LOGGER.warning("Prezzi dei carburanti MIMIT non scaricati: %s", err)
            return self._prices or {}

    async def fuel(self, line: list[list[float]], radius: float) -> dict:
        if self.country == "IT":
            items = await self._load_fuel()
            near = await self._exec(_near_line, items, line, radius)
            prices = await self._load_prices()
            for it in near:
                it["fuels"] = prices.get(it["id"], [])
            src = "MIMIT (anagrafica impianti attivi" + (", carburanti e prezzi comunicati dai gestori)" if prices else ")")
            return {"items": near, "source": src, "updated": int(self._fuel_time),
                    "prices": int(self._prices_time) if prices else None}
        # fuori dall'Italia: OpenStreetMap
        boxes = _bbox_chunks(line, radius)
        q = "[out:json][timeout:40];(" + "".join(
            f'nwr["amenity"="fuel"]({s:.4f},{w:.4f},{n:.4f},{e:.4f});' for s, w, n, e in boxes) + ");out center tags;"
        els = await self._overpass(q)
        items = []
        for e in els:
            it = self._osm_item(e)
            if not it:
                continue
            t = it.pop("tags")
            items.append({**it, "brand": t.get("brand") or t.get("operator") or "", "name": t.get("name") or "",
                          "addr": " ".join(x for x in (t.get("addr:street"), t.get("addr:housenumber")) if x),
                          "town": t.get("addr:city") or "", "motorway": False, "fuels": _osm_fuels(t)})
        return {"items": await self._exec(_near_line, items, line, radius), "source": "OpenStreetMap", "updated": int(time.time())}

    # ------------------------------------------------------------------ autovelox fissi

    async def _load_cameras(self) -> list[dict]:
        async with self._locks["cams"]:
            now = time.time()
            if self._cams is not None and now - self._cams_time < CAMERAS_MAX_AGE:
                return self._cams
            name = f"autovelox_{self.country}.json"
            if self._cams is None:
                saved = await self._exec(self._read, name)
                if saved and "items" in saved:
                    self._cams, self._cams_time = saved["items"], saved.get("time", 0)
                    if now - self._cams_time < CAMERAS_MAX_AGE:
                        return self._cams
            if now - self._fail.get("cams", 0) < RETRY_AFTER:
                if self._cams is not None:
                    return self._cams
                raise PoiError("Autovelox non disponibili ora: i server di OpenStreetMap non rispondono, riprovo fra qualche minuto")
            q = (f'[out:json][timeout:120];area["ISO3166-1"="{self.country}"][admin_level=2]->.a;'
                 'node["highway"="speed_camera"](area.a);out body;')
            try:
                els = await self._overpass(q, timeout=150)
            except PoiError:
                self._fail["cams"] = now
                if self._cams is not None:
                    return self._cams
                raise
            items = []
            for e in els:
                if "lat" not in e or "lon" not in e:
                    continue
                t = e.get("tags", {})
                ms = t.get("maxspeed", "")
                items.append({"lat": e["lat"], "lon": e["lon"], "id": f"n{e['id']}",
                              "maxspeed": int(ms) if str(ms).isdigit() else None,
                              "direction": t.get("direction", ""), "name": t.get("name") or t.get("description") or ""})
            self._cams, self._cams_time = items, now
            await self._exec(self._write, name, {"time": now, "items": items})
            return items

    async def cameras_area(self, s: float, w: float, n: float, e: float) -> dict:
        """Autovelox fissi in un riquadro (punti di interesse sulla mappa), dall'elenco del paese scaricato una volta alla settimana."""
        items = await self._load_cameras()
        inside = [c for c in items if s <= c["lat"] <= n and w <= c["lon"] <= e][:400]
        return {"items": inside, "updated": int(self._cams_time)}

    async def cameras(self, line: list[list[float]], radius: float) -> dict:
        items = await self._load_cameras()
        return {"items": await self._exec(_near_line, items, line, radius), "source": "OpenStreetMap", "updated": int(self._cams_time)}

    # ------------------------------------------------------------------ punti di interesse sulla mappa

    async def poi_tiles(self, tiles: list[tuple[int, int]], kinds: list[str] | None = None) -> dict:
        """Più riquadri con una sola richiesta a Overpass (quelli mancanti); i punti si dividono per riquadro.

        Se Overpass non risponde, riserva con Photon per le categorie scelte: solo i punti con un nome adatto (parziali,
        non tenuti in memoria).
        """
        now = time.time()
        missing = [k for k in tiles if not (self._poi_tiles.get(k) and now - self._poi_tiles[k][0] < POI_TILE_MAX_AGE)]
        debug: dict[str, Any] = {"cache": len(tiles) - len(missing), "missing": len(missing)}
        if missing:
            x0, x1 = min(k[0] for k in missing), max(k[0] for k in missing)
            y0, y1 = min(k[1] for k in missing), max(k[1] for k in missing)
            debug["bbox"] = [round(y0 * POI_TILE, 4), round(x0 * POI_TILE, 4), round((y1 + 1) * POI_TILE, 4), round((x1 + 1) * POI_TILE, 4)]
            t0 = time.monotonic()
            try:
                items = await self._poi_query(y0 * POI_TILE, x0 * POI_TILE, (y1 + 1) * POI_TILE, (x1 + 1) * POI_TILE)
                debug.update(source="overpass", overpass_ms=round((time.monotonic() - t0) * 1000), found=len(items))
            except PoiError as err:
                _LOGGER.warning("Punti di interesse non scaricati da Overpass: %s", err)
                debug.update(overpass_ms=round((time.monotonic() - t0) * 1000), overpass_error=str(err))
                if not kinds:
                    raise
                t1 = time.monotonic()
                found = await self._poi_photon(y0 * POI_TILE, x0 * POI_TILE, (y1 + 1) * POI_TILE, (x1 + 1) * POI_TILE, kinds)
                debug.update(source="photon", photon_ms=round((time.monotonic() - t1) * 1000), found=len(found))
                out = []
                for x, y in tiles:
                    its = [it for it in found if math.floor(it["lon"] / POI_TILE) == x and math.floor(it["lat"] / POI_TILE) == y]
                    if (x, y) not in missing:
                        its = (self._poi_tiles.get((x, y)) or (0, []))[1]
                    out.append({"x": x, "y": y, "items": its, "partial": (x, y) in missing})
                return {"tiles": out, "partial": True, "reason": str(err), "debug": debug}
            split: dict[tuple[int, int], list] = {(x, y): [] for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
            for it in items:
                key = (math.floor(it["lon"] / POI_TILE), math.floor(it["lat"] / POI_TILE))
                if key in split:
                    split[key].append(it)
            for key, its in split.items():
                self._poi_tiles[key] = (now, its)
                self._poi_tiles.move_to_end(key)
            while len(self._poi_tiles) > POI_TILE_CACHE:
                self._poi_tiles.popitem(last=False)
        debug.setdefault("source", "cache")
        return {"tiles": [{"x": x, "y": y, "items": (self._poi_tiles.get((x, y)) or (0, []))[1]} for x, y in tiles], "debug": debug}

    async def _poi_photon(self, s: float, w: float, n: float, e: float, kinds: list[str]) -> list[dict]:
        """Riserva: per ogni categoria scelta, i punti con un nome trovati da Photon nella zona."""
        async def one(kind: str) -> list[dict]:
            term, tags = _POI_PHOTON.get(kind, (None, []))
            if not term:
                return []
            params = [("q", term), ("limit", 50), ("bbox", f"{w:.5f},{s:.5f},{e:.5f},{n:.5f}")] + [("osm_tag", t) for t in tags]
            try:
                async with self._session.get(f"{self._photon}/api", params=params, headers={"User-Agent": USER_AGENT},
                                             timeout=aiohttp.ClientTimeout(total=12)) as resp:
                    resp.raise_for_status()
                    data = await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                return []
            out = []
            for f in data.get("features", []):
                c = (f.get("geometry") or {}).get("coordinates") or [0, 0]
                pr = f.get("properties", {})
                out.append({"lat": c[1], "lon": c[0], "id": f"{(pr.get('osm_type') or 'N')[0].lower()}{pr.get('osm_id', '')}",
                            "k": kind, "name": pr.get("name") or ""})
            return out

        res = await asyncio.gather(*(one(k) for k in kinds[:8]))
        return [it for r in res for it in r]

    async def _poi_query(self, s: float, w: float, n: float, e: float) -> list[dict]:
        bb = f"({s:.4f},{w:.4f},{n:.4f},{e:.4f})"
        q = ("[out:json][timeout:25];("
             f'nwr["amenity"~"^({"|".join(_POI_AMENITY)})$"]{bb};'
             f'nwr["shop"~"^({"|".join(_POI_SHOP)})$"]{bb};'
             f'nwr["tourism"~"^({"|".join(_POI_TOURISM)})$"]{bb};'
             ");out center tags;")
        els = await self._overpass_race(q, 20)  # tutti i server insieme: vince la prima risposta valida, o si rinuncia
        items = []
        for el in els:
            it = self._osm_item(el)
            if not it:
                continue
            t = it.pop("tags")
            kind = _poi_kind(t)
            if kind:
                items.append({**it, "k": kind, "name": t.get("name") or t.get("brand") or t.get("operator") or ""})
        return items

    async def poi_tile(self, x: int, y: int) -> dict:
        """Punti di interesse di un riquadro (tutte le categorie: il pannello mostra quelle scelte)."""
        key = (x, y)
        hit = self._poi_tiles.get(key)
        if hit and time.time() - hit[0] < POI_TILE_MAX_AGE:
            self._poi_tiles.move_to_end(key)
            return {"x": x, "y": y, "items": hit[1]}
        s, w = y * POI_TILE, x * POI_TILE
        bb = f"({s:.4f},{w:.4f},{s + POI_TILE:.4f},{w + POI_TILE:.4f})"
        q = ("[out:json][timeout:25];("
             f'nwr["amenity"~"^({"|".join(_POI_AMENITY)})$"]{bb};'
             f'nwr["shop"~"^({"|".join(_POI_SHOP)})$"]{bb};'
             f'nwr["tourism"~"^({"|".join(_POI_TOURISM)})$"]{bb};'
             ");out center tags;")
        try:
            els = await self._overpass_race(q, 25)  # tutti i server insieme: vince la prima risposta valida
        except PoiError:
            els = await self._overpass(q, 30)  # nessuno ha risposto in tempo: uno alla volta, con più pazienza
        items = []
        for e in els:
            it = self._osm_item(e)
            if not it:
                continue
            t = it.pop("tags")
            kind = _poi_kind(t)
            if kind:
                items.append({**it, "k": kind, "name": t.get("name") or t.get("brand") or t.get("operator") or ""})
        self._poi_tiles[key] = (time.time(), items)
        while len(self._poi_tiles) > POI_TILE_CACHE:
            self._poi_tiles.popitem(last=False)
        return {"x": x, "y": y, "items": items}

    # ------------------------------------------------------------------ parcheggi

    async def junction(self, lat: float, lon: float, round_: bool = False, long_: bool = False) -> dict:
        """Strade che partono dall'incrocio (o dalla rotatoria) di una svolta, per disegnarne in grigio i primi metri
        accanto al percorso: rotatoria intera e uscite, oppure i rami dell'incrocio. Da OpenStreetMap (Overpass),
        con una cache: la stessa svolta non si richiede due volte."""
        key = (round(lat, 5), round(lon, 5), bool(round_), bool(long_))
        hit = self._junc.get(key)
        if hit is not None:
            return hit
        q = (f'[out:json][timeout:10];way(around:130,{lat},{lon})[highway~"^({JUNC_ROADS})$"];out body geom;')
        try:
            els = await self._overpass_race(q, 15)
        except PoiError as err:
            return {"lines": [], "error": str(err)}  # niente rete o server carichi: semplicemente non si disegnano
        # prima le linee dell'anello della rotatoria (chiuse), poi i tratti delle strade che partono (aperti in fondo)
        lines, nring = _junction_lines(els, lat, lon, round_, JUNC_LONG_M if long_ else JUNC_STUB_M)
        res = {"lines": lines, "ring": nring}
        res["ways"] = sum(1 for e in els if e.get("type") == "way")
        self._junc[key] = res
        while len(self._junc) > 300:
            self._junc.pop(next(iter(self._junc)))
        return res

    async def junctions(self, points: list[tuple[float, float, bool, bool]]) -> list[dict]:
        """Tutti gli incroci delle svolte di un percorso con UNA sola richiesta a Overpass (calcolato il percorso, in
        sottofondo): arrivati alla svolta le linee sono già pronte, anche se in quel momento Overpass è carico."""
        keys = [(round(a, 5), round(b, 5), bool(r), bool(lg)) for a, b, r, lg in points]
        # una richiesta di percorso alla volta: quella che aspettava trova in cache gli incroci appena scaricati e non
        # li richiede di nuovo (due ricalcoli di fila chiedevano gli stessi incroci due volte)
        async with self._locks["junc"]:
            return await self._junctions(keys, points)

    async def _junctions(self, keys: list[tuple], points: list[tuple[float, float, bool, bool]]) -> list[dict]:
        todo = [(k, p) for k, p in zip(keys, points) if k not in self._junc]
        if todo:
            parts = "".join(f"way(around:130,{a},{b})[highway~\"^({JUNC_ROADS})$\"];" for _k, (a, b, _r, _lg) in todo)
            q = f"[out:json][timeout:40];({parts});out body geom;"
            try:
                els = await self._overpass(q, timeout=45)
            except PoiError as err:
                return [self._junc.get(k) or {"lines": [], "error": str(err)} for k in keys]
            for k, (a, b, r, lg) in todo:
                lines, nring = _junction_lines(els, a, b, bool(r), JUNC_LONG_M if lg else JUNC_STUB_M)
                self._junc[k] = {"lines": lines, "ring": nring, "ways": None}
            while len(self._junc) > 600:
                self._junc.pop(next(iter(self._junc)))
        return [self._junc[k] for k in keys]

    async def parking(self, lat: float, lon: float, radius: float) -> dict:
        key = f"p|{lat:.3f}|{lon:.3f}|{int(radius)}"
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 1800:
            return {"items": hit[1], "source": "OpenStreetMap", "updated": int(hit[0])}
        q = (f'[out:json][timeout:15];nwr["amenity"="parking"]["access"!~"^(private|no|customers|permit)$"]'
             f"(around:{int(radius)},{lat:.5f},{lon:.5f});out center tags;")
        try:
            els = await self._overpass_race(q, 15)
        except PoiError:
            return await self._parking_photon(lat, lon, radius)
        items = []
        for e in els:
            it = self._osm_item(e)
            if not it:
                continue
            t = it.pop("tags")
            cap = t.get("capacity", "")
            items.append({**it, "name": t.get("name") or "", "kind": t.get("parking") or "",
                          "fee": t.get("fee") or "", "capacity": int(cap) if str(cap).isdigit() else None,
                          "covered": t.get("covered") == "yes" or t.get("parking") in ("underground", "multi-storey"),
                          "hours": t.get("opening_hours") or "",
                          "off": round(_dist_m(lat, lon, it["lat"], it["lon"]))})
        items.sort(key=lambda x: x["off"])
        self._cache[key] = (time.time(), items)
        return {"items": items, "source": "OpenStreetMap", "updated": int(time.time())}


    async def _parking_photon(self, lat: float, lon: float, radius: float) -> dict:
        """Riserva quando Overpass non risponde: i parcheggi con un nome, cercati con Photon."""
        r = max(radius, 1500)
        dl, do = r / 110540, r / (111320 * max(0.2, math.cos(math.radians(lat))))
        params = {"q": "parcheggio", "osm_tag": "amenity:parking", "limit": 30,
                  "bbox": f"{lon - do:.5f},{lat - dl:.5f},{lon + do:.5f},{lat + dl:.5f}"}
        try:
            async with self._session.get(f"{self._photon}/api", params=params, headers={"User-Agent": USER_AGENT},
                                         timeout=aiohttp.ClientTimeout(total=15)) as resp:
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise PoiError("Parcheggi non disponibili ora: i server di OpenStreetMap non rispondono, riprova fra poco") from err
        items = []
        for f in data.get("features", []):
            c = (f.get("geometry") or {}).get("coordinates") or [0, 0]
            pr = f.get("properties", {})
            items.append({"lat": c[1], "lon": c[0], "id": f"{pr.get('osm_type', 'N')}{pr.get('osm_id', '')}",
                          "name": pr.get("name") or "", "kind": "", "fee": "", "capacity": None, "covered": False,
                          "hours": "", "off": round(_dist_m(lat, lon, c[1], c[0]))})
        items.sort(key=lambda x: x["off"])
        return {"items": items, "source": "Photon (Overpass non risponde: solo i parcheggi con un nome)", "updated": int(time.time())}


# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

def _parse_mimit(raw: bytes) -> list[dict]:
    """Anagrafica MIMIT: idImpianto|Gestore|Bandiera|Tipo Impianto|Nome Impianto|Indirizzo|Comune|Provincia|Lat|Lon."""
    text = raw.decode("utf-8", errors="replace")
    items = []
    for line in text.splitlines()[2:]:
        f = line.split("|")
        if len(f) < 10:
            continue
        try:
            lat, lon = float(f[8]), float(f[9])
        except ValueError:
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        brand = f[2].strip()
        items.append({
            "id": f[0].strip(), "lat": round(lat, 6), "lon": round(lon, 6),
            "brand": "Pompe bianche" if brand.lower() == "pompe bianche" else brand,
            "name": " ".join(f[4].split()), "addr": " ".join(f[5].split()).title(),
            "town": f[6].strip().title(), "motorway": f[3].strip().lower() == "autostradale",
        })
    # alcune righe hanno coordinate segnaposto (es. il centro di Milano per un impianto di Brescia):
    # lo stesso punto usato da impianti di comuni diversi non è affidabile
    groups: dict[tuple, set] = {}
    for it in items:
        groups.setdefault((round(it["lat"], 4), round(it["lon"], 4)), set()).add(it["town"])
    return [it for it in items if len(groups[(round(it["lat"], 4), round(it["lon"], 4))]) == 1]


# ---------------------------------------------------------------------- carburanti

# tipi di carburante (per il filtro): i nomi nel file del MIMIT sono quelli commerciali scelti dai gestori
_OCT100 = re.compile(r"(?<!\d)100(?!\d)")


def fuel_kind(name: str) -> str:
    """benzina, benzina_plus, benzina100, gasolio, gasolio_plus, gpl, metano, gnl o altro."""
    n = " ".join(name.lower().split())
    if "gpl" in n or "lpg" in n:
        return "gpl"
    if "gnl" in n or "lng" in n:
        return "gnl"
    if "metano" in n or "gnc" in n or "cng" in n:
        return "metano"
    if "adblue" in n or "ad blue" in n:
        return "altro"
    if "gasolio" in n or "diesel" in n or "hvo" in n:
        return "gasolio" if n == "gasolio" else "gasolio_plus"
    if _OCT100.search(n):
        return "benzina100"
    if n in ("benzina", "super", "verde"):
        return "benzina"
    if any(k in n for k in ("benzina", "super", "perform", "power", "ottan", "plus", "premium", "speciale", "racing")):
        return "benzina_plus"
    return "altro"


def _parse_prices(raw: bytes) -> dict[str, list]:
    """Prezzi alle 8: idImpianto|descCarburante|prezzo|isSelf|dtComu (prima riga: data dell'estrazione).

    Per impianto: [{"n": nome, "k": tipo, "s": prezzo self, "v": prezzo servito, "t": data della comunicazione}].
    """
    text = raw.decode("utf-8", errors="replace")
    tz = ZoneInfo("Europe/Rome")
    out: dict[str, dict[str, dict]] = {}
    for line in text.splitlines():
        sep = "|" if "|" in line else ";"
        f = [x.strip() for x in line.split(sep)]
        if len(f) < 4 or not f[0].isdigit():
            continue  # intestazioni e righe rovinate
        try:
            price = float(f[2].replace(",", "."))
        except ValueError:
            continue
        if not 0.2 < price < 5:
            continue  # prezzi sbagliati (es. 0,001 o 1789 al posto di 1,789)
        name = " ".join(f[1].split())
        if not name:
            continue
        ts = 0
        if len(f) > 4 and f[4]:
            for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    ts = int(datetime.strptime(f[4], fmt).replace(tzinfo=tz).timestamp())
                    break
                except ValueError:
                    continue
        fuel = out.setdefault(f[0], {}).setdefault(name.lower(), {"n": name, "k": fuel_kind(name), "s": None, "v": None, "t": 0})
        fuel["s" if f[3] in ("1", "true", "True") else "v"] = round(price, 3)
        fuel["t"] = max(fuel["t"], ts)
    order = ["benzina", "gasolio", "benzina_plus", "benzina100", "gasolio_plus", "gpl", "metano", "gnl", "altro"]
    return {k: sorted(v.values(), key=lambda x: (order.index(x["k"]), x["n"])) for k, v in out.items()}


_OSM_FUELS = [("fuel:octane_95", "Benzina 95", "benzina"), ("fuel:e10", "Benzina E10", "benzina"),
              ("fuel:octane_98", "Benzina 98", "benzina_plus"), ("fuel:octane_100", "Benzina 100 ottani", "benzina100"),
              ("fuel:diesel", "Gasolio", "gasolio"), ("fuel:GTL_diesel", "Gasolio GTL", "gasolio_plus"),
              ("fuel:HVO100", "Gasolio HVO", "gasolio_plus"), ("fuel:lpg", "GPL", "gpl"), ("fuel:cng", "Metano", "metano"),
              ("fuel:lng", "GNL", "gnl")]


def _osm_fuels(tags: dict) -> list[dict]:
    return [{"n": n, "k": k, "s": None, "v": None, "t": 0} for tag, n, k in _OSM_FUELS if tags.get(tag) == "yes"]


# ---------------------------------------------------------------------- punti di interesse: categorie

_POI_AMENITY = ["pharmacy", "hospital", "clinic", "restaurant", "fast_food", "cafe", "bar", "pub", "atm", "bank",
                "charging_station", "fuel", "police", "post_office", "school", "place_of_worship", "parking"]
_POI_SHOP = ["supermarket", "car_repair", "tyres", "tobacco"]
_POI_TOURISM = ["hotel", "motel", "guest_house", "hostel"]
_POI_KINDS = {
    ("amenity", "pharmacy"): "farmacia", ("amenity", "hospital"): "ospedale", ("amenity", "clinic"): "ospedale",
    ("amenity", "restaurant"): "ristorante", ("amenity", "fast_food"): "ristorante",
    ("amenity", "cafe"): "bar", ("amenity", "bar"): "bar", ("amenity", "pub"): "bar",
    ("amenity", "atm"): "banca", ("amenity", "bank"): "banca",
    ("amenity", "charging_station"): "ricarica", ("amenity", "fuel"): "carburante",
    ("amenity", "police"): "polizia", ("amenity", "post_office"): "posta",
    ("amenity", "school"): "scuola", ("amenity", "place_of_worship"): "chiesa", ("amenity", "parking"): "parcheggio",
    ("shop", "tobacco"): "tabacchi", ("shop", "supermarket"): "supermercato", ("shop", "car_repair"): "officina", ("shop", "tyres"): "officina",
    ("tourism", "hotel"): "hotel", ("tourism", "motel"): "hotel", ("tourism", "guest_house"): "hotel",
    ("tourism", "hostel"): "hotel",
}


def _poi_kind(tags: dict) -> str | None:
    if tags.get("amenity") == "parking" and tags.get("access", "") in ("private", "no", "customers", "permit"):
        return None  # parcheggi privati o riservati ai clienti: non servono
    for key in ("amenity", "shop", "tourism"):
        kind = _POI_KINDS.get((key, tags.get(key, "")))
        if kind:
            return kind
    return None


# riserva con Photon: parola da cercare e tag OpenStreetMap di ogni categoria
_POI_PHOTON = {
    "farmacia": ("farmacia", ["amenity:pharmacy"]), "ospedale": ("ospedale", ["amenity:hospital", "amenity:clinic"]),
    "supermercato": ("supermercato", ["shop:supermarket"]), "ristorante": ("ristorante", ["amenity:restaurant", "amenity:fast_food"]),
    "bar": ("bar", ["amenity:cafe", "amenity:bar", "amenity:pub"]), "banca": ("banca", ["amenity:bank", "amenity:atm"]),
    "hotel": ("hotel", ["tourism:hotel", "tourism:guest_house", "tourism:motel", "tourism:hostel"]),
    "ricarica": ("ricarica", ["amenity:charging_station"]), "carburante": ("distributore", ["amenity:fuel"]),
    "polizia": ("carabinieri", ["amenity:police"]), "posta": ("poste", ["amenity:post_office"]),
    "officina": ("officina", ["shop:car_repair", "shop:tyres"]), "scuola": ("scuola", ["amenity:school"]),
    "chiesa": ("chiesa", ["amenity:place_of_worship"]),
    "tabacchi": ("tabacchi", ["shop:tobacco"]), "parcheggio": ("parcheggio", ["amenity:parking"]),
}
