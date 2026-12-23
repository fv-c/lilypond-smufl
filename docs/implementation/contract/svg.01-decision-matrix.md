# SVG.01 — Matrice decisionale

Strategia C approvata il 2026-12-23 ([ADR-0016](../adr/ADR-0016-svg.md)).

Prove e misure: [svg.01-audit](svg.01-audit.md). Raccomandazione: [svg.01-architecture](svg.01-architecture.md).

Ogni casella dice **quanto è provata** l'affermazione, poi l'affermazione. Nessun punteggio.

| Sigla | Significato |
|---|---|
| **V** — VERIFIED | misurato qui, sulle piattaforme dell'audit |
| **P** — PARTIALLY VERIFIED | misurato in parte: manca una piattaforma o un caso |
| **T** — THEORETICAL | dedotto dai sorgenti o dalle specifiche |
| **U** — UNSUPPORTED | provato o letto: non funziona |
| **B** — BLOCKED | non provabile qui |

**A** font esterno (`svg-text keep`) · **B** font incorporato · **C** contorni con stencil `path`
(file del core) · **D** `<defs>`/`<use>` dopo LilyPond · **E** backend Cairo · **F** backend nativo:
patch Scheme provata, C++ solo analizzato.

| Criterio | A | B | C | D | E | F |
|---|---|---|---|---|---|---|
| Correttezza geometrica | **V** esatta solo con il font giusto | **P** nessun glifo sbagliato a video; non misurata sul file | **V** ≤ 0,00045 spazi | **V** ≤ 0,00087 | **U** oltre 0,001: fino a 0,0029; pagina 2.26.0 sbagliata | **V** ≤ 0,0001, corregge anche Emmentaler (Scheme); **B** C++ |
| Portabilità | **U** riquadri vuoti senza font | **P** non dove la CSP vieta `data:` | **P** due motori | **P** due motori | **P** solo un file per pagina HTML | **P** due motori |
| SVG autosufficiente (musica) | **U** | **V** | **V** | **V** | **V** anche il testo | **V** |
| Point-and-click | **P** clic su riquadri del carattere | **P** in Chrome 19 glifi su 132 al grob sbagliato | **V** 132 su 132 | **V** 132 su 132 | **U** nessun link | **V** 132 su 132 |
| Interattività (`id`, colore, attributi) | **V** | **V** | **V** | **V** per istanza | **U** | **V** per istanza |
| Browser: Chromium, WebKit | **V** non portabile | **V** | **V** | **V** | **V** con il limite detto | **V** |
| Firefox, telefoni | **T** | **T** | **T** | **T** | **T** | **T** |
| WebAssembly | **T** font del visitatore | **T** strumento in più | **T** solo un file di dati | **T** un passaggio in più | **T** cairo è già obbligatorio | **T** nessuna libreria in più |
| Prestazioni | **V** riferimento | **V** come A, più meno di 0,2 s | **V** come A in 2.26.0; in 2.27.6 dal +7 al +42 % | **V** come A, più meno di 0,1 s | **V** la più rapida | **V** lenta in 2.26.0 (oltre 15 s a pagina), normale in 2.27.6 |
| Dimensioni (9 pagine, gzip) | **V** 151 kB | **V** 236 kB; font intero: circa 0,6 MB per pagina | **V** 626 kB, la più grande | **V** 191 kB | **V** 496 kB | **V** 193 kB |
| Sicurezza | **V** difetti di LilyPond | **T** il lettore di font del browser | **V** aggiunge solo numeri | **V** aggiunge solo numeri | **V** niente dal testo ostile | **P** nomi dei glifi da validare |
| Licenze | **V** nessun font nel file | **P** sottoinsieme = versione modificata | **P** documento; il file di contorni non si distribuisce | **P** come C | **P** documento | **P** come C |
| Complessità | **V** esiste | **P** sottoinsiemi: `fontTools` o codice nuovo | **P** media | **P** media, uno strumento in più | **V** esiste | **P** Scheme bassa; **B** C++ alta |
| Manutenibilità | **V** | **T** legata al testo scritto da LilyPond | **T** solo primitive pubbliche | **T** legge il SVG di LilyPond: fragile | **V** | **T** una patch per versione finché non è accettata |
| Compatibilità upstream | **V** | **V** non lo tocca | **V** non lo tocca | **V** non lo tocca | **V** | **T** backend dichiarato *legacy* |
| Dipendenze | **V** nessuna | **U** oggi `fontTools` | **V** nessuna | **V** nessuna | **V** nessuna | **P** copia modificata di LilyPond |
| Regressioni possibili | **V** nessuna | **T** nessuna nell'adapter | **V** resto del file identico; altri backend non toccati | **V** resto del file identico | **V** nessuna | **T** ogni SVG di LilyPond |

## Varianti di C

| | File del core (`path`) | Cairo durante la compilazione (`path-cairo`) | File SVG del font (`svgfont`) |
|---|---|---|---|
| Geometria | **V** 0 oltre la tolleranza | **V** 0 oltre la tolleranza | **U** 282 su 2684 oltre |
| File in più | uno | nessuno | uno, 2,1 MB per Bravura |
| Rischio | il file va validato | formato di cairo non documentato; file temporanei | nomi dei glifi; lentissimo in 2.26.0 |
| Memoria | **V** come A | **V** da 70 a 140 MB in più | **V** come A |

## Esito

| | |
|---|---|
| **Raccomandata** | **C**, file del core |
| Alternativa praticabile | **E**, già disponibile, per SVG da guardare e basta |
| Seconda alternativa | **C** con Cairo, se un file in più non è accettabile |
| Rinviata | **D**, utile solo per la dimensione |
| Candidata upstream | **F** Scheme; il C++ attende la build (fase 09) |
| Scartate | **A** (non portabile), **B** (CSP, licenze, clic sbagliati in Chrome), `svgfont` |

### Conflitto fra requisiti

Uno solo, deciso con l'approvazione: **file più piccolo** contro **nessuno strumento in più**. C da sola
scrive file più grandi; con D si riducono, ma serve un passaggio dopo LilyPond. La decisione è C
adesso e D soltanto se le dimensioni risultano un problema reale in SVG.03.
