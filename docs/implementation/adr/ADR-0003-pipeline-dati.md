# ADR-0003 — Pipeline dei dati e contratto dati versionato

Stato: accettato (GATE-04, 2026-12-21: riserve del GATE-01 chiuse, formato 1 stabile; vedi "Esito del GATE-04"). Accettato con riserve al GATE-01 (2026-12-14). Proposto in 01.03.

## Contesto e vincoli

Servono tre fonti: il registro SMuFL (nomi, codepoint, classi, intervalli), i
metadata del font scelto dall'utente (bbox, ancore, `engravingDefaults`), e il
mapping dai nomi LilyPond ai nomi SMuFL. Il contratto vieta di duplicare il
parser o il mapping tra adapter e nativo e di valutare input come codice; chiede
di fissare SMuFL 1.4 per revisione e hash e di limitare dimensioni e profondità
del JSON.

## Evidenze

- SMuFL 1.4: tag `v1.4` di `w3c-cg/smufl`, commit
  `753f551ca6f96bf24ba38aa2d8a317e706238c51` (2021-03-19, "Final Community
  Report"). `glyphnames.json` 2932 voci, `classes.json` 85, `ranges.json` 131;
  SHA-256 in `data/smufl/pins.json`. Licenza: W3C Community Final Specification
  Agreement. **[O]**
- Metadata reali deviano dalla specifica: `fontVersion` è numero in Bravura e
  Petaluma, stringa in Leland (`"0.80"`) ed Ekmelos (`"2.61"`). Solo Bravura ha
  `glyphAdvanceWidths`. **[O]**
- Guile in LilyPond 2.26.0/2.27.6 ha `read-eval?` disattivato: `#.` nel dato
  produce un errore di lettura, non un'esecuzione. **[O]** spike `hostile-readeval`.
- LilyPond richiede Python 3.10–3.99 per la build (`configure.ac:71`
  `STEPMAKE_PYTHON(REQUIRED, 3.10, 3.99)`) e i binari ufficiali macOS 2.26.0 e
  2.27.6 includono `libexec/python3.14`. **[O]** Linux/Windows: **[I]** da
  verificare in fase 02.
- LilyPond stesso valuta come codice le tabelle `LILC`/`LILY` dei font
  (`load_scheme_table` → `scm_eval_string`, 01.02).

## Alternative

| | Alternativa | Contro principali |
|---|---|---|
| 1 | Parser JSON in Scheme a runtime (come Esmuflily) | secondo parser da scrivere in C++ per il nativo; limiti difficili in Scheme; costo a ogni compilazione |
| 2 | Parser JSON in C++ in LilyPond, usato anche dall'adapter | l'adapter non può usarlo su LilyPond non modificato; nuova dipendenza o parser a mano upstream |
| 3 | Generare codice Scheme da valutare (tabelle `ekmd-*.scm`) | è `eval` di dati derivati da input non fidati |
| 4 | Formato binario/tabella OTF personalizzata | richiede strumenti di font; illeggibile in revisione |
| **5** | **Generatore unico offline → profilo S-expression di soli dati, letto con `read`** | serve un passo di generazione per ogni font nuovo |

## Decisione

**5.** Pipeline:

```
SMuFL 1.4 (pin+hash) ─┐
metadata del font ────┼─▶ smufl_core (Python, stdlib) ─▶ <font>.smufl.scm   profilo, formato 1
mapping (data/mapping)┘   validazione e normalizzazione ─▶ mapping.smufl.scm
                                                              │
                  adapter: (read port) + validazione  ◀───────┤
                  nativo:  scm_read + stessa validazione ◀────┘ (C++, fase 09)
```

- **Un solo parser JSON** (Python, `json` della libreria standard) e **un solo
  normalizzatore**. Adapter e nativo leggono lo stesso formato con il lettore di
  Guile, già presente in LilyPond: nessun nuovo parser, nessuna dipendenza.
- **Formato profilo v1**: S-expression `(smufl-profile (format 1) …)` con
  `smufl-version`, `font-name`, `font-version`, hash delle sorgenti, versione
  del generatore, `engraving-defaults`, `glyphs` (`nome codepoint (bbox x0 y0 x1
  y1) (ancora x y)…`), `missing`. Unità: staff space. Numeri finiti, decimali con
  al più 4 cifre, ordine deterministico. Solo liste, simboli, stringhe, numeri.
- **Versioning**: `format` intero. I consumatori rifiutano un formato maggiore di
  quello che conoscono; campi nuovi sono additivi entro lo stesso formato; un
  cambio incompatibile incrementa `format` con ADR.
- **Limiti (generatore)**: file ≤ 16 MiB, profondità ≤ 8, niente
  `NaN`/`Infinity`, coordinate |v| ≤ 64 sp, codepoint in PUA (U+E000–F8FF) o in
  Musical Symbols (U+1D100–1D1FF), nomi `[A-Za-z][A-Za-z0-9]{0,63}`,
  `fontName` senza virgolette né backslash. **(Consumatori)**: file ≤ 4 MiB, un
  solo datum, validazione completa prima dell'uso; profilo invalido = adapter
  disattivato per quella partitura, mai uso parziale.
- **Percorsi**: il profilo è indicato esplicitamente dall'utente; nessuna ricerca
  implicita, nessun download, nessuna scrittura accanto ai dati (diversamente da
  Esmuflily). Il generatore scrive solo nel file di output richiesto.
- **Presenza dei glifi**: nel profilo un glifo è presente se ha bbox nei
  metadata; la verifica contro la cmap del file OTF è compito del font loader
  (fase 04), senza nuove dipendenze (FreeType via LilyPond o lettura della
  tabella `cmap` con la libreria standard: da decidere in fase 04 con ADR).

## Impatto

- Utente: un comando una tantum per font (`python3 -m smufl_core profile …`),
  eseguibile con il Python incluso in LilyPond. Si valuterà in fase 05 se
  distribuire profili pregenerati per i font OFL più comuni (licenza dei
  metadata da verificare per ciascuno).
- Sicurezza: nessun `eval` nel percorso dei dati; il nativo non introduce tabelle
  valutate come codice.
- Compatibilità: il formato è indipendente dalla versione di LilyPond.

## Riserve del GATE-01

La revisione tecnica accetta la pipeline con due riserve, da sciogliere con test
prima che il formato v1 sia dichiarato stabile (fine fase 04):

1. **Validazione strutturale delle S-expression.** Lo spike valida solo i campi che
   usa. Il consumatore definitivo deve avere uno schema completo del formato v1
   (campi ammessi, obbligatori, tipi, arità, duplicati, ordine irrilevante o no),
   rifiutare campi sconosciuti dove il formato non li dichiara estensibili, e
   applicare la stessa validazione nell'adapter e nel nativo (una sola specifica,
   test condivisi sul corpus ostile).
