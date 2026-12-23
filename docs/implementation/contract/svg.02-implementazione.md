# SVG.02 — Glifi SMuFL come contorni nel backend `svg`

Stato: implementato nel task SVG.02 (2026-12-23) sul branch `task/svg.02-implementation`, **non
integrato**. Decisione: [ADR-0016](../adr/ADR-0016-svg.md). Brief: [svg.02](../operativi/svg/svg.02.md).

## Che cosa fa

`lilypond --svg` su una partitura con un font SMuFL disegna ogni glifo musicale come `path`, se accanto
al profilo del font c'è il suo file di contorni. Non servono comandi né opzioni di LilyPond in più.

```bash
python3 -m smufl_core profile  Bravura.otf --metadata bravura_metadata.json -o bravura.smufl.scm
```

```bash
python3 -m smufl_core outlines Bravura.otf --metadata bravura_metadata.json -o bravura.outlines.scm
```

```bash
lilypond --svg partitura.ly
```

| `--svg` e | Esito |
|---|---|
| file di contorni valido | glifi come contorni; nessun codepoint privato, nessun font richiesto per la musica |
| nessun file, o non valido | come prima (ADR-0012): un avviso e partitura in Emmentaler, o errore con `fallback error` |
| `\smuflSet svg-text keep` | testo, anche se i contorni ci sono |
| un altro backend | il file non viene cercato né letto |

Il testo ordinario (titoli, liriche, numeri dei gruppi) resta `<text>`: è di LilyPond.

## Il file di contorni

Nome: quello del profilo con `.outlines.scm` al posto di `.smufl.scm`, o dell'ultimo `.scm`; se il
profilo non finisce in `.scm`, `.outlines.scm` si aggiunge in coda. Stessa cartella.

```scheme
(smufl-outlines
 (format 1 0)
 (generator "smufl_core …")
 (font (sha256 "…") (size …) (units-per-em 1000))
 (glyphs
  (gClef "M…C…Z")
  (noteheadBlack "M…Z")))
```

- Un contorno per ogni glifo del profilo che ha `bbox`, con lo stesso nome e nello stesso ordine.
- Unità del font, y verso l'alto, coordinate assolute; solo `M`, `L`, `C`, `Z`; al massimo tre
  decimali. Le curve quadratiche dei font TrueType sono alzate a cubiche.
- Schema: `adapter/ly/smufl/outlines-schema-1.scm` (8 MiB, 4000 glifi, 65 536 caratteri a contorno).
- Il file è un dato derivato dal font: si genera dal proprio, non si versiona e non si distribuisce col
  progetto.

`python3 -m smufl_core outlines-check FILE` verifica un file, sintassi dei contorni compresa.

## Come è fatto

| Parte | File | Che cosa fa |
|---|---|---|
| core | `src/smufl_core/outlinefile.py` | contorni da `Metrics.contours`, scrittura, verifica |
| comandi | `src/smufl_core/__main__.py` | `outlines`, `outlines-check` |
| lettura e disegno | `adapter/ly/smufl/outlines.scm` | compilato **solo** con il backend `svg` |
| aggancio | `adapter/ly/smufl/adapter.scm` | `load-font` legge i contorni, `draw-new` li usa |

Il glifo è uno stencil `path` con i riquadri del testo di Pango, avvolto in `ly:stencil-outline` con
quel testo: ingombro e skyline restano quelli di prima, quindi il layout non cambia e le correzioni della
fase 06 restano valide.

Il file si legge con il lettore ristretto del profilo, mai con `read`. Alla lettura si controllano la
struttura, i limiti, che `sha256`, `size` e `units-per-em` siano quelli del profilo e che ogni glifo con
`bbox` ci sia. La stringa di un glifo si traduce al primo disegno.

## Rifiuti

L'avviso comincia come prima (`smufl: the svg backend does not put the glyphs of … in the file`), dice
la causa e il comando per scrivere il file.

| Causa | Codice |
|---|---|
| file assente | `no outline file F` |
| troncato, enorme, carattere non ammesso, struttura sbagliata, glifo doppio | quelli del lettore e dello schema (`unterminated`, `file-too-large`, `bad-character`, `wrong-root`, `duplicate-entry`, …) |
| di un altro font | `other-font at font/sha256`, `/size` o `/units-per-em` |
| manca un glifo | `missing-glyph at glyphs/NOME` |
| stringa di un contorno malformata | `bad-path at glyphs/NOME`, al primo disegno |

Un contorno malformato si scopre a partitura iniziata: da quel glifo in poi si usa Emmentaler, come per
un font che LilyPond non prende dal file giusto. I glifi già disegnati restano SMuFL.

## Verifiche

| Cosa | Dove |
|---|---|
| contorni CFF e TrueType, composito, `hmtx`, quadratiche, determinismo, limiti, comandi | `tests/test_outline_file.py` |
| file ostili, stesso verdetto in Python e in Scheme (2.26.0 e 2.27.6) | idem |
| nessun codepoint privato, geometria entro 0,001, link, `output-attributes`, `keep`, rifiuti, cache, più file, altri backend | `tests/test_svg_outlines.py` |
| formato `svg-outlines` sui tre font | `tools/output_check.py` |
| variante `adapter` accanto ai prototipi | `experiments/svg.01/` |

I test usano font sintetici; quelli con LilyPond girano anche nel job `lilypond` della CI.

## Misure

Macchina dell'audit SVG.01: macOS x86_64, binari fissati, Python 3.13.0.

### File di contorni (core)

| Font | Glifi | Byte | Tempo di generazione |
|---|---|---|---|
| Bravura | 2899 | 1 652 020 | 1,18 s |
| Leland | 438 | 276 396 | 0,28 s |
| Petaluma | 1336 | 1 235 694 | 0,86 s |

