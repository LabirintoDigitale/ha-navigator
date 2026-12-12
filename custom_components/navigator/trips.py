"""Diario dei viaggi (database SQLite) e garage (veicoli) di ogni utente.

I viaggi stanno in un database SQLite nella cartella di configurazione di Home Assistant (`navigator_trips.db`):
una riga per viaggio e una riga per ogni punto della traccia. Così l'archivio può crescere per anni senza
riscrivere ogni volta un unico file JSON, e senza limite al numero di viaggi. Garage e veicolo scelto, piccoli,
restano nello storage di Home Assistant. Alla prima partenza i viaggi del vecchio file JSON vengono copiati nel
database e tolti dal file.

Le operazioni sul database girano fuori dal ciclo di Home Assistant (executor), una alla volta.
"""

# === Navigator per Home Assistant ======================================
# © 2026 LabirintoDigitale — Licenza PolyForm Strict 1.0.0 (file LICENSE).
# Uso e installazione gratuiti, anche commerciali; è vietato modificare,
# ridistribuire o riutilizzare questo codice per creare progetti o
# prodotti simili. https://github.com/LabirintoDigitale/ha-navigator
# =======================================================================


from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

MAX_TRACK = 5000  # punti di una traccia restituiti alla mappa (quelli salvati sono tutti)
MIN_KM = 0.2  # tragitti più corti (200 m) non vanno in archivio
STALE_S = 30 * 60  # un viaggio "in corso" senza notizie da 30 minuti è interrotto (app chiusa senza Esci)
DB_FILE = "navigator_trips.db"
# campi con una colonna propria; tutti gli altri (da, a, mezzo, veicolo, statistiche) stanno in "info" (JSON)
COLS = ("id", "start", "end", "status", "updated")

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    start REAL,
    "end" REAL,
    status TEXT,
    updated REAL,
    info TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS trips_user ON trips (user_id, start DESC);
