# ADR-0010 — L'adapter sostituisce i glifi negli stencil già calcolati

Stato: proposto (05.01, 2026-12-22); da confermare al gate della fase 05. Precisa
[ADR-0004](ADR-0004-strategia-adapter.md), che resta valida: adapter Scheme, nessuna
conversione di font. Ne sostituisce il punto 4 della decisione.

## Contesto

ADR-0004 prevedeva di ricavare il nome del glifo da `style`, `duration-log` e `glyph-name`,
con una funzione per versione di LilyPond, e lasciava aperti i grob che compongono più glifi
in C++ (armature, tempi, punti, code con taglio, pause con taglio addizionale).

## Evidenze

- Lo stencil di ogni grob musicale contiene i nomi dei glifi di Emmentaler: `named-glyph`
  per i simboli, `glyph-string` con i nomi per cifre e lettere. Le espressioni di 13 tipi di
  grob sono uguali in 2.26.0 e 2.27.6; cambiano solo gli indici interni dei glifi.
- In 2.26.0 `NoteHead.glyph-name` è vuoto per lo stile predefinito, ma nello stencil il nome
  c'è: la differenza tra versioni sparisce.
- Sul corpus essenziale i glifi stampati, grob per grob, sono quelli del resolver del core.

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | Un callback per grob che ricalcola il nome e ridisegna (spike 01.03) | ripete la logica C++ di LilyPond, per versione; i grob composti vanno riscritti |
| B | Riscrivere lo stencil calcolato da LilyPond | dipende dalla forma delle espressioni di stencil; calcola anche il disegno di Emmentaler |

## Decisione

**B.** `grob-transformer`, API pubblica, passa lo stencil di LilyPond o dell'utente; l'adapter
ne ricostruisce uno con i glifi del font scelto e le estensioni del profilo. Ciò che non
riconosce resta com'è. `Rest` ha in più `X-extent` e `Y-extent`, che LilyPond misura senza
passare dallo stencil.

Conseguenze scelte:

- Il file del font è un argomento obbligatorio: per ogni disegno si controlla che Pango l'abbia
  preso da lì. Un omonimo installato non passa in silenzio.
- Il mapping letto dall'adapter è generato dalla tabella del core, con uno schema nello stesso
  linguaggio di quello dei profili; un solo lettore per entrambi.
- Il codice Scheme si compila in memoria al primo `\smuflLoad`. Senza, l'overhead superava la
  soglia M7 del contratto. Nessun file scritto.

## Impatto e revisione

Il modulo di compatibilità per versione non serve oggi. Rivedere se una versione cambia
`named-glyph`, `glyph-string` o `grob-transformer`: `tools/adapter_check.py check` lo rileva.
