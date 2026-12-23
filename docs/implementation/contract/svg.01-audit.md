# SVG.01 — Audit del SVG

Stato: audit concluso, nessuna modifica all'adapter. Scelta approvata il 2026-12-23:
[ADR-0016](../adr/ADR-0016-svg.md). Architettura e piano: [svg.01-architecture](svg.01-architecture.md).
Confronto delle strategie: [svg.01-decision-matrix](svg.01-decision-matrix.md). Strumenti, prototipi e
misure: [experiments/svg.01](../../../experiments/svg.01/README.md).

![Lo stesso sistema con ogni strategia, in WebKit; per A il font non è installato](svg.01-confronto.png)

## In breve

- Il backend `svg` scrive un glifo SMuFL come **testo**, perché l'adapter lo disegna con Pango e per
  LilyPond quello è testo ordinario. Emmentaler diventa invece un contorno.
- Tutto ciò che serve per scrivere un contorno esiste già in LilyPond come primitiva di stencil
  (`path`) e nel core Python (lettore CFF e TrueType). Manca solo il passaggio dal secondo al primo.
- Il SVG di Cairo è autosufficiente ma **non ha link**: il point-and-click si perde dentro cairo,
  non nel nostro codice. Due di questi file nella stessa pagina HTML si rovinano a vicenda.
- Con i contorni al posto del testo, la posizione degli altri elementi non cambia di un byte.

## 1. Comportamento attuale, riprodotto

Corpus [smoke.ly](../../../corpus/output/smoke.ly), Bravura, LilyPond 2.26.0 e 2.27.6.

| Comando | Esito |
|---|---|
| `--svg` | un avviso ed Emmentaler, come dice ADR-0012 |
| `--svg` con `svg-text keep` | 79 e 73 `<text>` con codepoint privato, nessun `<path>`, 71 link per pagina |
| `--svg` con `fallback error` | la compilazione fallisce |
| `-dbackend=cairo --svg` | 0 testo, 113 e 102 `<use>`, **0 link** |

## 2. Come un glifo arriva al file

```mermaid
flowchart TD
  A["smufl::draw-new<br/>adapter.scm"] -->|"make-char-markup, font-name"| B["Font_interface / Text_interface<br/>text-interface.cc:240"]
  E["glifo Emmentaler<br/>ly:font-get-glyph"] --> E1["(named-glyph FONT NAME)"]
  B -->|"music_string = falso:<br/>non è un font-encoding musicale"| C["Pango_font::text_stencil<br/>pango-font.cc:519"]
  C --> C1["pango_item_string_stencil :345<br/>(glyph-string … gid nome file)"]
  C1 -->|"avvolto, righe 574-583"| D["(utf-8-string DESCR TESTO EXPR)"]
  D --> F["interpret_stencil_expression<br/>stencil-interpret.cc:28"]
  E1 --> F
  F --> G["Paper_outputter::output_scheme :77<br/>stencil-dispatch-alist"]
  F --> K["Cairo_outputter::output<br/>cairo.cc:1453"]
  G -->|utf-8-string :627| H["pango-description-to-text :137<br/>&lt;text font-family='Bravura'&gt;"]
  G -->|named-glyph :507| I["font-smob-to-text :294<br/>emmentaler-N.svg → &lt;path&gt;"]
  G -->|path :511| J["&lt;path&gt;"]
  K -->|"utf-8-string: rifiutato, scende in EXPR"| L["print_glyphs :447<br/>cairo_show_text_glyphs → &lt;use&gt;"]
```

Righe di 2.26.0, commit `3596756b`; i file Scheme sono in `scm/`, quelli C++ in `lily/`.

