# Roadmap e dipendenze

| Fase | Titolo | Milestone | Gate |
|---|---|---|---|
| 01 | Audit architetturale | M1 | Audit e ADR approvati tecnicamente; build/smoke baseline disponibili o blocker espliciti. Nessuna riscrittura prematura. |
| 02 | SMuFL Core | M1 | Core testabile offline, fixture reali con licenze e unit test verdi. |
| 03 | Glyph Mapping Engine | M1 | Mapping verificato del corpus essenziale; tutti gli elementi inventariati hanno stato esplicito, non necessariamente supportato. |
| 04 | Font Loader | M1 | M1: core indipendente con dati, mapping e font loader; prova su almeno Bravura e un secondo font legalmente disponibile, o blocker dichiarato. |
| 05 | LilyPond Adapter | M2 | Adapter utilizzabile senza fork; limiti geometrici ancora aperti documentati, non dichiarare pronta la produzione prima di M2. |
| 06 | Anchor & Metrics Engine | M2 | Anchor e metriche del corpus essenziale verificati; gap non risolvibili dall’adapter qualificati e tracciati per fase 10. |
| 07 | Engraving Defaults Engine | M2 | Defaults applicati dove tecnicamente supportati; precedenze e unità validate. |
| 08 | Advanced Notation Support | M2 | M2: adapter release candidate per il perimetro dichiarato, documentata e validata su corpus essenziale e specialistico; nessuna conformità globale implicita. |
| 09 | Native Font Abstraction | M3 | Provider nativo funzionante, build e regressioni essenziali verdi; integrazione avanzata demandata alla fase 10. |
| 10 | Native Engraving Integration | M3 | M3: supporto nativo opt-in verificato, patch separabili e compatibilità legacy dimostrata; full regression report richiesto. |
| 11 | Conformance & Regression Testing | M4 | Conformità dichiarata limitatamente alla matrice, CI e regressioni verdi per piattaforme promesse. |
| 12 | Distribution & Upstream | M4 | M4: release candidate riproducibile e mantenibile, pronta per revisione umana e proposta upstream, non dichiarata pubblicata. |

## Aggiornamento 01.03 (2026-12-14)

Le fasi e i gate sopra restano invariati. Le ADR 0001–0006
(`docs/implementation/adr/`) e il contratto
(`docs/implementation/contract/01.03-contratto.md`) precisano come raggiungerli.

