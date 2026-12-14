# Registro implementazione

## Fase 01 / task 01.01 — Baseline riproducibile (2026-12-14)

- **Revisione iniziale/finale:** `864405c` su `main` / commit sul branch `task/01.01-baseline`, non pubblicato.
- **Stato del task:** PASS (smoke su binari ufficiali; build da sorgente non verificata).
  La fase 01 **non** è PASS: restano 01.02 e 01.03.
- **Repository target:** `origin` = `https://github.com/fv-c/lilypond-smufl.git`; `LICENSE` = GPL v3.
  Nessuna istruzione locale (`CLAUDE.md`/`AGENTS.md`) e nessun registro precedente.
- **Prerequisiti:** nessuno.
- **Host:** macOS 14.8.9, arm64. Toolchain completa in `baseline/manifest.json`.

### File

- Creati: `.gitignore`, `baseline/` (`README.md`, `pins.json`, `manifest.json`, `corpus/`,
  `output/`, `logs/`), `tools/baseline.py`, `tests/test_baseline.py`, questo registro.
- Non modificati: contratto, roadmap, fonti, prompt.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `git ls-remote` / API release GitLab | 0 | tag, commit, checksum ufficiali |
| `git clone --depth 1 --branch v2.26.0` / `v2.27.6` | 0 | HEAD uguale al commit del tag |
| `baseline.py fetch` (primo tentativo) | 1 | `CERTIFICATE_VERIFY_FAILED` in Python; passato a `curl`, TLS sempre verificato |
| `lilypond --version` 2.26.0 arm64 | errore dyld | `_strchrnul` assente: binario con `minos 26.0` |
| `baseline.py fetch` (x86_64) | 0 | SHA-256 e dimensione corretti |
| `baseline.py render --force` (finale) | 0 | 24/24 exit 0, 0 warning |
| `baseline.py verify` | 0 | 24 confrontati, 0 differenze |
| `python3 -m unittest discover -s tests -v` | 0 | 10 test, 10 OK, 0 saltati |
| `./autogen.sh --noconfigure` (2 versioni) | 0 | |
| `../configure --disable-documentation` (2 versioni) | 1 | mancano make ≥ 4.2, bison ≥ 2.4.1, fontforge |
| idem con bison 3.8.2 nel PATH | 1 | mancano make ≥ 4.2, fontforge |

La prima `render` produceva 4 warning (segno e coda nello stesso momento in
`04-articulations-dynamics.ly`): errore del corpus, corretto, baseline rigenerata
con `--force` prima di qualunque commit.

Controllo visivo: rasterizzati i 12 PDF (porzione superiore della pagina) e
ispezionati; nessun glifo mancante osservato. Non è un confronto automatico.

Download: sorgenti (2 cloni shallow) e pacchetti binari ufficiali di LilyPond
(2.26.0 e 2.27.6, arm64 e x86_64, ~40 MB ciascuno) in `.cache/`. Nessuna
installazione di sistema, nessun push.

### Decisioni (operative, non ADR: le ADR appartengono a 01.03)

1. Stabile = tag `v2.26.0`, sviluppo = tag `v2.27.6` (ultima release dev, con
   binari e checksum) anziché `master`.
2. Binari **x86_64 sotto Rosetta** per entrambe: l'arm64 di 2.26.0 non si avvia e
   quello di 2.27.6 dichiara `minos 15.0`, superiore all'host.
3. Binari ufficiali anziché le installazioni locali preesistenti (Homebrew 2.26.0,
   2.25.28 in `~/Documents`), di cui è stata letta solo la versione.
4. Strumenti di baseline in Python (sola libreria standard). Non vincola il
   linguaggio del core.
5. Struttura minima `baseline/`, `tools/`, `tests/`, provvisoria fino a 01.03.

### Rischi e limitazioni

- Baseline provata solo su macOS x86_64/Rosetta; Linux, Windows e arm64 non verificati.
- Build da sorgente non verificata: bloccante per il lavoro nativo (fasi 09–10) e
  per le regressioni upstream, non per 01.02.
- Output dipendenti dai font di testo di sistema (fontconfig).
- Corpus iniziale: non copre intavolature, percussioni, microtoni, notazione
  antica, basso figurato. Il corpus minimo si definisce in 01.03.
- LilyPond 2.24 non valutato; dati SMuFL 1.4 non ancora fissati per revisione/hash.
- `.cache/` occupa alcune centinaia di MB ed è eliminabile.

### Prossimo task autorizzato

01.02 — Audit ecosistema e sorgenti (non avviato).
