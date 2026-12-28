# ADR-0018 — Accesso diretto ai glifi e varianti

Stato: accettato (GATE-08, 2026-12-28; proposta nel task 08.01, 2026-12-26)

## Contesto e vincoli

- Il task 08.01 chiede glifi per nome SMuFL, codepoint validato, scelta esplicita del font, varianti e
  ripiego, senza effetti su altezza e MIDI.
- Il profilo (formato 1) porta i soli glifi standard: quelli propri di un font e le varianti non ci sono.
- Ogni partitura paga la lettura del profilo; il margine sulla soglia M7 è fra 1 e 2,6 punti (GATE-07).
- Il contratto 01.03 §2 vieta di usare di nascosto glifi opzionali o set di un font.

## Evidenze (revisioni, sorgenti, esperimenti)

- Glifi propri nei metadata dei tre font: 527 (Bravura), 49 (Leland), 499 (Petaluma); il file del font ne
  stampa 527, 46 e 151. Dire «non dichiarato» di uno dichiarato ma assente sarebbe falso.
- In Petaluma la metà delle voci dei metadata non ha un glifo: la prova di presenza per un glifo proprio è
  `cmap` più inchiostro nel file, non il riquadro dei metadata.
- Il file delle varianti di Bravura è di circa 0,5 MB, contorni compresi; il file dei contorni di Bravura
  (ADR-0016) è già di 1,65 MB, con il test che chiede di restare sotto 2 MiB.

## Alternative (incluso riuso e nessuna modifica)

| Alternativa | Perché no |
|---|---|
| glifi propri e varianti nel profilo (formato 1.1) | circa un quinto di righe in più in ogni partitura, per glifi che quasi nessuna chiede: il margine di M7 non le regge |
| contorni delle varianti nel file dei contorni | porterebbe quello di Bravura al limite del suo test e chiederebbe di riscriverlo a chi già lo ha |
| nessun elenco dei nomi standard nell'adapter | non si distingue un errore di battitura da un glifo che il font non ha |
| ripiego automatico su un altro font caricato | due font mescolati senza che la partitura lo dica |
| selezione per indice della variante | l'ordine è del font, non di SMuFL |
| Esmuflily o Ekmelily per i comandi (riuso) | sono un secondo lettore di metadata a runtime (ADR-0001, ADR-0004); restano oracoli di confronto |

## Decisione e motivazione

1. **Il profilo non cambia.** Glifi propri, nomi dichiarati e assenti, varianti e contorni stanno in
   `<font>.variants.scm`, accanto al profilo, scritto da `smufl_core variants` e legato allo stesso file
   del font e agli stessi metadata.
2. **Niente si legge finché non serve**: `glyphs.scm`, i nomi standard e il file delle varianti solo alla
   prima richiesta che il profilo non soddisfa.
3. **I nomi standard** sono un dato generato dal registro fissato, con l'attribuzione richiesta dalla FSA.
4. **Il font si sceglie in modo esplicito**: `\smuflWithFont` con un font o una lista ordinata; nessun
   altro font si aggiunge da solo.
5. **Varianti per nome** (base e variante); senza, il ripiego del font (05.02): il glifo base, niente o
   errore.
6. **La mappatura non cambia**: un glifo del file delle varianti si stampa solo se chiesto.

## Impatto su API, compatibilità, sicurezza e licenze

- API nuova: `\smuflAlternate`, `\smuflWithFont`; `\smuflGlyph` e le due funzioni Scheme accettano anche
  glifi del font e codepoint. Ciò che funzionava prima si comporta allo stesso modo.
- Comandi nuovi del core: `variants`, `glyphnames`. Nessuna dipendenza nuova.
- I due file si leggono con il lettore ristretto di GATE-04, con limiti propri; mai valutati. Un codepoint
  chiesto dall'utente non raggiunge Pango se non è un glifo noto del font.
- `glyphnames.smufl.scm` deriva da `glyphnames.json` (W3C FSA, attribuzione nell'intestazione). I file
  delle varianti derivano da un font e dai suoi metadata (OFL per i tre provati): li scrive l'utente, il
  repository non ne distribuisce.

## Test e criteri di revisione

`tests/test_glyphs.py`. Da rivedere con il catalogo del 08.03, se i nomi dovranno arrivare anche alla
documentazione generata, e con il provider nativo (fase 09), che non deve avere un secondo lettore.
