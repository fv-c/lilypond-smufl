# GATE-04 — Profilo SMuFL, formato 1

Stato: implementato nel task straordinario GATE-04. Chiude le due riserve di
[ADR-0003](../adr/ADR-0003-pipeline-dati.md) ("Riserve del GATE-01"): una sola specifica
completa del formato, applicata uguale dal core e dal lettore Scheme dell'adapter (e, via
Guile, dal nativo), e limiti di risorse applicati **durante** la lettura. Il formato 1 è
dichiarato stabile.

## File

| Percorso | Ruolo |
|---|---|
| `adapter/ly/smufl/profile-schema-1.scm` | **la specifica**: limiti, pattern, enumerazioni, record, voci; dato, mai valutato |
| `adapter/ly/smufl/profile.scm` | lettore e validatore Scheme (Guile di base, nessun `read`, nessun `eval`) |
| `src/smufl_core/sexpr.py` | lettore limitato e scrittura canonica della grammatica ristretta |
| `src/smufl_core/profile.py` | interprete dello schema, validazione, generazione da font e metadata |
| `src/smufl_core/__main__.py` | comandi `profile` e `profile-check` |
| `corpus/hostile/profile/` | 132 casi con il verdetto atteso (`expected.json`) |
| `tools/profile_cases.py` | scrive il corpus (`write`) o lo confronta byte per byte (`check`) |
| `tools/profile_corpus.py` | esegue il corpus, più 20 casi grandi, nel core e in LilyPond; benchmark |
| `tests/test_profile.py` | 28 test; `LilyPondTest` richiede i binari fissati |

```
python3 -m smufl_core profile FONT.otf --metadata METADATA.json [--allow-version-mismatch] -o FONT.smufl.scm
python3 -m smufl_core profile-check FONT.smufl.scm
python3 tools/profile_corpus.py check [--lilypond] | compare FILE… [--lilypond] | bench FILE…
python3 tools/profile_cases.py check | write
```

Uscite come il resto del core: 0 successo, 1 input rifiutato, 2 errore d'uso. Rispetto a
[01.03](01.03-contratto.md) §1 il file del font è obbligatorio: le misure vengono dal font
(ADR-0008), non dai metadata.

## Grammatica

Byte, non caratteri: tutto ciò che non è ASCII stampabile, spazio o a capo è un errore.

```
datum   = list | string | number | symbol           un solo datum per file
list    = "(" { spazio | commento | datum } ")"
string  = '"' { ASCII stampabile tranne '"' e '\' } '"'          nessun escape
number  = ["-"] ("0" | [1-9][0-9]*) ["." [0-9]* [1-9]]           solo forma canonica, non "-0"
symbol  = [A-Za-z0-9] [A-Za-z0-9-]*                               se non è un numero
spazio  = " " | a capo          commento = ";" { ASCII stampabile } (a capo | fine)
```

Non esistono `#` (quindi né `#.`, né `#t`, né vettori, caratteri, commenti di blocco o di
datum, prefissi di base), apici, quasiquote, virgole, parentesi quadre o graffe, `|`, `:`
(parole chiave), `+`, `/` (razionali), esponenti, tab, ritorni a capo `\r`. Un token fatto
solo di cifre, punti e meno è un numero o è `bad-number`; uno con lettere è un simbolo, ma
non può contenere punti né iniziare con `-` (`bad-token`): `1e5` è il simbolo `1e5`, che
nessun campo numerico accetta.

## Limiti

Letti dallo schema; controllati mentre si legge, prima di costruire il valore.

| Limite | Valore | Profili reali (max) | Codice |
|---|---|---|---|
| byte del file | 1 048 576 | Bravura 243 143 | `file-too-large`, prima di ogni altro controllo |
| profondità | 8 | 5 | `too-deep`, sulla parentesi che la supera |
| nodi (liste e atomi) | 131 072 | Bravura 40 366 | `too-many-nodes` |
| elementi di una lista, testa compresa | 4 096 | 2 900 | `list-too-long` |
| caratteri di una stringa | 256 | 64 (gli SHA-256) | `string-too-long` |
| caratteri di un atomo (simbolo o numero) | 64 | 44 (`accidentalFilledReversedFlatAndFlatArrowDown`) | `token-too-long` |
| cifre intere / decimali | 9 / 4 | 6 / 4 | `bad-number` |
| glifi | 4 000 | 2 899 | `too-many-entries` |

Il primo problema nell'ordine del file è l'errore; l'offset è il byte dove iniziano il token
o il byte colpevoli. Lo schema stesso si legge con limiti fissi nel codice (64 KiB, 4 096
nodi), uguali nei due linguaggi (`test_scheme_reads_the_schema_with_the_same_limits`).

