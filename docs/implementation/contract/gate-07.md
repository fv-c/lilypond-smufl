# GATE-07 — Gate di fase

Stato: eseguito il 2026-12-26 sul branch `task/07-gate`, da `main` `66fbae0` (uguale a `origin/main`;
[run 51942663109](https://github.com/fv-c/lilypond-smufl/actions/runs/51942663109) verde). Criterio:
[macro 07](../macro/07.md). Richiesto dall'utente («esegui il gate 07»).

**Esito: PASS.** Gate e tre task PASS, nessuna deroga, nessuna soglia cambiata. ADR-0017 accettata.

Alla prima esecuzione l'esito era **PARTIAL**: i valori del font non arrivavano ovunque fosse tecnicamente
possibile ([D1 e D2](#difetti)). Il gate li ha registrati senza toccare codice, dati, test o strumenti.
L'utente ha poi chiesto di correggerli e di rigiudicare ([nuovo giudizio](#nuovo-giudizio)); nel farlo è
emersa una terza lacuna, D3, corretta anch'essa.

## Esito per criterio

| Criterio | Esito |
|---|---|
| Gate: defaults applicati dove tecnicamente supportati | **PASS** |
| Gate: precedenze validate | **PASS** |
| Gate: unità validate | **PASS** |
| 07.01: tabella completa con riferimento a specifica e sorgente, conversione, test | **PASS**: 30 voci della pagina di specifica (commit e SHA-256 fissati) e 30 in tabella |
| 07.02: test di override, ambito, assenti, scala; misure con almeno due font | **PASS** |
| 07.03: misure e immagini con tolleranze predefinite, nessuna regressione, gap riproducibili | **PASS**: immagini rigenerate identiche byte per byte, 6 gap riprodotti |

Le sei coppie dichiarate dal 07.03 restano dichiarate: il criterio del gate non riguarda le
sovrapposizioni, e quello del 07.03 chiede le misure riportate, non l'assenza di contatti.

## Difetti

D1 e D2 sono della prima esecuzione, su `66fbae0`, e sono descritti com'erano allora; D3 è emerso al
nuovo giudizio.

### D1 — Le distanze tra stanghette arrivano solo ad alcuni tipi

`BarLine.kern` è la proprietà delle tre voci di distanza. L'adapter confronta `glyph-name`, così com'è,
con gli elenchi `when` della tabella. Con Bravura, su 2.26.0 e 2.27.6, `:|.` riceve 1,6 (0,16 spazi);
`:|.:`, `.|:-||`, `[|:`, `S.|:`, `:|.S`, `|.S` restano a 3,0, il valore di LilyPond.

| Voce | Nomi definiti in `scm/bar-line.scm` che non la ricevono |
|---|---|
| `repeatBarlineDotSeparation` (20) | `:\|.:`, `.\|:-\|`, `.\|:-\|\|`, `.\|:-\|.`, `[\|:`, `[\|:-\|`, `[\|:-\|\|`, `[\|:-\|.`, `:\|]`, `:\|][\|:`, `:\|.S`, `:\|.S-S`, `S.\|:`, `S.\|:-\|`, `S.\|:-\|\|`, `S.\|:-S`, `\|.S.\|:`, `\|.S.\|:-S`, `:\|.S.\|:`, `:\|.S.\|:-S` |
| `thinThickBarlineSeparation` (4) | `.\|-\|`, `.\|-\|\|`, `\|.S`, `\|.S-S` |

- Non servono interventi nativi: LilyPond disegna il nome senza ciò che segue `-`
  (`strip-string-annotation`) e usa lo stesso `kern` per tutti.
- Capita anche senza `\bar`: con `segnoStyle = #'bar-line`, un `\repeat segno` con dentro un `\repeat volta`
  stampa `S.|:` con la distanza di LilyPond e, nella stessa partitura, `:|.` con quella del font.
- Nessuno dei documenti 07.01–07.03 lo dichiara.

**Proposta:** confrontare il nome senza annotazione, aggiungere alla tabella i nove nomi che restano
(`:|.:`, `[|:`, `:|]`, `:|][|:`, `:|.S`, `S.|:`, `|.S`, `|.S.|:`, `:|.S.|:`), e un test che confronti gli
elenchi con le definizioni delle due versioni, come quello di `\magnifyMusic`.

### D2 — Lo spessore dei riquadri solo su rehearsal mark e `TextScript`

La specifica dà `textEnclosureThickness` per i riquadri attorno alle «text instructions (e.g. rehearsal
marks)». Un `\box` dentro `\textMark`, `\sectionLabel` o `\tempo` resta allo spessore di LilyPond: con
Bravura `thickness` è 1,6 su `RehearsalMark` e assente su `TextMark`, `SectionLabel` e `MetronomeMark`.
Quei tre oggetti leggono `thickness`: con `\override … .thickness = #5` il riquadro cresce di 0,8. La
tabella dichiara il limite («only on the grobs where it is set»); il registro delle proprietà del
[07.03](07.03-integrazione.md) lo mette però tra ciò che non si raggiunge senza intervento nativo, e non è
così.

**Proposta:** aggiungere gli oggetti di testo alla voce e correggere la riga del registro.

### D3 — La doppia linea sotto il segno

LilyPond disegna il segno (`S`, e le stanghette che lo contengono) sopra due linee sottili, con una
distanza che sta in una proprietà a parte, `BarLine.segno-kern`; la usa anche la stanghetta tra i
righi. Restava a 0,3 spazi anche quando il font chiede 0,4 (Bravura). La specifica dà `barlineSeparation`
per la distanza tra più stanghette sottili unite. La prima esecuzione cercava le lacune per nome di
stanghetta, non per proprietà, e non l'aveva vista.

## Precedenze

I test di `AppliedTest` sono nella suite (verde). Il gate ha aggiunto casi che non coprono, con Bravura
su 2.26.0:

| Caso | Esito |
|---|---|
| `\undo \override` | torna il valore del font |
| `\temporary \override` e `\revert` | torna il valore del font |
| `\override` in `\context { \Voice … }` di `\layout` | vince l'utente |
| `\applyOutput` che scrive la proprietà | vince l'utente |

## Unità

Oltre a `engraving_check.py` (stencil, 0,001 spazi), il gate ha misurato i pixel di un PNG a 2400 dpi
(uno spazio di rigo a 20 pt = 166,7 px), su 2.26.0. Pixel attesi / misurati:

| | linee di rigo | gambo | travatura | sottile | spessa | doppia | sottile–spessa |
|---|---|---|---|---|---|---|---|
| LilyPond solo | 16,7 / 17 | 21,7 / 22 | 80 / 80 | 31,7 / 32 | 100 / 100 | 50 / 50 | 50 / 49 |
| Bravura | 21,7 / 22 | 20 / 20–21 | 83,3 / 84 | 26,7 / 27 | 83,3 / 83 | 66,7 / 66 | 66,7 / 66 |
| Leland | 18,3 / 18–19 | 16,7 / 17 | 83,3 / 83 | 30 / 30–31 | 91,7 / 91 | 61,7 / 61 | 61,7 / 61 |
| Petaluma | 21,7 / 22 | 20 / 20–21 | 83,3 / 84 | 26,7 / 27 | 83,3 / 83 | 66,7 / 66 | 50 / 50 |

Petaluma non dà `thinThickBarlineSeparation`: resta, come deve, quella di LilyPond.

## Corpus essenziale

Come al [GATE-06](gate-06.md), con gli strumenti della fase sul corpus essenziale: 10 file × Bravura,
Leland, Petaluma × 2.26.0 e 2.27.6, soli glifi contro glifi e dimensioni
(`tools/layout_check.py`, stesse tolleranze).

- Dimensioni: 0 differenze. In `10-sizes` i righi a 14 e 26 pt scalano tutto in proporzione, quello di
  `\magnifyStaff` conserva lo spessore delle linee.
- Parti di uno stesso oggetto: nessuna si chiude. Interruzioni: le stesse.
- Sovrapposizioni: solo in `10-sizes`, tra gambi e legature di portamento già a contatto, con Bravura e
  Petaluma (osservazione O2).

## Osservazioni

Non bloccano il gate.

- **O1.** La variabile `line-thickness` di `\layout` non agisce più su ciò per cui il font dà un valore.
  Con `line-thickness = 0.5\mm` LilyPond ingrossa le stanghette (multipli di quella variabile); con il font
  linee di rigo e stanghette restano della misura del font. È coerente con «font prima di LilyPond», ma il
  [07.02](07.02-applicazione.md) non lo dice.
- **O2.** In `10-sizes`, a 26 pt, un contatto tra `Stem` e `Slur` cresce di 0,021 spazi (Bravura
  0,894 → 0,915; Petaluma 1,034 → 1,056), oltre il limite di 0,012 che il 07.03 dichiara per la sua
  partitura.
- **O3.** [ADR-0017](../adr/ADR-0017-precedenza-engraving.md) diceva «margine M7 sotto un punto», dato
  superato (corretto all'accettazione).
- **O4.** La macchina è un Mac arm64 che esegue LilyPond x86_64: le misure e i tempi sono di quella
  combinazione (il 07.02 scrive «Mac x86_64»).

## ADR

ADR-0017 **accettata** al nuovo giudizio: precedenza, intervalli e dati generati reggono. L'accettazione
conferma anche il punto 5, i valori del font attivi appena il font è acceso. Aggiunto il punto 8 sulle
stanghette e corretta la riga sul tempo.

## Verifiche

macOS (arm64), in carica; Python 3.13.0; LilyPond 2.26.0 e 2.27.6 x86_64 da `.cache`; Bravura, Leland,
Petaluma fissati. Niente è stato scaricato. I comandi e gli esiti sono nel
[registro](../phase-log.md); gli script di prova del gate non sono versionati.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, revisione di un incisore, CI su questo
branch.

## Riproduzione di D1, D2 e D3

Dalla radice, con `.cache` (binari e Bravura). Stampa nome, `kern` e `segno-kern` delle stanghette, poi
`thickness` dei quattro tipi di riquadro. Su `66fbae0` solo `:|.` riceve 1,6, `segno-kern`
resta a 3,0 e `thickness` è vuoto sugli ultimi tre riquadri. Dopo le correzioni: `kern` 1,6 (`|.S` 4,0;
`S` da sola 3,0, non avendo punti né coppie), `segno-kern` 4,0 e `thickness` 1,6 sui quattro riquadri.

```bash
python3 - <<'EOF'
import pathlib, subprocess, sys, tempfile
sys.path[:0] = ["tools", "src"]
import adapter_check, baseline, engraving_check
d = pathlib.Path(tempfile.mkdtemp())
font, profile = adapter_check.write_profile("bravura", d)
show = "#(define ((show key) g) (format #t \"~a ~a ~a\\n\" (grob::name g) (ly:grob-property g 'glyph-name \"\") (ly:grob-property g key)))\n"
bars = " ".join(f'c\'1 \\bar "{b}"' for b in (":|.", ".|:-||", ":|.:", "[|:", "S.|:", ":|.S", "|.S", "S"))
both = "#(define (show-bar g) (format #t \"BarLine ~a ~a ~a\\n\" (ly:grob-property g 'glyph-name) (ly:grob-property g 'kern) (ly:grob-property g 'segno-kern)))\n"
marks = "\\mark \\markup \\box A c'1 \\textMark \\markup \\box B c'1 \\sectionLabel \\markup \\box C c'1 \\tempo \\markup \\box D c'1"
(d / "gate.ly").write_text(
    '\\version "2.26.0"\n' + engraving_check.adapter_settings(font, profile) + show + both
    + "\\score { \\new Staff { " + bars + " " + marks + " } \\layout { line-width = 400\\mm\n"
    + "  \\context { \\Score \\override BarLine.after-line-breaking = #show-bar\n"
    + "    \\override RehearsalMark.after-line-breaking = #(show 'thickness)\n"
    + "    \\override TextMark.after-line-breaking = #(show 'thickness)\n"
    + "    \\override SectionLabel.after-line-breaking = #(show 'thickness)\n"
    + "    \\override MetronomeMark.after-line-breaking = #(show 'thickness) } } }\n")
for version in ("2.26.0", "2.27.6"):
    out = subprocess.run([str(baseline.binary(version)), "-o", str(d / version), str(d / "gate.ly")],
                         capture_output=True, text=True, cwd=d)
    print(version, "exit", out.returncode, out.stdout, sep="\n")
EOF
```

## Nuovo giudizio

**PASS.** Correzioni richieste dall'utente il 2026-12-26, nei commit `32c5ce1` (D1, D2) e `6cce2b0` (D3).

| # | Corretto |
|---|---|
| D1 | il nome di una stanghetta si confronta senza ciò che segue `-`; aggiunti i nove nomi mancanti. Un test legge tutte le definizioni di `scm/bar-line.scm` delle due versioni |
| D2 | `textEnclosureThickness` va a dodici oggetti di testo: ai due di prima si aggiungono `MultiMeasureRestText`, `TextMark`, `SectionLabel`, `MetronomeMark`, `TempoMark` (da 2.27), `JumpScript`, `CombineTextScript`, `InstrumentSwitch`, `SostenutoPedal`, `UnaCordaPedal`. Un test obbliga a decidere per ogni oggetto che stampa testo |
| D3 | nuovo bersaglio `BarLine.segno-kern` di `barlineSeparation`. Un test chiede che ogni `kern`, spessore o `gap` letto da `bar-line.scm` sia in tabella |

Ogni test nuovo è stato visto fallire prima della correzione.

### Censimento

Le definizioni dei grob fissano 72 proprietà di spessore, `kern` o `gap` (73 in 2.27.6); 27 hanno un
bersaglio. Le altre restano a LilyPond: nessuna voce della specifica le nomina. I casi che richiedono un
giudizio, tutti rivedibili:

| Proprietà | Perché resta |
|---|---|
| `StemTremolo.beam-thickness` | in SMuFL i tremoli su un gambo sono glifi (`tremolo1`…), non travature (già nel 07.03). I tremoli tra due note sono `Beam` e prendono il valore |
| spessori di `ChordSlur` e `Arpeggio` | segni di arpeggio e di «quasi non arpeggiato», non legature |
| `Glissando` e altre linee che possono avere una freccia | limite dichiarato di `arrowShaftThickness` (07.01) |
| `TempoSpanner`, `DynamicTextSpanner` | linee di testo, senza voce in SMuFL |
| `MultiMeasureRest.hair-thickness` | `hBarThickness` è della sola linea orizzontale, per la specifica |
| `SignumRepetitionis` e gli altri oggetti di notazione antica | come nel 07.02: restano di LilyPond |

### Verifiche sul commit `6cce2b0`

La sequenza della prima esecuzione, ripetuta per intero: tutti i comandi con exit 0.

- Suite: 602 test OK, nessuno saltato; copia pulita senza `.cache`: 602 OK, 103 saltati; soli binari: 80
  OK, 8 saltati.
- `engraving_check.py`: `check` 16 casi e `applied` 30 esecuzioni, 0 problemi. Il corpus di misura
  contiene ora le stanghette e i riquadri nuovi.
- `layout_check.py`: 0 problemi, sei coppie dichiarate come prima, 6 gap, 6 immagini identiche. Baseline:
  24 output, 0 problemi, con e senza adapter.
- Prove del gate: corpus essenziale, 60 casi, 0 differenze di dimensioni, nessuna parte chiusa, stesse
  interruzioni, solo il contatto di O2 con gli stessi numeri; pixel a 2400 dpi uguali a quelli della
  tabella; sui nuovi oggetti vincono `\override` e `\tweak` dell'utente, e `\revert` rende il font; il
  comando di riproduzione dà i valori del font.
- Immagine delle stanghette nuove su due righi, prima e dopo, con Bravura: punti e linee si avvicinano,
  la stanghetta tra i righi resta allineata.

### Tempo

Benchmark alternati sulla stessa macchina, prima (`66fbae0`) e dopo (`6cce2b0`), due giri di 11
ripetizioni; adapter acceso contro assente, soglia M7 25 %:

| | 2.26.0 | 2.27.6 |
|---|---|---|
| prima | +21,9 %, +21,9 % | +22,1 %, +21,4 % |
| dopo | +22,7 %, +22,7 % | +23,7 %, +22,4 % |
| dopo, nella sequenza completa | +22,6 % | +24,0 % |

**O5.** Le correzioni costano circa un punto: dieci oggetti in più hanno l'aggancio. Il margine sulla soglia
è tra 1 e 2,6 punti: la prossima aggiunta al percorso acceso va misurata subito.

Restano le osservazioni O2 e O4; O1 è ora scritta tra i limiti del 07.02.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, revisione di un incisore, CI su questi commit.
