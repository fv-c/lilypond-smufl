# Architecture Decision Records

Formato: `docs/implementation/templates/adr.md`. Stato "proposto" fino
all'approvazione tecnica al gate della fase 01.

| ADR | Titolo | Stato | Decisione in breve |
|---|---|---|---|
| [0001](ADR-0001-riuso-vs-riscrittura.md) | Riuso vs riscrittura | proposto | core e adapter nuovi guidati da dati; Esmuflily come oracolo di test, riuso attribuito |
| [0002](ADR-0002-layout-repository.md) | Layout del repository | proposto | monorepo leggero; nativo come serie di patch |
| [0003](ADR-0003-pipeline-dati.md) | Pipeline dei dati | proposto | SMuFL 1.4 fissato; un generatore Python; profilo S-expression letto con `read` da adapter e nativo |
| [0004](ADR-0004-strategia-adapter.md) | Strategia adapter | proposto | adapter Scheme su stencil/estensioni/ancore; niente conversione di font |
| [0005](ADR-0005-nativo-upstream.md) | Nativo e upstream | proposto, non verificabile | provider `Font_metric` SMuFL opt-in; dopo build locale e autorizzazione |
| [0006](ADR-0006-dipendenze-linguaggi.md) | Dipendenze e linguaggi | proposto | Python stdlib, Scheme LilyPond, C++ con dipendenze esistenti; 2.26.0 e 2.27.6, 2.24 escluso finché non provato |
