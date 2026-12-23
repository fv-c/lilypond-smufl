# SVG.02 — Glifi SMuFL come contorni nel backend `svg`

Stato: implementato nel task SVG.02 (2026-12-23) sul branch `task/svg.02-implementation`, **integrato
in `main`** per fast-forward. Esito **PASS WITH WAIVER**: il criterio sui tempi non è soddisfatto nel confronto diretto
con il prototipo e l'utente lo ha derogato ([sotto](#deroga-sui-tempi)); gli altri sono soddisfatti.
Il passo successivo, [SVG.03](svg.03-validazione.md), è stato eseguito (PASS WITH WAIVER). Decisione: [ADR-0016](../adr/ADR-0016-svg.md). Brief: [svg.02](../operativi/svg/svg.02.md).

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

Il file si legge con il lettore ristretto del profilo, mai con `read`. Alla lettura, **prima di
disegnare qualunque cosa**, si controllano la struttura, i limiti, che `sha256`, `size` e `units-per-em`
siano quelli del profilo, che ogni glifo con `bbox` ci sia e che **ogni stringa del file** sia un
contorno ben formato, anche quelle che la partitura non usa. La stringa di un glifo si traduce nei
comandi dello stencil solo al primo disegno (vedi sotto).

## Rifiuti

L'avviso comincia come prima (`smufl: the svg backend does not put the glyphs of … in the file`), dice
la causa e il comando per scrivere il file.

| Causa | Codice |
|---|---|
| file assente | `no outline file F` |
| troncato, enorme, carattere non ammesso, struttura sbagliata, glifo doppio | quelli del lettore e dello schema (`unterminated`, `file-too-large`, `bad-character`, `wrong-root`, `duplicate-entry`, …) |
| di un altro font | `other-font at font/sha256`, `/size` o `/units-per-em` |
| manca un glifo | `missing-glyph at glyphs/NOME` |
| stringa di un contorno malformata, anche di un glifo non usato | `bad-path at glyphs/NOME` (il primo, in ordine di file) |

Tutti i rifiuti avvengono al caricamento del font: nessun contorno, per quanto malformato, produce una
partitura in parte SMuFL e in parte Emmentaler. Resta l'unica via già presente da 05.01, indipendente dal
file di contorni: LilyPond che prende un glifo da un file diverso da quello caricato.

## Validazione preventiva, traduzione pigra

La prima versione di SVG.02 leggeva la stringa di un glifo solo al primo disegno, come chiedeva il brief
(§4.3, regola 5): un errore scoperto lì lasciava una partitura ibrida. La revisione chiesta dall'utente
separa le due cose.

- **Controllo**, al caricamento, su tutte le stringhe: un'espressione regolare di LilyPond
  (`ly:make-regex`, presente in 2.26.0 e 2.27.6) con la stessa grammatica di `outlines-check`. Gruppi e
  quantificatori possessivi limitano il lavoro sulle stringhe lunghe.
- **Traduzione**, al primo disegno, solo per i glifi stampati e una volta per grandezza. Ora riceve
  stringhe già verificate, quindi non controlla più nulla e non può fallire.

Alternative misurate sul file di Bravura (2899 stringhe, 1,65 MB), 2.26.0; in 2.27.6 entro pochi
millisecondi:

| Modo di controllare tutto | Tempo | Esito |
|---|---|---|
| tradurre tutte le stringhe e scartare il risultato | 0,50 s | troppo caro |
| espressione regolare POSIX (`ice-9 regex`) | 0,41 s | troppo caro |
| scansione a caratteri scritta in Scheme | 0,09 s | un secondo parser da mantenere |
| la stessa, compilata al livello di ottimizzazione 2 | 0,045 s | la compilazione costa 0,1 s in più |
| **espressione regolare di LilyPond (PCRE)** | **0,06 s** | scelta |

Le alternative scartate sono state misurate con script esplorativi, non versionati. La scelta si
rimisura con `experiments/svg.01/preflight_cost.py`, da solo a macchina scarica (mediane di 7):

| Font | Stringhe | Controllo, 2.26.0 | Controllo, 2.27.6 |
|---|---|---|---|
| Bravura | 2899 | 0,057 s | 0,054 s |
| Leland | 438 | 0,009 s | 0,009 s |
| Petaluma | 1336 | 0,041 s | 0,039 s |

