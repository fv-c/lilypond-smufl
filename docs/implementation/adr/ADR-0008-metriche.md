# ADR-0008 — Metriche dei glifi e sistema di coordinate

Stato: proposto (task 04.02, 2026-12-17). Da confermare al gate della fase 04.

## Contesto e vincoli

Il font loader deve dare avanzamento e inchiostro di ogni glifo nelle unità del core, e
l'adapter deve stampare il glifo alla misura giusta. Il task chiede una libreria verificata;
ADR-0006 ammette solo la libreria standard, e il Python dei pacchetti LilyPond non ne ha altre.

## Evidenze

- I metadata non bastano: Leland non dichiara avanzamenti, e in Bravura 1.482 la bbox di
  `caesuraSingleStroke` supera il disegno di 0,996 sp in altezza **[O]**.
- I font reali installati hanno da 400 a 8000 unità per em **[O]**.
- FreeType sposta un glifo TrueType finché il margine sinistro è quello dichiarato in `hmtx`;
  fontTools non lo fa per 61 glifi composti di vecchi font di sistema **[O]**.
- LilyPond usa due misure diverse di un testo: in orizzontale l'avanzamento, in verticale il
  riquadro dei punti di controllo, non quello delle curve **[O]**.

## Alternative

| | Alternativa | Perché no |
|---|---|---|
| A | fontTools | dipendenza nuova, assente nel Python di LilyPond |
| B | FreeType via `ctypes` | libreria nativa da trovare su ogni piattaforma; i pacchetti LilyPond non la espongono |
| C | solo i metadata | mancano avanzamenti e contengono errori |
| D | chiedere le misure a LilyPond | serve un processo per ogni font; avanzamenti arrotondati a 1/1200 di pollice |
| **E** | **lettore proprio, confrontato con fontTools, FreeType e LilyPond** | — |

## Decisione

**E**. "Libreria verificata" è letto come: verificata contro librerie indipendenti, senza
dipenderne.

1. Le misure vengono dal file del font, per codepoint o indice di glifo, mai per nome. I
   metadata si confrontano, non sostituiscono le misure e non ne sono sostituiti.
2. Avanzamento (`hmtx`) e inchiostro (estremi esatti delle curve) sono campi distinti.
   L'inchiostro assente è `None`, non un riquadro nullo.
3. Coordinate: origine del glifo sulla linea di base, x a destra, **y in alto**. Unità del
   core: lo staff space, 1/4 di em. Le conversioni sono solo cambi di scala.
4. Le misure ottiche (`designSize`, `sizeRange`, `opticalCenter`) sono dichiarazioni del
   disegnatore: riportate, mai usate per scalare.
5. Un font CFF la cui `FontMatrix` contraddice `unitsPerEm` è rifiutato.
6. Con LilyPond un font SMuFL si stampa a `font-size` 6·log₂(4/2,2) ≈ 5,175, a ogni misura di
   rigo.

## Impatto

- L'interprete Type 2 di `tools/cff_outline.py` (03.02) passa nel core; lo strumento resta
  come involucro, quindi ne esiste uno solo.
- Nessuna dipendenza, rete o scrittura.

## Test e criteri di revisione

`tests/test_font_metrics.py`, `tools/font_metrics.py`. Rivedere se un font SMuFL reale usa
`seac`, operatori aritmetici Type 2 o contorni variabili, o se una versione di LilyPond cambia
la scala: in quel caso `tools/font_metrics.py lilypond` esce con 1.
