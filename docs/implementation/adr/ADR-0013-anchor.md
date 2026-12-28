# ADR-0013 — Anchor di gambi e code nell'adapter

Stato: accettato (GATE-06, 2026-12-22). Proposto in 06.01. Emendato al GATE-08 (2026-12-28).

## Contesto e vincoli

Dopo la fase 05 teste e gambi usavano i punti di attacco di Emmentaler sul bbox del glifo SMuFL.
L'adapter non modifica LilyPond, lascia prevalere gli override dell'utente e non cambia nulla se
non è attivato.

## Evidenze (SMuFL 1.4; LilyPond 2.26.0, `lily/note-head.cc`, `stem.cc`, `flag.cc`)

- `stemUpSE` e `stemDownNW` sono angoli del rettangolo del gambo. LilyPond porta il bordo esterno
  del gambo e la sua estremità sul punto `NoteHead.stem-attachment`, espresso da -1 a 1 sul bbox.
  I due modelli coincidono senza correzioni.
- `stemUpNW` e `stemDownSW` dicono quanto allungare un gambo di lunghezza normale: l'origine
  della coda è la fine del gambo non modificato.
- Le code SMuFL (3,2–3,5 spazi) sono più lunghe di quelle di Emmentaler. LilyPond accorcia molti
  gambi: con la sola sostituzione la coda arrivava sopra la testa fino a 0,93 spazi (Petaluma),
  contro 0,43 di Emmentaler.
- `X-extent` di `Flag` è spostato di mezzo gambo rispetto allo stencil stampato (`ly:flag::width`):
  comportamento di LilyPond, non toccato.

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | tenere i punti di Emmentaler | gambi staccati dalla testa (fino a 0,48 spazi nel corpus) |
| B | anchor, gambi come li calcola LilyPond | la coda deve scendere di quanto vale l'anchor e copre la testa |
| C | anchor e `Stem.length` dall'anchor, secondo la specifica | restano le code più lunghe di quelle sostituite |
| D | C, e gambo più lungo di quanto la coda sporge oltre quella di Emmentaler | alcuni gambi non sono quelli di LilyPond con Emmentaler |

## Decisione e motivazione

D. Il limite è quello che LilyPond accetta già: la coda non arriva mai più vicina alla testa di
quella che sostituisce. L'allungamento è calcolato per glifo, non è un offset globale.

Ripiego dichiarato quando l'anchor manca:

- testa: la posizione relativa che LilyPond dà al proprio glifo di uguale significato, applicata
  al bbox di quello SMuFL;
- coda: origine alla fine del gambo di lunghezza normale;
- taglio dell'acciaccatura (`graceNoteSlash…`): la posizione di LilyPond rispetto al gambo.

Il taglio, con gli anchor, è centrato sul punto medio dei due: vale per ogni registrazione del
glifo (in Petaluma quello per gambo in giù non ha l'origine dove la specifica la mette).

## Eccezioni (GATE-08)

Negli stili `mensural`, `neomensural`, `petrucci`, `blackpetrucci` e `semipetrucci` il gambo sta al
centro della testa, e `stem-attachment` resta quello di LilyPond. `stemUpSE` e `stemDownNW` sono i
lati di una testa: Bravura e Leland li mettono sul vertice del rombo, e applicati alla lettera
spostavano il gambo di mezza testa (GATE-08, D1). La scelta segue lo stile, non il glifo: lo stesso
rombo in stile `diamond` tiene il gambo di lato.

Non è seguito nemmeno un anchor che porta il gambo sul lato opposto a quello di LilyPond: Petaluma
dà specchiati quelli di `noteShapeTriangleLeftBlack`, e la coda di un gambo in su finiva sopra la
testa (0,61 spazi oltre Emmentaler). È un controllo sul solo segno della coordinata x, senza dati per font.

## Impatto su API, compatibilità, sicurezza e licenze

Nessun comando nuovo. `\smuflOn` e affini trasformano anche `NoteHead.stem-attachment` e
`Stem.length`, solo per grob il cui glifo è stato sostituito. Un valore numerico dato
dall'utente a queste proprietà prevale. Nessun dato nuovo letto: gli anchor erano già nel profilo.

## Test e criteri di revisione

`tools/anchor_check.py` e `tests/test_adapter.py`, tolleranza 0,001 spazi fissata prima
([06.01](../contract/06.01-anchor.md)). Da rivedere se la fase 09 offre il provider nativo.