Compilazione `--svg` intera, adapter di prima (`87485c0`, lettura al disegno) e adapter attuale, alternati:

| Versione | Font | 16 battute | 256 battute |
|---|---|---|---|
| 2.26.0 | Bravura | +61 ms (+6,5 %) | +31 ms (+0,8 %) |
| 2.26.0 | Leland | +3 ms (+0,4 %) | +8 ms (+0,2 %) |
| 2.26.0 | Petaluma | +52 ms (+5,6 %) | +45 ms (+1,1 %) |
| 2.27.6 | Bravura | +79 ms (+7,6 %) | +235 ms (+4,2 %) |
| 2.27.6 | Leland | +33 ms (+3,5 %) | +40 ms (+0,8 %) |
| 2.27.6 | Petaluma | +50 ms (+4,7 %) | +33 ms (+0,6 %) |

Il +235 ms è rumore più che controllo: quelle compilazioni vanno da 5,38 a 10,01 s (prima) e da 5,43 a
7,37 s (dopo), e il controllo da solo costa 0,054 s. In breve: la validazione costa da 10 a 60 ms secondo
il font, visibile sugli spartiti brevi e sotto l'1 % circa su quelli lunghi.

Compromessi:

- si paga a ogni compilazione con `--svg` un tempo proporzionale al font, non alla partitura;
- un glifo malformato che la partitura non avrebbe usato rifiuta comunque il font intero;
- la grammatica resta scritta due volte, in Python e in Scheme: `tests/test_outline_file.py` verifica che
  accettino le stesse stringhe (casi scelti, 4000 mutazioni con seme fisso, lunghezze al limite);
- un'impronta del contenuto, scritta dal core e verificata in Scheme, è stata scartata: non protegge da
  un file scritto a mano e Guile non ha qui una funzione di hash adatta.

## Verifiche

| Cosa | Dove |
|---|---|
| contorni CFF e TrueType, composito, `hmtx`, quadratiche, determinismo, limiti, comandi | `tests/test_outline_file.py` |
| un contorno guasto, di un glifo disegnato per ultimo o mai disegnato, rifiuta tutta la partitura; si traducono solo i glifi stampati | `tests/test_svg_outlines.py`, `test_a_bad_outline_refuses_the_whole_score` |
| gli altri backend, a font attivo, uguali a prima | `tools/invariance_check.py` |
| file ostili, stesso verdetto in Python e in Scheme (2.26.0 e 2.27.6) | `tests/test_outline_file.py` |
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
da solo dopo gli altri controlli, con la validazione preventiva. `text` è `svg-text keep`.

| Versione | Spartito | `text` | `path` | adapter | adapter − `path` |
|---|---|---|---|---|---|
| 2.26.0 | 16 battute, 1 pagina | 0,88 | 0,93 | 1,10 | +0,17 |
| 2.26.0 | 64 battute, 3 pagine | 1,31 | 1,48 | 1,56 | +0,08 |
| 2.26.0 | ripetuto, 2 pagine | 1,49 | 1,60 | 1,68 | +0,08 |
| 2.27.6 | 16 battute, 1 pagina | 0,95 | 1,09 | 1,17 | +0,08 |
| 2.27.6 | 64 battute, 3 pagine | 1,49 | 1,82 | 1,94 | +0,12 |
| 2.27.6 | ripetuto, 2 pagine | 1,71 | 1,93 | 1,99 | +0,06 |
| 2.27.6 | 256 battute, 9 pagine | 3,97 | 5,39 | 5,44 | +0,05 |
| 2.27.6 | ripetuto, seconda corsa | 1,69 | 1,89 | 1,96 | +0,07 |

- **Contro il prototipo nella stessa corsa il criterio non è soddisfatto:** l'adapter è più lento su
  tutti gli spartiti, di 0,05–0,17 s. Il prototipo non valida il file: non legge con il lettore ristretto
  e lo schema, non controlla i contorni e non compila `outlines.scm` allo stesso modo. Quanta parte del
  distacco venga da ciascuna di queste cose non è stato misurato, salvo il controllo dei contorni (sopra).
  Prima della validazione preventiva il distacco sugli spartiti brevi era di 0,03–0,10 s.
