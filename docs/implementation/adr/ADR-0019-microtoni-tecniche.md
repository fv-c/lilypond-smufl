# ADR-0019 — Microtoni e tecniche estese

Stato: accettato (GATE-08, 2026-12-28; proposta nel task 08.02, 2026-12-26)

## Contesto e vincoli

- Il task 08.02 chiede alterazioni microtonali e tecniche estese tramite le API di LilyPond o adattatori
  espliciti, con altezza e intonazione, scelta del glifo e resa tenute separate.
- Il contratto 01.03 §2 vieta di sostituire un segno con uno di significato non stabilito.
- LilyPond stampa alterazioni e armature in C++, con i soli glifi di Emmentaler: un nome che Emmentaler
  non ha dà un avviso e nessun segno.
- La mappatura (03.02) sostituisce i segni contestuali solo se sa quale tabella li ha scelti; fino al
  05.01 sapeva solo la standard e quella di `makam`.
- Il margine sulla soglia M7 è di pochi punti: il codice nuovo non deve pesare su chi non lo usa.

## Evidenze (revisioni, sorgenti, esperimenti)

- `lily/accidental.cc` e `lily/key-signature-interface.cc` (2.26.0) leggono
  `alteration-glyph-name-alist`, con cui `alterationGlyphs` fa la tabella.
- Con l'adapter del 05.01 le partiture in `arabic.ly`, `persian.ly`, `makam.ly` e `turkish-makam.ly`
  restavano in Emmentaler nei segni contestuali, con un avviso.
- LilyPond accorcia i tagli addizionali in base al nome del glifo dell'alterazione: un nome che non
  conosce cambia la resa dei tagli, non solo il segno.
- Un'armatura non ha la proprietà `alteration`: le frecce in armatura restavano in Emmentaler.
- LilyPond scrive i microtoni nel MIDI come pitch bend, qualunque sia il segno.

## Alternative (incluso riuso e nessuna modifica)

| Alternativa | Perché no |
|---|---|
| nessuna modifica | le tabelle di LilyPond restano senza segni SMuFL e non si può chiedere un segno che LilyPond non ha |
| un comando o una proprietà propri per la tabella | un secondo `alterationGlyphs`, con precedenze e ambito da definire |
| riscrivere sempre alterazioni e armature in Scheme | perde la parità con LilyPond anche dove non serve |
| riuso di Ekmelily | tabelle valutate come codice, lettore JSON senza limiti (audit 01.02); porta nomi di altezze e intonazioni propri |
| dedurre la tecnica dallo strumento o dal nome del rigo | indovinare: LilyPond non dice che cosa significa `\stopped` |

## Decisione e motivazione

1. **L'altezza non si tocca**: l'adapter legge l'alterazione e il nome del segno, non cambia eventi né
   MIDI.
2. **La tabella è quella di LilyPond** (`alterationGlyphs`), con valori `"smufl.NOME"` per i glifi che
   LilyPond non ha.
3. **Solo quei rigi si compongono in Scheme**, rifacendo ciò che fa il C++; ogni altro segno resta sul
   percorso del 05.01. Un glifo di LilyPond per il segno della stessa alterazione tiene il posto:
   da lui vengono distanze e tagli addizionali.
4. **Le tabelle di LilyPond si riconoscono solo intere** (copia delle quattro tabelle); una tabella con
   frecce e segni standard è `quarter-tone-arrows`; altro non si indovina. In armatura l'alterazione di
   un segno è quella della tabella, se è una sola.
5. **La tecnica si dichiara** con la proprietà `smufl-technique`; senza, resta Emmentaler con un avviso.
6. **`\smuflScript`** mette un segno del font come articolazione, senza semantica.
7. **`alterations.scm` si legge solo se serve.**
8. **Se il font non ha il segno**, il ripiego del font (05.02): il segno standard di LilyPond per la
   stessa alterazione, niente o errore, sempre con un messaggio.

## Impatto su API, compatibilità, sicurezza e licenze

- API nuova: valori `"smufl.NOME"` in `alterationGlyphs`, proprietà `smufl-technique`, `\smuflScript`.
  Senza `\smuflOn` l'output di LilyPond non cambia.
- Nessuna dipendenza nuova, nessun file dati nuovo, niente letto o valutato dall'esterno.
- Le quattro tabelle in `alterations.scm` sono copiate da LilyPond (GPL-3.0-or-later). Nessun codice di
  Ekmelily.
- Le voci `smufl.NOME` di una partitura sono proprie di questo adapter: senza, non stampano nulla.

## Test e criteri di revisione

`tests/test_microtones.py`. Da rivedere se LilyPond cambia la composizione di alterazioni e armature, o
se il nativo (fase 09) darà a LilyPond i glifi per nome.
