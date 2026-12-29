# GATE-08 — Gate di fase

Stato: eseguito il 2026-12-27 sul branch `task/08-gate`, da `main` `ed4f92c` (uguale a `origin/main`;
[run 52154737063](https://github.com/fv-c/lilypond-smufl/actions/runs/52154737063) verde, 13 job su 13);
rigiudicato il 2026-12-28 dopo le correzioni e chiuso lo stesso giorno con una deroga. Criterio:
[macro 08](../macro/08.md). Richiesto dall'utente. Integrato in `main` il 2026-12-29, dopo il gate, con la
CI verde ([run 52474907450](https://github.com/fv-c/lilypond-smufl/actions/runs/52474907450), 13 job su 13; [registro](../phase-log.md)).

**Esito: PASS WITH WAIVER** (tempi). I difetti della prima esecuzione sono corretti o dichiarati, e i criteri
della macro e dei tre task sono soddisfatti. La soglia M7 del [contratto](01.03-contratto.md#metriche)
(overhead mediano ≤ 25 %) **non è soddisfatta** su 2.27.6 (mediana di dieci giri +25,25 %) e l'utente l'ha
derogata per questo giudizio ([sotto](#deroga-sui-tempi)). Criterio e soglia restano scritti. ADR-0018, 0019 e
0020 accettate.

Alla prima esecuzione l'esito era **PARTIAL**: i comandi del progetto passavano tutti, ma la geometria che
nessuno aveva misurato aveva difetti non dichiarati, uno dei quali visibile come errore di notazione, e la
documentazione d'uso si contraddiceva. Il gate li ha registrati senza toccare codice, dati, test o
strumenti. L'utente ha poi chiesto di correggerli e di rigiudicare ([nuovo giudizio](#nuovo-giudizio)); nel
farlo è emerso che [D2](#d2--altri-limiti-di-geometria-non-dichiarati) era più grave di quanto misurato. Il
nuovo giudizio era PARTIAL per i soli tempi; la deroga è venuta dopo.

## Esito per criterio

| Criterio | Prima esecuzione | Nuovo giudizio |
|---|---|---|
| Gate: adapter release candidate per il perimetro dichiarato | PARTIAL: D1 | **PASS** |
| Gate: documentata | PARTIAL: D3, limiti non scritti | **PASS** |
| Gate: validata sul corpus essenziale | PASS | **PASS** |
| Gate: validata sul corpus specialistico | PARTIAL: D1, D2 | **PASS**: il lato dei gambi è ora misurato, il resto è dichiarato |
| Gate: nessuna conformità globale implicita | PASS | **PASS**: matrice e contratti la escludono |
| 08.01: esempi compilabili, diagnostica per nome ignoto, alternates e ripiego, nessun effetto su pitch e MIDI | PASS | **PASS** |
| 08.02: test semantici e grafici, nessuna promessa di intonazione non verificata, tabella per famiglia | PASS | **PASS** |
| 08.03: catalogo deterministico, corpus compilabile, regressioni core verdi | PASS | **PASS** |
| 08.03: limitazioni pubbliche e riproducibili | PARTIAL: D1, D2 | **PASS** |
| Contratto, soglia M7: overhead mediano ≤ 25 % | accettata: massimo +23,7 % | **non soddisfatta** su 2.27.6, [derogata](#deroga-sui-tempi) |

## Difetti

Sono della prima esecuzione, su `ed4f92c`, e sono descritti com'erano allora.

### D1 — Gambi mensurali sul lato della testa

Negli stili `mensural`, `neomensural`, `petrucci` e `semipetrucci` LilyPond mette il gambo al centro del
rombo. Con l'adapter acceso il gambo va sul vertice laterale: a destra se sale, a sinistra se scende.

| Font | Figure | Posizione del gambo (0 bordo sinistro, 1 destro) | Con Emmentaler |
|---|---|---|---|
| Bravura 1.482 | minime | 1,00 su, 0,00 giù (`mensural`: 1,02 e −0,02) | 0,50 |
| Leland 0.80 | minime e figure più brevi | 1,02 su, 0,00 giù (`mensural`: 1,04 e −0,02) | 0,50 |
| Petaluma 1.065 | — | invariata: il font non dà gli anchor | 0,50 |

- Uguale su 2.26.0 e 2.27.6 (misurato con `\override NoteHead.style`); si vede anche con `MensuralStaff` e
  `PetrucciStaff` (2.26.0).
- Causa: `smufl::stem-attachment` (`adapter/ly/smufl/adapter.scm:400`) applica `stemUpSE`/`stemDownNW` a
  ogni testa sostituita. Per queste teste gli anchor di Bravura e Leland stanno sul vertice.
- È un errore e non una scelta del font: il glifo composto `mensuralWhiteMinima` di Bravura ha il gambo al
  centro.
- C'è dal 06.01 (verificato anche con l'adapter di `5b54fe1`): non è una regressione della fase 08.
- È nel perimetro dichiarato (righe «Note head styles» e «Mensural and Petrucci notation» della
  [matrice](08.03-matrice.md), geometria `observed`) e si vede in `corpus/specialist/noteheads.ly` e
  `ancient.ly`. `anchor_check.py` non ha teste mensurali, e `specialist_check.py` controlla quali glifi sono
  stampati, non dove.

**Proposta:** in questi stili lasciare l'attacco di LilyPond; un test con un font sintetico con anchor sul
vertice; una misura della posizione dei gambi per le famiglie `observed`.

### D2 — Altri limiti di geometria non dichiarati

| Cosa | Misura | Causa |
|---|---|---|
| teste a forme, «fa» con gambo in su, Petaluma | gambo sul bordo **sinistro** (−0,04; Emmentaler 0,93–0,95), nei sei stili | i metadata di Petaluma danno gli anchor di `noteShapeTriangleLeftBlack` specchiati (`stemUpSE` a x 0,004) |
| coda nella propria testa, Bravura | `cross` 0,044 spazi oltre Emmentaler | code SMuFL su teste di stile |
| coda nella propria testa, Leland | `harmonic` 0,114, `mensural` 0,079, `neomensural`, `petrucci`, `semipetrucci` 0,059, `slash` 0,060 | come sopra |
| coda nella propria testa, Petaluma | `xcircle` 0,089, `slash` 0,030 | come sopra |

Uguale sulle due versioni. La tolleranza delle collisioni è 0,001 spazi ([06.02](06.02-collisioni.md)); il
caso dello stesso genere già noto (Leland, G5 del [gate 06](gate-06.md)) era dichiarato. Il gambo di
Petaluma viene dal dato del font, ma il risultato è visibile e chi usa l'adapter deve saperlo.

**Proposta:** dichiararli nella matrice, o correggerli; per Petaluma si può anche non applicare un anchor
che cade sul lato opposto della testa.

### D3 — Limiti superati nel 05.01

[05.01](05.01-adapter.md#limiti) è il documento d'uso dell'adapter. Due punti dei limiti descrivono il
comportamento di prima del 08.03, e il punto che li segue dice il contrario:

- riga 113: «Restano in Emmentaler: … pedale, arpeggio, graffa e parentesi, elementi composti da più
  parti» (pedale, arpeggio, parentesi e composti usano il font; resta la graffa);
- riga 118: «Teste a forme … Emmentaler con avviso» (usano il font, senza avviso).

**Proposta:** togliere le frasi superate.

## Limiti noti, giudicati

Alla prima esecuzione; i valori nuovi sono nel [nuovo giudizio](#nuovo-giudizio).

| Limite | Giudizio |
|---|---|
| il corpus specialistico con i font veri non gira in CI | **accettato**: rieseguito qui su `ed4f92c`, 9 file × 3 font × 2 versioni, 0 problemi; la CI copre i font sintetici. Un verde della CI non dice nulla sui tre font: è materia del 11.03 |
| geometria `observed`, senza misura | **non accettato così com'è**: misurata dal gate, ha D1 e D2 |
| margine sulla soglia M7 | **accettato**: rimisurato, al massimo +23,7 % contro 25 % (adapter della fase 07: +23,3 %), stesse 22 collection di Guile prima e dopo la fase 08; restano 1,3 punti, quindi ogni aggiunta all'adapter va rimisurata |

## Prove del gate

Oltre ai comandi del progetto; della prima esecuzione.

- **Esempi come documentati:** copia pulita da `git archive`, comandi delle intestazioni (`profile`,
  `variants`, `lilypond`), i 5 esempi su 2.26.0 e 2.27.6: exit 0, nessun avviso.
- **MIDI:** corpus essenziale e specialistico (19 file × 2 versioni, Bravura), adapter acceso contro caricato
  e non attivo: 38 confronti, tutti con MIDI, identici byte per byte.
- **Catalogo:** generato due volte con `PYTHONHASHSEED` diversi, JSON e Markdown identici per i tre font.
- **Diagnostica dei nomi:** nove richieste sbagliate (maiuscole, nome ignoto, codepoint, variante, legatura,
  `\smuflScript`, tabella di alterazioni): ognuna un avviso che dice il caso; con `fallback error` la
  compilazione fallisce. Fa eccezione `\smuflWithFont ##f`, che avvisa soltanto: senza font non c'è un
  `fallback` da applicare.
- **Geometria del corpus specialistico:** `collision_check.py` e `registration_check.py` sui 9 file.
  `noteheads.ly` e `percussion.ly` non si misurano così come sono (le teste composte cambiano il numero delle
  parti; il confronto senza adapter non conosce `smufl-technique`): misurati su copie senza longa e massima
  e senza i `\tweak`. 0 problemi, salvo le code di D2; le Emmentaler rimaste in `percussion.ly` sono quelle
  delle copie senza `\tweak`. Longa e massima restano provate solo con il font sintetico.
- **Corpus essenziale:** `anchor_check.py`, `collision_check.py` e `registration_check.py` sui 10 file, come
  al [gate 06](gate-06.md). Gambi: 0 problemi. Le segnalazioni sono quelle già giudicate allora, nessuna
  nuova: `05-time` (con le cifre di Petaluma le righe vanno a capo diversamente; con `line-width = 400\mm`
  0 problemi), `06-flags-beams` (coda sul proprio taglio addizionale, ora 0,022 oltre Emmentaler contro
  0,042), `02-rests` (`MultiMeasureRest`, falso positivo), `07-dots-scripts-dynamics` (`stopped` e `open` in
  Emmentaler, centro degli staccati, staccato di Petaluma).
- **Controllo visivo:** i 9 file del corpus specialistico, con e senza adapter: D1 e la prima riga di D2 sono
  emersi così.

## Osservazioni

Non bloccano il gate.

- **O1.** Il repository non ha un punto d'ingresso per chi usa l'adapter (nessun `README.md` in radice), e il
  perimetro dichiarato è diviso fra [05.01](05.01-adapter.md), [05.03](05.03-output.md) e la
  [matrice](08.03-matrice.md). La guida utente è il task 12.02: non è contata qui.
- **O2.** Il gambo del «do» di Walker (`keystone`) passa dal centro al lato con Bravura e Petaluma: segue
  gli anchor dei font. Al nuovo giudizio è dichiarato nella matrice.
- **O3.** La fase 08 chiude in parte i gap G2, G6 e G8 del [gate 06](gate-06.md), ripetuti in
  [06.01](06.01-anchor.md) e [06.03](06.03-registrazione.md): l'elenco va aggiornato prima della fase 10.

## ADR

[ADR-0018](../adr/ADR-0018-glifi-diretti.md), [0019](../adr/ADR-0019-microtoni-tecniche.md) e
[0020](../adr/ADR-0020-compositi.md) sono **accettate** con il gate: erano rimaste proposte finché non passava,
senza rilievi contro di esse. [ADR-0013](../adr/ADR-0013-anchor.md), già accettata, ha con la correzione due
eccezioni: il gambo delle teste mensurali resta al centro, e un anchor sul lato opposto della testa non è
seguito.

## Verifiche

macOS 14 (Apple M3 Max), a batteria; Python 3.13.0; LilyPond 2.26.0 e 2.27.6 x86_64 da `.cache`, per le
prove del gate anche l'installazione 2.26.0 dell'utente; Bravura, Leland, Petaluma fissati. Niente è stato
scaricato. I comandi e gli esiti sono nel [registro](../phase-log.md); gli script di prova del gate non sono
versionati.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, revisione di un
incisore, CI su questo branch; l'intonazione all'ascolto.

## Riproduzione di D1 e D2

Dalla radice, con `.cache` (binari e font). Ogni voce `stile:duration-log:direzione:posizione` è un gambo
sulla sua testa; le ultime righe sono le code oltre Emmentaler. I difetti si vedono su `ed4f92c`. Dopo le
correzioni, sullo stesso script: gambi mensurali a 0,50, «fa» di Petaluma a 0,96, nessuna coda oltre
Emmentaler sulle teste mensurali, le altre come nella matrice.

```bash
python3 - <<'EOF'
import contextlib, io, pathlib, sys, tempfile
sys.path[:0] = ["tools", "src"]
import adapter_check, baseline, collision_check
d = pathlib.Path(tempfile.mkdtemp())
fonts = {f: adapter_check.write_profile(f, d) for f in ("bravura", "leland", "petaluma")}
# D1 and D2: where the stem meets its head (0 left edge, 0.5 centre, 1 right edge)
show = r'''\version "2.26.0"
#(define (show stem)
   (let* ((head (car (ly:grob-array->list (ly:grob-object stem 'note-heads))))
          (sys (ly:grob-system stem)) (s (ly:grob-extent stem sys X)) (h (ly:grob-extent head sys X)))
     (format #t "STEM ~a ~a ~a ~,2f\n" (ly:grob-property head 'style) (ly:grob-property head 'duration-log)
             (ly:grob-property stem 'direction)
             (/ (- (/ (+ (car s) (cdr s)) 2) (car h)) (- (cdr h) (car h))))))
\layout { \context { \Score \override Stem.after-line-breaking = #show } }
'''
music = " ".join("\\override NoteHead.style = #'%s c'2 c'4 c''2 c''4" % s
                 for s in ("mensural", "neomensural", "petrucci", "semipetrucci"))
(d / "stems.ly").write_text(show + "\\new Staff { \\cadenzaOn " + music + " }\n"
                            "\\new Staff { \\aikenHeads f'4 }\n")
for version in ("2.26.0", "2.27.6"):
    for font in (None, *fonts):
        text = adapter_check.settings(*fonts[font or "bravura"], on=font is not None, probe=False)
        (d / "set.ily").write_text(text)
        run = baseline.run([str(baseline.binary(version)), f"-dinclude-settings={d / 'set.ily'}",
                            "-o", str(d / "out"), str(d / "stems.ly")], cwd=d)
        print(version, font or "Emmentaler", "exit", run.returncode,
              " ".join(":".join(l.split()[1:]) for l in run.stdout.splitlines() if l.startswith("STEM ")))
# D2: a flag over its own head, beyond what it does in Emmentaler
for style in ("cross", "xcircle", "slash", "harmonic", "mensural", "neomensural", "petrucci", "semipetrucci"):
    file = d / f"{style}.ly"
    file.write_text('\\version "2.26.0"\n\\new Staff { \\cadenzaOn \\override NoteHead.style = #\'%s '
                    "c''8 r8 c''16 r8 }\n" % style)
    collision_check.CORPUS = file
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = collision_check.check(list(fonts))
    run = None
    for line in out.getvalue().splitlines():
        if " overlapping pairs" in line:
            run = line.split(":")[0]
        elif line.startswith("  overlap"):
            print(style, run, "exit", code, line.split(" by ")[-1])
EOF
```

## Nuovo giudizio

**PARTIAL** per la soglia M7, poi chiuso con la [deroga](#deroga-sui-tempi). Correzioni chieste dall'utente il
2026-12-28, nei commit `e4fb0de` (D1, D2) e `ee6e8dc` (D3).

| # | Esito |
|---|---|
| D1 | **corretto**: negli stili mensurali il gambo resta al centro, come in LilyPond (anche `blackpetrucci`, che LilyPond centra) |
| D2, teste «fa» di Petaluma | **corretto**: un anchor sul lato opposto a quello di LilyPond non è seguito |
| D2, code nella propria testa | **dichiarato** nella [matrice](08.03-matrice.md) e accettato: col gambo in giù, al massimo 0,114 spazi oltre Emmentaler |
| D3 | **corretto**: tolte le due frasi superate dal 05.01 |

La prima esecuzione aveva sottovalutato D2: aveva misurato le code solo col gambo in giù. Col gambo in su,
sulle teste «fa» di Petaluma, la coda finiva **sopra la testa** (0,61 spazi oltre Emmentaler): per questo
quella parte è corretta e non dichiarata. Le code delle teste mensurali di Leland (0,059–0,079) spariscono
con D1. Ogni test nuovo è stato visto fallire prima della correzione.

Anche D1 era descritto in modo incompleto. Nei righi di percussioni la testa `mensural` del piatto cinese
(`cymch`) è disegnata con il rombo nero, che ha gli anchor anche in Petaluma: lì il gambo andava sul lato con
tutti e tre i font. La stessa correzione lo rimette al centro. Il rigo è ora nel corpus dei gambi (commit
successivo, «Cover drum staves»; con l'adapter di `ed4f92c` il controllo fallisce anche con Petaluma). Le 7
tabelle di stile dei tamburi, 432 gambi per font e versione, non hanno più differenze di lato da Emmentaler
(confronto non versionato).

### Gambi, ora misurati

`anchor_check.py` confronta con Emmentaler il lato del gambo in tutti gli stili di testa con gambo
([corpus/anchors/styles.ly](../../../corpus/anchors/styles.ly): 276 gambi per font e versione), e fallisce se
una differenza non è dichiarata o se una dichiarata non c'è. Resta diverso solo il «do» di Walker con
Bravura e Petaluma.

### Code, rimisurate

Tutti gli stili di testa, comprese le teste a forme, nelle due direzioni. Oltre Emmentaler, in spazi,
uguali sulle due versioni; tutte col gambo in giù, nessuna col gambo in su:

| Font | Stili |
|---|---|
| Bravura | `cross` 0,044; `walkerHeads` 0,005; `funkHeads` 0,001 |
| Leland | `harmonic` 0,114; `slash` 0,060 |
| Petaluma | `xcircle` 0,089; `sacredHarpHeads` e `southernHarmonyHeads` 0,044; `slash` 0,030; `aikenHeads` e `aikenThinHeads` 0,007 |

### Verifiche sul commit `ee6e8dc`

La sequenza della prima esecuzione, ripetuta per intero. Il rigo di percussioni del corpus dei gambi è
aggiunto dopo: su quel commit sono rifatti `anchor_check.py` e i test che lo usano (exit 0).

- Suite: 659 test OK, nessuno saltato. Gli altri 28 comandi del progetto a exit 0, compresi l'invarianza contro
  `5b54fe1` (prima della fase 08) e `baseline.py verify` con e senza adapter.
- Comandi dei due job della CI, eseguiti qui su copie pulite: senza `.cache`, Python 3.12 e 3.14, 659 OK e
  141 saltati; con i soli binari, Python 3.12, 110 OK e 9 saltati, e baseline con l'adapter a 0.
- Prove del gate: corpus essenziale e specialistico con le stesse righe della prima esecuzione, salvo il
  nuovo controllo dei gambi (0 problemi); MIDI, 38 confronti identici; 5 esempi × 2 versioni senza avvisi;
  diagnostica dei nomi con gli stessi messaggi; catalogo dei tre font identico fra due semi di hash.
- Controllo visivo: i 9 file del corpus specialistico, con e senza adapter, confrontati pixel per pixel con le
  immagini della prima esecuzione. Senza adapter, identiche. Con l'adapter cambiano solo `ancient`,
  `noteheads` e `percussion`, nei gambi: le teste mensurali di nuovo al centro, il «fa» di Petaluma col gambo
  in su a destra.

### Tempo

`adapter_check.py bench --repeat 11`, adapter acceso contro assente. Tutti i giri sul codice corretto, nel
repository, il 2026-12-28 (alimentazione di rete), in ordine di esecuzione:

| Versione | Dieci giri | Mediana | Soglia |
|---|---|---|---|
| 2.26.0 | 23,1 · 22,5 · 23,5 · 23,7 · 22,5 · 23,5 · 21,8 · 24,0 · 24,0 · 23,6 | +23,50 % | 25 % |
| 2.27.6 | 25,0 · 25,6 · 25,9 · 24,8 · 25,6 · 25,5 · 26,5 · 23,3 · 23,6 · 23,3 | **+25,25 %** | 25 % |

- **La mediana dipende da quali giri si contano.** Appena dopo i primi due, un processo di macOS
  (`mediaanalysisd`) occupava un core. Si contano tutti: senza quei due la mediana è +25,15 %, senza i primi
  quattro è +24,55 %, cioè sotto la soglia. La regola «tutti i giri sul codice corretto» è stata fissata dopo
  i primi quattro; sui primi sette la mediana era +25,6 %. Gli ultimi tre, fatti dopo per cercare la causa,
  l'hanno abbassata senza portarla sotto.
- **La correzione non costa, per quanto misurato.** Alternati nella stessa finestra, tre giri ciascuno su
  2.27.6: prima della correzione (`ed4f92c`) +23,7 / +24,2 / +23,9 %, dopo +23,3 / +23,6 / +23,3 %. Misura
  appaiata (21 ripetizioni): differenza +3,4 ms su 2.26.0 e −0,5 ms su 2.27.6. Collection di Guile: 22, prima e
  dopo, anche contate dal collector (`GC_PRINT_STATS`).
- **Due livelli non spiegati.** Lo stesso codice su 2.27.6 legge 23,3–23,6 % in alcune finestre e 24,8–26,5 %
  in altre, circa 40 ms di differenza. In una misura appaiata, fatta nel livello basso, lo stesso adapter letto
  dal repository o da una copia non differisce (−0,9 ms). L'adapter di prima della correzione non è mai stato
  misurato in una finestra alta.
- **La prima esecuzione** aveva accettato il margine con un massimo di +23,7 %: erano due giri, nel livello
  basso.
- Adapter della fase 07, nelle finestre dei primi quattro giri: +22,2 – +23,5 % su 2.27.6.

Tra una deroga sulla soglia e la riduzione del costo dell'adapter, dove la parte maggiore è il caricamento
(+16–17 % con l'adapter caricato e non attivo), l'utente ha scelto la [deroga](#deroga-sui-tempi).

**Restano** le osservazioni O1 e O3, e il margine nullo di M7.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python 3.10 e 3.11 su questi commit, revisione di
un incisore, intonazione all'ascolto, CI su questi commit; longa e massima con i font veri alla misura delle
collisioni.

## Deroga sui tempi

Approvata dall'utente il 2026-12-28. L'approvazione è arrivata tramite la sessione che coordina il lavoro, che
ha riportato domanda e risposta testuali: «Vuoi che la sessione del gate registri una deroga sulla soglia M7,
porti il gate a PASS WITH WAIVER e accetti le ADR 0018, 0019 e 0020?» — «Sì».

| | |
|---|---|
| criterio | [contratto 01.03](01.03-contratto.md#metriche), M7: «overhead mediano ≤ 25 % sul corpus di benchmark» |
| esito misurato | **non soddisfatto** su 2.27.6: mediana di dieci giri **+25,25 %**; soddisfatto su 2.26.0: +23,50 % ([Tempo](#tempo)) |
| motivo della deroga | non indicato nell'approvazione |
| portata | solo questo giudizio del gate 08 |

Il criterio e le soglie restano scritti com'erano: la deroga non li cambia e non ne crea di nuovi.

**Il margine per le aggiunte future è nullo.** L'adapter è sulla soglia: ogni aggiunta va rimisurata, e questa
deroga non copre né un costo in più né un giudizio successivo. La causa dei due livelli di misura resta da
trovare.
