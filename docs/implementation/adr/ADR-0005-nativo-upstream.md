# ADR-0005 — Percorso nativo e strategia upstream

Stato: accettato come direzione **provvisoria** (GATE-01, 2026-12-14). Proposto in 01.03.
**Non verificabile** finché la build da sorgente è bloccata (01.01).

## Esito del GATE-01

- La revisione tecnica approva la *direzione* (provider `Font_metric` opt-in, profilo v1
  letto senza valutazione, patch separabili), non un progetto di dettaglio: nomi,
  punti di selezione e impatto sui backend restano da decidere in fase 09 con una
  ADR che sostituisce o completa questa.
- **La build da sorgente di LilyPond è prerequisito bloccante della fase 09**, non
  della fase 02 né delle fasi 02–08 (core e adapter non la richiedono). Se alla
  fase 09 la build non è disponibile, la fase 09 va marcata BLOCKED.

## Contesto e vincoli

M3 (fasi 09–10) prevede un supporto nativo opt-in in C++, nel rispetto di
linguaggi, dipendenze, stile e build di LilyPond; nessuna dipendenza nativa
nuova senza ADR; nessuna pubblicazione o MR senza autorizzazione esplicita.

## Evidenze

- Call graph 01.02 (`audit/callgraph.json`, 39 àncore verificate su entrambe le
  revisioni): selezione in `select_font` per nome `<famiglia>-<size>`, caricamento
  in `All_font_metrics::find_otf_font` (solo datadir), metriche da `LILC`
  (`bbox`, `attachment`, `ledger-shortening-range`) e `LILY.design_size`, lookup
  per nome PostScript (`FT_Get_Name_Index`), backend `named-glyph` che richiedono
  `Open_type_font`.
- Il motore non legge dal font spessori di travi, gambi, linee (proprietà dei
  grob) né ancore per le code.
- Precedenti upstream: MR !701 (codepoint SMuFL in Emmentaler) chiusa senza merge
  nel 2022; MR !451 integrata (attachment distinti su/giù). Discussioni su
  mailing list non esaminate.
- Build da sorgente: `configure` fallisce per make ≥ 4.2 e fontforge mancanti
  (01.01).

## Alternative

1. **Nessun nativo**: l'adapter resta l'unico percorso. Accettabile come esito
   se upstream rifiuta; non soddisfa M3.
2. **Codepoint SMuFL in Emmentaler** (approccio MR !701): non permette font
   SMuFL di terzi.
3. **Font SMuFL convertiti nella datadir**: vedi ADR-0004 A; non è supporto
   nativo a SMuFL.
4. **Provider di font SMuFL nel motore** (scelta proposta): una sottoclasse di
   `Font_metric` (nome provvisorio `Smufl_font`) che apre un OTF con FreeType
   (già dipendenza), legge il profilo v1 con il lettore di Guile (`scm_read`,
   nessuna valutazione), traduce nome LilyPond → codepoint → indice glifo
   (`FT_Get_Char_Index`), restituisce bbox e attachment dal profilo, design size
   derivata da em = 4 staff space; selezione opt-in tramite una proprietà nuova
   (nome da decidere con upstream), default invariato.

## Decisione

Proporre **4** come direzione, senza implementarla prima della fase 09 e solo
dopo che:

1. la build da sorgente e le regressioni di LilyPond girano in locale (blocker
   attuale, da risolvere in fase 09 o prima con ambiente dedicato);
2. il contratto dati v1 è stabile (fase 04);
3. una discussione su lilypond-devel o un'issue GitLab è stata **preparata** e
   l'utente ha autorizzato esplicitamente la pubblicazione.

Le modifiche si mantengono come serie di patch separabili (ADR-0002):
(a) provider e lookup, (b) metriche e ancore, (c) selezione opt-in, (d) test.
Linguaggi: C++ e Scheme di LilyPond; generazione eventuale in Python, già
dipendenza di build. Nessuna nuova libreria.

## Impatto

- Il formato profilo diventa parte dell'interfaccia proposta upstream: un cambio
  di formato richiederà coordinamento.
- I backend `named-glyph` e `output-svg.scm` richiedono `Open_type_font`
  (01.02): il provider dovrà esserne compatibile o i backend adattati —
  impatto da misurare in fase 09.
- Sicurezza: il provider non deve introdurre `scm_eval_string` su dati del font.

## Test e criteri di revisione

Gate fase 09/10: build e regressioni verdi, output Emmentaler invariato,
confronto con l'adapter sul corpus essenziale. Rivedere la decisione dopo il
riscontro upstream; se negativo, ripiegare su 1 senza rimuovere i gate di M3
(che verrà marcata BLOCKED con motivazione).
