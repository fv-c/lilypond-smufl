# ADR-0014 — Collisioni e grob composti nell'adapter

Stato: accettato (GATE-06, 2026-12-22). Proposto in 06.02.

## Contesto e vincoli

L'adapter sostituisce i glifi nello stencil già calcolato (ADR-0010). Nei grob con più glifi le
posizioni erano state calcolate per le larghezze di Emmentaler.

## Evidenze (LilyPond 2.26.0)

- `lily/stencil-integral.cc`: le skyline di un `glyph-string` seguono i contorni del font.
- `tools/collision_check.py`: fra grob diversi nessuna collisione nuova nel corpus, salvo il
  caso di Leland nel contratto; dentro un grob, distanze sbagliate fino a 0,56 spazi e
  parentesi sovrapposte in Petaluma fino a 0,24.
- `ly:skylines-for-stencil` e `ly:skyline-distance` sono pubbliche in Scheme.

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | lasciare i centri di Emmentaler | sovrapposizioni |
| B | riaffiancare con i bbox o con i cut-out | rettangoli: armature più larghe di come LilyPond le compone |
| C | ridare a ogni glifo la distanza di Emmentaler misurata sulle skyline | calcola due skyline per glifo nei soli grob composti |
| D | riscrivere `print` di alterazioni e armature | duplica regole di LilyPond |

## Decisione e motivazione

C. Riproduce la spaziatura che LilyPond ha deciso, con qualsiasi font, senza offset per glifo e
senza ripetere le sue regole.

## Impatto su API, compatibilità, sicurezza e licenze

Nessun comando né dato nuovo. Le armature e le alterazioni composte cambiano larghezza rispetto
al 05.01. Con un font disattivato nulla cambia.

## Test e criteri di revisione

`tools/collision_check.py` e `tests/test_adapter.py`, tolleranza 0,001 spazi
([06.02](../contract/06.02-collisioni.md)). Da rivedere se la fase 09 offre il provider nativo.