| Passo | Codice | Che cosa fa |
|---|---|---|
| scelta del backend | `lily.scm:266`, `paper-book.cc:353` | `ps`, `cairo` o `svg`; carica `framework-<backend>` |
| risoluzione del font | Pango e fontconfig; l'adapter registra il file con `ly:font-config-add-font` | il nome della famiglia, non il file |
| identità del glifo | `pango-font.cc:221` `get_glyph_desc` | indice, poi `FT_Get_Glyph_Name`, altrimenti `uniXXXX` |
| stencil | `pango-font.cc:498` | `glyph-string` con posizioni, file e nomi; avvolto in `utf-8-string` se non è musica |
| trasformazioni | `stencil-interpret.cc:28-137` | traslazione, rotazione, scala, colore, `grob-cause`, attributi |
| consegna | `paper-outputter.cc:77`, `output-svg.scm:638` | una procedura Scheme per ogni primitiva |
| scrittura | `output-svg.scm:627` | `<text>`: né font né contorno |
| point-and-click | `output-svg.scm:441` | `<a xlink:href="textedit://…">` attorno al contenuto del grob |
| pagine | `framework-svg.scm:86,115` | un file per pagina |

### Causa

`text_stencil` lascia il `glyph-string` nudo, che il backend sa convertire in contorno, solo se la
stringa è musica **e** il backend è `svg` (`pango-font.cc:574`, `lily.scm:562`). È musica solo ciò
che ha un `font-encoding` musicale (`text-interface.cc:240`): un markup con `font-name` non lo è.
Anche se lo fosse, il backend cercherebbe i contorni in un file `<PostScriptName>.svg`
(`output-svg.scm:284`) che per i font SMuFL non esiste.

Il prototipo `svgfont` dimostra la diagnosi: tolto l'involucro e fornito quel file, il backend non
modificato scrive i contorni.

### Punti di estensione

| Punto | Tipo | Adatto? |
|---|---|---|
| primitiva `path` e `ly:stencil-outline` | Scheme, pubblica | sì: usata dai prototipi `path` |
| `stencil-dispatch-alist` | Scheme, pubblica ma globale | cambierebbe il backend per tutto il processo |
| `<PSname>.svg` nel percorso di ricerca | file | sì, con arrotondamento a 4 decimali della scala (sotto) |
| `ly:cairo-output-stencil` | C++, pubblica | sì, per ottenere contorni; dipende dalla scrittura di cairo |
| contorno di un glifo dato il file | — | **non esiste**: `ly:otf-font-table-data` accetta solo i font di LilyPond |

### Differenze fra 2.26.0 e 2.27.6

`output-svg.scm` di 2.27.6 usa `ly:regex-replace`, tiene in memoria gli elementi già estratti
(molto più veloce) e rende ridefinibile l'indirizzo dei link (`ly:make-point-and-click-uri`). In
`cairo.cc` la pagina SVG ha l'unità in punti. La strada del glifo è la stessa. Le note di versione di
2.27.6 (`changes.tely`) chiamano il backend `svg` *legacy*.

## 3. Cairo

| Aspetto | Osservazione |
|---|---|
| contorni | FreeType, dal file del font: CFF e TrueType provati |
| riuso | `<use>`, un contorno per glifo e dimensione; id `glyph-0-0`, uguali in ogni file |
| geometria | arrotondata a 1/256 di punto: scarto fino a 0,0029 spazi, oltre la tolleranza di 0,001 |
| testo ordinario | contorni: titoli e liriche portabili, ma non selezionabili né cercabili |
| link | nessuno. LilyPond li emette (`cairo.cc:1229`, `CAIRO_TAG_LINK`); la superficie SVG di cairo 1.18.4 li ignora |
| `output-attributes` | non supportati, come dichiarano le note di 2.26 |
| pagina | 2.26.0 scrive 596 × 842 **pixel** (157,7 × 222,8 mm), 2.27.6 punti; il backend `svg` 210 × 297 mm |
| `-dcrop`, `-dpreview` | funzionano, senza link |
| dipendenze | cairo e FreeType sono già obbligatorie in `configure.ac` |

È una **soluzione alternativa con limiti** e un buon riferimento per i contorni; non può essere la
soluzione completa finché cairo non scrive link nel SVG.

## 4. Prototipi

Isolati in `experiments/svg.01`: sostituiscono in memoria una procedura interna dell'adapter, per il
solo documento che li include. L'adapter su disco non cambia.

