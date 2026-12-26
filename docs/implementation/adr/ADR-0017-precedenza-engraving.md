# ADR-0017 — Precedenza e applicazione di `engravingDefaults`

Stato: accettato (GATE-07, 2026-12-26; proposta nel task 07.02, punto 2 esteso nel 07.03)

## Contesto e vincoli

- Il font raccomanda 29 dimensioni (07.01). L'utente deve poterle sovrascrivere come sovrascrive i
  default di LilyPond, prima o dopo l'accensione del font.
- L'adapter gira su LilyPond 2.26.0 e 2.27.6 non modificati, ed è acceso con comandi di contesto.
- `\magnifyStaff` e `\magnifyMusic` moltiplicano alcune delle proprietà interessate, e in 2.26.0
  falliscono se nel contesto trovano una procedura (07.01, vincolo 2).
- Molte unità dipendono dal rigo del grob (spessore delle linee, spazio), ignoti prima.

## Evidenze (revisioni, sorgenti, esperimenti)

Esperimenti su entrambe le versioni:

- finché nessuno le tocca, le definizioni di un grob nei contesti sono **gli stessi oggetti**
  (`eq?`) di `all-grob-descriptions`; un `\override`, anche con lo stesso numero, ne crea uno nuovo;
  nessuno dei default interessati è un intero esatto, per cui `eq?` non può confondere due valori;
- `\tweak` scrive nei dati mutabili del grob (`ly:grob-property-data`), distinti da
  `ly:grob-basic-properties`;
- `\magnifyStaff` scrive nel contesto `d × fattore` (`d × max(1, fattore)` per lo spessore del rigo);
  `\magnifyMusic` scrive valori propri per lunghezze e travature, e `d × max(1, fattore)` per ciò che
  non lascia rimpicciolire (`Stem.thickness`, `line-thickness` e `thickness` delle legature), dove `d`
  è ciò che trova. Lasciato a LilyPond, quel numero veniva contato nelle linee di rigo del font: dentro
  il passo i gambi risultavano più spessi che fuori (07.03);
- `before-line-breaking` non è definita in nessuno dei grob interessati ed è letta per ogni grob dopo
  l'interpretazione della musica e prima del layout.

## Alternative (incluso riuso e nessuna modifica)

| Alternativa | Perché no |
|---|---|
| `\override` con numeri nel contesto all'accensione | vince su un override dell'utente scritto prima; i numeri non possono dipendere dal rigo del grob |
| `grob-transformer` o procedura su ogni proprietà | in 2.26.0 fa fallire i comandi `magnify` (07.01); la precedenza dipende dall'ordine degli override |
| applicazione solo con un comando esplicito per voce | il font non sarebbe mai «default»; il task chiede che un font valido prevalga su LilyPond |
| nessuna modifica | non soddisfa il 07.02 |
| `legerLineExtension` del font anche quando allunga | con Bravura e Petaluma circa un terzo degli accordi con alterazione su una sola nota tocca il taglio (07.02, «Tagli addizionali») |
| prestare l'alterazione alle altre teste mentre si disegnano i tagli | risolve le seconde, non gli intervalli più larghi; cambia oggetti che altri leggono |

## Decisione e motivazione

1. **Un solo aggancio per grob**, `before-line-breaking`, che scrive con `ly:grob-set-property!`: mai
   nel contesto, quindi i comandi `magnify` non incontrano nulla di nuovo.
2. **Precedenza per identità**: il font sostituisce solo la definizione distribuita da LilyPond; il
   fattore di `\magnifyStaff` è riconosciuto e conservato. Lo stesso per `\magnifyMusic` sulle
   proprietà che non riduce (scelta dell'utente, 2026-12-26): vale il font se la definizione è
   `d × max(1, m)`, dove `m` è la misura delle teste dell'oggetto rispetto al rigo, diversa da 1 (tolto il
   corpo che la definizione dà alle notine). Il
   solo caso ambiguo è chi scrive proprio quel numero su teste di misura diversa dal rigo. Scartati:
   riconoscere il numero ovunque (toglierebbe all'utente la scelta di 1,3 sulle note normali) e
   ridefinire `\magnifyMusic`.
3. **Intervalli nei dati**, non nel codice; fuori intervallo il valore si ignora con un avviso.
4. **Dati generati** dalla tabella del 07.01 (`python3 -m smufl_core engraving`), con schema: una sola
   fonte per core, adapter e, in futuro, supporto nativo.
5. **Attivo con il font**: `\smuflSet engraving-defaults lilypond` torna ai soli glifi.
6. `textFontFamily` non si applica.
7. **I tagli addizionali non superano quelli di LilyPond** (scelta dell'utente, 2026-12-25, su
   raccomandazione): il font può accorciarli, non allungarli.
8. **Stanghette.** Il tipo si riconosce dal nome senza ciò che segue `-`, che LilyPond non disegna.
   `segno-kern` non dipende dal tipo (GATE-07).

## Impatto su API, compatibilità, sicurezza e licenze

- API: una sola aggiunta, il valore `engraving-defaults` di `\smuflSet`.
- **Comportamento:** chi usa già l'adapter vede spessori diversi a parità di sorgente. Emmentaler e
  l'adapter incluso ma spento non cambiano (baseline). I punti di ritornello cambiano posizione anche
  con l'opzione `lilypond` (07.02, «Che cosa cambia oltre agli spessori»).
- Sicurezza: i valori vengono dal profilo, già validato; qui sono solo numeri filtrati per intervallo.
  I dati generati si leggono con `smufl-profile:load`, senza `eval`.
- Licenze: nessun dato nuovo di terzi.
- Tempo: margine M7 tra 1 e 2,6 punti ([GATE-07](../contract/gate-07.md#tempo)).

## Test e criteri di revisione

`tests/test_engraving.py` (`AdapterDataTest`, `AppliedTest`) e `tools/engraving_check.py applied`.
Da rivedere se: una versione di LilyPond copia le definizioni nei contesti (cadrebbe la regola per
identità: `AppliedTest` fallirebbe); il supporto nativo (fase 10) permette default di layout veri; il
07.03 trova interferenze che rendono un valore del font inapplicabile; una versione aggiunge oggetti di
testo o proprietà delle stanghette (due test lo segnalano).
