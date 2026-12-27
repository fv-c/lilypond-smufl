# GATE-08 — Gate di fase

Stato: eseguito il 2026-12-27 sul branch `task/08-gate`, da `main` `ed4f92c` (uguale a `origin/main`;
[run 52154737063](https://github.com/fv-c/lilypond-smufl/actions/runs/52154737063) verde, 13 job su 13).
Criterio: [macro 08](../macro/08.md). Richiesto dall'utente.

**Esito: PARTIAL.** I comandi del progetto passano tutti; la geometria che nessuno aveva misurato ha
difetti non dichiarati, uno dei quali visibile come errore di notazione ([D1](#d1--gambi-mensurali-sul-lato-della-testa)),
e la documentazione d'uso si contraddice ([D3](#d3--limiti-superati-nel-0501)). Nessuna deroga, nessuna
soglia cambiata. Il gate registra i difetti senza toccare codice, dati, test o strumenti.

## Esito per criterio

| Criterio | Esito |
|---|---|
| Gate: adapter release candidate per il perimetro dichiarato | **PARTIAL**: D1 dentro il perimetro dichiarato |
| Gate: documentata | **PARTIAL**: D3, e limiti non scritti (D1, D2) |
| Gate: validata sul corpus essenziale | **PASS** |
| Gate: validata sul corpus specialistico | **PARTIAL**: compila e rispetta la matrice; la geometria «observed» non era misurata e ha D1 e D2 |
| Gate: nessuna conformità globale implicita | **PASS**: matrice e contratti la escludono, nessuna affermazione contraria trovata |
| 08.01: esempi compilabili, diagnostica per nome ignoto, alternates e ripiego, nessun effetto su pitch e MIDI | **PASS** |
| 08.02: test semantici e grafici, nessuna promessa di intonazione non verificata, tabella per famiglia | **PASS** |
| 08.03: catalogo deterministico, corpus compilabile, regressioni core verdi | **PASS** |
| 08.03: limitazioni pubbliche e riproducibili | **PARTIAL**: D1 e D2 mancano dalla matrice |

## Difetti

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

| Limite | Giudizio |
|---|---|
| il corpus specialistico con i font veri non gira in CI | **accettato**: rieseguito qui su `ed4f92c`, 9 file × 3 font × 2 versioni, 0 problemi; la CI copre i font sintetici. Un verde della CI non dice nulla sui tre font: è materia del 11.03 |
| geometria `observed`, senza misura | **non accettato così com'è**: misurata dal gate, ha D1 e D2 |
| margine sulla soglia M7 | **accettato**: rimisurato, al massimo +23,7 % contro 25 % (adapter della fase 07: +23,3 %), stesse 22 collection di Guile prima e dopo la fase 08; restano 1,3 punti, quindi ogni aggiunta all'adapter va rimisurata |

## Prove del gate

Oltre ai comandi del progetto.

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
  gli anchor dei font.
- **O3.** La fase 08 chiude in parte i gap G2, G6 e G8 del [gate 06](gate-06.md), ripetuti in
  [06.01](06.01-anchor.md) e [06.03](06.03-registrazione.md): l'elenco va aggiornato prima della fase 10.

## ADR

ADR-0018, 0019 e 0020 restano **proposte**, come è successo all'ADR-0017 finché il gate 07 non è passato. Il
gate non ha rilievi contro di esse. D1 tocca l'[ADR-0013](../adr/ADR-0013-anchor.md), accettata: la regola
degli anchor chiede un'eccezione per le teste mensurali.

## Verifiche

macOS 14 (Apple M3 Max), a batteria; Python 3.13.0; LilyPond 2.26.0 e 2.27.6 x86_64 da `.cache`, per le
prove del gate anche l'installazione 2.26.0 dell'utente; Bravura, Leland, Petaluma fissati. Niente è stato
scaricato. I comandi e gli esiti sono nel [registro](../phase-log.md); gli script di prova del gate non sono
versionati.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, Python diverso dal 3.13, revisione di un
incisore, CI su questo branch; l'intonazione all'ascolto.

## Riproduzione di D1 e D2

Dalla radice, con `.cache` (binari e font). Ogni voce `stile:duration-log:direzione:posizione` è un gambo
sulla sua testa; le ultime righe sono le code oltre Emmentaler.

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
