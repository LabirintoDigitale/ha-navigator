"""Esportazione in CSV dei punti salvati: tracce dei giorni (scheda Live) e viaggi (Archivio)."""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================

from __future__ import annotations

import re

from aiohttp import web

from homeassistant.components.http import HomeAssistantView

from .const import DOMAIN


class ExportView(HomeAssistantView):
    """GET /api/navigator/export/day/<utente>/<AAAA-MM-GG> oppure /api/navigator/export/trip/<id viaggio>.
    Il pannello lo apre con un indirizzo firmato. Le tracce dei giorni solo per gli amministratori (come la scheda
    Live); i viaggi solo i propri."""

    url = "/api/navigator/export/{kind}/{rest:.+}"
    name = "api:navigator:export"
    requires_auth = True

    async def get(self, request: web.Request, kind: str, rest: str) -> web.Response:
        hass = request.app["hass"]
        user = request.get("hass_user")
        entry = hass.data.get(DOMAIN)
        trips = getattr(getattr(entry, "runtime_data", None), "trips", None)
        if user is None or trips is None:
            return web.Response(status=403 if user is None else 404)
        if kind == "day":
            m = re.fullmatch(r"([^/]+)/(\d{4}-\d{2}-\d{2})", rest)
            if not m:
                return web.Response(status=404)
            if not user.is_admin:
                return web.Response(status=403)
            uid, key = m.group(1), m.group(2)
            fname = f"navigator-traccia-{key}.csv"
        elif kind == "trip":
            if "/" in rest:
                return web.Response(status=404)
            uid, key = user.id, rest
            fname = f"navigator-viaggio-{key[:12]}.csv"
        else:
            return web.Response(status=404)
        owner = user if uid == user.id else await hass.auth.async_get_user(uid)  # chi ha fatto il viaggio / la traccia
        text = await trips.export_csv(kind, uid, key, (owner.name if owner else "") or uid)
        if text is None:
            return web.Response(status=404)
        return web.Response(body=text.encode("utf-8-sig"),  # BOM: Excel lo apre con gli accenti giusti
                            headers={"Content-Type": "text/csv; charset=utf-8",
                                     "Content-Disposition": f'attachment; filename="{fname}"'})
