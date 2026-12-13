"""Comandi websocket usati dal pannello."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


from __future__ import annotations

import asyncio
import re

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import homeassistant.helpers.config_validation as cv

from .api import NavigatorError
from .players import Players
from .pois import PoiError
from .weather import WeatherError
from .const import DATA_WS_REGISTERED, DOMAIN, LANGUAGES, MAX_EXCLUDE, MAX_POINTS, MODES, VERSION

POINT = vol.Schema(
    {
        vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
        vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
        vol.Optional("name", default=""): str,
        vol.Optional("address", default=""): str,
        # direzione di marcia (gradi) della partenza, nel ricalcolo in guida
        vol.Optional("heading"): vol.All(vol.Coerce(float), vol.Range(min=0, max=360)),
    },
    extra=vol.REMOVE_EXTRA,
)


@callback
def async_setup(hass: HomeAssistant) -> None:
    if hass.data.get(DATA_WS_REGISTERED):
        return
    for handler in (ws_info, ws_search, ws_reverse, ws_route, ws_place_save, ws_place_delete, ws_recent_clear, ws_nearby,
                    ws_poi_tile, ws_live, ws_weather, ws_trip_save, ws_trips, ws_trip, ws_trip_delete, ws_garage,
                    ws_garage_save, ws_trip_start, ws_trip_append, ws_trip_finish, ws_poi_tiles, ws_poi_info, ws_live_all, ws_garage_select, ws_cameras_area, ws_imagery, ws_layout, ws_speed_limit, ws_addons, ws_presence, ws_days, ws_day, ws_day_delete,
                    ws_player_register, ws_player_subscribe, ws_player_state, ws_player_sync, ws_playlists, ws_player_queue,
                    ws_music_folder, ws_log, ws_log_files, ws_remote_log, ws_settings, ws_junction, ws_junctions, ws_heights,
                    ws_daypoint, ws_gates, ws_gate_pass, ws_gate_test):
        websocket_api.async_register_command(hass, handler)
    hass.data[DATA_WS_REGISTERED] = True


def _data(hass: HomeAssistant):
    entry = hass.data.get(DOMAIN)
    if entry is None:
        raise NavigatorError("Navigator non è configurato")
    return entry.runtime_data


async def _run(connection, msg_id: int, coro) -> None:
    try:
        connection.send_result(msg_id, await coro)
    except (NavigatorError, PoiError, WeatherError) as err:
        connection.send_error(msg_id, "navigator_error", str(err))


def _home(hass: HomeAssistant) -> dict[str, Any]:
    return {"lat": hass.config.latitude, "lon": hass.config.longitude, "name": hass.config.location_name or "Casa"}


def _zones_and_people(hass: HomeAssistant) -> list[dict]:
    """Zone e persone/dispositivi con posizione, da usare come punti rapidi."""
    out = []
    for state in hass.states.async_all(("zone", "person", "device_tracker")):
        lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
        if lat is None or lon is None:
            continue
        if state.domain == "device_tracker" and state.attributes.get("source_type") not in (None, "gps"):
            continue
        out.append({
            "entity_id": state.entity_id,
            "name": state.attributes.get("friendly_name") or state.entity_id,
            "kind": state.domain,
            "lat": lat,
            "lon": lon,
        })
    return out


@websocket_api.websocket_command({vol.Required("type"): "navigator/info"})
@websocket_api.async_response
async def ws_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        data = _data(hass)
        from . import debuglog

        return {"version": VERSION, "home": _home(hass), "entities": _zones_and_people(hass),
                "debug_log": debuglog.get(hass) is not None, **data.places.as_dict()}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/search",
    vol.Required("query"): str,
    vol.Optional("lat"): vol.Coerce(float),
    vol.Optional("lon"): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_search(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        return {"results": await _data(hass).maps.search(msg["query"], msg.get("lat"), msg.get("lon"))}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/reverse",
    vol.Required("lat"): vol.Coerce(float),
    vol.Required("lon"): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_reverse(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        return await _data(hass).maps.reverse(msg["lat"], msg["lon"])

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/imagery",
    vol.Required("lat"): vol.Coerce(float),
    vol.Required("lon"): vol.Coerce(float),
    vol.Optional("zoom", default=17): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_imagery(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Data dello scatto della foto satellitare nel punto (metadati Esri World Imagery)."""
    async def go():
        return await _data(hass).maps.imagery(msg["lat"], msg["lon"], msg["zoom"])

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/poi_info",
    vol.Required("lat"): vol.Coerce(float),
    vol.Required("lon"): vol.Coerce(float),
    vol.Optional("name", default=""): vol.All(str, vol.Length(max=120)),
    vol.Optional("osm", default=""): vol.All(str, vol.Length(max=24)),
})
@websocket_api.async_response
async def ws_poi_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Scheda di un punto di interesse: orari, telefono, sito, indirizzo (OpenStreetMap tramite Nominatim)."""
    async def go():
        return await _data(hass).maps.poi_info(msg["lat"], msg["lon"], msg["name"], msg["osm"])

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/route",
    vol.Required("points"): vol.All([POINT], vol.Length(min=2, max=MAX_POINTS)),
    vol.Optional("mode", default="auto"): vol.In(list(MODES)),
    vol.Optional("avoid_tolls", default=False): bool,
    vol.Optional("avoid_highways", default=False): bool,
    vol.Optional("avoid_ferries", default=False): bool,
    vol.Optional("exclude", default=[]): vol.All([POINT], vol.Length(max=MAX_EXCLUDE)),
    vol.Optional("alternatives", default=True): bool,
    vol.Optional("language", default="it"): vol.In(list(LANGUAGES)),
})
@websocket_api.async_response
async def ws_route(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        data = _data(hass)
        result = await data.maps.route(
            msg["points"], msg["mode"], msg["avoid_tolls"], msg["avoid_highways"], msg["avoid_ferries"],
            msg["exclude"], msg["alternatives"], msg["language"],
        )
        dest = msg["points"][-1]
        if dest.get("name"):
            data.places.add_recent(dest["name"], dest.get("address", ""), dest["lat"], dest["lon"])
        result["recent"] = data.places.recent
        return result

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/place_save",
    # "id" è già il numero del messaggio WebSocket: l'identificativo del preferito da modificare si chiama place_id
    vol.Optional("place_id", default=""): str,
    vol.Required("name"): cv.string,
    vol.Optional("address", default=""): str,
    vol.Required("lat"): vol.Coerce(float),
    vol.Required("lon"): vol.Coerce(float),
    vol.Optional("icon", default=""): str,
})
@websocket_api.async_response
async def ws_place_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        data = _data(hass)
        place = data.places.save_favorite(msg["name"], msg["address"], msg["lat"], msg["lon"], msg["icon"], msg["place_id"])
        return {"place": place, **data.places.as_dict()}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/place_delete", vol.Required("place_id"): str})
@websocket_api.async_response
async def ws_place_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        data = _data(hass)
        data.places.delete_favorite(msg["place_id"])
        return data.places.as_dict()

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/recent_clear"})
@websocket_api.async_response
async def ws_recent_clear(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        data = _data(hass)
        data.places.clear_recent()
        return data.places.as_dict()

    await _run(connection, msg["id"], go())


LATLON = vol.All(vol.Length(min=2, max=2), [vol.Coerce(float)])


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/cameras_area",
    vol.Required("s"): vol.Coerce(float), vol.Required("w"): vol.Coerce(float),
    vol.Required("n"): vol.Coerce(float), vol.Required("e"): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_cameras_area(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Autovelox fissi nella zona visibile, per i punti di interesse sulla mappa."""
    async def go():
        return await _data(hass).pois.cameras_area(msg["s"], msg["w"], msg["n"], msg["e"])

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/nearby",
    vol.Required("category"): vol.In(["fuel", "cameras", "parking", "roadworks"]),
    vol.Optional("line"): vol.All([LATLON], vol.Length(min=1, max=8000)),
    vol.Optional("center"): POINT,
    vol.Optional("radius", default=500): vol.All(vol.Coerce(float), vol.Range(min=10, max=5000)),
})
@websocket_api.async_response
async def ws_nearby(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Distributori e autovelox lungo una linea (il percorso), parcheggi intorno a un punto."""
    async def go():
        pois = _data(hass).pois
        cat = msg["category"]
        if cat == "parking":
            c = msg.get("center") or {"lat": msg["line"][-1][0], "lon": msg["line"][-1][1]}
            return await pois.parking(c["lat"], c["lon"], msg["radius"])
        line = msg.get("line") or [[msg["center"]["lat"], msg["center"]["lon"]]]
        if cat == "fuel":
            return await pois.fuel(line, msg["radius"])
        if cat == "roadworks":
            return await pois.roadworks(line, msg["radius"])
        return await pois.cameras(line, msg["radius"])

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/poi_tile",
    vol.Required("x"): vol.All(vol.Coerce(int), vol.Range(min=-9000, max=9000)),
    vol.Required("y"): vol.All(vol.Coerce(int), vol.Range(min=-4500, max=4500)),
})
@websocket_api.async_response
async def ws_poi_tile(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Punti di interesse di un riquadro della mappa (OpenStreetMap via Overpass, in cache per un giorno)."""
    async def go():
        return await _data(hass).pois.poi_tile(msg["x"], msg["y"])

    await _run(connection, msg["id"], go())


# firma build ld-c6069ccbac69
def _admin(connection) -> None:
    """Live e tracce dei giorni: solo per gli amministratori di Home Assistant."""
    if not (connection.user and connection.user.is_admin):
        raise NavigatorError("Riservato agli amministratori")


def _user(connection) -> tuple[str, str]:
    user = connection.user
    if user is None:
        raise NavigatorError("Utente non riconosciuto")
    return user.id, user.name or "utente"


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/live",
    vol.Required("active"): bool,
    vol.Optional("eta"): vol.Coerce(float),
    vol.Optional("minutes"): vol.Coerce(int),
    vol.Optional("km"): vol.Coerce(float),
    vol.Optional("dest", default=""): str,
    vol.Optional("address", default=""): str,
    vol.Optional("mode", default=""): str,
    vol.Optional("lat"): vol.Coerce(float),
    vol.Optional("lon"): vol.Coerce(float),
    vol.Optional("arrived", default=False): bool,
    # per la scheda Live: dove sei adesso, verso dove vai, con che veicolo, il viaggio in corso
    vol.Optional("plat"): vol.Coerce(float),
    vol.Optional("plon"): vol.Coerce(float),
    vol.Optional("dir"): vol.Coerce(float),
    vol.Optional("speed"): vol.Coerce(float),
    vol.Optional("from", default=""): str,
    vol.Optional("trip_id", default=""): str,
    vol.Optional("vehicle"): dict,
})
@websocket_api.async_response
async def ws_live(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Stato della guida dell'utente collegato: aggiorna i suoi sensori (arrivo, tempo e distanza rimanenti)."""
    async def go():
        uid, name = _user(connection)
        data = {k: msg[k] for k in ("active", "eta", "minutes", "km", "dest", "address", "mode", "lat", "lon", "arrived",
                                    "plat", "plon", "dir", "speed", "from", "trip_id") if k in msg}
        v = msg.get("vehicle") or {}
        data["vehicle"] = {k: str(v.get(k) or "")[:40] for k in ("name", "plate", "type", "icon", "color")}
        await _data(hass).live.update(uid, name, data)
        if data.get("plat") is not None and data.get("plon") is not None:  # anche la traccia del giorno
            await _data(hass).trips.day_add(uid, data["plat"], data["plon"])
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/live_all"})
@websocket_api.async_response
async def ws_live_all(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Guide in corso di tutti gli utenti (scheda Live): posizione, arrivo, veicolo e traccia percorsa finora."""
    async def go():
        uid, _name = _user(connection)
        _admin(connection)
        data = _data(hass)
        out = []
        for user_id, st in data.live.active().items():
            track = []
            if st.get("trip_id"):
                t = await data.trips.get(user_id, st["trip_id"], last=600)
                track = list((t or {}).get("track") or [])
            if st.get("plat") is not None and st.get("plon") is not None:
                track.append([round(st["plat"], 5), round(st["plon"], 5)])
            out.append({**{k: v for k, v in st.items() if k != "trip_id"}, "user_id": user_id,
                        "name": data.live.users.get(user_id, ""), "me": user_id == uid, "track": track})
        out.sort(key=lambda x: x.get("eta") or 0)
        # utenti con Navigator aperto ma senza guida: dove sono e la loro traccia di oggi
        from homeassistant.util import dt as dt_util
        today = dt_util.now().strftime("%Y-%m-%d")
        for user_id, st in data.live.online().items():
            track = await data.trips.day_points(user_id, today, last=600)
            if st.get("plat") is not None:
                track.append([round(st["plat"], 5), round(st["plon"], 5)])
            out.append({**st, "active": False, "online": True, "user_id": user_id, "name": data.live.users.get(user_id, ""),
                        "me": user_id == uid, "track": track})
        return {"live": out}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/presence",
    vol.Required("plat"): vol.Coerce(float),
    vol.Required("plon"): vol.Coerce(float),
    vol.Optional("dir"): vol.Coerce(float),
    vol.Optional("speed"): vol.Coerce(float),
    vol.Optional("vehicle"): dict,
})
@websocket_api.async_response
async def ws_presence(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Navigator aperto senza guida: posizione per la scheda Live e punto della traccia del giorno."""
    async def go():
        uid, name = _user(connection)
        data = _data(hass)
        v = msg.get("vehicle") or {}
        data.live.set_presence(uid, name, {"plat": msg["plat"], "plon": msg["plon"], "dir": msg.get("dir"), "speed": msg.get("speed"),
                                           "vehicle": {k: str(v.get(k) or "")[:40] for k in ("name", "plate", "type", "icon", "color")}})
        await data.trips.day_add(uid, msg["plat"], msg["plon"])
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/days"})
@websocket_api.async_response
async def ws_days(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Tracce del giorno salvate (tutti gli utenti): giorno, utente, km, prima e ultima ora."""
    async def go():
        uid, _name = _user(connection)
        _admin(connection)
        data = _data(hass)
        days = await data.trips.days()
        for d in days:
            d["name"] = data.live.users.get(d["user_id"], "")
            d["me"] = d["user_id"] == uid
        return {"days": days, "admin": bool(connection.user and connection.user.is_admin)}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/day", vol.Required("user_id"): str, vol.Required("day"): str})
@websocket_api.async_response
async def ws_day(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        _user(connection)
        _admin(connection)
        segs = await _data(hass).trips.day_segments(msg["user_id"], msg["day"][:10])
        return {"track": [p for s in segs for p in s], "segs": segs}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/day_delete", vol.Required("user_id"): str, vol.Required("day"): str})
# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

@websocket_api.async_response
async def ws_day_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Cancella una traccia del giorno: la propria, o qualsiasi per un amministratore."""
    async def go():
        _user(connection)
        _admin(connection)
        await _data(hass).trips.day_delete(msg["user_id"], msg["day"][:10])
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/weather",
    vol.Required("points"): vol.All([vol.All(vol.Length(min=3, max=3), [vol.Coerce(float)])], vol.Length(min=1, max=40)),
})
@websocket_api.async_response
async def ws_weather(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Meteo previsto nei punti del percorso all'ora di passaggio (Open-Meteo)."""
    async def go():
        return {"points": await _data(hass).weather.along(msg["points"])}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/trip_save", vol.Required("trip"): dict})
@websocket_api.async_response
async def ws_trip_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Salva nel diario dell'utente collegato un viaggio appena finito."""
    async def go():
        uid, _name = _user(connection)
        t = msg["trip"]
        trip = {k: t.get(k) for k in ("start", "end", "from", "to", "mode", "km", "duration", "avg", "max")}
        veh = t.get("vehicle") if isinstance(t.get("vehicle"), dict) else {}
        trip["vehicle"] = {k: str(veh.get(k) or "")[:40] for k in ("id", "name", "plate", "type")}
        trip["track"] = [[round(float(p[0]), 5), round(float(p[1]), 5)] for p in (t.get("track") or []) if len(p) >= 2][:50000]
        item = await _data(hass).trips.add(uid, trip)
        if item["id"]:
            hass.async_create_task(_trip_elev(hass, uid, item["id"]))
        return {"id": item["id"]}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/trips"})
@websocket_api.async_response
async def ws_trips(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Diario dei viaggi dell'utente collegato (senza le tracce)."""
    async def go():
        uid, _name = _user(connection)
        return {"trips": await _data(hass).trips.summaries(uid)}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/trip", vol.Required("trip_id"): str})
@websocket_api.async_response
async def ws_trip(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        uid, _name = _user(connection)
        trip = await _data(hass).trips.get(uid, msg["trip_id"])
        if trip is None:
            raise NavigatorError("Viaggio non trovato")
        if "elev" not in trip and trip.get("status") != "in_corso" and len(trip.get("track") or []) > 1:
            # viaggi salvati prima del dislivello: si calcola la prima volta che si aprono
            e = await _data(hass).maps.elevation(trip["track"])
            if e:  # se il servizio non risponde si riprova la prossima volta
                trip["elev"] = e
                await _data(hass).trips.set_info(trip["id"], {"elev": e})
        return trip

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/trip_delete", vol.Required("trip_id"): str})
@websocket_api.async_response
async def ws_trip_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        uid, _name = _user(connection)
        await _data(hass).trips.delete(uid, msg["trip_id"])
        return {"trips": await _data(hass).trips.summaries(uid)}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/garage"})
@websocket_api.async_response
async def ws_garage(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Veicoli del garage dell'utente collegato."""
    async def go():
        uid, _name = _user(connection)
        trips = _data(hass).trips
        return {"vehicles": trips.vehicles(uid), "selected": trips.selected.get(uid, "")}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/garage_select", vol.Required("vehicle_id"): str})
@websocket_api.async_response
async def ws_garage_select(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Veicolo scelto dall'utente collegato, ricordato per le prossime volte."""
    async def go():
        uid, _name = _user(connection)
        _data(hass).trips.select(uid, msg["vehicle_id"])
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/garage_save", vol.Required("vehicles"): [dict]})
@websocket_api.async_response
async def ws_garage_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        uid, _name = _user(connection)
        return {"vehicles": _data(hass).trips.set_vehicles(uid, msg["vehicles"])}

    await _run(connection, msg["id"], go())


async def _trip_elev(hass: HomeAssistant, user_id: str, trip_id: str) -> None:
    """Dislivello della traccia registrata, salvato nel viaggio (in sottofondo: Esci non lo aspetta)."""
    data = _data(hass)
    t = await data.trips.get(user_id, trip_id)
    if t and len(t.get("track") or []) > 1:
        e = await data.maps.elevation(t["track"])
        if e:
            await data.trips.set_info(trip_id, {"elev": e})


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/layout",
    vol.Required("profile"): str,
    vol.Optional("data"): dict,
})
@websocket_api.async_response
async def ws_layout(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Posizioni dei riquadri della guida (barra, croce, velocità) per un profilo condiviso, es. lo schermo dell'auto."""
    async def go():
        trips = _data(hass).trips
        if "data" in msg:
            return {"data": trips.set_layout(msg["profile"], msg["data"])}
        return {"data": trips.layouts.get(msg["profile"][:40], {})}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/junction",
    vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
    vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
    vol.Optional("round", default=False): bool,
    vol.Optional("long", default=False): bool,
})
@websocket_api.async_response
async def ws_junction(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Primi metri delle strade alternative all'incrocio/rotatoria di una svolta (linee grigie in guida)."""
    async def go():
        from . import debuglog

        r = await _data(hass).pois.junction(msg["lat"], msg["lon"], msg["round"], msg["long"])
        debuglog.log(hass, "incroci", f"{msg['lat']:.5f},{msg['lon']:.5f}: "
                     + (f"Overpass non risponde ({r['error']})" if r.get("error")
                        else f"{r.get('ways', '?')} strade vicine, {len(r.get('lines') or [])} linee grigie"))
        return r

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/junctions",
    vol.Required("points"): vol.All([vol.Schema({
        vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
        vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
        vol.Optional("round", default=False): bool,
        vol.Optional("long", default=False): bool,
    }, extra=vol.REMOVE_EXTRA)], vol.Length(max=80)),
})
@websocket_api.async_response
async def ws_junctions(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Strade alternative di tutte le svolte di un percorso in una volta (preparate in sottofondo)."""
    async def go():
        from . import debuglog

        items = await _data(hass).pois.junctions([(p["lat"], p["lon"], p["round"], p["long"]) for p in msg["points"]])
        bad = sum(1 for i in items if i.get("error"))
        debuglog.log(hass, "incroci", f"percorso: {len(items)} svolte, {sum(1 for i in items if i.get('lines'))} con "
                     f"strade alternative{f', {bad} non scaricate (Overpass)' if bad else ''}")
        return {"items": items}

    await _run(connection, msg["id"], go())


# ---------------------------------------------------------------- automatizza al passaggio
_LL = vol.All([vol.Coerce(float)], vol.Length(min=2, max=2))
# entità che un automatismo può comandare e i comandi possibili (il primo è quello predefinito)
GATE_SERVICES = {
    "script": ["turn_on"], "scene": ["turn_on"], "automation": ["trigger"],
    "button": ["press"], "input_button": ["press"],
    "switch": ["toggle", "turn_on", "turn_off"], "light": ["toggle", "turn_on", "turn_off"],
    "input_boolean": ["toggle", "turn_on", "turn_off"], "fan": ["toggle", "turn_on", "turn_off"],
    "cover": ["toggle", "open_cover", "close_cover"], "lock": ["unlock", "lock"],
}


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/gates",
    vol.Optional("gate"): vol.Schema({
        vol.Optional("id"): vol.All(str, vol.Length(max=40)),
        vol.Required("name"): vol.All(str, vol.Length(max=80)),
        vol.Required("a"): _LL,
        vol.Required("b"): _LL,
        vol.Required("dir"): vol.In([1, -1]),
        vol.Optional("action", default=""): vol.All(str, vol.Length(max=120)),
        vol.Optional("service", default=""): vol.All(str, vol.Length(max=40)),
        # più azioni, eseguite in ordine (action/service restano la prima, per le barriere salvate prima)
        vol.Optional("actions"): vol.All([vol.Schema({
            vol.Required("action"): vol.All(str, vol.Length(min=1, max=120)),
            vol.Optional("service", default=""): vol.All(str, vol.Length(max=40)),
        })], vol.Length(max=20)),
        # non ripetere: se queste entità (es. il relè del cancello, anche se scatta per 1 secondo) sono cambiate negli
        # ultimi skip_s secondi, le azioni non partono (aperto a mano poco prima: un secondo comando lo richiuderebbe)
        vol.Optional("skip_s"): vol.All(vol.Coerce(int), vol.Range(min=0, max=900)),
        vol.Optional("watch"): vol.All([vol.All(str, vol.Length(max=120))], vol.Length(max=10)),
    }),
    vol.Optional("remove"): str,
})
@websocket_api.async_response
async def ws_gates(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Linee "automatizza al passaggio": elenco, aggiunta/modifica (solo amministratori), eliminazione."""
    async def go():
        trips = _data(hass).trips
        if "gate" in msg or "remove" in msg:
            _admin(connection)
            g = dict(msg["gate"]) if "gate" in msg else None
            if g is not None:
                import secrets as _s

                g["id"] = g.get("id") or _s.token_hex(6)
                acts = g.get("actions")
                if acts is None:
                    acts = [{"action": g["action"], "service": g.get("service", "")}] if g.get("action") else []
                for x in acts:
                    dom = x["action"].split(".", 1)[0]
                    if dom not in GATE_SERVICES:
                        raise NavigatorError("entità non comandabile da un automatismo")
                    if x.get("service") not in GATE_SERVICES[dom]:
                        x["service"] = GATE_SERVICES[dom][0]
                g["actions"] = acts
                g["action"] = acts[0]["action"] if acts else ""
                g["service"] = acts[0]["service"] if acts else ""
            return {"gates": trips.set_gate(g, msg.get("remove"))}
        return {"gates": trips.gates}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/gate_test",
    vol.Required("day"): vol.All(str, vol.Length(min=10, max=10)),
    vol.Optional("user_id"): str,
})
@websocket_api.async_response
async def ws_gate_test(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Prova delle barriere sulla traccia di un giorno (punti salvati, senza comandare niente): dove la traccia taglia
    ogni linea, a che ora, se nel verso della freccia e con che angolo."""
    import math

    async def go():
        uid, _name = _user(connection)
        who = msg.get("user_id") or uid
        if who != uid:
            _admin(connection)
        rows = await hass.async_add_executor_job(_data(hass).trips._db.raw_day, who, msg["day"])
        out = []
        for g in _data(hass).trips.gates:
            a, b = g["a"], g["b"]
            kx = 111320 * math.cos(math.radians(a[0]))
            xy = lambda p: ((p[1] - a[1]) * kx, (p[0] - a[0]) * 110540)  # noqa: E731
            A, B = xy(a), xy(b)
            cr = lambda o, p, q: (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])  # noqa: E731
            hits = []
            near = None
            for i in range(1, len(rows)):
                (t1, la1, lo1), (t2, la2, lo2) = rows[i - 1], rows[i]
                p1, p2 = xy((la1, lo1)), xy((la2, lo2))
                dm = min(math.hypot(p2[0] - (A[0] + B[0]) / 2, p2[1] - (A[1] + B[1]) / 2), 1e9)
                if near is None or dm < near[0]:
                    near = (dm, t2)
                s1, s2, s3, s4 = cr(A, B, p1), cr(A, B, p2), cr(p1, p2, A), cr(p1, p2, B)
                if not (s1 * s2 < 0 and s3 * s4 < 0):
                    continue
                # verso: arrivati dalla parte della freccia (stesso calcolo del pannello: dir 1 = lato opposto)
                ok = (s2 > 0) if g.get("dir", 0) != 1 else (s2 < 0)
                hits.append({"ts": t2, "ok": ok, "gap": int(t2 - t1), "dist": int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]))})
            out.append({"id": g["id"], "name": g.get("name", ""), "hits": hits,
                        "near_m": int(near[0]) if near else None, "near_ts": near[1] if near else None})
        return {"points": len(rows), "gates": out}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/gate_pass",
    vol.Required("gate_id"): vol.All(vol.Coerce(str), vol.Length(max=40)),  # ("id" è il numero del messaggio)
})
@websocket_api.async_response
async def ws_gate_pass(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Passaggio sulla linea nel verso della freccia: evento "navigator_passaggio" in Home Assistant (per le
    automazioni) e, se scelta, l'azione collegata (script, automazione o scena)."""
    async def go():
        uid, name = _user(connection)
        g = next((x for x in _data(hass).trips.gates if str(x.get("id")) == msg["gate_id"]), None)
        if g is None:
            raise NavigatorError("linea non trovata")
        acts = g.get("actions")
        if acts is None:  # barriera salvata prima delle azioni multiple
            acts = [{"action": g["action"], "service": g.get("service", "")}] if g.get("action") else []
        ids = [x["action"] for x in acts]
        hass.bus.async_fire("navigator_passaggio", {"gate_id": g["id"], "name": g.get("name", ""), "user_id": uid,
                                                     "user": name, "action": ids[0] if ids else "", "actions": ids})
        from . import debuglog

        # le azioni partono una dopo l'altra, nell'ordine della lista; se una non va le altre partono lo stesso.
        # Comandata da poco (meno di 2 minuti: aperto a mano o col tasto all'arrivo perché la barriera non era
        # ancora scattata) si salta: un secondo comando lo richiuderebbe
        import time as _t

        skip_s = int(g.get("skip_s", 120))
        recent = None
        if skip_s > 0:  # entità da controllare: quelle scelte, altrimenti le azioni stesse
            for e in (g.get("watch") or [x["action"] for x in acts]):
                st = hass.states.get(e)
                if st is None:
                    continue
                ago = _t.time() - max(st.last_changed.timestamp(), st.last_updated.timestamp())
                if ago < skip_s:
                    recent = (e, int(ago))
                    break
        skipped = [x["action"] for x in acts] if recent else []
        if recent:
            debuglog.log(hass, "passaggi", f"azioni saltate: {recent[0]} cambiata {recent[1]} s fa (limite {skip_s} s)")
        for x in acts:
            act = x["action"]
            if recent:
                continue
            dom = act.split(".", 1)[0]
            ok = GATE_SERVICES.get(dom) or []
            svc = x.get("service") if x.get("service") in ok else (ok[0] if ok else None)
            if not svc:
                continue
            st0 = hass.states.get(act)
            try:
                await hass.services.async_call(dom, svc, {"entity_id": act}, blocking=False)
                # stato prima e 3 s dopo il comando: per capire se il cancello ha ricevuto l'impulso (con "inverti" un
                # relè rimasto acceso in Home Assistant si spegne invece di dare l'impulso)
                debuglog.log(hass, "passaggi", f"{act}.{svc}: stato prima \"{st0.state if st0 else '?'}\"")

                async def _after(e=act):
                    await asyncio.sleep(3)
                    st1 = hass.states.get(e)
                    debuglog.log(hass, "passaggi", f"{e}: stato 3 s dopo \"{st1.state if st1 else '?'}\"")

                hass.async_create_task(_after())
            except Exception as err:  # noqa: BLE001
                debuglog.log(hass, "passaggi", f"azione {act} non eseguita: {err}")
        debuglog.log(hass, "passaggi", f"{name} ha passato \"{g.get('name', '')}\"{(' → ' + ', '.join(ids)) if ids else ''}")
        return {"ok": True, "skipped": skipped}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/daypoint",
    vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
    vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
})
@websocket_api.async_response
async def ws_daypoint(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Punto della traccia del giorno mandato in guida a ogni ~25 m (prima solo con l'aggiornamento Live ogni 10 s)."""
    async def go():
        uid, _name = _user(connection)
        await _data(hass).trips.day_add(uid, msg["lat"], msg["lon"])
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/heights",
    vol.Required("points"): vol.All(list, vol.Length(max=1500)),
})
@websocket_api.async_response
async def ws_heights(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Quote lungo il percorso (per la strada "scavata" nella vista 3D)."""
    async def go():
        return {"heights": await _data(hass).maps.heights(msg["points"])}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/settings",
    vol.Optional("data"): dict,
    vol.Optional("t", default=0): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Impostazioni del pannello dell'utente collegato: le salva (con data) o le restituisce ({t, data})."""
    async def go():
        uid, _name = _user(connection)
        trips = _data(hass).trips
        if "data" in msg:
            return trips.set_settings(uid, msg["data"], msg["t"])
        return trips.settings.get(uid) or {}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/addons",
    vol.Optional("add"): dict,
    vol.Optional("url"): str,
    vol.Optional("remove"): str,
    vol.Optional("enable"): str,
    vol.Optional("on", default=True): bool,
    vol.Optional("where_id"): str,
    vol.Optional("where"): vol.In(["both", "guida", "plan"]),
    vol.Optional("values"): dict,
})
@websocket_api.async_response
async def ws_addons(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add-on installati (finestre sulla mappa). Con "add" aggiunge o aggiorna, con "remove" toglie, con "enable" (e
    "on") attiva o disattiva; risponde sempre con l'elenco aggiornato."""
    async def go():
        trips = _data(hass).trips
        add = msg.get("add")
        if msg.get("url"):  # installazione da un indirizzo: lo zip lo scarica Home Assistant (niente scelta del file)
            add = await _addon_download(hass, msg["url"])
        if add is not None or any(k in msg for k in ("remove", "enable", "where_id")):
            try:
                return {"addons": await trips.addon_change(add, msg.get("remove"), msg.get("enable"), msg["on"],
                                                           msg.get("where_id"), msg.get("where"), msg.get("values"))}
            except ValueError as err:
                raise NavigatorError(str(err)) from err
        return {"addons": trips.addons}

    await _run(connection, msg["id"], go())


async def _addon_download(hass: HomeAssistant, url: str) -> dict:
    import aiohttp
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .trips import addon_from_zip

    url = url.strip()
    if not url.startswith(("https://", "http://")) or len(url) > 500:
        raise NavigatorError("l'indirizzo deve iniziare con https://")
    try:
        async with async_get_clientsession(hass).get(url, timeout=aiohttp.ClientTimeout(total=30),
                                                     headers={"User-Agent": f"HomeAssistant-Navigator/{VERSION}"}) as resp:
            if resp.status != 200:
                raise NavigatorError(f"download non riuscito (errore {resp.status})")
            raw = await resp.content.read(6_000_001)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise NavigatorError(f"download non riuscito: {err.__class__.__name__}") from err
    if len(raw) > 6_000_000:
        raise NavigatorError("il file è troppo grande")
    try:
        return await hass.async_add_executor_job(addon_from_zip, raw)
    except ValueError as err:
        raise NavigatorError(str(err)) from err


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/speed_limit",
    vol.Required("lat"): vol.Coerce(float),
    vol.Required("lon"): vol.Coerce(float),
    vol.Optional("heading"): vol.Coerce(float),
})
@websocket_api.async_response
async def ws_speed_limit(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Limite della strada su cui si è adesso (anche senza percorso): per il riquadro della velocità."""
    async def go():
        return {"limit": await _data(hass).maps.speed_limit_at(msg["lat"], msg["lon"], msg.get("heading"))}

    await _run(connection, msg["id"], go())


def _vehicle(v) -> dict:
    v = v if isinstance(v, dict) else {}
    return {k: str(v.get(k) or "")[:40] for k in ("id", "name", "plate", "type")}


def _points(raw) -> list[list[float]]:
    return [[round(float(p[0]), 5), round(float(p[1]), 5)] for p in (raw or []) if isinstance(p, (list, tuple)) and len(p) >= 2][:5000]


@websocket_api.websocket_command({vol.Required("type"): "navigator/trip_start", vol.Required("trip"): dict})
@websocket_api.async_response
async def ws_trip_start(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Crea il viaggio alla partenza: i punti arrivano man mano (trip_append), anche se la guida non finisce con Esci."""
    async def go():
        uid, _name = _user(connection)
        t = msg["trip"]
        meta = {k: str(t.get(k) or "")[:80] for k in ("from", "to", "mode")}
        meta["start"] = float(t.get("start") or 0) or None
        meta["vehicle"] = _vehicle(t.get("vehicle"))
        return {"id": (await _data(hass).trips.start(uid, meta))["id"]}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/trip_append",
    vol.Required("trip_id"): str,
    vol.Optional("points", default=[]): list,
    vol.Optional("stats", default={}): dict,
})
@websocket_api.async_response
async def ws_trip_append(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        uid, _name = _user(connection)
        st = msg["stats"]
        stats = {k: float(st[k]) for k in ("km", "duration", "avg", "max", "end") if isinstance(st.get(k), (int, float))}
        if st.get("to"):
            stats["to"] = str(st["to"])[:80]
        ok = await _data(hass).trips.append(uid, msg["trip_id"], _points(msg["points"]), stats)
        if not ok:
            raise NavigatorError("Viaggio non trovato")
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({vol.Required("type"): "navigator/trip_finish", vol.Required("trip_id"): str})
@websocket_api.async_response
async def ws_trip_finish(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        uid, _name = _user(connection)
        if await _data(hass).trips.finish(uid, msg["trip_id"]):
            hass.async_create_task(_trip_elev(hass, uid, msg["trip_id"]))
        return {"ok": True}

    await _run(connection, msg["id"], go())


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/poi_tiles",
    vol.Required("tiles"): vol.All([vol.All(vol.Length(min=2, max=2), [vol.Coerce(int)])], vol.Length(min=1, max=16)),
    vol.Optional("kinds", default=[]): [str],
})
@websocket_api.async_response
async def ws_poi_tiles(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Punti di interesse di più riquadri con una sola richiesta a Overpass (quelli già in memoria non si richiedono)."""
    async def go():
        return await _data(hass).pois.poi_tiles([(x, y) for x, y in msg["tiles"]], msg["kinds"])

    await _run(connection, msg["id"], go())


# ---------------------------------------------------------------- lettori NaviHA (musica sul telefono)
_PID = vol.All(str, vol.Match(r"^[a-z0-9_]{4,40}$"))


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/player_register",
    vol.Required("player_id"): _PID,
    vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
})
@websocket_api.async_response
async def ws_player_register(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    user = connection.user.name if connection.user else None
    await _data(hass).players.register(msg["player_id"], Players.full_name(msg["name"], user), " ".join(msg["name"].split()))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "navigator/player_subscribe", vol.Required("player_id"): _PID})
@callback
def ws_player_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Comandi per il lettore di questo telefono (play, pausa, volume…), finché la pagina resta aperta."""
    mid = msg["id"]

    @callback
    def send(cmd: dict) -> None:
        connection.send_message(websocket_api.event_message(mid, cmd))

    connection.subscriptions[mid] = _data(hass).players.subscribe(msg["player_id"], send)
    connection.send_result(mid)


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/player_queue",
    vol.Required("player_id"): _PID,
    vol.Required("items"): vol.All([vol.Schema({vol.Optional("id", default=""): vol.All(str, vol.Length(max=600)),
                                                vol.Optional("title", default=""): vol.All(str, vol.Length(max=300))},
                                               extra=vol.REMOVE_EXTRA)], vol.Length(max=500)),
})
@callback
def ws_player_queue(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Ordine dei brani mandato a Music Assistant dal pannello: serve a scaricare in anticipo i 2 successivi."""
    data = hass.data.get(DOMAIN)
    players = getattr(getattr(data, "runtime_data", None), "players", None)
    if players is not None:
        players.queues[msg["player_id"]] = msg["items"]
        from . import debuglog

        debuglog.log(hass, f"lettore {msg['player_id']}", f"elenco dei brani dal pannello: {len(msg['items'])} "
                     f"(primi: {', '.join(repr(i['title']) for i in msg['items'][:3])})")
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/player_state",
    vol.Required("player_id"): _PID,
    vol.Optional("state"): vol.In(["idle", "playing", "paused", "buffering"]),
    vol.Optional("volume"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("position"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("duration"): vol.All(vol.Coerce(float), vol.Range(min=0)),
})
@callback
def ws_player_state(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    st = {k: msg[k] for k in ("state", "volume", "position", "duration") if k in msg}
    _data(hass).players.set_state(msg["player_id"], st)
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/player_sync",
    vol.Required("player_id"): _PID,
    vol.Optional("title"): vol.All(str, vol.Length(max=300)),
    vol.Optional("queue_ready"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Optional("paths"): vol.All([vol.All(str, vol.Length(max=1000))], vol.Length(max=50)),
})
@callback
def ws_player_sync(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Dall'app: brano che sta suonando, brani pronti in coda e brani suonati da sola senza rete (galleria)."""
    ent = _data(hass).players.entities.get(msg["player_id"])
    if ent is not None and hasattr(ent, "app_sync"):
        ent.app_sync(msg.get("title") or "", msg.get("queue_ready") or 0, msg.get("paths") or [])
    connection.send_result(msg["id"])


# ---------------------------------------------------------------- playlist non vuote (finestra Musica)
# Molte playlist possono risultare vuote (es. file su un disco di rete spento): Navigator le conta in sottofondo,
# sfogliando il lettore come fa il pannello Media, e il pannello mostra solo quelle con almeno 2 brani. Il conteggio
# resta in memoria per 6 ore (o finché non si chiede di rifarlo).
_PL_TTL = 6 * 3600


async def _count_playlists(hass: HomeAssistant, entity_id: str) -> list[dict]:
    import asyncio
    import time as _t

    from homeassistant.components.media_player import DATA_COMPONENT

    player = hass.data[DATA_COMPONENT].get_entity(entity_id)
    if player is None:
        raise NavigatorError("lettore non trovato")
    root = await player.async_browse_media()
    node = next((c for c in (root.children or []) if "playlist" in (c.title or "").lower()), None)
    if node is None:
        raise NavigatorError("nessuna cartella Playlist nel lettore")
    folder = await player.async_browse_media(node.media_content_type, node.media_content_id)
    sem = asyncio.Semaphore(4)

    async def count(c) -> dict:
        async with sem:
            try:
                n = len((await asyncio.wait_for(
                    player.async_browse_media(c.media_content_type, c.media_content_id), 25)).children or [])
            except Exception:  # noqa: BLE001 - playlist non leggibile (es. disco di rete spento): vuota
                n = 0
        return {"id": c.media_content_id, "title": c.title, "count": n}

    out = await asyncio.gather(*(count(c) for c in (folder.children or [])[:400]))
    hass.data.setdefault("navigator_playlists", {})[entity_id] = {"t": _t.time(), "items": out}
    return out


def playlist_players(hass: HomeAssistant) -> list[str]:
    """Lettori delle finestre Musica attive (add-on con un elenco che ha una scheda Playlist)."""
    out = []
    try:
        addons = _data(hass).trips.addons
    except NavigatorError:
        return out
    for a in addons:
        if not a.get("enabled"):
            continue
        vals = a.get("values") or {}
        for b in (a.get("window") or {}).get("buttons") or []:
            lst = b.get("list") or {}
            tabs = lst.get("tabs") or []
            if not lst.get("browse") or not any("playlist" in (" ".join(t.get("path") or []) + " " + (t.get("label") or "")).lower()
                                                for t in tabs):
                continue
            ent = re.sub(r"\{([a-z0-9_]+)\}", lambda m: str(vals.get(m.group(1), "")), lst["browse"])
            if ent.startswith("media_player.") and ent not in out:
                out.append(ent)
    return out


async def refresh_playlists(hass: HomeAssistant) -> None:
    """Conteggio delle playlist fatto da Home Assistant da solo (all'avvio e ogni 6 ore), senza aspettare l'app."""
    for ent in playlist_players(hass):
        if hass.states.get(ent) is None:
            continue
        try:
            await _count_playlists(hass, ent)
        except Exception:  # noqa: BLE001 - lettore non sfogliabile: si riprova al giro dopo
            pass


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/playlists",
    vol.Required("entity_id"): str,
    vol.Optional("refresh", default=False): bool,
})
@websocket_api.async_response
async def ws_playlists(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    import asyncio
    import time as _t

    cache = hass.data.setdefault("navigator_playlists", {})
    busy = hass.data.setdefault("navigator_playlists_busy", {})
    eid = msg["entity_id"]
    c = cache.get(eid)
    if c and not msg["refresh"] and _t.time() - c["t"] < _PL_TTL:
        items = c["items"]
    else:
        task = busy.get(eid)
        if task is None or task.done():
            task = busy[eid] = hass.async_create_task(_count_playlists(hass, eid))
        try:
            items = await asyncio.shield(task)
        except NavigatorError as err:
            connection.send_error(msg["id"], "navigator_error", str(err))
            return
        except Exception as err:  # noqa: BLE001
            connection.send_error(msg["id"], "navigator_error", f"conteggio non riuscito: {err}")
            return
    connection.send_result(msg["id"], {"items": items, "ok": [i["id"] for i in items if i["count"] >= 2]})


# ---------------------------------------------------------------- cartella della musica (finestra Musica)
# Music Assistant apre la cartella condivisa del NAS dentro il SUO contenitore: Home Assistant non la vede. Per dare al
# telefono il file originale intero, la stessa cartella va collegata anche in Home Assistant come archiviazione di
# rete "Media" (/media/<nome>). Questo comando lo fa dal pannello, chiedendolo al Supervisor (solo Home Assistant OS
# o Supervised: nelle installazioni Docker/Core il Supervisor non c'è).
async def _supervisor(hass: HomeAssistant, method: str, path: str, payload: dict | None = None) -> Any:
    import os

    import aiohttp

    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    host, token = os.environ.get("SUPERVISOR"), os.environ.get("SUPERVISOR_TOKEN")
    if not host or not token:
        raise NavigatorError("questa installazione di Home Assistant non ha il Supervisor: collega la cartella a mano")
    try:
        resp = await async_get_clientsession(hass).request(
            method, f"http://{host}{path}", json=payload, headers={"Authorization": f"Bearer {token}"},
            timeout=aiohttp.ClientTimeout(total=60))
        data = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise NavigatorError(f"Supervisor non raggiungibile: {err}") from err
    if not isinstance(data, dict) or data.get("result") != "ok":
        raise NavigatorError((data or {}).get("message") or f"il Supervisor ha risposto {resp.status}")
    return data.get("data")


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/music_folder",
    vol.Optional("action", default="status"): vol.In(["status", "create"]),
    vol.Optional("name", default="Musica_NAS"): vol.Match(r"^[A-Za-z0-9_]{1,40}$"),
    vol.Optional("server", default=""): vol.All(str, vol.Length(max=200)),
    vol.Optional("share", default=""): vol.All(str, vol.Length(max=200)),
    vol.Optional("username", default=""): vol.All(str, vol.Length(max=200)),
    vol.Optional("password", default=""): vol.All(str, vol.Length(max=200)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_music_folder(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    async def go():
        if msg["action"] == "create":
            server = msg["server"].strip().strip("/\\")
            share = msg["share"].strip().strip("/\\")
            if not server or not share:
                raise NavigatorError("servono il server e la cartella condivisa (come in Music Assistant)")
            body = {"name": msg["name"], "usage": "media", "type": "cifs", "server": server, "share": share}
            if msg["username"]:
                body["username"] = msg["username"]
                body["password"] = msg["password"]
            await _supervisor(hass, "post", "/mounts", body)
            players = getattr(_data(hass), "players", None)
            if players is not None:
                players._bases_c = None  # la nuova cartella va cercata subito, non fra 10 minuti
        data = await _supervisor(hass, "get", "/mounts")
        mounts = [{"name": m.get("name"), "server": m.get("server"), "share": m.get("share"), "state": m.get("state")}
                  for m in (data or {}).get("mounts") or [] if m.get("usage") == "media"]
        return {"mounts": mounts}

    await _run(connection, msg["id"], go())


# ---------------------------------------------------------------- registro dettagliato (debug)
@websocket_api.websocket_command({
    vol.Required("type"): "navigator/log",
    vol.Optional("src", default="pannello"): vol.All(str, vol.Length(max=80)),
    vol.Required("lines"): vol.All([vol.All(str, vol.Length(max=4000))], vol.Length(max=1000)),
})
@callback
def ws_log(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Righe del pannello (anche nell'app NaviHA) nel registro dettagliato. Spento: non si salva niente, e la risposta
    dice al pannello di smettere di mandarle."""
    from . import debuglog

    dl = debuglog.get(hass)
    if dl is not None:
        import time as _t

        dl.app_seen = _t.time()  # le manda solo l'app NaviHA aperta: da adesso (per un minuto) si registra anche il backend
        user = connection.user.name if connection.user else "?"
        src = f"{msg['src']} · {user}"
        for line in msg["lines"]:
            dl.add(src, line, force=True)
    connection.send_result(msg["id"], {"enabled": dl is not None})


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/remote_log",
    vol.Optional("on"): bool,
    vol.Optional("days", default=3): vol.All(int, vol.Range(min=1, max=7)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_remote_log(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Accesso remoto ai registri (sola lettura, con chiave): stato, oppure acceso per N giorni / spento."""
    import time as _t

    from . import debuglog

    st = await debuglog.remote_load(hass)
    if "on" in msg:
        await debuglog.remote_set(hass, msg["on"], msg["days"])
    d = st["data"] if "on" not in msg else hass.data[debuglog.REMOTE_KEY]["data"]
    on = bool(d.get("key")) and _t.time() < d.get("until", 0)
    connection.send_result(msg["id"], {"on": on, "key": d.get("key") if on else None, "until": d.get("until") if on else None,
                                       "url": "/api/navigator/remote-log"})


@websocket_api.websocket_command({
    vol.Required("type"): "navigator/log_files",
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_log_files(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Elenco dei file del registro (si scaricano da /api/navigator/log/<nome>, vedi debuglog.LogView)."""
    from . import debuglog

    dl = debuglog.get(hass) or debuglog.DebugLog(hass)  # spento: si possono comunque leggere i giorni rimasti
    if dl is debuglog.get(hass):
        await dl._flush()  # le ultime righe ancora in memoria, così il file è aggiornato
    try:
        connection.send_result(msg["id"], {"enabled": debuglog.get(hass) is not None,
                                           "files": await hass.async_add_executor_job(dl.files)})
    except (OSError, ValueError) as err:
        connection.send_error(msg["id"], "navigator_error", str(err))
