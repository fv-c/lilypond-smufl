# GATE-07 — Gate di fase

Stato: eseguito il 2026-12-26 sul branch `task/07-gate`, da `main` `66fbae0` (uguale a `origin/main`;
[run 51942663109](https://github.com/fv-c/lilypond-smufl/actions/runs/51942663109) verde). Criterio:
[macro 07](../macro/07.md). Richiesto dall'utente («esegui il gate 07»).

**Esito: PARTIAL.** Precedenze e unità sono validate. I valori del font non sono applicati ovunque sia
tecnicamente possibile: due lacune, [D1 e D2](#difetti). Il gate le registra senza toccare codice, dati,
test o strumenti; nessuna deroga, nessuna soglia cambiata. La fase 07 resta aperta.

## Esito per criterio

| Criterio | Esito |
|---|---|
| Gate: defaults applicati dove tecnicamente supportati | **PARTIAL**: [D1 e D2](#difetti) |
| Gate: precedenze validate | **PASS** |
| Gate: unità validate | **PASS** |
| 07.01: tabella completa con riferimento a specifica e sorgente, conversione, test | **PASS**: 30 voci della pagina di specifica (commit e SHA-256 fissati) e 30 in tabella; gli elenchi di stanghette sono però incompleti (D1) |
| 07.02: test di override, ambito, assenti, scala; misure con almeno due font | **PASS** |
| 07.03: misure e immagini con tolleranze predefinite, nessuna regressione, gap riproducibili | **PASS**: immagini rigenerate identiche byte per byte, 6 gap riprodotti |

Le sei coppie dichiarate dal 07.03 restano dichiarate: il criterio del gate non riguarda le
sovrapposizioni, e quello del 07.03 chiede le misure riportate, non l'assenza di contatti.

## Difetti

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
- **O3.** [ADR-0017](../adr/ADR-0017-precedenza-engraving.md) dice «margine M7 sotto un punto»: ora è di
  circa 3 punti.
- **O4.** La macchina è un Mac arm64 che esegue LilyPond x86_64: le misure e i tempi sono di quella
  combinazione (il 07.02 scrive «Mac x86_64»).

## ADR

ADR-0017 resta **proposto**. Le evidenze reggono precedenza, intervalli e dati generati; si può accettare
quando il gate passa. Accettarlo conferma anche il punto 5, i valori del font attivi appena il font è
acceso.

## Verifiche

macOS (arm64), in carica; Python 3.13.0; LilyPond 2.26.0 e 2.27.6 x86_64 da `.cache`; Bravura, Leland,
Petaluma fissati. Niente è stato scaricato. I comandi e gli esiti sono nel
[registro](../phase-log.md); gli script di prova del gate non sono versionati.

**Non verificato:** 2.24, altre piattaforme, LilyPond arm64, revisione di un incisore, CI su questo
branch.

## Riproduzione di D1 e D2

Dalla radice, con `.cache` (binari e Bravura). Stampa nome e `kern` delle stanghette, poi `thickness` dei
quattro tipi di riquadro:

```bash
python3 - <<'EOF'
import pathlib, subprocess, sys, tempfile
sys.path[:0] = ["tools", "src"]
import adapter_check, baseline, engraving_check
d = pathlib.Path(tempfile.mkdtemp())
font, profile = adapter_check.write_profile("bravura", d)
show = "#(define ((show key) g) (format #t \"~a ~a ~a\\n\" (grob::name g) (ly:grob-property g 'glyph-name \"\") (ly:grob-property g key)))\n"
bars = " ".join(f'c\'1 \\bar "{b}"' for b in (":|.", ".|:-||", ":|.:", "[|:", "S.|:", ":|.S", "|.S"))
marks = "\\mark \\markup \\box A c'1 \\textMark \\markup \\box B c'1 \\sectionLabel \\markup \\box C c'1 \\tempo \\markup \\box D c'1"
(d / "gate.ly").write_text(
    '\\version "2.26.0"\n' + engraving_check.adapter_settings(font, profile) + show
    + "\\score { \\new Staff { " + bars + " " + marks + " } \\layout { line-width = 400\\mm\n"
    + "  \\context { \\Score \\override BarLine.after-line-breaking = #(show 'kern)\n"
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
