# ADR-0006 — Dipendenze, linguaggi e versioni supportate

Stato: accettato (GATE-01, 2026-12-14). Proposto in 01.03.

## Contesto e vincoli

Nessun linguaggio era imposto al core prima di questa ADR. Il contratto chiede
di evitare dipendenze runtime non necessarie e, per upstream, di rispettare
linguaggi e build di LilyPond. Obiettivo versioni: 2.26 stabile, un ramo di
sviluppo fissato, 2.24 valutato a parte.

## Evidenze

- LilyPond: Python 3.10–3.99 obbligatorio in build (`configure.ac:71`); binari
  macOS 2.26.0/2.27.6 con `libexec/python3.14` (3.14.3) **[O]**.
- Lo spike usa solo la libreria standard Python e Scheme di LilyPond; funziona
  identico su 2.26.0 e 2.27.6.
- Strumenti 01.01–01.02 già in Python stdlib; test con `unittest`.
- 2.24: nessun binario nella baseline, non provato.

## Alternative per il core

| Linguaggio | Pro | Contro |
|---|---|---|
| **Python ≥ 3.10, sola stdlib** | già richiesto da LilyPond; incluso nei binari; `json` sicuro con limiti | non eseguibile dentro una compilazione LilyPond (non serve: generazione offline) |
| Scheme (Guile) | eseguibile dentro LilyPond | nessun JSON in stdlib; duplicherebbe il parser per il nativo |
| C++ | condiviso col nativo | build e distribuzione per l'adapter; nessun beneficio per M1–M2 |
| Rust/Go/Node | ecosistemi ricchi | dipendenze nuove, estranee a LilyPond |

## Decisione

- **Core** (`src/smufl_core`): Python ≥ 3.10, **solo libreria standard**. Niente
  fontTools, FontForge o pacchetti PyPI a runtime. Test: `unittest`.
- **Adapter**: LilyPond/Scheme, nessun modulo Guile esterno, solo API pubbliche
  o documentate dove possibile; quelle interne isolate nel modulo di
  compatibilità (ADR-0004).
- **Nativo**: C++ e Scheme secondo lo stile LilyPond; dipendenze esistenti
  (FreeType, Pango, fontconfig, Guile). Nessuna nuova.
- **Strumenti di sviluppo** opzionali (rasterizzazione, diff visivi): consentiti
  in `tools/` se non richiesti all'utente finale; ognuno registrato con versione.
- **Versioni LilyPond**: supporto dichiarabile per 2.26.0 (stabile) e 2.27.6
  (sviluppo, fissato al commit del tag `f9a83be0`). **2.24: non supportato**
  finché non provato sul corpus essenziale (prova pianificata in fase 05, con
  binario ufficiale fissato per hash). Il ramo di sviluppo si aggiorna solo con
  nuova baseline 01.01 e voce nel registro.
- **Piattaforme**: provato solo macOS x86_64/Rosetta; Linux e Windows da
  verificare prima di dichiararli (gate fase 11).

## Impatto

- L'utente non installa nulla oltre a LilyPond e al font.
- Upstream: nessuna dipendenza nuova da proporre.

## Test e criteri di revisione

Un test della fase 02 verifica che `src/` importi solo moduli della libreria
standard. Rivedere se un requisito (es. lettura `cmap`, fase 04) non è
soddisfacibile senza dipendenze: in tal caso nuova ADR con valutazione upstream.

## Integrazione del GATE-02 (2026-12-14)

Non cambia la decisione. Il **core** (`src/smufl_core`, solo libreria standard) è
verificato in CI (`.github/workflows/core.yml`) su Ubuntu e Windows con Python
3.10, 3.11, 3.12, 3.13 e 3.14 e su macOS Intel con 3.10 e 3.14 (estremi; i runner
macOS arm64 di GitHub cancellavano i job in coda per capacità, arm64 è verificato in
locale): il minimo dichiarato (3.10) è ora provato.
I test che richiedono i binari LilyPond girano in un job macOS x86_64 separato,
che li rende obbligatori (`SMUFL_REQUIRE_LILYPOND=1`). Questo **non** estende il
supporto dell'adapter o di LilyPond a Linux/Windows: per LilyPond restano fissati
solo i pacchetti darwin (`baseline/pins.json`) e la dichiarazione delle piattaforme
resta al gate della fase 11.
