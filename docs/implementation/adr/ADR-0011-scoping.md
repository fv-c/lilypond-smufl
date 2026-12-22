# ADR-0011 — Il font è una proprietà dell'oggetto grafico

Stato: proposto (05.02, 2026-12-22); da confermare al gate della fase 05. Completa
[ADR-0010](ADR-0010-sostituzione-stencil.md).

## Contesto

In 05.01 ogni `\smuflOn` fissava il font dentro il transformer dello stencil. Con due font in
contesti annidati i transformer si compongono: quello esterno e interno si applicano in
sequenza, e il primo a passare sostituisce tutti i glifi di Emmentaler, qualunque sia il
contesto più vicino all'oggetto.

## Evidenze (2.26.0)

- Un secondo override dello stesso transformer nello stesso contesto sostituisce il primo.
- Le variabili di `\paper` si leggono con `ly:output-def-lookup` dal layout di un oggetto.
- `\book` non accetta `\layout`.

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | font nel transformer (05.01) | precedenza sbagliata tra contesti; nessun cambio per singolo oggetto |
| B | proprietà di contesto | gli oggetti non leggono il contesto quando lo stencil si calcola |
| C | proprietà di grob `smufl-font`, letta dal transformer | dichiara una proprietà nuova con `set-object-property!` |

## Decisione

**C.** I comandi impostano la proprietà e i transformer; i transformer leggono la proprietà al
momento del disegno, quindi applicarli due volte non cambia il risultato. Senza proprietà si
legge la variabile `smufl-font` del layout e di `\paper`, per dare una scelta per libro.

Conseguenze scelte:

- `\smuflOff` annulla la proprietà e lascia i transformer, che senza font restituiscono lo
  stencil di LilyPond.
- L'opzione di ripiego si fissa nel font al caricamento, così non dipende dall'ordine tra
  analisi e incisione. `\smuflSet` va quindi prima del caricamento, non prima di `\smuflOn`
  come diceva il contratto 01.03.
- `\smuflLayout` del contratto 01.03 non si introduce: `\context { \Score \smuflOn }` basta.

## Impatto e revisione

Comandi di 05.01 invariati. `set-object-property!` è l'unico stato che resta tra documenti: non
ha effetti sull'output. Rivedere se LilyPond offre proprietà definite dall'utente con un'API
propria, o se la fase 07 richiede `engravingDefaults` per rigo.
