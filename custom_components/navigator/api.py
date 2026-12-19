"""Client dei servizi gratuiti di mappe: ricerca (Photon / Nominatim) e percorsi (Valhalla / OSRM).

Non dipende da Home Assistant: riceve una sessione aiohttp e gli indirizzi dei server.
"""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from collections import OrderedDict
from typing import Any

import aiohttp

from .const import LANGUAGES, MAX_EXCLUDE, MODES, USER_AGENT

TIMEOUT = aiohttp.ClientTimeout(total=30)
IMAGERY_IDENTIFY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/identify"


def _imagery_date(value: Any) -> tuple[int, int, int] | None:
    """Data dei metadati Esri: "20200615", millisecondi dal 1970, "2020-06-15" o "6/15/2020"."""
    if value is None or value == "":
        return None
    txt = str(value).strip()
    if re.fullmatch(r"\d{8}", txt):
        y, m, d = int(txt[:4]), int(txt[4:6]), int(txt[6:8])
    elif re.fullmatch(r"-?\d{10,14}(\.\d+)?", txt):
        t = time.gmtime(float(txt) / 1000)
        y, m, d = t.tm_year, t.tm_mon, t.tm_mday
    elif mt := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", txt):
        y, m, d = (int(g) for g in mt.groups())
    elif mt := re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", txt):
        m, d, y = (int(g) for g in mt.groups())
    else:
        return None
    if not (1970 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31):
        return None
    return y, m, d


def _pick(attrs: dict, *names: str) -> Any:
    low = {str(k).lower(): v for k, v in attrs.items()}
    for n in names:
        if (v := low.get(n.lower())) not in (None, "", "Null"):
            return v
    return None


def imagery_meta(data: dict, zoom: int) -> dict:
    """Dalla risposta "identify" di World Imagery: la foto mostrata a quello zoom (o la più dettagliata)."""
    cands = []
    for res in (data or {}).get("results") or []:
        a = res.get("attributes") or {}
        date = _imagery_date(_pick(a, "SRC_DATE", "Date (YYYYMMDD)", "SRC_DATE2", "Date"))
        if not date:
            continue
        try:
            resm = float(_pick(a, "SRC_RES", "Resolution (Meters)", "Resolution") or 0) or None
        except (TypeError, ValueError):
            resm = None
        try:
            lo = int(float(_pick(a, "MinMapLevel", "Min Map Level") or 0))
            hi = int(float(_pick(a, "MaxMapLevel", "Max Map Level") or 23))
        except (TypeError, ValueError):
            lo, hi = 0, 23
        cands.append({
            "date": f"{date[0]:04d}-{date[1]:02d}-{date[2]:02d}", "year": date[0], "month": date[1],
            "res": resm, "source": str(_pick(a, "NICE_NAME", "Source") or ""),
            "sensor": str(_pick(a, "SRC_DESC", "Description") or ""), "fits": lo <= zoom <= hi,
        })
    if not cands:
        return {"found": False}
    cands.sort(key=lambda c: (not c["fits"], c["res"] if c["res"] else 999, c["date"]))
    best = cands[0]
    best.pop("fits", None)
    return {"found": True, **best}

ELEV_TIMEOUT = aiohttp.ClientTimeout(total=8)  # quote: un di più, il percorso non le aspetta a lungo
ELEV_MAX_POINTS = 1500  # punti mandati al servizio delle quote (la linea viene poi ricampionata ogni ELEV_STEP m)
ELEV_STEP = 50
ELEV_MIN_CHANGE = 6  # variazioni più piccole non contano: le quote "ballano" di qualche metro


def elevation_stats(heights: list) -> dict | None:
    """Dislivello da una serie di quote: salite, discese, totale, quota minima/massima, arrivo − partenza.

    Le quote sono quelle del terreno (un punto ogni ELEV_STEP m): sopra una galleria danno la cima della montagna, sotto un
    ponte il fondo della valle. Quindi prima si smussano (media su ±200 m) e poi si limita la pendenza al 12% (una strada
    non sale di più: oltre è una galleria o un ponte), come la strada "scavata" della vista 3D. Una salita o discesa conta
    solo quando supera ELEV_MIN_CHANGE dall'ultimo punto di svolta. Quota massima e minima vengono da questo profilo.
    """
    h = [float(x) for x in heights if isinstance(x, (int, float)) and -500 < x < 9000]
    if len(h) < 2:
        return None
    k = 4  # ±4 punti = ±200 m
    sm = [sum(h[max(0, i - k):i + k + 1]) / len(h[max(0, i - k):i + k + 1]) for i in range(len(h))]
    dmax = ELEV_STEP * 0.12
    for i in range(1, len(sm)):
        sm[i] = min(sm[i - 1] + dmax, max(sm[i - 1] - dmax, sm[i]))
    for i in range(len(sm) - 2, -1, -1):
        sm[i] = min(sm[i + 1] + dmax, max(sm[i + 1] - dmax, sm[i]))
    h = sm
    up = down = 0.0
    ref = sm[0]
    for v in sm[1:]:
        d = v - ref
        if d >= ELEV_MIN_CHANGE:
            up += d
            ref = v
        elif d <= -ELEV_MIN_CHANGE:
            down -= d
            ref = v
    return {"up": round(up), "down": round(down), "total": round(up + down), "min": round(min(h)), "max": round(max(h)),
            "diff": round(sm[-1] - sm[0])}


LANES_TIMEOUT = aiohttp.ClientTimeout(total=6)  # le corsie sono un di più: il percorso non le aspetta a lungo

_LOGGER = logging.getLogger(__name__)


class NavigatorError(Exception):
    """Errore comprensibile da mostrare all'utente."""


def decode_polyline(encoded: str, precision: int = 6) -> list[list[float]]:
    """Decodifica una polyline codificata (Valhalla usa 6 decimali, OSRM 5 o 6)."""
    factor = 10**precision
    points: list[list[float]] = []
    index = lat = lon = 0
    length = len(encoded)
    while index < length:
        for which in (0, 1):
            result = shift = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if which == 0:
                lat += delta
            else:
                lon += delta
        points.append([round(lat / factor, 6), round(lon / factor, 6)])
    return points