### Geometria e struttura (corpus `corpus/svg`, tre font, due versioni)

| Misura | Adapter | Prototipo `path` (SVG.01) |
|---|---|---|
| glifi mancanti; oltre 0,001 spazi | 0; 0 su 2684 (massimo 0,00045) | 0; 0 su 2684 (massimo 0,00045) |
| TrueType (20 glifi); trasformazioni | 0 oltre; massimo 0,00012 | — |
| codepoint privati, id doppi, riferimenti esterni ai glifi | 0 | 0 |
| link e gruppi `output-attributes` | 341 (Petaluma 345) e 4, come `text` | 341 e 4, come `text` |
| resto del file, tolti i glifi | uguale a `text`, byte per byte | uguale |

I 12 file dell'adapter sono uguali byte per byte a quelli del prototipo `path` ricompilato ora.

### Tempo di compilazione con il backend `svg`

`experiments/svg.01/bench.py`, Bravura, secondi (mediana di 5 compilazioni; 3 per gli spartiti lunghi),
da solo dopo gli altri controlli. `text` è `svg-text keep`.

| Versione | Spartito | `text` | `path` | adapter | adapter − `path` |
|---|---|---|---|---|---|
| 2.26.0 | 16 battute, 1 pagina | 0,91 | 0,95 | 1,00 | +0,05 |
| 2.26.0 | 64 battute, 3 pagine | 1,34 | 1,52 | 1,60 | +0,07 |
| 2.26.0 | ripetuto, 2 pagine | 1,52 | 1,62 | 1,66 | +0,04 |
| 2.27.6 | 16 battute, 1 pagina | 0,92 | 1,06 | 1,08 | +0,03 |
| 2.27.6 | 64 battute, 3 pagine | 1,60 | 1,96 | 2,03 | +0,07 |
| 2.27.6 | ripetuto, 2 pagine | 1,76 | 1,98 | 2,08 | +0,10 |
| 2.27.6 | 256 battute, 9 pagine | 4,51 | 5,94 | 5,68 | −0,27 |
| 2.27.6 | ripetuto, seconda corsa | 1,74 | 1,92 | 1,97 | +0,05 |

- Rispetto ai valori del brief: 9 pagine 5,68 s (5,71), 7,53 MB e 628 kB gzip (7,56 MB e 626 kB); 3 pagine
  in 2.26.0 1,60 s (1,59, dentro la dispersione di questa corsa, 1,53–1,81).
- Rispetto al prototipo nella stessa corsa, l'adapter costa da 0,03 a 0,10 s in più sugli spartiti brevi
  (2,5–5 %). Sui 9 pagine è risultato più veloce. La causa probabile, **non misurata a parte**, è ciò che
  il prototipo non fa: compilare `outlines.scm` e leggere il file con il lettore ristretto e lo schema.
- La memoria massima è uguale sugli spartiti lunghi e più alta su quello di 16 battute (+35 MB in 2.26.0,
  +17 MB in 2.27.6).

### Altri backend, a font attivo

Stesso spartito (`corpus/output/smoke.ly`), tre font, due versioni, con l'adapter di prima (`23e842f`) e
con quello di SVG.02:

| Uscita | Confronto | Esito |
|---|---|---|
| PS, PNG, PNG di cairo, SVG di cairo, `--svg` con `svg-text keep` | byte | 30 su 30 uguali |
| PDF, PDF di cairo, PostScript di cairo | pagine rasterizzate a 200 dpi | 18 su 18 uguali |

I tre formati dell'ultima riga non sono riproducibili byte per byte: differiscono anche compilando due
volte con l'adapter di prima. Il confronto è stato fatto con uno script temporaneo, non versionato.

### M7 (backend predefinito)

`adapter_check.py bench --repeat 5`, due volte di seguito. Soglia: 25 %.

| Versione | Caso | Prima | Seconda |
|---|---|---|---|
| 2.26.0 | solo incluso | +0,5 % | −1,5 % |
| 2.26.0 | caricato, non attivo | +18,3 % | +14,6 % |
| 2.26.0 | attivo | +23,0 % | +20,7 % |
| 2.27.6 | solo incluso | −1,6 % | −1,3 % |
| 2.27.6 | caricato, non attivo | +12,0 % | +13,1 % |
| 2.27.6 | attivo | +21,1 % | +20,9 % |

## Scostamenti dal brief

- Nome del branch: `task/svg.02-implementation`, chiesto dall'utente, invece del suggerito
  `task/svg.02-outlines`.
- Aggiunto il comando gemello `outlines-check` invece di estendere `profile-check`.
- Aggiunti i due moduli di test nuovi al job `lilypond` di `.github/workflows/core.yml`.
- Con `svg` e `refuse` il profilo si legge prima di decidere: se mancano il font o il profilo, l'avviso
  dice quello, non il rifiuto del backend.

## Limiti

- I file SVG sono più grandi e più lenti da scrivere che con `keep`: i contorni si ripetono a ogni uso.
  Rimedio possibile più avanti: `<defs>`/`<use>`.
- Il file va rigenerato quando cambia il font (lo dice `other-font`).
- Un glifo del profilo senza `bbox` non disegna nulla, come prima.
- Non provati: binari diversi da macOS x86_64, `lilypond-book`, i browser con i file prodotti
  dall'adapter (sono uguali byte per byte a quelli del prototipo `path` ricompilato ora, la strategia che
  SVG.01 aveva provato in Chrome e WebKit). La convalida sulle
  piattaforme è di SVG.03, non autorizzato.