| Fase | Precisazione | Fonte |
|---|---|---|
| 02 | core in Python ≥ 3.10, sola libreria standard, in `src/smufl_core`; SMuFL 1.4 fissato in `data/smufl/pins.json`; fixture solo con licenza registrata | ADR-0003, 0006 |
| 03 | mapping come sorgente unica in `data/mapping/`, ogni elemento con stato L0–L3 e semantica separata | ADR-0003, contratto §4 |
| 04 | profilo S-expression formato 1; verifica dei glifi contro la `cmap` del font senza nuove dipendenze (ADR da scrivere) | ADR-0003 |
| 05 | adapter Scheme guidato dal profilo (no conversione di font, no Esmuflily a runtime); modulo di compatibilità 2.26/2.27; prova di 2.24 | ADR-0004, 0006 |
| 06 | estensioni e ancore dai metadata (Pango dà l'avanzamento in X) | spike 01.03 |
| 07 | test obbligatorio della precedenza tra override utente e adapter | contratto §3 |
| 08 | Esmuflily/Ekmelily come oracoli di confronto sul corpus | ADR-0001 |
| 09–10 | provider `Font_metric` SMuFL opt-in, patch separabili; **prerequisito: build da sorgente funzionante** (oggi bloccata) e autorizzazione prima di qualsiasi contatto upstream | ADR-0005 |
| 11 | metriche M1–M10 del contratto come base della matrice di conformità | contratto §6 |

Rischio principale aggiunto: la build da sorgente bloccata (01.01) non ferma M1–M2
ma è bloccante per M3; va risolta prima della fase 09.

## GATE-01 (2026-12-14)

Revisione tecnica esterna: PASS condizionato della fase 01, condizioni soddisfatte
nel task straordinario GATE-01 (vedi `phase-log.md`). Gate invariati.

- ADR 0001–0006 accettate; **ADR-0003 con riserve** (validazione strutturale
  completa e limiti di risorse alla lettura delle S-expression, da chiudere entro
  la fase 04 prima di dichiarare stabile il formato v1); **ADR-0005 provvisoria**.
- **La build da sorgente di LilyPond è prerequisito bloccante della fase 09.**
  Non blocca la fase 02 né le fasi 02–08. Se alla fase 09 non è disponibile, la
  fase 09 va marcata BLOCKED.

## GATE-02 (2026-12-14)

**Fase 02 PASS** (vedi `phase-log.md`, voce GATE-02). Gate invariati.

- Core consolidato: letture limitate, manifest validati per intero, surrogati isolati
  rifiutati, scritture atomiche sicure, nessun IR illeggibile scritto. Formato
  `smufl-ir` 1.0, golden e digest invariati.
- CI `core` (Ubuntu e Windows × Python 3.10–3.14, macOS Intel × 3.10 e 3.14) e
  job `lilypond` (macOS Intel, binari obbligatori) verdi.
- Riserve del GATE-01 invariate: ADR-0003 con riserve (entro la fase 04),
  ADR-0005 provvisoria, **build da sorgente bloccante per la fase 09**.
- Prossimo: fase 03 (03.01), solo su richiesta esplicita.

## GATE-03 (2026-12-16)

**Fase 03 PASS** (vedi `phase-log.md`, voce GATE-03). Gate invariati.

- Inventario (690 elementi in 2.26.0, 694 in 2.27.6), mapping semantico, resolver e report
  di copertura. Ogni elemento ha uno stato esplicito; non tutti sono supportati.
- Corpus essenziale in `corpus/essential/`: 116 richieste osservate, 7 restano a Emmentaler
  per motivi dichiarati (numeri di pause multimisura e di volta).
- Da decidere nella fase 05: quali cifre usare per quei numeri, e come ricavare il contesto
  dentro LilyPond.
- Riserve del GATE-01 invariate: ADR-0003 con riserve (entro la fase 04), ADR-0005
  provvisoria, **build da sorgente bloccante per la fase 09**.
- Prossimo: fase 04 (04.01), solo su richiesta esplicita.

## GATE-04 (2026-12-21)

**Fase 04 PASS, milestone M1 raggiunta** (vedi `phase-log.md`, voce GATE-04). Gate invariati.

- Core indipendente (Python, sola libreria standard, nessuna rete) con dati SMuFL 1.4
  fissati, mapping e font loader: discovery, metriche, cache. Provato su Bravura, Leland e
  Petaluma (OFL), dalla ricerca del file alla copertura e alle metriche.
- ADR-0007, ADR-0008, ADR-0009 accettate. ADR-0003 accettata senza riserve: il profilo
  formato 1 è stabile, con uno schema-dato unico, un lettore Scheme ristretto e limiti di
  risorse provati con LilyPond 2.26.0 e 2.27.6
  ([gate-04-profilo](contract/gate-04-profilo.md)).
- Per la fase 05: costo di lettura del profilo di Bravura (circa 0,6 s), formato del file di
  mapping per l'adapter, distribuzione di schema e lettore; rischio degli omonimi con Pango
  (04.01).
- Riserve residue: ADR-0005 provvisoria, **build da sorgente bloccante per la fase 09**.
- Prossimo: fase 05 (05.01), solo su richiesta esplicita.

## Task 05.01 (2026-12-22)

Adapter esterno opt-in funzionante su 2.26.0 e 2.27.6 ([05.01](contract/05.01-adapter.md),
ADR-0010 proposta). Fase 05 aperta; gate invariati. Prossimo: 05.02, solo su richiesta esplicita.

## Task 05.02 (2026-12-22)

Più font, precedenze, ciclo di vita e ripiego ([05.02](contract/05.02-scoping.md), ADR-0011
proposta). Fase 05 aperta; gate invariati. Prossimo: 05.03, solo su richiesta esplicita.

## Task 05.03 (2026-12-22)

PDF, PostScript, PNG e SVG di cairo verificati; il backend `svg` è rifiutato in modo esplicito
([05.03](contract/05.03-output.md), ADR-0012 proposta). I tre task della fase 05 sono svolti; la
fase resta aperta fino al gate. Prossimo: gate di fase 05, solo su richiesta esplicita.

## GATE-05 (2026-12-22)

**Fase 05 PASS** (vedi `phase-log.md`, voce GATE-05). Gate invariati.

- Adapter opt-in usabile su LilyPond 2.26.0 e 2.27.6 non modificati, con Bravura, Leland e
  Petaluma; PDF, PostScript, PNG e SVG di cairo. Nomi pubblici fissati; ADR-0010, 0011 e 0012
  accettate.
- **Non pronto per la produzione** (M2 si chiude con la fase 08): attacco dei gambi, armature e
  anchor (fase 06), spessori (fase 07), elementi non sostituiti
  ([05.01](contract/05.01-adapter.md), [05.03](contract/05.03-output.md)).
- Margine ridotto sulla soglia M7: fino a +24,0 % contro 25 %.
- Riserve residue: ADR-0005 provvisoria, **build da sorgente bloccante per la fase 09**.
- Prossimo: fase 06 (06.01), solo su richiesta esplicita.

## Task 06.01 (2026-12-22)

Gambi e code agli anchor SMuFL ([06.01](contract/06.01-anchor.md), ADR-0013 proposta). Fase 06
aperta; gate invariati. Prossimo: 06.02, solo su richiesta esplicita.

## Task 06.02 (2026-12-22)

Collisioni e grob composti ([06.02](contract/06.02-collisioni.md), ADR-0014 proposta). Fase 06
aperta; gate invariati. Prossimo: 06.03, solo su richiesta esplicita.

## Task 06.03 (2026-12-22)

Registrazione e scala ([06.03](contract/06.03-registrazione.md), ADR-0015 proposta). I tre task
della fase 06 sono svolti; la fase resta aperta fino al gate. Prossimo: gate di fase 06, solo su
richiesta esplicita.

## GATE-06 (2026-12-22)

**Fase 06 PASS** (vedi `phase-log.md`, voce GATE-06). Gate invariati.

- Gambi e code agli anchor, grob composti con le distanze di Emmentaler, dinamiche
  sull'`opticalCenter`; verificati anche sul corpus essenziale. ADR-0013, 0014 e 0015 accettate.
- Gap per la fase 10: G1–G11 in [gate-06](contract/gate-06.md).
- Margine sulla soglia M7: +23,0 % e +23,2 % contro 25 %.
- Riserve residue: ADR-0005 provvisoria, **build da sorgente bloccante per la fase 09**.
- Prossimo: fase 07 (07.01), solo su richiesta esplicita.

## Task SVG.01 (2026-12-23)

Attività straordinaria fra le fasi 06 e 07: audit del SVG ([svg.01-audit](contract/svg.01-audit.md)).
Scelta: contorni come stencil `path` nel backend `svg`, da un file scritto dal core
([svg.01-architecture](contract/svg.01-architecture.md)). **ADR-0016 accettata** dall'utente il
2026-12-23. Fasi e gate invariati, adapter non modificato.

| Task | Stato | Documento |
|---|---|---|
| SVG.01 audit e architettura | **PASS, architettura approvata** | [svg.01-audit](contract/svg.01-audit.md) |
| SVG.02 implementazione | **PASS WITH WAIVER** (tempi), in `main` | [svg.02-implementazione](contract/svg.02-implementazione.md) |
| SVG.03 validazione | **PASS WITH WAIVER** (tre verifiche), in `main` | [svg.03-validazione](contract/svg.03-validazione.md) |
| GATE-SVG | **PASS**, in `main` | [gate-svg](contract/gate-svg.md) |

PASS WITH WAIVER: l'utente ha derogato ciò che manca, senza cambiare criteri né soglie. SVG.02: il tempo
non peggiore del prototipo ([deroga](contract/svg.02-implementazione.md#deroga-sui-tempi)). SVG.03: Firefox
su un secondo sistema, clic in Safari su Mac, `textedit://` con un editor
([deroga](contract/svg.03-validazione.md#deroga)). Si mantiene la strategia C; **D non si implementa**.

GATE-SVG (2026-12-24, vedi `phase-log.md`): cinque criteri PASS e nessuna regressione. Alla prima
esecuzione la documentazione d'uso era PARTIAL ([D1–D3](contract/gate-svg.md#difetti-del-criterio-5)); è
stata corretta su richiesta e [rigiudicata](contract/gate-svg.md#nuovo-giudizio-del-criterio-5). Nessuna
nuova deroga.

La fase 07 resta non avviata e non dipende da questa sequenza.

## Task 07.01 (2026-12-24)

Mappa di `engravingDefaults` in [07.01-engraving-defaults](contract/07.01-engraving-defaults.md): 30 voci, 18
`supported`, 12 `partial`, nessuna `unsupported`, con conversione e misure su 2.26.0 e 2.27.6. Nulla è
applicato all'output. Fasi e gate invariati; la fase 07 è aperta.

| Precisazione per il 07.02 | Fonte |
|---|---|
| le proprietà contate in linee di rigo seguono `staffLineThickness`: l'applicazione deve compensare | 07.01, vincolo 1 |
| dove `\magnifyStaff` o `\magnifyMusic` moltiplicano la proprietà, una procedura non è sempre ammessa | 07.01, vincolo 2 |
| `kern` e `gap` di `BarLine` sono uno solo per più voci: serve una regola di precedenza | 07.01, vincoli 3 e 5 |

## Task 07.02 (2026-12-25)

L'adapter applica `engravingDefaults` del font acceso: utente, poi font, poi LilyPond
([07.02-applicazione](contract/07.02-applicazione.md), [ADR-0017](adr/ADR-0017-precedenza-engraving.md),
proposto). Fasi e gate invariati; la fase 07 è aperta.

| Precisazione per il 07.03 | Fonte |
|---|---|
| gap nativo: `legerLineExtension` si applica solo se accorcia, perché LilyPond accorcia un taglio vicino a un'alterazione solo per la testa che la porta | 07.02, «Tagli addizionali» |
| margine M7 di circa 3 punti: +22,0 % e +21,8 % contro 25 % | 07.02, «Costo» |
| spaziatura, impaginazione e interferenze dei nuovi spessori non sono misurate | 07.02, «Limiti noti» |

## Task 07.03 (2026-12-26)

Le dimensioni di Bravura, Leland e Petaluma verificate su una partitura intera, con tolleranze fissate
prima: nessuna coppia di oggetti separata si tocca, la spaziatura sta entro i limiti, senza opt-in non cambia
nulla ([07.03-integrazione](contract/07.03-integrazione.md)). Fasi e gate invariati; il gate della fase 07
non è ancora valutato.

| Per il gate 07 e oltre | Fonte |
|---|---|
| sei gap con casi riproducibili; quelli di `legerLineExtension` e del passo di travature da quattro linee stanno nel C++ di LilyPond | 07.03, «Gap nativi» |
| corretto un difetto del 07.02: dentro `\magnifyMusic` gambi e legature ora seguono il font | 07.03, «`\magnifyMusic`» |
| sei tipi di coppia oltre il criterio di sovrapposizione, tutti già a contatto con le dimensioni di LilyPond | 07.03, «Sovrapposizioni» |
| larghezza dei sistemi fino a 0,99 % sul limite dell'1 % (Bravura, 2.27.6) | 07.03, «Spaziatura e impaginazione» |

## GATE-07 (2026-12-26)

**Fase 07 chiusa: GATE-07 PASS** sul branch `task/07-gate`, non ancora in `main` (vedi `phase-log.md`, voci
GATE-07; [gate-07](contract/gate-07.md)). Gate invariati.

- Precedenze e unità validate: test, sonde in più, misura sui pixel, corpus essenziale.
- Prima esecuzione PARTIAL: le distanze tra stanghette non arrivavano ai tipi con segno, con parentesi o
  annotati (D1), e lo spessore dei riquadri solo a rehearsal mark e `TextScript` (D2). Corretti su richiesta
  dell'utente, insieme alla doppia linea sotto il segno (D3), emersa al nuovo giudizio.
- ADR-0017 accettata. Margine sulla soglia M7 ridotto: fino a +24,0 % contro 25 %.
- Prossimo: integrazione in `main`, poi fase 08; solo su richiesta esplicita.

## Task 08.01 (2026-12-26)

Glifi per nome, codepoint, varianti e liste di font ([08.01](contract/08.01-glifi.md), ADR-0018 proposta):
`\smuflGlyph`, `\smuflAlternate`, `\smuflWithFont` e il file delle varianti (`smufl_core variants`), letto
solo quando serve. Nessun effetto su altezza e MIDI. Fase 08 aperta; gate invariati.

| Per 08.02, 08.03 e il gate | Fonte |
|---|---|
| un glifo stampato non ha semantica: microtoni e tecniche vanno legati a eventi o pitch | 08.01 |
| i simboli della partitura non si sostituiscono con varianti | 08.01, «Limiti» |
| Petaluma 1.065 dichiara 499 glifi propri e ne stampa 151 | 08.01, «File» |
| catalogo (08.03): i nomi propri e le varianti stanno nel file delle varianti, non nel profilo | ADR-0018 |

Prossimo: 08.02, solo su richiesta esplicita.

## Task 08.02 (2026-12-26)

Microtoni e tecniche estese ([08.02](contract/08.02-microtoni.md), ADR-0019 proposta): le tabelle di
LilyPond (arabo, persiano, makam, makam turco, frecce) stampano i glifi SMuFL anche nei segni contestuali,
`alterationGlyphs` accetta `smufl.NOME`, `\thumb` e le tecniche dichiarate con `smufl-technique` usano il
font, `\smuflScript` mette un segno qualsiasi. Altezze e MIDI invariati. Fase 08 aperta; gate invariati.

| Per 08.03 e il gate | Fonte |
|---|---|
| in armatura i `mirroredflat` del makam restano Emmentaler | 08.02, «Limiti» |
| i `mirroredflat` di makam e makam turco senza glifo SMuFL restano Emmentaler | 08.02, «Supporto per famiglia» |
| nessuna promessa sull'intonazione all'ascolto: verificato solo il pitch bend scritto | 08.02, «MIDI e intonazione» |

Prossimo: 08.03, solo su richiesta esplicita.

## Task 08.03 (2026-12-27)

Percussioni, segni di più glifi e catalogo ([08.03](contract/08.03-percussioni-compositi.md), ADR-0020
proposta): arpeggi, trilli, linee di stile trillo, pedale, percento, parentesi, punte delle staffe, longa,
massima e teste a forme usano il font; `\smuflLigature`; `smufl_core catalog`; matrice di supporto
verificata su `corpus/specialist/`. Altezze, tempi e MIDI invariati. Fase 08 aperta; gate invariati.

| Per il gate 08 | Fonte |
|---|---|
| graffa, basso figurato, diagrammi d'arpa e legature vaticane restano di LilyPond | 08.03, «Limiti» |
| geometria «observed» per teste, percussioni, parentesi, intavolatura e notazione antica: nessuna misura | [matrice](contract/08.03-matrice.md) |
| il corpus specialistico con i font veri non gira in CI (font non in cache) | 08.03, «Verifiche» |
| margine sulla soglia M7: fino a +23,4 % e +23,7 % contro 25 %, con un gradino di circa 2,5 punti a 2 MB di distanza | 08.03, «Costo» |

Prossimo: gate della fase 08, solo su richiesta esplicita.

## GATE-08 (2026-12-27, chiuso il 2026-12-28)

**Fase 08 chiusa: GATE-08 PASS WITH WAIVER** (tempi), milestone M2 raggiunta con la deroga, in `main` dal
2026-12-29 (vedi `phase-log.md`, voci GATE-08; [gate-08](contract/gate-08.md)). Gate invariati.

- Prima esecuzione PARTIAL: gambi mensurali sul lato della testa (D1), altri limiti di geometria non
  dichiarati (D2), due limiti superati nel 05.01 (D3). Corretti su richiesta dell'utente; di D2 restano
  dichiarate le code su teste di stile.
- Criteri della macro e task 08.01–08.03 soddisfatti.
- **Deroga sulla soglia M7** (≤ 25 %, invariata): su 2.27.6 la mediana di dieci giri è +25,25 %. Il margine
  per le aggiunte future è nullo ([deroga](contract/gate-08.md#deroga-sui-tempi)).
- ADR-0018, 0019 e 0020 accettate.
- M2: adapter release candidate per il perimetro dichiarato, senza conformità globale.
- Integrata in `main` con la CI verde ([run 52474907450](https://github.com/fv-c/lilypond-smufl/actions/runs/52474907450), 13 job su 13).
- Prossimo: la fase 09 non è avviata e il suo prerequisito (build da sorgente) resta aperto.

## Prerequisito della fase 09 (2026-12-29)

**La build di LilyPond da sorgente è disponibile** per 2.26.0 e 2.27.6 su macOS arm64
([09.00](contract/09.00-build-da-sorgente.md)). Supera la nota «bloccata» di 01.01 e dei gate precedenti.
In `main` dal 2026-12-29 con la CI verde
([run 52547986923](https://github.com/fv-c/lilypond-smufl/actions/runs/52547986923), 13 job su 13).
La fase 09 non è avviata; gate invariati.
