# ADR-0012 — Backend che non portano i glifi nel file

Stato: accettato (GATE-05, 2026-12-22). Proposto in 05.03. Esteso da
[ADR-0016](ADR-0016-svg.md), implementato in [SVG.02](../contract/svg.02-implementazione.md): con un
file di contorni valido il backend `svg` disegna i glifi; senza, vale quanto segue.

## Contesto

L'adapter mette i glifi nello stencil come testo di Pango. Ogni backend di LilyPond decide come
scriverlo: PDF, PostScript, PNG e SVG di cairo portano il glifo nel file; il backend `svg` scrive
un codepoint privato e il nome della famiglia.

## Evidenze (2.26.0 e 2.27.6)

- `--svg`: `<text font-family="Bravura">`, nessun contorno. Con il font rinominato, tofu.
- `-dbackend=cairo --svg`: solo contorni.
- `(ly:get-option 'backend)` vale `svg` solo nel primo caso.

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | solo documentare | chi usa `--svg` riceve un file rotto senza saperlo |
| B | avviso, ma testo | il file resta rotto dove il font manca |
| C | font rifiutato, con consenso esplicito per il testo | chi ha il font installato deve chiederlo |
| D | contorni scritti dall'adapter nel backend `svg` | il profilo non ha i contorni; secondo lettore di font in Scheme |

## Decisione

**C.** È il comportamento già scelto per un font inutilizzabile (avviso ed Emmentaler, o errore
con `fallback error`), più `\smuflSet svg-text keep`.

## Impatto e revisione

Chi compilava con `--svg` in 05.01–05.02 ora ottiene Emmentaler e un avviso. Rivedere se LilyPond
cambia il backend `svg` o se la fase 12 decide di distribuire font con il SVG.