| Prototipo | Strategia | Come |
|---|---|---|
| `text` | A | `svg-text keep` |
| `font-otf`, `font-sub`, `font-woff` | B | `@font-face` con il font intero, un sottoinsieme OTF, lo stesso in WOFF |
| `svgfont` | C | backend non modificato e un font SVG generato dal core |
| `path` | C | stencil `path` da un file di contorni scritto dal core |
| `path-cairo` | C+E | stencil `path`, contorni chiesti a Cairo durante la compilazione |
| `use` | D | il SVG di `text` riscritto da uno strumento esterno |
| `native-use` | F | backend con una patch Scheme di poche righe, su una copia privata di LilyPond |
| `cairo` | E | backend Cairo |

La build da sorgente resta **BLOCCATA** (`docs/implementation/baseline/logs/source-configure-2.27.6.log`:
mancano `make >= 4.2` e FontForge). Nessun prototipo C++ è quindi stato compilato. La patch di
`native-use` non ne ha bisogno: il backend è Scheme.

### Geometria

[Corpus](../../../corpus/svg/notation.ly) di due pagine, tre font, due versioni: 2684 glifi SMuFL per
variante, confrontati uno a uno con il layout finito. Tolleranza **0,001 spazi**, fissata prima
(commit `9339e2c`) e non cambiata.

| Variante | Mancanti | Oltre la tolleranza | Scarto massimo (spazi) | Pagina A4 |
|---|---|---|---|---|
| `path` | 0 | 0 | 0,00045 | sì |
| `path-cairo` | 0 | 0 | 0,00010 | sì |
| `use` | 0 | 0 | 0,00087 | sì |
| `native-use` | 0 | 0 | 0,00010 | sì |
| `svgfont` | 0 | 282 | 0,031 | sì |
| `cairo` | 0 | 1882 | 0,0029 | no |

- `svgfont` sbaglia per un difetto del backend: la scala del glifo ha 4 decimali
  (`output-svg.scm:235`). Colpisce **anche Emmentaler** oggi, senza adapter: fino a 0,012 spazi. La
  patch lo riduce a 0,00005.
- Rotazione, riflessione, scala non uniforme, colore, `\magnify`: 0 fuori tolleranza con `path`,
  `path-cairo`, `native-use`.
- Tolti i glifi, i file `path`, `path-cairo` e `use` sono **byte per byte** uguali a `text`: gambi,
  code, dinamiche e skyline della fase 06 restano dove erano.
- Font TrueType sintetico (da Bravura, curve quadratiche, 2048 unità, un glifo composto): 0 fuori
  tolleranza. Non esiste un font SMuFL TrueType fissato nel progetto.
- Il SVG differisce dal PDF per una causa estranea ai glifi: con il backend `svg` il testo ordinario
  usa i font generici del sistema (`ly/paper-defaults-init.ly:170`), quindi larghezze e a capo diversi.

### Point-and-click

Link nel file **e** colpiti davvero: per ogni glifo, `elementFromPoint` nel motore del browser.

| Variante | Link nei file | Glifi colpiti, Chrome | Glifi colpiti, WebKit |
|---|---|---|---|
| `path`, `path-cairo`, `use`, `native-use`, `svgfont` | 341 | 132 su 132 | 132 su 132 |
| font incorporato | 341 | **112** su 132 (19 vanno a un altro grob) | 132 su 132 |
| `text` senza font | 341 | 129 su 132 | 131 su 132 |
| `cairo` | 0 | — | — |

- Con il testo, Chrome assegna il clic al riquadro del carattere, alto quanto tutto il font: copre i
  vicini. Con un contorno conta l'inchiostro.
- Un clic vero su un glifo raggiunge il link giusto in tutte le varianti con link (Chrome).
- Evidenziare un'istanza con `color` non tocca le altre, anche con `<use>`.
- `output-attributes` (`id`, `class`) resta su tutte le varianti del backend `svg`.
- `-dno-point-and-click` toglie i link. Un nome di file con spazi, virgolette, `<` e `&` resta valido.
- Non provato: che cosa apre il sistema operativo con `textedit://`.

### Browser

Chrome 159 senza finestra, con profilo proprio e rete spenta; WebKit di sistema (macOS 14.8.9)
tramite WKWebView, non l'applicazione Safari. Nome del font cambiato in uno inesistente per `text`.

