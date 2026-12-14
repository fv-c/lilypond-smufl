# Roadmap e dipendenze

| Fase | Titolo | Milestone | Gate |
|---|---|---|---|
| 01 | Audit architetturale | M1 | Audit e ADR approvati tecnicamente; build/smoke baseline disponibili o blocker espliciti. Nessuna riscrittura prematura. |
| 02 | SMuFL Core | M1 | Core testabile offline, fixture reali con licenze e unit test verdi. |
| 03 | Glyph Mapping Engine | M1 | Mapping verificato del corpus essenziale; tutti gli elementi inventariati hanno stato esplicito, non necessariamente supportato. |
| 04 | Font Loader | M1 | M1: core indipendente con dati, mapping e font loader; prova su almeno Bravura e un secondo font legalmente disponibile, o blocker dichiarato. |
| 05 | LilyPond Adapter | M2 | Adapter utilizzabile senza fork; limiti geometrici ancora aperti documentati, non dichiarare pronta la produzione prima di M2. |
| 06 | Anchor & Metrics Engine | M2 | Anchor e metriche del corpus essenziale verificati; gap non risolvibili dall’adapter qualificati e tracciati per fase 10. |
| 07 | Engraving Defaults Engine | M2 | Defaults applicati dove tecnicamente supportati; precedenze e unità validate. |
| 08 | Advanced Notation Support | M2 | M2: adapter release candidate per il perimetro dichiarato, documentata e validata su corpus essenziale e specialistico; nessuna conformità globale implicita. |
| 09 | Native Font Abstraction | M3 | Provider nativo funzionante, build e regressioni essenziali verdi; integrazione avanzata demandata alla fase 10. |
| 10 | Native Engraving Integration | M3 | M3: supporto nativo opt-in verificato, patch separabili e compatibilità legacy dimostrata; full regression report richiesto. |
| 11 | Conformance & Regression Testing | M4 | Conformità dichiarata limitatamente alla matrice, CI e regressioni verdi per piattaforme promesse. |
| 12 | Distribution & Upstream | M4 | M4: release candidate riproducibile e mantenibile, pronta per revisione umana e proposta upstream, non dichiarata pubblicata. |
