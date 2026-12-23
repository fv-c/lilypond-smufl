# SVG.01 — diagnostica e prototipi SVG

Materiale dell'audit SVG.01. **Non è codice di produzione**: niente qui è usato dall'adapter,
e nessun file di `adapter/` è modificato. Contratto: `docs/implementation/contract/svg.01-audit.md`.

## Tolleranze (fissate prima dei confronti)

Unità: spazi di rigo del rigo da 20 pt (l'unità delle pagine di LilyPond).

| Grandezza | Tolleranza | Origine |
|---|---|---|
| ogni bordo del riquadro d'inchiostro di ogni glifo musicale, rispetto al layout | 0,001 | la stessa delle fasi 06.01–06.03 |
| dimensioni della pagina | 0,01 mm | risoluzione con cui LilyPond scrive `width` |

Un'uscita che supera la tolleranza è riportata con lo scarto misurato; la tolleranza non cambia.
Il riferimento è il layout finito (`truth.ily`), non un altro SVG: i contorni vengono dal file
del font letto con `smufl_core.outline`, posizione, scala e rotazione dallo stencil della pagina.

## Contenuto

| File | A che cosa serve |
|---|---|
| `proto.py`, `proto.ily` | compila lo stesso spartito con ogni strategia |
| variante `adapter` (SVG.02) | l'adapter com'è, con i contorni scritti dal core: senza `proto.ily` né `svg-text keep`, misurata accanto ai prototipi |
| `native/output-svg-<versione>.patch` | strategia F: patch Scheme al backend, applicata a una copia privata |
| `truth.ily`, `inspect_svg.py` | geometria di ogni glifo e struttura dei file |
| `cases.py` | casi singoli: più font, TrueType, trasformazioni, crop, injection, senza Ghostscript |
| `browser_pages.py`, `checks.js`, `chrome.mjs`, `webkit.swift`, `browser_report.py` | prove nei browser |
| `bench.py`, `browser_cost.mjs`, `read_cost.py` | tempi, memoria, dimensioni |
| `preflight_cost.py` | SVG.02: costo del controllo di tutti i contorni al caricamento, contro l'adapter che li leggeva al disegno |
| `results/` | risultati in JSON, macchina dell'audit |
| [corpus/svg](../../corpus/svg/notation.ly) | corpus diagnostico |

## Comandi

Servono `.cache` (binari e font fissati, `python3 tools/baseline.py fetch`; i font come in `docs/implementation/contract/04.01-discovery.md`) e Python ≥ 3.10. Solo per gli
esperimenti: `fontTools` (sottoinsiemi e font TrueType), Pillow e numpy (`browser_report.py`), Node
≥ 22 e Chrome, `swiftc` su macOS. Il progetto non dipende da nessuno di questi. Nessun comando usa
la rete. `OUT` è una cartella qualsiasi fuori dal repository.

```bash
OUT=/tmp/svg01
python3 proto.py build --out $OUT
python3 inspect_svg.py geometry $OUT --json results/geometry.json
python3 inspect_svg.py structure $OUT --json results/structure.json
python3 cases.py --out $OUT --json results/cases.json

python3 browser_pages.py $OUT/2.26.0/bravura $OUT/web
node chrome.mjs $OUT/web
swiftc -O webkit.swift -o $OUT/webkit && $OUT/webkit $OUT/web
python3 browser_report.py $OUT/web --json results/browser.json --picture $OUT/confronto.png

# da soli, a macchina scarica
python3 bench.py --out $OUT/bench --repeat 5 --json results/bench.json
python3 bench.py --out $OUT/long --version 2.27.6 --bars 256 --repeat 3 --json results/bench-long.json
node browser_cost.mjs results/browser-cost.json 7 \
  $(for v in plain path use native-use font-woff cairo; do echo $v=$OUT/long/2.27.6/varied-256/$v; done)
python3 read_cost.py --out $OUT --json results/read.json
python3 preflight_cost.py --json $OUT/preflight.json    # SVG.02, da solo
```

Le uscite di `cases.py` marcate `NO` sono risposte, non errori dello strumento: per esempio «Cairo
oltre la tolleranza» e i casi di injection che LilyPond lascia passare anche senza adapter.

## Isolamento

`proto.ily` sostituisce in memoria `smufl::draw-new` per il solo documento che lo include (la variante
`adapter` non lo include). La patch
di `native/` va su una copia dei binari in `OUT/work`. `.cache` e `adapter/` non cambiano.

Il font TrueType di `cases.py` è una versione modificata di Bravura (SIL OFL 1.1): ha un altro nome,
resta in `OUT` e non va distribuito.