| Prova | `path`, `use`, `native-use` | font incorporato | `cairo` | `text` |
|---|---|---|---|---|
| file da solo, inline, `<img>` | sì | sì | sì | riquadri vuoti |
| due pagine nella stessa HTML | sì | sì | **no**: note scambiate con lettere | riquadri vuoti |
| la prima pagina nascosta | sì | sì | **no** | riquadri vuoti |
| CSP senza `data:` per i font | sì | **no** | sì | riquadri vuoti |
| richieste di rete | 0 | 0 | 0 | 0 |

Con una CSP che vieta gli stili, LilyPond perde gli attributi `style` sui link in ogni variante.

**Non verificati**: Firefox, Safari come applicazione, telefoni e tablet, Windows, Linux. Passano ai
criteri di SVG.03.

### WebAssembly

Solo analisi: `emcc` non è installato e la build da sorgente è bloccata.

- `path`: nessuna libreria in più, nessun processo; un file di dati in più nel file system virtuale.
- `path-cairo` e `cairo`: usano cairo, che LilyPond collega comunque.
- `use`: richiede un passaggio dopo LilyPond; nel browser andrebbe riscritto in JavaScript o Scheme.
- Verificato: `path`, `path-cairo` e `cairo` compilano **senza Ghostscript** e con `PATH` vuoto.
- Non misurati: dimensione del binario, tempo di avvio e memoria in WebAssembly.

## 5. Costi

MacBook Pro (M3 Max, a batteria), binari x86_64 sotto Rosetta 2. Partiture generate, due righi, note e
segni sempre diversi; mediane di 5 esecuzioni alternate, 3 per la più lunga, 2 per `svgfont` e
`native-use` su 2.26.0. *Emmentaler* è LilyPond senza adapter. Strumento e minimi/massimi:
[bench.py](../../../experiments/svg.01/bench.py), [results](../../../experiments/svg.01/results/bench.json).

**Tempo di compilazione, secondi**

| Variante | 2.26.0, 1 pagina | 2.26.0, 3 pagine | 2.27.6, 1 pagina | 2.27.6, 3 pagine | 2.27.6, 9 pagine |
|---|---|---|---|---|---|
| Emmentaler | 2,86 | 10,00 | 0,79 | 1,34 | 3,77 |
| `text` | 0,89 | 1,60 | 0,92 | 1,55 | 4,01 |
| **`path`** | 0,94 | 1,59 | 1,08 | 2,00 | 5,71 |
| `path-cairo` | 1,00 | 1,81 | 1,10 | 2,09 | 6,17 |
| `svgfont` | 16,1 | — | 1,64 | 2,27 | 4,94 |
| `native-use` | 18,3 | — | 1,69 | 2,28 | 5,10 |
| `cairo` | 0,86 | 1,25 | 0,87 | 1,33 | 3,22 |

- In 2.27.6 `path` costa fino al 42 % più di `text` e al 51 % più di Emmentaler sulla partitura
  lunga; il testo da scrivere è molto di più, ma la causa non è stata profilata. In 2.26.0 è molto più rapido di Emmentaler (1,6 s contro 10),
  perché quel backend rilegge tutto il font SVG per ogni glifo.
- `use` e il font WOFF aggiungono a `text` meno di 0,2 s per nove pagine.
- Memoria di picco, nove pagine: Emmentaler 290 MB, `text` 323, `path` 326, `path-cairo` 464,
  `cairo` 223.

**Dimensioni e DOM**, nove pagine, 6164 glifi musicali, 2.27.6

| Variante | Byte | gzip | Elementi | Contorni scritti una volta, somma delle pagine |
|---|---|---|---|---|
| Emmentaler (11 pagine) | 3,86 MB | 253 kB | 28 902 | — |
| `text` | 2,67 MB | 151 kB | 35 056 | — |
| **`path`** | 7,56 MB | 626 kB | 28 892 | — |
| `use` | 2,68 MB | 191 kB | 29 037 | 136 |
| `native-use` | 2,65 MB | 193 kB | 29 164 | 136 |
| font WOFF, sottoinsieme | 2,86 MB | 236 kB | 35 056 | — |
| `cairo` | 3,37 MB | 496 kB | 19 760 | — |