- I valori assoluti del brief sono rispettati (9 pagine 5,44 s contro 5,71; 3 pagine 1,56 s contro 1,59;
  7,54 MB e 626 kB gzip contro 7,56 MB e 626 kB), ma questa corsa è stata più veloce per tutte le
  varianti, prototipo compreso (5,39 s contro 5,71): non bastano a dire che il criterio è soddisfatto.
- La memoria massima è uguale sugli spartiti lunghi e più alta su quello di 16 battute (+35 MB in 2.26.0,
  +18 MB in 2.27.6).

### Altri backend, a font attivo

```bash
python3 tools/invariance_check.py --json invariance.json
```

Compila `corpus/output/smoke.ly` con l'adapter della cartella di lavoro e con quello di `230070c` (`main`
prima di SVG.02), preso da git; nessun file di contorni. Tre font, due versioni, ogni uscita di
`output_check.py` salvo `svg-outlines`.

| Uscita | Confronto | Esito |
|---|---|---|
| PS, PNG, PNG e SVG di cairo, `--svg` senza contorni, `--svg` con `svg-text keep` | byte | 36 su 36 uguali |
| PDF, PDF e PostScript di cairo | pagine rasterizzate a 200 dpi dal Ghostscript di LilyPond | 18 su 18 uguali |
| controllo negativo: PNG e PDF a font attivo contro font spento | entrambi | 12 su 12 diversi, come devono |

I tre formati della seconda riga non sono riproducibili byte per byte nemmeno con lo stesso adapter. Per
ripetere il confronto servono `.cache` e la storia di git fino a `230070c`; `--base` sceglie un'altra
revisione. Il rapporto JSON riporta le revisioni, gli SHA-256 dei font e di ogni uscita.

### M7 (backend predefinito)

`adapter_check.py bench --repeat 5`, due volte di seguito. Soglia: 25 %.

| Versione | Caso | Prima | Seconda |
|---|---|---|---|
| 2.26.0 | solo incluso | +2,9 % | −3,1 % |
| 2.26.0 | caricato, non attivo | +18,9 % | +11,6 % |
| 2.26.0 | attivo | +23,0 % | +19,8 % |
| 2.27.6 | solo incluso | −1,5 % | +0,0 % |
| 2.27.6 | caricato, non attivo | +15,4 % | +15,2 % |
| 2.27.6 | attivo | +22,4 % | +22,8 % |

## Deroga sui tempi

Approvata dall'utente il 2026-12-23, con SVG.02.

| | |
|---|---|
| criterio | «Tempo con il backend `svg` misurato con `bench.py`; non peggiore del prototipo» |
| esito misurato | **non soddisfatto**: l'adapter è più lento del prototipo `path` nella stessa corsa, di 0,05–0,17 s, su tutti gli spartiti |
| motivo della deroga | maggiore robustezza: tutti i contorni sono validati prima di disegnare, quindi nessuna partitura ibrida |
| portata | solo questo criterio di SVG.02 |

Il criterio e le soglie restano scritti com'erano: la deroga non li cambia e non ne crea di nuovi. M7
(≤ 25 %) e la tolleranza geometrica (0,001 spazi) restano in vigore. La motivazione è quella
dell'approvazione; va letta sapendo che il distacco era di 0,03–0,10 s già prima della validazione
preventiva, e che il resto non è stato scomposto.

## Questioni aperte

La deroga non le chiude.

| Questione | Stato misurato | Dove si riprende |
|---|---|---|
| memoria | sullo spartito di 16 battute il massimo è +35 MB (2.26.0) e +18 MB (2.27.6) rispetto al prototipo; uguale su quelli lunghi. Causa non indagata | SVG.03 |
| dimensioni degli SVG | 9 pagine: 7,54 MB (626 kB gzip), contro 2,64 MB (149 kB) con `svg-text keep` | SVG.03 |
| strategia D (`<defs>`/`<use>`) | non implementata; il prototipo `use` porta le stesse 9 pagine a 2,65 MB (191 kB) | decisione in SVG.03; implementazione da autorizzare a parte |

## Scostamenti dal brief

- La regola 5 di §4.3 (interpretazione pigra, errore gestito al primo uso) è sostituita, su richiesta
  dell'utente, dal controllo preventivo di tutte le stringhe con traduzione pigra.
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
  SVG.01 aveva provato in Chrome e WebKit). La convalida sulle piattaforme è di SVG.03, non
  autorizzato.
