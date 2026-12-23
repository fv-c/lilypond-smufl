# Task SVG.02 — Glifi SMuFL come contorni nel backend `svg`

**Prompt autonomo da inviare all'agente.** Esegui esclusivamente questo task. Non serve altro contesto
oltre a questo repository.

- **Stato:** eseguito e approvato il 2026-12-23, **PASS WITH WAIVER**: vedi
  [svg.02-implementazione](../../contract/svg.02-implementazione.md). Questo testo resta com'era per
  criteri e soglie; la regola 5 di §4.3 è stata poi sostituita dall'utente. Non rieseguirlo.
- **Autorizzati:** codice, test e documenti su un branch nuovo, con commit locali.
- **Non autorizzati:** push, merge, PR, SVG.03, GATE-SVG, fase 07.

## 1. Contesto in due minuti

Il progetto stampa con font SMuFL (Bravura, Leland, Petaluma) in LilyPond 2.26.0 e 2.27.6 **non
modificati**. Un adapter Scheme (`adapter/ly/smufl/`) sostituisce i glifi nello stencil; un core Python
(`src/smufl_core/`, sola libreria standard) scrive il *profilo* del font che l'adapter legge.

Oggi con `lilypond --svg` il font è rifiutato: un avviso, e la partitura resta in Emmentaler. Motivo: il
backend `svg` scriverebbe `<text>` con un codepoint privato, illeggibile dove il font manca.

SVG.01 ha studiato le alternative e l'utente ha approvato la **strategia C**: l'adapter disegna il glifo
come contorno, con la primitiva di stencil `path`; i contorni arrivano da un file che il core scrive
accanto al profilo.

### Da leggere, in quest'ordine

1. [AGENT_CONTRACT](../../AGENT_CONTRACT.md): il mandato permanente, vale per intero.
2. [ADR-0016](../../adr/ADR-0016-svg.md): la decisione. Poi [ADR-0012](../../adr/ADR-0012-backend.md) (la politica
   di oggi), [ADR-0010](../../adr/ADR-0010-sostituzione-stencil.md), [ADR-0003](../../adr/ADR-0003-pipeline-dati.md).
3. [svg.01-architecture](../../contract/svg.01-architecture.md) e [svg.01-audit](../../contract/svg.01-audit.md).
4. [gate-04-profilo](../../contract/gate-04-profilo.md): grammatica ristretta e linguaggio degli schemi.
5. [05.03-output](../../contract/05.03-output.md): formati di uscita e loro verifica.
6. [experiments/svg.01](../../../../experiments/svg.01/README.md): prototipi e strumenti, da riusare per misurare.
7. In fondo a [phase-log](../../phase-log.md): le voci GATE-06 e SVG.01.

## 2. Prerequisiti

```bash
git status                                   # pulito
git log --oneline -3
PYTHONPATH=src python3 -m unittest discover -s tests   # circa 5 minuti con i binari, 539 test o più
```

- **Base del branch.** SVG.01 è sul branch `task/svg.01-audit`. Se è già in `main`, parti da `main`;
  altrimenti da `task/svg.01-audit`. Nome suggerito: `task/svg.02-outlines`.
