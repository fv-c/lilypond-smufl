# SVG.03 — Validazione del SVG con i contorni

Stato: eseguito il 2026-12-23 sul branch `task/svg.03-validation`. Esito **PARTIAL**: quattro criteri
richiedono piattaforme o strumenti non disponibili ([tabella](#criteri)). Nessuna soglia e nessun
criterio modificati, nessuna deroga chiesta, adapter e core non toccati, strategia D non implementata.
Brief: [svg.03](../operativi/svg/svg.03.md). Strumenti: [experiments/svg.03](../../../experiments/svg.03/README.md).

Ogni affermazione è di uno di tre tipi: **provato** (eseguito qui, con l'uscita osservata),
**non verificato** (non eseguito, con il motivo), **valutazione** (ragionamento, non prova).

## Ambiente

MacBook Pro (M3 Max, alimentato), macOS 14.8.9. LilyPond 2.26.0 e 2.27.6 fissati, x86_64 sotto
Rosetta 2. Bravura 1.482, Leland 0.80, Petaluma 1.065 con gli SHA-256 del brief, **installati anche
nel sistema** (`/Library/Fonts`). Chrome 159.0.8154.113 senza finestra, Firefox 162.0.2 (scaricato da
mozilla.org in una cartella temporanea, profilo nuovo, con finestra), applicazione Safari 26.6.1,
Python 3.13.0, Node 25.8.1.

## Matrice piattaforma × prova

| Prova | macOS Chrome | macOS Firefox | macOS Safari | iPad | Android | Windows / Linux |
|---|---|---|---|---|---|---|
| file (`file://`), inline, `<img>` | sì | sì | sì | non verificato | non verificato | non verificato |
| SVG da solo | sì | sì | sì, solo a vista | non verificato | non verificato | non verificato |
| due SVG in pagina, primo nascosto | sì | sì | sì | non verificato | non verificato | non verificato |
| CSP (due politiche) | sì | sì, con link blu (sotto) | sì | non verificato | non verificato | non verificato |
| 0 richieste di rete | sì | sì | sì, con un metodo più debole | non verificato | non verificato | non verificato |
| il motore trova ogni glifo con link | sì | sì | sì | non verificato | non verificato | non verificato |
| clic vero del puntatore | sì | sì | **non verificato** | tocco non verificato | tocco non verificato | non verificato |
| font assente dal sistema | non verificato | non verificato | non verificato | non verificato | non verificato | non verificato |

Dispositivi: al momento delle prove iPad e Android erano impegnati (l'utente chiede di essere
interpellato prima di usarli) e il computer Windows non era disponibile. Il
[kit](../../../experiments/svg.03/kit.py) è pronto. **Nessun dispositivo è stato simulato**: la prova
di funzionamento del kit in Chrome a dimensione di telefono non conta come prova su dispositivo.

## Browser (provato)

`experiments/svg.03/browsers.py`: corpus SVG ed essenziale, tre font, due versioni; 111 pagine, di cui
tre di controllo. Ogni pagina chiede al motore, glifo per glifo, se nel punto del glifo c'è quel glifo
(`elementFromPoint`); sulle pagine inline Chrome e Firefox lo cliccano poi con il puntatore del
protocollo di automazione.

| | Chrome | Firefox | Safari |
|---|---|---|---|
| pagine percorse | 111 | 111 | 105 (senza i sei SVG da soli) |
| istanze di glifo controllate | 12 526 | 12 526 | 12 526 |
| di cui con link, raggiunte | 8824 su 8824 | 8824 su 8824 | 8824 su 8824 |
| clic veri, link giusto | 4372 su 4372 | 4372 su 4372 | non eseguiti |
| clic sul link sbagliato | 0 | 0 | — |
| richieste di rete delle pagine | 0 | 0 | 0 risorse |

- I glifi senza link (chiavi, armature, indicazioni di tempo e simili) non ne hanno nemmeno con
  `svg-text keep`: tolti i glifi, i due file sono uguali byte per byte.
- La pagina di controllo, che chiede un'immagine a `127.0.0.1`, è rilevata: la prova «0 richieste»
  può vedere una richiesta. In Safari non c'è un monitor di rete: si usano la Resource Timing API della
  pagina e il registro del raccoglitore locale, che ha visto solo la richiesta del controllo.
- Safari non si lascia pilotare senza cambiare le sue impostazioni: le pagine si passano da sole i
  risultati. Lì il test di collisione è del motore, ma **nessun clic vero è stato fatto**.
- Firefox arrotonda al pixel intero la posizione del puntatore automatico: i clic si fanno su pixel
  interi dell'inchiostro. Con le coordinate frazionarie 679 clic cadevano nel vuoto accanto ai
  tratti sottili, nessuno su un altro link.

### Resa

Confronto delle schermate con la pagina inline dello stesso motore (`moved` di SVG.01, limite 1 %).

| Pagina | Chrome | Firefox |
|---|---|---|
| due SVG impilati; primo nascosto; CSP che ammette gli stili | 0 % | 0 % |
| SVG da solo | 0,75 % | 0 % |
| `<img>` | 0,75 % | **2,9 %** |
| CSP che vieta gli stili | 0,31 % | 0,30 % |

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
  in Chrome e Firefox il clic vero ci arriva. I 4444 URL `textedit://` dei file dell'adapter indicano
  un file, una riga e un carattere che esistono (quelli delle note di abbellimento puntano, come fa
  LilyPond, al suo `grace-init.ly`).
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
apertura fra adapter e `use` stanno nella dispersione delle misure. Safari e dispositivi mobili: non
misurati.

## Strategia D: raccomandazione **rinviare**

Non implementata. La decisione resta all'utente.

| Provato | |
|---|---|
| dimensioni | `use` toglie il 65 % dei byte e il 70 % del gzip su nove pagine |
| geometria di `use` sul corpus SVG, rimisurata | entro 0,001 (massimo 0,00087) |
| apertura in Chrome e Firefox sul Mac | nessun guadagno visibile |
| costo della riscrittura | circa 15 ms per nove pagine |

**Valutazione:**

- il guadagno è solo nel peso del file. 627 kB compressi per nove pagine non impediscono l'uso su un
  computer;
- D è un passaggio dopo LilyPond, che legge il testo scritto da LilyPond: un pezzo in più da mantenere,
  legato al formato del backend (dichiarato *legacy*);
- «no» sarebbe prematuro: non è misurato che cosa fanno 7,5 MB su un tablet o un telefono.

**Quando riaprirla:** se sul dispositivo le pagine risultano lente, o se chi pubblica SVG in rete ha un
problema concreto di peso. Questa raccomandazione non introduce soglie.

## WebAssembly

**Non verificato:** `emcc` non è installato e la build di LilyPond da sorgente resta bloccata (mancano
`make >= 4.2` e FontForge). Resta la sola analisi dei sorgenti di SVG.01, che è una valutazione.

## Non regressione (provato)

Adapter e core non sono cambiati: la lista del brief non era obbligatoria, ed è stata eseguita
ugualmente. I 13 comandi escono con 0: 564 test, 60 combinazioni di uscita, 54 confronti di invarianza
(0 diversi) e 12 controlli negativi, baseline con e senza adapter a 0 problemi.

## Criteri

| Criterio | Esito | Che cosa manca |
|---|---|---|
| Chromium, Firefox e Safari veri su almeno due sistemi; file, inline, `<img>`, più SVG, CSP; 0 richieste | **parziale** | il secondo sistema; in Safari clic vero e monitor di rete |
| Telefono o tablet iOS e uno Android | **non verificato** | iPad e Android impegnati |
| Font assente dal sistema, verificato | **non verificato** | sul Mac i font sono installati; serve un dispositivo senza |
| Clic al proprio grob; `textedit://` da un editor vero | **parziale** | l'editor |
| Geometria su corpus essenziale e SVG; PDF a parità di testo | **soddisfatto** | — |
| `-dcrop`, `-dpreview`, `lilypond-book` | **soddisfatto**, con il limite dell'HTML di `lilypond-book` | — |
| Tempi, memoria, dimensioni; decisione su D | **soddisfatto** (D: rinviare, raccomandazione) | — |
| WebAssembly provato o dichiarato non verificato | **soddisfatto** (dichiarato non verificato) | — |

## Come chiudere ciò che manca

1. Aprire `svg03-kit.html` (`browsers.py build` e poi `kit.py`) su iPad, Android e Windows: dice che
   cosa guardare, e il pulsante in fondo scrive il testo da riportare. Il controllo D, con i glifi come
   testo, mostra se il font Bravura manca davvero.
2. Nello stesso kit, in Safari sul Mac, cliccare alcuni simboli: la barra in basso dice il link.
3. Con un editor che gestisce `textedit://`, aprire un SVG e cliccare.
