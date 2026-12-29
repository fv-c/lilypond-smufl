# Baseline riproducibile (task 01.01)

Riferimento di comportamento di LilyPond **non modificato**, con Emmentaler (default).
Nessun elemento SMuFL è ancora presente. La struttura è provvisoria: il layout
definitivo del repository è oggetto dell'ADR del task 01.03.

## Contenuto

| Percorso | Contenuto |
|---|---|
| `pins.json` | revisioni, pacchetti upstream, dimensioni e SHA-256 |
| `manifest.json` | toolchain dell'host, comandi, exit code, hash degli output |
| `corpus/` | sei esempi `.ly` originali di questo progetto |
| `output/<versione>/{svg,pdf}/` | output di riferimento |
| `logs/smoke-*.log` | output integrale degli smoke test |
| `logs/source-configure-*.log` | tentativo di build da sorgente (fallito) |

## Riproduzione

Richiede Python ≥ 3.12, `curl`, `git`; su Apple Silicon anche Rosetta 2.
I binari finiscono in `.cache/` (ignorata da git); nulla è installato nel sistema.

```sh
python3 tools/baseline.py fetch     # scarica e controlla SHA-256
python3 tools/baseline.py verify    # ricompila e confronta con il manifest
python3 -m unittest discover -s tests -v
```

`render` crea la baseline e rifiuta di sovrascriverla; `--force` è una scelta
deliberata, da motivare nel registro. Cloni sorgente (facoltativi per i test):

```sh
for v in 2.26.0 2.27.6; do
  git clone --depth 1 --branch v$v https://gitlab.com/lilypond/lilypond.git .cache/src/lilypond-$v
done
```

## Criterio di confronto

SVG: SHA-256 del file. PDF: SHA-256 degli stream decompressi (esclusi XMP e
xref), perché identificativi e date cambiano tra esecuzioni. Non è un diff
visivo e vale solo per stessa versione, piattaforma e font di sistema.

## Revisioni

| Ruolo | Versione | Commit | Verificata |
|---|---|---|---|
| stabile | 2.26.0 (tag) | `3596756be0fac1f81066a99d2054329212172b2d` | smoke su binario |
| sviluppo | 2.27.6 (tag) | `f9a83be081ad7e6b9f94eca3417161c0bded9fbe` | smoke su binario |

Solo annotate (né compilate né provate): `stable/2.26` `a637a269`,
v2.24.4 `b7908403`, `master` `f71b0132`.

## Build da sorgente: NON verificata dal task 01.01

**Aggiornamento 2026-12-29:** la build è poi riuscita con `tools/source_build.py`, con GNU make e
FontForge privati (`source-build-pins.json`): vedi
[09.00](../docs/implementation/contract/09.00-build-da-sorgente.md). Quanto segue è il registro del 01.01.

Comandi ufficiali (Contributor's Guide; `release/binaries/README.md`):

```sh
./autogen.sh --noconfigure
mkdir build && cd build && ../configure
make            # poi: make test-baseline / make check per le regressioni
```

Pacchetti binari: `release/binaries/build-dependencies`, poi
`release/binaries/build-lilypond <tarball>`.

Su questo host `configure` esce con 1 per entrambe le versioni. Anche usando il
`bison` 3.8.2 già presente mancano **GNU make ≥ 4.2** (presente 3.81) e
**FontForge**. `mf` di TeX Live è inoltre non eseguibile (manca
`/opt/X11/lib/libSM.6.dylib`); `configure` non lo segnala, l'effetto sulla build
dei font non è stato verificato. Mancano anche strumenti per la documentazione
(`texi2any` e affini, facoltativi con `--disable-documentation`).

## Dipendenze

Vincoli di `configure.ac` (2.26.0): Python 3.10–3.x, Guile (sviluppo), bdw-gc,
fontconfig ≥ 2.13, freetype2 ≥ 2.10, glib/gobject ≥ 2.64, pangoft2 ≥ 1.44.5,
cairo ≥ 1.16, libpng ≥ 1.6 (solo 2.26.0), zlib, Ghostscript ≥ 9.03.
In 2.27.6 `configure.ac` non controlla più `libpng` e aggiunge
`-Wc++20-extensions` quando supportato.

Versioni incluse nei binari, da `release/binaries/lib/dependencies.py`
(uguali nei due tag, cambiano solo alcuni URL): Guile 3.0.11, Ghostscript
10.06.0, FreeType 2.14.1, Fontconfig 2.17.1, HarfBuzz 12.3.2, Pango 1.57.0,
Cairo 1.18.4, GLib 2.86.3, bdwgc 8.2.12, Python (3.14.3 in 2.26.0).

## Licenze

LilyPond: GPL-3.0-or-later (eccezioni nel file `LICENSE` upstream). Font in
`mf/`: GPL con font exception **oppure** OFL. I PDF di baseline incorporano
porzioni di Emmentaler e dei font di testo distribuiti con LilyPond (licenze
nella cartella `licenses/` del pacchetto). Binari e sorgenti non sono
redistribuiti da questo repository.
