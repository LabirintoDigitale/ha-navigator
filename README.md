<p align="center"><img src="docs/images/logo.png" alt="Navigator: rosa dei venti con il quadrante di 0 e 1" width="220"></p>

# Navigator per Home Assistant

**Mappe, ricerca di destinazioni e itinerari nella barra laterale di Home Assistant**, con servizi online **gratuiti e senza chiave** basati su OpenStreetMap.

Cerca un indirizzo o un'attività, imposta partenza, tappe e destinazione e calcola il percorso in auto, moto, bici o a piedi. Se il percorso usa **tratte a pagamento** Navigator te le mostra sulla mappa e puoi **toglierle tutte** con un clic oppure **solo quelle che non vuoi pagare**, e il percorso viene ricalcolato.

## In breve

### 🗺️ Percorsi senza sorprese
Fino a **tre itinerari alternativi** con durata, km e orario di arrivo, anche con **tappe** tra partenza e arrivo; le **tratte a
pagamento** in arancione, da togliere tutte o una per una. Anche in 3D si vedono tutti insieme sul rilievo: quello scelto in blu,
con le frecce del verso di marcia, le alternative più chiare (si sceglie dall'elenco, nella mappa 2D anche toccando la linea), e sulla croce già l'ora di
arrivo prevista. I **termometri blu** lungo la strada (con il cristallo di ghiaccio in cima, dalla versione 1.24.23) sono gli avvisi del **meteo lungo il percorso**: lì, quando ci passerai, è
prevista una temperatura bassa.

<table align="center"><tr>
<td align="center" valign="top"><img src="docs/images/screenshots/percorso.jpg" alt="Percorso con alternative e tratte a pagamento" width="460"><br><sub>Alternative e pedaggi</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/alternative-3d.jpg" alt="Più itinerari in 3D sul rilievo: quello scelto in blu con le frecce, le alternative più chiare, una tappa e l'arrivo" width="200"><br><sub>Più itinerari in 3D, con una tappa e i termometri del freddo</sub></td>
</tr></table>

### 🏔️ Guida in 3D, con il paesaggio vero
Col tasto **3D** la mappa si inclina: **rilievo del terreno**, **edifici**, e sopra ogni città o paese il suo **nome a grandi
lettere bianche in rilievo** che fluttua nel paesaggio, sempre girato verso di te. In guida gira con la direzione di marcia; con
**▲ / ▼** scegli la prospettiva, dall'alto fino a quasi la telecamera dell'auto. Con i **punti di interesse** accesi gli edifici di
farmacie, ospedali, distributori e negozi prendono il colore della categoria e sopra fluttua l'icona.

<table align="center"><tr>
<td align="center" valign="top"><img src="docs/images/screenshots/guida-3d.jpg" alt="Vista 3D sul satellite con rilievo, edifici, mezzo 3D, radar e strade agli incroci" width="250"><br><sub>Guida in 3D</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/nomi-3d.jpg" alt="Vista 3D con rilievo, edifici e i nomi dei paesi in 3D che fluttuano sopra il paesaggio" width="200"><br><sub>Nomi dei paesi in 3D (Poggibonsi, Gavignano)</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/poi-3d.jpg" alt="Vista 3D con i punti di interesse: edifici colorati e icone sopra" width="300"><br><sub>Punti di interesse in 3D</sub></td>
</tr></table>

### 🌙 Luna, Marte e deserto
Per un viaggio diverso dal solito, tra i **tipi di mappa** ci sono anche **Luna**, **Marte** e **deserto**: le tue strade e i tuoi
paesi veri, con il rilievo vero, ma su un terreno grigio pieno di **crateri** (Luna), rosso-bruno con meno crateri (Marte) o di
sabbia (deserto). Percorso, punti di interesse, nomi dei paesi in 3D e guida funzionano come sempre; nelle gallerie passano
visitatori adatti alla mappa (rover lunare, rover marziano, cavaliere nel deserto…).

<table align="center"><tr>
<td align="center" valign="top"><img src="docs/images/screenshots/luna.jpg" alt="Vista 3D in modalità Luna: terreno grigio con i crateri, edifici, percorso e punti di interesse" width="250"><br><sub>Modalità Luna</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/luna-percorso.jpg" alt="Modalità Luna in 3D: percorso blu con le frecce che sale verso le montagne, mezzo alla partenza, punti di interesse e termometri del freddo" width="250"><br><sub>Luna: percorso verso le montagne</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/marte.jpg" alt="Vista 3D in modalità Marte: terreno rosso-bruno con crateri, percorso con arrivo, punti di interesse e nomi dei paesi" width="250"><br><sub>Modalità Marte</sub></td>
</tr></table>

### 🚗 In auto, con l'app NaviHA e Android Auto
Lo stesso pannello sullo schermo dell'auto, pensato per il dito e per un'occhiata veloce:

- **barra verde** con la manovra, la distanza, le corsie, il **cartello del limite** e il tasto **🔊/🔇** della voce;
- la croce **Navigator**: in alto l'**ora attuale**, in basso, in verde, l'**ora di arrivo**; al centro il logo che fa da
  **giorno/notte** (acceso di giorno, spento di notte) tra lo **zoom − / +**, e in 3D le frecce dell'inclinazione;
- il **riquadro dei km/h** con la velocità a cifre luminose, la batteria del telefono, la rete e da dove arriva il **GPS**
  (dell'auto o del telefono);
- appena parti senza percorso, le **mete probabili** (preferiti, recenti, viaggi già fatti verso cui ti stai avvicinando);
- vicino a casa i **tasti delle automazioni** (cancello, garage, luci…) grandi da toccare.

<table align="center"><tr>
<td align="center" valign="top"><img src="docs/images/screenshots/auto-guida.jpg" alt="Guida sullo schermo dell'auto: barra verde, croce con ora attuale e ora di arrivo, add-on Musica, barra in basso" width="440"><br><sub>Guida in auto: ora attuale 10:11, arrivo 10:58</sub></td>
<td align="center" valign="top"><img src="docs/images/screenshots/auto-musica.jpg" alt="Schermo dell'auto: velocità, Musica con la copertina, mete probabili e croce con l'ora di arrivo" width="440"><br><sub>Musica con copertina e mete probabili</sub></td>
</tr></table>

### 🎛️ Lo schermo come vuoi tu
- **✥ Sposta e ingrandisci**: ogni riquadro (croce, velocità, barre, finestre degli add-on, tasti all'arrivo) si mette dove vuoi e
  si fa più grande o più piccolo; le posizioni restano salvate in Home Assistant, separate per la guida e per la mappa normale.
- **Nascondi automatico, a scelta**: decidi tu cosa sparisce dopo 10 secondi che non tocchi lo schermo (barra in basso, croce,
  velocità, barra verde, ogni add-on) e cosa resta sempre; un tocco breve lo fa ricomparire. Si regola **per schermo** (telefono o
  auto) e **per veicolo** del garage.
- **Menu dei km/h**: toccando il riquadro della velocità, il **tipo di mappa** (stradale, topografica, satellite, Luna, Marte, deserto…), Navigator
  visibile o nascosto, la **luminosità dello schermo dell'auto** (giorno e notte, con l'app NaviHA Bridge), il Telefono e gli
  **add-on** da riaprire.

### 🧩 Add-on: finestre sulla mappa
- **🎵 Musica**: la musica di Music Assistant sul telefono, con **copertina**, titolo, brani in **coda**, ▶/⏸, ⏹, ⏭ e la scelta
  della playlist; i brani del NAS si scaricano interi in anticipo, così una galleria non interrompe la musica.
- **🛰️ Satellite**: l'immagine del **meteo dal satellite** che si aggiorna da sola, anche **sulla tua zona** con il pallino dove sei.
- **📞 Telefono**: chiamate in arrivo e in corso, preferiti da chiamare con un tocco (app NaviHA).
- **📹 Telecamere Frigate**: il video dal vivo di una telecamera di Frigate (o di Home Assistant), scelta da un elenco.
- In guida si attaccano alla barra in basso e se ne vede uno alla volta (▲▼ per passare al successivo). Puoi crearne di tuoi:
  sono solo descrizioni, nessun codice. 📖 [Guida agli add-on](addons/README.md)

### 🏠 Tutto dentro Home Assistant
Tasti delle automazioni all'arrivo, sensori del viaggio in corso (arrivo, km, destinazione), **archivio dei viaggi**, **garage**
dei veicoli, impostazioni salvate per utente: tutto con servizi **gratuiti e senza chiave**.

## Funzioni

- **Pannello "Navigator" nella barra laterale**, a tutta pagina, anche da telefono (app Companion).
- **Ricerca** di indirizzi, città, attività e punti d'interesse con suggerimenti mentre scrivi.
- **Itinerario** con partenza, destinazione e fino a 10 tappe intermedie: riordina, inverti, trascina i segnaposto sulla mappa.
- Punti rapidi: **Casa** (posizione di Home Assistant), **la mia posizione** (GPS del dispositivo), zone e persone di Home Assistant, **preferiti** e **destinazioni recenti**.
- **Tocco breve** su un punto di interesse (anche un po' a lato dell'icona): la sua scheda con orari e contatti.
  **Tocco prolungato** (mezzo secondo) o **tasto destro** sulla mappa, anche in 3D: *Parti da qui*, *Aggiungi tappa*, *Arriva qui*,
  *Salva nei preferiti*.
- **Mappa 2D che ruota con due dita**: girando due dita la mappa ruota (poi trascinamento, zoom e clic tengono conto della
  rotazione); la bussola 🧭 in basso a destra la riporta col nord in alto. In guida la mappa gira da sola con la direzione di marcia.
- Mezzo: **auto, moto, bici, a piedi**. Opzioni: evita pedaggi, autostrade, traghetti.
  A piedi e in bici sensi unici e rotonde delle auto non valgono (lo ricorda una nota sopra i percorsi); a piedi Navigator
  preferisce marciapiedi, percorsi pedonali e strisce quando in OpenStreetMap sono disegnati a parte.
- Fino a **3 percorsi alternativi** con durata, distanza, orario di arrivo stimato e chilometri a pagamento.
- **Frecce del verso di marcia** sul percorso scelto (in 2D e in 3D): nelle rotonde e nei sensi unici si vede subito da che parte si va.
  In guida la parte già percorsa diventa **grigia e chiara** (senza frecce): davanti resta solo la strada da fare.
- **Pedaggi**:
  - le tratte a pagamento sono evidenziate in arancione sulla mappa ed elencate con nome (A4, A21…) e lunghezza;
  - **Ricalcola senza pedaggi**: Navigator evita le strade a pagamento e, se il server ne usa ancora qualcuna, la esclude e ricalcola finché il percorso è gratuito;
  - **Togli** una singola tratta: il percorso viene ricalcolato senza quella tratta (segnata con ✕ sulla mappa); le tratte tolte si possono ripristinare.
- **Indicazioni passo passo** in italiano: toccando un passo si vede **come in guida**: in alto la barra con freccia, distanza,
  testo e corsie (‹ › per scorrere le indicazioni, ✕ per chiudere), la mappa centrata sulla manovra e girata nel verso di marcia
  (in 2D e in 3D) e un segnaposto col logo di Navigator sul punto esatto.
- **Rotonde** con il numero dell'uscita ben visibile nell'icona, e **corsie** (auto e moto) sotto l'indicazione in guida, come in
  autostrada: le corsie da tenere sono chiare, le altre spente. Le corsie vengono da OSRM (dati di OpenStreetMap) e compaiono
  solo dove sono mappate.
- **Lavori e strade chiuse** (OpenStreetMap): dopo il calcolo, i lavori e le strade chiuse vicino al percorso sono segnati sulla
  mappa; se una **strada chiusa è proprio sul percorso**, Navigator ricalcola **aggirandola**. (Sono dati di OpenStreetMap, non il traffico del momento.)
- **Tempo con traffico** (⚙ → Traffico): Navigator non ha dati di traffico propri (i servizi liberi senza chiave non li offrono), ma
  può mostrare il tempo **con traffico** da un sensore di Home Assistant, es. l'integrazione gratuita *Waze Travel Time*, con i minuti
  di coda rispetto al tempo senza traffico. Vale per il percorso fisso impostato in quel sensore.
- **Navigazione** con la tua posizione: la mappa ti segue, in alto vedi la prossima manovra e la distanza, in basso tempo e km rimanenti e l'orario di arrivo. Nella barra c'è un tasto **🔊/🔇** che zittisce **solo la voce delle indicazioni** (gli avvisi di velocità, autovelox e meteo restano). La **barra delle indicazioni** si può spostare **più in alto o più in basso** tenendola premuta (resta sempre a tutta larghezza); l'altezza resta memorizzata per il tuo utente di Home Assistant (trascinala in cima per rimetterla al suo posto). Se esci dal percorso per qualche secondo compare il popup **"Ricalcolo del percorso…"** e Navigator rifà la strada da dove sei (con le stesse opzioni: pedaggi, tratte tolte, tappe ancora da raggiungere).
- Apri il percorso in **Google Maps**, **Waze** o **OpenStreetMap**, oppure copia il riepilogo.
- Mappe gratuite senza chiave: stradale, topografica, scura e satellite (Esri), escursionistica (OpenTopoMap); per divertirsi **Luna**, **Marte** e **deserto** (il satellite ricolorato, con crateri disegnati dal pannello).
- **Vista 3D** con rilievo del terreno ed edifici, anche in guida, con la prospettiva regolabile ([dettagli](#vista-3d)).
- **Punti di interesse sulla mappa** (⚙ → *Punti di interesse sulla mappa*): farmacie, ospedali, supermercati, ristoranti, bar,
  bancomat, hotel, colonnine di ricarica, distributori, polizia, poste, officine, scuole, chiese, tabaccherie e autovelox fissi
  (questi dall'elenco nazionale di OpenStreetMap che il backend aggiorna una volta alla settimana). Da OpenStreetMap (una sola richiesta per la zona visibile), visibili da
  vicino; in 2D un'icona colorata, in 3D l'edificio colorato con la categoria e sopra l'icona che fluttua. Tocca un punto per andarci. I punti arrivano dalle mappe vettoriali di OpenFreeMap (livello *poi* di OpenStreetMap), lette direttamente dal browser: subito, in 2D
  e in 3D. Solo se OpenFreeMap non risponde si usa Overpass (con Photon come riserva).
- **Scheda del punto di interesse**: toccando un bar, un ristorante, una farmacia… la scheda mostra gli **orari** con *aperto ora /
  chiuso* e quando chiude o riapre, telefono, sito, indirizzo e servizi (tavoli all'aperto, asporto, Wi-Fi, accessibilità), dai dati
  di OpenStreetMap (Nominatim, una richiesta solo quando apri la scheda). Se gli orari mancano o sono sbagliati, il link *correggi o
  aggiungi orari* porta al luogo su OpenStreetMap.
- Servizio **`navigator.plan_route`** per le automazioni (tempo di viaggio, distanza, pedaggi).

| Togli una tratta a pagamento | Ricalcola senza pedaggi |
| --- | --- |
| ![Tratta tolta](docs/images/screenshots/tratta-tolta.jpg) | ![Senza pedaggi](docs/images/screenshots/senza-pedaggi.jpg) |

## Installazione

### HACS (repository personalizzato)

[![Apri in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=LabirintoDigitale&repository=ha-navigator&category=integration)

1. HACS → ⋮ → **Repository personalizzati** → aggiungi `https://github.com/LabirintoDigitale/ha-navigator` come **Integrazione**
2. Installa **Navigator** e **riavvia Home Assistant**
3. Impostazioni → Dispositivi e servizi → **Aggiungi integrazione** → **Navigator**

Nella barra laterale compare **Navigator** con l'icona della rosa dei venti.

### Manuale

Copia la cartella `custom_components/navigator` nella cartella `config/custom_components/` di Home Assistant, riavvia e aggiungi l'integrazione.

## App per Android (NaviHA)

Oltre al pannello nella barra laterale, c'è un'**app per Android** che apre Navigator **direttamente sul telefono**, a tutto
schermo e senza la barra di Home Assistant, così lo usi come un vero navigatore: **NaviHA**.

- Accesso con **nome utente e password** di Home Assistant (anche con la verifica in due passaggi); la password non viene salvata.
- Si apre **direttamente su Navigator** e usa il **GPS del telefono** anche quando Home Assistant è in `http://` in rete locale
  (dove il browser non darebbe la posizione), con le **indicazioni a voce** di Android.
- Funziona anche in **Android Auto**: la stessa guida passa sullo schermo dell'auto.
- **Parte anche senza collegamento**: la prima volta che si collega l'app tiene sul telefono una copia del pannello, dei
  preferiti, delle impostazioni e degli ultimi percorsi (e, avviando la guida, anche del ritorno). Se la riapri dove non
  prende, si avvia lo stesso e la guida riparte sul percorso salvato; quando torna la rete si collega da sola e aggiorna i
  file cambiati. Senza rete non si possono cercare indirizzi né calcolare strade nuove. Servono NaviHA 1.9 e Navigator 1.32.
- **Lettore musicale**: ogni telefono con NaviHA diventa un lettore di Home Assistant (`media_player`, "NaviHA <telefono>").
  Music Assistant ci manda la musica come a qualsiasi altro lettore (in Music Assistant: *Impostazioni → Provider dei lettori →
  Home Assistant*, poi scegli il lettore NaviHA); il flusso passa da Home Assistant, quindi suona anche fuori casa, e dal
  telefono va in auto (Bluetooth o Android Auto). Il lettore è disponibile mentre l'app è aperta.
- **Brani del NAS scaricati interi**: se la musica di Music Assistant sta su un NAS (sorgente *Filesystem*), collega
  **la stessa cartella condivisa** anche in Home Assistant come archiviazione di rete con utilizzo **"Media"**
  (*Impostazioni → Sistema → Archiviazione*, oppure in Navigator: *⚙ → Add-on → 📁 Cartella della musica*, solo Home
  Assistant OS/Supervised). Navigator trova da solo i file sotto `/media`, qualunque nome abbia la cartella, e li manda al
  telefono interi: si scaricano in anticipo e una galleria non interrompe la musica. Senza la cartella collegata il brano
  suona lo stesso, dallo stream di Music Assistant.

**[⬇️ Scarica NaviHA.apk](https://github.com/LabirintoDigitale/ha-navigator/raw/apk/NaviHA.apk)** (ultima versione) e installalo sul
telefono (serve consentire le origini sconosciute). L'app ha bisogno dell'integrazione Navigator installata in Home Assistant.

## Servizi usati

Tutte le richieste partono da Home Assistant (nessuna chiave, nessun account):

| A cosa serve | Servizio | Note |
| --- | --- | --- |
| Percorsi | [Valhalla](https://github.com/valhalla/valhalla) su `valhalla1.openstreetmap.de` (FOSSGIS) | istruzioni in italiano, pedaggi, alternative |
| Percorsi (riserva) e corsie | [OSRM](https://project-osrm.org/) su `routing.openstreetmap.de` (FOSSGIS) | percorso se Valhalla non risponde (senza opzioni "evita"); in auto e moto le corsie agli incroci |
| Ricerca | [Photon](https://photon.komoot.io) (komoot) | suggerimenti mentre scrivi |
| Ricerca e indirizzi (riserva) | [Nominatim](https://nominatim.org) di OpenStreetMap | max 1 richiesta al secondo |
| Distributori (Italia) | [Anagrafica impianti attivi del MIMIT](https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv) | una volta al giorno, con la marca |
| Carburanti e prezzi (Italia) | [Prezzi alle 8 del MIMIT](https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv) | due volte al giorno |
| Autovelox fissi, parcheggi, punti di interesse | OpenStreetMap tramite [Overpass](https://overpass-api.de) | autovelox una volta alla settimana, parcheggi su richiesta, punti di interesse a riquadri di ~2 km (in memoria per un giorno) |
| Mappe | Esri (stradale, topografica, scura, satellite), OpenTopoMap | caricate dal browser; i server di OpenStreetMap bloccano le richieste da un Home Assistant in rete locale |
| Rilievo (vista 3D) | Quote del terreno [Mapzen/Tilezen Terrarium](https://registry.opendata.aws/terrain-tiles/) (AWS Open Data) | caricate dal browser, solo in 3D |
| Edifici 3D, gallerie | [OpenFreeMap](https://openfreemap.org) (dati OpenStreetMap, schema OpenMapTiles) | caricati dal browser, solo in 3D |
| Meteo lungo il percorso | [Open-Meteo](https://open-meteo.com) | previsioni orarie nei punti del percorso, all'ora di passaggio |
| Orari e contatti dei punti di interesse | OpenStreetMap tramite [Nominatim](https://nominatim.org) | una richiesta quando apri la scheda, in memoria |
| Lavori e strade chiuse | OpenStreetMap tramite [Overpass](https://overpass-api.de) | lungo il percorso, dopo il calcolo |

Sono servizi gratuiti offerti dalla comunità con limiti d'uso "ragionevole": Navigator è pensato per l'uso personale.
Nelle **opzioni dell'integrazione** puoi indicare i tuoi server Valhalla, OSRM, Photon o Nominatim.

## Servizio `navigator.plan_route`

Restituisce durata e distanza di un percorso, utile nelle automazioni (es. "quanto ci metto per andare al lavoro?").
`origin`, `destination` e `via` accettano un indirizzo, coordinate `lat,lon` o un'entità (`zone.home`, `person.mario`, `device_tracker.telefono`).

```yaml
action: navigator.plan_route
data:
  origin: person.mario
  destination: "Piazza Castello, Torino"
  mode: auto
  avoid_tolls: true
response_variable: percorso
```

Risposta: `duration_min`, `distance_km`, `has_toll`, `toll_km`, `has_highway`, `has_ferry`, `instructions`, `warnings`.

## Navigazione e posizione

Dopo aver calcolato un percorso, nella sezione **Navigazione** scegli da dove prendere la posizione e premi **Parti**. La stessa scelta vale per ◎ *La mia posizione*, che mostra il **veicolo** del mezzo scelto in quel punto, (anche prima di partire e come partenza "La mia posizione"); il link *📱 Mostra la posizione di questo dispositivo* mette un segnaposto grigio sul GPS (o sulla posizione stimata dal browser) del dispositivo che stai usando. Accanto a persone e dispositivi il menu dice da quanto è arrivata la loro ultima posizione; se è più vecchia di 10 minuti, **Parti** avvisa prima di partire:

- **GPS di questo dispositivo**: il più preciso, ma il browser lo concede solo se Home Assistant è aperto in **HTTPS**.
  Si può scegliere anche nell'**app Companion per Android**, che però spesso non passa il GPS alle pagine anche con tutte le autorizzazioni
  concesse: lì Navigator parte di norma dalla tua persona e, se il GPS non risponde, propone di usarla.
- **Una persona o un dispositivo di Home Assistant** (`person.…`, `device_tracker.…`): la posizione inviata dall'**app Companion**, funziona anche in http.
  Per aggiornamenti ogni pochi secondi attiva nell'app *Impostazioni → App Companion → Gestisci sensori → Posizione in background → Modalità alta precisione*.
  **Navigator lo fa da solo**: se la posizione del telefono è vecchia, prima di partire gli chiede di mandarne una nuova
  (comando `request_location_update` dell'app Companion, tramite il servizio `notify.mobile_app_…`) e aspetta fino a 25 secondi;
  in guida accende la **modalità alta precisione** (Android) e la spegne a Esci, e se le posizioni smettono di arrivare ne
  richiede una. Sul telefono serve solo il permesso di posizione **Consenti sempre** per l'app Companion, senza risparmio
  energetico per l'app.

Con un percorso calcolato premi **▶ Parti** (sulla mappa o nella sezione *Navigazione*): la mappa passa a tutto schermo e
**ruota con la direzione di marcia** (avanti è sempre in alto, la destra è la destra del veicolo). Il veicolo, visto dall'alto,
cambia col mezzo scelto (fuoristrada, moto, bicicletta o persona a piedi) e sta nel terzo basso dello schermo per vedere la strada davanti.

**Tenendo premuto ▶ Parti** (mezzo secondo) compaiono tre tasti: **🏠 Naviga verso casa**, **★ Naviga verso…** (l'elenco dei
preferiti, a caratteri grandi: si scorre col dito e toccandone uno la guida parte subito) e **✕ Annulla**. Sullo schermo di
Android Auto il tocco prolungato non arriva all'app: lì basta un **tocco su ▶ Parti** per aprire l'elenco, che ha in cima
**▶ Itinerario** per avviare la guida del percorso già pronto.

La **barra in basso** contiene tempo, km e orario di arrivo e, sotto, **◎** (centra sulla tua posizione), **🔎** (nelle
vicinanze), **3D** e **■ Ferma**, che chiude la navigazione e torna alla vista normale. Il **tipo di mappa** (stradale,
topografica, scura, satellite, escursionistica, Luna, Marte, deserto) si cambia dal menu dei km/h. La mappa si può anche trascinare col mouse o con un dito e ingrandire con due dita:
in quel caso smette di seguirti finché non premi **◎**.

### Schermo dell'auto: croce, velocità, riquadri e menu

Nell'app **NaviHA** con Android Auto il pannello è lo stesso, con comandi più grandi (⚙ → *Grandezza dei comandi in auto*).

- **Croce "Navigator"** (in alto a destra in guida): in alto a sinistra e a destra le **ore e i minuti attuali**, in basso, in
  verde, l'**ora di arrivo** prevista; al centro, tra **−** e **+** dello zoom, il **logo di Navigator** che fa da interruttore
  **giorno/notte**: acceso (luce calda) di giorno, spento di notte; toccandolo cambi modalità fino al prossimo tramonto o alba.
  In 3D le frecce **▲ / ▼** cambiano l'inclinazione. Fuori dalla guida la croce si può nascondere dal menu dei km/h.
- **Riquadro della velocità**: velocità a cifre luminose (rossa e lampeggiante sopra il limite), fuori dalla guida anche il
  cartello del limite della strada; a fianco la **batteria** del telefono, la **rete** (dati e Home Assistant) e la fonte del
  **GPS**: 🚗 dell'auto (da Android Auto o dall'app **NaviHA Bridge** sull'autoradio) o 📱 del telefono.
- **Menu dei km/h** (tocca il riquadro della velocità):
  - **🗺 Mappa**: ogni tocco passa al tipo successivo, il menu resta aperto;
  - **Navigator**: mostra o nasconde la croce (in guida è sempre visibile);
  - **☀ Luminosità ›** (solo nell'app NaviHA, con **NaviHA Bridge** installata sull'autoradio): due livelli, **Giorno** e
    **Notte**, con − e +; all'autoradio arriva quello della modalità giorno/notte in corso;
  - **📞 Telefono**, se è chiuso, e **🧩 Add-on ›**: l'elenco degli altri add-on chiusi o spenti da riaprire.
- **✥ Sposta i riquadri** (tasto nella barra in basso): tocca un riquadro e trascinalo; col tasto **⤢** cambi la grandezza
  (da 0,7 a 1,5 volte). La **barra verde** e la **barra in basso** si spostano su e giù (restano larghe quanto lo schermo); il
  blocco degli add-on resta attaccato alla barra in basso e la segue. **✓ Fine** salva tutto in Home Assistant, con posizioni
  diverse per la guida e per la mappa normale.
- **Nascondi automaticamente** (⚙): scegli quali riquadri spariscono dopo **10 secondi** senza tocchi (in guida) e quali restano
  sempre: barra in basso, croce Navigator, velocità, barra verde, ogni add-on. Un tocco breve fa ricomparire tutto. La scelta si
  fa **per schermo** (📱 telefono o 🚗 auto) e **per veicolo** del garage; con una chiamata in corso il Telefono resta visibile.
- **Mete probabili**: senza percorso, dopo 400 m dalla partenza compare *Seleziona destinazione* con preferiti, recenti e viaggi
  già fatti verso cui ti stai avvicinando; sullo schermo dell'auto è a tutta altezza e sparisce da solo dopo 20 secondi.

### Nelle vicinanze: distributori, parcheggi, autovelox

Con un percorso calcolato, la sezione **Nelle vicinanze** del pannello (e in guida il tasto **🔎** nella barra) apre l'elenco:

- **⛽ Distributori** lungo il percorso (in guida: i prossimi 40 km), entro 500 m dalla strada, in ordine di distanza, con la
  **marca** (Agip Eni, Api-Ip, Q8, Esso, Tamoil, Shell, pompe bianche…) e il filtro **★ Preferite** (marche scelte in ⚙).
  **➕ Tappa** aggiunge il distributore al percorso e lo ricalcola. In Italia l'elenco viene dall'**anagrafica ufficiale degli
  impianti attivi del MIMIT** (dati aperti Osservaprezzi), scaricata una volta al giorno; altrove da OpenStreetMap.
  Per ogni distributore ci sono i **carburanti venduti con il prezzo** (self, o servito se c'è solo quello), dal file
  *prezzo alle 8* del MIMIT scaricato due volte al giorno: i prezzi comunicati più di 7 giorni prima sono segnati in arancione.
  Il filtro per **carburante** (Benzina, Gasolio, Benzina speciale, **100 ottani**, Gasolio speciale, GPL, Metano, GNL) mostra solo
  gli impianti che lo vendono e permette di ordinarli per **prezzo più basso**; il carburante preferito si sceglie in ⚙.
  I nomi dei prodotti sono quelli commerciali comunicati dai gestori: "100 ottani" comprende quelli con *100* nel nome.
  Fuori dall'Italia i carburanti vengono dai tag di OpenStreetMap, senza prezzi.
- **🅿️ Parcheggi** pubblici entro 700 m dall'arrivo (o, in guida, vicino a te), con coperto / a pagamento / posti quando noti.
  **🅿️ Vai qui** imposta il parcheggio come arrivo. Fonte: OpenStreetMap (Overpass); se i server non rispondono, i parcheggi con
  un nome trovati con Photon.
- **📷 Autovelox fissi** sul percorso, da OpenStreetMap (tutta Italia, aggiornati una volta alla settimana). In guida compare
  in alto, sotto l'indicazione di svolta (che resta sempre visibile), la striscia "📷 Autovelox · limite · distanza" che scende fino a 0 a 600 m (1 km sopra i 90 km/h) e, se attivi, l'avviso a voce e un doppio beep; quelli
  orientati verso l'altra carreggiata vengono ignorati.

> Gli autovelox **mobili** non ci sono: non esiste una banca dati libera e aggiornata (le app che li mostrano usano dati
> propri o a pagamento).

I dati scaricati restano in `config/navigator_cache/`.

### Vista 3D

Il tasto **3D** (sulla mappa e nella barra della guida) inclina la mappa e mostra il **rilievo del terreno**, con le ombre sui
versanti, e gli **edifici in 3D** da vicino (con l'altezza dove è mappata in OpenStreetMap). Sopra il rilievo resta la mappa scelta
(stradale, satellite, topografica…), con percorso, tappe, distributori e veicolo. In guida la vista è inclinata, gira nella direzione
di marcia e ti segue; con due dita si può girare e inclinare, trascinando smette di seguirti fino a **Ricentra**.
I tasti **▲ / ▼** in alto a destra cambiano la prospettiva a passi di 15°: da 0° (mappa vista dall'alto) fino a 80°, quasi come
una telecamera sul cruscotto; l'inclinazione scelta resta anche per le volte successive.
In guida anche la **distanza** dalla macchina si regola e resta memorizzata: con le dita, con la rotella o con **+ / −**
(anche il gesto con due dita per inclinare viene ricordato); lo zoom con le dita non smette di seguirti, solo il trascinamento
sì. **◎** torna sulla posizione mantenendo la distanza scelta; premuto **due volte di seguito** rimette quella predefinita. Se una collina o la montagna alle
spalle finirebbe davanti alla telecamera, Navigator abbassa l'inclinazione quanto basta (la vista resta sopra il terreno e
vicina alla macchina; quando la valle si apre torna quella scelta); **◎** rimette lo zoom automatico. Premuto di nuovo,
**3D** torna alla mappa piatta; la scelta resta per le volte successive.

- Usa la grafica del telefono (WebGL) e scarica anche le quote del terreno: consuma più batteria e dati della mappa piatta.
- In ⚙ si sceglie quanto accentuare il rilievo e lo **stile degli edifici**: *Colorati* (bassi chiari, alti azzurri, con chiari e scuri
  sulle facciate), *Con finestre* (facciate chiare con finestre distanziate, tetti pieni) o *Semplici*; gli edifici si possono anche togliere.
- **Nomi dei paesi in 3D**: sopra città, paesi e frazioni il nome a grandi lettere bianche in rilievo, piantate nel paesaggio e sempre
  girate verso di te; più grandi per i luoghi più importanti. Capoluoghi e città principali si vedono anche con la mappa lontana
  (sempre più lontano man mano che allarghi), paesi e frazioni compaiono avvicinandosi. Si tolgono in ⚙ (*Nomi dei paesi in 3D*).
- La libreria 3D ([MapLibre GL JS](https://maplibre.org)) è inclusa in `frontend/maplibre` e si carica solo alla prima pressione di **3D**.

### Home Assistant: sensori, pulsanti all'arrivo, archivio e garage

- **Sensori per ogni utente** (nascono la prima volta che l'utente usa la guida): `sensor.navigator_<nome>_arrivo` (orario di arrivo,
  con destinazione, indirizzo e mezzo negli attributi), `sensor.navigator_<nome>_tempo_rimanente` (minuti) e
  `sensor.navigator_<nome>_distanza_rimanente` (km). Si aggiornano durante la guida e tornano "sconosciuto" con **Esci** (o dopo
  15 minuti senza aggiornamenti). Esempio: accendere il riscaldamento quando mancano 15 minuti a casa, o aprire il cancello a 2.
- **Pulsanti all'arrivo** (⚙): entità a scelta (cancello, garage, serratura, luci, script…) che in guida, a meno di 500 m dalla
  destinazione, diventano tasti grandi nella barra in basso (di serie solo arrivando a Casa).
- **Live** (scheda *📡 Live* del pannello): le guide in corso di **tutti gli utenti** di Home Assistant, aggiornate ogni 10 secondi:
  chi guida, con che veicolo, da dove a dove, arrivo previsto, tempo e km che mancano, velocità e da quanto è arrivata l'ultima
  posizione. Ognuna si può mostrare o togliere dalla mappa (2D e 3D) con la casella: traccia percorsa finora, veicolo col nome
  nella direzione di marcia e bandierina dell'arrivo, ognuna col suo colore; toccando il nome la mappa va su quella persona. A guida
  finita (Esci, o nessun aggiornamento per 15 minuti) sparisce dalla lista.
- **Archivio** (scheda *🗂️ Archivio* del pannello): ogni guida viene salvata **man mano** per il tuo utente (punti GPS e totali ogni
  30 secondi e quando l'app va in secondo piano; senza **Esci** il viaggio resta, segnato "interrotto") con data, partenza e arrivo,
  veicolo, km, tempo, velocità media e massima e la traccia; viaggi raggruppati per mese con i totali, e si possono mostrare sulla
  mappa (più viaggi insieme, colori diversi).
- **Garage** (⚙), **condiviso da tutti gli utenti** di Home Assistant (chiunque può aggiungere o modificare i veicoli): i veicoli con nome, targa e tipo (auto, moto, scooter, furgone, camper, bici, altro). Nel menu **Veicolo**
  (sopra l'itinerario) c'è in cima **Base**, con i bottoni Auto / Moto / Bici / A piedi per scegliere il mezzo; scegliendo un
  veicolo del garage i bottoni spariscono: il mezzo del percorso viene dal tipo (moto e scooter → moto, bici → bici, gli altri →
  auto) e sulla mappa compare il suo disegno visto dall'alto. Per ogni veicolo scegli il **disegno** (SUV, berlina, utilitaria,
  station wagon, sportiva, fuoristrada, pick-up, furgone, camper; moto e scooter; bici) e accanto il **colore**: cambia tutta la
  carrozzeria, tranne nel SUV blu e grigio originale dove cambia solo il blu. L'anteprima colorata si vede nel garage e accanto al
  menu Veicolo. Il veicolo scelto viene ricordato per il tuo utente di Home Assistant (anche su altri dispositivi) e resta
  nell'archivio.

### Meteo lungo il percorso e modalità notte

- Dopo il calcolo, il **meteo previsto lungo il percorso all'ora in cui passerai** (Open-Meteo, gratuito e senza chiave), su tutta
  la lunghezza del viaggio: temperature e avvisi per neve, pioggia, rischio ghiaccio, **gelo** (0 °C o meno, termometro blu con il
  cristallo di ghiaccio), **freddo: possibile ghiaccio** (tra 0 e 3 °C, lo stesso simbolo in azzurro chiaro: come il fiocco di neve
  sul cruscotto, ponti e tratti in ombra possono essere ghiacciati), vento forte, nebbia e temporali, con le icone sulla mappa.
  Nel pannello la sezione *Meteo lungo il percorso* (si apre toccandola; nell'intestazione il riassunto) elenca i **tratti** con gli
  avvisi, con km, orari e temperature, e i km controllati. In guida un avviso (anche a voce) quando uno di questi punti è a meno di
  10 km (disattivabile in ⚙).
- **Orario di partenza** per il meteo: nella sezione *Meteo lungo il percorso* scegli **Adesso** oppure un giorno e un'ora (fino a
  circa due giorni e mezzo, quanto coprono le previsioni), per esempio la sera prima per *domani alle 7:00*: gli avvisi sono quelli
  delle ore in cui passerai davvero. Premendo **Parti** si torna ad *adesso*.
- **Veicolo in 3D** (⚙ → Vista 3D): in guida, e prima di partire sulla posizione seguita, il tuo mezzo è un modellino 3D "a blocchi" (con luci e ombre come gli edifici),
  nella forma e nel colore del veicolo scelto nel garage (SUV, berlina, utilitaria, station wagon, sportiva, fuoristrada, pick-up,
  furgone, camper, moto, scooter, bici) o del mezzo di Base, persona a piedi compresa; resta di misura simile sullo schermo a ogni zoom.
  Dietro c'è la **targa** del veicolo del garage (stile targa italiana). Spento, torna il disegno piatto.
- **Nuvole in 3D** (⚙ → Vista 3D): con la vista inclinata, nuvole soffici a 500–1400 m sopra il terreno, che galleggiano sul
  paesaggio verso l'orizzonte, tante quanta la nuvolosità prevista nella zona (Open-Meteo, su ~18 km intorno) e lungo il percorso;
  grigie dove piove. La parte bassa dello schermo (la strada) resta sempre libera; dall'alto spariscono per non coprire la mappa. In 3D anche le icone del meteo lungo il percorso stanno sospese in cielo.
- **Modalità notte** (⚙ → Mappa): automatica al tramonto (sole di Home Assistant), sempre o mai. Mappa stradale e topografica scure,
  satellite attenuato, in 3D cielo notturno, edifici scuri e finestre accese.

### Gallerie

Con la vista 3D attiva Navigator riconosce le **gallerie** sul percorso (strade in galleria di OpenStreetMap, dalle mappe di
OpenFreeMap, man mano che la zona si carica): sulla mappa quei tratti sono **grigi a trattini**, perché la linea in 3D segue
comunque il terreno e sembrerebbe salire sulla collina.

In guida, entrando in una galleria riconosciuta:

- al posto della mappa compare l'**animazione di un tunnel** stilizzato che scorre (più veloce quando vai più forte), con
  *"In galleria · uscita tra circa …"*; si può disattivare in ⚙ → *Animazione in galleria*;
- il GPS di solito si perde o ti mette sulla strada sopra la collina: Navigator **stima la posizione** facendola avanzare sul
  percorso, ignora le posizioni sbagliate e **non ricalcola**. Parte dalla velocità d'ingresso e in pochi secondi passa
  all'andatura prevista: la media dei tuoi ultimi 5 passaggi in quella galleria e in quel verso (misurata all'uscita e
  ricordata sul dispositivo, dai 200 m in su) o, la prima volta, quella ricavata da andatura recente, limite e percorso;
- quando il GPS ti ritrova all'uscita si torna alla posizione vera.

Le gallerie trovate restano note anche tornando alla mappa piatta.

### Impostazioni (⚙ in alto a destra)

Valgono per il dispositivo che stai usando:

- **Indicazioni vocali**: avviso in anticipo ("Tra 300 metri, svolta a destra", da più lontano quando vai veloce), avviso al momento della manovra, ricalcolo e arrivo.
- **Lingua delle indicazioni e della voce**: italiano, inglese, tedesco, francese o spagnolo (anche il testo delle indicazioni cambia lingua).
- **Voce**: donna, uomo o una voce precisa fra quelle del browser (con Edge su Windows ci sono le voci "Natural", molto realistiche).
- **Stile della voce**: Normale, Calma, **Morbida** (calda, più lenta e più bassa), Energica o **Personalizzata** con i cursori di
  **velocità** e **tono**; scegliendo uno stile la voce si fa sentire subito. Vale per la voce del browser: nell'app Android velocità
  e tono si regolano nelle impostazioni di sintesi vocale di Android.
- **Riproduci su**: il browser (computer, iPhone, Chrome) oppure il telefono con l'**app Companion**. Nell'app Android la pagina non sa parlare: Navigator manda il testo al telefono (comando `TTS` del servizio `notify.mobile_app_…`) e la voce è quella della sintesi vocale di Android.
- **Zoom automatico in base alla velocità**, con due interruttori separati:
  - **mappa 2D**: in guida più vicino in città e più largo in autostrada; dopo **+**, **−** o il pinch resta il tuo zoom per 20 secondi;
  - **vista 3D**: la distanza dalla macchina cambia con la velocità partendo da quella che hai scelto; spento, la distanza resta sempre quella scelta.
- **Beep quando superi il limite**: in guida la barra mostra la tua velocità e il cartello del limite del tratto (da OpenStreetMap, per auto e moto); oltre il limite (+3 km/h, +5% sopra i 60) la velocità diventa rossa e suona un beep, al massimo ogni 5 secondi.

Se il GPS risponde **"posizione negata"** (per esempio nell'app Companion), Navigator apre una finestra con i passi per
riattivare il permesso su Android, iPhone o nel browser, un tasto per aprire le impostazioni dell'app Companion (e, dove
l'app lo permette, quelle di sistema) e un tasto per usare invece la posizione della tua persona di Home Assistant.
La stessa finestra si apre dal link *Problemi con il GPS?* nella sezione *Navigazione*.

Navigator considera "fuori percorso" una posizione a più di 45 m dalla strada (30 m a piedi o in bici, più l'imprecisione del GPS).
Se resti fuori per almeno 6 secondi (e almeno due posizioni) ricalcola il percorso dalla posizione attuale; trascinando la mappa smette di seguirti finché non premi **Ricentra**.

### Add-on (finestre sulla mappa)

Gli **add-on** aggiungono **finestre sulla mappa** (2D e 3D), con un'immagine che si aggiorna da sola e dei tasti sopra:
per esempio il **meteo dal satellite** (anche intorno a te, col pallino dove sei) o la **musica da Music Assistant**
(copertina, play, stop, brano successivo, scelta della playlist). In guida si attaccano alle barre, uno alla volta.

- Si installano da **⚙ → 🧩 Add-on**: da un file .zip, da un indirizzo o con i tasti degli esempi.
- Valgono per tutti i dispositivi, auto compresa; per ognuno scegli dove compare (in guida, in pianificazione o entrambe).
- Sono solo descrizioni (`addon.json`): **nessun codice viene eseguito**.

📖 **[Guida completa agli add-on: come si usano e come si creano](addons/README.md)**, con tutti i campi, i segnaposto
della posizione, i tasti, gli elenchi e gli esempi pronti.

## Note

- **Impostazioni salvate in Home Assistant**: le scelte fatte in ⚙ (visualizzazione, audio, avvisi, 3D…), le posizioni e
  grandezze dei riquadri sulla mappa, gli add-on chiusi e il formato scelto di ogni add-on, la musica (casuale, ultima
  playlist), il veicolo, il mezzo, le strade da evitare e il tipo di mappa restano anche nel tuo utente di Home Assistant:
  un aggiornamento dell'app, una cache svuotata o un telefono nuovo non le fanno perdere (vale la modifica più recente).
  Restano solo sul dispositivo la voce scelta, il Bluetooth per le chiamate e la fonte della posizione.
- **Strade alternative alle svolte**: in guida, negli ultimi 300 m prima di una svolta, sulla mappa (2D e 3D) compaiono in
  grigio i primi 50 m delle altre strade dell'incrocio (disegnate come strade, con bordi e mezzeria bianchi): l'anello e tutte le uscite della rotatoria, i rami del bivio o
  dell'incrocio, sotto il percorso blu; passata la svolta spariscono. Dati di OpenStreetMap (Overpass). Si spegne in ⚙.
- **Tappe intermedie**: arrivato a una tappa, Navigator lo dice (voce e finestra) e compare il tasto **⏻ Esci**; se riparti la
  guida continua. Se chiudi l'app, alla riapertura il percorso da dove sei alle tappe rimaste è già pronto: basta **Parti**.
- **Mezzo agganciato al percorso**: in guida, quando sei sulla strada, il mezzo sta sulla linea blu (un po' a destra) invece
  che esattamente sul GPS; allontanandoti torna man mano sulla posizione vera. Si spegne in ⚙.
- **Strada scavata nel 3D**: nella vista 3D il terreno lungo il percorso viene spianato (pendenza al massimo dell'8%): la
  strada non fa più su e giù seguendo il rilievo, come nella realtà con gallerie, trincee e ponti. Si spegne in ⚙.
- **Musica**: le liste di brani le gestisce NaviHA (ordine e casuale senza ripetizioni); la playlist "casuale" di Music Assistant
  diventa un casuale su tutto l'archivio gestito da NaviHA, 3 brani alla volta senza ripetere quelli già sentiti. Mentre
  suona un brano l'app scarica in anticipo i 2 successivi; senza
  copertura dati la finestra della musica lascia solo ▶/⏸ (il brano già scaricato continua).
  Con la musica che suona e la sua finestra che non si vede (chiusa o nascosta), i tasti ⏸ ⏹ ⏭ stanno sotto i km/h, in guida e
  fuori, e in grande nell'animazione della galleria; spariscono quando la musica si ferma (in pausa restano 2 minuti, per
  riprendere). Senza segnale resta solo ⏸/▶: ⏹ e ⏭ spariscono in 2-4 secondi e tornano col segnale. In guida, quando ricompare la
  barra in basso, ricompare anche la finestra della musica.
- **Automatizza al passaggio**: tieni premuto sulla mappa → **⚡ Automatizza al passaggio**, poi tocca verso dove vai
  passando di lì (es. dal punto davanti al cancello, verso il cancello): compare la linea di passaggio con la freccia in quel
  verso. Nella finestra scegli la larghezza della linea (15 m all'inizio), il nome e cosa fare. Quando ci passi sopra nel verso della
  freccia (con Navigator aperto, in guida o no), Home Assistant riceve l'evento `navigator_passaggio` (con il nome della linea e
  chi è passato, da usare come trigger "Evento" nelle automazioni) e, se l'hai scelta, esegue l'azione scelta come per i pulsanti
  all'arrivo: cerchi l'entità (cancello, porta del garage, luce, interruttore, serratura, pulsante, script, scena,
  automazione…), la tocchi e nella scheda con la descrizione scegli il comando (apri, chiudi, accendi, spegni, inverti, premi,
  sblocca…). Le azioni possono essere **più d'una**: ogni entità scelta si aggiunge alla lista, che parte nell'ordine
  indicato; ogni riga ha **▲ / ▼** per spostarla e **🗑** per toglierla. Se ne possono fare quante se ne vogliono: in ⚙ → **🏠 Automazioni** → **⚡ Automatismi al passaggio** l'elenco, da vedere sulla mappa,
  modificare o eliminare (anche toccando la linea arancione sulla mappa, in 2D e in 3D).
  Le **barriere geografiche** si vedono anche nella **vista 3D**, distese sul terreno con la freccia del verso: toccando la linea
  o la freccia si apre la finestra per modificarla. Con **✥ Riposiziona** la barriera si "svuota" (tratteggiata, col segno ✥
  attaccato alla sbarra): tieni premuto e trascina, al rilascio resta lì e si salva (**Annulla** la rimette dov'era).
  Quando la attraversi nel verso giusto e Home Assistant l'ha ricevuto, Navigator lo dice a voce: *"Barriera geografica attivata"*.

  <p align="center"><img src="docs/images/screenshots/barriere-3d.jpg" alt="Vista 3D sul satellite con due barriere geografiche arancioni e la freccia del verso" width="460"><br><sub>Barriere geografiche in 3D: toccale per modificarle o riposizionarle</sub></p>
- **Esci a fine guida**: quando la guida finisce (tasto Ferma o arrivo), nell'app NaviHA compare al centro un grande tasto
  **⏻ Esci** che chiude l'app e ferma tutto (musica, lettore, posizione); se non lo tocchi sparisce dopo 20 secondi.
- **Naviga inverso**: ogni volta che riapri l'app vicino alla meta dell'ultima guida (arrivato, o chiusa lì), al centro
  compare un grande tasto **↩ Naviga inverso**: rifà il percorso al contrario, da dove sei al punto di partenza (tappe
  comprese, in ordine inverso), e avvia subito la guida. **✕ Annulla** non lo propone più per quel percorso; se non tocchi
  niente spariscono dopo 20 secondi e la proposta torna alla prossima apertura, finché non fai un percorso nuovo.
- **Esportazione in CSV**: il tasto **⬇** accanto a ogni viaggio dell'*Archivio* e a ogni traccia dei giorni (*Live*) scarica
  tutti i punti salvati, con chi ha fatto il viaggio o la traccia (per le tracce dei giorni anche data, ora, distanza, secondi e velocità fra un punto e l'altro), con la
  colonna **filtro** che dice se il punto è mostrato sulla mappa o scartato come lettura sbagliata del GPS.
- **Registro dettagliato (debug)**: per capire un problema senza toccare niente mentre guidi. Si accende da *Impostazioni →
  Dispositivi e servizi → Navigator → Configura → Registro dettagliato* (solo amministratori). Acceso, Home Assistant salva
  tutto quello che fanno pannello, app NaviHA, guida (GPS ogni 10 s con la fonte: auto o telefono, voce, ricalcoli, posizione del mezzo), lettore musicale e
  add-on in `/config/navigator_logs/` (un file al giorno, tenuti 4 giorni); si scaricano anche da *⚙ → Add-on → 🧾 Registro
  dettagliato*. Registra **solo mentre l'app NaviHA è aperta** (dal browser o con l'app chiusa niente), così lo switch può
  restare acceso. **Spento non salva e non manda niente**, nemmeno dall'app. Dopo averlo acceso o spento riapri il pannello.
- Il tasto **⛶** (sulla mappa e nella barra della guida) mette Navigator a **schermo intero**, anche in orizzontale: solo la mappa,
  senza la barra laterale e l'intestazione di Home Assistant (e, dove il browser lo permette, senza le barre del telefono). premuto di nuovo torna normale.
  A schermo intero e durante la guida lo **schermo resta acceso**: Navigator usa il blocco dello standby del browser o, dove manca
  (es. app Companion), un piccolo video muto in loop.
- *La mia posizione* usa il GPS del dispositivo: il browser la concede solo se Home Assistant è aperto in **HTTPS** (o dall'app Companion).
- Valhalla tratta "evita pedaggi" come una preferenza forte: se l'unica strada possibile è a pagamento, Navigator lo segnala.
- Le app esterne (Google Maps, Waze) ricalcolano il percorso per conto loro: le tratte tolte in Navigator non vengono trasmesse.

## Crediti

Dati cartografici © [OpenStreetMap](https://www.openstreetmap.org/copyright) e collaboratori (ODbL).
Mappa interattiva: [Leaflet](https://leafletjs.com) (BSD-2-Clause), incluso in `frontend/leaflet`.
Vista 3D: [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), incluso in `frontend/maplibre`.
Rilievo: dati [Mapzen/Tilezen](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) (SRTM, GMTED, ETOPO1 e altri).
Edifici: [OpenFreeMap](https://openfreemap.org), © [OpenMapTiles](https://openmaptiles.org), dati © OpenStreetMap.

## Licenza

[PolyForm Strict 1.0.0](LICENSE) © LabirintoDigitale: Navigator si può **installare e usare gratis** da chiunque, anche a scopo
commerciale (aziende, professionisti: permesso aggiuntivo in testa al file LICENSE), ma il codice **non si può modificare, ridistribuire né riutilizzare** per creare altri
progetti o prodotti simili. Leaflet e MapLibre, inclusi nel pannello, mantengono le loro licenze BSD.

---

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/W4M829BGBC)
