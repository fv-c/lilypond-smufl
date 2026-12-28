# ADR-0020 — Segni di più glifi, catalogo e matrice di supporto

Stato: accettato (GATE-08, 2026-12-28; proposta nel task 08.03, 2026-12-27)

## Contesto e vincoli

- Il task 08.03 chiede teste speciali, percussioni, linee di più segmenti e composizioni «dove esiste
  semantica e strategia verificata», un catalogo per font e una matrice che separi accesso diretto, mapping,
  geometria e semantica.
- LilyPond compone arpeggi, trilli, linee, pedali e segni di percento da più glifi o disegni, in C++: il
  nome del glifo non basta per sostituirli.
- SMuFL non ha il gambo di longa e massima: ha le teste.
- Il contratto 01.03 vieta di dare a un segno un significato non stabilito e di confondere presenza, metrica,
  semantica e incisione.
- Il margine sulla soglia M7 è di pochi punti: il codice nuovo non deve pesare su chi non lo usa.

## Evidenze (revisioni, sorgenti, esperimenti)

- `lily/arpeggio.cc`, `lily/line-interface.cc` (`make_trill_line`), `lily/percent-repeat-item.cc`,
  `scm/output-lib.scm` (`parentheses-interface`) di 2.26.0: la composizione si legge dallo stencil che
  LilyPond produce (glifi per nome, traslati, ruotati).
- La scatola di un glifo di Emmentaler non contiene tutto il suo inchiostro: i gambi di longa e massima ne
  escono. Le lunghezze vengono dalle skyline.
- L'engraver delle legature vaticane scrive lo stencil delle teste dopo ogni override: lì l'adapter non
  arriva.
- Un `ly:make-stencil` con l'espressione nuova e il riquadro di LilyPond lascia il layout com'era (linee).
- Il benchmark di M7 sale a gradini con le raccolte del garbage collector: 1,4 MB allocati in più dagli
  override nuovi ne aggiungevano 4 (circa 40 ms, oltre la soglia). Il validatore del profilo ora ne alloca 2
  in meno (08.03, «Costo»).

## Alternative (incluso riuso e nessuna modifica)

| Alternativa | Perché no |
|---|---|
| nessuna modifica | arpeggi, trilli, pedali e percento restano Emmentaler accanto al font scelto |
| riscrivere in Scheme le funzioni di stampa di LilyPond | duplica il C++ (spaziature, spezzature, angoli) e perde la parità a ogni versione |
| scalare un solo glifo alla lunghezza richiesta | deforma il disegno del font |
| scegliere i glifi opzionali o le legature del font in automatico | non hanno semantica in LilyPond; nomi e insiemi cambiano da font a font |
| dedurre la tecnica da `DrumStaff` | indovinare: già escluso da ADR-0019 |
| matrice scritta a mano senza controllo | non riproducibile: diventa presto falsa |

## Decisione e motivazione

1. **Si parte dallo stencil di LilyPond**: se è fatto dei glifi attesi, si rifà con i segmenti del font
   sugli stessi punti; altrimenti resta. Così restano le scelte dell'utente e le spezzature di LilyPond.
2. **Un segno non è mai di due font**: manca un glifo, resta tutto di LilyPond.
3. **Longa e massima**: la tabella di mappatura (formato 1.1) dice testa, lato e verso del gambo; il gambo è
   quello di `stemThickness`, lungo come l'inchiostro di LilyPond.
4. **Parentesi**: si sostituiscono gli stencil che LilyPond usa per calcolare le distanze, non il risultato.
5. **Legature**: un comando per nome, con i componenti, mai dalla partitura da sola; nel file delle varianti
   (formato 1.1), letto solo su richiesta.
6. **Il catalogo** si scrive dai metadata e dalla `cmap`, deterministico; «stampabile» e «mappato» non
   dicono altro.
7. **La matrice si dichiara a mano e si verifica**: il corpus specialistico fallisce se LilyPond non fa
   quello che la matrice dice, limiti compresi.
8. **`composite.scm` si legge solo se serve.**

## Impatto su API, compatibilità, sicurezza e licenze

- API nuova: `\smuflLigature`, comando `smufl_core catalog`. Senza `\smuflOn` l'output di LilyPond non
  cambia.
- Formati 1.1 di mappatura e varianti: i file 1.0 delle varianti restano validi (senza legature).
- Nessuna dipendenza nuova, niente letto o valutato dall'esterno oltre ai file già previsti. I cataloghi
  contengono nomi e codepoint dai metadata dei font (OFL-1.1), nessun contorno.

## Test e criteri di revisione

`tests/test_specialist.py`, `tools/specialist_check.py`. Da rivedere se LilyPond cambia la composizione di
questi segni (il corpus lo segnala), o se il nativo (fase 09) permette di darle i glifi per nome.