Bravura, il font SMuFL più completo (2 899 dei 2 932 glifi del registro), occupa meno di un
quarto di ogni limite. I limiti di ADR-0003 per il consumatore erano 4 MiB e nessun limite
sui nodi: ridotti dopo le misure sotto.

## Schema

Il file dello schema dichiara, come dati:

- `patterns`: caratteri ammessi e lunghezza (`name`, `sha256`, `text`);
- `enums`: `outlines`, `versions`, le 29 chiavi numeriche di `engravingDefaults` e i 22
  anchor di SMuFL 1.4 (uguali a quelli del parser di 02.02, verificato da un test);
- `records`: campi `(CHIAVE required|optional (args TIPO …) [(rest fields RECORD)]
  [(rest entries VOCE MAX)] [(ordered I J) …])`;
- `entries`: voci `(NOME (key TIPO) (args TIPO …) [(rest fields RECORD)])`, la cui prima
  posizione è una chiave e non un nome di campo (glifi, anchor, default).

Tipi: `(integer MIN MAX)`, `(integer-in (MIN MAX) …)`, `(real MIN MAX)` (interi o decimali),
`(string PATTERN)`, `(symbol PATTERN)`, `(symbol-of ENUM)`. Stringhe e simboli non sono
intercambiabili.

### Contenuto del formato 1.0

```
(smufl-profile
 (format 1 0)
 (smufl-version "1.4")
 (generator "smufl_core 0.2.0")
 (catalog (glyphnames SHA) (classes SHA) (ranges SHA))
 (font (family "Bravura") (version "Version 1.482") (sha256 SHA) (size 889228) (units-per-em 1000) (outlines cff))
 (metadata (font-name "Bravura") (font-version "1.482") (sha256 SHA) (versions equal))
 (engraving-defaults (arrowShaftThickness 0.16) …)
 (glyphs
  (noteheadBlack 57508 (advance 1.18) (bbox 0 -0.5 1.18 0.5) (anchors (cutOutNW 0.208 0.3) …))
  …))
```