def haversine_km(a: list[float], b: list[float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _photon_label(props: dict[str, Any]) -> tuple[str, str]:
    """Nome breve e indirizzo leggibile di un risultato Photon."""
    name = props.get("name") or ""
    street = props.get("street") or ""
    if street and props.get("housenumber"):
        street = f"{street} {props['housenumber']}"
    city = props.get("city") or props.get("town") or props.get("village") or props.get("locality") or ""
    parts = []
    if street and street != name:
        parts.append(street)
    place = " ".join(p for p in (props.get("postcode") or "", city) if p)
    if place and city != name:
        parts.append(place)
    for key in ("county", "state", "country"):
        val = props.get(key)
        if val and val not in parts and val != name and val != city:
            parts.append(val)
            break
    if props.get("country") and props["country"] not in parts and props["country"] != name:
        parts.append(props["country"])
    if not name:
        name = street or city or (parts[0] if parts else "Punto senza nome")
        parts = [p for p in parts if p != name]
    return name, ", ".join(parts)


# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

class MapServices:
    """Ricerca di luoghi e calcolo dei percorsi sui server gratuiti."""

    def __init__(self, session: aiohttp.ClientSession, valhalla: str, osrm: str, photon: str, nominatim: str) -> None:
        self._session = session
        self.valhalla = valhalla.rstrip("/")
        self.osrm = osrm.rstrip("/")
        self.photon = photon.rstrip("/")
        self.nominatim = nominatim.rstrip("/")
        self._headers = {"User-Agent": USER_AGENT, "Accept-Language": "it"}
        self._cache: OrderedDict[str, Any] = OrderedDict()
        # Nominatim: al massimo una richiesta al secondo (regole d'uso del servizio)
        self._nominatim_lock = asyncio.Lock()
        self._nominatim_last = 0.0

    # ------------------------------------------------------------------ utilità HTTP

    def _cache_get(self, key: str) -> Any:
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def _cache_put(self, key: str, value: Any) -> None:
        self._cache[key] = value
        while len(self._cache) > 300:
            self._cache.popitem(last=False)

    async def _get_json(self, url: str, params: dict[str, Any]) -> Any:
        async with self._session.get(url, params=params, headers=self._headers, timeout=TIMEOUT) as resp:
            if resp.status >= 400:
                raise NavigatorError(f"Il server {url.split('/')[2]} ha risposto con errore {resp.status}")
            return await resp.json(content_type=None)

    async def _nominatim(self, path: str, params: dict[str, Any]) -> Any:
        async with self._nominatim_lock:
            wait = 1.05 - (time.monotonic() - self._nominatim_last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self._get_json(f"{self.nominatim}/{path}", {**params, "format": "jsonv2", "accept-language": "it"})
            finally:
                self._nominatim_last = time.monotonic()

    # ------------------------------------------------------------------ ricerca

    async def search(self, query: str, lat: float | None = None, lon: float | None = None, limit: int = 8) -> list[dict]:
        """Cerca luoghi e indirizzi. Photon (adatto alla ricerca mentre si scrive), poi Nominatim."""
        query = query.strip()
        if len(query) < 2:
            return []
        key = f"s|{query.lower()}|{round(lat or 0, 1)}|{round(lon or 0, 1)}|{limit}"
        if (cached := self._cache_get(key)) is not None:
            return cached
        results: list[dict] = []
        try:
            params: dict[str, Any] = {"q": query, "limit": limit}
            if lat is not None and lon is not None:
                params.update(lat=lat, lon=lon)
            data = await self._get_json(f"{self.photon}/api", params)
            for feat in data.get("features", []):
                props = feat.get("properties", {})
                coords = feat.get("geometry", {}).get("coordinates") or [0, 0]
                name, address = _photon_label(props)
                results.append({
                    "name": name,
                    "address": address,
                    "lat": coords[1],
                    "lon": coords[0],
                    "kind": props.get("osm_value") or props.get("type") or "",
                    "source": "photon",
                })
        except (aiohttp.ClientError, asyncio.TimeoutError, NavigatorError, ValueError):
            results = []
        if not results:
            try:
                data = await self._nominatim("search", {"q": query, "limit": limit, "addressdetails": 0})
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                raise NavigatorError("Ricerca non disponibile: i server Photon e Nominatim non rispondono") from err
            for item in data:
                display = item.get("display_name", "")
                name = item.get("name") or display.split(",")[0]
                address = ", ".join(p.strip() for p in display.split(",")[1:] if p.strip())
                results.append({
                    "name": name,
                    "address": address,
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                    "kind": item.get("type", ""),
                    "source": "nominatim",
                })
        seen: set[tuple] = set()
        unique = []
        for r in results:
            sig = (r["name"], r["address"])
            if sig not in seen:
                seen.add(sig)
                unique.append(r)
        self._cache_put(key, unique)
        return unique

    async def reverse(self, lat: float, lon: float) -> dict:
        """Indirizzo del punto (lat, lon)."""
        key = f"r|{lat:.5f}|{lon:.5f}"
        if (cached := self._cache_get(key)) is not None:
            return cached
        result: dict | None = None
        try:
            data = await self._get_json(f"{self.photon}/reverse", {"lat": lat, "lon": lon, "limit": 1})
            feats = data.get("features") or []
            if feats:
                name, address = _photon_label(feats[0].get("properties", {}))
                result = {"name": name, "address": address, "lat": lat, "lon": lon}
        except (aiohttp.ClientError, asyncio.TimeoutError, NavigatorError, ValueError):
            result = None
        if result is None:
            try:
                item = await self._nominatim("reverse", {"lat": lat, "lon": lon, "zoom": 18})
                display = item.get("display_name") or ""
                result = {
                    "name": item.get("name") or display.split(",")[0] or f"{lat:.5f}, {lon:.5f}",
                    "address": ", ".join(p.strip() for p in display.split(",")[1:] if p.strip()),
                    "lat": lat,
                    "lon": lon,
                }
            except (aiohttp.ClientError, asyncio.TimeoutError, NavigatorError, ValueError):
                result = {"name": f"{lat:.5f}, {lon:.5f}", "address": "", "lat": lat, "lon": lon}
        self._cache_put(key, result)
        return result

    # ------------------------------------------------------------------ data delle foto satellitari

    async def imagery(self, lat: float, lon: float, zoom: float = 17) -> dict:
        """Data dello scatto della foto satellitare Esri World Imagery in un punto (servizio pubblico, senza chiave).

        Si interroga il servizio di metadati della stessa mappa usata per le foto: per ogni livello di dettaglio dice
        data, risoluzione, fornitore e satellite. Si sceglie la foto mostrata a quello zoom (o la più dettagliata).
        """
        z = int(max(0, min(23, round(zoom))))
        key = f"img|{lat:.4f}|{lon:.4f}|{z}"
        if (cached := self._cache_get(key)) is not None:
            return cached
        d = 0.01
        params = {
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "sr": 4326, "layers": "all",
            "tolerance": 2, "mapExtent": f"{lon - d},{lat - d},{lon + d},{lat + d}", "imageDisplay": "400,400,96",
            "returnGeometry": "false", "f": "json",
        }
        try:
            data = await self._get_json(IMAGERY_IDENTIFY, params)
        except (aiohttp.ClientError, asyncio.TimeoutError, NavigatorError, ValueError):
            return {"found": False}
        result = imagery_meta(data, z)
        self._cache_put(key, result)
        return result

    # ------------------------------------------------------------------ scheda di un punto di interesse

    async def poi_info(self, lat: float, lon: float, name: str = "", osm: str = "") -> dict:
        """Orari, contatti e indirizzo di un punto di interesse, dai dati di OpenStreetMap (Nominatim con extratags).

        Una sola richiesta quando si apre la scheda (mai mentre si scrive): con l'id OpenStreetMap se noto, altrimenti
        cercando il nome in un riquadro di ~300 m intorno al punto, o il luogo più vicino al punto.
        """
        key = f"pi|{osm}|{name}|{lat:.4f}|{lon:.4f}"
        if (cached := self._cache_get(key)) is not None:
            return cached
        base = {"extratags": 1, "addressdetails": 1, "namedetails": 0}
        item: dict | None = None
        try:
            m = re.fullmatch(r"([nwr])(\d+)", osm or "")
            if m:
                data = await self._nominatim("lookup", {**base, "osm_ids": f"{m.group(1).upper()}{m.group(2)}"})
                item = data[0] if data else None
            if item is None and name:
                d = 0.003
                data = await self._nominatim("search", {**base, "q": name, "limit": 5, "bounded": 1,
                                                        "viewbox": f"{lon - d},{lat + d},{lon + d},{lat - d}"})
                if data:
                    item = min(data, key=lambda x: _dist_m(lat, lon, float(x["lat"]), float(x["lon"])))
            if item is None:
                rev = await self._nominatim("reverse", {**base, "lat": lat, "lon": lon, "zoom": 18})
                if rev and not rev.get("error") and _dist_m(lat, lon, float(rev["lat"]), float(rev["lon"])) < 60:
                    item = rev
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError) as err:
            raise NavigatorError("Dettagli del luogo non disponibili ora (Nominatim non risponde)") from err
        if item is None:
            result: dict[str, Any] = {"found": False}
        else:
            tags = item.get("extratags") or {}
            addr = item.get("address") or {}
            street = " ".join(x for x in (addr.get("road") or addr.get("pedestrian") or addr.get("square") or "",
                                          addr.get("house_number") or "") if x)
            town = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("hamlet") or ""
            pick = lambda *ks: next((tags[k] for k in ks if tags.get(k)), "")  # noqa: E731
            result = {
                "found": True,
                "name": item.get("name") or "",
                "type": item.get("type") or "",
                "address": ", ".join(x for x in (street, town) if x),
                "opening_hours": pick("opening_hours"),
                "phone": pick("phone", "contact:phone", "contact:mobile"),
                "website": pick("website", "contact:website", "url"),
                "email": pick("email", "contact:email"),
                "cuisine": pick("cuisine"),
                "wheelchair": pick("wheelchair"),
                "outdoor_seating": pick("outdoor_seating"),
                "takeaway": pick("takeaway"),
                "internet_access": pick("internet_access"),
                "osm": f"{(item.get('osm_type') or 'n')[0]}{item.get('osm_id', '')}",
            }
        self._cache_put(key, result)
        return result

    # ------------------------------------------------------------------ percorsi

    async def route(
        self,
        points: list[dict],
        mode: str = "auto",
        avoid_tolls: bool = False,
        avoid_highways: bool = False,
        avoid_ferries: bool = False,
        exclude: list[dict] | None = None,
        alternatives: bool = True,
        language: str = "it",
    ) -> dict:
        """Calcola il percorso fra i punti (partenza, tappe, arrivo).

        Con avoid_tolls il percorso viene ricalcolato escludendo una alla volta le tratte a pagamento
        che Valhalla usa ancora (la sola preferenza "use_tolls=0" a volte non basta).
        """
        if len(points) < 2:
            raise NavigatorError("Servono almeno partenza e arrivo")
        if mode not in MODES:
            raise NavigatorError(f"Mezzo sconosciuto: {mode}")
        exclude = list(exclude or [])[:MAX_EXCLUDE]
        warnings: list[str] = []
        try:
            auto_excluded: list[dict] = []
            lang = LANGUAGES.get(language, "it-IT")
            result = await self._valhalla(points, mode, avoid_tolls, avoid_highways, avoid_ferries, exclude, alternatives, lang)
            if avoid_tolls and MODES[mode][0] in ("auto", "motorcycle"):
                for _ in range(4):
                    main = result["routes"][0]
                    if not main["toll_segments"] or len(exclude) + len(auto_excluded) >= MAX_EXCLUDE:
                        break
                    extra = [p for seg in main["toll_segments"] for p in seg["exclude"]]
                    try:
                        retry = await self._valhalla(points, mode, avoid_tolls, avoid_highways, avoid_ferries,
                                                     exclude + auto_excluded + extra, alternatives, lang)
                    except NavigatorError:
                        break
                    auto_excluded += extra
                    result = retry
                result["routes"] = [r for i, r in enumerate(result["routes"]) if i == 0 or not r["toll_segments"]]
                if result["routes"][0]["toll_segments"]:
                    warnings.append("Non è stato possibile evitare tutte le tratte a pagamento: "
                                    "probabilmente non esiste una strada alternativa.")
            result["auto_excluded"] = auto_excluded
            # dislivello di ogni percorso (in parallelo; se il servizio non risponde semplicemente non c'è)
            if alternatives:
                elev = await asyncio.gather(*(self.elevation(r["shape"]) for r in result["routes"]))
                for r, e in zip(result["routes"], elev):
                    if e:
                        r["elev"] = e
            if MODES[mode][0] in ("auto", "motorcycle"):
                await self._speed_limits(result["routes"][0], MODES[mode][0], language)
                await self._lanes(result["routes"], points, mode)
        except NavigatorError as err:
            if getattr(err, "no_route", False):
                raise
            # Valhalla non disponibile: ripiego su OSRM (senza opzioni di esclusione)
            try:
                result = await self._osrm(points, mode, alternatives)
            except NavigatorError:
                raise err from None
            result["auto_excluded"] = []
            warnings.append(f"Server Valhalla non disponibile ({err}): percorso calcolato con OSRM, "
                            "senza le opzioni per evitare pedaggi, autostrade o traghetti.")
        result["warnings"] = warnings + result.get("warnings", [])
        for r in result["routes"]:
            r.pop("_legs_enc", None)
            r.setdefault("speed_limits", [])
        return result

    async def speed_limit_at(self, lat: float, lon: float, heading: float | None = None) -> int | None:
        """Limite di velocità della strada in quel punto (Valhalla /locate), anche senza percorso; None se non noto."""
        key = f"lim|{lat:.4f}|{lon:.4f}|{int(heading // 45) if heading is not None else '-'}"
        hit = self._cache_get(key)
        if hit is not None:
            return hit or None
        loc: dict[str, Any] = {"lat": round(lat, 6), "lon": round(lon, 6)}
        if heading is not None:
            loc.update(heading=round(heading) % 360, heading_tolerance=60)
        body = {"locations": [loc], "costing": "auto", "verbose": True}
        try:
            async with self._session.post(f"{self.valhalla}/locate", json=body, headers=self._headers,
                                          timeout=ELEV_TIMEOUT) as resp:
                if resp.status >= 400:
                    return None
                data = await resp.json(content_type=None)
        except Exception as err:  # noqa: BLE001 - un di più: se non risponde, niente limite
            _LOGGER.debug("Limite non disponibile: %s", err)
            return None
        limit = 0
        try:
            edges = sorted((data or [{}])[0].get("edges") or [], key=lambda e: e.get("distance", 1e9))
            for e in edges:
                v = (e.get("edge") or {}).get("speed_limit")
                if isinstance(v, (int, float)) and 0 < v < 200:
                    limit = int(v)
                    break
        except (AttributeError, IndexError, TypeError):
            limit = 0
        self._cache_put(key, limit)
        return limit or None

    async def heights(self, line: list) -> list | None:
        """Quota di ogni punto [[lat, lon], ...] (servizio delle quote di Valhalla), per spianare la strada nel 3D."""
        pts = [p for p in line if isinstance(p, (list, tuple)) and len(p) >= 2][:ELEV_MAX_POINTS]
        if len(pts) < 2:
            return None
        body = {"shape": [{"lat": round(float(p[0]), 5), "lon": round(float(p[1]), 5)} for p in pts], "range": False}
        try:
            async with self._session.post(f"{self.valhalla}/height", json=body, headers=self._headers,
                                          timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status >= 400:
                    return None
                data = await resp.json(content_type=None)
        except Exception as err:  # noqa: BLE001 - un di più: se non risponde la strada resta come il terreno
            _LOGGER.debug("Quote non disponibili: %s", err)
            return None
        h = (data or {}).get("height") or []
        return h if len(h) == len(pts) else None

    async def elevation(self, line: list) -> dict | None:
        """Dislivello lungo una linea [[lat, lon], ...] dal servizio delle quote di Valhalla (None se non risponde)."""
        pts = [p for p in line if isinstance(p, (list, tuple)) and len(p) >= 2]
        if len(pts) < 2:
            return None
        if len(pts) > ELEV_MAX_POINTS:
            step = len(pts) / ELEV_MAX_POINTS
            pts = [pts[int(i * step)] for i in range(ELEV_MAX_POINTS)] + [pts[-1]]
        body = {"shape": [{"lat": round(float(p[0]), 5), "lon": round(float(p[1]), 5)} for p in pts],
                "range": False, "resample_distance": ELEV_STEP}
        try:
            async with self._session.post(f"{self.valhalla}/height", json=body, headers=self._headers,
                                          timeout=ELEV_TIMEOUT) as resp:
                if resp.status >= 400:
                    return None
                data = await resp.json(content_type=None)
        except Exception as err:  # noqa: BLE001 - le quote sono un di più: qualsiasi problema, semplicemente non ci sono
            _LOGGER.debug("Quote non disponibili: %s", err)
            return None
        return elevation_stats((data or {}).get("height") or [])

    async def _lanes(self, routes: list[dict], points: list[dict], mode: str) -> None:
        """Corsie agli incroci: Valhalla non le fornisce, OSRM sì (dalle corsie mappate in OpenStreetMap).

        Si chiede a OSRM lo stesso tragitto, si raccolgono gli incroci con le corsie e si agganciano alle manovre di
        Valhalla nello stesso punto e con la stessa direzione d'arrivo; le corsie da tenere si scelgono in base alla
        manovra. Se OSRM non risponde le indicazioni restano senza corsie.
        """
        coords = ";".join(f"{p['lon']},{p['lat']}" for p in points)
        url = f"{self.osrm}/routed-{MODES[mode][1]}/route/v1/driving/{coords}"
        try:
            async with self._session.get(url, params={"overview": "false", "steps": "true", "alternatives": "false"},
                                         headers=self._headers, timeout=LANES_TIMEOUT) as resp:
                if resp.status >= 400:
                    raise NavigatorError(f"errore {resp.status}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, NavigatorError) as err:
            _LOGGER.debug("Corsie non disponibili: %s", err)
            return
        found = []  # (lat, lon, direzione d'arrivo, corsie)
        for r in (data.get("routes") or [])[:1]:
            for leg in r.get("legs", []):
                for step in leg.get("steps", []):
                    for it in step.get("intersections", []):
                        lanes = _osrm_lanes([it])
                        if not lanes or "in" not in it:
                            continue
                        loc = it["location"]
                        found.append((loc[1], loc[0], (it["bearings"][it["in"]] + 180) % 360, lanes))
        if not found:
            return
        for route in routes:
            sh = route["shape"]
            for m in route["maneuvers"]:
                want = _LANE_WANT.get(m.get("type"))
                b = m["begin"]
                if want is None or b < 1 or b >= len(sh):
                    continue
                here = sh[b]
                arrive = _bearing(sh[b - 1], here)
                best = None
                for lat, lon, brg, lanes in found:
                    d = _dist_m(here[0], here[1], lat, lon)
                    if d <= 25 and abs((arrive - brg + 540) % 360 - 180) < 45 and (best is None or d < best[0]):
                        best = (d, lanes)
                if not best:
                    continue
                lanes = [{"d": ln["d"], "v": any(x in want for x in ln["d"])} for ln in best[1]]
                if not any(ln["v"] for ln in lanes):
                    lanes = best[1]  # nessuna corsia con quella freccia: si tengono quelle valide per OSRM
                if len(lanes) > 1:
                    m["lanes"] = lanes

    async def _speed_limits(self, route: dict, costing: str, language: str = "it") -> None:
        """Limiti di velocità lungo il percorso: [[inizio, fine, km/h], ...] sugli indici della forma.

        Con la stessa richiesta si cercano anche i bivi che Valhalla non annuncia (vedi _forks).
        """
        limits: list[list[int]] = []
        forks: list[tuple[int, int, str]] = []
        try:
            for offset, enc in route.get("_legs_enc", []):
                body = {
                    "encoded_polyline": enc,
                    "costing": costing,
                    "shape_match": "edge_walk",
                    "filters": {"attributes": ["edge.speed_limit", "edge.begin_shape_index", "edge.end_shape_index",
                                               "edge.begin_heading", "edge.end_heading", "edge.names", "edge.road_class",
                                               "node.intersecting_edge.begin_heading",
                                               "node.intersecting_edge.road_class", "node.intersecting_edge.use",
                                               "node.intersecting_edge.driveability"],
                                "action": "include"},
                }
                async with self._session.post(f"{self.valhalla}/trace_attributes", json=body, headers=self._headers,
                                              timeout=TIMEOUT) as resp:
                    if resp.status >= 400:
                        return
                    data = await resp.json(content_type=None)
                forks += _forks(data.get("edges", []), offset)
                for e in data.get("edges", []):
                    lim = e.get("speed_limit")
                    if not isinstance(lim, (int, float)) or lim <= 0 or lim > 200:
                        continue
                    a, b = offset + e.get("begin_shape_index", 0), offset + e.get("end_shape_index", 0)
                    if limits and limits[-1][2] == lim and limits[-1][1] >= a:
                        limits[-1][1] = b  # tratti consecutivi con lo stesso limite
                    else:
                        limits.append([a, b, int(lim)])
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return  # senza limiti la navigazione funziona lo stesso
        route["speed_limits"] = limits
        if forks:
            _add_forks(route, forks, language)

    async def _valhalla(self, points, mode, avoid_tolls, avoid_highways, avoid_ferries, exclude, alternatives,
                        language: str = "it-IT") -> dict:
        costing = MODES[mode][0]
        options: dict[str, Any] = {"use_ferry": 0.0 if avoid_ferries else 0.5}
        if costing in ("auto", "motorcycle"):
            options["use_tolls"] = 0.0 if avoid_tolls else 0.5
            options["use_highways"] = 0.0 if avoid_highways else 1.0
            # nessuna penalità per il cambio di nome della strada (in Valhalla "maneuver_penalty" è solo questo, di
            # base 5 s; le svolte vere le fa già costare a parte, secondo l'angolo e l'incrocio). Una statale dritta
            # cambia nome a ogni paese (Via Roma, Via Feltre, Viale Dolomiti…) e con la penalità risultava più "cara"
            # di una stradina parallela: il percorso usciva e rientrava senza motivo (Santa Giustina, Ponte nelle Alpi)
            options["maneuver_penalty"] = 0
            options["use_living_streets"] = 0.0
            options["service_penalty"] = 60
        if costing == "pedestrian":
            # a piedi: preferire marciapiedi, percorsi pedonali e attraversamenti (strisce) quando in OpenStreetMap sono
            # disegnati a parte; dove ci sono solo le strade il percorso resta quello di prima
            options["walkway_factor"] = 0.6
            options["sidewalk_factor"] = 0.6
        def loc(p: dict) -> dict:
            out = {"lat": p["lat"], "lon": p["lon"], "type": "break"}
            if p.get("heading") is not None:
                # in marcia: la partenza si aggancia alla strada percorsa e nel verso giusto, non a una stradina
                # vicina o alla corsia opposta (da lì il ricalcolo faceva svoltare e rientrare)
                out.update(heading=round(p["heading"]) % 360, heading_tolerance=45)
            return out

        body: dict[str, Any] = {
            "locations": [loc(p) for p in points],
            "costing": costing,
            "costing_options": {costing: options},
            "directions_options": {"units": "kilometers", "language": language},
        }
        if exclude:
            body["exclude_locations"] = [{"lat": p["lat"], "lon": p["lon"]} for p in exclude]
        if alternatives and len(points) == 2:
            body["alternates"] = 2
        data = await self._valhalla_post(body, bool(exclude))
        trips = [data["trip"]] + [a["trip"] for a in data.get("alternates", []) if "trip" in a]
        if alternatives and 2 < len(points) <= 5:
            trips += await self._leg_alternates(body, data["trip"])
        return {"engine": "valhalla", "routes": [self._norm_valhalla(t) for t in trips]}

    async def _leg_alternates(self, body: dict, main: dict) -> list[dict]:
        """Con le tappe Valhalla non dà percorsi alternativi (solo fra due punti): si chiedono tappa per tappa e si
        mettono insieme. Alternativa k = per ogni tratto la sua k-esima alternativa (o, se non c'è, il tratto principale).
        """
        locs = body["locations"]

        async def leg(i: int) -> list[dict]:
            b = {**body, "locations": [locs[i], locs[i + 1]], "alternates": 2}
            try:
                d = await self._valhalla_post(b, False)
            except NavigatorError:
                return []
            return [t["legs"][0] for t in [d["trip"]] + [a["trip"] for a in d.get("alternates", []) if "trip" in a]
                    if t.get("legs")]

        per_leg = await asyncio.gather(*(leg(i) for i in range(len(locs) - 1)))
        main_legs = main.get("legs", [])
        if len(main_legs) != len(per_leg):
            return []
        out = []
        for k in (1, 2):
            if not any(len(alts) > k for alts in per_leg):
                continue
            legs = [alts[k] if len(alts) > k else main_legs[i] for i, alts in enumerate(per_leg)]
            sm = [lg.get("summary", {}) for lg in legs]
            out.append({"legs": legs, "summary": {
                "time": sum(x.get("time", 0) for x in sm), "length": round(sum(x.get("length", 0) for x in sm), 3),
                "has_toll": any(x.get("has_toll") for x in sm), "has_highway": any(x.get("has_highway") for x in sm),
                "has_ferry": any(x.get("has_ferry") for x in sm)}})
        return out

    async def _valhalla_post(self, body: dict, excluded: bool) -> dict:
        exclude = excluded
        try:
            async with self._session.post(f"{self.valhalla}/route", json=body, headers=self._headers,
                                          timeout=TIMEOUT) as resp:
                data = await resp.json(content_type=None)
                status = resp.status
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise NavigatorError(f"server non raggiungibile: {err.__class__.__name__}") from err
        if status >= 400 or "trip" not in data:
            code = data.get("error_code") if isinstance(data, dict) else None
            msg = data.get("error") if isinstance(data, dict) else None
            if code in (171, 442, 443):
                err = NavigatorError("Nessun percorso trovato fra questi punti con le opzioni scelte"
                                     + (" (prova a rimuovere qualche tratta esclusa)" if exclude else ""))
                err.no_route = True  # type: ignore[attr-defined]
                raise err
            if code in (150, 154, 155, 157, 158, 170, 171, 172):
                err = NavigatorError(f"Percorso non calcolabile: {msg or code}")
                err.no_route = True  # type: ignore[attr-defined]
                raise err
            raise NavigatorError(f"errore {status} {msg or ''}".strip())
        return data

    @staticmethod
    def _norm_valhalla(trip: dict) -> dict:
        shape: list[list[float]] = []
        maneuvers: list[dict] = []
        legs = []
        legs_enc = []
        for leg_no, leg in enumerate(trip.get("legs", [])):
            pts = decode_polyline(leg.get("shape", ""), 6)
            offset = len(shape)
            legs_enc.append((offset, leg.get("shape", "")))
            shape.extend(pts)
            legs.append({"time": leg["summary"]["time"], "length_km": leg["summary"]["length"]})
            for m in leg.get("maneuvers", []):
                streets = list(m.get("street_names") or m.get("begin_street_names") or [])
                branch = ((m.get("sign") or {}).get("exit_branch_elements") or [{}])[0].get("text", "")
                # rampe verso un'autostrada: la sigla (A21) è solo sul cartello, il nome è quello europeo (E 70)
                if branch and re.match(r"^A\d", branch) and not any(re.match(r"^A\d", n) for n in streets):
                    streets.insert(0, branch)
                maneuvers.append({
                    "text": m.get("instruction", ""),
                    "verbal": m.get("verbal_pre_transition_instruction", ""),
                    "alert": m.get("verbal_transition_alert_instruction") or m.get("verbal_succinct_transition_instruction", ""),
                    "type": m.get("type", 0),
                    "time": m.get("time", 0),
                    "length_km": m.get("length", 0),
                    "street": ", ".join(streets),
                    "toll": bool(m.get("toll")),
                    "highway": bool(m.get("highway")),
                    "ferry": m.get("travel_type") == "ferry" or bool(m.get("ferry")),
                    "exit": m.get("roundabout_exit_count") or None,
                    "begin": offset + m.get("begin_shape_index", 0),
                    "end": offset + m.get("end_shape_index", 0),
                    "leg": leg_no,
                })
        summary = trip.get("summary", {})
        toll_segments = _toll_segments(maneuvers, shape)
        return {
            "summary": {
                "time": summary.get("time", 0),
                "length_km": summary.get("length", 0),
                "has_toll": bool(summary.get("has_toll")) or bool(toll_segments),
                "has_highway": bool(summary.get("has_highway")),
                "has_ferry": bool(summary.get("has_ferry")),
            },
            "legs": legs,
            "shape": shape,
            "maneuvers": maneuvers,
            "toll_segments": toll_segments,
            "toll_km": round(sum(s["length_km"] for s in toll_segments), 1),
            "_legs_enc": legs_enc,
        }

    async def _osrm(self, points, mode, alternatives) -> dict:
        profile = MODES[mode][1]
        coords = ";".join(f"{p['lon']},{p['lat']}" for p in points)
        url = f"{self.osrm}/routed-{profile}/route/v1/driving/{coords}"
        params = {"overview": "full", "geometries": "polyline6", "steps": "true",
                  "alternatives": "true" if alternatives and len(points) == 2 else "false"}
        try:
            data = await self._get_json(url, params)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise NavigatorError("nessun server di percorso raggiungibile") from err
        if data.get("code") != "Ok" or not data.get("routes"):
            raise NavigatorError(data.get("message") or "Nessun percorso trovato")
        routes = []
        for r in data["routes"]:
            shape = decode_polyline(r["geometry"], 6)
            maneuvers = []
            for leg_no, leg in enumerate(r.get("legs", [])):
                for step in leg.get("steps", []):
                    loc = step["maneuver"]["location"]
                    begin = _nearest_index(shape, [loc[1], loc[0]])
                    toll = any("toll" in (i.get("classes") or []) for i in step.get("intersections", []))
                    maneuvers.append({
                        "text": _osrm_text(step),
                        "verbal": "",
                        "type": 0,
                        "time": step.get("duration", 0),
                        "length_km": step.get("distance", 0) / 1000,
                        "street": step.get("name") or step.get("ref") or "",
                        "toll": toll,
                        "highway": any("motorway" in (i.get("classes") or []) for i in step.get("intersections", [])),
                        "ferry": step.get("mode") == "ferry",
                        "exit": step["maneuver"].get("exit") if "roundabout" in step["maneuver"].get("type", "") or "rotary" in step["maneuver"].get("type", "") else None,
                        "lanes": _osrm_lanes(step.get("intersections") or [{}]),
                        "begin": begin,
                        "end": begin,
                        "leg": leg_no,
                    })
            for a, b in zip(maneuvers, maneuvers[1:]):
                a["end"] = max(a["begin"], b["begin"])
            toll_segments = _toll_segments(maneuvers, shape)
            routes.append({
                "summary": {
                    "time": r.get("duration", 0),
                    "length_km": r.get("distance", 0) / 1000,
                    "has_toll": bool(toll_segments),
                    "has_highway": any(m["highway"] for m in maneuvers),
                    "has_ferry": any(m["ferry"] for m in maneuvers),
                },
                "legs": [{"time": leg.get("duration", 0), "length_km": leg.get("distance", 0) / 1000}
                         for leg in r.get("legs", [])],
                "shape": shape,
                "maneuvers": maneuvers,
                "toll_segments": toll_segments,
                "toll_km": round(sum(s["length_km"] for s in toll_segments), 1),
            })
        return {"engine": "osrm", "routes": routes}


# manovre di Valhalla -> frecce delle corsie da tenere (indicazioni OSRM/OpenStreetMap)
_STRAIGHT = ("straight", "none")
_LANE_WANT = {
    8: _STRAIGHT, 17: _STRAIGHT, 22: _STRAIGHT,
    9: ("slight right", "right"), 18: ("slight right", "right"), 20: ("slight right", "right"), 23: ("slight right", "right"),
    10: ("right",), 11: ("sharp right", "right"),
    16: ("slight left", "left"), 19: ("slight left", "left"), 21: ("slight left", "left"), 24: ("slight left", "left"),
    15: ("left",), 14: ("sharp left", "left"),
    12: ("uturn",), 13: ("uturn",),
}


# bivi che Valhalla non annuncia: la strada prosegue con lo stesso nome e per lui è "dritto", ma sul posto la carreggiata
# si divide a Y in due strade simili (es. SP79 del Brocon a Pianazzi Bivio, Canal San Bovo) e non si capisce quale prendere
_FORK_TEXT = {
    "it": ("Al bivio tieni la sinistra", "Al bivio tieni la destra", " su {}"),
    "en": ("Keep left at the fork", "Keep right at the fork", " onto {}"),
    "de": ("An der Gabelung links halten", "An der Gabelung rechts halten", " auf {}"),
    "fr": ("À l'embranchement, restez à gauche", "À l'embranchement, restez à droite", " sur {}"),
    "es": ("En la bifurcación, mantente a la izquierda", "En la bifurcación, mantente a la derecha", " por {}"),
}
_FORK_USES = ("road", "ramp")  # niente vialetti, sentieri, piste, parcheggi, corsie di svolta
_ROAD_RANK = {"motorway": 7, "trunk": 6, "primary": 5, "secondary": 4, "tertiary": 3, "unclassified": 2,
              "residential": 1, "service_other": 0}


def _angle(a: float, b: float) -> float:
    """Differenza fra due direzioni in gradi, da -180 a 180 (positiva = b è a destra di a)."""
    return (b - a + 540) % 360 - 180


def _forks(edges: list[dict], offset: int) -> list[tuple[int, int, str]]:
    """Bivi a Y lungo il percorso (risposta di trace_attributes): [(indice della forma, 24 sinistra / 23 destra, nome)].

    Al nodo fra due tratti del percorso c'è un bivio se un'altra strada percorribile in questo verso parte quasi nella
    stessa direzione: entrambe entro 45° dalla direzione d'arrivo e a meno di 20° l'una dall'altra, fino a 35° se
    l'altra strada è di poco meno importante di quella del percorso (a Pianazzi Bivio la provinciale piega di 4° e la
    comunale prosegue a 28°: 32° fra le due). Una stradina di paese che si stacca di 30° da una provinciale invece non
    lascia dubbi e annunciarla sarebbe solo rumore.
    """
    out = []
    for e, nxt in zip(edges, edges[1:]):
        if not isinstance(e.get("end_heading"), (int, float)) or not isinstance(nxt.get("begin_heading"), (int, float)):
            continue
        turn = _angle(e["end_heading"], nxt["begin_heading"])
        if abs(turn) > 45:
            continue  # è già una svolta vera
        sides = set()
        for x in (e.get("end_node") or {}).get("intersecting_edges") or []:
            if (x.get("use") not in _FORK_USES or x.get("road_class") == "service_other"
                    or x.get("driveability") not in ("forward", "both")
                    or not isinstance(x.get("begin_heading"), (int, float))):
                continue
            other = _angle(e["end_heading"], x["begin_heading"])
            similar = _ROAD_RANK.get(x.get("road_class"), 0) >= _ROAD_RANK.get(nxt.get("road_class"), 0) - 1
            if abs(other) <= 45 and 3 <= abs(other - turn) <= (35 if similar else 20):
                sides.add("right" if other > turn else "left")
        if len(sides) == 1:  # con strade simili da entrambi i lati (tridente) l'indicazione confonderebbe
            out.append((offset + e.get("end_shape_index", 0), 24 if "right" in sides else 23,
                        ", ".join(nxt.get("names") or [])))
    return out


def _add_forks(route: dict, forks: list[tuple[int, int, str]], language: str) -> None:
    """Aggiunge le indicazioni "Al bivio tieni la sinistra/destra" dividendo la manovra in cui cade il bivio."""
    sh = route["shape"]
    cum = [0.0]
    for a, b in zip(sh, sh[1:]):
        cum.append(cum[-1] + _dist_m(a[0], a[1], b[0], b[1]))
    left, right, onto = _FORK_TEXT.get(language, _FORK_TEXT["it"])
    mans = route["maneuvers"]
    added = False
    for idx, kind, street in forks:
        if idx <= 0 or idx >= len(sh) - 1:
            continue
        for i, m in enumerate(mans):
            if not m["begin"] < idx < m["end"]:
                continue
            # vicino a una manovra di Valhalla l'indicazione c'è già (o si sovrapporrebbe)
            if cum[idx] - cum[m["begin"]] < 40 or cum[m["end"]] - cum[idx] < 40:
                break
            text = left if kind == 24 else right
            part = (cum[m["end"]] - cum[idx]) / max(1.0, cum[m["end"]] - cum[m["begin"]])
            new = {**m, "text": text + (onto.format(street) if street else "") + ".", "verbal": text + ".",
                   "alert": text + ".", "type": kind, "exit": None, "begin": idx,
                   "time": m["time"] * part, "length_km": round(m["length_km"] * part, 3),
                   "street": street or m["street"]}
            new.pop("lanes", None)
            m["end"] = idx
            m["time"] -= new["time"]
            m["length_km"] = round(m["length_km"] - new["length_km"], 3)
            mans.insert(i + 1, new)
            added = True
            break
    if added:
        # gli indici delle manovre sono cambiati: tratte a pagamento da rifare
        route["toll_segments"] = _toll_segments(mans, sh)
        route["toll_km"] = round(sum(s["length_km"] for s in route["toll_segments"]), 1)


def _osrm_lanes(intersections: list[dict]) -> list[dict] | None:
    """Corsie del primo incrocio (quello della manovra): [{"d": ["left", "straight"], "v": True}, ...]."""
    lanes = (intersections[0] if intersections else {}).get("lanes") or []
    out = [{"d": list(ln.get("indications") or ["none"]), "v": bool(ln.get("valid"))} for ln in lanes]
    return out if len(out) > 1 else None


def _dist_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    kx = 111320 * math.cos(math.radians(lat1))
    return math.hypot((lon2 - lon1) * kx, (lat2 - lat1) * 110540)


def _bearing(a: list[float], b: list[float]) -> float:
    kx = math.cos(math.radians(a[0]))
    return (math.degrees(math.atan2((b[1] - a[1]) * kx, b[0] - a[0])) + 360) % 360


def _nearest_index(shape: list[list[float]], point: list[float]) -> int:
    best, best_d = 0, float("inf")
    for i, p in enumerate(shape):
        d = (p[0] - point[0]) ** 2 + (p[1] - point[1]) ** 2
        if d < best_d:
            best, best_d = i, d
    return best


def _toll_segments(maneuvers: list[dict], shape: list[list[float]]) -> list[dict]:
    """Raggruppa le manovre consecutive a pagamento in tratte; per ognuna i punti da escludere."""
    segments: list[dict] = []
    current: dict | None = None
    for idx, m in enumerate(maneuvers):
        if not m["toll"]:
            current = None
            continue
        mid = shape[min((m["begin"] + m["end"]) // 2, len(shape) - 1)] if shape else [0, 0]
        if current is None:
            current = {"first": idx, "last": idx, "begin": m["begin"], "end": m["end"],
                       "length_km": 0.0, "names": [], "exclude": []}
            segments.append(current)
        current["last"] = idx
        current["end"] = m["end"]
        current["length_km"] += m["length_km"]
        current["exclude"].append({"lat": mid[0], "lon": mid[1]})
        for name in (m["street"] or "").split(", "):
            if name and name not in current["names"]:
                current["names"].append(name)
    for seg in segments:
        seg["length_km"] = round(seg["length_km"], 1)
        # prima le sigle delle autostrade italiane (A4, A21…), poi i nomi; le strade europee (E 70) per ultime
        names = sorted(seg["names"], key=lambda n: (0 if re.match(r"^A\d", n) else 2 if re.match(r"^E ?\d", n) else 1))
        seg["name"] = " / ".join(names[:2]) or "Tratta a pagamento"
        seg["start_text"] = maneuvers[seg["first"]]["text"]
        del seg["names"]
    return segments


_DIRS = {
    "left": "a sinistra", "right": "a destra", "slight left": "leggermente a sinistra",
    "slight right": "leggermente a destra", "sharp left": "decisamente a sinistra",
    "sharp right": "decisamente a destra", "straight": "dritto", "uturn": "con un'inversione a U",
}


def _osrm_text(step: dict) -> str:
    """Istruzione in italiano per un passo OSRM (OSRM non le genera)."""
    man = step.get("maneuver", {})
    kind = man.get("type", "")
    mod = _DIRS.get(man.get("modifier", ""), "")
    name = step.get("name") or step.get("ref") or ""
    on = f" su {name}" if name else ""
    if kind == "depart":
        return f"Parti{on}"
    if kind == "arrive":
        return "Sei arrivato a destinazione" if not mod or mod == "dritto" else f"La destinazione è {mod}"
    if kind in ("roundabout", "rotary", "exit roundabout", "exit rotary"):
        exit_no = man.get("exit")
        return f"Alla rotonda prendi la {exit_no}ª uscita{on}" if exit_no else f"Entra nella rotonda{on}"
    if kind == "on ramp":
        return f"Prendi la rampa {mod}{on}".replace("  ", " ")
    if kind == "off ramp":
        return f"Prendi l'uscita {mod}{on}".replace("  ", " ")
    if kind == "fork":
        return f"Al bivio tieni {mod}{on}"
    if kind == "merge":
        return f"Immettiti {mod}{on}".replace("  ", " ")
    if kind == "end of road":
        return f"Alla fine della strada svolta {mod}{on}"
    if kind in ("continue", "new name"):
        return f"Continua {mod}{on}".replace("  ", " ") if mod and mod != "dritto" else f"Prosegui{on}"
    if mod == "dritto":
        return f"Prosegui dritto{on}"
    return f"Svolta {mod}{on}" if mod else f"Prosegui{on}"
