# Da fare nell'app NaviHA (repo LabirintoDigitale/naviha) — in attesa del via

Raccolte dall'analisi del registro del 19/12/2026. Da fare tutte insieme quando il proprietario dice "sì": poi un solo APK.

## Musica senza segnale
1. **Scaricamento in anticipo per intero e presto**: con buon segnale scaricare i brani successivi completi, uno dopo
   l'altro (alle 13:43 "California" era solo all'11% → 3 minuti fermo in caricamento). File: `PlayerBridge.kt` (prefetch).
2. **Brano non scaricato → uno scaricato**: se il brano che parte non è in cache e la rete è scarsa/assente, passare
   subito al primo brano di `upNext` già pronto invece di restare in caricamento.
3. **Coda mai vuota**: se il brano in corso non è nell'elenco della playlist (16:52, "Bat Out of Hell (live) non trovato
   nell'elenco") scaricare comunque i successivi della coda di Music Assistant; quando la coda cambia (17:11:54) tenere
   validi i brani già scaricati.

## Audio che non esce (13:47 → 14:07: lettore "playing", brani finiti in orario, ma niente dalle casse)
4. **Registro dell'app (AppLog/Diag), a ogni cambio**: uscita audio (AudioManager: auto/telefono/Bluetooth/USB),
   fuoco audio (preso/perso/abbassato e da chi), volume effettivo del lettore (`volume * cur`), ogni passaggio automatico
   al brano successivo senza rete.
5. **A ogni passaggio automatico senza rete** riprendere il fuoco audio e ripresentarsi come lettore attivo (sessione
   media), come quando il play arriva da Home Assistant (il play delle 14:07:12 ha fatto ripartire il suono).

## Note
- La versione dell'app per il registro del pannello si legge già dallo user agent ("NaviHA/x.y.z"): niente da fare.
- Tasti + / − / ▲ ▼, galleria, dettaglio del rilievo, versioni nel registro: fatti nel pannello (1.28.21 e successive).