Unità: staff space, y in alto (ADR-0008). Un glifo è presente se è nel registro SMuFL e il
font lo può stampare (`FontView.problem` è `None`, lo stesso criterio dei report di copertura
di 03.03): stesso insieme di glifi e stessi codepoint dei report, verificato su Bravura, Leland
e Petaluma. `advance` e `bbox` (l'inchiostro esatto; assente se il glifo è vuoto) vengono dal
file del font; `anchors` ed `engraving-defaults` dai metadata, solo le chiavi note di SMuFL
1.4. Glifi opzionali, `textFontFamily`, estensioni e anchor sconosciuti non entrano. Testo
canonico: una riga per campo e per voce, glifi per codepoint, voci per nome.

Rispetto alla bozza di ADR-0003: `format` diventa `(format MAJOR MINOR)`; sparisce `missing`
(assente = non stampabile); entrano l'identità del file del font e del catalogo e
l'avanzamento; il `bbox` misura il font, non i metadata.

### Versioni

Un lettore rifiuta un `MAJOR` diverso dal suo (`unknown-format`). Un `MINOR` maggiore del suo
rende *aperti* record e voci enumerate: campi e chiavi sconosciuti si saltano, e solo quelli;
i campi noti si validano per intero, i duplicati restano errori. Con un `MINOR` uguale o
minore tutto è chiuso: un campo sconosciuto è `unknown-field`. Così un campo nuovo è additivo
(minor), un cambio incompatibile cambia il major con ADR, come ADR-0003 chiedeva.

### Ordine dei controlli ed errori

1. radice: lista con testa `smufl-profile` (`wrong-root`);
2. il primo campo `format`: presente (`missing-field`), due interi non negativi
   (`wrong-type`), major uguale (`unknown-format`);
3. record, nell'ordine del file: ogni elemento è un campo (`not-a-field`), nessuna chiave
   due volte (`duplicate-field`), nessuna sconosciuta se chiuso (`unknown-field`), poi il
   campo; alla fine le chiavi obbligatorie mancanti, nell'ordine dello schema
   (`missing-field`);
4. campo o voce: numero di valori (`wrong-arity`), ogni valore (`wrong-type`,
   `out-of-range`, `bad-value`), ordinamenti (`out-of-order`), poi il resto: campi di un
   record o voci (`too-many-entries`; ogni voce una lista con testa simbolo,
   `not-an-entry`; chiave valida, `unknown-entry` o `bad-value`; non ripetuta,
   `duplicate-entry`).

`where` è il percorso delle chiavi, per esempio `glyphs/noteheadBlack/bbox`. Il primo
errore è il verdetto; non si usa mai una parte di un profilo invalido.

## Lettore Scheme

```scheme
(load ".../adapter/ly/smufl/profile.scm")
(define schema (smufl-profile:load-schema ".../profile-schema-1.scm"))
(smufl-profile:load "bravura.smufl.scm" schema)   ; (ok . DATUM) | (error CODE WHERE)
```

Il file si apre in binario (porta Latin-1, un carattere per byte, mai decodificato come
UTF-8), se ne leggono al più `bytes + 1` byte e lo si analizza con un ciclo iterativo: lo
stack è una lista, nessuna ricorsione sulla profondità del dato. **Il `read` di Guile non è
mai chiamato su un profilo**, quindi nessuna opzione del lettore (in LilyPond 2.26.0 e 2.27.6
`read-options` dà `square-brackets keywords #f positions`), nessuna `read-hash-extend` e
nessun `read-eval?` hanno effetto. `string->number` riceve solo token già verificati
canonici e corti: su `"1e999"` Guile 3.0.11 solleva un'eccezione. Gli errori del file system
diventano `unreadable-file`; un difetto del codice o dello schema non viene nascosto.

Solo procedure di base di Guile: niente SRFI-1, moduli, espressioni regolari. Il nativo (fase
09) chiamerà le stesse procedure via Guile invece di riscriverle in C++, come previsto in
ADR-0003 (integrazione 02.03); finché la build da sorgente è bloccata non è provato.

## Verifiche

**Corpus condiviso.** 132 casi versionati e 20 grandi costruiti dallo strumento: 152
verdetti attesi scritti dalla specifica (offset trovati cercando il byte colpevole nel testo,
non chiesti ai lettori). Core Python, LilyPond 2.26.0 e 2.27.6, queste ultime con la locale `C` e con
`en_US.UTF-8`, danno tutti i 152 verdetti attesi; sui casi validi i dati letti sono identici (confronto di un dump in cui un reale è il
valore per 10 000 arrotondato). I tre profili reali di Bravura, Leland e Petaluma sono letti
uguali dai tre lettori. Due casi eseguirebbero `touch PWNED` se valutati: lo strumento
fallisce se il file compare. La seconda locale serve: con una porta di testo Guile, in UTF-8,
salta in silenzio un BOM e accetterebbe un file che il core rifiuta (mutazione colta solo così).

**Costi** (Apple M3 Max, LilyPond darwin-x86_64 sotto Rosetta, Guile 3.0.11; per caso, dopo
un `gc`; crescita di `heap-size`):

| Input | 2.26.0 | 2.27.6 |
|---|---|---|
| profilo di Bravura (243 KB, 2 899 glifi) | 614 ms | 628 ms |
| profilo di Petaluma / Leland | 306 / 93 ms | 300 / 89 ms |
| 4 000 glifi (limite) | 286 ms | 318 ms |
| 131 072 simboli distinti (limite dei nodi) | 1 951 ms, +48 MiB | 1 822 ms, +48 MiB |
| 131 072 nodi, oltre il limite | 1 090 ms | 1 308 ms |
| 1 MiB di commento | 723 ms | 764 ms |
| 1 000 000 di parentesi aperte | 245 ms (`too-deep` all'offset 8) | 263 ms |
| file oltre 1 MiB | 270 ms (solo lettura) | 284 ms |

Il caso peggiore è circa 2 s: il costo è limitato, non piccolo. L'interning dei simboli è
limitato dai nodi (al più 131 072 simboli da 64 caratteri). Con i limiti iniziali di
ADR-0003 (4 MiB, 262 144 nodi) il peggiore era 4,1 s: per questo i limiti sono scesi.

**Mutazioni.** Vedi la voce GATE-04 del registro.

**Aggiornamento 05.01.** Il lettore cerca i token con le funzioni di stringa di Guile invece
che carattere per carattere e l'adapter lo compila in memoria: il profilo di Bravura si carica
in circa 0,05 s invece di 0,6 s. Stessi 152 verdetti. La tabella sopra resta quella del GATE-04.

## Limiti noti

- Leggere il profilo di Bravura costa circa 0,6 s a compilazione con il codice interpretato:
  la fase 05 misuri se serve compilarlo o conservarlo tra le partiture.
- Il formato del file di mapping che l'adapter caricherà (`mapping.smufl.scm`, ADR-0003) non
  è definito qui: userà questa grammatica e questo lettore, con un proprio schema, in fase 05.
- Distribuzione dello schema e del lettore con l'adapter: in fase 05. Oggi il core li cerca
  in `adapter/ly/smufl/` nel repository.
- Provato solo con i binari macOS; il lettore non dipende dalla piattaforma, ma Linux e
  Windows con LilyPond non sono verificati.
