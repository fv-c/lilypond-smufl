# Task SVG.03 — Validazione del SVG con i contorni

**Prompt autonomo da inviare all'agente.** Esegui esclusivamente questo task. Non serve altro contesto
oltre a questo repository.

- **Stato:** **eseguito** il 2026-12-23, [PASS WITH WAIVER](../../contract/svg.03-validazione.md#deroga). Il
  testo sotto, criteri compresi, è quello del piano e non è stato modificato.
- **Autorizzati, quando avviato:** test, strumenti di prova e documenti su un branch nuovo, con commit
  locali; correzioni di difetti che la validazione trova, ciascuna con il suo test.
- **Non autorizzati:** push, merge, PR, GATE-SVG, fase 07, strategia D (si **decide**, non si
  implementa), modifiche di soglie.

## 1. Contesto in due minuti

Il progetto stampa con font SMuFL (Bravura, Leland, Petaluma) in LilyPond 2.26.0 e 2.27.6 **non
modificati**, con un adapter Scheme (`adapter/ly/smufl/`) e un core Python (`src/smufl_core/`, sola
libreria standard).

SVG.02 ha fatto funzionare `lilypond --svg`: se accanto al profilo del font (`x.smufl.scm`) c'è il file
di contorni (`x.outlines.scm`, scritto da `python3 -m smufl_core outlines`), ogni glifo musicale è un
`<path>`. Senza, o se il file non è valido, il font è rifiutato e la partitura resta in Emmentaler. Il
testo ordinario (titoli, liriche) resta `<text>`.

SVG.02 è **PASS WITH WAIVER**: l'adapter è più lento del prototipo di 0,05–0,17 s perché valida tutti i
contorni prima di disegnare. Non è un difetto da correggere in SVG.03.

SVG.03 non aggiunge funzioni: **prova** il risultato dove non è stato provato.

### Da leggere, in quest'ordine

1. [AGENT_CONTRACT](../../AGENT_CONTRACT.md): il mandato permanente, vale per intero.
2. [svg.02-implementazione](../../contract/svg.02-implementazione.md): comportamento, formato, misure,
   deroga, questioni aperte.
3. [ADR-0016](../../adr/ADR-0016-svg.md), poi [05.03-output](../../contract/05.03-output.md).
4. [svg.01-audit](../../contract/svg.01-audit.md): come sono state fatte le prove nei browser (§4), i
   costi (§5), la sicurezza (§6).
5. [experiments/svg.01](../../../../experiments/svg.01/README.md): strumenti e comandi.
6. In fondo a [phase-log](../../phase-log.md): le voci SVG.01 e SVG.02 (la più recente prevale).

## 2. Prerequisiti

```bash
git status
git log --oneline -5
PYTHONPATH=src python3 -m unittest discover -s tests    # circa 7 minuti con i binari, 564 test o più
```

- **Base del branch.** `main`, dove SVG.02 è integrato. Nome suggerito: `task/svg.03-validation`.
- **Binari:** in `.cache/lilypond/`, fissati in `baseline/pins.json` (solo pacchetti macOS; le misure
  finora usano x86_64). Se mancano, `python3 tools/baseline.py fetch` li scarica: chiedi prima.
- **Font:** `.cache/fonts/otf/`, non versionati e non scaricati dal progetto. Repository e commit in
  `data/fonts/manifest.json`.

| File | SHA-256 |
|---|---|
| `Bravura.otf` 1.482 | `cdf0f893ee1fdb64b7f6713d71ee0dcfc349c0ac01429a8e451b01a9e79f5f3b` |
| `Leland.otf` 0.80 | `293788a40584b1908e3a0f219833f6a13e9a1aaf671e08fd26ad18fad2631b35` |
| `Petaluma.otf` 1.065 | `33e43610a2a753985b19a9e7bd83dd93aa789f749db7dbed84d3b7f75348d993` |

- **Python** ≥ 3.10. Solo per gli esperimenti: `fontTools`, Pillow, numpy, Node ≥ 22, `swiftc`. Il
  progetto non ne dipende.

### Chiedi all'utente all'inizio

Alcune prove non si possono fare da soli. Chiedi **una volta, in blocco**, che cosa è disponibile:

- Firefox e Safari installati, e il permesso di usarli (installare o scaricare richiede il suo sì);
- un secondo sistema (Linux o Windows) e chi vi apre le pagine;
- un telefono o tablet iOS e uno Android;
- un editor configurato per `textedit://` (configurarlo cambia impostazioni del sistema);
- un computer o profilo senza Bravura, Leland e Petaluma installati;
- `emcc` per WebAssembly.

Ciò che manca si registra come **non verificato**, con il motivo. Non simulare un dispositivo, un
browser o un font assente e chiamarlo provato. Se prepari pagine che l'utente deve aprire, scrivi anche
che cosa deve guardare e che cosa deve riportarti.

## 3. Criteri di accettazione

- [ ] Chromium, **Firefox** e **Safari** veri, su almeno due sistemi; file, inline, `<img>`, più SVG
  per pagina, CSP; 0 richieste di rete.
- [ ] Un telefono o tablet iOS e uno Android: resa e tocco sui link.
- [ ] Font assente dal sistema, verificato, non simulato con un nome diverso.
- [ ] Clic: ogni glifo raggiunge il proprio grob; `textedit://` aperto da un editor vero.
- [ ] Geometria sul corpus essenziale e su quello SVG; confronto con PDF a parità di testo.
- [ ] `-dcrop`, `-dpreview`, `lilypond-book` con SVG.
- [ ] Tempi, memoria e dimensioni rimisurati con lo strumento di SVG.01; decisione su D.
- [ ] WebAssembly: provato, oppure dichiarato non verificato con il motivo.

Stato finale: PASS solo se tutti sono soddisfatti; altrimenti PARTIAL o BLOCKED, criterio per criterio.
Una deroga la può concedere solo l'utente.

## 4. Come procedere

`OUT` è una cartella fuori dal repository. I file di contorni si generano lì e non si versionano.

### 4.1 File da provare

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 experiments/svg.01/proto.py build --out $OUT
python3 experiments/svg.01/inspect_svg.py geometry $OUT --json $OUT/geometry.json
python3 experiments/svg.01/inspect_svg.py structure $OUT --json $OUT/structure.json
```

La variante `adapter` è l'adapter di produzione; `text` è lo stesso con `svg-text keep`, il riferimento.
In SVG.02: 2684 glifi, 0 mancanti, 0 oltre 0,001 spazi.

- **Corpus essenziale** (`corpus/essential/*.ly`): `proto.py build --source FILE`. **Non provato** con
  quei file: se `inspect_svg.py` non li regge, estendilo e dillo.
- **Confronto con PDF:** il SVG usa per il testo ordinario font diversi dal PDF, quindi larghezze e a capo
  differiscono (audit §4). Confronta a parità di testo, o senza testo, e dichiara quale.

### 4.2 Browser

`browser_pages.py`, `checks.js`, `chrome.mjs`, `webkit.swift`, `browser_report.py`; comandi nel README
degli esperimenti. Attenzione:

- `browser_pages.py` non ha `adapter` nel suo `VARIANTS`: **aggiungila**. In SVG.02 i suoi file erano
  uguali byte per byte a quelli di `path`, provati in SVG.01 solo in Chrome senza finestra e in WKWebView
  (non l'applicazione Safari).
- `chrome.mjs` e `webkit.swift` presumono macOS e non pilotano Firefox né Safari.
- Il nome del font cambiato in `text` **non** vale per il criterio sul font assente. Verifica prima con
  l'elenco dei font del sistema; non disinstallare font dell'utente.
- Con una CSP che vieta gli stili, LilyPond perde gli attributi `style` dei link: difetto noto, non
  dell'adapter.
- Per aprire le pagine da un altro dispositivo non avviare un server esposto alla rete senza permesso.

### 4.3 `-dcrop`, `-dpreview`, `lilypond-book`

Mai provati con il SVG e l'adapter. `lilypond-book` è nella cartella `bin` dei binari. Per caricare il
font dall'esterno si usa `-dinclude-settings=FILE` con `\include` di `smufl.ily`, `\smuflLoad` e
`\layout { \context { \Score \smuflOn } }` (vedi `settings` in `tools/adapter_check.py`). Controlla per
ogni uscita: nessun codepoint privato, glifi presenti, link dove LilyPond li mette senza adapter.

### 4.4 Misure e questioni aperte

```bash
python3 experiments/svg.01/bench.py --out $OUT/bench --repeat 5 --json $OUT/bench.json
python3 experiments/svg.01/bench.py --out $OUT/long --version 2.27.6 --bars 256 --repeat 3 --json $OUT/long.json
python3 experiments/svg.01/preflight_cost.py --repeat 7 --json $OUT/preflight.json
python3 tools/adapter_check.py bench --repeat 5        # M7, soglia 25 %
```

Da soli, a macchina scarica e alimentata; la misura è rumorosa, riporta i minimi e i massimi.

| Questione ereditata | Da SVG.02 | Che cosa deve dare SVG.03 |
|---|---|---|
| memoria | 16 battute: +35 MB (2.26.0), +18 MB (2.27.6) sul prototipo; uguale sugli spartiti lunghi | rimisura; la causa, se la si trova |
| dimensioni | 9 pagine: 7,54 MB, 626 kB gzip; `text` 2,64 MB, 149 kB | rimisura, anche l'apertura nei browser |
| strategia D | prototipo `use`: 2,65 MB, 191 kB | raccomandazione motivata (fare, rinviare, no), senza implementare |
| tempi | più lenti del prototipo, derogato | rimisura; la deroga non si estende da sé a soglie nuove |

### 4.5 Verifiche di non regressione

Se hai cambiato codice, tutti con exit 0:

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests
python3 tools/adapter_check.py check
python3 tools/output_check.py check
python3 tools/invariance_check.py
python3 tools/anchor_check.py
python3 tools/collision_check.py
python3 tools/registration_check.py
python3 tools/baseline.py verify
python3 tools/baseline.py verify --with-adapter
python3 tools/profile_corpus.py check --lilypond
python3 tools/profile_cases.py check
python3 -m smufl_core verify
python3 -m smufl_core mapping --check
```

`invariance_check.py` confronta con `main` prima di SVG.02: una correzione che cambia di proposito
un'altra uscita va dichiarata e motivata. Se hai toccato `adapter/`, rimisura M7 due volte.

## 5. Trappole note

- Bravura, Leland e Petaluma possono essere installati: un `<text>` rimasto sembrerebbe giusto a video.
  Cerca i codepoint privati (U+E000–F8FF) nel file.
- Con i contorni lo stencil non ha più `glyph-string`: le sonde dei `tools/*_check.py` e `truth.ily` non
  vedono quei glifi. Il layout si misura con `svg-text keep`.
- `adapter_check.compile_` passa sempre `-dno-point-and-click`; per i link aggiungi `-dpoint-and-click`
  negli argomenti.
- LilyPond non filtra URL, nomi di font e `output-attributes` nel SVG (audit §6): preesistente, non si
  corregge qui. Non pubblicare SVG di terzi senza ripulirli.
- `font-otf` e le altre varianti che incorporano il font producono copie del font: restano in `OUT`.
- LilyPond chiama *legacy* il backend `svg` dalle note di 2.27.6.

## 6. Documenti e consegna

- `contract/svg.03-validazione.md`: matrice piattaforma × prova con esito o «non verificato», misure,
  decisione su D.
- `contract/05.03-output.md`: piattaforme dichiarate **solo se provate**, quando preferire Cairo.
- `ROADMAP.md` e `phase-log.md` secondo il protocollo di AGENT_CONTRACT.

Consegna: stato, branch e commit, comandi ed exit code, tabella dei criteri, ciò che non è stato provato,
decisioni che restano all'utente. Poi **fermati**: GATE-SVG
([criteri](../../contract/svg.01-architecture.md#criteri-di-gate-svg)), push e merge richiedono
un'autorizzazione esplicita.
