"""Costanti dell'integrazione Navigator."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


DOMAIN = "navigator"
VERSION = "1.24.40"
# firma di origine del sorgente (marcatore anti-copia)
BUILD_SIG = "ld-c6069ccbac69"

PANEL_URL = "navigator"
PANEL_TITLE = "Navigator"
PANEL_ICON = "mdi:compass-rose"
PANEL_ELEMENT = "navigator-panel"
STATIC_URL = "/navigator_static"

DATA_STATIC_REGISTERED = f"{DOMAIN}_static_registered"
DATA_WS_REGISTERED = f"{DOMAIN}_ws_registered"

# server gratuiti predefiniti (modificabili dalle opzioni dell'integrazione)
CONF_VALHALLA_URL = "valhalla_url"
CONF_OSRM_URL = "osrm_url"
CONF_PHOTON_URL = "photon_url"
CONF_NOMINATIM_URL = "nominatim_url"
CONF_DEBUG_LOG = "debug_log"  # registro dettagliato (debug), spento di norma

DEFAULT_VALHALLA_URL = "https://valhalla1.openstreetmap.de"
DEFAULT_OSRM_URL = "https://routing.openstreetmap.de"
DEFAULT_PHOTON_URL = "https://photon.komoot.io"
DEFAULT_NOMINATIM_URL = "https://nominatim.openstreetmap.org"

DEFAULT_OPTIONS = {
    CONF_VALHALLA_URL: DEFAULT_VALHALLA_URL,
    CONF_OSRM_URL: DEFAULT_OSRM_URL,
    CONF_PHOTON_URL: DEFAULT_PHOTON_URL,
    CONF_NOMINATIM_URL: DEFAULT_NOMINATIM_URL,
}

# i servizi OSM chiedono un User-Agent che identifichi l'applicazione
USER_AGENT = f"HomeAssistant-Navigator/{VERSION} (+https://github.com/LabirintoDigitale/ha-navigator)"

# mezzi di trasporto: valore del pannello -> costing di Valhalla, profilo OSRM
MODES = {
    "auto": ("auto", "car"),
    "moto": ("motorcycle", "car"),
    "bici": ("bicycle", "bike"),
    "piedi": ("pedestrian", "foot"),
}

# lingue delle indicazioni (Valhalla) e della voce
LANGUAGES = {"it": "it-IT", "en": "en-US", "de": "de-DE", "fr": "fr-FR", "es": "es-ES"}

MAX_POINTS = 12
MAX_EXCLUDE = 40
MAX_RECENT = 12