2. **Limiti di risorse alla lettura.** Oggi c'è solo il limite di dimensione del
   file (4 MiB). Mancano limiti sulla profondità di annidamento, sul numero di
   nodi e di glifi, sulla lunghezza di stringhe e simboli, sulla grandezza dei
   numeri (bignum, razionali) e sul costo del `read` di Guile stesso (ricorsione
   su liste profonde, interning dei simboli). Questi limiti vanno definiti,
   misurati con input ostili e applicati prima o durante la lettura, non solo
   dopo. Va anche verificato che nessun codice carichi estensioni del lettore
   (`read-hash-extend`) o riattivi `read-eval?`.

Finché le riserve sono aperte, il formato v1 resta **provvisorio** e i profili non
vanno considerati input sicuri da fonti arbitrarie.

## Correzioni da evidenze del task 02.01

Non cambiano la decisione; correggono due presupposti smentiti dai dati **[O]**:

1. **Nomi.** Il vincolo `[A-Za-z][A-Za-z0-9]{0,63}` è errato: SMuFL 1.4 ha glifi
   che iniziano con una cifra (`4stringTabClef`, `6stringTabClef`), classi con
   `_` (`tf_ornaments`) e un intervallo con lettera non ASCII (`kodályHandSigns`).
   Vale ora: glifi `[A-Za-z0-9]{1,64}`; classi e intervalli 1–64 caratteri `\w`
   Unicode. Il formato profilo v1 dovrà rappresentare questi nomi (simboli Scheme
   che iniziano con una cifra, o stringhe): da fissare in 02.03/fase 04.
2. **Python di LilyPond.** Il Python 3.14.3 incluso nei binari macOS 2.26.0 e
   2.27.6 **non ha il modulo `unicodedata`**. Il core non lo usa e un test esegue
   la build con quegli interpreti; altri moduli della libreria standard potrebbero
   mancare: ogni import nuovo va provato con il Python incluso.