CREATE TABLE IF NOT EXISTS points (
    trip_id TEXT NOT NULL REFERENCES trips (id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    PRIMARY KEY (trip_id, seq)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS daypath (
    user_id TEXT NOT NULL,
    day TEXT NOT NULL,
    ts REAL NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS daypath_ud ON daypath (user_id, day, ts);
"""


def _km(pts: list) -> float:
    """Lunghezza di una traccia [[lat, lon], …] in km."""
    import math
    tot = 0.0
    for a, b in zip(pts, pts[1:]):
        la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
        h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        tot += 12742 * math.asin(min(1, math.sqrt(h)))
    return tot


MAX_MS = 70.0  # velocità oltre la quale un salto del GPS non è credibile (70 m/s = 252 km/h)
SPIKE_M = 250.0  # salto minimo per considerare un punto uno "spuntone"
TIP_M = 80.0  # passi lunghi almeno così, all'andata e al ritorno, per togliere una punta "andata e ritorno"


def _despike(pts: list, ts: list | None = None) -> list:
    """Toglie dalla traccia gli spuntoni del GPS (vale anche per le tracce già salvate: si applica quando si leggono).
    Al chiuso il telefono dà spesso posizioni "di rete" (Wi-Fi, celle): saltano fra pochi punti fissi a centinaia di metri
    e tornano subito indietro. Passi, in quest'ordine:
    0. posizioni fantasma fisse (le stesse coordinate identiche, isolate almeno 2 volte su 3) tolte del tutto;
    1. punti quasi uguali di fila (meno di 20 m) uniti in uno;
    2. punte "andata e ritorno": il punto dove la traccia arriva e riparte quasi sulla stessa riga all'indietro (angolo
       sotto i 35°) con almeno un passo oltre 80 m; ripetuto finché ce ne sono, così spariscono anche le punte di più
       punti. Un'inversione vera, con un punto ogni 25 m, ha passi corti e resta;
    3. fino a 5 punti staccati (oltre 250 m dal vicino) all'inizio e alla fine;
    4. escursioni di 1-5 punti che saltano oltre 250 m e poi tornano di colpo vicino a dove erano, o (con gli orari)
       andata e ritorno a velocità impossibile (oltre 250 km/h);
    5. (con gli orari) soste: i punti di una sosta (entro 90 m per almeno 2 minuti) uniti in uno solo.
    """
    n = len(pts)
    if n < 3:
        return pts

    def d(a, b) -> float:
        return _km([a, b]) * 1000

    # 0. posizioni fantasma fisse: la posizione "di rete" ripete identiche (stesse coordinate al milionesimo) poche
    #    posizioni sbagliate, e ci salta sempre da sola (lontana oltre 150 m sia dal punto prima sia da quello dopo). Una
    #    posizione così, vista almeno 2 volte e isolata almeno 2 volte su 3, si toglie tutta
    def iso(i: int) -> bool:
        near = [j for j in (i - 1, i + 1) if 0 <= j < n]
        return all(d(pts[i], pts[j]) > 150 for j in near)

    seen: dict = {}
    for i, p in enumerate(pts):
        k = (round(p[0], 6), round(p[1], 6))
        c = seen.setdefault(k, [0, 0])
        c[0] += 1
        c[1] += iso(i)
    ghost = {k for k, (cnt, isol) in seen.items() if cnt >= 2 and isol * 3 >= cnt * 2}
    good = [i for i, p in enumerate(pts) if (round(p[0], 6), round(p[1], 6)) not in ghost]
    if len(good) < 3:
        good = list(range(n))
    # 1. punti quasi uguali di fila
    idx = [good[0]]
    for i in good[1:-1]:
        if d(pts[idx[-1]], pts[i]) >= 20:
            idx.append(i)
    idx.append(good[-1])
    # quanti punti della giornata stanno intorno a ogni punto (celle di circa 40 m, con le 8 vicine): dove si è stati
    # davvero (es. a casa) ce ne sono tanti, sui punti fantasma pochi. Serve a scegliere quale togliere quando la traccia
    # rimbalza fra un punto vero e uno fantasma
    cells: dict = {}
    keys = []
    for p in pts:
        k = (int(p[0] / 0.00036), int(p[1] / 0.0005))
        keys.append(k)
        cells[k] = cells.get(k, 0) + 1
    dens = [sum(cells.get((k[0] + x, k[1] + y), 0) for x in (-1, 0, 1) for y in (-1, 0, 1)) for k in keys]
    # 2. punte andata e ritorno
    for _ in range(20):
        if len(idx) < 3:
            break
        res = [idx[0]]
        changed = False
        for j in range(1, len(idx) - 1):
            a, b, c = pts[res[-1]], pts[idx[j]], pts[idx[j + 1]]
            ab, bc, ac = d(a, b), d(b, c), d(a, c)
            if (max(ab, bc) > TIP_M and min(ab, bc) > 25 and dens[idx[j]] <= (dm := min(dens[res[-1]], dens[idx[j + 1]]))
                    and (ac <= min(ab, bc) or dens[idx[j]] < dm)
                    and (ab * ab + bc * bc - ac * ac) / (2 * ab * bc) > 0.819):
                changed = True
                continue
            res.append(idx[j])
        res.append(idx[-1])
        idx = res
        if not changed:
            break
    # 3. punti staccati all'inizio e alla fine: fino a 5, prima del primo punto da cui la traccia prosegue a passi corti.
    # Si tolgono solo se saltano qua e là (ogni passo è lungo almeno metà della distanza dal primo punto buono): un tratto
    # di strada vero che si avvicina con punti radi (es. autostrada) resta
    def ends(seq: list) -> int:
        f = next((k for k in range(min(6, len(seq) - 2)) if d(pts[seq[k]], pts[seq[k + 1]]) < SPIKE_M / 2), None)
        if not f:
            return 0
        for k in range(f):
            step, to = d(pts[seq[k]], pts[seq[k + 1]]), d(pts[seq[k]], pts[seq[f]])
            if step <= SPIKE_M or step < 0.5 * to:
                return 0
        return f

    if len(idx) > 8:
        idx = idx[ends(idx):]
        cut = ends(idx[::-1])
        if cut:
            idx = idx[:-cut]

    # 4. escursioni
    def fast(i: int, j: int) -> bool:  # da pts[i] a pts[j] servirebbe una velocità impossibile
        if ts is None:
            return False
        dd = d(pts[i], pts[j])
        return dd > 100 and dd / max(1.0, abs(ts[j] - ts[i])) > MAX_MS

    out = [idx[0]]
    m = len(idx)
    q = 1
    while q < m:
        a, i = out[-1], idx[q]
        dab = d(pts[a], pts[i])
        skip = 0
        if dab > SPIKE_M:
            for s in range(1, 6):
                if q + s >= m:
                    break
                j, jp = idx[q + s], idx[q + s - 1]
                if d(pts[a], pts[j]) < dab * 0.5 and (d(pts[jp], pts[j]) > SPIKE_M / 2 or fast(jp, j)):
                    skip = s
                    break
            if not skip and q + 1 < m and fast(a, i) and fast(i, idx[q + 1]):
                skip = 1
        if skip:
            q += skip
            continue
        out.append(i)
        q += 1
    # 5. soste: mentre si è fermi (es. a casa) il GPS saltella di qualche decina di metri e disegna un groviglio. Con gli
    #    orari (tracce del giorno): punti di fila entro 90 m dal loro centro e dal primo, per almeno 2 minuti, diventano
    #    un punto solo (quello più vicino al centro). Muovendosi, anche a piedi, si esce dai 90 m prima di 2 minuti
    if ts is not None and len(out) > 2:
        res = []
        q = 0
        while q < len(out):
            mem = [out[q]]
            cy, cx = pts[out[q]][0], pts[out[q]][1]
            r = q + 1
            while r < len(out) and d([cy, cx], pts[out[r]]) <= 90 and d(pts[out[q]], pts[out[r]]) <= 90:
                mem.append(out[r])
                cy += (pts[out[r]][0] - cy) / len(mem)
                cx += (pts[out[r]][1] - cx) / len(mem)
                r += 1
            if len(mem) >= 3 and ts[mem[-1]] - ts[mem[0]] >= 120:
                res.append(min(mem, key=lambda i: d([cy, cx], pts[i])))
                q = r
            else:
                res.append(out[q])
                q += 1
        out = res
    return [pts[i] for i in out]


def _thin(track: list, n: int) -> list:
    """Al massimo n punti distribuiti su tutto il viaggio (l'ultimo sempre)."""
    if len(track) <= n:
        return track
    step = len(track) / n
    return [track[int(i * step)] for i in range(n)] + [track[-1]]


class TripDb:
    """Accesso sincrono al database (da chiamare nell'executor)."""

    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        self._con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA foreign_keys=ON")
        self._con.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._con.close()

    # ---- tracce del giorno: dove è passato ogni utente con Navigator aperto (anche senza guida), giorno per giorno
    def day_add(self, user_id: str, day: str, ts: float, lat: float, lon: float) -> None:
        with self._lock:
            self._con.execute("INSERT INTO daypath (user_id, day, ts, lat, lon) VALUES (?,?,?,?,?)",
                              (user_id, day, ts, round(lat, 6), round(lon, 6)))

    def day_points(self, user_id: str, day: str, last: int | None = None) -> list:
        with self._lock:
            if last:
                rows = self._con.execute("SELECT lat, lon, ts FROM (SELECT lat, lon, ts FROM daypath WHERE user_id = ? AND day = ? "
                                         "ORDER BY ts DESC LIMIT ?) ORDER BY ts", (user_id, day, last)).fetchall()
            else:
                rows = self._con.execute("SELECT lat, lon, ts FROM daypath WHERE user_id = ? AND day = ? ORDER BY ts",
                                         (user_id, day)).fetchall()
        return _despike([[r[0], r[1]] for r in rows], [r[2] for r in rows])

    def day_segments(self, user_id: str, day: str) -> list[list]:
        """Traccia del giorno a pezzi: dove mancano punti per più di 10 minuti e ci si è spostati di oltre 1 km (es. app
        chiusa durante un viaggio) la traccia si interrompe, invece di unire i due punti con una riga dritta."""
        with self._lock:
            rows = self._con.execute("SELECT lat, lon, ts FROM daypath WHERE user_id = ? AND day = ? ORDER BY ts",
                                     (user_id, day)).fetchall()
        pts = [[r[0], r[1]] for r in rows]
        tsof = {id(p): r[2] for p, r in zip(pts, rows)}
        out = _despike(pts, [r[2] for r in rows])
        segs: list[list] = []
        for p in out:
            if segs and segs[-1]:
                q = segs[-1][-1]
                if tsof[id(p)] - tsof[id(q)] > 600 and _km([q, p]) > 1.0:
                    segs.append([])
            if not segs:
                segs.append([])
            segs[-1].append(p)
        return [s for s in segs if s]

    # ---- esportazione (CSV): i punti così come sono salvati, senza filtri
    def raw_day(self, user_id: str, day: str) -> list[tuple]:
        with self._lock:
            return self._con.execute("SELECT ts, lat, lon FROM daypath WHERE user_id = ? AND day = ? ORDER BY ts",
                                     (user_id, day)).fetchall()

    def raw_trip(self, user_id: str, trip_id: str) -> list[tuple] | None:
        with self._lock:
            if self._con.execute("SELECT 1 FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)).fetchone() is None:
                return None
            return self._con.execute("SELECT lat, lon FROM points WHERE trip_id = ? ORDER BY seq", (trip_id,)).fetchall()

    def days(self) -> list[dict]:
        with self._lock:
            rows = self._con.execute("SELECT user_id, day, COUNT(*), MIN(ts), MAX(ts) FROM daypath GROUP BY user_id, day "
                                     "ORDER BY day DESC").fetchall()
        out = []
        for uid, day, n, t0, t1 in rows:
            out.append({"user_id": uid, "day": day, "points": n, "start": t0, "end": t1,
                        "km": round(sum(_km(s) for s in self.day_segments(uid, day)), 2)})
        return out

    def day_delete(self, user_id: str, day: str) -> None:
        with self._lock:
            self._con.execute("DELETE FROM daypath WHERE user_id = ? AND day = ?", (user_id, day))

    @staticmethod
    def _row(r: tuple) -> dict:
        item = json.loads(r[5] or "{}")
        item.update(id=r[0], start=r[1], end=r[2], status=r[3], updated=r[4])
        if item.get("updated") is None:
            item.pop("updated")
        return item

    def _put(self, user_id: str, item: dict) -> None:
        info = {k: v for k, v in item.items() if k not in COLS and k != "track"}
        self._con.execute(
            # aggiornamento sul posto (non REPLACE: cancellerebbe la riga e, a cascata, i punti della traccia)
            'INSERT INTO trips (id, user_id, start, "end", status, updated, info) VALUES (?,?,?,?,?,?,?) '
            'ON CONFLICT (id) DO UPDATE SET start = excluded.start, "end" = excluded."end", status = excluded.status, '
            'updated = excluded.updated, info = excluded.info',
            (item["id"], user_id, item.get("start"), item.get("end"), item.get("status"), item.get("updated"),
             json.dumps(info, ensure_ascii=False)))

    def _add_points(self, trip_id: str, points: list) -> None:
        cur = self._con.execute("SELECT COALESCE(MAX(seq), -1) FROM points WHERE trip_id = ?", (trip_id,))
        base = cur.fetchone()[0] + 1
        self._con.executemany("INSERT INTO points (trip_id, seq, lat, lon) VALUES (?,?,?,?)",
                              [(trip_id, base + i, float(p[0]), float(p[1])) for i, p in enumerate(points)])

    def insert(self, user_id: str, item: dict, track: list) -> None:
        with self._lock:
            self._con.execute("BEGIN")
            try:
                self._put(user_id, item)
                self._con.execute("DELETE FROM points WHERE trip_id = ?", (item["id"],))
                self._add_points(item["id"], track)
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise

    def import_many(self, users: dict[str, list[dict]]) -> int:
        """Copia i viaggi del vecchio file JSON (una transazione sola). Restituisce quanti."""
        n = 0
        with self._lock:
            self._con.execute("BEGIN")
            try:
                for user_id, trips in users.items():
                    for t in trips:
                        if not t.get("id"):
                            continue
                        self._put(user_id, t)
                        self._con.execute("DELETE FROM points WHERE trip_id = ?", (t["id"],))
                        self._add_points(t["id"], [p for p in (t.get("track") or []) if len(p) >= 2])
                        n += 1
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise
        return n

    def close_open(self, user_id: str) -> None:
        with self._lock:
            # rimasti aperti (app chiusa senza Esci): troppo corti si tolgono, gli altri risultano interrotti
            self._con.execute("DELETE FROM trips WHERE user_id = ? AND status = 'in_corso' "
                              "AND COALESCE(json_extract(info, '$.km'), 0) < ?", (user_id, MIN_KM))
            self._con.execute("UPDATE trips SET status = 'interrotto' WHERE user_id = ? AND status = 'in_corso'", (user_id,))

    def purge_short(self) -> int:
        """Toglie dall'archivio i viaggi chiusi più corti di MIN_KM (anche quelli salvati prima di questa regola)."""
        with self._lock:
            cur = self._con.execute("DELETE FROM trips WHERE status != 'in_corso' "
                                    "AND COALESCE(json_extract(info, '$.km'), 0) < ?", (MIN_KM,))
            return cur.rowcount

    def get(self, user_id: str, trip_id: str, with_track: bool = True, last: int | None = None) -> dict | None:
        with self._lock:
            r = self._con.execute('SELECT id, start, "end", status, updated, info FROM trips WHERE id = ? AND user_id = ?',
                                  (trip_id, user_id)).fetchone()
            if r is None:
                return None
            item = self._row(r)
            if with_track:
                if last:
                    rows = self._con.execute("SELECT lat, lon FROM points WHERE trip_id = ? ORDER BY seq DESC LIMIT ?",
                                             (trip_id, last)).fetchall()[::-1]
                else:
                    rows = self._con.execute("SELECT lat, lon FROM points WHERE trip_id = ? ORDER BY seq",
                                             (trip_id,)).fetchall()
                item["track"] = _despike([[a, b] for a, b in rows])
        return item

    def count_points(self, trip_id: str) -> int:
        with self._lock:
            return self._con.execute("SELECT COUNT(*) FROM points WHERE trip_id = ?", (trip_id,)).fetchone()[0]

    def append(self, user_id: str, trip_id: str, points: list, stats: dict[str, Any]) -> bool:
        with self._lock:
            r = self._con.execute('SELECT id, start, "end", status, updated, info FROM trips WHERE id = ? AND user_id = ?',
                                  (trip_id, user_id)).fetchone()
            if r is None:
                return False
            item = self._row(r)
            for k in ("km", "duration", "avg", "max", "end", "to"):
                if stats.get(k) is not None:
                    item[k] = stats[k]
            item["updated"] = time.time()
            if item.get("status") != "concluso":
                item["status"] = "in_corso"
            self._con.execute("BEGIN")
            try:
                self._put(user_id, item)
                if points:
                    self._add_points(trip_id, points)
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise
        return True

    def set_info(self, trip_id: str, extra: dict) -> None:
        """Aggiunge campi (es. dislivello) alle informazioni del viaggio."""
        with self._lock:
            r = self._con.execute("SELECT info FROM trips WHERE id = ?", (trip_id,)).fetchone()
            if r is None:
                return
            info = {**json.loads(r[0] or "{}"), **extra}
            self._con.execute("UPDATE trips SET info = ? WHERE id = ?", (json.dumps(info, ensure_ascii=False), trip_id))

    def set_status(self, trip_id: str, status: str) -> None:
        with self._lock:
            self._con.execute("UPDATE trips SET status = ? WHERE id = ?", (status, trip_id))

    def summaries(self, user_id: str) -> list[dict]:
        with self._lock:
            # con il punto d'arrivo (ultimo della traccia): serve a proporre le mete già fatte come destinazione
            rows = self._con.execute(
                'SELECT id, start, "end", status, updated, info, '
                '(SELECT lat FROM points p WHERE p.trip_id = t.id ORDER BY seq DESC LIMIT 1), '
                '(SELECT lon FROM points p WHERE p.trip_id = t.id ORDER BY seq DESC LIMIT 1) '
                'FROM trips t WHERE user_id = ? ORDER BY start DESC', (user_id,)).fetchall()
        out = []
        for r in rows:
            item = self._row(r[:6])
            if r[6] is not None and r[7] is not None:
                item["dest"] = [r[6], r[7]]
            out.append(item)
        return out

    def delete(self, user_id: str, trip_id: str) -> None:
        with self._lock:
            self._con.execute("DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id))


# ---------------------------------------------------------------- add-on
# Un add-on è una descrizione (niente codice da eseguire): una finestra sulla mappa che mostra un'immagine (da internet,
# aggiornata ogni tanto, o contenuta nello zip) e cosa fa al tocco. Si carica come file .zip dalle impostazioni del
# pannello; qui si controlla ogni campo e si salva in un archivio a parte (le immagini possono pesare).
ADDON_MAX = 20
ADDON_FILE_MAX = 1_500_000  # caratteri del data URL di un'immagine (~1,1 MB)
ADDON_TOTAL_MAX = 3_000_000
_ADDON_ID = re.compile(r"[^a-z0-9_-]+")
_DATA_IMG = re.compile(r"^data:image/(png|jpeg|gif|webp|svg\+xml);base64,[A-Za-z0-9+/=]+$")
_URL = re.compile(r"^https?://[^\s\"'<>]+$")
_SERVICE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
# immagine presa da un'entità (es. la copertina del brano di un lettore): "entity:media_player.x" o "entity:{player}"
_ENTIMG = re.compile(r"^entity:(\{[a-z0-9_]+\}|[a-z0-9_]+\.[a-z0-9_]+)$")
_KEY = re.compile(r"^[a-z0-9_]{1,30}$")


# rev interna ld-c6069ccbac69
def _addon_buttons(lst: Any) -> list[dict]:
    """Tasti sull'immagine: {"icon", "label", "service", "data"} oppure {"icon", "label", "list": {"browse", "path"}}
    (elenco dei contenuti di un lettore, sfogliato come nel pannello Media di Home Assistant)."""
    out = []
    for b in (lst if isinstance(lst, list) else [])[:8]:
        if not isinstance(b, dict):
            continue
        item = {"icon": str(b.get("icon") or "")[:12], "label": str(b.get("label") or "")[:24]}
        # "cycle": "next"/"prev": se l'ultima voce partita viene da una scheda che cicla (es. le radio), il tasto passa
        # alla voce successiva/precedente di quell'elenco invece di chiamare il suo servizio
        if b.get("cycle") in ("next", "prev"):
            item["cycle"] = b["cycle"]
        if isinstance(b.get("service"), str) and _SERVICE.match(b["service"]):
            data = b.get("data") if isinstance(b.get("data"), dict) else {}
            if len(json.dumps(data)) > 2000:
                continue
            item.update(service=b["service"], data=data)
        elif isinstance(b.get("list"), dict) and isinstance(b["list"].get("browse"), str):
            path = [str(p)[:60] for p in (b["list"].get("path") or []) if isinstance(p, str)][:5]
            tabs = []  # schede in alto nell'elenco (es. Playlist / Radio), ognuna con le sue cartelle
            for t in (b["list"].get("tabs") or [])[:4] if isinstance(b["list"].get("tabs"), list) else []:
                if isinstance(t, dict):
                    tabs.append({"label": str(t.get("label") or "")[:20],
                                 "path": [str(p)[:60] for p in (t.get("path") or []) if isinstance(p, str)][:5],
                                 "cycle": t.get("cycle") is True,
                                 # voci da nascondere: se l'indirizzo della voce o della copertina contiene una di
                                 # queste parole (es. "filesystem" = le playlist che vengono dalle cartelle)
                                 "exclude": [str(x).lower()[:40] for x in (t.get("exclude") or []) if isinstance(x, str)][:5]})
            item["list"] = {"browse": b["list"]["browse"][:120], "path": path or (tabs[0]["path"] if tabs else []), "tabs": tabs}
        else:
            continue
        if item["icon"] or item["label"]:
            out.append(item)
    return out


def _addon_settings(lst: Any) -> list[dict]:
    """Impostazioni scelte da chi usa l'add-on (es. quale lettore): {"key", "label", "type": "entity"|"text", "domain"}."""
    out = []
    for st in (lst if isinstance(lst, list) else [])[:12]:
        if isinstance(st, dict) and isinstance(st.get("key"), str) and _KEY.match(st["key"]):
            out.append({"key": st["key"], "label": str(st.get("label") or st["key"])[:40],
                        # "contacts": elenco di nomi e numeri (add-on Telefono), salvato come righe Nome=numero
                        "type": st.get("type") if st.get("type") in ("entity", "contacts") else "text",
                        "max": int(min(8, max(1, st.get("max") or 4))) if isinstance(st.get("max"), (int, float)) else 4,
                        "domain": str(st.get("domain") or "")[:30],
                        # solo le entità di un'integrazione (es. "music_assistant"): niente lettori che non c'entrano
                        "integration": str(st.get("integration") or "")[:40]})
    return out


def _addon_click(c: Any) -> Any:
    """Cosa fa il tocco sulla finestra: "close" (si chiude), "refresh" (ricarica l'immagine), {"open": url} (apre un
    indirizzo), {"service": "dominio.servizio", "data": {...}} (servizio di Home Assistant, es. accendere una luce)."""
    if c in ("close", "refresh", "none"):
        return c
    if isinstance(c, dict):
        if isinstance(c.get("open"), str) and _URL.match(c["open"]) and len(c["open"]) <= 500:
            return {"open": c["open"]}
        if isinstance(c.get("service"), str) and _SERVICE.match(c["service"]):
            data = c.get("data") if isinstance(c.get("data"), dict) else {}
            if len(json.dumps(data)) <= 2000:
                return {"service": c["service"], "data": data}
    return "close"


# --- Nota di licenza: codice protetto, PolyForm Strict 1.0.0 (© LabirintoDigitale) — vedi LICENSE. ---

def _bg(u: Any) -> str:
    u = str(u or "").strip()[:500]
    return u if (u.startswith(("https://", "http://", "/")) or re.fullmatch(r"\{[a-z0-9_]+\}", u)) and not u.startswith("//") \
        and not re.search(r"[\s\"'<>]", u) else ""


def _bbox4(b: Any) -> list[float] | None:
    try:
        v = [float(x) for x in b][:4]
    except (TypeError, ValueError):
        return None
    if len(v) == 4 and -90 <= v[0] < v[2] <= 90 and -180 <= v[1] < v[3] <= 180:
        return v
    return None


def clean_addon(a: dict) -> dict:
    if not isinstance(a, dict):
        raise ValueError("add-on non valido")
    aid = _ADDON_ID.sub("-", str(a.get("id") or a.get("name") or "").lower()).strip("-")[:40]
    if not aid:
        raise ValueError("all'add-on manca il nome (campo \"id\" o \"name\" in addon.json)")
    files = {}
    total = 0
    w0 = a.get("window") if isinstance(a.get("window"), dict) else {}
    for name, data in list((a.get("files") or {}).items())[:20]:
        if isinstance(data, str) and len(data) <= ADDON_FILE_MAX and _DATA_IMG.match(data):
            files[str(name)[:80]] = data
            total += len(data)
    if total > ADDON_TOTAL_MAX:
        raise ValueError("le immagini dell'add-on sono troppo grandi (al massimo ~2 MB in tutto)")
    w = w0
    # immagini alternative (es. infrarosso, colori, vapore): tasti nella finestra per passare dall'una all'altra
    images = []
    for it in (w.get("images") or [])[:8] if isinstance(w.get("images"), list) else []:
        if isinstance(it, dict):
            u = str(it.get("image") or "")[:500]
            if _URL.match(u) or u in files:
                images.append({"label": str(it.get("label") or "")[:14] or str(len(images) + 1), "image": u})
    img = str(w.get("image") or (images[0]["image"] if images else ""))[:500]
    # finestra "phone": telefonate dell'app NaviHA (cornetta verde/rossa, chi chiama, preferiti), senza immagine
    # finestra "camera": video dal vivo di una telecamera di Home Assistant (es. Frigate), scelta da un elenco
    kind = w.get("kind") if w.get("kind") in ("phone", "camera") else "image"
    if kind == "phone":
        img = ""
    elif kind == "camera":
        img = img if _ENTIMG.match(img) else ""
    elif not (_URL.match(img) or img in files or _ENTIMG.match(img)):
        raise ValueError("la finestra dell'add-on non ha un'immagine valida (indirizzo http/https o file dello zip)")
    views = [v for v in (w.get("views") or ["2d", "3d"]) if v in ("2d", "3d")] or ["2d", "3d"]

    def num(v, lo, hi, d):
        try:
            return int(min(hi, max(lo, float(v))))
        except (TypeError, ValueError):
            return d

    return {
        "id": aid,
        "name": str(a.get("name") or aid)[:60],
        "version": str(a.get("version") or "")[:20],
        "description": str(a.get("description") or "")[:300],
        "author": str(a.get("author") or "")[:60],
        "enabled": a.get("enabled") is not False,
        # dove compare: "both" (in guida e in pianificazione), "guida" (solo in navigazione), "plan" (solo pianificazione)
        "where": a.get("where") if a.get("where") in ("both", "guida", "plan") else "both",
        "window": {
            "title": str(w.get("title") or "")[:60],
            "kind": kind,
            "image": img,
            "refresh": num(w.get("refresh"), 0, 86400, 0),
            # zona intorno a te per i segnaposto {bbox}… degli indirizzi: metà altezza in km (0 = 100 km)
            "area_km": num(w.get("area_km"), 0, 2000, 0),
            "marker": w.get("marker") is True,  # pallino al centro dell'immagine: "tu sei qui" (con {bbox})
            # con la posizione negli indirizzi: false = si aggiorna solo al ricaricamento (refresh), non quando ti sposti
            "follow": w.get("follow") is not False,
            # area fissa dell'immagine [lat_min, lon_min, lat_max, lon_max] (proiezione EPSG:4326): il pallino "sei qui"
            # va nel punto giusto anche su un'immagine che non è centrata su di te
            "marker_bbox": _bbox4(w.get("marker_bbox")),
            "width": num(w.get("width"), 80, 800, 240),
            "height": num(w.get("height"), 60, 800, 160),
            "views": views,
            "click": _addon_click(w.get("click", "close")),
            "images": images,
            "buttons": _addon_buttons(w.get("buttons")),
            "caption": w.get("caption") == "media",  # titolo e artista del brano, sopra l'immagine (con "entity:")
            # finestra "camera": true = video dal vivo (MJPEG da Home Assistant), false = una foto ogni "refresh" secondi
            "live": w.get("live") is not False,
        },
        "settings": _addon_settings(a.get("settings")),
        # pagina tenuta aperta in sottofondo (invisibile) mentre Navigator è aperto, es. il lettore web di Music Assistant
        # su questo dispositivo: indirizzo https://… o percorso di Home Assistant /…, anche con i segnaposto {…}
        "background": _bg(a.get("background")),
        "values": {k: str(v)[:600] for k, v in (a.get("values") or {}).items() if isinstance(k, str) and _KEY.match(k)}
        if isinstance(a.get("values"), dict) else {},
        "files": files,
    }


def addon_from_zip(raw: bytes) -> dict:
    """Add-on da un file .zip (scaricato da un indirizzo): addon.json, anche dentro una cartella, più l'immagine che usa."""
    import base64
    import io
    import zipfile

    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as err:
        raise ValueError("non è un file .zip valido") from err
    names = [n for n in z.namelist() if not n.endswith("/") and not n.startswith("__MACOSX/")][:200]
    key = next((n for n in names if n == "addon.json" or n.endswith("/addon.json")), None)
    if not key:
        raise ValueError("nello zip manca addon.json")
    base = key[: -len("addon.json")]
    try:
        a = json.loads(z.read(key)[:200_000].decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as err:
        raise ValueError(f"addon.json non è valido ({err})") from err
    if not isinstance(a, dict):
        raise ValueError("addon.json non è valido")
    win = a.get("window") if isinstance(a.get("window"), dict) else {}
    wanted = [str(win.get("image") or "")] + [str(i.get("image") or "") for i in (win.get("images") or []) if isinstance(i, dict)]
    a["files"] = {}
    for img in dict.fromkeys(w for w in wanted if w):
        if img.startswith(("http://", "https://", "entity:")):
            continue
        mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
                "svg": "image/svg+xml"}.get(img.rsplit(".", 1)[-1].lower())
        if not mime or base + img not in names:
            raise ValueError(f"l'immagine \"{img}\" non è nello zip")
        info = z.getinfo(base + img)
        if info.file_size > ADDON_FILE_MAX * 3 // 4:
            raise ValueError(f"l'immagine \"{img}\" è troppo grande")
        a["files"][img] = f"data:{mime};base64,{base64.b64encode(z.read(info)).decode()}"
    return a


class Trips:
    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[dict] = Store(hass, 1, f"{DOMAIN}.trips")
        self._db: TripDb | None = None
        self.garage: list[dict] = []  # garage condiviso: gli stessi veicoli per tutti gli utenti di Home Assistant
        self.selected: dict[str, str] = {}  # utente -> veicolo scelto l'ultima volta ("base" o id del garage)
        self.layouts: dict[str, dict] = {}
        self._addon_store: Store[dict] = Store(hass, 1, f"{DOMAIN}.addons")
        self._day_last: dict[str, tuple] = {}  # ultimo punto salvato della traccia del giorno, per utente
        self._day_cand: dict[str, list] = {}  # punti "lontani" in attesa di conferma (salto del GPS o posizione vera?)
        self.addons: list[dict] = []

    async def _run(self, fn, *args):
        return await self._hass.async_add_executor_job(fn, *args)

    async def async_load(self) -> None:
        self._db = await self._run(TripDb, Path(self._hass.config.path(DB_FILE)))
        stored = await self._store.async_load() or {}
        garage = stored.get("garage", [])
        if isinstance(garage, dict):
            # versioni fino alla 1.9.14: un garage per utente. Si uniscono in quello condiviso (stessa targa o stesso
            # nome senza targa = stesso veicolo, tenuto una volta sola)
            merged: list[dict] = []
            seen: set[str] = set()
            for vehicles in garage.values():
                for v in vehicles:
                    key = f"p:{v['plate']}" if v.get("plate") else f"n:{(v.get('name') or '').lower()}|{v.get('type')}"
                    if key in seen or any(m["id"] == v.get("id") for m in merged):
                        continue
                    seen.add(key)
                    merged.append(v)
            garage = merged
        self.garage = garage
        self.selected = stored.get("selected", {})
        self.layouts = stored.get("layouts", {})  # posizioni dei riquadri della guida (es. "auto": schermo di Android Auto)
        self.settings = stored.get("settings", {})  # impostazioni del pannello per utente (copia in Home Assistant)
        self.gates = stored.get("gates", [])  # linee "automatizza al passaggio" (uguali per tutti gli utenti)
        self.addons = ((await self._addon_store.async_load()) or {}).get("addons", [])
        # versioni fino alla 1.9.84: viaggi nel file JSON. Si copiano nel database e poi si tolgono dal file
        users = stored.get("users")
        if users:
            await self._run(self._db.import_many, users)
            await self._store.async_save(self._data())
        await self._run(self._db.purge_short)

    async def async_close(self) -> None:
        if self._db is not None:
            db, self._db = self._db, None
            await self._run(db.close)

    def _data(self) -> dict:
        return {"garage": self.garage, "selected": self.selected, "layouts": self.layouts, "settings": self.settings,
                "gates": self.gates}

    def set_gate(self, gate: dict | None = None, remove: str | None = None) -> list[dict]:
        """Aggiunge/aggiorna (stesso id) o toglie una linea "automatizza al passaggio"."""
        gates = [g for g in self.gates if g.get("id") not in ((gate or {}).get("id"), remove)]
        if gate:
            gates.append(gate)
        self.gates = gates[:200]
        self._save()
        return self.gates

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def set_settings(self, user_id: str, data: dict, t: float) -> dict:
        """Impostazioni del pannello di un utente, salvate anche qui: un aggiornamento dell'app o una cache svuotata
        non le fanno perdere. Vince la copia più recente (t, ora del salvataggio nel pannello)."""
        cur = self.settings.get(user_id) or {}
        if t >= (cur.get("t") or 0):
            raw = json.dumps(data)
            if len(raw) <= 200_000:  # tetto: le impostazioni sono piccole
                self.settings[user_id] = {"t": t, "data": data}
                self._save()
        return self.settings.get(user_id) or {}

    async def addon_change(self, add: dict | None = None, remove: str | None = None, enable: str | None = None,
                           on: bool = True, where_id: str | None = None, where: str | None = None,
                           values: dict | None = None) -> list[dict]:
        """Aggiunge (o aggiorna, stesso id) un add-on, lo toglie, oppure lo attiva/disattiva."""
        addons = list(self.addons)
        if add is not None:
            c = clean_addon(add)
            old = next((x for x in addons if x["id"] == c["id"]), None)
            if old:  # aggiornamento: restano le scelte fatte (acceso/spento, dove compare)
                c["enabled"] = old.get("enabled", True)
                c["where"] = old.get("where", "both")
                c["values"] = {**c.get("values", {}), **old.get("values", {})}
            addons = [x for x in addons if x["id"] != c["id"]]
            if len(addons) >= ADDON_MAX:
                raise ValueError(f"al massimo {ADDON_MAX} add-on: togline qualcuno")
            addons.append(c)
        if remove:
            addons = [x for x in addons if x["id"] != remove]
        if enable:
            addons = [{**x, "enabled": bool(on)} if x["id"] == enable else x for x in addons]
        if where_id and where in ("both", "guida", "plan"):
            addons = [{**x, "where": where} if x["id"] == where_id else x for x in addons]
        if where_id and isinstance(values, dict):  # impostazioni dell'add-on scelte da chi lo usa
            clean = {k: str(v)[:600] for k, v in values.items() if isinstance(k, str) and _KEY.match(k)}
            addons = [{**x, "values": {**x.get("values", {}), **clean}} if x["id"] == where_id else x for x in addons]
        self.addons = addons
        await self._addon_store.async_save({"addons": addons})
        return addons

    def set_layout(self, profile: str, data: dict) -> dict:
        """Posizioni (e grandezze) dei riquadri spostati a mano per un profilo (es. "auto", lo schermo di Android Auto).
        Separate in guida ("g") e fuori dalla guida ("p"). Ogni posizione: agganciata al bordo più vicino in pixel
        (ax "l"/"r", ay "t"/"b", dx, dy) o, come prima, in frazioni della mappa (x, y); "size:<riquadro>": grandezza."""

        def one(d: Any) -> dict:
            out = {}
            for name, pos in list((d or {}).items())[:60] if isinstance(d, dict) else []:
                name = str(name)[:80]
                if name.startswith("size:"):
                    if isinstance(pos, (int, float)):
                        out[name] = round(min(3.0, max(0.3, float(pos))), 2)
                    continue
                if not isinstance(pos, dict):
                    continue
                item = {k: round(min(1.0, max(0.0, float(pos[k]))), 4) for k in ("x", "y") if isinstance(pos.get(k), (int, float))}
                if pos.get("ax") in ("l", "r") and pos.get("ay") in ("t", "b") \
                        and isinstance(pos.get("dx"), (int, float)) and isinstance(pos.get("dy"), (int, float)):
                    item = {"ax": pos["ax"], "ay": pos["ay"], "dx": int(min(5000, max(-200, pos["dx"]))),
                            "dy": int(min(5000, max(-200, pos["dy"])))}
                if item:
                    out[name] = item
            return out

        data = data if isinstance(data, dict) else {}
        clean = {"g": one(data.get("g")), "p": one(data.get("p"))} if ("g" in data or "p" in data) else one(data)
        self.layouts[str(profile)[:40]] = clean
        self._save()
        return clean

    def vehicles(self, user_id: str) -> list[dict]:  # noqa: ARG002 - garage uguale per tutti
        return self.garage

    def select(self, user_id: str, vehicle_id: str) -> None:
        """Ricorda il veicolo scelto dall'utente: alla prossima apertura del pannello (su qualsiasi dispositivo) è già quello."""
        self.selected[user_id] = str(vehicle_id or "base")[:16]
        self._save()

    def set_vehicles(self, user_id: str, vehicles: list[dict]) -> list[dict]:  # noqa: ARG002
        """Salva il garage condiviso (lo può modificare ogni utente)."""
        clean = []
        for v in vehicles[:30]:
            item = {"id": str(v.get("id") or uuid.uuid4().hex[:8])[:16], "name": str(v.get("name") or "")[:40],
                    "plate": str(v.get("plate") or "").upper()[:12], "type": str(v.get("type") or "auto")[:12]}
            # disegno sulla mappa e colore (#rrggbb), facoltativi
            if v.get("icon"):
                item["icon"] = str(v["icon"])[:16]
            if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v.get("color") or "")):
                item["color"] = str(v["color"]).lower()
            if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v.get("roof") or "")):
                item["roof"] = str(v["roof"]).lower()  # tetto/capote di un altro colore (utilitaria 3D)
            if v.get("sunroof") == "no":
                item["sunroof"] = "no"  # utilitaria 3D senza tettuccio in vetro
            # auto associata (dall'app NaviHA: Bluetooth dell'auto o marca/modello) e logo di avvio in auto
            if v.get("car"):
                item["car"] = str(v["car"])[:120]
                item["carName"] = str(v.get("carName") or "")[:80]
            sp = str(v.get("splash") or "")
            if sp == "veicolo" or (re.match(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$", sp) and len(sp) <= 300_000):
                item["splash"] = sp
            clean.append(item)
        self.garage = clean
        self._save()
        return clean

    # ------------------------------------------------------------------ viaggi (database)

    async def add(self, user_id: str, trip: dict[str, Any]) -> dict:
        track = trip.get("track") or []
        if float(trip.get("km") or 0) < MIN_KM:  # troppo corto: non si salva
            return {**trip, "id": ""}
        item = {**{k: v for k, v in trip.items() if k != "track"}, "id": uuid.uuid4().hex[:12]}
        await self._run(self._db.insert, user_id, item, track)
        return item

    # viaggio salvato man mano: creato alla partenza, punti aggiunti durante la guida, concluso con Esci
    async def start(self, user_id: str, meta: dict[str, Any]) -> dict:
        now = time.time()
        item = {**meta, "id": uuid.uuid4().hex[:12], "km": 0, "duration": 0, "avg": 0, "max": 0,
                "start": meta.get("start") or now, "end": now, "status": "in_corso", "updated": now}
        await self._run(self._db.close_open, user_id)  # un viaggio rimasto aperto (app chiusa senza Esci) è interrotto
        await self._run(self._db.insert, user_id, item, [])
        return item

    async def append(self, user_id: str, trip_id: str, points: list, stats: dict[str, Any]) -> bool:
        return await self._run(self._db.append, user_id, trip_id, points, stats)

    async def finish(self, user_id: str, trip_id: str) -> bool:
        """Chiude il viaggio; False se era troppo corto ed è stato tolto."""
        t = await self._run(self._db.get, user_id, trip_id, False)
        if t is None:
            return False
        n = await self._run(self._db.count_points, trip_id)
        if (t.get("km") or 0) < MIN_KM or n < 2:  # troppo corto (meno di 200 m): non serve in archivio
            await self._run(self._db.delete, user_id, trip_id)
            return False
        await self._run(self._db.set_status, trip_id, "concluso")
        return True

    async def set_info(self, trip_id: str, extra: dict) -> None:
        await self._run(self._db.set_info, trip_id, extra)

    async def summaries(self, user_id: str) -> list[dict]:
        out = await self._run(self._db.summaries, user_id)
        now = time.time()
        for item in out:
            if item.get("status") == "in_corso" and now - (item.get("updated") or 0) > STALE_S:
                item["status"] = "interrotto"
        return out

    async def get(self, user_id: str, trip_id: str, last: int | None = None) -> dict | None:
        """Viaggio con la traccia (sfoltita per la mappa); con last solo gli ultimi punti (scheda Live)."""
        t = await self._run(self._db.get, user_id, trip_id, True, last)
        if t is not None and not last:
            t["track"] = _thin(t["track"], MAX_TRACK)
        return t

    # ---- tracce del giorno
    async def day_add(self, user_id: str, lat: float, lon: float) -> None:
        """Punto della traccia del giorno: solo se ci si è spostati di almeno 25 m dall'ultimo (o è passata mezz'ora)."""
        from homeassistant.util import dt as dt_util
        now = time.time()
        last = self._day_last.get(user_id)
        if last:
            d = _km([[last[0], last[1]], [lat, lon]]) * 1000
            if d < 25 and now - last[2] < 1800:
                return
            if d > 200_000:  # salto impossibile (posizione sbagliata): si ignora
                return
            # salto troppo veloce per essere vero (GPS impazzito): non si salva. Se però le posizioni "lontane" continuano
            # coerenti fra loro (3 di fila), era la posizione di prima a essere sbagliata: si riparte da lì
            if d > 100 and d / max(1.0, now - last[2]) > MAX_MS:
                cand = self._day_cand.get(user_id) or []
                if cand and (_km([[cand[-1][0], cand[-1][1]], [lat, lon]]) * 1000 < 100
                             or _km([[cand[-1][0], cand[-1][1]], [lat, lon]]) * 1000 / max(1.0, now - cand[-1][2]) <= MAX_MS):
                    cand.append((lat, lon, now))
                else:
                    cand = [(lat, lon, now)]
                self._day_cand[user_id] = cand
                if len(cand) < 3:
                    from . import debuglog

                    debuglog.log(self._hass, "tracce", f"punto GPS scartato ({user_id[:6]}): salto di {round(d)} m "
                                 f"in {round(now - last[2])} s")
                    return
        self._day_cand.pop(user_id, None)
        self._day_last[user_id] = (lat, lon, now)
        day = dt_util.now().strftime("%Y-%m-%d")
        await self._run(self._db.day_add, user_id, day, now, lat, lon)

    async def day_segments(self, user_id: str, day: str) -> list[list]:
        segs = await self._run(self._db.day_segments, user_id, day)
        tot = sum(len(s) for s in segs) or 1
        return [_thin(s, max(2, MAX_TRACK * len(s) // tot)) for s in segs]

    async def day_points(self, user_id: str, day: str, last: int | None = None) -> list:
        pts = await self._run(self._db.day_points, user_id, day, last)
        return pts if last else _thin(pts, MAX_TRACK)

    async def days(self) -> list[dict]:
        return await self._run(self._db.days)

    async def export_csv(self, kind: str, user_id: str, key: str, who: str = "") -> str | None:
        """CSV dei punti salvati (tutti, anche quelli che il filtro degli spuntoni nasconde: colonna "filtro")."""
        return await self._run(self._export_csv, kind, user_id, key, who)

    def _export_csv(self, kind: str, user_id: str, key: str, who: str = "") -> str | None:
        import csv
        import io
        from datetime import datetime

        if kind == "day":
            rows = self._db.raw_day(user_id, key)
            pts = [[r[1], r[2]] for r in rows]
            ts = [r[0] for r in rows]
        else:
            raw = self._db.raw_trip(user_id, key)
            if raw is None:
                return None
            pts = [[r[0], r[1]] for r in raw]
            ts = None
        kept = {id(p) for p in _despike(pts, ts)}
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(["n", "utente", "data_ora", "timestamp", "lat", "lon", "metri_dal_precedente", "secondi_dal_precedente",
                    "kmh", "filtro"] if ts else ["n", "utente", "lat", "lon", "metri_dal_precedente", "filtro"])
        for i, p in enumerate(pts):
            dm = round(_km([pts[i - 1], p]) * 1000, 1) if i else 0
            flag = "tenuto" if id(p) in kept else "scartato"
            if ts:
                dt = round(ts[i] - ts[i - 1], 1) if i else 0
                kmh = round(dm / dt * 3.6, 1) if i and dt > 0 else ""
                w.writerow([i + 1, who, datetime.fromtimestamp(ts[i]).strftime("%Y-%m-%d %H:%M:%S"), round(ts[i], 1),
                            p[0], p[1], dm, dt, kmh, flag])
            else:
                w.writerow([i + 1, who, p[0], p[1], dm, flag])
        return out.getvalue()

    async def day_delete(self, user_id: str, day: str) -> None:
        self._day_last.pop(user_id, None)
        await self._run(self._db.day_delete, user_id, day)

    async def delete(self, user_id: str, trip_id: str) -> None:
        await self._run(self._db.delete, user_id, trip_id)
