"""Navigator: mappe, ricerca di destinazioni e itinerari nella barra laterale di Home Assistant."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import services, ws_api
from .api import MapServices
from .const import (
    CONF_DEBUG_LOG,
    CONF_NOMINATIM_URL,
    CONF_OSRM_URL,
    CONF_PHOTON_URL,
    CONF_VALHALLA_URL,
    DATA_STATIC_REGISTERED,
    DEFAULT_OPTIONS,
    DOMAIN,
    PANEL_ELEMENT,
    PANEL_ICON,
    PANEL_TITLE,
    PANEL_URL,
    STATIC_URL,
    VERSION,
)
from .live import Live
from .places import Places
from .players import Players
from .pois import Pois
from .trips import Trips
from .weather import Weather

PLATFORMS = ["sensor", "media_player"]


@dataclass
# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

class NavigatorData:
    maps: MapServices
    places: Places
    pois: Pois
    live: Live
    trips: Trips
    weather: Weather
    players: Players


type NavigatorConfigEntry = ConfigEntry[NavigatorData]


async def async_setup_entry(hass: HomeAssistant, entry: NavigatorConfigEntry) -> bool:
    """Prepara i client dei servizi di mappe, registra il pannello e i comandi websocket."""
    opts = {**DEFAULT_OPTIONS, **entry.options}
    maps = MapServices(
        async_get_clientsession(hass),
        opts[CONF_VALHALLA_URL],
        opts[CONF_OSRM_URL],
        opts[CONF_PHOTON_URL],
        opts[CONF_NOMINATIM_URL],
    )
    places = Places(hass)
    await places.async_load()
    pois = Pois(async_get_clientsession(hass), Path(hass.config.path("navigator_cache")), hass.config.country,
                hass.async_add_executor_job, opts[CONF_PHOTON_URL])
    live = Live(hass)
    await live.async_load()
    trips = Trips(hass)
    await trips.async_load()
    players = Players(hass)  # lettori NaviHA (musica sul telefono)
    await players.async_load()
    entry.runtime_data = NavigatorData(maps, places, pois, live, trips, Weather(async_get_clientsession(hass)), players)
    hass.data[DOMAIN] = entry
    # registro dettagliato (debug): solo se acceso nelle opzioni; spento non esiste proprio
    if entry.options.get(CONF_DEBUG_LOG):
        from . import debuglog

        dl = debuglog.DebugLog(hass)
        hass.data[debuglog.DATA] = dl
        dl.start()

    # "servizio" nella scheda dell'integrazione: mostra la versione installata
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "navigator")},
        name="Navigator",
        manufacturer="LabirintoDigitale",
        model="Mappe e itinerari (OpenStreetMap)",
        sw_version=VERSION,
        entry_type=dr.DeviceEntryType.SERVICE,
        configuration_url="https://github.com/LabirintoDigitale/ha-navigator",
    )

    if not hass.data.get(DATA_STATIC_REGISTERED):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
        )
        from .imgproxy import ImageProxyView

        hass.http.register_view(ImageProxyView())  # copertine in http (es. Music Assistant) passate al pannello
        from .players import FileView, StreamProxyView

        hass.http.register_view(StreamProxyView())  # musica per i lettori NaviHA
        hass.http.register_view(FileView())  # file interi della musica (NAS) per i lettori NaviHA
        from .debuglog import LogView

        hass.http.register_view(LogView())  # registro dettagliato da scaricare (amministratori)
        from .debuglog import RemoteLogView

        hass.http.register_view(RemoteLogView())  # registro in sola lettura con chiave (accesso remoto, spento di base)
        from .export import ExportView

        hass.http.register_view(ExportView())  # punti salvati in CSV (tracce dei giorni e viaggi)
        hass.data[DATA_STATIC_REGISTERED] = True

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/navigator-panel.js?v={VERSION}",
        embed_iframe=False,
        require_admin=False,
        config={},
    )
    ws_api.async_setup(hass)
    services.async_setup(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # playlist non vuote per le finestre Musica: le conta Home Assistant da solo, poco dopo l'avvio e poi ogni 6 ore
    # (il pannello trova già il risultato pronto)
    from datetime import timedelta

    from homeassistant.helpers.event import async_call_later, async_track_time_interval

    async def _pl(_now=None) -> None:
        await ws_api.refresh_playlists(hass)

    entry.async_on_unload(async_call_later(hass, 120, _pl))
    entry.async_on_unload(async_track_time_interval(hass, _pl, timedelta(hours=6)))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: NavigatorConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: NavigatorConfigEntry) -> bool:
    """Rimuove il pannello e i sensori."""
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    from . import debuglog

    dl = hass.data.pop(debuglog.DATA, None)
    if dl is not None:
        await dl.stop()
    entry.runtime_data.live.async_unload()
    await entry.runtime_data.trips.async_close()
    frontend.async_remove_panel(hass, PANEL_URL)
    hass.data.pop(DOMAIN, None)
    return ok
