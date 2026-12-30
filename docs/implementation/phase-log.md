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

## Fase 01 / task 01.02 — Audit ecosistema e sorgenti (2026-12-14)

- **Revisione iniziale/finale:** `528e480` / commit sul branch `task/01.02-audit`, non pubblicato.
- **Stato del task:** PASS. La fase 01 **non** è PASS: resta 01.03.
- **Prerequisito:** 01.01 PASS.
- **Documenti:** [ecosistema](audit/01.02-ecosystem.md), [font e call graph](audit/01.02-lilypond-fonts.md).

### File

- Creati: `audit/sources.json`, `audit/callgraph.json`, `tools/callgraph.py`,
  `experiments/01.02/` (`run.py`, `cases/`, `logs/`, `results.json`),
  `docs/implementation/audit/`, `tests/test_audit.py`.
- Modificati: questo registro.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `gh api` (metadati, issue, release), API GitLab | 0 | dati in `01.02-ecosystem.md` |
| `git clone` di 10 repository, `curl` di font e metadata | 0 | pin e SHA-256 in `audit/sources.json` |
| `experiments/01.02/run.py fetch` | 0 | checksum e HEAD coerenti |
| `experiments/01.02/run.py run` (finale) | 0 | 16 casi × 2 versioni; 11 casi compilano, 5 falliscono (riportati) |
| `tools/callgraph.py check` | 0 | 39 voci presenti in entrambe le revisioni |
| `python3 -m unittest discover -s tests` | 0 | 17 test, 17 OK |

Esecuzioni intermedie corrette, per errori dell'harness e non delle librerie:
Esmuflily con rigenerazione dei metadata scriveva nella propria cartella
(bloccata dalla sandbox → ora usa una copia); il caso SVG di `bmusicfonts`
usciva 71 perché la copia privata di LilyPond veniva rimossa troppo presto.

Controllo visivo: rasterizzate le uscite PDF dei casi riusciti su entrambe le
versioni. `lilysmufl-nhthn` è illeggibile nonostante exit 0.

Download: repository e font in `.cache/` (ignorata da git). Nessun font
installato nel sistema, nessun font o sorgente di terzi aggiunto al repository.

### Risultati principali (dettagli nei documenti)

1. Esmuflily + Ekmelily sono l'unica via mantenuta e provata con più font.
2. Un OTF SMuFL non può essere usato come font musicale nativo di LilyPond.
3. Il motore legge dai font solo `bbox`, attachment, ledger shortening e `design_size`.
4. Esmuflily usa `primitive-eval` su tabelle e LilyPond usa `scm_eval_string`
   sulle tabelle dei font: punti da affrontare nelle ADR.
5. Con adapter l'SVG non incorpora il font.

### ADR / deviazioni

Nessuna ADR (task 01.03). La scelta riuso/riscrittura non è presa.

### Rischi e limitazioni

- Prove solo su macOS x86_64/Rosetta e su un corpus di poche battute.
- Percussioni, intavolature, microtoni, legature, code, travi, graffe non provati.
- Licenza dei JSON di `emmentaler-bravura` da chiarire prima di un riuso.
- Commenti della MR upstream !701 e mailing list non esaminati.
- Percorso nativo analizzato solo leggendo il codice (build bloccata).

### Prossimo task autorizzato

01.03 — Decisioni e contratto di progetto (non avviato).

## Fase 01 / task 01.03 — Decisioni e contratto di progetto (2026-12-14)

- **Revisione iniziale/finale:** `27e14c2` / commit sul branch `task/01.03-decisions`, non pubblicato.
- **Stato del task:** PASS. La fase 01 **non** è marcata PASS: il gate richiede
  l'approvazione tecnica delle ADR (stato "proposto") da parte di un revisore umano.
- **Prerequisito:** 01.02 PASS.
- **Documenti:** [ADR 0001–0006](adr/README.md), [contratto](contract/01.03-contratto.md),
  [spike](audit/01.03-spike.md).

### File

- Creati: `docs/implementation/adr/` (README + 6 ADR), `docs/implementation/contract/01.03-contratto.md`,
  `docs/implementation/audit/01.03-spike.md`, `data/smufl/pins.json`,
  `experiments/01.03/` (`gen_profile.py`, `smufl-spike.ily`, `mapping.json`, `run.py`,
  `cases/`, `logs/`, `results.json`), `tests/test_spike.py`.
- Modificati: questo registro; `docs/implementation/ROADMAP.md` (sezione aggiunta,
  nessun gate rimosso; il file non è versionato, come il resto del pacchetto di prompt).

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `git ls-remote --tags https://github.com/w3c-cg/smufl.git` | 0 | `v1.4` → `753f551c` |
| `git clone` smufl + `checkout 753f551c`, `shasum -a 256 metadata/*.json` | 0 | hash in `data/smufl/pins.json` |
| `experiments/01.03/run.py fetch` | 0 | commit e hash verificati |
| `gen_profile.py profile` (Leland, primo tentativo) | 1 | `fontVersion: not a number`: Leland ed Ekmelos usano stringhe; generatore corretto |
| `run.py run` (prove intermedie) | 1 → 0 | errori dello spike, non di LilyPond: commenti `;` fuori da `#(...)`; `glyph-name` vuoto in 2.26; dimensione 1,76× per unità miste (`staff-height` in mm) — corretti |
| `experiments/01.03/run.py run` (finale) | 0 | 16/16 compilazioni exit 0; dettagli nel rapporto dello spike |
| `python3 -m unittest discover -s tests` | 0 | 28 test, 28 OK (17 precedenti + 11 nuovi) |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 differenze |

Controllo visivo: PNG a 110 e 260 dpi di Emmentaler, Bravura, Leland, Petaluma
(`.cache/preview/01.03/`, non versionati). Download: solo il repository SMuFL in
`.cache/smufl-spec`. Nessun font installato, nessun push.

### Risultati dello spike

1. L'adapter guidato da dati funziona su 2.26.0 e 2.27.6 con Bravura, Leland, Petaluma:
   14 glifi sostituiti, gambi dalle ancore, spessori da `engravingDefaults`, 0 warning.
2. Profili ostili (`#.`, tipi errati, 5 MiB) rifiutati; Guile ha `read-eval?` disattivato.
3. Pango: Y = inchiostro (Δ ≤ 0,022 sp dai metadata), X = avanzamento (Δ fino a 0,39 sp).
4. SVG autosufficiente con `-dbackend=cairo` (0 `<text>`).
5. Overhead ≤ 12,7 % (limite superiore).

### Decisioni ADR

ADR-0001 riscrittura guidata da dati con riuso selettivo; ADR-0002 layout;
ADR-0003 SMuFL 1.4 fissato e profilo S-expression unico per adapter e nativo;
ADR-0004 adapter Scheme senza conversione di font; ADR-0005 provider nativo
proposto, non verificabile; ADR-0006 Python stdlib / Scheme / C++ senza nuove
dipendenze, 2.24 escluso finché non provato.

### Rischi e limitazioni

- Build da sorgente ancora bloccata: ADR-0005 non verificabile, bloccante per M3.
- Spike su 4 tipi di grob e stile di default; grob composti in C++ non provati.
- Precedenza override utente/adapter solo dichiarata (contratto §3), non provata.
- Presenza dei glifi presa dai metadata, non dalla `cmap`.
- Solo macOS x86_64/Rosetta; LilyPond 2.24 non valutato.
- Commenti della MR !701 e mailing list upstream non esaminati.

### Gate residuo della fase 01

Tutti e tre i task sono PASS. Manca l'**approvazione tecnica delle ADR**
(revisione umana); i blocker sono espliciti (build da sorgente). Dopo
l'approvazione la fase 01 può essere marcata PASS.

### Prossimo task autorizzato

Nessuno in automatico: revisione del gate della fase 01, poi 02.01.

## Fase 01 / GATE-01 — Gate di fase (task straordinario, 2026-12-14)

- **Origine:** revisione tecnica esterna, PASS condizionato della fase 01.
- **Revisione iniziale:** `0bd3452` (fine 01.03). **Revisione verificata:** `9e7fa9d`
  (pacchetto originale versionato; codice, test e dati identici a `0bd3452`).
  Il commit GATE-01 che segue modifica solo Markdown.
- **Stato della fase 01: PASS.** Le condizioni della revisione sono soddisfatte (sotto).
  La fase 02 **non** è avviata.

### Condizioni e esiti

| # | Condizione | Esito |
|---|---|---|
| 1 | Pacchetto implementativo originale versionato | `9e7fa9d`: AGENT_CONTRACT, FONTI, README, ROADMAP (testo originale), 3 template, 12 macro-prompt, 36 prompt operativi = 55 file. L'aggiornamento 01.03 della roadmap è nel commit GATE-01, separato dal testo originale. Supera la nota di 01.03 "file non versionato". |
| 2 | Approvazione tecnica delle ADR 0001–0006 | registrata nello stato di ogni ADR e in `adr/README.md`; ADR-0003 **con riserve** (validazione strutturale, limiti di risorse delle S-expression, sezione "Riserve del GATE-01"); ADR-0005 **provvisoria** |
| 3 | Build da sorgente come prerequisito bloccante della fase 09, non della 02 | ADR-0005 "Esito del GATE-01", `ROADMAP.md` sezione GATE-01 |
| 4 | Suite di test e verifica della baseline | vedi comandi |
| 5 | Phase-log con esiti e revisione verificata | questa voce |
| 6 | Integrazione in `main` per fast-forward, senza operazioni distruttive | `main` (`864405c`) è antenato diretto della punta: `git merge --ff-only` e `git push` dopo questo commit; esito nel riepilogo del task |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `git fetch origin`; `git log --graph --all` | 0 | storia lineare `864405c → 528e480 → 27e14c2 → 0bd3452`; `origin/main` = `864405c` |
| `find docs/implementation/{macro,operativi} -name '*.md' \| wc -l` | 0 | 12 e 36 |
| `python3 -m unittest discover -s tests -v` | 0 | 28 test, 28 OK, 0 saltati |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 differenze |

### Riserve aperte (non bloccanti per la fase 02)

- ADR-0003: schema completo e limiti di risorse del formato v1 entro la fase 04.
- ADR-0005: provvisoria; build da sorgente bloccante per la fase 09.
- Restano validi i rischi registrati in 01.01–01.03 (piattaforme, 2.24, corpus).

### Prossimo task autorizzato

02.01, solo su richiesta esplicita. Non avviato.

## Fase 02 / task 02.01 — Acquisizione dati e registro (2026-12-14)

- **Revisione iniziale/finale:** `ba67d04` su `main` / commit sul branch `task/02.01-registry`, non pubblicato.
- **Stato del task:** PASS. La fase 02 **non** è PASS: restano 02.02 e 02.03.
- **Prerequisito:** fase 01 PASS (GATE-01). `git status` pulito all'avvio; nessuna
  istruzione locale nuova.
- **Documento:** [02.01-registro](contract/02.01-registro.md) (dati, licenze, regole, diagnostiche).

### File

- Creati: `src/smufl_core/` (`__init__`, `__main__`, `diagnostics`, `safejson`,
  `codepoints`, `manifest`, `registry`, `build`), `tools/smufl_fetch.py`,
  `data/smufl/manifest.json`, `data/smufl/1.4/` (3 JSON SMuFL + `NOTICE.md`),
  `data/fonts/manifest.json`, `data/fonts/{bravura,leland}/` (metadata + licenza OFL),
  `tests/test_core_{safejson,manifest,registry,build}.py`,
  `docs/implementation/contract/02.01-registro.md`.
- Modificati: `docs/implementation/adr/ADR-0003-pipeline-dati.md` (sezione
  "Correzioni da evidenze del task 02.01"), questo registro.
- Invariati: `data/smufl/pins.json` (evidenza 01.03; un test verifica che concordi).

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `curl` di W3C FSA (`/community/about/agreements/final/`) | 0 | §2.1 consente riproduzione e distribuzione, §2.2 chiede attribuzione con nome e versione |
| `curl -L` degli URL di licenza Bravura/Leland | 0 / 404 | `redist/OFL.txt` (Bravura) e `LICENSE.txt` (Leland) uguali alle copie di 01.02; `OFL.txt` alla radice: 404, non usati |
| `python3 -m unittest` (prima esecuzione) | 1 | 81 test, 1 fallito: chiavi duplicate dentro un valore poi sovrascritto non riportate; loader corretto |
| `libexec/python3.14 -m unittest` (LilyPond 2.26.0) | 1 | `ModuleNotFoundError: unicodedata`; dipendenza rimossa |
| `python3 tools/smufl_fetch.py --dest <scratch>` | 0 | 8 file scaricati: hash, dimensioni e contenuto uguali alle copie versionate |
| `PYTHONPATH=src python3 -m smufl_core verify` | 0 | 3 + 4 file verificati |
| `PYTHONPATH=src python3 -m smufl_core build --out …` (2 volte) | 0 / 0 | 739170 byte, sha256 `4e9474720d1c1aa5c82a292ead7ff68371be2dfeaf6adedd83ecfd5385d1b387`, identici; 1 avviso |
| `… smufl_core font bravura` / `font leland` / `font nope` | 0 / 0 / 2 | vedi esiti |
| `python3 -m unittest discover -s tests` con Python 3.13.0, 3.12.11, 3.14.3 (LilyPond 2.26.0 e 2.27.6) | 0 | 82 test, 82 OK, 0 saltati (28 precedenti + 54 nuovi) |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 differenze |

Download: solo i file del manifest (in una directory temporanea) e le pagine di
licenza. Nessun font installato o versionato, nessun push.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Build offline riproducibile da input fissati | `smufl_core build` legge solo file con hash; `test_same_bytes_across_hash_seeds_and_locales`, `test_same_output_with_bundled_python`; input alterato → exit 1 e nessun file scritto; core senza moduli di rete (test AST) |
| Duplicati e codepoint non validi diagnosticati | codici `duplicate-key`, `duplicate-codepoint`, `duplicate-alternate-codepoint`, `duplicate-class-member`, `glyph-in-multiple-ranges`, `invalid-codepoint`, `codepoint-outside-standard-range`, `invalid-alternate-codepoint`, … con puntatore; test sintetici e il caso reale U+1D1B9 |
| Test su classi multiple e glifi opzionali | `test_multiple_classes` (1111 glifi reali), `OptionalGlyphTest`, `test_bravura_optional_glyphs`, `test_leland_optional_glyphs` |

### Esiti sui dati reali

SMuFL 1.4: 2932 glifi, 85 classi, 131 intervalli, 0 errori, 1 avviso (U+1D1B9
alternativo di due glifi). Bravura: 527/528 opzionali (`caesuraSingleStroke` ora
standard, ignorato), 8 nomi `tuplet*` non dichiarati. Leland: 1 opzionale, 66 nomi
usati ma né standard 1.4 né dichiarati.

### Decisioni / ADR

1. Dati SMuFL e due fixture di metadata **versionati** in `data/` (prima solo in
   `.cache/`): servono test offline da un clone pulito; licenze FSA e OFL lo
   consentono; attribuzioni e testi di licenza inclusi.
2. Fetch in `tools/` (curl, HTTPS, nessuna shell), mai dentro il core e mai in
   scrittura su `data/`.
3. Glifi opzionali in uno spazio dei nomi separato; lo standard vince sui conflitti.
4. ADR-0003 corretta su due presupposti smentiti (nomi; `unicodedata` assente nel
   Python di LilyPond). Nessuna nuova ADR.
5. Uscita della build in formato provvisorio `smufl-registry-draft` v0, non
   versionata nel repository: il contratto IR è 02.03.

### Rischi e limitazioni

- Python 3.10 e 3.11 non disponibili sull'host: minimo dichiarato non provato
  (provati 3.12, 3.13, 3.14). Solo macOS.
- Metadata di Petaluma ed Ekmelos non versionati (licenza dei metadata Ekmelos
  non verificata); validazione completa dei metadata rinviata a 02.02.
- I nomi `undeclared-glyph` di Leland/Bravura sembrano di versioni SMuFL successive
  alla 1.4: non verificato; la baseline resta 1.4.
- Il formato profilo v1 deve ancora rappresentare nomi che iniziano con cifra e
  nomi non ASCII (ADR-0003).
- Bravura metadata (1,2 MiB) aumenta il repository; accettato come fixture reale.

### Gate residuo della fase 02

02.02 (parser e validazione dei metadata) e 02.03 (IR versionato, serializzazione,
golden fixture). Poi gate: core testabile offline, fixture reali con licenze, unit test verdi.

### Prossimo task autorizzato

02.02 — Parser e validazione, solo su richiesta esplicita. Non avviato.

## Fase 02 / task 02.02 — Parser e validazione (2026-12-14)

- **Revisione iniziale/finale:** `1cc5e53` (fine 02.01, branch `task/02.01-registry`) /
  commit sul branch `task/02.02-parser`, non pubblicato. 02.01 non è ancora integrato in `main`.
- **Stato del task:** PASS. La fase 02 **non** è PASS: resta 02.03.
- **Prerequisito:** 02.01 PASS. `git status` pulito all'avvio.
- **Documento:** [02.02-parser](contract/02.02-parser.md) (interfaccia, schema, modello, policy, limiti).

### File

- Creati: `src/smufl_core/metadata.py`, `tests/test_core_metadata.py`,
  `data/fonts/petaluma/` (metadata + `OFL.txt`), `docs/implementation/contract/02.02-parser.md`.
- Modificati: `src/smufl_core/registry.py` (glifi impliciti, controllo dei codepoint
  condiviso, `font_glyphs(check_undeclared=…)`), `build.py` (`load_font_metadata`),
  `__main__.py` (`font` usa il parser, nuovo comando `metadata`),
  `data/fonts/manifest.json` (Petaluma), `tests/test_core_manifest.py`,
  `docs/implementation/adr/ADR-0003-pipeline-dati.md` (correzioni 3–4),
  `docs/implementation/contract/02.01-registro.md`, questo registro.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| parser su Bravura (prima versione) | — | `ok` falso per 9 errori: nomi `tuplet*` di SMuFL successivo e `caesuraSingleStroke` standard in 1.4; riclassificati come avvisi con voce esclusa (sfasamento di versione, non dato malformato) |
| `python3 -m unittest tests.test_core_metadata` (prima esecuzione) | 1 | 1 aspettativa sbagliata nel test (nuovo nome su codepoint già usato = `duplicate-codepoint`, non `inconsistent-codepoint`); corretto il test, non il codice |
| `smufl_core metadata` su Petaluma ed Ekmelos di `.cache/` (prima versione) | 1 / 1 | Petaluma: 4 `invalid-name` (nomi con punto); Ekmelos: 6 `value-out-of-range` (graffe a 64,032–80,032 sp). Nomi di produzione → avviso; limite 64 → 256 sp (ADR-0003, correzione 3) |
| `curl -L` di `redist/OFL.txt` di Petaluma (commit `95d295f7`) | 0 | 200, SHA-256 uguale alla copia di 01.02; `OFL.txt` alla radice: 404 |
| `smufl_core font bravura` / `leland` / `petaluma` | 0 / 0 / 0 | tutti `OK`, solo avvisi (vedi documento) |
| `smufl_core metadata` Ekmelos (`.cache/`) | 0 | `OK`, 813 + 77 avvisi |
| `smufl_core metadata` file con bbox invertito / file inesistente | 1 / 1 | `bbox-unordered` con puntatore; `unreadable-file` |
| `python3 tools/smufl_fetch.py --dest <scratch>` | 0 | 10 file, hash e contenuto uguali alle copie versionate |
| `smufl_core verify` | 0 | 3 + 6 file |
| `smufl_core build --out …` | 0 | sha256 `4e9474720d1c1aa5c82a292ead7ff68371be2dfeaf6adedd83ecfd5385d1b387`, invariato rispetto a 02.01 |
| `python3 -m unittest discover -s tests` con Python 3.13.0, 3.12.11, 3.14.3 (LilyPond 2.26.0 e 2.27.6) | 0 | 103 test, 103 OK, 0 saltati (82 precedenti + 21 nuovi) |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 differenze |

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Unit test validi | `ValidTest` (documento completo, assente ≠ zero, versione numero/stringa), `RealFixtureTest` (Bravura, Leland, Petaluma) |
| Incompleti | `test_missing_mandatory`, `test_incomplete_entries` |
| Malformati | `test_wrong_types` (20 casi), `test_root_and_json_errors`, `test_bbox_unordered_and_out_of_range`, `test_references`, `test_duplicates` |
| Oversized | `test_oversized_inputs` (file, profondità, stringhe, ancore, componenti), `test_section_entry_limit` |
| Numeri non finiti | `test_non_finite_numbers` (NaN, ±Infinity, 1e999, -1e400), `test_non_finite_via_parse_document` |
| Errori strutturati con posizione/campo | ogni test confronta `(code, pointer)`; `Diagnostic` con `source`, `pointer` JSON, `severity` |
| Nessun crash | `NoCrashTest`: 150 mutazioni di byte e 400 mutazioni strutturali, seme fisso; `parse` restituisce sempre un `Result` |
| Nessun eval | test AST di 02.01 esteso automaticamente a `metadata.py`; parsing solo `json` |

### Decisioni / ADR

1. Gravità: errore per dati malformati o autocontraddittori; avviso con voce
   esclusa per sfasamenti rispetto a SMuFL 1.4. Senza questa distinzione nessuno
   dei tre font Steinberg/MuseScore sarebbe utilizzabile.
2. Campi sconosciuti conservati (sezioni, `engravingDefaults`, ancore, tipi di set)
   o ignorati (record a forma fissa), sempre con avviso.
3. Glifi impliciti dichiarati da alternative/legature/set, separati dagli opzionali.
4. ADR-0003 corretta: limite coordinate 256 sp; nomi di produzione esclusi.
5. Petaluma versionato come terzo fixture (OFL); Ekmelos no (licenza dei metadata non verificata).

### Rischi e limitazioni

- `undeclared-glyph` conserva i dati di glifi non risolvibili: l'IR (02.03) deve
  decidere se esportarli.
- Un componente di legatura dichiarato solo in un set non è risolto (ordine fisso
  alternative → legature → set): nessun caso nei font reali.
- Le ancore "quantità" della specifica (`stemUpNW`, `stemDownSW`, `nominalWidth`)
  sono coppie [x, y] in tutti i font reali e sono trattate così.
- Python 3.10/3.11 non provati; solo macOS.

### Gate residuo della fase 02

02.03 (IR versionato, serializzazione deterministica, golden fixture, query).
Poi gate: core testabile offline, fixture reali con licenze, unit test verdi.

### Prossimo task autorizzato

02.03 — Contratto IR e serializzazione, solo su richiesta esplicita. Non avviato.

## Fase 02 / task 02.03 — Contratto IR e serializzazione (2026-12-14)

- **Revisione iniziale/finale:** `35f1795` (fine 02.02, branch `task/02.02-parser`) /
  commit sul branch `task/02.03-ir` (creato da `35f1795`), non pubblicato. 02.01–02.02 non sono ancora integrati in `main`.
- **Stato del task:** PASS. La fase 02 **non** è marcata PASS qui: il gate di fase va
  applicato a parte (vedi "Gate residuo").
- **Prerequisito:** 02.02 PASS. `git status` pulito all'avvio; 103 test verdi prima di iniziare.
- **Documenti:** [02.03-ir](contract/02.03-ir.md) (contratto, schema, provenienza,
  versioni, valutazione C++/Scheme), [02.03-ir-schema.json](contract/02.03-ir-schema.json)
  (generato).

### File

- Creati: `src/smufl_core/ir.py`, `src/smufl_core/query.py`, `tools/ir_golden.py`,
  `tests/test_core_ir.py`, `tests/test_core_query.py`, `tests/golden/ir/`
  (`synthetic_metadata.json`, `synthetic.ir.json`, `digests.json`),
  `docs/implementation/contract/02.03-ir.md`, `docs/implementation/contract/02.03-ir-schema.json`.
- Modificati: `src/smufl_core/build.py` (la build scrive il catalogo IR; writer del
  draft congelato in `serialize_draft0`; `load_catalog`, `font_ir`, `font_ir_from_file`,
  `write_atomic`), `__main__.py` (`ir-font`, `ir-check`, `ir-schema`, `query`),
  `__init__.py` (versione 0.2.0), `metadata.py` (`source_keys`), `registry.py`
  (`declared_at`; alternativi condivisi in ordine di codepoint), `tests/test_core_build.py`
  (attese sul nuovo formato), `adr/ADR-0003-pipeline-dati.md` (sezione 02.03),
  `contract/02.01-registro.md`, `contract/02.02-parser.md`, questo registro.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare) | 0 | 103 test OK |
