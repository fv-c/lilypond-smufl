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
