# SVG.03 — Validazione del SVG con i contorni

Stato: eseguito il 2026-12-23 sul branch `task/svg.03-validation`, **integrato in `main`** per fast-forward
il 2026-12-24. Esito **PASS WITH WAIVER**: due
criteri non sono soddisfatti per intero e l'utente ha derogato le parti mancanti ([sotto](#deroga)).
Nessuna soglia e nessun criterio modificati, adapter e core non toccati. L'utente ha deciso di mantenere
la strategia C e di **non implementare la strategia D**. Il passo successivo, non avviato, è
[GATE-SVG](../operativi/svg/gate-svg.md).
Brief: [svg.03](../operativi/svg/svg.03.md). Strumenti: [experiments/svg.03](../../../experiments/svg.03/README.md).

Ogni affermazione è di uno di tre tipi: **provato** (eseguito qui, con l'uscita osservata),
**non verificato** (non eseguito, con il motivo), **valutazione** (ragionamento, non prova).

## Ambiente

MacBook Pro (M3 Max, alimentato), macOS 14.8.9. LilyPond 2.26.0 e 2.27.6 fissati, x86_64 sotto
Rosetta 2. Bravura 1.482, Leland 0.80, Petaluma 1.065 con gli SHA-256 del brief, **installati anche
nel sistema del Mac** (`/Library/Fonts`). Chrome 159.0.8154.113 senza finestra, Firefox 162.0.2
(scaricato da mozilla.org in una cartella temporanea, profilo nuovo, con finestra), applicazione Safari
26.6.1, Python 3.13.0, Node 25.8.1.

Dispositivi veri, collegati via USB:

- **iPad Air 13** (iPad15,5), iPadOS 27.2, Safari 27.2. Non pilotabile (modalità sviluppatore spenta):
  le pagine si percorrono da sole, l'utente tocca e guarda. Server raggiungibile solo dal cavo.
- **Tablet Huawei AGS-L09**, Android 7.0, Chrome 114, 800×1280. Pilotato via `adb` e dal protocollo
  DevTools; pagine servite su `127.0.0.1` del Mac e raggiunte con `adb reverse`.

## Matrice piattaforma × prova

| Prova | macOS Chrome | macOS Firefox | macOS Safari | iPad Safari | Android Chrome | Windows / Linux |
|---|---|---|---|---|---|---|
| `file://` | sì | sì | sì | no, HTTP sul cavo | no, HTTP sul cavo | non verificato |
| inline e `<img>` | sì | sì | sì | sì | sì | non verificato |
| SVG da solo | sì | sì | solo a vista | non verificato | sì | non verificato |
| due SVG in pagina, primo nascosto | sì | sì | sì | sì | sì | non verificato |
| CSP (due politiche) | sì | sì, con link blu (sotto) | sì | sì | sì | non verificato |
| 0 richieste di rete | sì | sì | sì, metodo più debole | sì, metodo più debole | sì | non verificato |
| il motore trova ogni glifo con link | sì | sì | sì | sì | sì | non verificato |
| clic o tocco vero | sì | sì | **non verificato** | col dito, campione | sì ([risultati](#tocco-sui-dispositivi-provato)) | non verificato |
| font assente dal sistema | no: installati | no: installati | no: installati | **sì** | **sì** | non verificato |

Il computer Windows non era disponibile. **Nessun dispositivo è stato simulato.**

## Browser (provato)

`experiments/svg.03/browsers.py`: corpus SVG ed essenziale, tre font, due versioni; 111 pagine, di cui
tre di controllo. Ogni pagina chiede al motore, glifo per glifo, se nel punto del glifo c'è quel glifo
(`elementFromPoint`); sulle pagine inline Chrome e Firefox lo cliccano poi con il puntatore del
protocollo di automazione.

| | Chrome | Firefox | Safari | iPad | Android |
|---|---|---|---|---|---|
| pagine percorse | 111 | 111 | 105 (senza i sei SVG da soli) | 105 (come Safari) | 111 |
| istanze di glifo controllate | 12 526 | 12 526 | 12 526 | 12 526 | 12 526 |
| di cui con link, raggiunte | 8824 su 8824 | 8824 su 8824 | 8824 su 8824 | 8824 su 8824 | 8824 su 8824 |
| clic o tocchi automatici sul link giusto | 4372 su 4372 | 4372 su 4372 | non eseguiti | non eseguiti | 4070 su 4372 |
| sul link sbagliato | 0 | 0 | — | — | 10 |
| richieste di rete delle pagine | 0 | 0 | 0 risorse | 0 risorse | 0 |

- I glifi senza link (chiavi, indicazioni di tempo, **alterazioni delle note** e simili) non ne hanno
  nemmeno con `svg-text keep`: tolti i glifi, i due file sono uguali byte per byte. Le alterazioni in
  chiave il link ce l'hanno, e porta a `\key`. Che le alterazioni delle note non ne abbiano è di
  LilyPond: verificato con la 2.26.0 senza adapter.
- La pagina di controllo, che chiede un'immagine a `127.0.0.1`, è rilevata ovunque: la prova «0
  richieste» può vedere una richiesta. L'icona (`favicon.ico`) che il browser chiede da sé a un server
  non è contata. In Safari non c'è un monitor di rete: si usano la Resource Timing API della
  pagina e il registro del raccoglitore locale, che ha visto solo la richiesta del controllo.
- Safari non si lascia pilotare senza cambiare le sue impostazioni: le pagine si passano da sole i
  risultati. Lì il test di collisione è del motore, ma **nessun clic vero è stato fatto**.
- Firefox arrotonda al pixel intero la posizione del puntatore automatico: i clic si fanno su pixel
  interi dell'inchiostro. Con le coordinate frazionarie 679 clic cadevano nel vuoto accanto ai
  tratti sottili, nessuno su un altro link.

### Resa

Confronto delle schermate con la pagina inline dello stesso motore (`moved` di SVG.01, limite 1 %).

| Pagina | Chrome | Firefox | Android |
|---|---|---|---|
| due SVG impilati; primo nascosto; CSP che ammette gli stili | 0 % | 0 % | 0 % |
| SVG da solo | 0,75 % | 0 % | 0 % |
| `<img>` | 0,75 % | **2,9 %** | 0 % |
| CSP che vieta gli stili | 0,31 % | 0,30 % | 0,75 % |

- `<img>` in Firefox supera l'1 %. Le differenze viste stanno nell'antialiasing di righi e gambi; le
  stesse pagine a densità 3× scendono allo 0,04 %. Che a densità 1 lo scarto sia solo antialiasing è
  una **valutazione** basata su queste due osservazioni.
- Con la CSP che vieta gli stili, Firefox colora **di blu** gli elementi con link (la misura, in scala
  di grigi, non lo vede). Succede anche a LilyPond in Emmentaler senza adapter: sono gli attributi
  `style` dei link, limite già noto. Chrome e Safari restano neri. La spaziatura di «(♩ = 96)» cambia
  per la stessa causa.
- Safari: il disegno di `<img>` è stato riletto da un `canvas` e differisce da quello di Chrome
  dell'1,9–4,3 % (motori diversi, nessuna soglia applicabile); inline, da solo, due SVG e CSP severa
  sono stati guardati a schermo su un caso ciascuno, senza glifi mancanti o fuori posto. È un
  controllo **a vista**, non una misura.
- iPad: `<img>` riletto da `canvas` differisce da Chrome del 2,5–4,6 %. L'utente ha visto le sezioni
  inline, `<img>` e a due SVG complete (**a vista**).

### Font assente dal sistema (provato)

- **Android:** fra i 149 file di `/system/fonts` nessuno è Bravura, Leland, Petaluma, Emmentaler o SMuFL;
  la pagina non rileva Bravura; il controllo con i glifi come testo mostra riquadri vuoti (schermata), e
  nella stessa pagina la musica con i contorni è completa.
- **iPad:** la pagina non rileva Bravura e l'utente vede riquadri vuoti nel controllo e la musica completa
  altrove. L'elenco dei font di iPadOS non è leggibile da qui.

### Tocco sui dispositivi (provato)

**Android**, tocchi generati dentro Chrome su ogni glifo con link di ogni pagina inline, mirati
sull'inchiostro:

| | Tocchi | Link giusto | A vuoto | Link sbagliato |
|---|---|---|---|---|
| adapter | 4372 | 4070 (93,1 %) | 292 (6,7 %) | 10 (0,2 %) |
| controllo: LilyPond senza adapter, una pagina | 132 | 121 (91,7 %) | 11 (8,3 %) | 0 |
| adapter, tocchi di Android (`adb input tap`), campione | 78 | 77 | 0 | 1 |

- I 10 link sbagliati sono tutti una **dinamica** accanto a una sillaba del testo cantato: si apre il
  link della sillaba.
- A vuoto restano soprattutto tocchi su simboli piccoli: sui 252 esaminati il riquadro mediano è di
  9 × 7 px CSS, circa 2 × 1,5 mm sullo schermo. In 189 il glifo è proprio l'elemento nel punto del clic, ma
  Chrome consegna il clic a una linea vicina o allo sfondo; negli altri 63 il punto era già fuori.
- **Valutazione:** è la correzione del tocco di Chrome, che sceglie un bersaglio nel raggio del dito. Il
  controllo senza adapter ha una quota simile di tocchi a vuoto, ma è una sola pagina con un'altra
  impaginazione: non prova che i link sbagliati si avrebbero anche lì.

**iPad**, col dito, a mano: nel primo giro tre tocchi registrati, su nota, pausa e dinamica (quelli a vuoto non lo erano); nel secondo
sei tocchi, quattro sul simbolo (nota, corona, trillo, dinamica) e **due a vuoto**: un'alterazione, che
non ha link, e un **accento**, che lo ha ed è largo circa 2 mm. È un campione, non una frequenza.

## Geometria (provato)

`proto.py build` e `inspect_svg.py`, tolleranza 0,001 spazi.

| Corpus | Glifi SMuFL (adapter) | Mancanti | Oltre 0,001 | Massimo |
|---|---|---|---|---|
| `corpus/svg/notation.ly` | 2684 | 0 | 0 | 0,00045 |
| `corpus/essential` (mai provato prima) | 3348 | 0 | 0 | 0,00044 |

- Gli strumenti hanno retto il corpus essenziale senza estensioni. `07-dots-scripts-dynamics` avvisa,
  come deve, che `scripts.stopped` e `scripts.open` restano in Emmentaler.
- 0 codepoint privati, 0 id doppi, 0 riferimenti esterni; 2396 link come con `svg-text keep`.
- I file dell'adapter sul corpus SVG sono uguali byte per byte a quelli del prototipo `path`.
- Alcuni glifi di **Emmentaler** (non sostituiti) superano 0,001, fino a 0,012: succede identico in
  LilyPond senza adapter (`09-system`, 6 glifi, 0,011129) ed è l'arrotondamento della scala già
  descritto nell'[audit](svg.01-audit.md#geometria).

### Confronto con il PDF, a parità di testo (provato)

`experiments/svg.03/pdf_compare.py`. Scelta dichiarata: **stesso testo**, non senza testo. PDF e SVG
usano Times New Roman, Arial e Courier New, installati nel sistema.

| Misura, 72 partiture (12 sorgenti × 3 font × 2 versioni) | Risultato |
|---|---|
| layout: glifi del PDF contro `svg-text keep`, con font, nome e matrice | 7758, 0 diversi, scarto massimo 3·10⁻¹⁴ |
| pagine uguali per numero, 0 codepoint privati nel SVG | sì |
| immagini a 200 dpi, Ghostscript contro Chrome: `moved` | 3,4–8,5 % |
| controllo negativo (PDF senza font SMuFL) | 19–90 % |
| scarto fra le due immagini a 508 dpi | fino a 0,10 mm |
| differenza fra quello scarto e quello di LilyPond in solo Emmentaler | al massimo 0,006 mm |

Le immagini **non** coincidono entro l'1 % usato per i confronti fra pagine dello stesso motore. Lo
scarto di posizione c'è anche fra PDF e SVG di LilyPond senza adapter, quindi non viene dai contorni;
la sua causa nei backend di LilyPond non è stata cercata. La geometria dell'adapter è provata dal
layout e dalla tabella precedente, non dalle immagini.

## `-dcrop`, `-dpreview`, `lilypond-book` (provato)

`experiments/svg.03/outputs_check.py`: 36 casi (tre font, due versioni), ciascuno compilato con i
contorni, con `svg-text keep` e senza adapter. **Tutti passano:** stessi file; nessun codepoint
privato; un `path` per ogni glifo; il resto uguale a `keep` byte per byte; tanti link quanti senza
adapter.

| Caso (per font e versione) | Glifi | Link |
|---|---|---|
| `-dcrop`, smoke / 09-system | 304 / 98 | 284 / 80 |
| `-dpreview`, smoke / 09-system | 178 / 98 | 171 / 80 |
| `lilypond-book -f html --process='lilypond --svg …'` | 37 | 0, come senza adapter |

**Limite di `lilypond-book`:** i frammenti SVG sono corretti, ma l'HTML che scrive punta a file PNG che
con `--svg` non vengono prodotti, con e senza adapter. Un documento HTML con i SVG va composto da sé.
Gli altri formati di `lilypond-book` (LaTeX, Texinfo, DocBook) non sono stati provati.

## Clic e `textedit://`

- **Provato:** ogni glifo con link sta dentro il link del proprio grob, lo stesso di `svg-text keep`;
  i motori lo trovano tutti, in Chrome e Firefox su Mac il clic vero ci arriva. Con il dito e con i
  tocchi non sempre ([sopra](#tocco-sui-dispositivi-provato)). I 4444 URL `textedit://` dei file
  dell'adapter indicano un file, una riga e un carattere che esistono (quelli delle note di abbellimento
  puntano, come fa LilyPond, al suo `grace-init.ly`).
- **Non verificato:** `textedit://` aperto da un editor. L'utente ha chiesto di non toccare il sistema:
  nessun gestore del protocollo è stato registrato né provato.

## Tempi, memoria, dimensioni (provato)

Strumenti di SVG.01 (`bench.py`, `preflight_cost.py`, `browser_cost.mjs`) e `adapter_check.py bench`,
eseguiti uno dopo l'altro senza altro in corso, a macchina alimentata. La misura è rumorosa.

### Compilazione `--svg`, Bravura

Secondi, mediana (minimo–massimo) di 5 compilazioni, 3 per 256 battute.

| Versione | Spartito | `text` | `path` | adapter | adapter − `path` |
|---|---|---|---|---|---|
| 2.26.0 | 16 battute, 1 pagina | 0,84 | 0,89 (0,88–0,89) | 1,01 (1,00–1,03) | +0,12 |
| 2.26.0 | 64 battute, 3 pagine | 1,30 | 1,47 (1,45–1,52) | 1,61 (1,54–1,63) | +0,14 |
| 2.26.0 | ripetuto, 2 pagine | 1,46 | 1,57 (1,56–1,76) | 1,69 (1,63–1,76) | +0,12 |
| 2.27.6 | 16 battute, 1 pagina | 0,90 | 1,03 (1,02–1,06) | 1,11 (1,10–1,17) | +0,08 |
| 2.27.6 | 64 battute, 3 pagine | 1,50 | 1,82 (1,82–1,85) | 1,92 (1,91–1,93) | +0,10 |
| 2.27.6 | ripetuto, 2 pagine | 1,70 | 1,93 (1,86–1,97) | 2,05 (1,98–2,09) | +0,12 |
| 2.27.6 | 256 battute, 9 pagine | 4,10 | 5,47 (5,35–5,63) | 5,49 (5,42–6,01) | +0,02 |
| 2.27.6 | ripetuto, seconda corsa | 1,72 | 1,89 (1,87–1,93) | 1,98 (1,95–2,10) | +0,09 |

- L'adapter resta più lento del prototipo, di 0,02–0,14 s (in SVG.02: 0,05–0,17 s). La deroga di
  SVG.02 vale per quel criterio soltanto e non è estesa: SVG.03 chiede di rimisurare.
- Il controllo dei contorni da solo (mediana di 7): Bravura 0,06 s, Leland 0,01 s, Petaluma 0,04 s.

### M7 (backend predefinito, soglia 25 %)

| Versione | Caso | Prima | Seconda |
|---|---|---|---|
| 2.26.0 | solo incluso | −1,2 % | −0,8 % |
| 2.26.0 | caricato, non attivo | +14,3 % | +14,5 % |
| 2.26.0 | attivo | +20,9 % | +22,4 % |
| 2.27.6 | solo incluso | −0,4 % | +0,3 % |
| 2.27.6 | caricato, non attivo | +15,0 % | +15,9 % |
| 2.27.6 | attivo | +22,6 % | +23,0 % |

Entro la soglia; `adapter/` non è stato toccato.

### Memoria

Picco residente in MB, adapter contro `path`, `bench.py`:

| Versione | 16 battute | 64 battute | 256 battute |
|---|---|---|---|
| 2.26.0 | 155 contro 121 (+35) | 184 contro 184 | — |
| 2.27.6 | 157 contro 140 (+17) | 184 contro 185 | 328 contro 330 |

**Causa** (`experiments/svg.03/memory.py`, spartito di 16 battute, mediana di 7), aggiungendo un passo
alla volta con Bravura:

| Passo | 2.26.0 | 2.27.6 |
|---|---|---|
| `svg-text keep`: il file di contorni non è letto | 122 | 130 |
| in più, lettura e validazione del file con il lettore ristretto | 150 | 159 |
| in più, controllo di tutte le stringhe | 151 | 158 |
| adapter completo senza il controllo | 155 | 157 |
| adapter completo | 155 | 158 |
| prototipo `path` | 121 | 140 |

- **Provato:** il picco in più viene dalla **lettura del file** (circa +28 MB per 1,65 MB di file), non
  dal controllo delle stringhe, che non aggiunge nulla di misurabile. Con Leland (0,28 MB) la lettura
  non si vede.
- In 2.27.6 anche disegnare i contorni costa memoria, al prototipo come all'adapter.
- **Valutazione:** sugli spartiti lunghi la differenza sparisce perché il picco è deciso dal resto
  della compilazione. Il prototipo legge un file proprio con i soli codepoint del mapping.
- Nessuna correzione: non è un difetto di comportamento e una modifica al lettore è fuori da SVG.03.

### Dimensioni e apertura

Nove pagine, 2.27.6, Bravura (`plain` è Emmentaler senza adapter, 11 pagine). Apertura in millisecondi
fino al secondo fotogramma dopo il caricamento, mediana di 7, browser senza finestra, sul Mac.

| Variante | Byte | gzip | Chrome | Firefox |
|---|---|---|---|---|
| Emmentaler | 3 862 609 | 253 kB | 97 | 95 |
| `svg-text keep` | 2 665 642 | 151 kB | 137 | 135 |
| prototipo `path` | 7 561 468 | 629 kB | 127 | 118 |
| **adapter** | 7 561 217 | 627 kB | 134 | 111 |
| prototipo `use` (D) | 2 681 337 | 191 kB | 132 | 112 |
| Cairo | 3 364 526 | 495 kB | 136 | 121 |

Una pagina (16 battute): 484 kB, 40 kB gzip, contro 166 kB e 10 kB con `keep`. Le differenze di
apertura fra adapter e `use` stanno nella dispersione delle misure. Safari e iPad: non misurati.

Stesse nove pagine sul **tablet Android** (`android_open.mjs`, mediana di 5, pagine via cavo):

| Variante | Apertura | dopo l'arrivo del file |
|---|---|---|
| Emmentaler (11 pagine) | 8,7 s | 8,4 s |
| **adapter** | **10,0 s** (9,8–10,1) | 9,3 s |
| Cairo | 12,9 s | 12,7 s |
| prototipo `use` (D) | **15,7 s** (15,1–15,7) | 15,5 s |
| `svg-text keep`, font assente | 110 s | 110 s |

L'ultima riga è il testo senza il font, con un riquadro per glifo: non dice nulla del testo con il font.

## Strategia D: non si implementa

**Decisione dell'utente (2026-12-23):** si mantiene la strategia C (contorni `path` scritti dall'adapter,
[ADR-0016](../adr/ADR-0016-svg.md)); D non si implementa. Segue la raccomandazione, con le misure.

| Provato | |
|---|---|
| dimensioni | `use` toglie il 65 % dei byte e il 70 % del gzip su nove pagine |
| geometria di `use` sul corpus SVG, rimisurata | entro 0,001 (massimo 0,00087) |
| apertura in Chrome e Firefox sul Mac | nessun guadagno visibile |
| apertura sul tablet Android | **più lento**: 15,7 s contro 10,0 s (+57 %) |
| costo della riscrittura | circa 15 ms per nove pagine |

**Valutazione:**

- il guadagno è solo nel peso, e sul dispositivo debole si paga in tempo di apertura;
- per recuperare 5,7 s con i 436 kB compressi risparmiati servirebbe una rete sotto circa 0,6 Mbit/s
  (conto, non misura);
- D è un passaggio dopo LilyPond, che legge il testo scritto da LilyPond: un pezzo in più da mantenere,
  legato al formato del backend (dichiarato *legacy*).

**Che cosa giustificherebbe una nuova decisione** (nessun impegno): se chi pubblica SVG ha un limite di peso o una rete molto lenta, o se su altri
dispositivi le misure dicono il contrario. È misurato **un solo tablet, vecchio**. La raccomandazione non
introduce soglie. Sostituisce il «rinviare» scritto prima delle prove sul tablet.

## WebAssembly

**Non verificato:** `emcc` non è installato e la build di LilyPond da sorgente resta bloccata (mancano
`make >= 4.2` e FontForge). Resta la sola analisi dei sorgenti di SVG.01, che è una valutazione.

## Non regressione (provato)

Adapter e core non sono cambiati: la lista del brief non era obbligatoria, ed è stata eseguita
ugualmente. I 13 comandi escono con 0: 564 test, 60 combinazioni di uscita, 54 confronti di invarianza
(0 diversi) e 12 controlli negativi, baseline con e senza adapter a 0 problemi.

## Criteri

Il testo dei criteri è quello del [brief](../operativi/svg/svg.03.md#3-criteri-di-accettazione), non
modificato.

| Criterio | Esito | Che cosa manca |
|---|---|---|
| Chromium, Firefox e Safari veri su almeno due sistemi; file, inline, `<img>`, più SVG, CSP; 0 richieste | **non soddisfatto per intero**, parte mancante [derogata](#deroga) | Firefox su un secondo sistema; clic veri in Safari su Mac |
| Telefono o tablet iOS e uno Android: resa e tocco | **soddisfatto**, con i limiti del tocco | — |
| Font assente dal sistema, verificato | **soddisfatto** (Android e iPad) | — |
| Clic al proprio grob; `textedit://` da un editor vero | **non soddisfatto per intero**, parte mancante [derogata](#deroga) | l'editor |
| Geometria su corpus essenziale e SVG; PDF a parità di testo | **soddisfatto** | — |
| `-dcrop`, `-dpreview`, `lilypond-book` | **soddisfatto**, con il limite dell'HTML di `lilypond-book` | — |
| Tempi, memoria, dimensioni; decisione su D | **soddisfatto** (D non si implementa) | — |
| WebAssembly provato o dichiarato non verificato | **soddisfatto** (dichiarato non verificato) | — |

## Deroga

Approvata dall'utente il 2026-12-23: «Approvo SVG.03 con deroga esplicita per le verifiche mancanti».

| Verifica mancante | Criterio | Che cosa resta vero |
|---|---|---|
| Firefox su un secondo sistema operativo | 1 | Firefox è provato solo su macOS |
| clic effettivi in Safari macOS | 1 | lì è provato il test di collisione del motore, non il puntatore |
| `textedit://` con un editor reale | 4 | provati gli URL e i link al grob, non l'apertura |

La deroga vale per queste tre verifiche e per SVG.03 soltanto. I criteri restano scritti com'erano; non
nascono soglie nuove; M7 (≤ 25 %) e la tolleranza di 0,001 spazi restano in vigore. Non copre la deroga
sui tempi di [SVG.02](svg.02-implementazione.md#deroga-sui-tempi), che resta a sé.

**Come è letta la parte non derogata del criterio 4.** «Ogni glifo raggiunge il proprio grob» è
verificato per ogni glifo **a cui LilyPond mette un link**: il motore lo trova, e con il clic del mouse in
Chrome e Firefox arriva al link giusto. Chiavi, indicazioni di tempo e alterazioni delle note non hanno
link, con o senza adapter. Con il tocco non tutti i glifi con link si raggiungono
([sopra](#tocco-sui-dispositivi-provato)). Chi legge il criterio in modo più stretto lo trova qui.

## Limiti che restano

La deroga non li chiude; nessuno è stato corretto.

| Limite | Dove è documentato |
|---|---|
| tocco: simboli piccoli mancati; su Android una dinamica può aprire la sillaba accanto | [tocco](#tocco-sui-dispositivi-provato) |
| le alterazioni delle note, le chiavi e i tempi non hanno link (LilyPond) | [browser](#browser-provato) |
| memoria: circa +28 MB sugli spartiti brevi con Bravura, per la lettura dei contorni | [memoria](#memoria) |
| **WebAssembly non validato** | [WebAssembly](#webassembly) |
| compilazione più lenta del prototipo `path` di 0,02–0,14 s | [compilazione](#compilazione---svg-bravura) |
| `<img>` in Firefox al 2,9 % nel confronto di schermate, oltre l'1 % | [resa](#resa) |
| CSP senza stili: link blu in Firefox, anche senza adapter | [resa](#resa) |
| HTML di `lilypond-book --svg` senza immagini, anche senza adapter; altri formati non provati | [lilypond-book](#-dcrop--dpreview-lilypond-book-provato) |
| immagini di PDF e SVG diverse fino a 0,10 mm, causa nei backend non cercata | [PDF](#confronto-con-il-pdf-a-parità-di-testo-provato) |
| non provati: Windows, Linux, iPhone; `file://` sui dispositivi; SVG da solo su iPad | [matrice](#matrice-piattaforma--prova) |
| un solo tablet Android, vecchio; sull'iPad il tocco è un campione a mano | [dispositivi](#ambiente) |
| la CI non esegue le prove di `experiments/svg.03` | — |

## Come chiudere ciò che è derogato

1. Firefox su Windows, Linux o Android (`browsers.py` o il kit).
2. In Safari sul Mac, aprire `svg03-kit.html` e cliccare alcuni simboli: la barra in basso dice il link.
3. Con un editor che gestisce `textedit://`, aprire un SVG e cliccare.