| `smufl_core build` (codice di 02.02, prima delle modifiche) | 0 | draft 739170 byte, sha256 `4e9474…d1b387` (uguale a 02.01) |
| round trip di catalogo e 3 font (script di prova) | — | modello e byte identici dopo la rilettura |
| `python3 -m unittest tests.test_core_ir` (prima esecuzione) | 1 | 2 errori, 2 fallimenti: il fuzz ha trovato un **crash** (`kind` non stringa → `TypeError` in `SCHEMAS.get`), corretto nel codice; 2 aspettative sbagliate nei test (mutazione nulla; IR in realtà valido con `versionType` stringa); documento non ancora scritto |
| idem (seconda esecuzione) | 1 | 1 aspettativa sbagliata: una `sourceKeys` coerente (U+E0A4 = `noteheadBlack`) è valida; il test ora usa una chiave che risolve a un altro glifo |
| `python3 -m unittest tests.test_core_query` (prima esecuzione) | 1 | 3 errori nel test: ordine dei context manager (`subTest` assorbiva l'eccezione); `tuplet0` è standard in 1.4 |
| `python3 tools/ir_golden.py check` / `update` / `check` | 1 / 0 / 0 | golden assenti → generate → OK; contenuto della golden sintetica controllato a mano |
| `python3 -m unittest discover -s tests` con Python 3.13.0, 3.12.11 e 3.14.3 (inclusi in LilyPond 2.26.0 e 2.27.6) | 0 | **150 test, 150 OK, 0 saltati** (103 precedenti + 47 nuovi) |
| `smufl_core build --out` (2 volte) | 0 / 0 | catalogo IR 526407 byte, sha256 `a266a55f6bb39968af3c8a35fcb28b188d44fcb98a06700ee2317c3bd867679e`, identici; 1 avviso |
| `smufl_core ir-font bravura` / `leland` / `petaluma` | 0 / 0 / 0 | 820372 / 104666 / 420230 byte; 47 / 50 / 13 avvisi registrati |
| `smufl_core ir-check` sui 3 IR / sul draft 0 / su un IR con `kind` alterato | 0 / 0 / 1 | OK / OK "migrated from smufl-registry-draft 0" / `ir-field` |
| `smufl_core query U+E0A4 --font leland`, `query U+1D1B9`, `query --class noteheadSetDefault`, `query nope` | 0 / 0 / 0 / 1 | JSON con kind, codepoint, classi, intervallo; 2 glifi su U+1D1B9; nome sconosciuto → exit 1 |
| `smufl_core verify` | 0 | 3 + 6 file |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 problemi |

Nessun download, nessuna rete, nessun font installato, nessun push. Nessun
artefatto visivo: il task non tocca l'incisione.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Round trip semantico | `RoundTripTest`: catalogo, Bravura, Leland, Petaluma e fixture sintetico → lettura → modello tipizzato uguale e byte uguali; modello uguale a quello del parser 02.02; JSON riformattato o riordinato → stesso IR; fuzz: ogni documento accettato è in forma normale |
| Ordine stabile | `OrderTest` (chiavi ordinate a ogni livello, liste in ordine semantico, ordine delle chiavi d'ingresso irrilevante); `DeterminismTest` (hash seed, locale, Python di LilyPond 2.26.0/2.27.6) |
| Golden fixture | `GoldenTest`: IR sintetico completo, digest di catalogo e 3 font, schema esportato; aggiornamento solo con `tools/ir_golden.py update` |
| Query nome/codepoint/classi | `tests/test_core_query.py`: nome, codepoint int/`U+XXXX`, alternativi condivisi, classi multiple, intervalli; nel font: standard/optional/implicit/undeclared, membri di classe con glifi del font, metriche assenti = `None` |
| Compatibilità e migrazioni esplicitate | `formatVersion [major, minor]`, regole in 02.03-ir.md; `VersioningTest`: major sconosciuta rifiutata, minor più recente letta con avvisi, campo sconosciuto = errore, migrazione draft 0 senza perdite (SHA-256 del writer congelato invariato), draft rotti rifiutati |
| Provenienza per campo, assenza ≠ zero, staff space nativi | `ProvenanceTest`, `AbsenceAndUnitsTest` (i puntatori ritrovano ogni bbox/ancora/default nei file versionati; `-0.0` e `0.4000000000000001` conservati) |
| Diagnostica | `ValidationTest`: schema, regole semantiche di 02.01/02.02, legame al catalogo, forma normale, limiti del loader; `NoCrashTest` (400 mutazioni strutturali, 150 di byte, seme fisso) |

### Decisioni / ADR

1. L'IR conserva la **forma SMuFL** delle sezioni e si rilegge con il registro e il
   parser esistenti: nessuna regola duplicata. Accettazione solo in **forma normale**.
2. Provenienza **derivata** dalla posizione (più `sourceKeys`, `declaredAt`,
   `versionType`), non ripetuta per valore: esatta e compatta.
3. Glifi `undeclared` **esportati** con i loro dati, `kind = "undeclared"`, non
   risolvibili per codepoint (chiude il rischio aperto da 02.02).
4. Font legati al catalogo per hash dei tre file SMuFL, non dei byte del catalogo.
5. Valutazione C++/Scheme: profilo come proiezione dell'IR, letto con `read`;
   validazione del profilo da scrivere una volta in Scheme, guidata da uno schema
   esportato come dato. Registrata in ADR-0003 (sezione 02.03); nessuna nuova ADR,
   nessuna implementazione di fase 04.
6. Cambi al modello di 02.01/02.02 (additivi più l'ordine di `by_alternate`) elencati
   nel contratto, sezione "Versioni, compatibilità e migrazioni".

### Rischi e limitazioni

- Il formato IR è nuovo: nessun consumatore oltre al core; la sua adeguatezza per il
  profilo si verifica in fase 04.
- Lo schema esportato usa espressioni regolari Python (`\w` Unicode per classi e
  intervalli): un consumatore in altro linguaggio deve rispettarne la semantica.
- `sources.*.path` di un file arbitrario è il solo nome base: due file omonimi si
  distinguono solo per SHA-256.
- Python 3.10/3.11 non provati; solo macOS (x86_64 per i Python di LilyPond).

### Gate residuo della fase 02

I tre task (02.01, 02.02, 02.03) sono PASS. Il gate di fase ("core testabile
offline, fixture reali con licenze e unit test verdi") va applicato e registrato
esplicitamente, con eventuale revisione umana come per GATE-01, prima di marcare la
fase 02 PASS. Integrazione in `main` dei branch 02.01–02.03 da autorizzare.

### Prossimo task autorizzato

Nessuno in automatico: gate della fase 02, poi 03.01 solo su richiesta esplicita.

## Fase 02 / GATE-02 — Consolidamento, validazione e integrazione dello SMuFL Core (2026-12-14)

- **Origine:** revisione di fase, esito PARZIALE sulla revisione
  `ba8e7d1658ee0b7a8f6297f5787cc3aa5d72db89` (`task/02.03-ir`).
- **Revisione verificata:** `097499b` (codice, test, CI). Il commit GATE-02 che segue
  modifica solo Markdown.
- **Stato della fase 02: PASS.** Tutti i criteri obbligatori sono soddisfatti (sotto).
  La fase 03 **non** è avviata.
- I tre task non sono stati reimplementati; il formato `smufl-ir` 1.0 non cambia.

### Commit

| Commit | Contenuto |
|---|---|
| `78c7dae` | correzioni 2.1–2.4 del core e del fetcher, 30 test nuovi (`tests/test_core_hardening.py`) |
| `ffa836c` | lettura dei file di testo in UTF-8 esplicito in test e strumenti (Windows) |
| `097499b` | workflow CI `core`, `.gitattributes` (checkout byte-esatto), test LilyPond obbligatori con `SMUFL_REQUIRE_LILYPOND=1` |

### Criticità corrette

| Area | Difetto dimostrato | Correzione |
|---|---|---|
| 2.1 letture | `read_bytes()` senza limite prima di controllare la dimensione (manifest, metadata, IR, fixture); FIFO/dispositivi aperti (blocco o lettura infinita) | `safejson.read_bounded`: `stat` prima di aprire, solo file regolari, `fstat` dopo l'apertura, al più limite + 1 byte; fixture lette con limite = dimensione del manifest, sugli stessi byte del controllo SHA-256 |
| 2.1 CLI | traceback per file assenti, directory, `--out` non scrivibile, id di font ignoto, codepoint malformato, IR di tipo sbagliato | diagnostiche strutturate (exit 1) o errori d'uso (exit 2), mai traceback; nessun file scritto in caso d'errore |
| 2.2 manifest | `KeyError` se mancano gli id `glyphnames`/`classes`/`ranges`; `TypeError` con `kind` non stringa; `references` usate dal fetcher non validate; `schemaVersion: true` accettato; percorsi duplicati per maiuscole; link simbolici seguiti | id obbligatori e unici, `references` validate (id, URL https, SHA-256, dimensione), `schemaVersion` intero, `duplicate-path` senza distinzione di maiuscole, link e loop rifiutati (`unsafe-path`) |
| 2.2 coerenza | nome e versione del font nei metadata non confrontati col manifest | `manifest-mismatch` in `load_font`, `load_font_metadata`, `font_ir` |
| 2.2 fetcher | destinazioni non controllate (anche dentro `data/`), file `.part` parziali lasciati, traceback se `curl` fallisce | destinazioni confinate in `--dest`, `data/` rifiutata (exit 2), temporaneo esclusivo rimosso in ogni caso, `FetchError` |
| 2.3 Unicode | surrogati UTF-16 isolati (anche escape JSON) accettati in valori e chiavi; non codificabili in UTF-8 all'uscita | `invalid-unicode` fatale con JSON Pointer stampabile, anche in chiavi duplicate e valori sovrascritti; coppie valide conservate; nessuna dipendenza da `unicodedata` |
| 2.4 scritture | temporaneo `<out>.tmp` prevedibile (un link in quel nome veniva seguito), non rimosso in caso d'errore; scrittura possibile dentro `data/` | `mkstemp` nella directory di destinazione, `os.replace`, pulizia, `unsafe-output`/`unwritable-output` |
| 2.4 schema/lettore | la CLI poteva scrivere un IR che il lettore rifiuta (es. > 256 `engravingDefaults`, ammessi dal parser 02.02) | `ir.serialize_checked`: rilettura prima della scrittura; limiti dell'IR 1.0 invariati |
| 2.4 provenienza | indice di un membro di classe calcolato sulla lista depurata dai duplicati, non sulla sorgente | indice ricostruito dagli avvisi `duplicate-class-member` registrati |
| portabilità | `read_text()` senza codifica: cp1252 su Windows | `encoding="utf-8"` ovunque; `.gitattributes` `* -text` |

Verificati senza difetti: determinismo (seed di hash, piattaforme), assenza di
accesso implicito alla rete nel core (test AST invariato), migrazione
`smufl-registry-draft` 0 → 1.0, integrità del binding font–catalogo.

### Comandi eseguiti (locale, macOS arm64, Python 3.13.0)

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests -v` | 0 | 180 test: 180 OK, 0 falliti, 0 saltati (150 precedenti + 30 nuovi) |
| `PYTHONPATH=src python3 -m smufl_core verify` | 0 | manifest SMuFL 3 file OK, font 6 file OK |
| `PYTHONPATH=src python3 -m smufl_core build --out /tmp/catalog.ir.json` | 0 | 526407 byte, sha256 `a266a55f…679e`, 1 avviso |
| `python3 tools/ir_golden.py check` | 0 | goldens OK (non modificati) |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 differenze |
| `ir-font {bravura,leland,petaluma}` + `ir-check` | 0 | vedi hash; rilettura OK |
| `SMUFL_REQUIRE_LILYPOND=1 python3 -m unittest` (4 test dei binari) | 0 | 4 OK, include Python di LilyPond 3.14.3 |
| clone pulito senza `.cache`, offline: unittest, `verify`, `build`, golden | 0 | 180 test: 173 OK, 7 saltati con motivo; catalogo identico |
| `python3 tools/smufl_fetch.py --dest <scratch>` | 0 | 10 file OK (rete: GitHub, unico accesso dichiarato) |
| `python3 tools/smufl_fetch.py --dest data/tmp` | 2 | rifiutato, nulla scritto |

I 7 test saltati nel clone pulito e in CI: 4 richiedono i binari LilyPond
(`LiveSmoke` ×2, `LilyPondPythonTest`, `test_bundled_lilypond_python`), eseguiti
obbligatoriamente nel job `lilypond`; 3 richiedono i cloni sorgente dell'audit della
fase 01 (`CallGraph`, `PinnedSources`, `SourceClones`), eseguiti in locale.

### Artefatti (identici in locale e su tutte le 15 combinazioni della CI)

| Artefatto | Byte | SHA-256 | Avvisi |
|---|---|---|---|
| catalogo IR | 526407 | `a266a55f6bb39968af3c8a35fcb28b188d44fcb98a06700ee2317c3bd867679e` | 1 |
| Bravura IR | 820372 | `a572667162fe1902afb672394b1794a0a1dc17c8fb274b6f75e2bf573190931f` | 47 |
| Leland IR | 104666 | `168a177511b7858b100a8e8c0c7e8183b1107f47d9a5a71bc8d775b7c7b264c4` | 50 |
| Petaluma IR | 420230 | `fec30fe6e405f75e17485bdfa50c7fdbd05758bace778527a2da6a353f51f8e8` | 13 |

Golden fixture, digest (`tests/golden/ir/digests.json`) e schema esportato
(`02.03-ir-schema.json`) invariati.

### CI (`.github/workflows/core.yml`, run 49274366055 su `097499b`)

- Action ufficiali fissate al commit dei tag, firma verificata:
  `actions/checkout` v7.0.1 `3d3c42e5…`, `actions/setup-python` v7.1.0 `6d4fd22b…`.
  `permissions: contents: read`, `persist-credentials: false`, timeout 20/45 min.
- **Job `core`**: Ubuntu 24.04, macOS 15 (arm64), Windows 2025 × Python 3.10, 3.11,
  3.12, 3.13, 3.14 = 15 job, tutti **success**: 180 test, 0 falliti, 7 saltati
  ciascuno; `verify`, build offline del catalogo, IR dei tre font riletti, golden,
  schema esportato identico, riproducibilità con `PYTHONHASHSEED` 0 e 4242, 4 digest
  identici ai registrati.
- **Job `lilypond`** (macOS 15 Intel, `SMUFL_REQUIRE_LILYPOND=1`): binari 2.26.0 e
  2.27.6 scaricati e verificati per SHA-256; 4 test, 4 OK, incluso il re-render dei
  24 output della baseline. Un binario mancante qui fallisce, non salta.
- Tentativo 1: 13 job success, 3 job macOS arm64 (3.12, 3.13, 3.14) **cancellati da
  GitHub senza essere avviati** ("not acquired by Runner … capacity constraints").
  Tentativo 2 (`gh run rerun --failed`, stesso commit): i 3 job success. Run
  conclusa **success**, 16/16.

### Riduzione della matrice macOS (dopo l'integrazione)

Sul commit `e40556c` (solo Markdown) GitHub ha cancellato prima dell'avvio altri 2
job macOS arm64 (run 49279595407, verde al tentativo 2), e nella prima run su `main`
(49282664600) 2 job macOS sono rimasti in coda. In tutto 5 job cancellati o bloccati
in 3 run, nessuno per un errore: la matrice a 5 job macOS rende ogni run dipendente
dalla capacità dei runner arm64 di GitHub.

Decisione: il job `core` su macOS esegue solo **Python 3.10 e 3.14** (estremi
dell'intervallo dichiarato); Ubuntu e Windows restano su tutte e cinque le versioni.
Ogni sistema e ogni versione restano verificati; si perdono le combinazioni macOS ×
3.11–3.13, già risultate verdi in run 49274366055 e 49279595407. Il job `lilypond`
(macOS Intel) resta invariato. 12 job `core` + 1 `lilypond` = 13 job per run;
run 49284533447 su `f0e0c6e`: 13/13 success al primo tentativo.

### Job macOS del core su runner Intel

Anche con 2 job, sulla run di `main` (49285516505, `c58ec30`) GitHub ha cancellato i
due job macOS arm64 dopo 15 minuti in coda (12:24–12:39 UTC, stessa annotazione);
11/13 success, rilanciati. Il job `lilypond` su `macos-15-intel` è invece partito
entro 5 secondi in tutte le run.

Decisione: il job `core` su macOS usa `macos-15-intel` (Python 3.10 e 3.14), come il
job `lilypond`. Il core è Python della sola libreria standard; su macOS arm64 resta
verificato dalle esecuzioni locali (macOS arm64, Python 3.13.0 e Python di LilyPond
3.14.3) e dalle run CI 49274366055 e 49279595407 (`macos-15` arm64 × 3.10–3.14, tutte
success). La CI non verifica più arm64 a ogni commit: rischio registrato sotto.

### Criteri

| Criterio | Esito |
|---|---|
| 150 test precedenti verdi, nuovi test verdi | sì: 180/180 in locale, 180 (7 saltati con motivo) in 15 job CI |
| nessuna regressione sui 24 artefatti della baseline | sì: locale e job `lilypond` |
| hash golden invariati | sì |
| funziona offline da checkout pulito | sì |
| input invalidi → diagnostiche controllate | sì (test di regressione anche CLI) |
| nessuna regressione dei contratti 02.01/02.02/02.03 | sì; contratti aggiornati con sezione "Correzioni del GATE-02" |
| CI verde | sì (run 49274366055, tentativo 2) |
| test, baseline, golden non modificati per ottenere esiti positivi | sì: i test esistenti cambiano solo per la codifica UTF-8 e per rendere obbligatori i test LilyPond sotto `SMUFL_REQUIRE_LILYPOND=1` |

### Rischi residui

- **Capacità dei runner macOS arm64 di GitHub:** job cancellati in coda prima
  dell'avvio, anche con 2 job. Risolto spostando i job macOS su `macos-15-intel`
  (sopra). Rischio residuo: la CI non verifica più macOS arm64 a ogni commit
  (verificato in locale e nelle run del GATE-02); un nuovo tentativo
  (`gh run rerun --failed`) resta la risposta a cancellazioni future, mai una
  modifica del codice.
- **Binari LilyPond solo darwin-x86_64** (`baseline/pins.json`): il job `lilypond`
  usa macOS Intel; su arm64 serve Rosetta. Linux/Windows per l'adapter restano da
  dichiarare (fase 11); la CI del core su quei sistemi non estende quel supporto.
- `baseline.py verify` confronta output che dipendono dai font dell'host: stabile su
  questa macchina e su `macos-15-intel`, non garantito altrove.
- Il fetcher (rete) è verificato una volta in locale; non gira in CI (dati versionati).
- I limiti dell'IR 1.0 restano più stretti di quelli del parser 02.02: il caso è
  rifiutato prima della scrittura, non supportato. Modificarlo è materia di un IR 1.1.
- Non eseguito: Python 3.10 e 3.11 in locale (assenti; verificati solo in CI).

### Riserve del GATE-01 (invariate)

- ADR-0003 con riserve: schema completo e limiti di risorse del formato v1 entro la fase 04.
- ADR-0005 provvisoria; **la build di LilyPond da sorgente è prerequisito bloccante
  della fase 09.**

### Integrazione

`main` (`ba67d04`) è antenato della punta di `task/02.03-ir`: integrazione con
`git merge --ff-only` e `git push`, senza force push né reset. L'esito della CI su
`main` è riportato nel riepilogo del gate.

### Prossimo task autorizzato

03.01, solo su richiesta esplicita. Non avviato.

## Fase 03 / task 03.01 — Inventario richieste LilyPond (2026-12-14)

- **Revisione iniziale/finale:** `9b5ad22` su `main` / commit `e12f1e7`, `45d23fa` e
  questo registro sul branch `task/03.01-inventory`, non pubblicato.
- **Stato del task:** PASS. La fase 03 **non** è PASS: restano 03.02 e 03.03.
- **Prerequisiti:** fasi 01 e 02 PASS (GATE-01, GATE-02). `git status` pulito
  all'avvio; nessuna istruzione locale nuova; 180 test verdi prima di iniziare.
- **Documento:** [03.01-inventario](contract/03.01-inventario.md) (input, metodo,
  denominatore, risultati, limiti).

### File

- Creati: `src/smufl_core/otf.py`, `tools/lily_inventory.py`,
  `data/mapping/lilypond-requests.json` (catalogo curato),
  `data/mapping/lilypond-inventory.json` (generato), `tests/test_core_otf.py`,
  `tests/test_lily_inventory.py`, `docs/implementation/contract/03.01-inventario.md`.
- Modificati: questo registro. Nessuna modifica a codice, dati o test delle fasi 01–02.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare) | 0 | 180 test OK |
| fontTools 4.55.3 (solo esplorazione e oracolo, non dipendenza) su `emmentaler-*.otf` | — | 664 glifi in 2.26.0, 668 in 2.27.6; 8 design size con lo stesso insieme di nomi; GSUB `cv47`, `dlig`, `ss01`, `tnum` |
| confronto `otf.read` / fontTools su 74 font di `.cache` (Emmentaler, font di testo, SMuFL) | — | nomi e `cmap` identici su tutti; Petaluma: un tag di feature nullo → ora avviso `invalid-feature-tag` |
| `tools/lily_inventory.py generate` (prima esecuzione) | 1 | 76 letterali non coperti: parole isolate (`"ties"`, `"scripts"`, `"brace"` …) → regola ristretta a `<famiglia>.`/`~`; chiavi senza glifo in `c0-pitch-alist` e nella tabella turca → `dead-reference`; ancora di `flag-styles` non univoca → corretta |
| idem (esecuzioni 2–4) | 1 | 11, poi 2 glifi `scripts.*` senza famiglia: comandi gregoriani definiti fuori da `script-init.ly`, spaziatura `("espr" .  "espr")` → lettura corretta; glifi senza comando documentato → regole esplicite con nota |
| idem (esecuzione 5) | 0 | ma `noteheads.sflexa` "mancante": `"flexa"` è un segnale per la flexa geometrica → esclusione dichiarata nel catalogo |
| ispezione dell'uscita | — | via testo con `cmap` completa: Emmentaler mappa ogni glifo in area privata → testo utente limitato ai codepoint fuori PUA; `\musicglyph` registrato una volta (`universalRequests`), non su ogni glifo; una frase non verificata in due `openReason` rimossa |
| `python3 tools/lily_inventory.py generate` (finale) / `check` | 0 / 0 | 575980 byte, sha256 `0abdfadef0c9db86a4be7ad2582531218f91a747627475f0317dc32f87d2e5cd`, identico |
| `generate` con `PYTHONHASHSEED` 0 e 4242 (test) | 0 | byte identici |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: `unittest tests.test_core_otf tests.test_lily_inventory`; `lily_inventory.py check` | 0 / 0 | 26 test, 25 OK, 1 saltato (fontTools assente); inventario identico |
| `python3 -m unittest discover -s tests -v` (Python 3.13.0) | 0 | **206 test, 206 OK, 0 saltati** (180 precedenti + 26 nuovi) |
| clone pulito del branch senza `.cache`: unittest; `lily_inventory.py check` | 0 / 3 | 206 test: 194 OK, 12 saltati con motivo (7 precedenti + 5 nuovi: oracolo fontTools, 4 di rigenerazione); `check` → "unavailable", exit 3 come documentato |
| `python3 tools/baseline.py verify` | 0 | 24 output confrontati, 0 problemi |
| `PYTHONPATH=src python3 -m smufl_core verify`; `tools/ir_golden.py check` | 0 / 0 | 3 + 6 file OK; golden OK |

Nessun download, nessun font installato o versionato, nessun push. Nessun
artefatto visivo: il task non disegna nulla.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Inventario riproducibile | input fissati per commit (HEAD verificato, working tree pulito) e SHA-256 dei font; `check` byte per byte; indipendente dal seed di hash e dall'interprete (Python di LilyPond); catalogo legato per SHA-256 (`test_header_and_catalog_binding`) |
| Nomi realmente presenti nei font e nei call site | glifi dal `charset` CFF dei font dei binari fissati; letterali da tutti i file `lily/`, `scm/`, `ly/` dell'ambito; ogni letterale con aspetto di nome coperto o la generazione fallisce (`test_uncovered_literal_is_reported`, `test_stale_catalog_is_reported`) |
| Statiche / dinamiche / varianti di dimensione / geometrici distinti | `requests[].origin`/`kind` (statiche da scansione, 30 siti dinamici e testuali del catalogo), domini `values`/`extract`/`pattern`/`any`/`text`; varianti: 8 design size, serie `brace` (576), `_change` (da `Clef::calc_glyph_name`), GSUB; 26 elementi geometrici con funzione d'origine verificata |
| Catalogo per famiglia | 9 famiglie (teste, code, chiavi, alterazioni, pause, articolazioni, dinamiche, ornamenti, simboli speciali), tutte non vuote; regole ordinate, nessun ripiego implicito (`test_every_family_catalogued`) |
| Font/revisione, origine, contesti | `versions.*.fonts` (file, SHA-256, glifi), commit e pacchetto; righe per versione; contesto = definizione contenitore o contesti del catalogo |
| Denominatore di copertura | **690** (2.26.0) = 663 glifi + 1 serie + 26 geometrici; **694** (2.27.6) = 667 + 1 + 26; `test_denominator` |
| Lista richieste dinamiche non risolte | `unresolved`: 22 siti a dominio aperto (per versione, con motivo), 7 riferimenti morti; nessun glifo richiesto mancante oltre a questi (`test_unresolved_list`) |
| Nessun mapping dedotto dal solo nome | nessun nome SMuFL 1.4 tra glifi e risolti, nessuna chiave `smufl`/`mapping`/`target` (`test_no_smufl_mapping`); famiglie e varianti da evidenze del sorgente o del font, ognuna con nota |

### Risultati principali

1. Raggiungibilità in 2.27.6: 110 static, 145 enumerated, 339 pattern, 56 text, 17 solo
   `\musicglyph` (2.26.0: 96 / 145 / 340 / 55 / 27).
2. 476 glifi cambiano codepoint PUA tra 2.26.0 e 2.27.6: il codepoint di Emmentaler
   non è una chiave per il mapping.
3. 7 riferimenti morti nei sorgenti di LilyPond (`clefs.petrucci.f2…f5/g1/g2` in
   `c0-pitch-alist`, `accidentals.slashslashslash.stemstem` nella tabella turca).
4. Teste Medicaea e Hufnagel, `pedal.P/e/d/M`, 4 glifi `accordion.*` e 2 script
   antichi non hanno richieste interne.

### Decisioni / ADR

1. Inventario e catalogo in `data/mapping/` (ADR-0002: dati della fase 03). Il file
   generato è versionato con un test che lo rigenera e confronta byte per byte, come
   ADR-0002 richiede per i file generati.
2. Lettore OTF nel core (`smufl_core.otf`) e non in `tools/`: legge input non fidati
   e servirà alla verifica contro la `cmap` (03.03, fase 04). Sola libreria standard
   (ADR-0006); fontTools solo come oracolo opzionale nei test.
3. Domini aperti dichiarati, non chiusi a forza: 03.02 deve gestire per costruzione
   (direzione, durata, stile) i siti `pattern`, come chiede il macro-prompt.
4. Nessuna nuova ADR.

### Rischi e limitazioni

- La rigenerazione richiede i cloni sorgente in `.cache`: in CI i 4 test di
  rigenerazione e l'oracolo fontTools sono saltati (come i 3 test dei cloni
  dell'audit già registrati in GATE-02); verificati solo in locale.
- Analisi statica: raggiungibile ≠ usato; i domini `pattern` sono limiti superiori;
  contesti del catalogo letti dal codice, non provati in esecuzione.
- I letterali statici includono chiavi di tabelle (padding, aggiustamenti).
- Lexer euristico (niente `#;`, stringhe grezze C++, `;` dentro Scheme in `.ly`):
  un caso non gestito produce un letterale non coperto, non un'omissione silenziosa.
- Famiglie degli script dalla documentazione inglese della stessa revisione.
- Solo font dei pacchetti `darwin-x86_64`; 2.24 non valutato; solo macOS.

### Integrazione e CI

`main` (`9b5ad22`) era antenato della punta di `task/03.01-inventory`: integrazione con
`git merge --ff-only` e `git push` (`9b5ad22..3bfd49e`), senza force push né reset.
Run CI 49376994207 su `3bfd49e`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 206
test, 0 falliti, 12 saltati ciascuno, come nel clone pulito (i 5 nuovi saltati: oracolo
fontTools e 4 test di rigenerazione, senza sorgenti LilyPond né fontTools in CI). Job
`lilypond` (macOS 15 Intel, `SMUFL_REQUIRE_LILYPOND=1`): 4 test, 4 OK. Il commit che
registra questo esito modifica solo Markdown.

### Gate residuo della fase 03

03.02 (mapping semantico versionato con stati exact/contextual/composite/geometric/
fallback/unsupported e matrice per famiglia) e 03.03 (resolver, policy, report con
numeratore su questo denominatore). Poi gate: mapping verificato del corpus
essenziale, stato esplicito per tutti i 690/694 elementi inventariati.

### Prossimo task autorizzato

03.02 — Mapping semantico e strategie, solo su richiesta esplicita. Non avviato.

## Fase 03 / task 03.02 — Mapping semantico e strategie (2026-12-16)

- **Revisione iniziale/finale:** `3ee487e` su `main` / commit `51c8aec`, `db1202b`,
  `86d44d8` e questo registro sul branch `task/03.02-mapping`.
- **Stato del task:** PASS. La fase 03 **non** è PASS: resta 03.03.
- **Prerequisiti:** 03.01 PASS con CI verde su `3bfd49e`. `git status` pulito
  all'avvio; 206 test verdi prima di iniziare.
- **Documento:** [03.02-mapping](contract/03.02-mapping.md) (dimensioni, stati,
  contesto, matrice, scarti, limiti).

### File

- Creati: `src/smufl_core/mapping.py`, `tools/smufl_mapping.py`, `tools/cff_outline.py`,
  `data/mapping/smufl-rules.json` (curato), `data/mapping/emmentaler-metrics.json` e
  `data/mapping/lilypond-smufl.json` (generati), `tests/test_smufl_mapping.py`,
  `docs/implementation/contract/03.02-mapping.md`,
  `docs/implementation/contract/03.02-confronto/` (8 tavole SVG).
- Modificati: `.github/workflows/core.yml` (passo `smufl_mapping.py check`), questo
  registro. Inventario e catalogo di 03.01 non toccati.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare) | 0 | 206 test OK |
| `cff_outline` contro fontTools (solo oracolo) su emmentaler-20 2.27.6, emmentaler-11 2.26.0, Bravura | — | 668 + 664 + 3715 glifi, 0 riquadri diversi |
| verifica dei riferimenti dei gruppi | — | 14 ancore ai sorgenti LilyPond inesistenti → corrette; ora verificate da un test |
| revisione a occhio delle tavole | — | 3 errori nelle regole, invisibili ai test: freccia di arpeggio in giù stampata all'insù (rotazione −90° → 90°); gambo di `noteheads.dM2` sul lato sbagliato; longhe delle ligature ridotte alla sola testa, cioè a una brevis (5 elementi → `mensuralWhiteLonga`, `mensuralBlackLonga` o ricetta con gambo) |
| `python3 -m unittest tests.test_smufl_mapping` (prima esecuzione) | 1 | `lookup` non trovava gli elementi geometrici con trattino (`percent-repeats` → `percentMrepeats`) → prima il nome esatto, poi la grafia di LilyPond; gli altri errori erano nei test o per il documento non ancora scritto |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6 (prima esecuzione) | 1 | `xml.sax.saxutils` richiede `_socket`, assente in quell'interprete → `html.escape` |
| `tools/smufl_mapping.py generate` (finale) / `check` | 0 / 0 | 330927 byte, sha256 `baea052dca56dff7032d90ba49fa848e4c7c7de5c0f81cd8c031c2a1b252f4f3`, identico |
| `tools/smufl_mapping.py metrics --check` / `sheets --check` | 0 / 0 | misure e 8 tavole identiche |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6 (finale): `unittest tests.test_smufl_mapping`; `check`; `metrics --check`; `sheets --check` | 0 | 57 test, 56 OK, 1 saltato (fontTools assente); file identici |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **263 test, 263 OK, 0 saltati** (206 precedenti + 57 nuovi) |
| clone pulito del branch senza `.cache`: unittest; `check`; `metrics --check`; `sheets --check` | 0 / 0 / 3 / 3 | 263 test: 247 OK, 16 saltati con motivo (12 precedenti + 4 nuovi); gli exit 3 sono "input fissati assenti", come documentato |
| `lily_inventory.py check`; `baseline.py verify`; `smufl_core verify`; `ir_golden.py check` | 0 | inventario identico (stesso sha256 di 03.01); 24 output, 0 problemi; 3 + 6 file OK; golden OK |

Nessun download, nessun font installato o versionato.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Stato per tutti i 690/694 elementi, denominatore invariato | `test_every_element_classified_once`, `test_denominator_is_the_inventory_one`, `test_denominator_cannot_be_reduced` |
| Equivalenza semantica, grafica e metrica distinte | campi `semantic`, `graphic`, `metric`; `test_metrics_do_not_decide_the_status`, `test_exact_does_not_claim_the_metrics` |
| Mapping non univoci | 131 elementi `contextual`; `ContextTest` (direzione, durata, stile, notazione, alterazioni, dimensione, ruolo, tecnica), `test_no_default_case` |
| Alias | `test_name_aliases` (`-` → `M`), `test_many_to_one`, `test_design_alternates_share_the_meaning` |
| Glifi mancanti | `unknown`, `unsupported`, `no-case`: `test_missing_elements`, `test_unsupported_and_geometric_never_give_a_glyph`, `test_dead_references_stay_outside` |
| Compositi | 24 ricette; `test_composites`, `test_composite_in_context` |
| Nessuna sostituzione silenziosa o semanticamente errata | un bersaglio è sempre `equivalent`; i 40 `fallback` e i 5 casi contestuali con disegno specchiato richiedono consenso e riportano la perdita; 105 candidati scartati con motivo; `test_semantically_wrong_neighbours`, `test_substitutes_need_consent_and_state_the_loss` |
| Giustificazione con la specifica | ogni gruppo ha `reason` e `specRefs` (SMuFL 1.4, commit fissato); `test_specification_references`, `test_lilypond_references` |
| Confronto visivo | 8 tavole; `test_sheets_show_every_non_trivial_pair` |
| Generazione deterministica | `test_table_is_current`, `test_hash_seed_independence`, `test_order_of_the_rules_does_not_matter` |
| Nessun codepoint fuori dai dati canonici | `test_names_only_no_codepoints` |
| Matrice per famiglia | `coverage.*.byFamily` nella tabella, `test_matrix_by_family`, `test_document_matrix` |

### Matrice (2.27.6; in 2.26.0 cambia solo `special`: 103 / 79 / 1 / 17 / 5 / 13 = 218, totale 690)

| Famiglia | exact | contextual | composite | geometric | fallback | unsupported | totale |
|---|---:|---:|---:|---:|---:|---:|---:|
| noteheads | 171 | 15 | 23 | 3 | 20 | 5 | 237 |
| flags | 34 | 0 | 0 | 1 | 0 | 24 | 59 |
| clefs | 23 | 19 | 0 | 0 | 14 | 2 | 58 |
| accidentals | 25 | 12 | 0 | 0 | 0 | 5 | 42 |
| rests | 34 | 0 | 0 | 1 | 1 | 0 | 36 |
| articulations | 6 | 4 | 0 | 0 | 0 | 0 | 10 |
| dynamics | 7 | 0 | 0 | 1 | 0 | 0 | 8 |
| ornaments | 20 | 1 | 0 | 1 | 0 | 0 | 22 |
| special | 106 | 80 | 1 | 17 | 5 | 13 | 222 |
| **totale** | 426 | 131 | 24 | 24 | 40 | 49 | 694 |

### Decisioni / ADR

1. Regole curate senza caratteri jolly e tabella generata, entrambe in `data/mapping/`
   (ADR-0003: fonte unica; ADR-0002: file generati versionati e confrontati).
2. La tabella contiene nomi, non codepoint; il lookup non ha casi predefiniti.
3. Le metriche sono misurate e riportate, mai usate per decidere lo stato.
4. Chiavi ridotte senza glifo SMuFL proprio: chiave intera × 0,8, come misurato in
   Emmentaler, e non i 2/3 suggeriti dalla specifica.
5. Nessuna nuova ADR.

### Rischi e limitazioni

- Il giudizio `graphic` è umano, dato da chi ha svolto il task su Bravura: non
  rivisto da un esperto di notazione antica, makam o shape-note. I 100 elementi
  `exact` con `graphic: same` non compaiono nelle tavole.
- La maggior parte delle coppie non è metricamente compatibile (Bravura: 42 compatibili,
  121 riposizionate, 601 di altra dimensione): il rendering dovrà usare le metriche SMuFL.
- Nessuna partitura compilata con i sostituti: la tabella non è ancora collegata a LilyPond.
- `custosRegister` non ha ancora una regola di calcolo: quei custodes restano Emmentaler.
- In CI sono saltati i 4 test che richiedono font, sorgenti, specifica o fontTools.

### Integrazione e CI

`main` (`3ee487e`) era antenato della punta di `task/03.02-mapping`: integrazione con
`git merge --ff-only` e `git push` (`3ee487e..a33c57c`), senza force push né reset.
Run CI 49779482368 su `a33c57c`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 263
test, 0 falliti, 16 saltati ciascuno, come nel clone pulito; tabella di mapping
rigenerata con byte identici in tutti e 12. Job `lilypond` (macOS 15 Intel): 4 test,
4 OK. Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 03

03.03 (resolver, politiche, report con numeratore su questo denominatore).

### Prossimo task autorizzato

03.03, solo su richiesta esplicita. Non avviato.

## Fase 03 / task 03.03 — Resolver e diagnosi copertura (2026-12-16)

- **Revisione iniziale/finale:** `e914146` su `main` / commit `5c3f1d9`, `b7be6e5`,
  `244e260`, `606a770` e questo registro sul branch `task/03.03-resolver`.
- **Stato del task:** PASS. Il gate di fase è nella voce GATE-03 che segue.
- **Prerequisiti:** 03.02 PASS con CI verde su `e914146`; `git status` pulito; 263 test
  verdi prima di iniziare.
- **Documento:** [03.03-resolver](contract/03.03-resolver.md).

### File

- Creati: `src/smufl_core/resolver.py`, `fontview.py`, `coverage.py`;
  `tools/smufl_coverage.py`, `tools/corpus_requests.py`; `corpus/essential/` (10 file) e
  `corpus/probe.ily`; `data/mapping/reference-cmaps.json` e `essential-requests.json`
  (generati); `tests/test_mapping_hardening.py`, `test_smufl_resolver.py`,
  `test_essential_corpus.py`; `contract/03.03-resolver.md`, `03.03-copertura/` (6 report),
  `03.03-corpus/essential.svg`.
- Modificati: `src/smufl_core/mapping.py`, `__main__.py` (comandi `resolve` e `coverage`),
  `tools/smufl_mapping.py`, `data/mapping/lilypond-smufl.json` (rigenerata),
  `tests/test_smufl_mapping.py`, `.github/workflows/core.yml`, contratti 01.03 e 03.02, ROADMAP,
  questo registro. Inventario, catalogo e regole curate non toccati.

### Consolidamento di `mapping.py` (prima del resolver)

| Area | Difetto dimostrato sul codice di 03.02 | Correzione |
|---|---|---|
| Ricette | accettate parti con `side: foo`, `length: -1` e simili | chiavi, tipi, valori e limiti per ogni parte e primitiva |
| Contesto | `targetHeight` −1, `NaN`, `"abc"` accettati | `check_context`: tipo e limiti di ogni sfaccettatura, `ContextError` |
| Input malformati | `TypeError`/`AttributeError` su gruppo non hashable, nomi non stringa, contesto non dizionario | `DataError` con codice e puntatore |
| `formatVersion` | accettati `[1]`, `[1,"x"]`, `[true,0]`, `[1,5]` | solo `[1, 1]`, interi veri |
| Copertura e intestazione | blocco `coverage` vuoto accettato | denominatori ricalcolati dagli elementi |

La tabella passa al formato 1.1 per il solo campo `origin`: tolto quello, i 694 elementi e
la copertura sono uguali a quelli di 03.02. 17 test di regressione, uno dei quali altera a
caso la tabella 250 volte.

**Due asserzioni esistenti cambiate di proposito:** durata `"0"` o `True` ora è un errore e
non `no-case`; `"4/12"` è rifiutata perché non ridotta (il test usa `"1/3"`). Nessun altro
test esistente è stato modificato.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| primo fuzz della tabella | 1 | 78 modifiche su 250 accettate: intestazione non controllata → aggiunti i controlli |
| `corpus_requests.py generate` (prime due esecuzioni) | 1 | un controllo di battuta errato in `07-…ly`; il grob `LeftEdge` senza regola (estensione senza inchiostro) → corretto il file, regola esplicita |
| `unittest tests.test_smufl_resolver tests.test_essential_corpus` (prime esecuzioni) | 1 | un difetto del codice: la sonda dava `IndexError` su una parentesi in più → `CorpusError`; gli altri errori erano nei test, tra cui il numero di glifi vuoti di Petaluma (31 nel registro, 6 tra i bersagli) |
| 12 mutazioni di resolver, vista del font e copertura, su una copia | — | 12 su 12 scoperte dai test |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **327 test, 327 OK, 0 saltati** (263 precedenti + 64 nuovi) |
| idem con `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6 | 0 / 0 | 326 test, 324 OK, 2 saltati (fontTools assente); prima del test della matrice del documento |
| clone pulito senza `.cache` | 0 | 326 test: 307 OK, 19 saltati con motivo; report identici |
| `smufl_mapping.py check`, `metrics --check`, `sheets --check` | 0 | identici (le 8 tavole di 03.02 non cambiano) |
| `smufl_coverage.py cmaps --check`, `reports --check` | 0 | snapshot e 6 report identici |
| `corpus_requests.py check`, `sheet --check` | 0 | compilazione con 2.26.0 e 2.27.6, richieste e tavola identiche |
| `lily_inventory.py check` | 0 | inventario identico, sha256 `0abdfade…e5cd` come in 03.01 |
| `baseline.py verify`; `smufl_core verify`; `ir_golden.py check` | 0 | 24 output, 0 problemi; dati OK; golden OK |

| File generato | Byte | SHA-256 |
|---|---:|---|
| `lilypond-smufl.json` | 344119 | `df4cc2fc6f175b727207bbbc84fe96f1405c163415df4d17580ccb365a7aebf6` |
| `reference-cmaps.json` | 4515 | `674ebeb5b208798e5bc65d5d658e3b7a114d8d96ce563333fe392f30b7884a64` |
| `essential-requests.json` | 17146 | `2188bf6f4b3bc3fc4648bc27dbdaba33b09c93c0fc9f220868b6dacda2a71610` |

Nessun download, nessun font installato o versionato.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Risultato strutturato | glifo, strategia, font, motivo, provenienza: `ResultTest` |
| Politiche esplicite | `strict`, `fallback`, `unsupported`: `PolicyTest`, su tutti gli elementi e i casi dichiarati |
| Verifica contro la `cmap` | file del font o snapshot legato per SHA-256: `FontTest`, `test_snapshot_against_the_pinned_files` |
| Fallback geometrico distinto da quello del font | `test_font_fallback_is_not_geometric_fallback` |
| Determinismo | `DeterminismTest`, `test_versioned_reports_are_current` |
| Avvisi deduplicati | `NoticeTest` |
| Copertura rispetto all'inventario | `test_the_denominator_is_the_inventory` (contato dal file dell'inventario), `test_report_agrees_with_the_resolver` |
| Unsupported espliciti | 49 elementi, elencati per nome nei report: `test_unsupported_is_explicit`, `test_gaps_are_listed_by_name` |
| Report leggibile e machine-readable | `03.03-copertura/*.md` e `*.json` |

### Copertura misurata

| Font | 2.26.0 | 2.27.6 |
|---|---|---|
| Bravura 1.482 | 572 / 690 (82,8 %) | 576 / 694 (82,9 %) |
| Leland 0.80 | 173 / 690 (25,0 %) | 175 / 694 (25,2 %) |
| Petaluma 1.065 | 376 / 690 (54,4 %) | 380 / 694 (54,7 %) |

Numeratore = elementi con tutti i casi dichiarati stampabili senza perdita. Esclusi, e
contati a parte, i 24 geometrici, i 49 `unsupported`, i sostituti e gli elementi parziali.

### Decisioni / ADR

1. Un glifo con riquadro senza area non è stampabile: Petaluma ne ha 6 tra i bersagli.
2. I codepoint mappati dai font fissati sono versionati come dati (`reference-cmaps.json`):
   permettono la verifica offline senza redistribuire i font.
3. `strict` rifiuta anche gli elementi L0 e non ammette sostituti.
4. Numeri di pause multimisura e di volta non associati alle cifre di tempo: la specifica non
   lo dice; la scelta è rimandata alla fase 05.
5. Nessuna nuova ADR.

### Rischi e limitazioni

- Nessuna partitura stampata con glifi SMuFL: la copertura misura la presenza dei glifi.
- Il contesto delle richieste è ricavato dallo strumento, non ancora da un adapter.
- Tavola e snapshot si verificano solo con `.cache`, quindi solo in locale.
- Il giudizio visivo resta di chi ha svolto il task, su Bravura.

## Fase 03 / GATE-03 — Gate di fase (2026-12-16)

- **Revisione verificata:** `5027211` (codice, dati, test, documenti), in locale e in CI. Il
  commit che registra l'esito modifica solo Markdown.
- **Stato della fase 03:** **PASS.** Tutti i criteri sono soddisfatti (sotto).
- La fase 04 **non** è avviata.

### Criteri del gate

| Criterio | Esito | Evidenza |
|---|---|---|
| Mapping verificato del corpus essenziale | sì, con 7 eccezioni dichiarate | 10 file sulle 10 aree del contratto §6, compilati con 2.26.0 e 2.27.6 senza avvisi; 116 richieste: 94 a glifi SMuFL senza perdita, 15 geometriche, 7 a Emmentaler; esito uguale con Bravura, Leland e Petaluma (`RecordedTest`); tavola di 88 elementi rivista a occhio, nessun segno sbagliato |
| Tutti gli elementi inventariati hanno stato esplicito | sì: 690/690 e 694/694 | `test_every_element_classified_once`, `test_the_denominator_is_the_inventory`, `test_classes_partition_and_numerator` |
| 03.01: inventario riproducibile, denominatore, richieste non risolte | sì | `lily_inventory.py check`, stesso sha256; voce 03.01 |
| 03.02: non univoci, alias, mancanti, compositi; nessuna sostituzione errata silenziosa; matrice | sì | `smufl_mapping.py check`; voce 03.02; consolidamento sopra |
| 03.03: determinismo, fallback, avvisi deduplicati, copertura, unsupported | sì | voce 03.03 |
| Nessuna regressione | sì | baseline 24/24, golden, IR e inventario invariati |

**Eccezioni del corpus.** I numeri di pause multimisura (`one`, `two`, `six`, `nine`), i
numeri di volta (`fattened.one`, `fattened.two`) e il punto che li segue (`period`) restano
a Emmentaler. Il gate chiede uno stato esplicito, non il supporto: lo stato c'è, con motivo,
e un test fallisce se l'elenco cambia.

### Riserve aperte

- GATE-01 invariate: ADR-0003 con riserve (entro la fase 04), ADR-0005 provvisoria, build di
  LilyPond da sorgente bloccante per la fase 09.
- Giudizio grafico non rivisto da un esperto di notazione antica, makam o shape-note.
- `custosRegister` senza regola di calcolo: quei custodes restano a Emmentaler.

### Integrazione e CI

`main` (`e914146`) era antenato della punta di `task/03.03-resolver`: integrazione con
`git merge --ff-only` e `git push` (`e914146..5027211`), senza force push né reset.
Run CI 49847539035 su `5027211`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 327 test,
0 falliti, 19 saltati ciascuno, gli stessi del clone pulito; mapping e 6 report di copertura
identici in tutti e 12. Job `lilypond` (macOS 15 Intel): 5 test, 5 OK, inclusa la
ricompilazione del corpus essenziale con 2.26.0 e 2.27.6, richieste identiche.

### Prossimo task autorizzato

Fase 04 (04.01), solo su richiesta esplicita. Non avviata.

## Fase 04 / task 04.01 — Discovery e identificazione font (2026-12-17)

- **Revisione iniziale/finale:** `10f5d79` su `main` / commit `a331afe` e questo registro sul
  branch `task/04.01-discovery`.
- **Stato del task:** PASS, in locale e in CI. La fase 04 **non** è PASS: restano 04.02 e 04.03.
- **Prerequisiti:** fasi 01–03 PASS (GATE-03, CI verde su `5027211`); `git status` pulito; 327
  test verdi prima di iniziare.
- **Documenti:** [04.01-discovery](contract/04.01-discovery.md),
  [ADR-0007](adr/ADR-0007-discovery-font.md).

### File

- Creati: `src/smufl_core/fontfile.py`, `src/smufl_core/fontfinder.py`,
  `tests/test_font_discovery.py`, `contract/04.01-discovery.md`, `adr/ADR-0007-discovery-font.md`.
- Modificati: `src/smufl_core/__main__.py` (comandi `fonts` e `locate`,
  `--allow-version-mismatch`), `fontview.py` (verifica tra font e metadata, lettura TrueType),
  `otf.py` (sotto), `__init__.py`, `adr/README.md`, `contract/03.03-resolver.md`, questo
  registro. Nessun test esistente e nessun dato versionato modificati.

### Difetti corretti nel codice esistente

| File | Difetto | Correzione |
|---|---|---|
| `otf.py` | segmenti `cmap` sovrapposti: fino a circa 2³¹ passi con un file piccolo | al più 262 144 codepoint per sottotabella |
| `otf.py` | con due sottotabelle di formato 4 diverse vinceva la prima del file (Chalkduster: 766 codepoint invece di 621) | ordine di preferenza di fontTools |
| `fontview.py` | `resolve` e `coverage` con `--otf` accettavano il file di un altro font | `font-metadata-mismatch`, `font-version-mismatch` |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare) | 0 | 327 test OK |
| `unittest tests.test_font_discovery` (prima esecuzione) | 1 | un errore nel test: il font di prova aveva il nome PostScript cercato |
| stesso file con `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6 (prime due esecuzioni) | 1 | quell'interprete non ha `_socket`, richiesto da `socket` e da `unittest.mock` → il test non li usa più |
| stesso file con gli stessi interpreti (finale) | 0 / 0 | 44 test, 43 OK, 1 saltato (fontTools assente) |
| confronto con fontTools su 562 file OTF e TTF installati o in `.cache` | — | 532 letti con `cmap` e numero di glifi identici; 30 rifiutati con motivo (24 variabili, 5 senza `cmap` Unicode, 1 senza contorni) |
| 21 mutazioni di `fontfile`, `fontfinder`, `fontview` e `otf`, su una copia | — | 21 su 21 scoperte dai test |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **371 test, 371 OK, 0 saltati** (327 precedenti + 44 nuovi) |
| clone pulito di `a331afe` senza `.cache` | 0 | 371 test: 349 OK, 22 saltati con motivo (19 precedenti + 3 nuovi) |
| `lily_inventory.py check`; `smufl_mapping.py check`, `metrics --check`, `sheets --check` | 0 | identici |
| `smufl_coverage.py cmaps --check`, `reports --check`; `corpus_requests.py check`, `sheet --check` | 0 | identici |
| `baseline.py verify`; `smufl_core verify`; `ir_golden.py check` | 0 | 24 output, 0 problemi; dati OK; golden OK |
| `smufl_core locate` con `--system` sui 10 font SMuFL installati | 0 / 1 | 3 associati; 2 rifiutati per versione; 5 con metadata rifiutati dal parser di 02.02 |
| LilyPond 2.26.0 su un `\markup` con `font-name` Leipzig (TrueType) | 0 | Leipzig incorporato nel PDF |

Nessun download, nessun font installato, modificato o versionato. Nessun artefatto visivo.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Percorsi con spazi e Unicode | `test_spaces_and_unicode_in_paths`, `test_command_line` |
| Omonimi | `test_homonyms_must_be_chosen`, `test_same_bytes_twice_are_one_font`, `test_tiers`, `test_unsupported_homonym`; Ekmelos: `test_the_family_ekmelos_has_four_files_and_one_font` |
| Mismatch tra metadata e font | `AssociationTest`, `test_resolve_refuses_the_font_of_other_metadata` |
| File non validi | `test_damaged_files`, `test_invalid_files_are_reported_not_fatal`, `test_mutations_never_crash` (1200 file alterati) |
| Nessun download implicito | `test_no_network_no_process_no_writes`: socket, processi e aperture in scrittura falliscono durante il test |
| Percorsi espliciti, directory configurate, meccanismi di piattaforma | `ScanTest`, `PlatformTest`, `test_platform_directories_only_on_request` |
| Identità, versione, hash | `IdentityTest`, `test_identity_version_and_hash`, `test_real_fonts_with_their_metadata` |
| OTF e TTF; collection e variabili rifiutate | `test_cff_and_truetype`, `test_unsupported_files_are_refused_with_the_reason`, `test_variable_truetype` |

### Decisioni / ADR

ADR-0007, **proposta**, da confermare al gate di fase: si cerca solo dove indicato, le
directory di sistema solo su richiesta; nessuna scelta silenziosa tra omonimi; metadata di
un'altra versione rifiutati salvo richiesta; sola libreria standard anche per la `cmap`, la
scelta che ADR-0003 rimandava a questa fase.

### Rischi e lavoro residuo

- Pango sceglie il font per nome: con due versioni installate LilyPond potrebbe stampare un
  file diverso da quello identificato. Da chiudere nella fase 05.
- Cinque font reali (i quattro Finale e Sebastian) hanno metadata che il parser di 02.02
  rifiuta per intero: i Finale per nomi opzionali scritti come codepoint. Non corretto qui:
  riguarda la politica del parser.
- Windows e Linux: percorsi calcolati e provati, nessun font installato provato.
- Limiti del lettore GSUB (non usato dalla discovery) da rivedere in 04.03.

### Integrazione e CI

`main` (`10f5d79`) era antenato della punta di `task/04.01-discovery`: integrazione con
`git merge --ff-only` e `git push` (`10f5d79..061eb18`), senza force push né reset.
Run CI 50002304148 su `061eb18`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 371 test,
0 falliti; 22 saltati su Ubuntu e macOS, gli stessi del clone pulito, 25 su Windows (in più
collegamenti simbolici, FIFO e percorsi Linux). Job `lilypond` (macOS 15 Intel): 5 test, 5 OK.
Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 04

04.02 (metriche e coordinate), 04.03 (cache e robustezza), poi M1 su Bravura e un secondo
font. Entro il gate vanno chiuse anche le due riserve di ADR-0003 sul formato del profilo.

### Prossimo task autorizzato

04.02, solo su richiesta esplicita. Non avviato.

## Fase 02 / revisione del parser 02.02 — Metadata di font reali (2026-12-17)

Task straordinario, richiesto dopo 04.01, che aveva trovato font reali identificati ma con
metadata rifiutati per intero.

- **Revisione iniziale/finale:** `445c37b` su `main` / commit `8d12fcb` e questo registro sul
  branch `task/02.02-real-metadata`.
- **Stato:** PASS, in locale e in CI. Stato di fasi e gate invariato.
- **Documento:** [02.02-parser](contract/02.02-parser.md), sezioni "Policy" ed "Esiti sui font
  reali".

### File

`src/smufl_core/registry.py`, `src/smufl_core/metadata.py`; `tests/test_core_registry.py`,
`test_core_metadata.py`, `test_core_ir.py` (8 test nuovi); `contract/02.02-parser.md`,
`contract/04.01-discovery.md`; questo registro. Schema dell'IR, golden e dati non toccati.

### Decisioni

| Caso | Font | Prima | Ora |
|---|---|---|---|
| chiave `U+XXXX` in `optionalGlyphs`, uguale al `codepoint` | quattro Finale | `invalid-name`, errore | `unnamed-optional-glyph`, avviso, voce esclusa |
| nome di produzione in `optionalGlyphs` (`0.0`) | Sebastian | `invalid-name`, errore | `noncanonical-name`, avviso, come già nelle sezioni per glifo |
| bbox `null` | Sebastian | `missing-field`, errore | `empty-value`, avviso, glifo senza bbox |
| `sizeRange` vuoto | Sebastian, Golden Age | `wrong-type`, errore | `empty-value`, avviso, come se mancasse |

Restano errori i dati parziali o contraddittori: chiave diversa dal `codepoint`, codepoint non
canonico, standard o fuori dalla PUA, lo stesso codepoint con e senza nome, un solo angolo di
bbox, un solo estremo. Nessun nome inventato, nessun valore assente diventato zero.

**Asserzione esistente cambiata di proposito:** in `test_duplicates_and_types` la voce
`bad.name`, ora avviso, è diventata `bad name`, che resta errore. Il caso con il punto ha un
test suo. Nessun'altra asserzione è cambiata.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `smufl_core metadata` sui 10 file installati (prima) | 1 | 6 con errori: oltre ai cinque noti anche Golden Age, che 04.01 fermava prima per la versione |
| idem (dopo) | 0 | 10 su 10 ok |
| `ir-font` e `ir-check` sui 6 font | 0 | IR scritti e riletti |
| `locate --system` sui 6 font | 0 / 1 | 5 associati; Golden Age ancora rifiutato per versione (font 1.005, metadata 1.4) |
| `coverage --otf`, LilyPond 2.27.6 | 0 | Maestro 504/694, Sebastian 373, Broadway e Jazz 103, Ash 88; Golden Age 133 con `--allow-version-mismatch` |
| 9 mutazioni delle nuove regole, su una copia | — | 9 su 9 scoperte dai test |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **379 test, 379 OK** (371 precedenti + 8 nuovi) |
| clone pulito di `8d12fcb` senza `.cache` | 0 | 379 test: 357 OK, 22 saltati, gli stessi di 04.01 |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: test di metadata, registro e IR | 0 / 0 | OK |
| `ir_golden.py check`; `smufl_coverage.py reports --check`, `cmaps --check` | 0 | Bravura, Leland e Petaluma identici byte per byte |
| `smufl_mapping.py check`; `corpus_requests.py check`; `lily_inventory.py check`; `baseline.py verify`; `smufl_core verify`; `ir-schema` | 0 | identici |

I file installati sono stati solo letti; nessuno è stato copiato nel repository. I test usano
fixture sintetiche.

### Limiti

- I glifi senza nome dei Finale non sono utilizzabili finché nessuno dà loro un nome: in Jazz
  sono 324 su 713 voci con bbox. Nessuno è un glifo standard, quindi la copertura non cambia.
- `null` è ammesso solo per la bbox di un glifo e, come prima, per una sezione intera; altrove
  resta un errore. Si estenderà se un font reale lo richiede.

### Integrazione e CI

`main` (`445c37b`) era antenato della punta di `task/02.02-real-metadata`: integrazione con
`git merge --ff-only` e `git push` (`445c37b..98a3220`), senza force push né reset.
Run CI 50005064264 su `98a3220`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 379 test,
0 falliti, 22 saltati su Ubuntu e macOS e 25 su Windows, come in 04.01. Job `lilypond`
(macOS 15 Intel): 5 test, 5 OK. Il commit che registra questo esito modifica solo Markdown.

### Prossimo task autorizzato

Invariato: 04.02, solo su richiesta esplicita.

## Fase 04 / task 04.02 — Metriche e sistema di coordinate (2026-12-17)

- **Revisione iniziale/finale:** `e8ad5f6` su `main` / commit `0567cae` (codice), `51ada60`
  (documenti) e questo registro sul branch `task/04.02-metrics`.
- **Stato del task:** PASS, in locale e in CI. La fase 04 **non** è PASS: resta 04.03.
- **Prerequisiti:** 04.01 PASS; `git status` pulito; 379 test verdi prima di aggiungere i nuovi.
- **Documenti:** [04.02-metriche](contract/04.02-metriche.md),
  [ADR-0008](adr/ADR-0008-metriche.md).

### File

- Creati: `src/smufl_core/units.py`, `outline.py`, `fontmetrics.py`; `tools/font_metrics.py`;
  `tests/test_font_metrics.py`; `contract/04.02-metriche.md`, `contract/04.02-metriche.json`;
  `adr/ADR-0008-metriche.md`.
- Modificati: `src/smufl_core/__main__.py` (comando `metrics`), `otf.py` (sotto), `fontfile.py` e
  `__init__.py` (solo docstring); `tools/cff_outline.py` (ora usa l'interprete del core);
  `tests/test_core_otf.py` (solo il costruttore di font di prova); `.github/workflows/core.yml`
  (un test in più nel job `lilypond`); `adr/README.md`, `contract/03.02-mapping.md`,
  `contract/04.01-discovery.md`; questo registro. Nessuna asserzione esistente e nessun dato
  versionato modificati.

### Difetti corretti nel codice esistente

| File | Difetto | Correzione |
|---|---|---|
| `otf.py` | i numeri reali dei DICT CFF valevano sempre 0, quindi `FontMatrix` era illeggibile | letti; malformati o infiniti: `invalid-font` |
| `otf.py` | un operatore `charset` senza operando, o non intero, causava un'eccezione non gestita | `invalid-font` |
| `cff_outline.py` | `endchar` con quattro operandi (accento `seac`) dava un glifo vuoto | rifiutato come non supportato |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima dei test nuovi) | 0 | 379 test OK |
| confronto con fontTools su 493 font installati o in `.cache`, 461 878 glifi (prima esecuzione) | — | 481 riquadri diversi: `USE_MY_METRICS` non gestito → corretto |
| idem (finale) | — | avanzamenti tutti uguali; 61 riquadri diversi, dove il core segue FreeType, e 3 glifi senza estensione; 30 file rifiutati con motivo |
| confronto con FreeType 2.13.2 su 142 glifi spostati dal margine o candidati a esserlo | — | 0 diversi |
| `font_metrics.py report`, poi `report --check` | 0 | 3 disaccordi nei metadata di Bravura e Leland; identico |
| `font_metrics.py lilypond` (prime esecuzioni) | 1 | altezze fuori tolleranza: Pango misura i punti di controllo, non le curve → modello corretto nello strumento, tolleranza invariata |
| `font_metrics.py lilypond` su Bravura, Leland, Petaluma, Ekmelos, con 2.26.0 e 2.27.6 | 0 | 3456 misure, 0 fuori tolleranza |
| 41 mutazioni di `units`, `fontmetrics`, `outline` e `otf`, su una copia (prima) | — | 33 scoperte, 8 sopravvissute → 3 test nuovi e 4 rafforzati |
| le 8 sopravvissute, ripetute | — | 8 su 8 scoperte |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **416 test, 416 OK** (379 precedenti + 37 nuovi) |
| clone pulito di `51ada60` senza `.cache` | 0 | 416 test: 390 OK, 26 saltati (22 precedenti + 4 nuovi) |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: test nuovi e `test_core_otf` | 0 / 0 | OK, 2 saltati |
| il nuovo test del job `lilypond`, con `SMUFL_REQUIRE_LILYPOND=1` | 0 | OK |
| `lily_inventory.py check`; `smufl_mapping.py check`, `metrics --check`, `sheets --check` | 0 | identici |
| `smufl_coverage.py cmaps --check`, `reports --check`; `corpus_requests.py check`, `sheet --check` | 0 | identici |
| `baseline.py verify`; `smufl_core verify`; `ir_golden.py check`; `ir-schema` | 0 | 24 output, 0 problemi; dati, golden e schema identici |

Nessun download, nessun font installato, modificato o versionato. Nessun artefatto visivo: le
tavole di 03.02, ridisegnate con l'interprete spostato, sono identiche byte per byte.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| UPEM differenti | `test_same_drawing_at_other_units_per_em` (400–8000); `test_fonts_with_different_units_per_em` in LilyPond (1000 CFF, 2048 TrueType); 493 font reali |
| Valori negativi | `test_advance_and_ink_are_different_things`, `test_scaling_a_box_keeps_the_signs`, `test_composites` |
| Scala | `UnitsTest`; LilyPond a 4 misure di rigo e 3 `font-size` |
| Bbox | `test_ink_is_the_curve_not_its_control_points`, `test_quadratic_curves`, `CompareTest` |
| Metriche reali e tolleranze dichiarate | `04.02-metriche.json`, `test_report_is_current`, `test_same_as_fonttools`, `test_pinned_font`; tolleranze in [04.02](contract/04.02-metriche.md) |
| Nessun nome PostScript richiesto | `test_cid_keyed_font_without_glyph_names` |
| Avanzamento e inchiostro distinti; ottiche e fisiche distinte | `test_advance_is_compared_with_the_advance`, `test_optical_metrics_are_only_declarations` |

### Decisioni / ADR

ADR-0008, **proposta**, da confermare al gate di fase: misure dal file del font con un lettore
proprio, verificato contro fontTools, FreeType e LilyPond; metadata confrontati e mai
sostituiti; staff space con y in alto; `font-size` 5,17498 per i font SMuFL.

### Rischi e lavoro residuo

- La soglia M3 di 01.03 (0,03 sp) non può valere per 44 glifi di Petaluma e uno di Bravura se
  l'inchiostro è misurato con Pango, che usa i punti di controllo (fino a 0,115 sp in più). Soglia
  non cambiata; la fase 05 deve confrontare con le misure del core.
- Il rischio di 04.01 sugli omonimi si riduce ma resta da chiudere in fase 05: il file aggiunto
  dopo `set-global-staff-size` ha prevalso su quello installato in tutte le prove.
- I metadata di Bravura 1.482 e Leland 0.80 hanno tre glifi con misure sbagliate: segnalati, non
  corretti. Il resolver non usa ancora questi avvisi.
- Il lavoro è limitato per glifo, non per font: da chiudere in 04.03.
- `seac` e operatori aritmetici Type 2 rifiutati; metriche verticali non lette. Nessun font
  SMuFL provato ne ha bisogno.
- Scala di LilyPond misurata solo su macOS.

### Integrazione e CI

`main` (`e8ad5f6`) era antenato della punta di `task/04.02-metrics`: integrazione con
`git merge --ff-only` e `git push` (`e8ad5f6..b787223`), senza force push né reset.
Run CI 50014342916 su `b787223`: **13/13 success** al primo tentativo. 12 job `core`
(Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 416 test,
0 falliti; 26 saltati su Ubuntu e macOS, come nel clone pulito, 29 su Windows. Job `lilypond`
(macOS 15 Intel): 6 test, 6 OK, compreso quello nuovo sulla scala.
Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 04

04.03 (cache e robustezza), poi M1 su Bravura e un secondo font. Entro il gate vanno confermate
ADR-0007 e ADR-0008 e chiuse le due riserve di ADR-0003 sul formato del profilo.

### Prossimo task autorizzato

04.03, solo su richiesta esplicita. Non avviato.

## Fase 04 / task 04.03 — Cache e robustezza (2026-12-21)

- **Revisione iniziale/finale:** `00eb689` su `main` / commit `9dac650` (GSUB), `f97470e`
  (cache), `33d07ce` (documenti), `593b326` e `b4bf770` (test), `960f210` (registro),
  `85502f2` (correzione per Windows dopo la prima CI) e questo registro.
- **Stato del task:** PASS, in locale e in CI (al secondo run, sotto). La fase 04 **non** è
  PASS: resta il gate M1.
- **Prerequisiti:** 04.02 PASS (CI verde su `b787223`); `git status` pulito; 416 test verdi.
- **Documenti:** [04.03-cache](contract/04.03-cache.md), [ADR-0009](adr/ADR-0009-cache-font.md).

### File

- Creati: `src/smufl_core/fontcache.py`; `tools/font_cache.py`; `tests/test_font_cache.py`;
  `contract/04.03-cache.md`, `contract/04.03-cache.json`; `adr/ADR-0009-cache-font.md`.
- Modificati: `fontmetrics.py` (budget per font, errori di glifo ricordati), `outline.py`
  (conto del lavoro), `otf.py` (limiti GSUB), `build.py` (`font_ir_from_bytes`, estratta da
  `font_ir_from_file` senza cambiarne il comportamento), `__init__.py` (docstring);
  `tests/test_core_otf.py` (3 test nuovi; il decoratore di `OracleTest` torna al suo posto); `adr/README.md`, `contract/04.01-discovery.md`,
  `contract/04.02-metriche.md`; questo registro. Nessuna asserzione esistente e nessun dato
  versionato modificati.

### Difetti corretti nel codice esistente

| File | Difetto | Correzione |
|---|---|---|
| `fontmetrics.py` | lavoro limitato solo per glifo: un file di 32 MiB poteva chiedere circa 1,3·10¹⁰ passi (residuo di 04.02) | `MAX_FONT_WORK`, 16 M passi per font, `font-work-limit` |
| `fontmetrics.py` | un glifo danneggiato era decodificato di nuovo a ogni richiesta | errore ricordato per glifo |
| `otf.py` | GSUB: feature e lookup che condividono sottotabelle moltiplicavano le regole senza limite (residuo di 04.01) | 262 144 regole, 65 536 glifi per coverage, 64 componenti per legatura |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare) | 0 | 416 test OK, come in 04.02 |
| lettura di ogni glifo di 226 font installati o in `.cache`, con il conto del lavoro | — | massimo 4 423 151 passi (Noto Sans JP Thin), Bravura 734 294 → limite 16 M |
| regole GSUB di 96 font CFF con nomi | — | massimo 15 936 (BravuraText) → limite 262 144 |
| 900 font reali danneggiati a caso (Bravura, Ekmelos, Leland, Petaluma CFF; Arial TrueType), fino a 300 glifi ciascuno | — | 556 `invalid-font` o `unsupported-font`, nessun'altra eccezione |
| `unittest tests.test_font_cache` (prima esecuzione) | 1 | 4 fallimenti, tutti nelle fixture dei test (margine TrueType, charstring "rotto" in realtà valido, conto del budget, `fstat` simulato) → test corretti, codice invariato |
| 28 mutazioni di `fontcache`, `fontmetrics`, `outline`, su una copia | — | 28 su 28 scoperte |
| 3 mutazioni dei limiti GSUB di `otf`, su una copia | — | 3 su 3 scoperte |
| `font_cache.py bench --repeat 5 --output contract/04.03-cache.json` | 0 | fredda 831,6 ms, calda 3,9 ms, `content` 5,5 ms; trattenuti 15 148 KiB, 3 KiB dopo `clear()` |
| `font_cache.py bench` con gli stessi font senza metadata | 0 | trattenuti 11 500 KiB: la memoria è nei glifi, non nei metadata |
| `font_cache.py bench --repeat 3 --check` | 0 | contatori identici |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | 461 test, 461 OK |
| clone pulito di `33d07ce` senza `.cache` | 0 | 461 test, 30 saltati: 3 test GSUB saltati per errore (decoratore di `OracleTest` spostato sulla classe nuova) → corretto in `593b326` |
| clone pulito di `593b326` senza `.cache` | 0 | 461 test: 433 OK, 28 saltati (26 precedenti + 2 che richiedono i font fissati) |
| clone pulito di `b4bf770` senza `.cache` | 0 | **462 test: 434 OK, 28 saltati** |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: `test_font_cache`, `test_font_metrics` | 0 / 0 | 79 test OK, 1 saltato (fontTools assente) |
| revisione del comportamento su Windows: `rewrite` dei test ripristina la `mtime`, che lì non basta | — | test resi espliciti per piattaforma, `test_what_only_the_content_shows` aggiunto |
| `python3 -m unittest discover -s tests` (Python 3.13.0, finale) | 0 | **462 test, 462 OK** (416 precedenti + 46 nuovi) |
| `lily_inventory.py check`; `smufl_mapping.py check`, `metrics --check`, `sheets --check` | 0 | identici |
| `smufl_coverage.py cmaps --check`, `reports --check`; `corpus_requests.py check`, `sheet --check` | 0 | identici |
| `baseline.py verify`; `smufl_core verify`; `ir_golden.py check`; `ir-schema`; `font_metrics.py report --check` | 0 | 24 output, 0 problemi; dati, golden, schema e confronto di 04.02 identici |

`python3 -m smufl_core verify` senza `PYTHONPATH=src` esce con 1 (`No module named smufl_core`):
errore del comando, non del codice; ripetuto con `PYTHONPATH=src`, exit 0.

Nessun download, nessun font installato, modificato o versionato. Nessun artefatto visivo.

### Criteri di accettazione

| Criterio | Evidenza |
|---|---|
| Cache hit/miss | `HitMissTest`: file, stessi byte sotto due percorsi, link, metadata, scala |
| Invalidazione | `InvalidationTest`: file riscritto con stessa dimensione e `mtime`, toccato, sostituito con `rename`, metadata cambiati, altro catalogo, altra politica di versione, IR scartato; `revalidate="content"` |
| Font corrotto senza crash | `DamagedFontTest`: file vuoti, troncati, collezioni, FIFO, file che cambia durante la lettura, glifo danneggiato, 600 mutazioni sintetiche e 75 reali, difetto simulato del lettore (`font-reader-error`), `MemoryError` non nascosto |
| Limiti di risorse | `LimitsTest`: LRU per numero e byte, font più grande della cache, file oltre 32 MiB mai letto, budget per font, scale non finite; `GsubLimitsTest` |
| Isolamento per documento | `IsolationTest`: due cache non condividono nulla, nessuno stato di modulo, cache rilasciata = font liberati, nessuna rete, processo o scrittura, nessun file lasciato aperto |
| Font privi di metadata | `MetadataPolicyTest`: metriche fisiche sì, `metadata-absent`; copertura rifiutata con `metadata-not-found` |
| Benchmark riproducibile e profilo memoria | `tools/font_cache.py`, `04.03-cache.json`, `BenchmarkTest`; contatori confrontati con `--check`, tempi e memoria registrati con macchina e interprete |

### Decisioni / ADR

ADR-0009, **proposta**, da confermare al gate di fase: una cache per documento, nulla a
livello di modulo; identità per SHA-256, impronta del file solo per non rileggere; revisione
dei metadata per SHA-256 con il catalogo nella chiave; limiti LRU, budget per font, errori
ricordati; nessuna cache su disco.

### Rischi e lavoro residuo

- Su Windows `st_ctime` è la data di creazione: un file riscritto con stessa dimensione e
  `mtime` non è visto senza `revalidate="content"`. `test_what_only_the_content_shows`
  fissa questo comportamento per piattaforma ed è verde sui 5 job Windows della CI.
- Compilazione fredda di circa 0,8 s per i tre font fissati con ogni glifo; la fase 05 misuri
  quanti glifi chiede davvero un documento.
- La cache non è thread-safe; tempi e memoria misurati solo su macOS arm64.

### Integrazione e CI

Autorizzate dall'utente. `main` (`00eb689`) era antenato della punta di `task/04.03-cache`:
`git merge --ff-only` e `git push` (`00eb689..960f210`), senza force push né reset.

**Run CI 50765532737 su `960f210`: 10/13 success, 3 failure.** Falliti `core` su Windows 2025
con Python 3.12, 3.13 e 3.14; passati Windows 3.10 e 3.11 e tutti gli altri job. Difetto
reale del codice, non dei test:

| Job | Test falliti | Causa |
|---|---|---|
| Windows 3.12, 3.13 | `test_tool_on_synthetic_fonts`, `test_damaged_files_are_errors_and_are_remembered` (3 sottocasi), `test_two_documents_share_nothing` | l'impronta salvata veniva da `fstat`, quella cercata da `stat`: su Windows con Python 3.12+ danno inode diversi, quindi ogni ricerca era un miss e i file venivano riletti |
| Windows 3.14 | `test_links_are_one_path` | un percorso e un link allo stesso file avevano due percorsi reali diversi, quindi due chiavi |

Correzione `85502f2`: la chiave del livello `path` è il file (dispositivo e inode; percorso
reale solo senza inode); le impronte vengono solo da `stat`, e un secondo `stat` dopo la
lettura sostituisce il confronto con `fstat` (che resta solo dentro la lettura). Test nuovo
`test_fstat_and_stat_may_disagree`, che simula `fstat` con un altro inode: fallisce sul
codice di `960f210`, passa sulla correzione.

| Comando | Exit | Esito |
|---|---|---|
| `unittest tests.test_font_cache` sul codice vecchio, con il test nuovo | 1 | 1 fallimento, quello atteso |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **463 test, 463 OK** |
| `font_cache.py bench --repeat 3 --check` | 0 | contatori identici |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: `test_font_cache` | 0 / 0 | OK |
| clone pulito di `85502f2` senza `.cache` | 0 | 463 test: 435 OK, 28 saltati |

`git merge --ff-only` e `git push` (`960f210..85502f2`). **Run CI 50767652614 su `85502f2`:
13/13 success.** 12 job `core` (Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15
Intel × 3.10 e 3.14): 463 test, 0 falliti; 28 saltati su Ubuntu, 31 su Windows. Job
`lilypond` (macOS 15 Intel): 6 test, 6 OK. Il commit che registra questo esito modifica
solo Markdown.

### Gate residuo della fase 04

Gate M1: core indipendente con dati, mapping e font loader, provato su Bravura e un secondo
font legalmente disponibile; conferma di ADR-0007, ADR-0008, ADR-0009; chiusura delle due
riserve di ADR-0003 sul formato del profilo.

### Prossimo task autorizzato

Gate della fase 04 (M1), solo su richiesta esplicita. Non avviato.

## Fase 04 / GATE-04 — Gate di fase e chiusura delle riserve di ADR-0003 (task straordinario, 2026-12-21)

- **Origine:** gate della fase 04 richiesto dall'utente. Le verifiche hanno mostrato tutti i
  criteri M1 soddisfatti tranne le due riserve di ADR-0003 (GATE-01, "entro la fase 04"),
  mai affrontate: il profilo esisteva solo come spike in `experiments/01.03`. Su scelta
  dell'utente, le riserve sono state chiuse in questo task invece che spostate alla fase 05.
- **Revisione iniziale/finale:** `9a76005` su `main` / commit `ba7deae` (codice), `f6f4b0c`
  (documenti), `e568822` (registro), `8fcbc73` (correzione per Windows dopo la prima CI) e
  questo registro.
- **Stato della fase 04:** **PASS**, in locale e in CI (al secondo run, sotto).
- **Documenti:** [gate-04-profilo](contract/gate-04-profilo.md); ADR-0003 "Esito del GATE-04".

### Criteri del gate

| Criterio | Esito | Evidenza |
|---|---|---|
| M1: core indipendente con dati, mapping e font loader | sì | Python ≥ 3.10, sola libreria standard, nessuna rete (`test_no_network_no_process_no_writes`); dati fissati (`smufl_core verify`); mapping e inventario identici; discovery, metriche e cache di 04.01–04.03 |
| Prova su Bravura e un secondo font legalmente disponibile | sì, tre font OFL | `locate`, `coverage --otf`, `metrics`, `profile` su Bravura 1.482, Leland 0.80, Petaluma 1.065: exit 0, versioni di font e metadata uguali (sotto) |
| 04.01, 04.02, 04.03 | sì | voci dei task, CI verde su `b787223` e `85502f2` |
| ADR-0007, ADR-0008, ADR-0009 confermate | sì, accettate | evidenze dei tre task invariate e riverificate sotto |
| Riserva 1 di ADR-0003: validazione strutturale completa, una specifica | chiusa | `profile-schema-1.scm`, interpretato da `smufl_core.profile` e da `profile.scm`; corpus condiviso |
| Riserva 2 di ADR-0003: limiti di risorse durante la lettura, misurati | chiusa | lettore ristretto iterativo; limiti nello schema; 20 casi grandi; tempi e heap in Guile |
| Nessuna regressione | sì | tutti i controlli identici, baseline 24/24 |

### Prova M1 sui font fissati

| Font | `locate` | Copertura 2.26.0 (`coverage --otf`) | Profilo |
|---|---|---|---|
| Bravura 1.482 | versioni uguali | 572/690 (82,8 %) | 2 899 glifi, 243 143 byte |
| Leland 0.80 | versioni uguali | 173/690 (25,0 %), 371 glifi assenti dal font | 438 glifi, 41 487 byte |
| Petaluma 1.065 | versioni uguali | 376/690 (54,4 %) | 1 336 glifi, 125 354 byte |

`metrics` segnala sui metadata di Bravura e Leland i tre disaccordi già registrati in 04.02.
I glifi di ogni profilo sono esattamente quelli che i report di copertura dicono stampabili.

### File

- Creati: `adapter/ly/smufl/profile-schema-1.scm`, `adapter/ly/smufl/profile.scm`;
  `src/smufl_core/sexpr.py`, `src/smufl_core/profile.py`; `tools/profile_cases.py`,
  `tools/profile_corpus.py`; `corpus/hostile/profile/` (132 file e `expected.json`);
  `tests/test_profile.py`; `contract/gate-04-profilo.md`.
- Modificati: `src/smufl_core/__main__.py` (comandi `profile`, `profile-check`),
  `__init__.py` (docstring); `.github/workflows/core.yml` (un test in più nel job
  `lilypond`); ADR-0003 (stato ed esito), ADR-0007, 0008, 0009 (stato), `adr/README.md`,
  `contract/01.03-contratto.md` (sintassi di `profile`), `ROADMAP.md`; questo registro.
  Nessun test esistente, nessuna asserzione e nessun dato versionato modificati.
  `experiments/01.03` invariato.

### Decisioni

- Profilo formato 1.0 stabile, specificato come dato. `(format MAJOR MINOR)`: major diverso
  rifiutato; minor maggiore di quello del lettore apre record e voci enumerate ai soli campi e
  chiavi sconosciuti, altrimenti tutto chiuso.
- **Il `read` di Guile non legge più i profili** (precisazione di ADR-0003): non si può
  limitare prima o durante la lettura, ha opzioni globali attive in LilyPond
  (`square-brackets`, `positions`) e `string->number "1e999"` solleva un'eccezione in Guile
  3.0.11. Al suo posto un lettore ristretto in Scheme di base, iterativo, senza `#` nella
  grammatica: `read-eval?` e `read-hash-extend` non possono avere effetto.
- Limiti del consumatore: 1 MiB (era 4 MiB in ADR-0003) e 131 072 nodi, scelti dopo le misure;
  Bravura ne usa meno di un quarto.
- Misure del profilo dal file del font (ADR-0008), quindi il font è obbligatorio per
  `profile`; anchor e default dai metadata.
- Corretta durante il lavoro una incoerenza della prima bozza dello schema: con liste di 4 096
  elementi, testa compresa, il massimo di 4 096 glifi era irraggiungibile; ora è 4 000.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` (prima di iniziare, `9a76005`) | 0 | 463 test OK |
| tutti i controlli di dati, mapping, copertura, baseline, IR, metriche e cache (prima) | 0 | identici; 24 output, 0 problemi |
| `smufl_core locate`, `coverage --otf`, `metrics` su Bravura, Leland, Petaluma (prima esecuzione) | 1 | percorso dei metadata errato nel mio comando (spazi dall'alias di `ls`) |
| idem, percorsi espliciti | 0 | tabella sopra |
| sonda Guile in 2.26.0 e 2.27.6 | 0 | Guile 3.0.11; `read-options` `(square-brackets keywords #f positions)`; `string->number "1e999"` → eccezione; ~7 MB/s con `read-char` |
| `smufl_core profile` sui tre font, due volte | 0 | byte identici tra le esecuzioni |
| `profile_corpus.py compare` dei tre profili con `--lilypond` (prima esecuzione) | 1 | dump diverso: Guile scrive `#{6stringTabClef}#` → corretto il dump, non il lettore |
| idem | 0 | stessi dati in Python, 2.26.0, 2.27.6 |
| `unittest tests.test_profile` (prima esecuzione) | 1 | 3 fallimenti e 1 errore, tutti nelle attese dei test (riga finale, limite di byte del test, commento con `read-eval?`, coordinata a 16 bit) → test corretti, codice invariato |
| `profile_corpus.py check --lilypond` con i limiti iniziali (4 MiB, 262 144 nodi) | 0 | 149 casi, 0 problemi; peggiore 4,1 s → limiti ridotti |
| idem con 1 MiB e 131 072 nodi | 0 | 0 problemi; peggiore circa 2 s |
| 67 mutazioni: 37 di `sexpr.py` e `profile.py` (test Python), 30 di `profile.scm` (corpus su 2.26.0) | — | 64 colte, 3 sopravvissute |
| le 3 sopravvissute dopo due casi e una locale in più | — | 3 su 3 colte: `integer` che accetta reali (Python e Scheme), file aperto come testo (colta solo con `en_US.UTF-8`, dove un BOM sparisce) |
| `python3 -m unittest discover -s tests` (Python 3.13.0) | 0 | **491 test, 491 OK** (463 precedenti + 28 nuovi) |
| `libexec/python3.14` di LilyPond 2.26.0 e 2.27.6: `test_profile` | 0 / 0 | 28 test OK |
| `profile_corpus.py check --lilypond` (finale) | 0 | **152 casi, 0 problemi** su Python e su 2.26.0 e 2.27.6 × locale `C` e `en_US.UTF-8` |
| `profile_cases.py check` | 0 | corpus identico |
| `lily_inventory.py check`; `smufl_mapping.py check`, `metrics --check`, `sheets --check` | 0 | identici |
| `smufl_coverage.py cmaps --check`, `reports --check`; `corpus_requests.py check`, `sheet --check` | 0 | identici |
| `baseline.py verify`; `smufl_core verify`; `ir_golden.py check`; `ir-schema`; `font_metrics.py report --check`; `font_cache.py bench --repeat 3 --check` | 0 | 24 output, 0 problemi; dati, golden, schema, confronto di 04.02 e contatori identici |
| clone pulito di `f6f4b0c` senza `.cache` | 0 | **491 test: 460 OK, 31 saltati** (28 precedenti + 3 che richiedono font o binari fissati) |

Costi del lettore Scheme (Apple M3 Max, LilyPond darwin-x86_64 sotto Rosetta): profilo di
Bravura 614 ms (2.26.0) e 628 ms (2.27.6); caso peggiore, 131 072 simboli distinti, 1,8–2,0
s e +48 MiB di heap; un milione di parentesi aperte rifiutato in 0,25 s all'offset 8. Dettagli
in [gate-04-profilo](contract/gate-04-profilo.md).

Nessun download, nessun font installato, modificato o versionato; nessun profilo di font reale
versionato. Nessun artefatto visivo.

### Rischi e lavoro residuo

- Circa 0,6 s per leggere il profilo di Bravura a ogni compilazione: da misurare e, se serve,
  ridurre in fase 05.
- Formato del file di mapping per l'adapter, distribuzione di schema e lettore, nomi pubblici
  Scheme: fase 05. Il nativo che chiama `profile.scm` via Guile resta non provato finché la
  build da sorgente è bloccata (fase 09).
- Rischi di 04.01–04.03 invariati: omonimi con Pango (fase 05), cache non thread-safe, tempi
  misurati solo su macOS; lettore Scheme provato solo con i binari macOS.

### Riserve aperte

ADR-0005 provvisoria; **build di LilyPond da sorgente bloccante per la fase 09**. Nessuna
riserva aperta sulla fase 04.

### Integrazione e CI

Autorizzate dall'utente. `main` (`9a76005`) era antenato della punta di `task/gate-04`:
`git merge --ff-only` e `git push` (`9a76005..e568822`), senza force push né reset. Il job
`lilypond` della CI esegue ora anche `tests.test_profile.LilyPondTest.test_corpus`.

**Run CI 50781764476 su `e568822`: 8/13 success, 5 failure.** Falliti i 5 job `core` su
Windows 2025 (Python 3.10–3.14), ciascuno con un solo test:
`CorpusTest.test_the_files_are_what_the_writer_writes`. Difetto dello strumento, non del
lettore: `tools/profile_cases.py` scriveva `expected.json` con `write_text`, che su Windows
mette CRLF, quindi il confronto byte per byte con il file versionato falliva. Correzione
`8fcbc73`: scritto come byte. Simulando su macOS la scrittura in testo con CRLF, `check`
fallisce sul codice di `e568822` e passa sulla correzione; `test_profile` 28 test OK.

`git push` (`e568822..8fcbc73`). **Run CI 50783004331 su `8fcbc73`: 13/13 success.** 12 job
`core` (Ubuntu 24.04 e Windows 2025 × Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 491
test, 0 falliti; 31 saltati su Ubuntu e macOS, come nel clone pulito, 34 su Windows. Job
`lilypond` (macOS 15 Intel): 7 test, 7 OK, compreso il corpus dei profili su 2.26.0 e 2.27.6
con le locale `C` e `en_US.UTF-8`. Il commit che registra questo esito modifica solo
Markdown.

### Prossimo task autorizzato

Fase 05 (05.01), solo su richiesta esplicita. Non avviata.

## Fase 05 / Task 05.01 — Adapter esterno e selezione opt-in (2026-12-22)

- **Revisione iniziale/finale:** `a852426` su `main` / branch `task/05.01-adapter`, commit
  `8b4d2bb` (codice), `316de8a` (documenti) e questo registro. Prerequisito M1: PASS (GATE-04).
- **Stato:** **PASS del task**. Fase 05 aperta. Integrato in `main`; CI 13/13 success.
- **Documenti:** [05.01-adapter](contract/05.01-adapter.md);
  [ADR-0010](adr/ADR-0010-sostituzione-stencil.md), **proposta**.

### Criteri di accettazione

| Criterio | Esito | Evidenza |
|---|---|---|
| Esempio `.ly` essenziale compilato su binario stabile con il font scelto | sì | `examples/essential.ly`, 2.26.0 e 2.27.6, exit 0, nessun avviso; [immagine](contract/05.01-esempio.png) |
| I glifi vengono dal font scelto | sì | `adapter_check.py check`: per grob, i codepoint stampati sono quelli del resolver del core, dal file indicato, con le dimensioni del profilo; font in ogni PDF. 3 font × 2 versioni × 10 file, 0 problemi |
| Font predefinito invariato | sì | `baseline.py verify --with-adapter`: 24 output, 0 problemi; SVG identici con font caricato e non attivato, e con `\smuflOn \smuflOff` |
| Nessuna ricompilazione, solo API presenti | sì | binari ufficiali fissati; `grob-transformer`, `ly:font-config-add-font` |

### File

- Creati: `adapter/ly/smufl/{smufl.ily,adapter.scm,mapping-schema-1.scm,mapping.smufl.scm}`;
  `src/smufl_core/adaptermap.py`; `tools/adapter_check.py`; `tests/test_adapter.py`;
  `examples/essential.ly`; `contract/05.01-adapter.md`, `contract/05.01-esempio.png`; ADR-0010.
- Modificati: `adapter/ly/smufl/profile.scm` (più rapido; radice e chiavi dallo schema),
  `src/smufl_core/profile.py` (idem), `__main__.py` (comando `mapping`), `tools/baseline.py`
  (`verify --with-adapter`), `.github/workflows/core.yml`, `adr/README.md`,
  `contract/01.03-contratto.md`, `contract/gate-04-profilo.md`, `ROADMAP.md`. Nessun test
  esistente, dato versionato o baseline modificati.

### Decisioni

- I glifi si sostituiscono nello stencil calcolato da LilyPond, invece di ricalcolarne il nome
  per versione (ADR-0010, al posto del punto 4 di ADR-0004).
- `\smuflLoad` richiede il file del font: è la risposta al rischio degli omonimi di 04.01.
- Numeri di pausa multimisura e di volta restano in Emmentaler: la specifica non assegna cifre.
- L'anchor delle code è usato già qui: senza, le code multiple si staccano dal gambo. Gli
  altri anchor sono della fase 06.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| 22 moduli di `tests/`, uno per processo (Python 3.13.0) | 0 | **505 test OK** (491 precedenti + 14 nuovi) |
| clone pulito di `316de8a` senza `.cache` | 0 | 505 test: 465 OK, 40 saltati (31 precedenti + 9 con LilyPond) |
| `adapter_check.py check` | 0 | 6 combinazioni, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond` | 0 | 152 casi, 0 problemi, con il lettore modificato |
| `lily_inventory.py check`; `smufl_mapping.py check`, `metrics --check`, `sheets --check`; `smufl_coverage.py cmaps --check`, `reports --check`; `corpus_requests.py check`, `sheet --check`; `ir_golden.py check`; `profile_cases.py check`; `font_metrics.py report --check`; `smufl_core verify`, `mapping --check` | 0 | identici |
| `adapter_check.py bench` (mediana di 3) | 0 | attivo: +20,0 % (2.26.0), +20,4 % (2.27.6); soglia M7 25 % |
| 16 mutazioni di `adapter.scm` e `smufl.ily`, più un controllo neutro | — | 15 colte; 1 senza effetto (`SegnoMark` nella lista: il suo stencil non è tra quelli riscritti); il controllo passa |

### Difetti trovati e corretti durante il lavoro

- Dinamiche e cifre alla scala sbagliata con `layout-set-staff-size`: `output-scale` del
  `\layout` non è l'unità dei suoi grob. Trovato dalla sonda, non a occhio.
- Overhead iniziale del 44 %, oltre la soglia: disegni riusati per layout, lettore più rapido,
  codice compilato in memoria. Soglia invariata.
- Cifre del tempo spostate di 0,006 spazi, trovato dal test con il font sintetico.
- Un primo giro di mutazioni non valeva, perché la base aveva un test rosso: ripetuto con un
  controllo neutro. Tre sopravvissute hanno portato a tre casi di test in più.

### Rischi e lavoro residuo

- Limiti in [05.01-adapter](contract/05.01-adapter.md): attacco dei gambi e armature con i
  valori di Emmentaler (fase 06), spessori (fase 07), segno, coda, pedale, arpeggio e graffe
  non sostituiti, `\stopped` e `\open`.
- Il primo `\smuflLoad` costa circa 0,25 s, che pesa di più sulle partiture brevi.
- LilyPond provato solo su macOS x86_64, in locale e in CI. In CI mancano i font bloccati: i due
  test dell'adapter con font reali (corpus essenziale, esempio) sono verificati solo in locale.

### Integrazione e CI

Autorizzate dall'utente. `main` (`a852426`) era antenato della punta di `task/05.01-adapter`:
`git merge --ff-only` e `git push` (`a852426..816af61`), senza force push né reset.

**Run CI 51014072984 su `816af61`: 13/13 success.** 12 job `core` (Ubuntu 24.04 e Windows 2025
× Python 3.10–3.14, macOS 15 Intel × 3.10 e 3.14): 505 test, 0 falliti; 40 saltati su Ubuntu e
macOS, come nel clone pulito, 43 su Windows. Job `lilypond` (macOS 15 Intel): 16 test, 14 OK e
2 saltati perché richiedono i font bloccati; `baseline.py verify --with-adapter`: 24 output,
0 problemi. Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 05

05.02 (scoping, due font, precedenze, font mancanti) e 05.03 (PDF e SVG, backend). ADR-0010 da
confermare al gate.

### Prossimo task autorizzato

05.02, solo su richiesta esplicita. Non avviato.

## Fase 05 / Task 05.02 — Scoping e lifecycle (2026-12-22)

- **Revisione iniziale/finale:** `e160985` su `main` / branch `task/05.02-scoping`, commit
  `c017b7f` (codice e test), `f4ffe47` (documenti) e questo registro. Prerequisito 05.01: PASS.
- **Stato:** **PASS del task**. Fase 05 aperta. Integrato in `main`; CI 13/13 success.
- **Documenti:** [05.02-scoping](contract/05.02-scoping.md);
  [ADR-0011](adr/ADR-0011-scoping.md), **proposta**.

### Criteri di accettazione

Test in `tests/test_adapter.py`, 2.26.0 e 2.27.6.

| Criterio | Esito | Evidenza |
|---|---|---|
| Più score | sì | `test_scores_books_and_paper`: `\layout` di file e di partitura, `\paper` di `\bookpart` e `\book` |
| Più documenti | sì | `test_documents_of_one_run_do_not_share_configuration`: 4 file in un'esecuzione, SVG e avvisi come compilati da soli |
| Due font | sì | `test_the_innermost_choice_wins`, `test_two_files_of_one_family_are_not_confused`; con Bravura e Leland `examples/two-fonts.ly`, controllato anche a occhio |
| Font assente | sì | `test_what_cannot_be_used_leaves_emmentaler` (05.01), `test_fallback_option`, `test_markup_without_a_glyph` |
| Nessuna contaminazione di configurazione | sì | come sopra; `test_switching_leaves_no_trace`: SVG identici con font caricato, scelto e annullato |
| Comportamento Emmentaler invariato | sì | `baseline.py verify` e `verify --with-adapter`: 24 output, 0 problemi |

### File

- Creati: `examples/two-fonts.ly`, `contract/05.02-scoping.md`, ADR-0011.
- Modificati: `adapter/ly/smufl/{smufl.ily,adapter.scm}`, `tests/test_adapter.py` (10 test
  nuovi, nessuno rimosso; il font sintetico ha un parametro per il nome CFF), `adr/README.md`,
  `contract/05.01-adapter.md`, `contract/01.03-contratto.md`, `ROADMAP.md`.

### Decisioni

- Il font è la proprietà di grob `smufl-font`; i transformer la leggono al disegno (ADR-0011).
- Per `\book` e `\bookpart`, che non accettano `\layout`: variabile `smufl-font` di `\paper`,
  attivata con `\smuflByVariable`.
- `\smuflSet fallback emmentaler|empty|error` va prima del caricamento, non prima di `\smuflOn`.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| 22 moduli di `tests/`, uno per processo (Python 3.13.0) | 0 | **515 test OK** (505 precedenti + 10 nuovi) |
| clone pulito di `f4ffe47` senza `.cache` | 0 | 515 test, 0 falliti, 50 saltati (40 precedenti + 10 nuovi con LilyPond) |
| `adapter_check.py check` | 0 | 6 combinazioni, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`; `smufl_core mapping --check`, `verify` | 0 | 0 problemi |
| `adapter_check.py bench` (mediana di 3) | 0 | attivo: +21,7 % (2.26.0), +20,6 % (2.27.6); soglia M7 25 % |
| 17 mutazioni di `adapter.scm` e `smufl.ily`, più un controllo neutro | — | 16 colte al primo giro; la diciassettesima (font non riabilitato al ricaricamento) dopo un caso di test in più |

### Difetti trovati e corretti

- Due font in contesti annidati: con il disegno di 05.01 vinceva il primo transformer, non il
  contesto più interno. Trovato analizzando il codice; risolto da ADR-0011.
- `\smuflOff` faceva il revert anche dei transformer di `\layout` e perdeva la scelta per
  variabile. Trovato dal test.

### Rischi e lavoro residuo

- Granularità non supportate in [05.02-scoping](contract/05.02-scoping.md): voce, gruppo di
  righi, sistema, pagina; l'override per voce o per tipo di simbolo non è provato.
- Il margine sulla soglia M7 si è ridotto (21,7 % contro 25 %).
- In CI mancano i font bloccati: `two-fonts.ly` si verifica solo in locale. Provato solo su macOS x86_64.
- Restano i limiti di 05.01 su geometria (fase 06) e spessori (fase 07).

### Integrazione e CI

Autorizzate dall'utente. `main` (`e160985`) era antenato della punta di `task/05.02-scoping`:
`git merge --ff-only` e `git push` (`e160985..f73e78a`), senza force push né reset.

**Run CI 51047737107 su `f73e78a`: 13/13 success.** 12 job `core`: 515 test, 0 falliti; 50
saltati su Ubuntu e macOS, 53 su Windows. Job `lilypond` (macOS 15 Intel): 26 test, 23 OK e
3 saltati perché richiedono i font bloccati; `baseline.py verify --with-adapter`: 24 output,
0 problemi. Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 05

05.03 (PDF e SVG, backend). ADR-0010 e ADR-0011 da confermare al gate.

### Prossimo task autorizzato

05.03, solo su richiesta esplicita. Non avviato.

## Fase 05 / Task 05.03 — Output e smoke test (2026-12-22)

- **Revisione iniziale/finale:** `192a84c` su `main` / branch `task/05.03-output`, commit
  `6cd8f31` (codice e test), `1a8a161` (documenti) e questo registro. Prerequisito 05.02: PASS.
- **Stato:** **PASS del task**. Fase 05 aperta. Integrato in `main`; CI 13/13 success.
- **Documenti:** [05.03-output](contract/05.03-output.md);
  [ADR-0012](adr/ADR-0012-backend.md), **proposta**.

### Criteri di accettazione

| Criterio | Esito | Evidenza |
|---|---|---|
| Artefatti reali e log | sì | `output_check.py check --keep .cache/output-05.03` (non versionato): PDF, PS, PNG, SVG e `log.txt` per combinazione |
| Confronto visivo | sì | [05.03-backend.png](contract/05.03-backend.png), controllato a occhio; rasterizzati con il Ghostscript di sistema, SVG con QuickLook |
| Nessun tofu o font non previsto | sì nei backend supportati | PDF: solo il font scelto e i testuali C059, tutti sottoinsiemi; codepoint incorporati = stampati |
| Failure dei backend esplicito | sì | backend `svg`: avviso ed Emmentaler, o errore con `fallback error` |

### File

- Creati: `corpus/output/smoke.ly`, `tools/output_check.py`, `contract/05.03-output.md`,
  `contract/05.03-backend.png`, ADR-0012.
- Modificati: `adapter/ly/smufl/{smufl.ily,adapter.scm}`, `tests/test_adapter.py`,
  `adr/README.md`, `contract/05.01-adapter.md`, `contract/05.02-scoping.md`, `ROADMAP.md`.
- Test esistenti: tre (`test_nothing_changes_unless_switched_on`,
  `test_switching_leaves_no_trace`, `test_documents_of_one_run_do_not_share_configuration`)
  confrontano SVG del backend `svg` con un font attivo e ora chiedono `svg-text keep`. Il terzo
  passava anche senza, ma a vuoto. Quattro test nuovi, nessuno rimosso.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| 22 moduli di `tests/`, uno per processo (Python 3.13.0) | 0 | 519 test OK; `test_adapter` ripetuto dopo le correzioni (28 OK) |
| clone pulito di `1a8a161` senza `.cache` | 0 | 519 test, 0 falliti, 54 saltati |
| `output_check.py check` | 0 | 54 combinazioni, 0 problemi |
| `adapter_check.py check` | 0 | 6 combinazioni, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`; `smufl_core mapping --check`, `verify` | 0 | 0 problemi |
| `adapter_check.py bench` (mediana di 3) | 0 | attivo: +21,4 % (2.26.0), +18,1 % (2.27.6); soglia M7 25 % |
| 5 mutazioni della diagnostica e un controllo neutro | — | 5 colte; il controllo passa |

### Difetti e scoperte

- Il backend `svg` produceva un SVG illeggibile senza il font installato, senza alcun avviso.
  Ora il font è rifiutato. **Cambia il comportamento di 05.01–05.02 per chi usa `--svg`.**
- PDF del backend predefinito con Leland: nessun ToUnicode. Documentato, non corretto.
- `-dbackend=cairo --pdf`: segfault di LilyPond con il font sintetico dei test, anche senza
  adapter. Il test sintetico esclude `cairo-pdf`; coperto in locale con i tre font reali.

### Rischi e lavoro residuo

- Limiti in [05.03-output](contract/05.03-output.md). `cairo-pdf` non è coperto in CI.
- Restano i limiti di 05.01 e 05.02: geometria (fase 06), spessori (fase 07), granularità.

### Integrazione e CI

Autorizzate dall'utente. `main` (`192a84c`) era antenato della punta di `task/05.03-output`:
`git merge --ff-only` e `git push` (`192a84c..0670ed3`), senza force push né reset.

**Run CI 51076191474 su `0670ed3`: 13/13 success.** 12 job `core`: 519 test, 0 falliti; 54
saltati su Ubuntu e macOS, 57 su Windows. Job `lilypond` (macOS 15 Intel): 30 test, 26 OK e
4 saltati perché richiedono i font bloccati; `baseline.py verify --with-adapter`: 24 output,
0 problemi. Il commit che registra questo esito modifica solo Markdown.

### Gate residuo della fase 05

I tre task sono svolti. Manca il gate di fase: verifica di tutti i criteri del macro-prompt e
conferma di ADR-0010, 0011 e 0012. La fase **non** è marcata PASS.

### Prossimo task autorizzato

Gate della fase 05, solo su richiesta esplicita. 06.01 non avviato.

## Fase 05 / GATE-05 — Gate di fase (2026-12-22)

- **Origine:** gate richiesto dall'utente dopo 05.03.
- **Revisione iniziale/finale:** `0d8da4a` su `main` (CI 51078444483 success) / branch
  `task/05-gate`, commit `90718d9` (nomi pubblici, test, documenti) e questo registro.
- **Stato della fase 05:** **PASS**, in locale e in CI (sotto).

### Criteri del gate

| Criterio | Esito | Evidenza |
|---|---|---|
| Adapter utilizzabile senza fork | sì | binari ufficiali 2.26.0 e 2.27.6; in un clone pulito, i soli passi documentati (profilo dalla CLI, `-I`) compilano `essential.ly` e `two-fonts.ly`: exit 0, nessun avviso |
| Limiti geometrici aperti documentati | sì | [05.01](contract/05.01-adapter.md) «Limiti», con la fase che li chiude |
| Non dichiarato pronto per la produzione | sì | [05.01](contract/05.01-adapter.md), ROADMAP |
| 05.01: esempio compilato, glifi dal font scelto, default invariato | sì | `adapter_check.py check` 0 problemi; `baseline.py verify --with-adapter` 24/24 |
| 05.02: più score e documenti, due font, font assente, nessuna contaminazione | sì | `tests/test_adapter.py` |
| 05.03: artefatti, confronto visivo, nessun tofu, backend espliciti | sì | `output_check.py check` 54 combinazioni, 0 problemi; CI 51076191474 |
| Override dell'utente prima dell'adapter (contratto §2–3) | sì, provato a mano | stencil proprio, colori, `\omit`, `transparent`, parentesi, `font-size`: come in Emmentaler |
| M7, soglia 25 % | sì, margine ridotto | cinque ripetizioni: +24,0 % e +21,0 % prima del commit, +20,9 % e +20,3 % dopo |
| Determinismo | sì | PDF e SVG cairo di corpus essenziale e smoke, due volte, tre font, due versioni: 0 differenze |
| Nomi pubblici fissati (contratto §1) | chiuso in questo gate | [01.03](contract/01.03-contratto.md), «Nomi fissati al GATE-05» |
| ADR-0010, 0011, 0012 | accettate | evidenze dei tre task, riverificate qui |

### Decisioni rinviate alla fase 05 dai gate precedenti

Cifre di pause multimisura e volta: restano in Emmentaler. Contesto: dalle proprietà del grob.
Costo del profilo: lettore più rapido e codice compilato in memoria. Formato del mapping:
`mapping.smufl.scm` generato. Schema e lettore: distribuiti in `adapter/ly/smufl`. Omonimi con
Pango: file del font obbligatorio e verificato.

### Modifiche

- `smufl-load-font` e `smufl-markup-glyph` diventano `smufl::load-font` e `smufl::markup-glyph`.
- Un test nuovo per le funzioni Scheme pubbliche (colto da una mutazione); nessuno modificato.
- Limite non documentato trovato dal gate: le teste a forme restano in Emmentaler con avviso.
- ADR-0010, 0011, 0012, `adr/README.md`, contratti 01.03 e 05.01, `ROADMAP.md`.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` su `90718d9` (Python 3.13.0) | 0 | **520 test OK** |
| clone pulito di `90718d9` senza `.cache` | 0 | 520 test, 0 falliti, 55 saltati |
| `adapter_check.py check`; `output_check.py check`; `baseline.py verify --with-adapter` | 0 | 0 problemi |
| su `0d8da4a`: `baseline.py verify`, `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core mapping --check` e `verify`, `lily_inventory.py check`, `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check` | 0 | 0 problemi, identici |
| due partiture di prova (override; notazione rara: abbellimenti, cue, teste speciali, microtoni, percussioni, intavolatura, mensurale), Bravura, due versioni | 0 | nessun crash; controllo visivo a campione su 2.26.0 |

### Integrazione e CI

Autorizzate dall'utente. `main` (`0d8da4a`) era antenato della punta di `task/05-gate`:
`git merge --ff-only` e `git push` (`0d8da4a..b234708`), senza force push né reset.

**Run CI 51095139541 su `b234708`.** Primo tentativo: 12 job success, `core (macos-15-intel,
Python 3.14)` annullato senza eseguire alcun passo («The job was not acquired by Runner of type
hosted even after multiple attempts»). Rilanciato il solo job: **13/13 success**. 12 job `core`:
520 test, 0 falliti; 55 saltati su Ubuntu e macOS, 58 su Windows. Job `lilypond`: 31 test, 27 OK
e 4 saltati perché richiedono i font bloccati; `baseline.py verify --with-adapter`: 24 output,
0 problemi. Il commit che registra questo esito modifica solo Markdown.

### Rischi e lavoro residuo

- Geometria (fase 06), spessori (fase 07), notazione avanzata (fase 08).
- Il margine su M7 è piccolo: le fasi 06 e 07 aggiungono lavoro per grob.
- LilyPond provato solo su macOS x86_64; font reali e `cairo-pdf` non coperti in CI.
- Riserve residue: ADR-0005 provvisoria, build da sorgente bloccante per la fase 09.

### Prossimo task autorizzato

06.01, solo su richiesta esplicita. Non avviato.

## Fase 06 / Task 06.01 — Teste, gambi e flag (2026-12-22)

- **Revisione iniziale/finale:** `8f2c11a` su `main` / branch `task/06.01-anchors`, commit
  `83c02a7` (tolleranza, prima dei test), `4873f77` (codice e test), `4107872` (documenti) e
  questo registro. Prerequisito fase 05: PASS (GATE-05).
- **Stato:** **PASS del task**. Fase 06 aperta. Integrato in `main`; CI 13/13 success.
- **Documenti:** [06.01-anchor](contract/06.01-anchor.md);
  [ADR-0013](adr/ADR-0013-anchor.md), **proposta**.

### Criteri di accettazione

| Criterio | Esito | Evidenza |
|---|---|---|
| Fixture su almeno due font | sì, tre | `corpus/anchors/anchors.ly`; Bravura, Leland, Petaluma; 2.26.0 e 2.27.6 |
| Coincidenza numerica entro tolleranza fissata prima | sì | 0,001 spazi (`83c02a7`); `anchor_check.py`: scarto massimo 0,00024, 0 problemi |
| Niente gap o overlap inattesi nelle immagini | sì | [06.01-anchor.png](contract/06.01-anchor.png) e ritagli controllati a occhio; code mai più vicine alla testa che con Emmentaler (misurato) |

Lo stesso corpus, con l'adapter precedente, dava da 68 a 82 attacchi fuori tolleranza per
combinazione, fino a 0,48 spazi.

### File

- Creati: `corpus/anchors/anchors.ly`, `tools/anchor_check.py`, `contract/06.01-anchor.md`,
  `contract/06.01-anchor.png`, ADR-0013.
- Modificati: `adapter/ly/smufl/adapter.scm`, `tests/test_adapter.py` (quattro test nuovi,
  nessuno rimosso; il font sintetico accetta altri anchor), `adr/README.md`,
  `contract/05.01-adapter.md`.

### Decisioni

- Anchor su `NoteHead.stem-attachment` e `Stem.length`, solo per i glifi sostituiti; il valore
  dato dall'utente prevale.
- I gambi con coda si allungano secondo la specifica, e di quanto la coda del font sporgerebbe
  oltre quella di Emmentaler: **alcuni gambi sono più lunghi che in LilyPond**.
- Ripieghi senza anchor dichiarati in ADR-0013.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` (Python 3.13.0) | 0 | **524 test OK** (520 precedenti + 4 nuovi); dopo, un test reso più severo e `test_adapter.LilyPondTest` ripetuto |
| clone pulito di `4107872` senza `.cache` | 0 | 524 test, 0 falliti, 59 saltati |
| `anchor_check.py` | 0 | 6 combinazioni, 74 gambi ciascuna, 0 problemi |
| `adapter_check.py check`; `output_check.py check` | 0 | 6 e 54 combinazioni, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `smufl_core verify`; `mapping --check` | 0 | OK, identico |
| `adapter_check.py bench --repeat 5` | 0 | attivo: +17,4 % (2.26.0), +21,2 % (2.27.6); soglia M7 25 % |
| 7 mutazioni e un controllo neutro | — | 6 colte, due dopo aver reso più severo un test; la settima (controllo sul solo stencil) non cambia il comportamento |

### Difetti trovati e corretti durante il lavoro

- Con gli anchor ma senza allungare il gambo, le code SMuFL coprivano la testa più di
  Emmentaler. Trovato da un assert aggiunto dopo il primo giro di immagini.
- Il taglio delle acciaccature non seguiva la coda.

### Rischi e lavoro residuo

- Gap per la fase 10 in [06.01-anchor](contract/06.01-anchor.md): markup `\note`, teste a forme,
  `splitStem…`, lunghezze e travature che non conoscono il font, `X-extent` di `Flag`.
- LilyPond provato solo su macOS x86_64; con i font reali gli attacchi si verificano solo in
  locale (in CI mancano i font bloccati, restano i test con il font sintetico).

### Integrazione e CI

Autorizzate dall'utente. `main` (`8f2c11a`) era antenato della punta di `task/06.01-anchors`:
`git merge --ff-only` e `git push` (`8f2c11a..004ed86`), senza force push né reset.

**Run CI 51111511503 su `004ed86`: 13/13 success.** 12 job `core`: 524 test, 0 falliti; 59
saltati su Ubuntu e macOS, 62 su Windows. Job `lilypond`: 35 test, 30 OK e 5 saltati perché
richiedono i font bloccati; `baseline.py verify --with-adapter`: 24 output, 0 problemi. Il commit
che registra questo esito modifica solo Markdown.

### Gate residuo della fase 06

06.02 (bounding box e collisioni) e 06.03 (registrazione e scala). ADR-0013 da confermare al
gate. La fase **non** è marcata PASS.

### Prossimo task autorizzato

06.02, solo su richiesta esplicita. Non avviato.

## Fase 06 / task 06.02 — Bounding box e collisioni (2026-12-22)

- **Revisione:** da `1186568` (`main`) al branch `task/06.02-collisions` (`19512e3`, `d26434f`,
  `eb45382`, `8994bfa`), poi integrato in `main`.
- **Stato:** **PASS del task**, con un residuo dichiarato (Leland, sotto). Fase 06 aperta. Integrato in `main`; CI 13/13 success.
- **Documenti:** [06.02-collisioni](contract/06.02-collisioni.md);
  [ADR-0014](adr/ADR-0014-collisioni.md), **proposta**.

### Criteri di accettazione

| Criterio | Esito | Evidenza |
|---|---|---|
| Overlap previsto / non previsto | sì, con un residuo | `collision_check.py`: tagli addizionali nelle teste richiesti; nessuna sovrapposizione nuova salvo il caso dichiarato |
| Bbox negative | sì | font sintetico con glifi interamente a sinistra dell'origine; hanno fatto emergere un errore nello strumento, corretto |
| Alterazioni in accordi | sì | corpus, tre font, due versioni; test con font sintetico |
| Confronto geometrico | sì | 130 distanze interne uguali a Emmentaler entro 0,001 spazi |
| Confronto visivo | sì | [prima](contract/06.02-prima.png), [ora](contract/06.02-dopo.png) (Petaluma) |
| Unsupported registrati | sì | [06.02-collisioni](contract/06.02-collisioni.md), ultima sezione |

### Difetto trovato

L'adapter del 05.01 rimetteva ogni glifo di un grob composto al centro di quello di Emmentaler:
distanze sbagliate fino a 0,56 spazi e parentesi sovrapposte in Petaluma fino a 0,24. Con lo
strumento finale il codice precedente dà 126 (Bravura), 130 (Leland) e 161 (Petaluma) problemi;
ora 0, più 2 sovrapposizioni dichiarate in Leland.

### File

- Creati: `corpus/collisions/collisions.ly`, `tools/collision_check.py`,
  `contract/06.02-collisioni.md`, `06.02-prima.png`, `06.02-dopo.png`, ADR-0014.
- Modificati: `adapter/ly/smufl/adapter.scm`, `tests/test_adapter.py` (quattro test nuovi,
  nessuno rimosso), `adr/README.md`, `contract/05.01-adapter.md`, `contract/06.01-anchor.md`.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` (Python 3.13.0) | 0 | **528 test OK** (524 precedenti + 4 nuovi) |
| clone pulito di `eb45382` senza `.cache` | 0 | 528 test OK, 63 saltati |
| `collision_check.py` | 0 | 6 combinazioni, 0 problemi, 2 dichiarati per versione in Leland |
| `anchor_check.py`; `adapter_check.py check`; `output_check.py check` | 0 | 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | |
| `smufl_core verify`; `mapping --check` | 0 | |
| `adapter_check.py bench --repeat 5` | 0 | attivo: +20,4 % (2.26.0), +22,3 % (2.27.6); soglia M7 25 % |
| 4 mutazioni e un controllo neutro | — | tutte colte (due solo dal test diretto della funzione, non dal corpus) |

### Rischi e lavoro residuo

- Leland, semicroma col gambo in giù: coda nella propria testa per 0,027–0,029 spazi.
  Eccezione nominata nello strumento, con limite 0,029.
- Su partiture piene di armature e parentesi il costo supera la soglia M7 (+57 % su un caso
  breve costruito apposta; il codice precedente già +41 %). M7 è misurata sul benchmark 05.01.
- Lo strumento è cambiato dopo il commit della tolleranza, che è invariata (dettagli nel
  contratto).
- `Parentheses`, spessore e lunghezza dei tratti (fase 07), intavolature e percussioni (06.03).
- Le skyline vengono da LilyPond: provate solo su macOS x86_64.

### Integrazione e CI

Autorizzate dall'utente. `main` (`1186568`) era antenato della punta di
`task/06.02-collisions`: `git merge --ff-only` e `git push` (`1186568..8994bfa`), senza force
push né reset.

**Run CI 51130609439 su `8994bfa`: 13/13 success.** 12 job `core`: 528 test, 0 falliti; 63
saltati su Ubuntu e macOS, 66 su Windows. Job `lilypond`: 39 test, 33 OK e 6 saltati;
`baseline.py verify --with-adapter`: 24 output, 0 problemi. Il commit che registra questo esito
modifica solo Markdown.

### Gate residuo della fase 06

06.03 (registrazione e scala). ADR-0013 e ADR-0014 da confermare al gate. La fase **non** è
marcata PASS.

### Prossimo task autorizzato

06.03, solo su richiesta esplicita. Non avviato.

## Fase 06 / task 06.03 — Registrazione di simboli e scala (2026-12-22)

- **Revisione:** da `70184a4` (`main`) al branch `task/06.03-registration` (`a02a178`, poi i
  commit della correzione e dei documenti, `abbf650`, e questa registrazione), poi integrato in `main`.
- **Stato:** **PASS del task**, con limiti dichiarati. Fase 06 aperta: manca il gate. Integrato in `main`; CI 13/13 success.
- **Documenti:** [06.03-registrazione](contract/06.03-registrazione.md);
  [ADR-0015](adr/ADR-0015-registrazione.md), **proposta**.

### Criteri di accettazione

| Criterio | Esito | Evidenza |
|---|---|---|
| Corpus per scala e almeno due font | sì, tre | `corpus/registration/registration.ly`; Bravura, Leland, Petaluma; 2.26.0 e 2.27.6; `magnifyStaff`, 14, 26, `fontSize` |
| Report di misure e immagini | sì | `registration_check.py`; [06.03-registrazione.png](contract/06.03-registrazione.png) |
| Nessuna correzione globale arbitraria di offset | sì | solo `opticalCenter` o metà avanzamento, dai dati del font |
| Presenza distinta da posizionamento | sì | due esiti separati nello strumento; `RegistrationRulesTest` |

### Difetti trovati e corretti

- Dinamiche centrate col riquadro invece che su `opticalCenter`: fino a 0,92 spazi.
- Corone su pause di battuta intera e su cesure stampate in Emmentaler.

### File

- Creati: `corpus/registration/registration.ly`, `tools/registration_check.py`,
  `contract/06.03-registrazione.md`, `06.03-registrazione.png`, ADR-0015.
- Modificati: `adapter/ly/smufl/adapter.scm`, `tests/test_adapter.py` (cinque test nuovi,
  nessuno rimosso), `adr/README.md`, `contract/05.01-adapter.md`, `ROADMAP.md`.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` | 0 | **533 test OK** (528 precedenti + 5 nuovi). Il primo giro: 2 fallimenti di un test nuovo (una pausa assente dal font sintetico), corretto il test |
| clone pulita di `abbf650` senza `.cache` | 0 | 533 test OK, 67 saltati |
| `registration_check.py` | 0 | 6 combinazioni, 481 grob, 0 assenti, 0 fuori tolleranza |
| `anchor_check.py`; `collision_check.py` | 0 | 0 problemi (2 dichiarati per versione in Leland) |
| `adapter_check.py check`; `output_check.py check` | 0 | 0 problemi; 54 combinazioni |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `smufl_core verify`; `mapping --check` | 0 | |
| `adapter_check.py bench --repeat 5` | 0 | attivo: +23,2 % (2.26.0), +23,1 % (2.27.6); l'adapter precedente, subito dopo: +26,0 % e +22,6 % |
| 7 mutazioni e un controllo neutro | — | tutte colte, due dopo aver reso più severo un test |

### Rischi e lavoro residuo

- Chiave di `TabStaff` in Emmentaler senza avviso con `\smuflOn`: serve `\smuflStaffUse`.
- Varianti ottiche (Bravura `ss01`) e varianti stilistiche non selezionate.
- M7: margine di circa 2 punti sulla soglia del 25 %, con misure che oscillano di altrettanto.
- Altri elementi non sostituiti: [06.03-registrazione](contract/06.03-registrazione.md).
- LilyPond provato solo su macOS x86_64.

### Integrazione e CI

Autorizzate dall'utente. `main` (`70184a4`) era antenato della punta di
`task/06.03-registration`: `git merge --ff-only` e `git push` (`70184a4..202f01b`), senza force
push né reset.

**Run CI 51148039281 su `202f01b`: 13/13 success.** 12 job `core`: 533 test, 0 falliti; 67
saltati su Ubuntu e macOS, 70 su Windows. Job `lilypond`: 43 test, 36 OK e 7 saltati;
`baseline.py verify --with-adapter`: 24 output, 0 problemi. Il commit che registra questo esito
modifica solo Markdown.

### Gate residuo della fase 06

Gate di fase: verifica dei criteri dei tre task, decisione su ADR-0013, 0014 e 0015, gap per la
fase 10 raccolti dai tre contratti. La fase **non** è marcata PASS.

### Prossimo task autorizzato

Gate di fase 06, solo su richiesta esplicita. Non avviato.

## Fase 06 / GATE-06 — Gate di fase (2026-12-22)

- **Origine:** gate richiesto dall'utente dopo 06.03.
- **Revisione iniziale/finale:** `c284ec5` su `main` / branch `task/06-gate`, commit `51d36d2`
  (documenti, ADR e una riga di `anchor_check.py`) e questo registro.
- **Stato della fase 06:** **PASS**, in locale e in CI (sotto).

### Criteri del gate

| Criterio | Esito | Evidenza |
|---|---|---|
| 06.01: due font, coincidenza entro tolleranza, niente gap o overlap inattesi | sì, tre font | `anchor_check.py` 0 problemi, sul suo corpus e sul corpus essenziale |
| 06.02: overlap, bbox negative, accidentali in accordi, unsupported | sì, con il residuo di Leland | `collision_check.py` 0 problemi, 2 dichiarati per versione; `tests/test_adapter.py` |
| 06.03: corpus per scala, misure, nessun offset arbitrario | sì | `registration_check.py` 6 combinazioni, 481 grob, 0 fuori tolleranza |
| Anchor e metriche del corpus essenziale verificati | sì | [gate-06](contract/gate-06.md): ogni differenza spiegata, nessuna modifica all'adapter |
| Gap non risolvibili qualificati e tracciati per la fase 10 | sì | [gate-06](contract/gate-06.md), G1–G11 |
| ADR-0013, 0014, 0015 | accettate | evidenze dei tre task, riverificate qui |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` su `c284ec5` (Python 3.13.0) | 0 | 533 test OK |
| clone pulito di `51d36d2` senza `.cache` | 0 | 533 test OK, 67 saltati |
| su `c284ec5`: `anchor_check.py`, `collision_check.py`, `registration_check.py`, `adapter_check.py check`, `output_check.py check` | 0 | 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify` e `mapping --check`, `smufl_mapping.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_coverage.py reports --check` | 0 | identici |
| `adapter_check.py bench --repeat 5` | 0 | attivo: +23,0 % (2.26.0), +23,2 % (2.27.6); soglia 25 % |
| i tre strumenti di misura sul corpus essenziale (comando in [gate-06](contract/gate-06.md)) | 0 | 30 esecuzioni; 5 con segnalazioni, tutte spiegate |

### Integrazione e CI

Autorizzate dall'utente. `main` (`c284ec5`) era antenato della punta di `task/06-gate`:
`git merge --ff-only` e `git push` (`c284ec5..ee1522e`), senza force push né reset.

**Run CI 51162284596 su `ee1522e`.** Primo tentativo: 12 job success, `core (macos-15-intel,
Python 3.10)` annullato senza eseguire alcun passo («The job was not acquired by Runner of type
hosted even after multiple attempts»). Rilanciato il solo job: **13/13 success**. 12 job `core`:
533 test, 0 falliti; 67 saltati su Ubuntu e macOS, 70 su Windows. Job `lilypond`: 43 test, 36 OK
e 7 saltati; `baseline.py verify --with-adapter`: 24 output, 0 problemi. Il commit che registra
questo esito modifica solo Markdown.

### Rischi e lavoro residuo

- Gruppi di più battute di pausa: distanze diverse da Emmentaler fino a 0,33 spazi (G11).
- Margine di circa 2 punti su M7: la fase 07 aggiunge lavoro per grob.
- Il confronto sul corpus essenziale non è in CI: richiede i font bloccati.
- LilyPond provato solo su macOS x86_64; riserve su ADR-0005 e build da sorgente invariate.

### Prossimo task autorizzato

07.01, solo su richiesta esplicita. Non avviato.

## Task SVG.01 — Audit architetturale del SVG (2026-12-23)

- **Origine:** task chiesto dall'utente dopo il GATE-06.
- **Revisione iniziale/finale:** `230070c` su `main` / branch `task/svg.01-audit`: `9339e2c` (tolleranze e
  corpus, prima dei confronti), `8cd994f` (prototipi, strumenti, misure), `f5d9a3e` (documenti) e il
  commit che registra l'approvazione. Nessun merge.
- **Stato del task:** **PASS**; architettura **approvata** (sotto). Le piattaforme non provate passano a
  SVG.03.
- **Prerequisiti:** GATE-06 (`ee1522e`) antenato di `main`; `main` uguale a `origin/main` e pulito;
  ultima run CI registrata, verde.

### File

- Creati: `docs/implementation/contract/svg.01-{audit,architecture,decision-matrix}.md`,
  `svg.01-confronto.png`, `adr/ADR-0016-svg.md`, `corpus/svg/`, `experiments/svg.01/`,
  `tests/test_svg_audit.py`.
- Modificati: `adr/README.md`, `ROADMAP.md`, questo registro.
- Non modificati: `adapter/`, `src/`, `tools/`, `data/`, test esistenti, baseline, CI, ADR-0012.

### Esito

- Causa: `Pango_font::text_stencil` avvolge in `utf-8-string` il testo senza `font-encoding` musicale, e
  il backend `svg` lo scrive come `<text>`. Dimostrata con un backend non modificato (`svgfont`).
- Dieci varianti compilate per tre font e due versioni; 2684 glifi per variante misurati.
- Raccomandata C (`path` da un file del core); alternativa praticabile Cairo. Nessun C++ necessario.
- ADR-0016 proposta dall'audit e poi accettata dall'utente (sotto).

### Criteri

| Criterio | Esito | Evidenza |
|---|---|---|
| comportamento attuale riprodotto; causa nei sorgenti; percorso documentato | sì | [svg.01-audit](contract/svg.01-audit.md) §1–2 |
| strategie A–F analizzate, ipotesi decisive provate | sì; C++ solo analisi | audit §4, [matrice](contract/svg.01-decision-matrix.md) |
| point-and-click e browser | sì, Chrome e WebKit; altri non provati | audit §4 |
| WebAssembly | solo analisi; provata la compilazione senza Ghostscript | audit §4 |
| geometria, prestazioni, sicurezza, licenze | sì | audit §4–7 |
| raccomandazione, alternativa, piano di SVG.02 | sì | [architettura](contract/svg.01-architecture.md) |
| nessuna regressione, test esistenti | sì | sotto |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `proto.py build` | 0 | 60 combinazioni, 2 pagine ciascuna, 0 avvisi |
| `inspect_svg.py geometry` / `structure` | 0 / 0 | 0 glifi mancanti; 0 oltre 0,001 per `path`, `path-cairo`, `use`, `native-use` |
| `cases.py` | 0 | risposte in `results/cases.json`; i `NO` sono Cairo oltre tolleranza e le injection di LilyPond |
| `chrome.mjs`, `webkit.swift`, `browser_report.py` | 0 | 80 pagine per motore, 0 richieste di rete |
| `bench.py`, `browser_cost.mjs`, `read_cost.py` | 0 | `experiments/svg.01/results/` |
| `unittest discover -s tests` (Python 3.13.0) | 0 | 539 test OK (533 e 6 nuovi) |
| clone pulito di `8cd994f` con questi documenti, senza `.cache` | 0 | 539 test OK, 67 saltati |
| `anchor_check.py`, `collision_check.py`, `registration_check.py`, `adapter_check.py check`, `output_check.py check` | 0 | 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify` e `mapping --check`, `smufl_mapping.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_coverage.py reports --check` | 0 | identici |
| `adapter_check.py bench --repeat 5`, due volte | 0 | attivo: +23,1 % e +17,5 % (2.26.0), +24,4 % e +23,3 % (2.27.6); soglia 25 % |

Il primo `bench` aveva valori intermedi instabili (2.27.6 «loaded, not on» +30,4 %), con il portatile a
batteria e carico di fondo: per questo è stato ripetuto. L'adapter è lo stesso del GATE-06.

Errori incontrati e corretti nei prototipi: un commento Scheme non ammesso in un file `.ily`; i
contorni di Cairo sbagliati oltre una certa grandezza (ora sempre alla stessa); 2.26.0 oltre 15 s a
pagina con un font SVG grande, per cui quelle due varianti sono state misurate due volte sole.

### Rischi e lavoro residuo

- Non provati: Firefox, Safari come applicazione, telefoni, Windows, Linux, WebAssembly, `textedit://`
  con un editor, `lilypond-book`, WOFF2. Build da sorgente ancora bloccata.
- LilyPond chiama *legacy* il backend `svg` nelle note di 2.27.6.
- `path` raddoppia la dimensione dei file; rimedio possibile dopo: `<defs>`/`<use>`.
- LilyPond non tratta URL, nomi di font e `output-attributes` nel SVG: preesistente, documentato.

### Prossimo task autorizzato

**SVG.02 — autorizzato, non avviato.** Istruzioni complete per chi lo esegue, senza bisogno di altro
contesto: [operativi/svg/svg.02.md](operativi/svg/svg.02.md). SVG.03, GATE-SVG, il merge in `main` e la
fase 07 restano da autorizzare.

### Approvazione dell'architettura (2026-12-23)

L'utente ha approvato formalmente l'architettura C di ADR-0016 e chiesto di registrarla, di rendere
autosufficiente la documentazione di SVG.02 e di pubblicare il branch `task/svg.01-audit`; nessun
merge, SVG.02 non avviato.

- ADR-0016 accettata; ADR-0012 resta in vigore finché SVG.02 non è integrato.
- Creato `operativi/svg/svg.02.md`. Aggiornati ADR-0012 (solo il rinvio), ADR-0016, indice delle ADR,
  roadmap, README del pacchetto, i tre contratti `svg.01-*` e questo registro. Solo Markdown.
- Precisato rispetto al piano di SVG.01, leggendo il codice da modificare: i contorni si indicano con il
  **nome** del glifo e non con il codepoint, perché le voci di uno schema hanno per chiave un simbolo o
  una stringa; il codice nuovo sta in un file letto solo con `svg`, perché ogni riga in più di
  `adapter.scm` si compila per tutti i formati e il margine su M7 è di 1–2 punti.
- Lo schema del file di contorni scritto in `svg.02.md` è stato provato fuori dal repository con i lettori
  attuali: valido in Python e in Scheme (2.26.0 e 2.27.6) per i tre font.
- `python3 -m unittest discover -s tests`: 539 test, exit 0. Gli altri controlli non sono stati ripetuti,
  perché cambia solo Markdown.

## Task SVG.02 (2026-12-23)

Glifi SMuFL come contorni nel backend `svg` ([svg.02-implementazione](contract/svg.02-implementazione.md)),
secondo [ADR-0016](adr/ADR-0016-svg.md). Fasi e gate invariati.

- **Revisione iniziale/finale:** `23e842f` (`task/svg.01-audit`) / branch `task/svg.02-implementation`:
  `6122133` (file di contorni, core), `06a7043` (adapter), `4b90e5c` (strumenti di misura) e il commit di
  questi documenti. Nessun push, nessun merge.
- **Stato del task:** **PASS**, con la precisazione sui tempi scritta sotto.
- **Prerequisiti:** `git status` pulito; binari 2.26.0 e 2.27.6 (x86_64) e i tre font con gli SHA-256 del
  brief; 539 test verdi prima delle modifiche.

### File

- Creati: `adapter/ly/smufl/outlines.scm` e `outlines-schema-1.scm`, `src/smufl_core/outlinefile.py`,
  `tests/test_outline_file.py`, `tests/test_svg_outlines.py`, `contract/svg.02-implementazione.md`.
- Modificati: `adapter.scm`, `smufl.ily`, `profile.scm`; `profile.py`, `__main__.py`;
  `tools/{adapter_check,output_check,profile_corpus}.py`; `tests/test_adapter.py` (il nuovo file Scheme
  nel controllo di sicurezza); `experiments/svg.01/{proto,bench,cases}.py` e README;
  `.github/workflows/core.yml`; `contract/05.03-output.md`, ADR-0012, ADR-0016 e indice, `ROADMAP.md`,
  intestazione di `svg.02.md`, questo registro.
- Non modificati: profilo formato 1, `data/`, baseline, corpus.

### Criteri

| Criterio | Esito | Evidenza |
|---|---|---|
| nessun codepoint privato né riferimento esterno; tre font, due versioni | sì | `inspect_svg.py structure`, `output_check.py`, `test_svg_outlines` |
| scarto ≤ 0,001 spazi, 0 glifi mancanti, CFF e TrueType | sì | 2684 glifi, massimo 0,00045; TrueType 0,00012 |
| tolti i glifi musicali, uguale a `svg-text keep` | sì | byte |
| stessi link; `output-attributes` conservati | sì | 341/345 link e 4 gruppi, come `text` |
| senza file di contorni: SVG di prima, avviso con il rimedio | sì | `output_check.py`, `test_svg_outlines` |
| file ostile o di altro font rifiutato con un codice | sì | `test_outline_file`, `test_svg_outlines` |
| altri backend invariati; font spento uguale a LilyPond | sì | confronto prima/dopo, `baseline.py verify --with-adapter` |
| tempo misurato, non peggiore del prototipo | sì rispetto ai valori del brief; vedi sotto | `bench.py` |
| test verdi, M7 ≤ 25 %, nessuna dipendenza nuova | sì | 560 test; M7 massima +23,0 % |

**Tempi.** Contro i valori del brief: 9 pagine 5,68 s (5,71), 3 pagine 1,60 s (1,59, dentro la
dispersione). Contro il prototipo ricompilato nella stessa corsa, l'adapter è più lento di 0,03–0,10 s
(2,5–5 %) sugli spartiti brevi e più veloce sulle 9 pagine. Chi legge il criterio in questo secondo modo
deve considerare il task PARTIAL.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` (Python 3.13.0) | 0 | 560 test OK |
| clone pulito di `4b90e5c`, senza `.cache` | 0 | 560 test OK, 77 saltati |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py` | 0 | 0 problemi |
| `output_check.py check` | 0 | 60 combinazioni, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify` e `mapping --check`, `smufl_mapping.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_coverage.py reports --check` | 0 | identici |
| `adapter_check.py bench --repeat 5`, due volte | 0 | attivo: +23,0 % e +20,7 % (2.26.0), +21,1 % e +20,9 % (2.27.6) |
| `proto.py build`, `inspect_svg.py geometry` e `structure`, `cases.py fonts same_layout truetype transforms` | 0 | variante `adapter` tutta `ok`; i `NO` sono quelli noti di Cairo |
| `bench.py` (due corse) | 0 | tabella nel documento |

I controlli sono stati eseguiti su `4b90e5c`. Dopo cambiano solo Markdown: ripetuti `tests.test_audit` e
`tests.test_svg_audit` (exit 0) e verificati i link relativi dei file toccati.

### Rischi e lavoro residuo

- CI non eseguita sul branch (nessun push); provati solo i binari macOS x86_64.
- I browser non sono stati riprovati: i file sono uguali a quelli del prototipo ricompilato ora.
- SVG più grandi che con `keep` (contorni ripetuti); `<defs>`/`<use>` resta rinviato.
- Errori di LilyPond su URL, nomi di font e `output-attributes` nel SVG: preesistenti, non toccati.

### Prossimo task autorizzato

Nessuno. Push, merge in `main`, SVG.03, GATE-SVG e fase 07 restano da autorizzare.

## Task SVG.02, revisione prima della chiusura (2026-12-23)

Richiesta dell'utente: validare tutti i contorni prima di disegnare, lasciando pigra la traduzione, e
versionare il confronto degli altri backend. Soglie invariate, strategia D non implementata, SVG.03 non
avviato. **Sostituisce l'esito della voce precedente.**

- **Revisione iniziale/finale:** `87485c0` (pubblicato su `origin` su richiesta; CI verde, run
  51304932041) / `3d57188` (validazione), `9b493f0` (`tools/invariance_check.py`), `f62651f`
  (`preflight_cost.py`) e il commit di questi documenti. **Non pubblicati:** push e merge da approvare.
- **Stato del task:** **PARTIAL**. Non soddisfatto: «tempo non peggiore del prototipo» nel confronto
  diretto (adapter più lento di 0,05–0,17 s su tutti gli spartiti). Il resto è soddisfatto.

### File

- Creati: `tools/invariance_check.py`, `tests/test_invariance_check.py`,
  `experiments/svg.01/preflight_cost.py`.
- Modificati: `adapter/ly/smufl/outlines.scm` e `adapter.scm`, `tests/test_svg_outlines.py`,
  `tests/test_outline_file.py`, `experiments/svg.01/README.md`, `contract/svg.02-implementazione.md`,
  `contract/05.03-output.md`, `ROADMAP.md`, questo registro.

### Esito

- Ogni stringa del file è controllata al caricamento con un'espressione regolare di LilyPond; un file
  malformato lascia tutta la partitura in Emmentaler. La traduzione in stencil resta al primo disegno.
- Regressione: `test_a_bad_outline_refuses_the_whole_score` fallisce con l'adapter di `87485c0` (che
  produceva la partitura ibrida) e passa con l'attuale.
- Costo del controllo: 0,05 s (Bravura), 0,01 s (Leland), 0,04 s (Petaluma).
- Uscita con i font fissati invariata: 12 SVG identici a quelli del prototipo e dell'adapter di prima.

### Comandi eseguiti (su `f62651f`)

| Comando | Exit | Esito |
|---|---|---|
| `invariance_check.py` | 0 | 54 confronti con `230070c`, 0 diversi; 12 controlli negativi, 0 ciechi |
| `unittest discover -s tests` | 0 | 564 test OK |
| clone pulito di `f62651f`, senza `.cache` | 0 | 564 test OK, 78 saltati |
| `adapter_check.py check`, `output_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py` | 0 | 0 problemi; 60 combinazioni di uscita |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify` e `mapping --check`, `smufl_mapping.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_coverage.py reports --check` | 0 | identici |
| `preflight_cost.py --repeat 7` | 0 | tabella nel documento |
| `adapter_check.py bench --repeat 5`, due volte | 0 | attivo: +23,0 % e +19,8 % (2.26.0), +22,4 % e +22,8 % (2.27.6); soglia 25 % |
| `bench.py`, due corse | 0 | tabella nel documento |
| `proto.py build`, `inspect_svg.py geometry` e `structure`, `cases.py fonts same_layout truetype transforms` | 0 | adapter: 0 oltre 0,001; i `NO` sono i quattro noti di Cairo |

### Rischi e lavoro residuo

- La CI non ha girato sui commit di questa revisione.
- La grammatica dei contorni è scritta in Python e in Scheme; l'accordo è verificato su 4000 mutazioni e
  sulle lunghezze al limite, non dimostrato.
- Restano i limiti della voce precedente (solo macOS x86_64 per LilyPond, browser non riprovati).

### Prossimo task autorizzato

Nessuno. L'utente decide se accettare il distacco sui tempi e chiudere SVG.02; push, merge, SVG.03,
GATE-SVG e fase 07 restano da autorizzare.

## SVG.02: approvazione con deroga e brief di SVG.03 (2026-12-23)

L'utente ha **approvato SVG.02**, accettando esplicitamente lo scostamento di prestazioni rispetto al
prototipo di SVG.01 per la maggiore robustezza data dalla validazione preventiva.

- **Stato: PASS WITH WAIVER.** Sostituisce il PARTIAL della voce precedente, che resta come registro. Il
  criterio «tempo non peggiore del prototipo» resta **non soddisfatto** e derogato
  ([deroga](contract/svg.02-implementazione.md#deroga-sui-tempi)). Nessuna soglia né criterio modificato.
- **Aperte:** memoria, dimensioni degli SVG, strategia D.
- **CI:** run 51316079261 sul codice `7654c6a` ancora in corso alla scrittura (7 job su 13 verdi, 0
  falliti); il push di questo commit la annulla e ne avvia una sullo stesso codice, il cui esito **non è
  registrato qui**.
- **Autorizzati:** commit finale e push di `task/svg.02-implementation`. **Non autorizzati:** merge,
  SVG.03.
- **Revisione:** codice `7654c6a` invariato; questa voce aggiunge solo Markdown: ADR-0016 e indice,
  `ROADMAP.md`, `svg.02-implementazione.md`, intestazioni di `svg.02.md` e `svg.01-architecture.md`, il
  nuovo brief autonomo [operativi/svg/svg.03.md](operativi/svg/svg.03.md), questo registro.
- **Verifiche:** `tests.test_audit`, `tests.test_svg_audit`, `tests.test_invariance_check` (exit 0);
  link relativi dei file toccati e percorsi citati nel brief esistenti. Gli altri controlli sono quelli
  della voce precedente, su codice identico.

Prossimo task: **SVG.03, non autorizzato.** GATE-SVG, merge e fase 07 restano da autorizzare.

## SVG.02: integrazione in `main` (2026-12-23)

Autorizzata dall'utente («fai merge e push»).

- **Prima del merge:** run CI 51316658207 su `683562b`, **verde, 13 job su 13**, job `lilypond` compreso.
  Completa la voce precedente, che non ne registrava l'esito.
- **Integrazione:** `main` (`230070c`) antenato diretto: `git merge --ff-only` fino a `683562b`, poi il
  commit di questa voce, che cambia solo Markdown (stato «in `main`»), e `git push`.
- **Stato di SVG.02:** PASS WITH WAIVER, invariato. Memoria, dimensioni degli SVG e strategia D aperte.

Prossimo task: **SVG.03, non autorizzato e non avviato**. GATE-SVG e fase 07 restano da autorizzare.

## Task SVG.03: validazione del SVG con i contorni (2026-12-23)

Autorizzato dall'utente («esegui SVG.03 secondo i requisiti e i criteri di accettazione già
documentati»). **Non autorizzati:** push, merge, GATE-SVG, fase 07, strategia D, modifiche alle soglie.

- **Stato: PARTIAL.**
- **Revisione:** branch `task/svg.03-validation` da `main` `f29db74`. Strumenti e risultati: `cc58dc3`; il
  commit successivo aggiunge i documenti. Nessun push.
- **Ambiente:** macOS 14.8.9, LilyPond 2.26.0 e 2.27.6 x86_64 (Rosetta), Python 3.13.0, Node 25.8.1,
  Chrome 159.0.8154.113, Safari 26.6.1, Firefox 162.0.2 scaricato in una cartella temporanea (con il
  consenso dell'utente; DMG SHA-256 `ee89a010cdb8febbc9883fa48b690f5c301971a0ea40050920242a50bacb62e6`,
  firma Mozilla verificata).
- **Modificati:** nuovi `experiments/svg.03/` e `contract/svg.03-validazione.md`; aggiornati
  `contract/05.03-output.md`, `ROADMAP.md`, questo registro. `adapter/`, `src/`, `tools/`, `tests/`,
  `corpus/` e le soglie invariati.

### Criteri

Matrice e motivi nel [rapporto](contract/svg.03-validazione.md#criteri).

| Criterio | Esito |
|---|---|
| Chromium, Firefox, Safari su due sistemi; 0 richieste | **parziale**: solo macOS; in Safari nessun clic vero |
| iOS e Android | **non verificato**: dispositivi impegnati |
| Font assente dal sistema | **non verificato** |
| Clic al grob; `textedit://` da un editor | **parziale**: editor non provato |
| Geometria e confronto con PDF | soddisfatto |
| `-dcrop`, `-dpreview`, `lilypond-book` | soddisfatto, con il limite dell'HTML di `lilypond-book` |
| Tempi, memoria, dimensioni; D | soddisfatto; raccomandazione: **rinviare** D |
| WebAssembly | soddisfatto: dichiarato non verificato (manca `emcc`) |

### Comandi eseguiti

`OUT` fuori dal repository.

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` su `f29db74`, prima del lavoro | 0 | 564 test OK |
| `proto.py build`, `inspect_svg.py geometry` e `structure` (corpus SVG) | 0 | 2684 glifi adapter, 0 oltre 0,001 |
| `proto.py build --source` sui 10 file essenziali, `geometry`, `structure` | 0; build di `07` 1 | 1 per gli avvisi attesi (LilyPond 0); 3348 glifi, 0 oltre 0,001 |
| `browsers.py build`, `run chrome`, `run firefox`, `safari`, `report` | 0 | 8824 glifi con link raggiunti; 4372 clic in Chrome e Firefox |
| `pdf_compare.py` | 0 | 72 partiture, layout identico |
| `outputs_check.py` | 0 | 36 casi, 0 problemi |
| `bench.py`, due corse; `preflight_cost.py --repeat 7` | 0 | tabelle nel rapporto |
| `adapter_check.py bench --repeat 5`, due volte | 0 | attivo +20,9 % e +22,4 % (2.26.0), +22,6 % e +23,0 % (2.27.6); soglia 25 % |
| `memory.py` | 1, poi 0 | primo giro fallito per un errore dello strumento, corretto e rieseguito |
| `browser_cost.mjs`, `open_cost.mjs` | 0 | apertura in Chrome e Firefox |
| `unittest discover -s tests`, con i file di SVG.03 | 0 | 564 test OK |
| `adapter_check.py check`, `output_check.py check`, `invariance_check.py`, `anchor_check.py`, `collision_check.py`, `registration_check.py` | 0 | 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify`, `mapping --check` | 0 | identici |

### ADR, rischi, lavoro residuo

- Nessun ADR nuovo o modificato. La strategia D resta una decisione dell'utente.
- Nessun difetto dell'adapter trovato. Fuori dall'adapter: HTML di `lilypond-book` senza SVG, link blu in
  Firefox sotto CSP senza stili, arrotondamento dei glifi Emmentaler nel backend `svg`.
- Restano: iPad, Android, Windows (o un altro sistema), font assente, clic in Safari, `textedit://` da un
  editor, WebAssembly. La CI non ha girato su questo branch.

### Prossimo task autorizzato

Nessuno. Push, merge, GATE-SVG e fase 07 restano da autorizzare.

## SVG.03: prove su iPad e tablet Android (2026-12-23)

L'utente ha comunicato che iPad e Android Huawei erano liberi e collegati; per l'iPad ha autorizzato un
server temporaneo, prima sul solo cavo USB (è bastato: la rete Wi-Fi non è stata usata). Il telefono
Android collegato in Wi-Fi, non nominato, **non è stato usato**.

- **Stato: PARTIAL**, sostituisce la voce precedente. Ora soddisfatti: iOS e Android (con i limiti del
  tocco) e font assente. Parziali: Firefox su un secondo sistema e clic veri in Safari su Mac;
  `textedit://` da un editor.
- **D:** la raccomandazione passa da «rinviare» a **no**: sul tablet `use` apre nove pagine in 15,7 s contro
  10,0 s dell'adapter.
- **Modificati:** `experiments/svg.03/` (`android.mjs`, `android_open.mjs`, `ipad.py` nuovi;
  `browsers.py`, README, risultati), rapporto SVG.03, `05.03-output.md`, `ROADMAP.md`, questo registro.
  Codice di prodotto invariato.
- **Revisione:** strumenti e risultati `ca67413`; il commit successivo aggiunge i documenti. Nessun push.

| Comando | Exit | Esito |
|---|---|---|
| `android.mjs` (corsa completa, dopo prove su singole pagine per mettere a punto i tocchi) | 0 | 111 pagine, 8824 glifi con link raggiunti; 4070 tocchi giusti su 4372, 10 su un altro link |
| `android_open.mjs`, 5 ripetizioni | 0 | adapter 10,0 s, `use` 15,7 s |
| `ipad.py` | 0 | 105 pagine, 8824 su 8824; rapporto del kit ricevuto |
| `browsers.py report` | **1** | solo per i tocchi a vuoto o sbagliati di Android: nessun altro problema |
| `unittest discover -s tests`, con questi file | 0 | 564 test OK |

Sul tablet: nessun inoltro di porte e nessuna scheda di prova lasciati aperti. Sull'iPad l'utente ha
anche rimosso il certificato temporaneo rimasto dalle prove di un altro progetto; queste prove non ne
hanno installato.

## SVG.03: push del branch ed esito della CI (2026-12-23)

Autorizzato dall'utente («Procedi», alla domanda sul push). **Non autorizzati:** PR, merge, GATE-SVG.

- **Push:** `task/svg.03-validation` fino a `5d19f96`, ramo nuovo su `origin`. Sostituisce i «nessun push»
  delle due voci precedenti, che restano come registro.
- **CI:** [run 51396904580](https://github.com/fv-c/lilypond-smufl/actions/runs/51396904580) su `5d19f96`,
  **verde, 13 job su 13**, job `lilypond` compreso. La CI non esegue le prove di `experiments/svg.03`:
  quelle su browser e dispositivi restano quelle fatte a mano.
- **Stato di SVG.03:** PARTIAL, invariato.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale.

Prossimo task: nessuno autorizzato. PR, merge, GATE-SVG e fase 07 restano da autorizzare.

## SVG.03: approvazione con deroga e brief di GATE-SVG (2026-12-23)

L'utente ha **approvato SVG.03** con una deroga esplicita per tre verifiche mancanti: Firefox su un secondo
sistema operativo, clic effettivi in Safari macOS, `textedit://` con un editor reale. Ha approvato di
**mantenere la strategia C e non implementare la strategia D**.

- **Stato: PASS WITH WAIVER.** Sostituisce il PARTIAL delle voci precedenti, che restano come registro. Le tre
  verifiche restano **non eseguite** ([deroga](contract/svg.03-validazione.md#deroga)). Nessun criterio né
  soglia modificati, nemmeno retroattivamente.
- **Limiti mantenuti:** [elenco](contract/svg.03-validazione.md#limiti-che-restano), con il point-and-click su
  touchscreen, il consumo di memoria e **WebAssembly non validato**.
- **Modificati, solo Markdown:** rapporto SVG.03, `05.03-output.md`, ADR-0016 e indice, `ROADMAP.md`,
  intestazioni di `svg.01-architecture.md`, `svg.02-implementazione.md` e `svg.03.md`, il nuovo brief
  [operativi/svg/gate-svg.md](operativi/svg/gate-svg.md), questo registro.
- **CI:** [run 51405971442](https://github.com/fv-c/lilypond-smufl/actions/runs/51405971442) su `6c61c71`,
  **verde, 13 job su 13** (completa la voce precedente). L'esito della CI del commit di questa voce non è
  registrato qui.
- **Autorizzati:** commit e push di `task/svg.03-validation`. **Non autorizzati:** PR, merge, avvio di
  GATE-SVG, fase 07.
- **Verifiche:** `tests.test_audit`, `tests.test_svg_audit`, `tests.test_invariance_check` (exit 0); link
  relativi e ancore dei file toccati esistenti. Codice identico a quello delle voci precedenti.

Prossimo task: **GATE-SVG, non avviato e non autorizzato.** Merge in `main` e fase 07 restano da autorizzare.

## SVG.03: integrazione in `main` (2026-12-24)

Autorizzata dall'utente («fai merge», alla domanda su merge fast-forward, roadmap e push di `main`).

- **Prima del merge:** [run CI 51413551013](https://github.com/fv-c/lilypond-smufl/actions/runs/51413551013)
  su `09cab54`, **verde, 13 job su 13** al secondo tentativo. Al primo il job `lilypond` era stato annullato
  senza partire, perché GitHub non gli aveva assegnato un runner; rilanciato su richiesta dell'utente.
- **Integrazione:** `main` (`f29db74`) antenato diretto: `git merge --ff-only` fino a `09cab54`, poi il
  commit di questa voce, che cambia solo Markdown (stato «in `main`»), e `git push`.
- **Codice:** da `f29db74` nessun file cambiato in `adapter/`, `src/`, `tools/`, `tests/`, `corpus/`.
- **Stato di SVG.03:** PASS WITH WAIVER, invariato; verifiche derogate e limiti come nel rapporto.

Prossimo task: **GATE-SVG, non avviato e non autorizzato.** Fase 07 resta da autorizzare.

## GATE-SVG — Gate della sequenza SVG (2026-12-24)

Autorizzato dall'utente («Esegui GATE-SVG su un nuovo branch `task/gate-svg`»). **Non autorizzati:** push,
merge, fase 07. Rapporto: [gate-svg](contract/gate-svg.md).

- **Stato: PARTIAL.** Criteri 1–4 PASS; criterio 5 (documentazione d'uso) PARTIAL. Nessuna regressione.
  Nessuna deroga concessa o estesa; criteri, soglie e tolleranze invariati.
- **Revisione:** branch `task/gate-svg` da `main` `4a8b1ba` (uguale a `origin/main`, SVG.03 integrato); il
  commit di questa voce, solo Markdown. Nessun push.
- **File:** nuovo `contract/gate-svg.md`; `ROADMAP.md`, questo registro. `adapter/`, `src/`, `tools/`,
  `tests/`, `corpus/`, `data/`, `baseline/` e documenti d'uso non modificati.

### Criteri

| Criterio | Esito |
|---|---|
| SVG.02 e SVG.03 conclusi, parti non soddisfatte qualificate | PASS |
| ADR-0016 accettata; ADR-0012 aggiornata | PASS |
| Nessuna regressione nei gate 05 e 06; tolleranze e M7 invariate | PASS |
| Piattaforme dichiarate soltanto se provate | PASS |
| Documentazione d'uso | **PARTIAL**: D1 (manca `PYTHONPATH=src` nei comandi di 05.01 e 05.03), D2 (05.01 indica ancora solo Cairo per il SVG), D3 (05.02 non condiziona il rifiuto di `--svg` ai contorni) |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `unittest discover -s tests` (Python 3.13.0) | 0 | 564 test OK |
| lo stesso in un clone pulito senza `.cache` | 0 | 564 test, 78 saltati |
| `adapter_check.py check`, `output_check.py check`, `invariance_check.py`, `anchor_check.py`, `collision_check.py`, `registration_check.py` | 0 | 0 problemi (2 dichiarati per versione in Leland) |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `profile_corpus.py check --lilypond`, `profile_cases.py check`, `smufl_core verify` e `mapping --check`, `smufl_mapping.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_coverage.py reports --check` | 0 | identici |
| strumenti 06.01–06.03 sul corpus essenziale (comando di gate-06) | 0 | 30 corse, 5 con segnalazioni, le stesse del GATE-06 |
| `adapter_check.py bench --repeat 5`, due volte, a batteria | 0 | attivo +22,1 % e +23,5 % (2.26.0), +22,8 % e +22,3 % (2.27.6); soglia 25 % |
| `output_check.py check --keep`, due volte, confronto dei file | 0 / 0 | 670 file, 0 diversi |
| `proto.py build`, `inspect_svg.py geometry` e `structure`, corpus SVG ed essenziale | 0; `build` di `07` 1 | 2684 e 3348 glifi, 0 oltre 0,001; 1 per i due avvisi attesi |
| stessi strumenti su una partitura temporanea di override | 0 | 47 glifi per combinazione, 0 oltre 0,001 |
| passi di 05.03 da un clone pulito, senza `PYTHONPATH` | **1** | `No module named smufl_core` (D1) |
| passi di 05.03 con `PYTHONPATH=src`, due versioni | 0; `fallback error` 1 | comportamento come documentato |

### CI, ADR, rischi, lavoro residuo

- **CI:** [run 51558741505](https://github.com/fv-c/lilypond-smufl/actions/runs/51558741505) su `4a8b1ba`,
  verde, 13 job su 13. Completa la voce precedente. La CI non ha girato su questo branch.
- **ADR:** nessuno nuovo o modificato.
- **Rischi:** margine M7 di 1,5–2,9 punti, che la fase 07 può consumare; le prove di `experiments/svg.03` e
  quelle con i font fissati non sono in CI.
- **Restano:** D1–D3 e le osservazioni O1–O4 del rapporto; i limiti noti di SVG.03, riportati e non chiusi
  (fra cui tocco su touchscreen, memoria, **WebAssembly non validato**).

Prossimo task: nessuno autorizzato. Correzione di D1–D3 o deroga sul criterio 5, merge, push e fase 07
restano da autorizzare.

## GATE-SVG — Correzione e nuovo giudizio del criterio 5 (2026-12-24)

Autorizzato dall'utente («Correggi e rigiudica»). **Non autorizzati:** push, merge, fase 07. Aggiorna la voce
precedente. Rapporto: [gate-svg](contract/gate-svg.md#nuovo-giudizio-del-criterio-5).

- **Stato: PASS.** Criterio 5 da PARTIAL a PASS; criteri 1–4 invariati. Nessuna deroga, soglie invariate.
- **Commit:** `417c56a` (D1–D3 e O1), `383be34` (seconda occorrenza di D2 in 05.03, sfuggita alla prima
  esecuzione), poi quello di questa voce. Nessun push.
- **File:** `contract/05.01-adapter.md`, `05.02-scoping.md`, `05.03-output.md`; soli commenti in
  `adapter/ly/smufl/outlines-schema-1.scm` e `src/smufl_core/outlinefile.py`; rapporto, `ROADMAP.md`, registro.
- **Verifiche:** comandi delle guide presi dai file ed eseguiti da un clone pulito, exit 0, due versioni, poi
  `--svg`, Cairo, PDF, senza contorni e `svg-text keep` come documentato. Su `417c56a`: 564 test OK,
  `adapter_check`, `output_check`, `invariance_check`, `baseline.py verify` con e senza adapter,
  `smufl_core verify` e `mapping --check`, exit 0. 322 link relativi, nessuno rotto.
- **Non rieseguiti:** M7, `anchor_check`, `collision_check`, `registration_check`, controlli dei profili,
  corpus essenziale con gli strumenti della fase 06, prove sui contorni (le modifiche sono commenti e
  Markdown). CI non eseguita sul branch.
- **Restano:** osservazioni O2–O5 del rapporto e i limiti noti di SVG.03 (fra cui **WebAssembly non
  validato**).

Prossimo task: nessuno autorizzato. Merge, push e fase 07 restano da autorizzare.

## GATE-SVG: integrazione in `main` (2026-12-24)

Autorizzata dall'utente («Si», alla domanda su merge di `task/gate-svg` in `main` e push di `main`).

- **Integrazione:** `main` (`4a8b1ba`) antenato diretto: `git merge --ff-only` fino a `d0cdcc9`, poi il
  commit di questa voce, che cambia solo Markdown (stato «in `main`»), e `git push`. Il branch non è stato
  pubblicato.
- **CI:** non eseguita prima del merge; gira sul push di `main`.
- **Codice:** da `4a8b1ba` cambiano soli commenti, in `adapter/ly/smufl/outlines-schema-1.scm` e
  `src/smufl_core/outlinefile.py`.
- **Stato di GATE-SVG:** PASS, invariato; limiti e osservazioni come nel rapporto.

Prossimo task: nessuno autorizzato. Fase 07 resta da autorizzare.


## Fase 07 / Task 07.01 — Mappatura dei parametri di engraving (2026-12-24)

Autorizzato dall'utente («esegui il prompt operativo 07.01»). Eseguito solo il 07.01. **Non
autorizzati:** push, merge, task 07.02 e 07.03, gate di fase.

- **Revisione:** branch `task/07.01-defaults` da `main` `e920c5c`; `ae8b338` (corpus, misure e tolleranza,
  prima della mappa), `b56c92a` (tabella, conversione, verifica, test), poi il commit di questa voce.
  Nessun push.
- **Stato del task: PASS.** **La fase 07 non è PASS:** precedenze, applicazione e integrazione geometrica
  non esistono ancora.
- **Documento:** [07.01-engraving-defaults](contract/07.01-engraving-defaults.md) (tabella completa,
  unità, scala, vincoli per il 07.02).

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Inventario delle voci ufficiali | PASS | 30 voci di SMuFL 1.4 (commit e SHA-256 della pagina); un test le confronta con quelle del parser |
| Grob/proprietà, unità, scala, default e stato di ciascuna | PASS | 18 `supported`, 12 `partial`, 0 `unsupported`; default misurati a 20 pt, riportati anche a 16 pt |
| Riferimento a specifica e sorgente | PASS | ogni voce cita file e brano di codice; un test li cerca nei sorgenti di 2.26.0 e 2.27.6 |
| Conversione dimensionale | PASS | `units.scm`, 11 unità |
| Test per i parametri applicabili | PASS | 29 lunghezze misurate sull'output in due versioni, tolleranza 0,001 spazi invariata; `textFontFamily` sul solo numero di prova |
| Nessuna mappatura per omonimia | PASS | ogni voce è verificata sull'oggetto stampato; valori di prova tutti diversi |

Gate di fase 07 («defaults applicati dove tecnicamente supportati; precedenze e unità validate»): **non
valutato**. Le unità sono validate; applicazione e precedenze sono del 07.02.

### File

| File | Contenuto |
|---|---|
| `data/mapping/engraving-defaults.json` | nuovo: la tabella |
| `adapter/ly/smufl/units.scm` | nuovo: conversione da spazi di rigo al valore della proprietà; non incluso da `smufl.ily` |
| `tools/engraving_check.py`, `corpus/engraving/` | nuovi: misure sugli stencil e confronto con la tabella |
| `tests/test_engraving.py` | nuovo: 13 test |
| `.github/workflows/core.yml` | `tests.test_engraving.LilyPondTest` nel job `lilypond` |
| `contract/07.01-engraving-defaults.md`, `ROADMAP.md`, questo registro | documentazione |

`src/smufl_core`, `smufl.ily`, `adapter.scm` e i dati generati non sono modificati.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 tools/engraving_check.py check` | 0 | 2 versioni × 8 casi, 0 problemi |
| `python3 tools/engraving_check.py measure` | 0 | default identici in 2.26.0 e 2.27.6 |
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 577 test OK, nessuno saltato (354 s) |
| lo stesso da un clone senza `.cache` | 0 | 577 test OK, 85 saltati |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `adapter_check.py check`, `lily_inventory.py check`, `corpus_requests.py check`, `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `smufl_core verify` e `mapping --check` | 0 | identici o 0 problemi |

### Che cosa è emerso (vincoli per il 07.02)

- Gambi, legature, forcine e linee con parentesi sono contati in linee di rigo: seguono
  `staffLineThickness` se non compensati.
- Una procedura su una proprietà che `\magnifyStaff` o `\magnifyMusic` moltiplicano fa fallire 2.26.0
  (salvo fattore esattamente 1); 2.27.6 la lascia com'è (tranne `Beam.beam-thickness`), ma fallisce con un
  `grob-transformer`. `\box` vuole un numero in entrambe.
- Un solo `kern` per doppia stanghetta, sottile+spessa e punti; un solo `gap` per tratto e spazio.
- Sui righi ridotti il tratteggio tra due righi resta alla misura del rigo normale.

### Artefatti, ADR, rischi, lavoro residuo

- **Artefatti / diff visivi:** nessuno; nulla è applicato e l'output è quello di prima (baseline).
- **CI:** non eseguita (nessun push).
- **ADR:** nessuno. Da decidere nel 07.02: spessore delle linee sui righi piccoli, precedenza fra le voci
  che condividono una proprietà, voci assenti nei metadata, procedure con i comandi `magnify`.
- **Rischi:** margine M7 di 1,5–2,9 punti (GATE-SVG), che l'applicazione con procedure può consumare;
  conversioni non misurate dentro `\magnifyMusic` e nei contesti di notazione antica; solo x86_64.
- **Restano:** 07.02, 07.03 e il gate della fase 07.

Prossimo task: 07.02, solo su richiesta esplicita.

## 07.01: push del branch ed esito della CI (2026-12-25)

Autorizzati dall'utente («push», poi «Sì, registra l'esito»). **Non autorizzati:** PR, merge, 07.02.

- **Push:** `task/07.01-defaults` fino a `e98921c`, ramo nuovo su `origin`. Sostituisce «nessun push» e «CI non
  eseguita» della voce precedente, che resta come registro.
- **CI:** [run 51601146377](https://github.com/fv-c/lilypond-smufl/actions/runs/51601146377) su `e98921c`,
  **verde, 13 job su 13, al secondo tentativo**. Al primo (2026-12-24) 12 job verdi;
  `core (macos-15-intel, Python 3.10)` non è mai partito («The job was not acquired by Runner of type
  hosted even after multiple attempts»). Rilanciato solo quel job: superato.
- **Job `lilypond`:** 59 test OK, 7 saltati (font fissati non in cache, in `tests.test_adapter`); i 6 test di
  `tests.test_engraving.LilyPondTest` superati, per la prima volta in CI; `baseline.py verify --with-adapter`
  24 output, 0 problemi.
- **Job `core`:** 577 test OK in tutte le 12 combinazioni; saltati 86 (Ubuntu e macOS) e 89 (Windows).
- **Non coperto in CI:** il controllo dei riferimenti ai sorgenti (`SourceTest`), che chiede `.cache/src`:
  resta quello locale.
- **Stato del 07.01:** PASS, invariato.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale.

Prossimo task: 07.02, solo su richiesta esplicita. PR e merge restano da autorizzare.

## 07.01: integrazione in `main` (2026-12-25)

Autorizzata dall'utente («Sì, unisci e fai push», alla domanda su merge di `task/07.01-defaults` in `main` e
push di `main`).

- **Integrazione:** `main` (`e920c5c`) antenato diretto: `git merge --ff-only` fino a `0212c83`, poi il commit di
  questa voce, che cambia solo Markdown, e `git push`. Il branch su `origin` resta a `e98921c`.
- **CI:** verde sul branch a `e98921c` (voce precedente); da allora cambiano soli file Markdown. Gira di nuovo sul
  push di `main`.
- **Stato del 07.01:** PASS, invariato. La fase 07 resta aperta.

Prossimo task: 07.02, solo su richiesta esplicita.

## Fase 07 / Task 07.02 — Applicazione e precedenze (2026-12-25)

Autorizzato dall'utente («esegui il prompt operativo 07.02»). Eseguito solo il 07.02. **Non autorizzati:**
push, merge, task 07.03, gate di fase.

- **Revisione:** branch `task/07.02-defaults` da `main` `bc98250`; `32d7b47` (implementazione, test, strumenti),
  poi il commit di questa voce (contratto, ADR, immagini, roadmap, registro). Nessun push.
- **Stato del task: PASS**, con due punti che l'utente può voler cambiare (sotto, «Da decidere»).
  **La fase 07 non è PASS:** manca il 07.03.
- **Documento:** [07.02-applicazione](contract/07.02-applicazione.md);
  [ADR-0017](adr/ADR-0017-precedenza-engraving.md) (proposto).

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Precedenza esplicita: utente, font, LilyPond | PASS | `AppliedTest`: `\override` prima e dopo (in `\layout` e nella musica), `\with`, `\tweak`, `\once`, `\revert`, numero uguale al default; notine, cue, `\magnifyMusic`, definizione di contesto |
| Ambito | PASS | due font su due righi, contro il font della partitura; `\smuflOff`; `\smuflByVariable`; accensione a metà musica |
| Scala | PASS | 20 pt, 16 pt, righi a 2/3 e a 3/2 |
| Assente, zero, fuori intervallo | PASS | font senza `engravingDefaults` e con una voce sola; tre voci a zero; un avviso, errore con `fallback error` |
| Misure su stencil con almeno due font | PASS | Bravura, Leland, Petaluma × 2 versioni × 5 casi, 29 voci, 300–426 dimensioni per caso, 0 problemi; tolleranza 0,001 spazi invariata |
| Emmentaler e adapter spento invariati | PASS | `baseline.py verify` e `verify --with-adapter`: 24 output, 0 problemi |

### File

| File | Contenuto |
|---|---|
| `adapter/ly/smufl/engraving.scm` | nuovo: precedenza e applicazione |
| `adapter/ly/smufl/engraving.smufl.scm`, `engraving-schema-1.scm` | nuovi: dati generati dalla tabella e schema |
| `src/smufl_core/adapterengraving.py`, `__main__.py`, `profile.py` | generatore e comando `smufl_core engraving` |
| `adapter/ly/smufl/adapter.scm`, `smufl.ily`, `profile.scm`, `units.scm` | aggancio, opzione `engraving-defaults`, punti di ritornello |
| `data/mapping/engraving-defaults.json` | intervallo di ogni voce, proprietà moltiplicate da `\magnifyStaff` |
| `tools/engraving_check.py` | comando `applied`; la misura dei tagli vede anche l'estensione zero |
| `tools/collision_check.py` | due sovrapposizioni dichiarate, con limite |
| `tests/test_engraving.py`, `tests/test_adapter.py`, `core.yml` | 11 test nuovi; font sintetici con `engravingDefaults`; il test di sicurezza copre `units.scm` e `engraving.scm` |
| `contract/07.02-*`, `adr/ADR-0017-*`, `contract/07.01-engraving-defaults.md`, `adr/README.md`, `ROADMAP.md`, questo registro | documentazione |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests` (prima esecuzione) | 1 | 2 fallimenti: collisioni (sotto) ed elenco dei file Scheme nel test di sicurezza; corretti |
| lo stesso, albero finale | 0 | 588 test OK, nessuno saltato (408 s) |
| lo stesso in una copia senza `.cache` | 0 | 588 test OK, 94 saltati |
| parte del job `lilypond` in una copia con i soli binari, `SMUFL_REQUIRE_LILYPOND=1` | 0 | 54 test OK, 7 saltati (font non presenti) |
| `python3 tools/engraving_check.py applied` | 0 | 30 esecuzioni, 0 problemi |
| `python3 tools/engraving_check.py check` | 0 | 2 versioni × 8 casi, 0 problemi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `registration_check.py`, `output_check.py check` (60 combinazioni), `profile_cases.py check`, `profile_corpus.py check --lilypond` (152 casi) | 0 | 0 problemi |
| `collision_check.py` | 0 | 0 problemi; dichiarate per versione: Bravura 2, Leland 2, Petaluma 1 |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| `adapter_check.py bench --repeat 5` (prima delle modifiche) | 0 | adapter acceso +22,3 % (2.26.0), +21,6 % (2.27.6) |
| `adapter_check.py bench --repeat 5`, poi `--repeat 11` (dopo) | 0 | +24,0 % e +23,8 %, poi +24,1 % e +24,2 %; soglia M7 25 % |

### Che cosa cambia per chi usa l'adapter

- Con un font SMuFL acceso, spessori e distanze sono quelli del font; `\smuflSet engraving-defaults
  lilypond` torna ai soli glifi.
- I punti di ritornello mantengono la distanza dalle linee, anche con quella opzione.

### Artefatti, ADR, rischi, lavoro residuo

- **Diff visivo:** [prima](contract/07.02-prima.png) (adapter di `main`) e [dopo](contract/07.02-dopo.png),
  Bravura e Petaluma, 2.26.0.
- **ADR:** 0017, proposto.
- **CI:** non eseguita (nessun push).
- **Rischi:** margine M7 sotto un punto; la precedenza si regge sul fatto che LilyPond non copia le
  definizioni dei grob nei contesti (un test fallirebbe se cambiasse); `TextScript.thickness` è letto da
  altri comandi di markup oltre a `\box`; spaziatura e impaginazione non verificate; solo x86_64.
- **Da decidere (utente):** (1) con l'estensione dei tagli di Bravura e Petaluma, in due accordi di seconda
  del corpus il taglio entra in un diesis per 0,018–0,049 spazi: si è tenuto il valore del font, l'alternativa
  è la lunghezza di LilyPond; (2) i valori del font sono attivi appena il font è acceso («defaults per font
  opt-in» letto come «default dei font scelti»); l'alternativa è accenderli con un'opzione.
- **Restano:** 07.03 e il gate della fase 07 («defaults applicati dove tecnicamente supportati; precedenze e
  unità validate»), non valutato.

Prossimo task: 07.03, solo su richiesta esplicita.

## 07.02: tagli addizionali, correzione e tempi (2026-12-25)

Autorizzato dall'utente: alla domanda «Cosa consigli» sul punto (1) della voce precedente è seguito «Sì,
applica e correggi i documenti». **Non autorizzati:** push, merge, task 07.03, gate di fase.

- **Revisione:** branch `task/07.02-defaults`; `1d8b4f3` (codice, test, strumenti), poi il commit di questa voce
  (contratto, ADR, immagine, roadmap, registro). Nessun push.
- **Stato del task: PARTIAL.** I criteri di accettazione del 07.02 restano PASS; la soglia di prestazioni M7
  dell'adapter è superata su 2.27.6 (sotto). Questa voce sostituisce lo stato della precedente.
  **La fase 07 non è PASS:** manca il 07.03.

### Modifica

`legerLineExtension` si applica solo se è più corta di quella di LilyPond (0,25 volte la testa): con Bravura,
Leland e Petaluma restano i tagli di LilyPond. Un test nuovo fissa la regola con due font sintetici (0,2
applicato, 0,6 no). Tolte le due sovrapposizioni dichiarate in `collision_check.py`, che torna alla versione di
`main`. Aggiornati `engraving_check.py applied`, la tabella (`limit` della voce, dati dell'adapter rigenerati),
il contratto («Tagli addizionali»), l'ADR-0017 (punto 7), `07.02-dopo.png` e la roadmap.

### Correzione della voce precedente

«In due accordi di seconda del corpus il taglio entra in un diesis per 0,018–0,049 spazi» descriveva solo i
casi del corpus. Su 288 accordi con l'alterazione su una sola nota (seconde, terze, quarte, seste), i tagli
lunghi quanto chiede il font toccavano l'alterazione in 85 accordi con Bravura e 101 con Petaluma, fino a
0,074 spazi. Con la regola attuale, su 348 casi (con 60 note singole) e due versioni: Bravura 0, Leland 0,
Petaluma 6, fino a 0,008; con i soli glifi i 6 di Petaluma c'erano già (0,009). Misure con script di lavoro
non versionati.

### Comandi eseguiti sull'albero finale

| Comando | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 589 test OK, nessuno saltato (409 s) |
| `engraving_check.py applied`; `engraving_check.py check` | 0 / 0 | 30 esecuzioni; 16 casi; 0 problemi |
| `collision_check.py` | 0 | 0 problemi; dichiarate restano solo le 2 di Leland per versione |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `registration_check.py`, `output_check.py check`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| `adapter_check.py bench --repeat 11` | 0 | adapter acceso +23,5 % (2.26.0), **+25,4 % (2.27.6)**; soglia M7 25 % |

Non ripetute per questa modifica: la copia senza `.cache` e quella con i soli binari. CI non eseguita (nessun
push).

### Prestazioni (criterio M7 non soddisfatto su 2.27.6)

- Misure ripetute su 2.27.6: da +25,1 % a +25,7 %; con `engraving.scm` della voce precedente da +23,8 % a
  +24,3 %. Su 2.26.0 nessuna differenza (+23,2 – +23,7 %).
- L'adapter compila il suo Scheme a ogni esecuzione; la crescita di `engraving.scm` porta le raccolte di
  memoria da 21 a 24, circa 20 ms. Succede anche aggiungendo una, due o quattro funzioni mai chiamate, non con
  otto o sedici: è un gradino, su un margine già sotto un punto.
- Scartati: aggiungere codice per spostare il gradino (nasconde il difetto) e compilare con
  `optimization-level 0` (nessun guadagno). Soglia invariata.

### Rischi e lavoro residuo

- **Da decidere (utente):** ridurre il costo di caricamento dell'adapter prima di chiudere il 07.02, o
  accettare il superamento. Una riduzione verificata non c'è ancora.
- **Deciso:** il punto (1) della voce precedente (lunghezza di LilyPond). **Invariato** il punto (2): i valori
  del font sono attivi appena il font è acceso.
- **Gap per il motore nativo (07.03):** LilyPond accorcia vicino a un'alterazione solo il taglio della testa
  che la porta.
- **Restano:** 07.03 e il gate della fase 07, non valutato.

Prossimo task: 07.03, solo su richiesta esplicita.

## 07.02: tempo di caricamento dell'adapter (2026-12-25)

Autorizzato dall'utente: alla domanda se ridurre il tempo di caricamento per riportare il 07.02 sotto la soglia
M7 è seguito «Sì, riduci il tempo di caricamento». **Non autorizzati:** push, merge, task 07.03, gate di fase.

- **Revisione:** branch `task/07.02-defaults`; `0f02f03` (codice e test), poi il commit di questa voce
  (contratto, roadmap, registro). Nessun push.
- **Stato del task: PASS.** Criteri di accettazione del 07.02 invariati; M7 di nuovo rispettata. Questa voce
  sostituisce lo stato della precedente. **La fase 07 non è PASS:** manca il 07.03.

### Modifica

`smufl.ily` compila il codice con `#:warning-level 0` (variabile `smufl::compile-warnings`): le analisi di
Guile danno solo messaggi. Un test nuovo in `test_adapter.py` le riaccende e non ammette messaggi, con backend
PDF e svg; verificato che fallisce con un riferimento inesistente in `units.scm` e in `outlines.scm`. Nessuna
dipendenza nuova, niente scritto su disco.

### Misure

Caricamento di un font, 2.26.0 (sonda di lavoro non versionata): compilazione circa 185 ms (`profile.scm` 105,
con il compilatore; `adapter.scm` 55; `engraving.scm` 20; `units.scm` 3), lettura del profilo di Bravura e
delle tabelle circa 45 ms. Con le analisi spente la compilazione è 147 ms (157 in 2.27.6).

| Alternativa sul benchmark | Esito |
|---|---|
| interpretare tutto il codice, o tutto tranne `profile.scm`, o il solo `profile.scm` | da 8 a 14 punti peggio |
| analisi spente e `engraving.scm` interpretato | 3 punti peggio |
| analisi spente e `optimization-level 0` | nessun guadagno |
| analisi spente (scelta) | da 1,5 a 3,6 punti meglio |

### Comandi eseguiti sull'albero finale

| Comando | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 590 test OK, nessuno saltato (402 s) |
| `adapter_check.py bench --repeat 11` | 0 | adapter acceso +22,0 % (2.26.0), +21,8 % (2.27.6); caricato e spento +14,9 % e +14,6 % |
| confronto PNG prima/dopo, benchmark, `essential.ly`, `two-fonts.ly` (script di lavoro) | 0 | 18 pagine, 0 diverse |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `output_check.py check`, `engraving_check.py check`, `applied`, `profile_cases.py check`, `profile_corpus.py check --lilypond`, `baseline.py verify`, `verify --with-adapter` | 0 | 0 problemi |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |

Non ripetute: la copia senza `.cache` e quella con i soli binari. CI non eseguita (nessun push).

### Rischi e lavoro residuo

- Su 2.27.6 il tempo cambia di circa 20 ms con la dimensione del codice compilato (raccolte di memoria): il
  margine attuale, circa 3 punti, è maggiore.
- Un errore che il compilatore segnalerebbe ora si vede solo nei test, non a chi usa l'adapter.
- Misure su un solo Mac x86_64; in CI il benchmark non gira.
- **Restano:** 07.03 e il gate della fase 07, non valutato.

Prossimo task: 07.03, solo su richiesta esplicita.

## 07.02: push del branch ed esito della CI (2026-12-26)

Autorizzati dall'utente («Sì, fai il push»; poi «Sì, merge e push», alla domanda su annotare l'esito, unire il
branch in `main` e fare il push di `main`). **Non autorizzati:** PR, 07.03, gate di fase.

- **Push:** `task/07.02-defaults` fino a `d2c61f3`, ramo nuovo su `origin` (2026-12-25). Sostituisce «nessun
  push» e «CI non eseguita» delle voci precedenti, che restano come registro.
- **CI:** [run 51850333371](https://github.com/fv-c/lilypond-smufl/actions/runs/51850333371) su `d2c61f3`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 69 test OK, 7 saltati (font fissati non in cache, in `tests.test_adapter`); superati i
  test di `tests.test_engraving.LilyPondTest` e, per la prima volta in CI, gli `AppliedTest` e il test che
  compila l'adapter con le analisi accese; `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Job `core`:** 590 test OK in tutte le 12 combinazioni; saltati 96 (Ubuntu e macOS) e 99 (Windows).
- **Non coperto in CI:** il benchmark di M7, che resta quello locale; il controllo dei riferimenti ai sorgenti
  (`SourceTest`), che chiede `.cache/src`.
- **Stato del 07.02:** PASS, invariato. La fase 07 non è PASS.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale sul branch.

Prossimo task: 07.03, solo su richiesta esplicita.

## 07.02: integrazione in `main` (2026-12-26)

Autorizzata dall'utente («Sì, merge e push», alla domanda su annotazione della CI, merge di
`task/07.02-defaults` in `main` e push di `main`).

- **Integrazione:** `main` (`bc98250`) antenato diretto: `git merge --ff-only` fino a `053507e`, poi il commit di
  questa voce, che cambia solo Markdown, e `git push`. Il branch su `origin` resta a `d2c61f3`.
- **CI:** verde sul branch a `d2c61f3` (voce precedente); da allora cambiano soli file Markdown. Gira di nuovo
  sul push di `main`.
- **Stato del 07.02:** PASS, invariato. La fase 07 resta aperta: mancano il 07.03 e il gate.

Prossimo task: 07.03, solo su richiesta esplicita.

## Fase 07 / Task 07.03 — Integrazione geometrica e verifica (2026-12-26)

Affidato da un'altra sessione di lavoro («Esegui il prompt operativo 07.03»). Eseguito solo il 07.03.
**Non autorizzati:** push, merge, PR, task successivi, gate di fase.

- **Prerequisiti:** 07.02 PASS, in `main` (`2344df0`); la CI su `main`
  ([run 51922747547](https://github.com/fv-c/lilypond-smufl/actions/runs/51922747547)), in coda alla consegna,
  è **verde, 13 job su 13**.
- **Revisione:** branch `task/07.03-integrazione` da `main` `2344df0`; `a45bb17` (partitura, casi, strumento e
  **tolleranze, prima della prima misura**), `7c41561` (misura della distanza tra travature), `183247a` (strumento,
  casi, test, CI, contratto, immagini), poi il commit di questa voce (roadmap, registro). Nessun push.
- **Stato del task: PASS**, con tre punti che l'utente deve conoscere (sotto, «Da decidere e da sapere»).
  **La fase 07 non è PASS:** il gate di fase non è stato valutato.
- **Documento:** [07.03-integrazione](contract/07.03-integrazione.md). Nessuna ADR nuova; 0017 resta proposto.

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Report di misure e immagini con tolleranze predefinite | PASS | `layout_check.py check`: 3 font × 2 versioni, 0 problemi; tolleranze di `a45bb17` invariate; sei tipi di coppia oltre quella di sovrapposizione, dichiarati dopo la prima misura; 6 immagini |
| Nessuna regressione del default | PASS | `unused` e `undone` identici a LilyPond solo (997 oggetti in 2.26.0, 1003 in 2.27.6, e flussi del PDF); `baseline.py verify` e `verify --with-adapter`: 24 output, 0 problemi |
| Gap nativi con casi riproducibili | PASS | `layout_check.py gaps`: G1–G7 riprodotti in entrambe le versioni |

Del mandato: interferenze con spaziatura e impaginazione misurate (colonne al più 0,438 spazi, righi 0,015,
larghezza 0,99 %, stesse interruzioni); 29 lunghezze e `textFontFamily` registrate come applicate, applicate
in parte o non applicabili senza intervento nativo.

### File

| File | Contenuto |
|---|---|
| `corpus/layout/{music.ily,fixed.ly,free.ly}` | nuovi: partitura comparativa (musica originale) |
| `corpus/layout/gaps/*.ly` | nuovi: un caso per gap |
| `tools/layout_check.py` | nuovo: `check`, `gaps`, `images` |
| `tools/engraving_check.py` | la distanza tra travature si misura solo tra due travature intere |
| `tests/test_layout.py`, `.github/workflows/core.yml` | 6 test nuovi; `LilyPondTest` nel job `lilypond` |
| `contract/07.03-*`, `ROADMAP.md`, questo registro | documentazione |

`adapter/`, `data/` e `src/` non cambiano rispetto a `main`: il tempo di caricamento (M7) non è stato
rimisurato.

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 tools/layout_check.py check` (prima esecuzione, strumento di `a45bb17`) | 1 | oggetti piccoli riconosciuti male, `beamSpacing` falsato da un moncone, contatti da dichiarare; corretto lo strumento, soglie invariate |
| `python3 tools/layout_check.py gaps` (prima esecuzione, in pipe: exit non registrato) | — | G2 non riprodotto (override nel caso); corretto |
| `python3 tools/layout_check.py check` | 0 | 6 combinazioni, 0 problemi |
| `python3 tools/layout_check.py gaps` | 0 | 7 gap × 2 versioni, tutti riprodotti |
| `python3 tools/layout_check.py images --out` (cartella temporanea) | 0 | 6 immagini identiche byte per byte a quelle versionate |
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 596 test OK, nessuno saltato (421 s) |
| lo stesso in una copia senza `.cache` | 0 | 596 test OK, 97 saltati |
| `tests.test_layout.LilyPondTest` in una copia con i soli binari, `SMUFL_REQUIRE_LILYPOND=1` | 0 | 2 test OK |
| `python3 tools/baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `engraving_check.py check`; `applied` | 0 / 0 | 16 casi; 30 esecuzioni; 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `output_check.py check`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |

### Artefatti, ADR, rischi, lavoro residuo

- **Diff visivo** (2.26.0; pagine sovrapposte, soli glifi in ciano e dimensioni in rosso, e primo sistema):
  [Bravura](contract/07.03-bravura-pagine.png) ([sistema](contract/07.03-bravura-dettaglio.png)),
  [Leland](contract/07.03-leland-pagine.png) ([sistema](contract/07.03-leland-dettaglio.png)),
  [Petaluma](contract/07.03-petaluma-pagine.png) ([sistema](contract/07.03-petaluma-dettaglio.png)).
- **CI del branch:** non eseguita (nessun push).
- **Da decidere e da sapere (utente):** (1) dentro `\magnifyMusic` gambi e legature restano ai numeri di
  LilyPond, contati nelle linee di rigo del font: i gambi vengono **più spessi** che fuori (0,169 contro 0,12
  con Bravura). È un effetto del 07.02, non corretto qui: serve una scelta di precedenza (ADR-0017) o resta
  così; (2) sei tipi di coppia superano la tolleranza di sovrapposizione fissata prima (al più 0,046 spazi,
  tutte già a contatto con le dimensioni di LilyPond) e sono dichiarati con un limite: chi non accetta la
  dichiarazione deve considerare il criterio non soddisfatto; (3) la larghezza dei sistemi arriva a 0,99 % con
  Bravura su 2.27.6, contro un limite dell'1 %.
- **Rischi:** una sola partitura e i tre font fissati; sovrapposizioni misurate sugli skyline, senza revisione
  di un incisore; dimensioni di notine, cue e `\magnifyMusic` elencate e non giudicate; margine M7 invariato
  dal 07.02 (circa 3 punti) e non controllato in CI; solo macOS x86_64.
- **Gap nativi:** G1–G7 nel contratto; in C++ di LilyPond G1 (tagli vicino alle alterazioni) e G4 (passo delle
  travature da quattro linee).
- **Restano:** il **gate della fase 07** («defaults applicati dove tecnicamente supportati; precedenze e unità
  validate»), da valutare sui task 07.01–07.03.

Prossimo passo consentito: il gate della fase 07, solo su richiesta esplicita; nessun task successivo è stato
eseguito.

## 07.03: gambi e legature dentro `\magnifyMusic`, correzione (2026-12-26)

Autorizzata dall'utente («Correggi i gambi», alla domanda «Correggo i gambi che dentro `\magnifyMusic`
risultano più spessi che fuori?»). **Non autorizzati:** push, merge, PR, task successivi, gate di fase.

- **Revisione:** branch `task/07.03-integrazione`; `fc498e0` (codice, test, contratti, ADR, immagini), poi il
  commit di questa voce (roadmap, registro). Nessun push.
- **Stato del 07.03: PASS**, invariato; la correzione chiude il punto (1) di «Da decidere» della voce
  precedente. È una modifica al comportamento del 07.02. **La fase 07 non è PASS:** il gate non è stato
  valutato.

### Modifica

`\magnifyMusic` riscrive `Stem.thickness` e, delle legature, `line-thickness` e `thickness` con il numero
di LilyPond per `max(1, ingrandimento)`. L'adapter lo prendeva per un valore di qualcuno: sotto 1 restava il
numero di LilyPond, contato nelle linee di rigo del font (gambi 0,169 contro 0,12 spazi fuori, con
Bravura). Ora lo riconosce dalla misura delle teste dell'oggetto rispetto al rigo e applica il valore del
font, moltiplicato quando il passo è ingrandito; il corpo ridotto delle notine non conta. Le travature restano
quelle di LilyPond. Le undici
proprietà sono marcate nella tabella (`magnifyMusic`), e un test le confronta con l'elenco di
`music-functions-init.ly` delle due versioni.

**Caso ambiguo:** il numero di LilyPond (per i gambi 1,3) scritto da chi usa l'adapter su teste di misura
diversa dal rigo vale come quello del comando.

### File

| File | Contenuto |
|---|---|
| `adapter/ly/smufl/engraving.scm` | riconoscimento (`smufl::first-head`, `smufl::music-factor`) |
| `adapter/ly/smufl/engraving-schema-1.scm`, `engraving.smufl.scm`, `smufl.ily` | campo `magnify-music`, dati rigenerati, commento d'uso |
| `data/mapping/engraving-defaults.json`, `src/smufl_core/adapterengraving.py` | marcatura, limite, generatore |
| `tests/test_engraving.py` | 2 test nuovi |
| `tools/layout_check.py`, `tests/test_layout.py`, `corpus/layout/gaps/magnify-music.ly` | tolto il gap G7 (e il file) |
| `contract/07.02-*`, `contract/07.03-*`, `adr/ADR-0017-*`, `ROADMAP.md`, questo registro | documentazione; immagine `07.03-magnifymusic.png` |

### Comandi eseguiti sull'albero finale

| Comando | Exit | Esito |
|---|---|---|
| il test di comportamento nuovo, prima della correzione | 1 | gambi 0,195 invece di 0,11 dentro il passo ridotto (font sintetico); poi, con due casi sulle notine aggiunti, rosso anche per la prima versione della correzione |
| `python3 -m unittest tests.test_engraving` | 0 | 27 test OK |
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 598 test OK, nessuno saltato (429 s) |
| la suite in una copia senza `.cache` | 0 | 598 test OK, 99 saltati |
| `test_adapter`, `test_engraving`, `test_layout` con binari, in una copia con i soli binari, `SMUFL_REQUIRE_LILYPOND=1` | 0 | 56 test OK, 7 saltati (font non presenti) |
| `python3 tools/layout_check.py check`; `gaps` | 0 / 0 | 6 combinazioni, 0 problemi; 6 gap × 2 versioni riprodotti |
| `python3 tools/layout_check.py images --out docs/implementation/contract` | 0 | cambiano le tre immagini delle pagine |
| `python3 tools/adapter_check.py bench --repeat 11` | 0 | adapter acceso +21,6 % (2.26.0), +21,8 % (2.27.6); soglia M7 25 % |
| `engraving_check.py check`, `applied`; `baseline.py verify`, `verify --with-adapter` | 0 | 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `output_check.py check`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |

CI non eseguita (nessun push).

### Effetto sulla partitura

I contatti voluti `Beam`/`Stem` che si approfondiscono passano da 21 (fino a 0,039 spazi) a 17 (0,010), e
`NoteHead`/`Stem` sparisce. Coppie dichiarate, spaziatura, impaginazione e opt-out invariati.

### Rischi e lavoro residuo

- La misura si legge dalla prima testa dell'oggetto: una legatura che comincia su una pausa la prende dalla
  prima nota che ha, e una che va da note del passo a note fuori segue quelle da cui parte.
- **Restano:** il gate della fase 07, non valutato.

Prossimo passo consentito: il gate della fase 07, solo su richiesta esplicita.

## 07.03: push del branch ed esito della CI (2026-12-26)

Autorizzato dall'utente («Fai il push», alla domanda sul push del branch per far girare la CI). **Non
autorizzati:** merge, PR, gate di fase, task successivi.

- **Push:** `task/07.03-integrazione` fino a `cc4731a`, ramo nuovo su `origin`. Sostituisce «nessun push» e «CI
  non eseguita» delle voci precedenti del 07.03, che restano come registro.
- **CI:** [run 51932750004](https://github.com/fv-c/lilypond-smufl/actions/runs/51932750004) su `cc4731a`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 73 test OK, 7 saltati (font fissati non in cache, in `tests.test_adapter`); superati anche
  la partitura comparativa e i sei gap di `tests.test_layout.LilyPondTest` (font sintetico) e i due test nuovi su
  `\magnifyMusic`; `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Job `core`:** 598 test OK in tutte le 12 combinazioni; saltati 100 (Ubuntu e macOS) e 103 (Windows).
- **Non coperto in CI:** `layout_check.py check` con Bravura, Leland e Petaluma, e il benchmark di M7, che
  restano quelli locali; il controllo dei riferimenti ai sorgenti (`SourceTest`), che chiede `.cache/src`.
- **Stato del 07.03:** PASS, invariato. La fase 07 non è PASS.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale sul branch.

Prossimo passo consentito: il gate della fase 07, solo su richiesta esplicita.

## 07.03: integrazione in `main` (2026-12-26)

Autorizzata dall'utente («Integra in main», alla domanda su unire `task/07.03-integrazione` in `main` e fare il
push di `main`, compreso il commit di registro). **Non autorizzati:** PR, gate di fase, task successivi.

- **Integrazione:** `main` (`2344df0`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . task/07.03-integrazione:main`), poi `git push origin main`. Il branch su
  `origin` resta a `cc4731a`.
- **CI:** verde sul branch a `cc4731a` (voce precedente); da allora cambiano soli file Markdown. Gira di nuovo
  sul push di `main`.
- **Stato del 07.03:** PASS, invariato. La fase 07 resta aperta: manca il gate.

Prossimo passo consentito: il gate della fase 07, solo su richiesta esplicita.

## Fase 07 / GATE-07 — Gate di fase (2026-12-26)

- **Origine:** gate richiesto dall'utente («esegui il gate 07»). **Non autorizzati:** push, merge, PR, fase 08.
- **Revisione:** branch `task/07-gate` da `main` `66fbae0` (uguale a `origin/main`, CI 51942663109 verde); il
  commit di questa voce, solo Markdown.
- **Stato della fase 07: PARTIAL.** Precedenze e unità validate; i valori del font non arrivano ovunque sia
  tecnicamente possibile. Nessuna deroga, soglie e tolleranze invariate, nessun difetto corretto.
- **Documento:** [gate-07](contract/gate-07.md). ADR-0017 resta **proposto**.

### Criteri del gate

| Criterio | Esito | Evidenza |
|---|---|---|
| Defaults applicati dove tecnicamente supportati | **PARTIAL** | D1: 24 nomi di stanghetta non ricevono le distanze del font; D2: `\box` in `\textMark`, `\sectionLabel` e `\tempo` resta allo spessore di LilyPond |
| Precedenze validate | PASS | `AppliedTest`; `\undo`, `\temporary`, contesto `Voice`, `\applyOutput` |
| Unità validate | PASS | `engraving_check.py check` e `applied`; pixel di PNG a 2400 dpi entro 1 px; corpus essenziale |
| 07.01 | PASS, elenchi di stanghette incompleti (D1) | 30 voci della specifica e 30 in tabella |
| 07.02 | PASS | suite e `applied` |
| 07.03 | PASS | `layout_check.py check` e `gaps`; immagini identiche byte per byte |

### File

`contract/gate-07.md` (nuovo), `ROADMAP.md`, questo registro. `adapter/`, `data/`, `src/`, `tools/`,
`tests/`, `corpus/`, `baseline/` non modificati.

### Comandi eseguiti (su `66fbae0`, Python 3.13.0)

| Comando | Exit | Esito |
|---|---|---|
| `adapter_check.py bench --repeat 11` | 0 | adapter acceso +21,9 % (2.26.0 e 2.27.6); caricato e spento +14,8 % e +15,8 %; soglia M7 25 % |
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 598 test OK, nessuno saltato (423 s) |
| `engraving_check.py check`; `applied` | 0 / 0 | 16 casi; 30 esecuzioni; 0 problemi |
| `layout_check.py check`; `gaps` | 0 / 0 | 6 combinazioni, 0 problemi, sei coppie dichiarate come nel 07.03; 6 gap × 2 versioni |
| `layout_check.py images` (cartella temporanea), confronto | 0 / 0 | 6 immagini identiche a quelle versionate |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `output_check.py check` (60 combinazioni), `profile_cases.py check`, `profile_corpus.py check --lilypond` (152 casi) | 0 | 0 problemi; dichiarate le 2 collisioni di Leland per versione |
| `smufl_core engraving --check`, `mapping --check`, `verify`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| la suite in una copia pulita senza `.cache` | 0 | 598 test OK, 99 saltati |
| `test_adapter`, `test_engraving`, `test_layout` in una copia con i soli binari, `SMUFL_REQUIRE_LILYPOND=1` | 0 | 76 test OK, 8 saltati |
| sonde del gate (script di lavoro non versionati): stanghette, riquadri, precedenze, corpus essenziale (10 file × 3 font × 2 versioni), pixel | 0 | D1, D2 e osservazioni O1–O2 del rapporto |
| riproduzione di D1 e D2, presa dal rapporto | 0 | riprodotti in 2.26.0 e 2.27.6 |

### Rischi e lavoro residuo

- **D1, D2:** applicazione del 07.02 incompleta; nessuna correzione senza autorizzazione.
- Osservazioni O1–O4 del rapporto: `line-thickness` di `\layout`, un contatto in `10-sizes`, una riga superata
  nell'ADR-0017, misure su Mac arm64 con LilyPond x86_64.
- CI non eseguita sul branch (nessun push). 2.24 e altre piattaforme non provate.

### Prossimo task autorizzato

Nessuno. Correzione di D1 e D2 con nuovo giudizio, o deroga, poi merge, push e fase 08: da autorizzare.

## GATE-07 — Correzione e nuovo giudizio (2026-12-26)

Autorizzato dall'utente («Sì», alla domanda «Correggo le due lacune e rigiudico il gate?»). **Non
autorizzati:** push, merge, fase 08. Aggiorna la voce precedente. Rapporto:
[gate-07](contract/gate-07.md#nuovo-giudizio).

- **Stato: PASS.** Gate e tre task PASS. Nessuna deroga, soglie invariate. ADR-0017 accettata.
- **Commit:** `32c5ce1` (D1, D2), `6cce2b0` (D3, emersa nel rifare le prove), poi quello di questa voce.
  Nessun push.
- **File:** `adapter/ly/smufl/engraving.scm`, `engraving-schema-1.scm`, `engraving.smufl.scm` (generato);
  `data/mapping/engraving-defaults.json`; `tools/engraving_check.py`; `tests/test_engraving.py`;
  `corpus/engraving/` (`music.ily`, `defaults.ly`, `magnified.ly`); contratti 07.01–07.03, ADR-0017 e indice,
  rapporto, `ROADMAP.md`, registro.
- **Decisioni:** i nomi delle stanghette si confrontano senza ciò che segue `-`; i riquadri vanno agli
  oggetti delle istruzioni testuali, con gli esclusi elencati nei test; `segno-kern` prende
  `barlineSeparation`. Le proprietà lasciate a LilyPond sono nel rapporto, «Censimento».
- **Test nuovi, visti fallire prima:** ogni stanghetta definita da LilyPond; ogni `kern`, spessore o `gap`
  letto da `bar-line.scm` in tabella; ogni oggetto che stampa testo deciso; riquadri nei dodici oggetti.

| Comando (su `6cce2b0`) | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 602 test OK, nessuno saltato |
| copia pulita senza `.cache`; soli binari con `SMUFL_REQUIRE_LILYPOND=1` | 0 / 0 | 602 OK, 103 saltati; 80 OK, 8 saltati |
| `engraving_check.py check`; `applied` | 0 / 0 | 16 casi; 30 esecuzioni; 0 problemi |
| `layout_check.py check`, `gaps`, `images` con confronto | 0 | 0 problemi; 6 gap × 2; 6 immagini identiche |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| gli altri controlli della voce precedente (adapter, anchor, collision, registration, output, profili, core, mapping, copertura, IR, metriche, inventario, richieste) | 0 | identici o 0 problemi |
| `adapter_check.py bench --repeat 11`, alternato prima e dopo, due giri, più uno nella sequenza | 0 | adapter acceso: prima +21,4/+22,1 %, dopo +22,4/+24,0 %; soglia M7 25 % |
| prove del gate non versionate: corpus essenziale (60 casi), pixel, precedenze, immagine delle stanghette; comando di riproduzione prima e dopo | 0 | come nel rapporto |

**Rischi:** margine M7 tra 1 e 2,6 punti (O5 del rapporto). Contatto di O2 invariato. **Non verificato:**
2.24, altre piattaforme, LilyPond arm64, revisione di un incisore, CI (nessun push).

Prossimo task: nessuno autorizzato. Merge in `main`, push e fase 08 restano da autorizzare.

## Fase 08 / Task 08.01 — API glifi diretti e varianti (2026-12-26)

Chiesto dall'utente («esegui il prompt operativo 08.01»). Eseguito solo il 08.01. **Non autorizzati:**
push, merge, PR, 08.02, 08.03, gate di fase.

- **Prerequisiti:** fase 07 PASS (GATE-07, `5b54fe1`, branch `task/07-gate`, **non ancora in `main`**).
- **Revisione:** branch `task/08.01-glifi` da `5b54fe1`; `ed1900f` (implementazione, test, documenti), poi il
  commit di questa voce. Nessun push: il branch porta con sé i commit non integrati di GATE-07.
- **Stato del task: PASS.** La fase 08 non è PASS.
- **Documento:** [08.01-glifi](contract/08.01-glifi.md). [ADR-0018](adr/ADR-0018-glifi-diretti.md) proposta.

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Esempi `.ly` compilabili | PASS | [examples/glyphs.ly](../../examples/glyphs.ly) senza avvisi su 2.26.0 e 2.27.6, con PDF e MIDI (in locale) |
| Diagnostica per nome ignoto | PASS | un messaggio per caso (ignoto, assente, dichiarato e non stampato, codepoint errato, variante non dichiarata); con `fallback error` la compilazione fallisce |
| Test alternates e font fallback | PASS | varianti presenti, assenti e con base ignota nei tre ripieghi; liste di font, con il file di ogni glifo stampato |
| Nessuna modifica implicita di pitch/MIDI | PASS | MIDI identico byte per byte con e senza i glifi, anche con `\smuflOn`, 2.26.0 e 2.27.6 |

Del mandato: nome canonico, codepoint validato (`U+XXXX` in `U+E000`–`U+F8FF`), scelta del font, varianti e
ripiego; il contratto dichiara che un glifo stampato non ha semantica; nove simboli specialistici sui tre
font, presenti e assenti, confrontati con ciò che il core dice del font (in locale).

### File

| File | Contenuto |
|---|---|
| `adapter/ly/smufl/glyphs.scm`, `variants-schema-1.scm`, `glyphnames-schema-1.scm` | nuovi: ricerca, varianti, messaggi e schemi |
| `adapter/ly/smufl/glyphnames.smufl.scm` | nuovo, **generato**: 2 932 nomi e codepoint standard, con attribuzione FSA |
| `adapter/ly/smufl/{smufl.ily,adapter.scm,outlines.scm,profile.scm}` | comandi nuovi, ricerca oltre il profilo, contorni dei glifi propri, due radici del lettore |
| `src/smufl_core/{variantsfile.py,namesfile.py}` | nuovi: generatori; comandi `variants` e `glyphnames` |
| `src/smufl_core/{__main__.py,profile.py,outlinefile.py}` | comandi, radici, prova di un contorno |
| `examples/glyphs.ly`, `tests/test_glyphs.py` | nuovi |
| `tests/test_adapter.py`, `.github/workflows/core.yml` | `glyphs.scm` nel test senza `eval`; `LilyPondTest` nel job `lilypond` |
| `contract/08.01-*`, `05.01`, `05.02`, ADR-0018 e indice, `ROADMAP.md`, questo registro | documentazione |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m smufl_core glyphnames`, poi `--check` | 0 | identico; 2 932 nomi, 91 336 byte, sha256 `d934247e…f45ac8462` |
| `python3 -m smufl_core variants` sui tre font | 0 | Bravura 527 glifi propri, 0 assenti, 225 con varianti; Leland 46, 3, 30; Petaluma 151, 348, 199 |
| `PYTHONPATH=src python3 -m unittest discover -s tests` (su `ed1900f`) | 0 | 622 test OK, nessuno saltato (455 s) |
| lo stesso in una copia senza `.cache` | 0 | 622 test OK, 118 saltati |
| `LilyPondTest` di glifi, adapter, contorni e profili in una copia con i soli binari, `SMUFL_REQUIRE_LILYPOND=1` | 0 | 55 test OK, 10 saltati (font non presenti) |
| `python3 tools/invariance_check.py --base 5b54fe1` | 0 | 54 confronti, 0 diversi; 12 controlli, 0 ciechi |
| `python3 tools/baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `python3 tools/output_check.py check` | 0 | 60 combinazioni, 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `engraving_check.py check` e `applied`, `layout_check.py check` e `gaps`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi |
| `smufl_core verify`, `mapping --check`, `engraving --check`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| `adapter_check.py bench --repeat 7`, prima (`5b54fe1`) e dopo, alternati, due giri | 0 | adapter acceso: prima +22,7…+23,7 %, dopo +22,6…+23,6 %; soglia M7 25 % |
| tempo di lettura dei file nuovi (script non versionato, mediana di 9) | 0 | 13–71 ms per compilazione, solo se richiesti ([costi](contract/08.01-glifi.md#costi)) |

### Artefatti, ADR, rischi, lavoro residuo

- **Artefatti:** [immagine dell'esempio](contract/08.01-glifi.png); il file delle varianti lo scrive l'utente
  dal proprio font, il repository non ne distribuisce.
- **ADR:** 0018 proposta (file delle varianti separato dal profilo; elenco dei nomi standard; font scelto in
  modo esplicito).
- **Rischi:** margine M7 fra 1,4 e 2,4 punti, e il caricamento senza `\smuflOn` costa 10–20 ms in più; i
  simboli della partitura non si sostituiscono con varianti; un nome di glifo proprio non è portabile fra
  font; Petaluma 1.065 dichiara 499 glifi propri e ne stampa 151.
- **Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, CI
  (nessun push); in CI i test con i font fissati si saltano.
- **Restano:** merge in `main` di GATE-07 e del 08.01, da autorizzare; 08.02 e 08.03, poi il gate della
  fase 08.

Prossimo task consentito: 08.02, solo su richiesta esplicita; non eseguito.

## 08.01: push del branch ed esito della CI (2026-12-26)

Autorizzato dall'utente («Sì», alla domanda sul push di `task/08.01-glifi`, con i commit di GATE-07, per la
verifica della CI). **Non autorizzati:** merge, PR, 08.02, gate di fase.

- **Push:** `task/08.01-glifi` fino a `27376f2`, ramo nuovo su `origin`. Sostituisce «nessun push» e «CI non
  eseguita» delle voci di GATE-07 e del 08.01, che restano come registro.
- **CI:** [run 51974444856](https://github.com/fv-c/lilypond-smufl/actions/runs/51974444856) su `27376f2`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 90 test OK, 9 saltati (font fissati non in cache: 7 in `tests.test_adapter`, 2 in
  `tests.test_glyphs`); superati i test del 08.01 con i font sintetici; `baseline.py verify --with-adapter`
  24 output, 0 problemi.
- **Job `core`:** 622 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 118 (Ubuntu e macOS) e
  121 (Windows).
- **Non coperto in CI:** `examples/glyphs.ly` e i simboli specialistici con Bravura, Leland e Petaluma, e il
  benchmark di M7, che restano quelli locali.
- **Stato:** 08.01 PASS e GATE-07 PASS, invariati. La fase 08 non è PASS.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale sul branch.

Prossimo passo consentito: il merge in `main` se autorizzato; 08.02 solo su richiesta esplicita.

## 08.01: integrazione in `main` (2026-12-26)

Autorizzata dall'utente («Sì», alla domanda su integrare `task/08.01-glifi` in `main` e fare il push di
`main`). **Non autorizzati:** PR, 08.02, gate di fase.

- **Integrazione:** `main` (`66fbae0`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . task/08.01-glifi:main`), poi `git push origin main`. Entrano i commit di
  GATE-07 e del 08.01. Il branch su `origin` resta a `27376f2`.
- **CI:** verde sul branch a `27376f2` (voce precedente); da allora cambiano soli file Markdown. Gira di nuovo
  sul push di `main`.
- **Stato:** GATE-07 PASS e 08.01 PASS, in `main`. La fase 08 resta aperta: mancano 08.02, 08.03 e il gate.

Prossimo passo consentito: 08.02, solo su richiesta esplicita.

## Fase 08 / Task 08.02 — Microtonalità e tecniche estese (2026-12-26)

Chiesto dall'utente («esegui il prompt operativo 08.02»). Eseguito solo il 08.02. **Non autorizzati:**
push, merge, PR, 08.03, gate di fase.

- **Prerequisiti:** task 08.01 PASS e in `main` (`349ebb1`).
- **Revisione:** branch `task/08.02-microtoni` da `349ebb1`; `8e41558` (implementazione, test, documenti),
  poi il commit di questa voce. Nessun push.
- **Stato del task: PASS.** La fase 08 non è PASS.
- **Documento:** [08.02-microtoni](contract/08.02-microtoni.md), con la
  [tabella di supporto per famiglia](contract/08.02-microtoni.md#supporto-per-famiglia).
  [ADR-0019](adr/ADR-0019-microtoni-tecniche.md) proposta.

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Test semantici di pitch | PASS | MIDI identico byte per byte con font e tabella propria e senza; pitch bend attesi per 1/12 e 1/4; 2.26.0 e 2.27.6 |
| Test grafici | PASS | glifo per glifo su tabelle di LilyPond e proprie; posizioni e distanze uguali a quelle di LilyPond su due misure di rigo; `--svg` |
| Nessuna promessa di tuning o MIDI non verificato | PASS | dichiarato che il segno non cambia l'altezza e che l'esecuzione del pitch bend non è verificata |
| Tabella di supporto per famiglia | PASS | nel documento del task |

Del mandato: tabelle di LilyPond, frecce, tabelle proprie, cortesia, armature e cancellazioni, tecniche di
archi, ottoni e percussioni; Ekmelily valutato sulla base dell'audit 01.02 e non riusato.

### Difetti trovati e corretti

| Difetto | Da | Correzione |
|---|---|---|
| con `arabic`, `persian`, `makam` e `turkish-makam` i segni contestuali restavano in Emmentaler | 05.01 | le quattro tabelle sono riconosciute |
| le frecce in armatura restavano in Emmentaler | 05.01 | l'alterazione viene dalla tabella quando il segno ne ha una sola |
| `\thumb` restava in Emmentaler | 05.01 | sostituito nella sola `Fingering` del pollice |
| taglio addizionale non accorciato con un segno di tabella propria (in sviluppo) | 08.02 | `glyph-name` del segno di LilyPond che ne tiene il posto |

### File

| File | Contenuto |
|---|---|
| `adapter/ly/smufl/alterations.scm` | nuovo: tabelle e segni propri, letto solo se serve |
| `adapter/ly/smufl/{adapter.scm,smufl.ily,glyphs.scm}` | tecniche, pollice, `\smuflScript`, `smufl-technique`, facet |
| `examples/microtones.ly`, `tests/test_microtones.py` | nuovi |
| `tests/test_adapter.py`, `.github/workflows/core.yml` | `alterations.scm` nel test senza `eval`; `LilyPondTest` nel job `lilypond` |
| `contract/08.02-*`, `05.01`, ADR-0019 e indice, `ROADMAP.md`, questo registro | documentazione |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests` | 0 | 634 test OK, nessuno saltato (482 s) |
| `python3 tools/invariance_check.py --base 349ebb1` | 0 | 54 confronti, 0 diversi; 12 controlli, 0 ciechi |
| `python3 tools/baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `python3 tools/output_check.py check` | 0 | 60 combinazioni, 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `engraving_check.py check` e `applied`, `layout_check.py check` e `gaps`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi, gap come registrati |
| `smufl_core verify`, `mapping --check`, `engraving --check`, `glyphnames --check`; `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| `adapter_check.py bench --repeat 7`, prima (`349ebb1`) e dopo, alternati, due giri | 0 | adapter acceso: prima +22,6…+22,8 %, dopo +23,1…+23,9 %; soglia M7 25 % |
| prove con Bravura, non versionate: armature e cortesia delle quattro tabelle, nomi accettati in una tabella propria | 0 | come nella tabella di supporto |

### Artefatti, ADR, rischi, lavoro residuo

- **Artefatti:** [immagine dell'esempio](contract/08.02-microtoni.png).
- **ADR:** 0019 proposta (tabella di LilyPond con `smufl.NOME`; segno, altezza e resa separati; tecnica
  dichiarata).
- **Rischi:** margine M7 sceso fra 1,1 e 1,9 punti; le tabelle proprie ripetono in Scheme la composizione
  che LilyPond fa in C++, da ricontrollare a ogni nuova versione; le quattro tabelle copiate vanno
  riallineate se LilyPond le cambia (in quel caso tornano in Emmentaler con avviso).
- **Limiti noti:** `mirroredflat` del makam in armatura; `mirroredflat` senza glifo SMuFL; voci `smufl.`
  senza `\smuflOn` o nel markup `\accidental`; taglio addizionale negli accordi (limite di LilyPond).
- **Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, CI (nessun push);
  tabelle proprie con Leland e Petaluma; come un lettore MIDI esegue il pitch bend; in CI l'esempio con
  Bravura si salta.
- **Restano:** merge in `main`, da autorizzare; 08.03 e il gate della fase 08.

Prossimo task consentito: 08.03, solo su richiesta esplicita; non eseguito.

## 08.02: push del branch ed esito della CI (2026-12-26)

Autorizzato dall'utente («Sì», alla domanda sul push di `task/08.02-microtoni` per la verifica in CI).
**Non autorizzati:** merge, PR, 08.03, gate di fase.

- **Push:** `task/08.02-microtoni` fino a `5d20f74`, ramo nuovo su `origin`. Sostituisce «nessun push» e «CI
  non eseguita» della voce del 08.02, che resta come registro.
- **CI:** [run 51994665724](https://github.com/fv-c/lilypond-smufl/actions/runs/51994665724) su `5d20f74`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 101 test OK, 9 saltati (font fissati non in cache: 7 in `tests.test_adapter`, 2 in
  `tests.test_glyphs`); superati gli 11 test di `tests.test_microtones.LilyPondTest` con il font sintetico;
  `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Job `core`:** 634 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 130 (Ubuntu e macOS) e
  133 (Windows).
- **Non coperto in CI:** `examples/microtones.ly` con Bravura, le prove manuali con Bravura e il benchmark di
  M7, che restano quelli locali.
- **Stato:** 08.02 PASS, invariato. La fase 08 non è PASS.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale sul branch.

Prossimo passo consentito: il merge in `main` se autorizzato; 08.03 solo su richiesta esplicita.

## 08.02: integrazione in `main` (2026-12-26)

Autorizzata dall'utente («Sì», alla domanda su integrare `task/08.02-microtoni` in `main` e fare il push di
`main`). **Non autorizzati:** PR, 08.03, gate di fase.

- **Integrazione:** `main` (`349ebb1`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . task/08.02-microtoni:main`), poi `git push origin main`. Entrano i commit
  del 08.02. Il branch su `origin` resta a `5d20f74`.
- **CI:** verde sul branch a `5d20f74` (voce precedente); da allora cambia il solo registro. Gira di nuovo sul
  push di `main`.
- **Stato:** 08.02 PASS, in `main`. La fase 08 resta aperta: mancano 08.03 e il gate.

Prossimo passo consentito: 08.03, solo su richiesta esplicita.

## Fase 08 / Task 08.03 — Percussioni, compositi e catalogo (2026-12-27)

Chiesto dall'utente («esegui il prompt operativo 08.03»). Eseguito solo il 08.03. **Non autorizzati:**
push, merge, PR, gate di fase.

- **Prerequisiti:** task 08.02 PASS e in `main` (`0e4bfdd`).
- **Revisione:** branch `task/08.03-percussioni` da `0e4bfdd`; `8ac9e8a` (percorsi del validatore del
  profilo) e `c697e23` (implementazione, test, documenti), poi il commit di questa voce. Nessun push.
- **Stato del task: PASS.** La fase 08 non è PASS.
- **Documento:** [08.03-percussioni-compositi](contract/08.03-percussioni-compositi.md), con la
  [matrice di supporto](contract/08.03-matrice.md) e i [cataloghi](contract/08.03-catalogo/).
  [ADR-0020](adr/ADR-0020-compositi.md) proposta.

### Criteri di accettazione

| Criterio | Esito | Prova |
|---|---|---|
| Catalogo deterministico | PASS | `catalog --check`: cataloghi di Bravura, Leland e Petaluma identici byte per byte; nel test, stesso font e stessi byte |
| Corpus specialistico compilabile | PASS | 9 file, tre font, 2.26.0 e 2.27.6, 0 problemi; restano 29, 131 e 73 glifi di Emmentaler contati per grob e nome, tutti dichiarati |
| Regressioni core verdi | PASS | 654 test; invarianza con `0e4bfdd` 54 confronti, 0 diversi; 28 comandi a exit 0 |
| Limitazioni pubbliche e riproducibili | PASS | limiti per grob e glifo nella matrice; il corpus fallisce se uno non si osserva più |

Del mandato: teste speciali e a forme, segni di percussione, linee di più segmenti, composizioni (longa,
massima) e legature per nome; comportamento dei glifi opzionali di un font; catalogo per font; matrice con
accesso diretto, mapping, geometria e semantica in colonne separate.

### Difetti trovati e corretti

| Difetto | Da | Correzione |
|---|---|---|
| avviso di dipendenza ciclica con le code mensurali | 06.01 | la misura del gambo non chiede lo stencil di una coda mensurale |
| con le punte SMuFL la staffa di un gruppo si spostava a sinistra: sistemi più larghi fino a 1,6 spazi, punte sul numero di battuta (in sviluppo, trovato da `layout_check.py`) | 08.03 | la staffa tiene il riquadro X di LilyPond; test nuovo, che senza la correzione fallisce |
| adapter acceso oltre la soglia M7, +25,9 % e +26,2 % (in sviluppo) | 08.03 | percorsi del validatore del profilo composti solo per un errore; soglia invariata |
| catalogo e file delle varianti contavano in modo diverso i glifi propri senza riquadro (in sviluppo) | 08.03 | stesso criterio |

### File

| File | Contenuto |
|---|---|
| `adapter/ly/smufl/composite.scm` | nuovo: segni di più glifi, linee di stile trillo, longa e massima; letto solo se serve |
| `adapter/ly/smufl/{adapter.scm,glyphs.scm,smufl.ily}` | grob nuovi, parentesi, punte, `\smuflLigature`, facet |
| `adapter/ly/smufl/{mapping-schema-1,mapping.smufl,variants-schema-1}.scm` | formati 1.1: ricette e legature |
| `adapter/ly/smufl/profile.scm` | percorsi del validatore composti solo per un errore |
| `src/smufl_core/{catalogue.py,__main__.py,adaptermap.py,variantsfile.py}` | comando `catalog`, ricette, legature |
| `data/mapping/support-matrix.json`, `tools/specialist_check.py`, `corpus/specialist/` | nuovi |
| `tools/{adapter_check.py,smufl_coverage.py}` | tre grob tolti dall'elenco dei non sostituiti; `catalog [--check]` |
| `examples/composites.ly`, `tests/test_specialist.py` | nuovi |
| `tests/{test_adapter,test_glyphs}.py`, `.github/workflows/core.yml` | `composite.scm` nel test senza `eval`; catalogo e matrice nel job `core`, `LilyPondTest` nel job `lilypond` |
| `contract/08.03-*`, `05.01`, `08.01`, ADR-0020 e indice, `ROADMAP.md`, questo registro | documentazione |

### Comandi eseguiti

| Comando | Exit | Esito |
|---|---|---|
| `PYTHONPATH=src SMUFL_REQUIRE_LILYPOND=1 python3 -m unittest discover -s tests` | 0 | 654 test OK, nessuno saltato (522 s) |
| `python3 tools/invariance_check.py --base 0e4bfdd` | 0 | 54 confronti, 0 diversi; 12 controlli, 0 ciechi |
| `python3 tools/baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `python3 tools/output_check.py check` | 0 | 60 combinazioni, 0 problemi |
| `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py`, `engraving_check.py check` e `applied`, `layout_check.py check` e `gaps`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi, gap come registrati |
| `smufl_core verify`, `mapping --check`, `engraving --check`, `glyphnames --check`; `smufl_mapping.py check`, `smufl_coverage.py reports --check` e `catalog --check`, `specialist_check.py check` e `matrix --check`, `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | identici o 0 problemi |
| `adapter_check.bench(7)` con l'adapter di `0e4bfdd` (copia da `git archive`) e con quello del task, due giri | 0 | adapter acceso: prima +23,1…+24,3 %, dopo +22,6…+23,7 %; soglia M7 25 % |
| sull'albero committato: `unittest tests.test_specialist tests.test_glyphs tests.test_adapter`, `baseline.py verify --with-adapter`, `adapter_check.py check`, `specialist_check.py check` e `matrix --check`, `smufl_coverage.py catalog --check` | 0 | 83 test OK; 0 problemi |

Un primo giro completo aveva `layout_check.py check` a exit 1 (la staffa, sopra); la tabella riporta il giro
dopo la correzione. Dopo quel giro sono cambiati solo numeri nei documenti e due righe vuote in coda.

### Artefatti, ADR, rischi, lavoro residuo

- **Artefatti:** [immagine dell'esempio](contract/08.03-compositi.png), Bravura su 2.26.0.
- **ADR:** 0020 proposta (si parte dallo stencil di LilyPond; un segno non è mai di due font; legature solo
  per nome; matrice dichiarata a mano e verificata dal corpus).
- **Rischi:** margine M7 di 1,3 punti nel caso peggiore dell'ultimo giro, con un gradino del garbage
  collector di circa 2,5 punti a 2 MB di allocazione; `composite.scm` riconosce la composizione che LilyPond
  fa in C++, da ricontrollare a ogni nuova versione (il corpus la segnala).
- **Limiti noti:** graffa; basso figurato; diagrammi d'arpa; teste delle legature vaticane e code mensurali;
  teste a triangolo, forme girate di Walker e Funk, `halfopen`; Leland senza teste a forme, Leland e
  Petaluma quasi senza notazione antica.
- **Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, CI (nessun push);
  nessuna misura della geometria di teste, percussioni, parentesi, intavolatura e notazione antica (solo
  osservata); in CI il corpus con i font veri e l'esempio si saltano.
- **Restano:** push del branch e merge in `main`, da autorizzare; il gate della fase 08.

Prossimo task consentito: gate della fase 08, solo su richiesta esplicita; non eseguito.

## 08.03: push del branch ed esito della CI (2026-12-27)

Autorizzato dall'utente («sì», alla domanda sul push di `task/08.03-percussioni` per la verifica in CI).
**Non autorizzati:** merge, PR, gate di fase.

- **Push:** `task/08.03-percussioni` fino a `2a8c114`, ramo nuovo su `origin`. Sostituisce «nessun push» e
  «CI non verificata» della voce del 08.03, che resta come registro.
- **CI:** [run 52143601880](https://github.com/fv-c/lilypond-smufl/actions/runs/52143601880) su `2a8c114`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 108 test OK, 9 saltati (font fissati non in cache: 7 in `tests.test_adapter`, 2 in
  `tests.test_glyphs`); superati i 7 test di `tests.test_specialist.LilyPondTest` con il font sintetico;
  `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Job `core`:** 654 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 139 (Ubuntu e macOS) e
  142 (Windows).
- **Non coperto in CI:** il corpus specialistico ed `examples/composites.ly` con i font veri, i controlli che
  vogliono quei font (fra cui `layout_check.py`) e il benchmark di M7, che restano quelli locali.
- **Stato:** 08.03 PASS, invariato. La fase 08 non è PASS.
- **Revisione:** questa voce cambia solo il registro ed è un commit locale sul branch.

Prossimo passo consentito: il merge in `main` se autorizzato; il gate della fase 08 solo su richiesta esplicita.

## 08.03: integrazione in `main` (2026-12-27)

Autorizzata dall'utente («Sì, integra e push», alla domanda su integrare `task/08.03-percussioni` in `main` e
fare il push di `main`). **Non autorizzati:** PR, gate di fase.

- **Integrazione:** `main` (`0e4bfdd`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . task/08.03-percussioni:main`), poi `git push origin main`. Entrano i commit
  del 08.03. Il branch su `origin` resta a `2a8c114`.
- **CI:** verde sul branch a `2a8c114` (voce precedente); da allora cambia il solo registro. Gira di nuovo sul
  push di `main`.
- **Stato:** 08.03 PASS, in `main`. La fase 08 resta aperta: manca il gate.

Prossimo passo consentito: il gate della fase 08, solo su richiesta esplicita.

## Fase 08 / GATE-08 — Gate di fase (2026-12-27)

- **Origine:** gate richiesto dall'utente. **Non autorizzati:** push, merge, PR, fase 09.
- **Revisione:** branch `task/08-gate` da `main` `ed4f92c` (uguale a `origin/main`, CI 52154737063 verde,
  13 job su 13); i commit del gate toccano solo Markdown.
- **Stato della fase 08: PARTIAL.** I comandi del progetto passano tutti; la geometria delle famiglie
  `observed` ha difetti non dichiarati. Nessuna deroga, soglie e tolleranze invariate, nessun difetto corretto.
- **Documento:** [gate-08](contract/gate-08.md). ADR-0018, 0019 e 0020 restano **proposte**.

### Criteri

| Criterio | Esito | Evidenza |
|---|---|---|
| Release candidate per il perimetro dichiarato | **PARTIAL** | D1: gambi mensurali sul lato della testa con Bravura e Leland |
| Documentata | **PARTIAL** | D3: due limiti superati nel 05.01; D1 e D2 non scritti |
| Validata su corpus essenziale | PASS | strumenti del progetto e verifica del gate 06 ripetuta |
| Validata su corpus specialistico | **PARTIAL** | compila, 0 problemi di `specialist_check.py`; D1 e D2 alla misura del gate |
| Nessuna conformità globale implicita | PASS | matrice e contratti |
| 08.01 e 08.02 | PASS | suite, esempi, MIDI, diagnostica |
| 08.03 | **PARTIAL** solo «limitazioni pubbliche» | D1 e D2 non sono nella matrice |

### File

`contract/gate-08.md` (nuovo), `ROADMAP.md`, questo registro. `adapter/`, `data/`, `src/`, `tools/`,
`tests/`, `corpus/`, `examples/`, `baseline/` non modificati.

### Comandi eseguiti (su `ed4f92c`, Python 3.13.0, `PYTHONPATH=src SMUFL_REQUIRE_LILYPOND=1`)

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests -v` | 0 | 654 test OK, nessuno saltato (531 s) |
| `invariance_check.py --base 5b54fe1` (prima della fase 08) | 0 | 0 diversi |
| `baseline.py verify`; `verify --with-adapter` | 0 / 0 | 0 problemi |
| `output_check.py check`, `adapter_check.py check`, `anchor_check.py`, `collision_check.py`, `registration_check.py` | 0 | 0 problemi |
| `engraving_check.py check` e `applied`, `layout_check.py check` e `gaps`, `profile_cases.py check`, `profile_corpus.py check --lilypond` | 0 | 0 problemi, gap come registrati |
| `smufl_core verify`, `mapping --check`, `engraving --check`, `glyphnames --check` | 0 | identici |
| `smufl_mapping.py check`, `smufl_coverage.py reports --check`, `catalog --check`, `cmaps --check` | 0 | identici |
| `specialist_check.py check`; `matrix --check` | 0 / 0 | 9 file × 3 font × 2 versioni, 0 problemi; restano 29, 131, 73 glifi Emmentaler dichiarati |
| `ir_golden.py check`, `font_metrics.py report --check`, `lily_inventory.py check`, `corpus_requests.py check` | 0 | 0 problemi |
| `anchor_check`, `collision_check`, `registration_check` sui 10 file di `corpus/essential/` (comando del [gate 06](contract/gate-06.md)) | 0 | gambi a 0 nei 10 file; a 1 le collisioni di `05-time` e `06-flags-beams`, la registrazione di `02-rests`, `05-time` e `07-dots-scripts-dynamics`: le segnalazioni del gate 06, nessuna nuova |
| collisioni e registrazione di `05-time` su una riga (`line-width = 400\mm`) | 0 / 0 | 0 problemi |
| `collision_check` e `registration_check` sui 9 file specialistici | 1 su `noteheads.ly` e `percussion.ly` | non applicabili così come sono; gli altri 7 a 0 |
| le stesse su copie ridotte dei due file | 1 (collisioni di `noteheads.ly`, Petaluma), 0 il resto | le code di D2 |
| esempi come documentati, da `git archive`, 5 × 2 versioni | 0 | nessun avviso |
| confronto MIDI (script del gate) | 0 | 38 confronti, 0 diversi |
| catalogo dei tre font con `PYTHONHASHSEED` 0 e 4242 (`smufl_core catalog --otf`) | 0 | JSON e Markdown identici |
| riproduzione di D1 e D2 ([gate-08](contract/gate-08.md#riproduzione-di-d1-e-d2)) | 0 | come nelle tabelle dei difetti |
| `adapter_check.py bench --repeat 11`, due giri alternati all'adapter di `5b54fe1` (a batteria) | 0 | acceso +23,7 / +23,4 % (2.26.0), +23,2 / +23,5 % (2.27.6); fase 07: +22,2 / +23,2 e +23,3 / +23,0; caricato e non attivo 15,4–16,7 %; soglia 25 % |
| `gc-times` sul brano del benchmark | 0 | con l'adapter 22 collection prima e dopo la fase 08 (senza: 24 su 2.26.0, 22 su 2.27.6) |

### Rischi, non verificato, lavoro residuo

- **Rischio:** margine di 1,3 punti sulla soglia M7, e il tempo sale a gradini con le collection di Guile.
  Il corpus specialistico con i font veri non gira in CI.
- **Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, revisione di un
  incisore, intonazione all'ascolto, CI su questo branch; longa e massima con i font veri alla misura delle
  collisioni.
- **Restano:** correggere D1 e D3 e decidere D2 (dichiarare o correggere), poi rigiudicare il gate. Solo su
  richiesta esplicita.

Prossimo passo consentito: la correzione dei difetti e il nuovo giudizio del gate 08, su richiesta
esplicita. La fase 09 non è consentita.

## GATE-08 — Correzione e nuovo giudizio (2026-12-28)

Chiesto dall'utente («Correggi e rigiudica»). **Non autorizzati:** push, merge, PR, fase 09. Aggiorna la voce
precedente. Rapporto: [gate-08](contract/gate-08.md#nuovo-giudizio).

- **Stato della fase 08: PARTIAL**, solo per la soglia M7 sui tempi. D1 e D3 corretti; D2 corretto per le
  teste «fa» di Petaluma e dichiarato nella matrice per le code. Criteri della macro e task 08.01–08.03
  soddisfatti. Nessuna deroga, soglie invariate. ADR-0018, 0019 e 0020 restano **proposte**.
- **Commit:** `e4fb0de` (D1, D2), `ee6e8dc` (D3), «Cover drum staves» (corpus dei gambi), poi quello di questa
  voce. Nessun push.
- **File:** `adapter/ly/smufl/adapter.scm`; `tests/test_adapter.py`, `tests/test_specialist.py`;
  `tools/anchor_check.py`, `tools/specialist_check.py`; `corpus/anchors/styles.ly` (nuovo);
  `data/mapping/support-matrix.json`; contratti 05.01, 06.01, 08.03-matrice; ADR-0013 e indice; rapporto,
  `ROADMAP.md`, registro.
- **Decisioni:** il gambo delle teste mensurali resta quello di LilyPond; un anchor sul lato opposto della
  testa non è seguito (ADR-0013, eccezioni). Scostandosi dalla scelta annunciata (dichiarare D2), il «fa» di
  Petaluma è stato corretto: col gambo in su la coda copriva la testa.
- **Emerso nel rifare le prove:** D1 toccava anche il piatto cinese nei righi di percussioni, Petaluma
  compreso; già corretto da `e4fb0de`, ora nel corpus dei gambi (visto fallire con l'adapter di `ed4f92c`).
- **Test nuovi, visti fallire prima:** gambi mensurali al centro; anchor sul lato opposto non seguito.

| Comando (su `ee6e8dc`) | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests -v` (`SMUFL_REQUIRE_LILYPOND=1`) | 0 | 659 test OK, nessuno saltato (572 s) |
| gli altri 28 comandi della voce precedente, compresi `invariance_check.py --base 5b54fe1` e `baseline.py verify` con e senza adapter | 0 | 0 problemi o identici; `anchor_check.py` confronta i gambi di stile (272 su `ee6e8dc`) |
| su «Cover drum staves»: `anchor_check.py`, `test_attachment_points_of_the_real_fonts`, `StemSidesTest` | 0 | 276 gambi di stile per font e versione, 0 problemi |
| lati dei gambi nelle 7 tabelle di stile dei tamburi (script non versionato) | 0 | 432 per font e versione: dopo la correzione nessuna differenza da Emmentaler |
| catalogo dei tre font con `PYTHONHASHSEED` 0 e 4242; 9 file specialistici in PNG, confrontati con la prima esecuzione | 0 | identici; cambiano solo i gambi corretti |
| job della CI rifatti qui: copia senza `.cache`, `unittest` con Python 3.12 e 3.14; soli binari, `SMUFL_REQUIRE_LILYPOND=1`; `baseline.py verify --with-adapter` | 0 | 659 OK, 141 saltati; 110 OK, 9 saltati; 0 problemi |
| prove del gate ripetute: corpus essenziale e specialistico, esempi 5 × 2, diagnostica, riproduzione di D1 e D2 | come nella voce precedente | stesse segnalazioni, nessuna nuova; D1 e «fa» a posto |
| confronto MIDI (script del gate) | 0 | 38 confronti, 0 diversi; il primo lancio è uscito a 1 perché mancava la cartella di destinazione |
| `adapter_check.py bench --repeat 11`, dieci giri nel repository | 0 | adapter acceso, mediana +23,50 % (2.26.0) e **+25,25 %** (2.27.6); soglia 25 % |
| lo stesso, alternato prima/dopo la correzione, tre giri | 0 | 2.27.6: prima +23,9 %, dopo +23,3 % (mediane) |
| `gc-times` sul brano del benchmark, `ed4f92c` e `ee6e8dc` | 0 | 22 collection in entrambi, su entrambe le versioni |

**Rischi:** M7 senza margine: lo stesso codice legge su 2.27.6 fra 23,3 e 26,5 % in finestre diverse, per una
causa non trovata; la CI non misura i tempi. **Non verificato:** 2.24, altre piattaforme, LilyPond arm64,
Python 3.10 e 3.11 su questi commit, revisione di un incisore, intonazione all'ascolto, CI su questi commit
(nessun push).

Prossimo passo: la scelta dell'utente su M7 (deroga, oppure ridurre il costo dell'adapter e rimisurare). La
fase 09 non è consentita.

## GATE-08 — Deroga sui tempi e chiusura (2026-12-28)

L'utente ha concesso una **deroga sulla soglia M7** per il gate 08. L'approvazione è arrivata tramite la
sessione che coordina il lavoro, con domanda e risposta testuali: «Vuoi che la sessione del gate registri una
deroga sulla soglia M7, porti il gate a PASS WITH WAIVER e accetti le ADR 0018, 0019 e 0020?» — «Sì».

- **Stato: PASS WITH WAIVER.** Sostituisce il PARTIAL delle voci precedenti, che restano come registro. Fase 08
  chiusa e milestone M2 raggiunta con la deroga, sul branch `task/08-gate`, non ancora in `main`.
- **Deroga:** M7 (overhead mediano ≤ 25 %) resta **non soddisfatta** su 2.27.6, mediana di dieci giri +25,25 %
  (+23,50 % su 2.26.0); vale per questo giudizio ([deroga](contract/gate-08.md#deroga-sui-tempi)). Nessuna
  soglia né criterio modificato. Motivo non indicato nell'approvazione.
- **ADR:** 0018, 0019 e 0020 **accettate**.
- **Revisione:** codice invariato dal commit «Cover drum staves»; questa voce cambia solo Markdown: rapporto,
  ADR-0018–0020 e indice, `ROADMAP.md`, registro.
- **Verifiche:** collegamenti relativi dei file toccati e `git diff --check` (exit 0). Le altre sono quelle della
  voce precedente, su codice identico.
- **Autorizzati:** i commit sul branch. **Non autorizzati:** push, merge, PR, fase 09.
- **Rischi:** margine M7 nullo per le aggiunte future; lo stesso codice legge fra 23,3 e 26,5 % su 2.27.6 in
  finestre diverse, per una causa non trovata. **Non verificato:** 2.24, altre piattaforme, LilyPond arm64,
  Python 3.10 e 3.11, revisione di un incisore, intonazione all'ascolto, CI su questi commit.
- **Restano:** osservazioni O1 e O3 del rapporto; integrazione in `main`.

Prossimo passo: l'integrazione in `main`, da autorizzare. La fase 09 non è avviata; il suo prerequisito (build
da sorgente) resta aperto.

## GATE-08: CI e integrazione in `main` (2026-12-29)

Autorizzata dall'utente («sì, portalo in main», alla domanda «Porto il gate 08 in main, se la CI è verde?»).
**Non autorizzati:** PR, fase 09.

- **Push:** `task/08-gate` fino a `0d4a517`, ramo nuovo su `origin`. Sostituisce «nessun push» e «CI su questi
  commit non verificata» delle voci del GATE-08, che restano come registro.
- **CI:** [run 52474907450](https://github.com/fv-c/lilypond-smufl/actions/runs/52474907450) su `0d4a517`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `lilypond`:** 110 test OK, 9 saltati (font fissati non in cache: 7 in `tests.test_adapter`, 2 in
  `tests.test_glyphs`), passati i due test nuovi sui gambi; `baseline.py verify --with-adapter` 24 output, 0
  problemi.
- **Job `core`:** 659 test OK in tutte le 12 combinazioni, Python 3.10–3.14 (quindi anche 3.10 e 3.11, non
  provati in locale); saltati 141 (Ubuntu e macOS) e 144 (Windows).
- **Non coperto in CI:** corpus specialistico, `anchor_check.py` con i font veri (e quindi il lato dei gambi) e
  il benchmark di M7, che restano quelli locali.
- **Integrazione:** `main` (`ed4f92c`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . task/08-gate:main`), poi `git push origin main`. Il branch su `origin`
  resta a `0d4a517`.
- **Stato:** GATE-08 PASS WITH WAIVER, in `main`. Fase 08 chiusa, M2 raggiunta con la deroga.

La fase 09 non è avviata; richiede prima la build di LilyPond da sorgente.

## Task 09.00 — Build di LilyPond da sorgente (2026-12-29)

Prerequisito della fase 09 (GATE-01). **La fase 09 non è avviata.** Revisione iniziale `159558d`; lavoro sul
branch `claude/fervent-solomon-f3cdd5`, non pubblicato e non in `main`.

- **Stato del task:** PASS. Regressioni di upstream: tutti i gruppi tranne `lilypond-book` (manca `texinfo`).
- **Autorizzazione:** download di GNU make 4.4.1 e FontForge 20251009 e compilazione in `.cache/`
  («Sì, scarica»). **Non autorizzati:** installazioni di sistema, push, merge, PR, contatti upstream.
- **File:** creati `tools/source_build.py`, `tests/test_source_build.py`, `baseline/source-build-pins.json`,
  `docs/implementation/contract/09.00-build-da-sorgente.md`; modificati `baseline/README.md`, `ROADMAP.md` e
  questo registro. Non toccati: codice di LilyPond, `adapter/`, `baseline/output/`, manifest.
- **Ambiente:** macOS 14.8.9 arm64, nativo; librerie di Homebrew e TeX Live 2024 già presenti.
- **Comandi ed exit code:** tabella in [09.00](contract/09.00-build-da-sorgente.md). Build delle due versioni
  exit 0; smoke test 14/14 ciascuna; regressioni 9 gruppi su 10 (2.26.0) e 11 su 12 (2.27.6).
- **Test del repository:** `python3 -m unittest discover -s tests` exit 0, 664 test, 140 saltati (binari e
  font fissati non in cache nel worktree).
- **Difetti corretti:** `configure` senza `gettext` dava un binario che non apriva file con nomi non ASCII;
  lo smoke test cercava un riferimento inesistente.
- **ADR:** nessuna nuova. ADR-0005 resta provvisoria: la condizione 1 della sua decisione (build e
  regressioni in locale) va valutata alla fase 09.
- **Rischi:** librerie non fissate; font di testo assenti dall'installazione; provata solo su questa macchina.
- **Prossimo task autorizzato:** nessuno in automatico; la fase 09 solo su richiesta esplicita.

## Task 09.00: CI e integrazione in `main` (2026-12-29)

Autorizzata dall'utente («Sì, procedi», alla domanda «Pubblico il branch per la CI e, se è verde, porto i commit in
main su GitHub?»). **Non autorizzati:** PR, fase 09, `texinfo`.

- **Push:** `claude/fervent-solomon-f3cdd5` fino a `5bbc341`, come ramo nuovo `task/09.00-build-sorgente` su
  `origin`. Sostituisce «non pubblicato e non in `main`» della voce del task, che resta come registro.
- **CI:** [run 52547986923](https://github.com/fv-c/lilypond-smufl/actions/runs/52547986923) su `5bbc341`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `core`:** 664 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 141 (Ubuntu e macOS) e 144
  (Windows). I 5 test di `tests.test_source_build` passano in tutte e 12.
- **Job `lilypond`:** 110 test OK, 9 saltati; `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Non coperto in CI:** la build da sorgente, lo smoke test e le regressioni di upstream, che restano quelli
  locali.
- **Integrazione:** `main` (`159558d`) antenato diretto: avanzamento fast-forward fino al commit di questa voce,
  senza cambiare branch (`git fetch . claude/fervent-solomon-f3cdd5:main`), poi `git push origin main`. Il branch
  `task/09.00-build-sorgente` su `origin` resta a `5bbc341`.
- **Stato:** task 09.00 PASS, in `main`. La fase 09 non è avviata.

## Correzione: `--allow-version-mismatch` in `profile`, `variants` e `outlines` (2026-12-29)

Fuori dalle fasi numerate. **La fase 09 non è avviata.** Revisione iniziale `df6b358`; lavoro sul branch
`task/allow-version-mismatch`, non pubblicato e non in `main`.

- **Stato:** PASS in locale.
- **Difetto:** con l'opzione il comando stampava l'avviso e poi falliva con `font-version-mismatch`, exit 1.
  `FontCache.load` accettava la versione diversa, ma `Entry.view()`, da cui passano i tre comandi
  (`profile.profile_datum`), la ricontrollava senza l'opzione.
- **Correzione:** `Entry.view()` accetta ciò che `load()` ha accettato. Senza l'opzione i tre comandi rifiutano
  come prima.
- **File:** `src/smufl_core/fontcache.py`, `tests/test_font_cache.py`, `tests/test_profile.py` e questo registro.
- **Comandi ed esito:** `python3 -m unittest tests.test_profile.GeneratorTest tests.test_font_cache`, 52 test:
  prima della correzione 3 failure e 1 errore, attesi; dopo, OK. `python3 -m unittest discover -s tests`: 665
  test OK, nessuno saltato.
- **Prova su un font reale:** Golden Age installato (font 1.005, metadata 1.4): `profile`, `variants` e
  `outlines` exit 0 con l'opzione; LilyPond 2.26.0 `--png` e `--svg` exit 0; il profilo dichiara
  `(versions different)`.
- **Rischi:** con metadata di un'altra versione box e ancore possono non corrispondere al font senza segni
  visibili; l'avviso resta.
- **Non verificato:** Golden Age con LilyPond 2.27.6; CI (nessun push).

## Correzione di `--allow-version-mismatch`: CI e integrazione in `main` (2026-12-29)

Autorizzata dall'utente («sì, pubblica il branch» e «sì, porta la correzione in main e pubblica»). **Non
autorizzati:** PR, fase 09.

- **Push:** `task/allow-version-mismatch` fino a `cadcabd`, su `origin`. Sostituisce «non pubblicato e non in
  `main`» e «CI (nessun push)» della voce della correzione, che resta come registro.
- **CI:** [run 52600912525](https://github.com/fv-c/lilypond-smufl/actions/runs/52600912525) su `cadcabd`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `core`:** 665 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 141 (Ubuntu e macOS) e 144
  (Windows).
- **Job `lilypond`:** 110 test OK, 9 saltati; `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Integrazione:** `main` (`df6b358`) antenato diretto: avanzamento fast-forward fino al commit di questa voce
  (`git merge --ff-only task/allow-version-mismatch`), poi `git push origin main`. Il branch
  `task/allow-version-mismatch` su `origin` resta a `cadcabd`.
- **Stato:** correzione PASS, in `main`. La fase 09 non è avviata.

## Correzione: parentesi di `\parenthesize` e dell'altezza di un trillo (2026-12-30)

Fuori dalle fasi numerate. **La fase 09 non è avviata.** Revisione iniziale `c3f3bcf`; lavoro sul branch
`task/parentesi-origine`, non pubblicato e non in `main`.

- **Stato:** PASS in locale.
- **Difetto:** segnalato dall'utente su un `\pitchedTrill` con Bravura. La parentesi sinistra era spostata a
  destra di tutta la sua larghezza: con un trillo il suo riquadro entrava in quello del bemolle (−0,06 spazi,
  contro 0,30 di Emmentaler), con `\parenthesize` in quello della testa (−0,08 contro 0,20).
  `parentheses-interface::print` di LilyPond posiziona ogni parentesi contando che il glifo abbia l'origine sul
  lato rivolto al contenuto; quelli di SMuFL l'hanno a sinistra. Misurato con Bravura, Leland, Petaluma ed
  Ekmelos su 2.26.0 e 2.27.6.
- **Correzione:** `smufl::facing`: dopo la sostituzione il lato rivolto al contenuto resta dove lo ha
  Emmentaler.
- **Controllo:** `collision_check` non guardava queste parentesi. Ora confronta con Emmentaler la distanza di
  ciascuna da ciò che racchiude e le include nelle sovrapposizioni; il corpus ha una sezione `parentheses`,
  `test_adapter` un caso col font sintetico.
- **File:** `adapter/ly/smufl/adapter.scm`, `tools/collision_check.py`, `corpus/collisions/collisions.ly`,
  `tests/test_adapter.py`, contratti [06.02](contract/06.02-collisioni.md) e
  [08.03](contract/08.03-percussioni-compositi.md) e questo registro.
- **Comandi ed esito:** prima della correzione `python3 tools/collision_check.py` exit 1 con problemi sui tre
  font e il nuovo test 2 failure, attesi. Dopo: `collision_check.py` exit 0; `python3 -m unittest discover -s
  tests`: 666 test OK, nessuno saltato; `python3 tools/baseline.py verify --with-adapter`: 24 output, 0
  problemi.
- **Rischi:** con Leland il taglio addizionale raggiunge di 0,028 spazi le parentesi di `\parenthesize`
  (a destra già prima, 0,026). Dichiarato in `collision_check.KNOWN`.
- **Non verificato:** font SMuFL diversi dai quattro; Ekmelos solo nelle distanze, non nel controllo delle
  collisioni; CI (nessun push).

## Correzione delle parentesi: CI e integrazione in `main` (2026-12-30)

Autorizzata dall'utente («pubblica» e «Sì, se è verde»). **Non autorizzati:** PR, fase 09.

- **Push:** `task/parentesi-origine` fino a `3513002`, su `origin`. Sostituisce «non pubblicato e non in `main`»
  e «CI (nessun push)» della voce della correzione, che resta come registro.
- **CI:** [run 52788789785](https://github.com/fv-c/lilypond-smufl/actions/runs/52788789785) su `3513002`,
  **verde, 13 job su 13, al primo tentativo**.
- **Job `core`:** 666 test OK in tutte le 12 combinazioni, Python 3.10–3.14; saltati 142 (Ubuntu e macOS) e 145
  (Windows).
- **Job `lilypond`:** 111 test OK, 9 saltati, con il nuovo test sul font sintetico eseguito e OK;
  `baseline.py verify --with-adapter` 24 output, 0 problemi.
- **Non verificato in CI:** `test_collisions_of_the_real_fonts` è saltato, perché i font non sono in `.cache`:
  Bravura, Leland e Petaluma sono stati controllati solo in locale.
- **Integrazione:** `main` (`c3f3bcf`) antenato diretto: avanzamento fast-forward fino al commit di questa voce
  (`git merge --ff-only task/parentesi-origine`), poi `git push origin main`. Il branch
  `task/parentesi-origine` su `origin` resta a `3513002`.
- **Stato:** correzione PASS, in `main`. La fase 09 non è avviata.
