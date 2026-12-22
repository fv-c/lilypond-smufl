# ADR-0015 — Registrazione dei simboli nell'adapter

Stato: accettato (GATE-06, 2026-12-22). Proposto in 06.03.

## Contesto e vincoli

L'adapter sostituisce i glifi nello stencil (ADR-0010). La posizione sulla pagina la decide poi
LilyPond da origine e riquadro dello stencil. Niente offset arbitrari per font o per glifo.

## Evidenze (LilyPond 2.26.0)

- `scm/lily/define-grobs.scm`: `DynamicText` si centra con
  `ly:self-alignment-interface::aligned-on-x-parent`, sul riquadro.
- SMuFL 1.4: le dinamiche si allineano con `opticalCenter`; senza, metà avanzamento è un
  ripiego accettabile, il riquadro la scelta peggiore.
- `tools/registration_check.py`: chiavi, pause, tempi e ornamenti già registrati; dinamiche
  fino a 0,92 spazi dal punto ottico.

## Alternative per le dinamiche

| | Strategia | Contro |
|---|---|---|
| A | riquadro, come ora | contrario alla specifica |
| B | allargare il riquadro in modo simmetrico attorno al punto ottico | sagome e forcine non più sui contorni |
| C | correggere `X-offset` | un trasformatore in più |
| D | usare i glifi uniti (`dynamicMF`) con il loro `opticalCenter` | cambia il disegno delle parole; il mapping è per lettera |

## Decisione e motivazione

C. Lo stencil resta quello stampato. Si applica solo alla parola da sola, centrata e senza
`X-offset` dell'utente; una volta anche con contesti annidati. D resta possibile in seguito.

`MultiMeasureRestScript` e `CaesuraScript` si aggiungono ai grob sostituiti.

Le intavolature non si forzano: ridefinire `TabStaff` dall'esterno cambierebbe i suoi default.
Si documenta `\smuflStaffUse`. Le varianti ottiche non si scelgono in automatico: la soglia di
dimensione non è data dai metadata.

## Impatto su API, compatibilità, sicurezza e licenze

Nessun comando né dato nuovo. Con un font le dinamiche si spostano in orizzontale rispetto al
06.02. Con il font disattivato nulla cambia.

## Test e criteri di revisione

`tools/registration_check.py` e `tests/test_adapter.py`, tolleranza 0,001 spazi
([06.03](../contract/06.03-registrazione.md)). Da rivedere se si usano i glifi uniti o se la
fase 09 offre il provider nativo.