- **Binari:** `python3 tools/baseline.py fetch` li mette in `.cache/lilypond/` (scarica da GitLab,
  SHA-256 fissati in `baseline/pins.json`: chiedi prima all'utente se mancano). Ci sono solo i
  pacchetti macOS; tutte le misure di SVG.01 usano quello x86_64.
- **Font:** `.cache/fonts/otf/`, non versionati e non scaricati dal progetto. Repository e commit in
  `data/fonts/manifest.json`. SHA-256 attesi:

| File | SHA-256 |
|---|---|
| `Bravura.otf` 1.482 | `cdf0f893ee1fdb64b7f6713d71ee0dcfc349c0ac01429a8e451b01a9e79f5f3b` |
| `Leland.otf` 0.80 | `293788a40584b1908e3a0f219833f6a13e9a1aaf671e08fd26ad18fad2631b35` |
| `Petaluma.otf` 1.065 | `33e43610a2a753985b19a9e7bd83dd93aa789f749db7dbed84d3b7f75348d993` |

Senza binari o font i test relativi si saltano da soli: in quel caso il task **non** può essere PASS.

## 3. Vincoli

- Emmentaler predefinito, SMuFL opt-in. PDF, PostScript, PNG e SVG di Cairo **invariati**.
- Profilo formato 1 invariato (ADR-0003). Nessun comando LilyPond nuovo, nessuna opzione nuova.
- Nessuna patch a LilyPond. Nessuna dipendenza nuova: `fontTools`, Pillow, numpy, Node servono solo agli
  esperimenti.
- Tolleranza geometrica **0,001 spazi** e soglia M7 **25 %**: non si cambiano.
- Non disabilitare test, non rigenerare baseline, non toccare le correzioni della fase 06.
- Non versionare file di contorni o font: sono dati derivati da font OFL con nome riservato. Si
  generano sul momento, in cartelle temporanee.
- Commit senza `Co-Authored-By` né altre attribuzioni a strumenti.
- **Fuori perimetro:** `<defs>`/`<use>`, `@font-face`, testo ordinario (titoli, liriche), C++, WebAssembly,
  difetti di escaping di LilyPond.

## 4. Specifica

### 4.1 Il file di contorni

Nome: quello del profilo con `.outlines.scm` al posto di `.smufl.scm` (`bravura.smufl.scm` →
`bravura.outlines.scm`); se il profilo non finisce così, al posto dell'ultimo `.scm`. Stessa cartella.

```scheme
; SMuFL outlines, format 1 (adapter/ly/smufl/outlines-schema-1.scm). Plain data, never evaluated.
(smufl-outlines
 (format 1 0)
 (generator "smufl_core 0.x")
 (font (sha256 "cdf0…") (size 889228) (units-per-em 1000))
 (glyphs
  (gClef "M376 415C374 427 376 428 382 434C… …Z")
  (noteheadBlack "M97 -125C186 -125 295 -43 295 42C… …Z")))
```

- La chiave è il **nome** SMuFL, un simbolo, come in `glyphs` del profilo. Un codepoint non può essere
  chiave: il linguaggio degli schemi ammette solo simboli e stringhe.
- Ci sono **tutti e soli** i glifi del profilo che hanno `bbox`, nello stesso ordine: così funziona anche
  `\smuflGlyph`. Il prototipo invece prende solo l'area privata U+E000–F8FF: il profilo ammette anche
  U+1D100–1D1FF, non perderli.
- Contorno: unità del font, y verso l'alto, coordinate assolute. Comandi `M x y`, `L x y`,
  `C x1 y1 x2 y2 x y`, `Z`; nessuno spazio dopo la lettera, uno spazio fra i numeri. Ogni
  sottotracciato comincia con `M` e finisce con `Z`.
- Le curve quadratiche (TrueType) diventano cubiche: lo stencil `path` non ne ha altre.
- Numeri canonici come in `sexpr.format_number`, al massimo 3 decimali.
- Stesso ingresso, stessi byte.

Schema: `adapter/ly/smufl/outlines-schema-1.scm`, nello stesso linguaggio di `profile-schema-1.scm`. Questo
è stato **provato** con i lettori attuali, Python e Scheme, e i tre font:

```scheme
(smufl-outlines-schema
 (format 1 0)
 (limits (bytes 8388608) (depth 4) (nodes 16384) (list-length 4096)
  (string-length 65536) (symbol-length 64) (integer-digits 9) (fraction-digits 4))
 (patterns
  (name (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") (length 1 64))
  (sha256 (chars "0123456789abcdef") (length 64 64))
  (text (chars any) (length 1 256))
  (path (chars "MLCZ0123456789.- ") (length 1 65536)))
 (enums)
 (records
  (smufl-outlines
   (format required (args (integer 0 9999) (integer 0 9999)))
   (generator required (args (string text)))
   (font required (args) (rest fields font))
   (glyphs required (args) (rest entries glyph 4000)))
  (font
   (sha256 required (args (string sha256)))
   (size required (args (integer 1 33554432)))
   (units-per-em required (args (integer 16 16384)))))
 (entries (glyph (key (symbol name)) (args (string path)))))
```

| Font | Glifi | Byte | Contorno più lungo | Lettura e verifica in Scheme |
|---|---|---|---|---|
| Bravura | 2899 | 1 652 003 | 5677 caratteri | 0,13 s |
| Leland | 438 | 276 379 | 4902 | 0,02 s |
| Petaluma | 1336 | 1 235 677 | 5951 | 0,08 s |

La testa dello schema va aggiunta a `ROOTS` in `src/smufl_core/profile.py` **e** a `smufl-profile:roots` in
`adapter/ly/smufl/profile.scm`.

### 4.2 Core Python

- Un modulo nuovo (per esempio `smufl_core.outlinefile`) con `generate(entry, catalog) -> bytes`, sul modello
  di `profile.generate`: scrive, poi verifica con lo schema prima di restituire. Riusa `profile.dumps`.
- Contorni da **`Metrics.contours(gid)`** (`fontmetrics.py`), con `metrics.file.cmap[codepoint]`. Non da
  `outline.Glyf` direttamente, come fa il prototipo: `Metrics` applica lo spostamento di `hmtx` dei font
  TrueType, il limite di lavoro per font e gli errori come diagnostica.
- Comando `python3 -m smufl_core outlines FONT --metadata FILE -o FILE`, gemello di `profile`
  (`__main__.py`, `cmd_profile`); scrittura con `build.write_atomic`. `profile-check` deve accettare anche
  questi file, oppure un comando gemello.

### 4.3 Adapter

Punti da cambiare in `adapter/ly/smufl/adapter.scm`:

| Procedura | Oggi | Dopo |
|---|---|---|
| `smufl::load-font` | con `svg` e `refuse` rifiuta subito | con `svg` e `refuse` legge prima il profilo, poi i contorni; se ci sono e sono validi carica il font, altrimenti rifiuta |
| `smufl::draw-new` | stencil di Pango con riquadro del profilo | se il font ha contorni, lo stesso stencil diventa il profilo di un `path` |

Regole:

1. **Quando.** Solo con `(eq? (ly:get-option 'backend) 'svg)` e `svg-text` uguale a `refuse`. Con `keep` si ha
   sempre il testo, anche se i contorni ci sono. Con ogni altro backend il file non si cerca nemmeno.
2. **Validità.** Lettore ristretto di `profile.scm`, mai `read`. Poi: `sha256`, `size` e `units-per-em` uguali a
   quelli del profilo; un contorno per ogni glifo del profilo con `bbox`. Non serve calcolare hash in
   Scheme: si confrontano due testi già letti.
3. **Rifiuto.** File assente o non valido: `smufl::give-up`, come oggi (rispetta `fallback error`). Il testo
   comincia come ora, `the svg backend does not put the glyphs of …`, perché `tools/output_check.py`
   (`REFUSAL`) e i test lo cercano; poi dice come generare il file. Un file presente ma non valido dà
   anche codice e punto.
4. **Disegno.** Con `em` ed `upem` già noti, y verso l'alto (è il backend a rovesciarla):

   ```scheme
   (ly:stencil-outline
     (ly:make-stencil (list 'path 0 commands 'round 'round #t) x-extent y-extent)
     pango-stencil)          ; quello di oggi: dà riquadro e skyline
   ```

   `commands` è una lista piatta: `moveto x y`, `lineto x y`, `curveto x1 y1 x2 y2 x y`, `closepath`, con le
   coordinate moltiplicate per `em / units-per-em`. Riferimento funzionante:
   `svg-proto-convert` in `experiments/svg.01/proto.ily`.
5. **Interpretazione pigra.** Alla lettura si controllano solo caratteri e lunghezza (schema). La stringa si
   traduce al primo uso del glifo; `smufl::draw` ha già la memoria. Una stringa di forma sbagliata
   (operandi mancanti, `C` prima di `M`, numero non canonico) **non** deve causare un'eccezione: usa la
   via già esistente in `smufl::draw-new` per un font inutilizzabile (avviso una volta, Emmentaler da lì in
   poi, errore con `fallback error`). Per i numeri c'è `smufl-profile:number`.

### 4.4 Trappole già note

- **M7.** `smufl.ily` compila `profile.scm` e `adapter.scm` in memoria a ogni avvio, per ogni formato. Il
  margine sulla soglia è di 1–2 punti. Metti il codice nuovo in un file separato, letto e compilato
  solo con il backend `svg`, e tieni minimo ciò che aggiungi ad `adapter.scm`.
- **Font già caricato.** `smufl::load-font` ricorda i font con la chiave `(file profilo fallback)`: aggiungi il
  modo di disegno, o un caricamento con `keep` passa il suo testo a uno successivo con `refuse`.
- **Ordine in `load-font`.** Il record non conserva `sha256` né `units-per-em` del profilo: confrontali con i
  contorni lì, prima di costruirlo. Chiama `ly:font-config-add-font` solo dopo che i contorni sono
  risultati validi, così un rifiuto non lascia tracce nel documento. Cerca il file accanto al
  percorso già risolto del profilo.
- **Record del font.** `smufl-font?` pretende un vettore di 6 elementi. Se ne aggiungi uno, cambia anche
  quel controllo e il commento.
- **Il riferimento geometrico è `svg-text keep`.** Con i contorni lo stencil non contiene più
  `glyph-string`: le sonde dei `tools/*_check.py` e `truth.ily` non vedono quei glifi. Misura il layout con
  `keep` e confronta con quello il file con i contorni.
- **`-dno-point-and-click`.** `adapter_check.compile_` lo passa sempre. Per i link aggiungi
  `-dpoint-and-click` in `args`: provato, prevale.
- **Commenti `.ily`.** Dopo una `#(define …)` di primo livello un `; commento` è un errore di sintassi:
  usa righe `%%`.
- **Font nel sistema.** Bravura, Leland e Petaluma possono essere installati: un `<text>` rimasto
  sembrerebbe giusto a video. Cerca i codepoint privati nel file, non guardare solo l'immagine.
- **Skyline.** Senza `ly:stencil-outline` le distanze cambiano, e con esse le correzioni della fase 06.
- `ly:cairo-output-stencil`, i font SVG e `named-glyph` sono vie già provate e scartate.

## 5. Test e verifiche

**Test automatici**, con i font sintetici (la CI non ha i font fissati). Costruttori già pronti:
`tests/test_font_metrics.py` `font(…)` (TrueType e CFF, anche glifi composti e `bearings` per `hmtx`) e
`LilyPondTest.make_font` in `tests/test_adapter.py`.

- Core: contorni CFF e TrueType, composito, `hmtx` spostato, quadratiche → cubiche con lo stesso
  riquadro, uscita deterministica, limiti, comando.
- File ostili (troncato, enorme, radice sbagliata, glifo doppio, carattere vietato, altro font, glifo
  mancante, sintassi sbagliata nella stringa): stesso verdetto in Python e in Scheme dove il controllo è
  dello schema.
- Adapter: contorni presenti, assenti, non validi, `keep`, `fallback error`, due font, `\smuflGlyph`, più
  file in un processo, link, `output-attributes`, altri backend invariati.
- `test_svg_backend_is_refused_unless_asked_for_text` deve restare vero senza file di contorni.

**Misure**, con i tre font e le due versioni:

1. Aggiungi a `experiments/svg.01/proto.py` una variante, per esempio `adapter`: profilo e contorni nella
   stessa cartella, impostazioni **senza** `proto.ily` e senza `svg-text keep`. `build` la compila accanto a
   `text`; `inspect_svg.py geometry` e `structure` la misurano da sole una volta aggiunta a `VARIANTS`.
2. `cases.py same_layout`: aggiungi la variante al ciclo.
3. `bench.py`: aggiungi la variante, da solo e a macchina scarica.
4. `tools/output_check.py`: un formato `svg-outlines` accanto a `svg` e `svg-text`.

Valori del prototipo `path`, da eguagliare:

| Misura | Valore |
|---|---|
| glifi mancanti; oltre 0,001 spazi | 0; 0 su 2684 (massimo 0,00045) |
| resto del file, tolti i glifi | uguale a `text`, byte per byte |
| link e gruppi `output-attributes` nel corpus | 341 e 4, come `text` |
| 9 pagine, 2.27.6 | 5,71 s (`text` 4,01), 7,56 MB, 626 kB gzip |
| 3 pagine, 2.26.0 | 1,59 s (`text` 1,60) |

**Controlli di chiusura**, tutti con exit 0:

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests
python3 tools/adapter_check.py check
python3 tools/output_check.py check
python3 tools/anchor_check.py
python3 tools/collision_check.py
python3 tools/registration_check.py
python3 tools/baseline.py verify
python3 tools/baseline.py verify --with-adapter
python3 tools/profile_corpus.py check --lilypond
python3 tools/profile_cases.py check
python3 -m smufl_core verify
python3 -m smufl_core mapping --check
python3 tools/adapter_check.py bench --repeat 5     # M7: da solo, a macchina scarica
```

Aggiungi una prova da un clone pulito senza `.cache`. M7 al termine di SVG.01, senza modifiche
all'adapter: +23,1 % e +17,5 % (2.26.0), +24,4 % e +23,3 % (2.27.6). È rumorosa: ripetila e riporta
ogni valore.

## 6. Criteri di accettazione

- [ ] `--svg` con contorni: nessun codepoint privato, nessun riferimento esterno; tre font, due versioni.
- [ ] Scarto di ogni glifo ≤ 0,001 spazi dal layout; 0 glifi mancanti; CFF e TrueType.
- [ ] Tolti i glifi musicali, il file è uguale a quello con `svg-text keep`.
- [ ] Stesso numero di link di `svg-text keep`; `output-attributes` conservati.
- [ ] Senza il file di contorni: SVG identico a oggi, byte per byte; avviso con il rimedio.
- [ ] File ostile, troncato, enorme o di un altro font: rifiutato con un codice, mai un'eccezione.
- [ ] PDF, PostScript, PNG e Cairo invariati; font spento: byte per byte uguale a LilyPond.
- [ ] Tempo con il backend `svg` misurato con `bench.py`; non peggiore del prototipo.
- [ ] Test esistenti verdi; M7 misurata e ≤ 25 %; nessuna dipendenza nuova.

Se un criterio non è verificabile o non è soddisfatto: PARTIAL o BLOCKED, con il motivo esatto.

## 7. Documenti da aggiornare

- `contract/svg.02-implementazione.md`: che cosa fa, formato del file, misure, limiti.
- `contract/05.03-output.md`: tabella dei formati e sezione sul backend `svg`; i passi per l'utente.
- ADR-0012 e ADR-0016: stato «implementato». Intestazione di `smufl.ily`: i commenti su SVG.
- `experiments/svg.01/README.md`: la variante nuova. `ROADMAP.md`: riga di SVG.02.
- `phase-log.md`: secondo il protocollo di chiusura di AGENT_CONTRACT.

## 8. Consegna

Riepilogo verificabile: stato, branch e commit, file cambiati, comandi ed exit code, tabella dei criteri,
misure accanto a quelle del prototipo, rischi, ciò che non è stato provato. Poi **fermati**: SVG.03, push e
merge richiedono un'autorizzazione esplicita. I criteri di SVG.03 e GATE-SVG sono in
[svg.01-architecture](../../contract/svg.01-architecture.md).