3. **Limite delle coordinate (task 02.02).** |v| ≤ 64 sp è sotto i font reali:
   Ekmelos ha graffe con bbox fino a 80,032 sp. Il generatore usa ora |v| ≤ 256 sp,
   resta un limite finito; i consumatori del profilo lo applicano uguale.
4. **Nomi di produzione (task 02.02).** Petaluma usa chiavi con punto
   (`csymMinorSmall.minorsmall`): non sono nomi SMuFL e non entrano nel profilo
   (avviso, voce esclusa), ma non rendono invalido il font.

Dettagli in [02.01-registro](../contract/02.01-registro.md) e
[02.02-parser](../contract/02.02-parser.md).

## Integrazione del task 02.03 (IR)

Non cambia la decisione; ne precisa la pipeline **[O]**:

```
SMuFL 1.4 + metadata ─▶ registro + parser (02.01–02.02) ─▶ IR smufl-ir 1.0 ─▶ profilo (fase 04)
                                    ▲                          │
                                    └──── rilettura IR ────────┘  (stesse regole, forma normale)
```

1. Tra parser e profilo c'è un **IR versionato** (catalogo e font, provenienza per
   campo, `formatVersion = [major, minor]`, migrazioni esplicite). Il profilo sarà
   una proiezione deterministica dell'IR: nessuna regola sui metadata fuori dal core.
2. **Valutazione C++/Scheme**: scartati parser duplicati, codice generato con le
   regole e tabelle compilate per font. Confermato il profilo di soli dati letto
   con `read`; la validazione del profilo nel consumatore va scritta una volta in
   Scheme guidata da uno schema esportato come dato, e il nativo la richiama via
   Guile (indicazione per la riserva 1; da decidere in fase 04).
3. Versioning del profilo (`format` intero) e dell'IR (`[major, minor]`) restano
   distinti: l'IR è interno al core, il profilo è l'interfaccia con LilyPond.

Dettagli in [02.03-ir](../contract/02.03-ir.md).

## Esito del GATE-04

Le due riserve sono chiuse ([gate-04-profilo](../contract/gate-04-profilo.md)); la
decisione **5** resta, con tre precisazioni dalle evidenze **[O]**:

1. **Validazione strutturale.** Lo schema completo del formato 1 è un file di dati,
   `adapter/ly/smufl/profile-schema-1.scm` (campi ammessi e obbligatori, tipi, arità,
   duplicati, ordine irrilevante, chiusura ed estensibilità per versione minore), interpretato
   dal core (`smufl_core.profile`) e dal lettore Scheme (`adapter/ly/smufl/profile.scm`), che
   il nativo chiamerà via Guile. Un corpus di 152 casi, ostili e validi, dà gli stessi verdetti
   e gli stessi dati nel core e in LilyPond 2.26.0 e 2.27.6, con la locale C e con una UTF-8.
2. **Limiti alla lettura.** Byte, profondità, nodi, lunghezza di liste, stringhe e atomi,
   cifre dei numeri: definiti nello schema, controllati durante la lettura, misurati con input
   ostili (caso peggiore circa 2 s in Guile). Limite del file per il consumatore da 4 MiB a
   1 MiB, nodi 131 072: Bravura usa meno di un quarto di ciascuno.
3. **`read` sostituito.** Il profilo non è letto con il `read` di Guile ma con un lettore
   ristretto in Scheme, iterativo: il `read` di Guile non si può limitare prima o durante la
   lettura (profondità, bignum, interning), ha opzioni globali (in LilyPond `square-brackets`
   e `positions` sono attive) e su un token come `1e999` `string->number` solleva un'eccezione.
   La grammatica non ha `#`, quindi `read-eval?` e `read-hash-extend` non possono avere
   effetto; un test verifica che nessun codice del repository li tocchi. Resta valido il
   principio della decisione: un solo parser JSON, dati e mai codice, nessuna dipendenza
   nuova.

Altri cambi del formato rispetto alla bozza sopra: `(format MAJOR MINOR)`; `missing`
eliminato; `advance` e `bbox` misurati sul file del font (ADR-0008), che diventa obbligatorio
per generare un profilo; identità del font e del catalogo nel profilo.

## Test e criteri di revisione

Spike: generazione deterministica, input ostili rifiutati, profili letti su
2.26.0/2.27.6 (`tests/test_spike.py`). In fase 02: fuzz/property test del
generatore, corpus `corpus/hostile/`, test di round-trip formato v1. Rivedere se
upstream rifiuta un passo di generazione in Python.