- `path` pesa il doppio di Emmentaler, 2,5 volte dopo gzip; `use` è più leggero di Emmentaler.
- Con una sola nota ripetuta 800 volte `path` scende a 1,23 MB contro 0,84, e 48 kB contro 42 dopo
  gzip: lo svantaggio dipende da quanto i glifi sono vari ed elaborati.
- Le dimensioni crescono in proporzione alle pagine: nessuna variante peggiora con la lunghezza.
- Apertura delle nove pagine in Chrome: Emmentaler 89 ms (11 pagine), `cairo` 102, `use` 120, `path`
  129, `native-use` 137, WOFF 156. Nessuna differenza che si noti.

**Lettura del file di contorni** con il lettore ristretto dell'adapter, Bravura

| Forma | 408 glifi del mapping | 3435 glifi, tutto il font |
|---|---|---|
| un numero per coordinata | 297 kB, 0,21–0,23 s | 3,0 MB, 2,0–2,2 s |
| una stringa per glifo | 208 kB, 0,01 s | 2,1 MB, 0,10 s |

La seconda forma permette di includere **tutti** i glifi, quindi anche `\smuflGlyph`, quasi gratis.

La soglia M7 del 25 % resta un'altra misura: `adapter_check.py bench`, PDF, invariata.

## 6. Sicurezza

| Rischio | Esito |
|---|---|
| testo ordinario con `<script>` | trattato bene dal backend |
| `\with-url "javascript:…"` | **passa**, in LilyPond senza adapter |
| `\with-url` con `"><script>` | **passa**: URL non trattato (`output-svg.scm:614`) |
| nome di font con virgolette | **passa**: attributo iniettato |
| `output-attributes` con `onclick` o `"><script>` | **passa** (`output-svg.scm:76`) |
| lo stesso documento con Cairo | nessuno dei casi arriva al file |
| ciò che aggiungono i contorni | solo numeri e lettere di comando: niente testo del font o dell'utente |
| nomi di glifi | con `native-use` e `svgfont` il nome del glifo entra nel SVG: va validato. `path` e `use` non lo usano |
| font malformato | con `path` lo legge il core, con i limiti esistenti (`outline.MAX_*`); con Cairo lo legge FreeType |
| file temporaneo di `path-cairo` | nome prevedibile in `TMPDIR`: accettabile in un prototipo, non in produzione |

Un `.ly` è un programma: chi lo compila si fida già del suo autore. Ma chi **pubblica** SVG di
terzi deve ripulirli. È un difetto di LilyPond, esistente prima dell'adapter, e non si corregge qui.
In `<img>` gli script e i link di un SVG non funzionano, per regola dei browser.

## 7. Licenze

Bravura, Leland e Petaluma: SIL OFL 1.1. La licenza non si estende ai documenti creati con il font.

| Strategia | Che cosa si distribuisce | Obblighi |
|---|---|---|
| contorni nel SVG (C, D, E) | il documento | nessuno riconosciuto per i font OFL; altri font: la loro licenza |
| font incorporato (B) | una copia o un sottoinsieme del font | un sottoinsieme è una versione modificata: nome riservato da non usare. `fsType` di Petaluma è 8 (incorporazione modificabile) |
| file di contorni | dati derivati dal font | lo genera chi ha il font; il progetto **non** lo distribuisce |

Non è un parere legale. Il font TrueType di prova resta in una cartella temporanea, con altro nome.

## 8. Limiti dell'audit

- Solo macOS x86_64 (Rosetta 2), binari ufficiali.
- C++ e WebAssembly: analisi dei sorgenti, nessun binario.
- WOFF2 non prodotto: manca il modulo `brotli` e non si è scaricato nulla.
- La somiglianza delle immagini serve a trovare glifi sbagliati o mancanti; la geometria si misura
  sul file.
- Il testo ordinario del backend `svg` continua a dipendere dai font di chi guarda, con ogni strategia
  tranne Cairo.
