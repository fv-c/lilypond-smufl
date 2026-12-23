# SVG.01 — Architettura

Stato: **approvata** dall'utente il 2026-12-23 ([ADR-0016](../adr/ADR-0016-svg.md), accettato). Il testo è
quello del piano; che cosa è stato poi implementato: [svg.02-implementazione](svg.02-implementazione.md).
[SVG.03](svg.03-validazione.md) è PASS WITH WAIVER; il prossimo passo, non avviato, è
[GATE-SVG](../operativi/svg/gate-svg.md). Fatti e misure: [svg.01-audit](svg.01-audit.md).

## Scelta

**Contorni come stencil `path`, scritti dall'adapter nel backend `svg`** (strategia C). I contorni
vengono da un file di dati che il core Python scrive accanto al profilo.

```mermaid
flowchart LR
  F["font .otf / .ttf"] --> C["core Python<br/>smufl_core.outline"]
  C --> P["bravura.smufl.scm<br/>profilo formato 1, invariato"]
  C --> O["bravura.outlines.scm<br/>nuovo, facoltativo"]
  P --> A["adapter"]
  O -->|"letto solo con il backend svg"| A
  A -->|"altri backend"| T["testo Pango, come oggi"]
  A -->|"backend svg"| S["(path 0 comandi … #t)<br/>+ ly:stencil-outline"]
  S --> G["backend svg non modificato<br/>&lt;a&gt;&lt;path/&gt;&lt;/a&gt;"]
```

### Perché

1. È l'unica strategia **senza** codice nativo che soddisfa insieme autosufficienza, geometria entro
   0,001 spazi, point-and-click e più SVG nella stessa pagina.
2. Usa solo primitive pubbliche di LilyPond, uguali in 2.26.0 e 2.27.6. Nessuna patch.
3. Il core legge già i contorni CFF e TrueType, con limiti e test: nessun secondo lettore.
4. Lo stencil conserva riquadro e skyline del glifo di oggi: le correzioni della fase 06 restano
   valide per costruzione, e il prototipo lo conferma byte per byte.
5. Non tocca PDF, PostScript, PNG e Cairo, né la soglia M7: il file nuovo si legge solo con `svg`.

### Il prezzo

- Un secondo file da generare per ogni font.
- File più grandi, perché ogni glifo ripete il suo contorno: il doppio di Emmentaler, 2,5 volte dopo
  gzip ([misure](svg.01-audit.md#5-costi)). La strategia D lo risolve dopo, senza cambiare questa.
- In 2.27.6 la compilazione è più lenta, fino al 42 % oltre il testo su nove pagine. In 2.26.0 è invece
  molto più rapida del SVG con Emmentaler.
- Titoli e liriche restano `<text>` con i font di chi guarda, come in LilyPond senza adapter.

## Alternative praticabili

| | Quando sceglierla | Che cosa si perde |
|---|---|---|
| **1. Cairo (E), come oggi** | se il SVG si guarda e basta, uno per pagina | point-and-click, `output-attributes`, più SVG inline; pagina sbagliata in 2.26.0 |
| **2. `path-cairo` (C+E)** | se generare un file in più è inaccettabile | dipende dal formato, non documentato, con cui cairo scrive i glifi; un file temporaneo per glifo; più memoria |

La 2 è precisa quanto la 1ª scelta, ma nelle prove ha già mostrato la sua fragilità: sopra una certa
grandezza cairo smette di scrivere glifi riusabili e scrive un contorno già posizionato. Il prototipo
lo evita disegnando sempre alla stessa grandezza.

## Che cosa va dove

| Livello | Contenuto | Task |
|---|---|---|
| adapter Scheme | scelta del disegno per il backend `svg` | SVG.02 |
| core Python | scrittura del file di contorni | SVG.02 |
| strumento esterno facoltativo | `<defs>`/`<use>` (D): file a circa un terzo | dopo, se serve |
| patch candidate upstream, Scheme | `<defs>`/`<use>` e scala con più decimali in `output-svg.scm`; URL e attributi trattati | fuori da SVG.02; provata in `experiments/svg.01/native` |
| C++ | una procedura che dia il contorno di un glifo dal file: toglierebbe il file di contorni | fase 09, **bloccata** dalla build |
| cairo | link nella superficie SVG | progetto esterno |

**Serve C++? No.** Migliorerebbe l'uso, non il risultato. Va ricordato che dalla 2.27 il progetto
LilyPond chiama *legacy* il backend `svg`: una patch upstream potrebbe non interessare.

## Decisioni approvate

1. Strategia C con file di contorni.
2. Con i contorni presenti, `--svg` li usa **da solo**. È un cambio della politica di ADR-0012: oggi
   dà Emmentaler e un avviso. Senza il file resta tutto come oggi; `svg-text keep` dà sempre il testo.
3. D resta fuori da SVG.02.

## Piano di SVG.02

Perimetro chiuso; complessità **media**: il prototipo esiste, il lavoro è sui dati non fidati. Questo è il
sommario; le istruzioni complete sono in [svg.02](../operativi/svg/svg.02.md).

1. **Core.** Funzione che scrive `<font>.outlines.scm`: formato 1, unità per em, impronta e dimensione
   del font, un contorno per nome di glifo SMuFL. Le quadratiche diventano cubiche (lo stencil `path` non ne ha
   altre). Scrittura atomica, limiti dichiarati, uscita identica a parità di ingresso.
2. **Forma del file.** Un contorno per stringa: si interpreta solo ciò che si disegna
   (misurato: 3435 glifi di Bravura in 0,1 s, contro 2 s con un numero per coordinata).
3. **Lettore.** Quello ristretto di `profile.scm` con uno schema proprio e limiti propri. Mai `read`.
   La stringa ammette solo cifre, `.`, `-`, spazio e `M L C Z`.
4. **Adapter.** Un ramo in `smufl::draw-new`, il codice nuovo in un file letto solo con `svg`, attivo solo con il backend `svg`: stencil di oggi per
   riquadro e skyline, `path` per il disegno, `ly:stencil-outline` per tenerli insieme. La memoria di
   `smufl::draw` resta com'è.
5. **Dove si trova il file.** Accanto al profilo, stesso nome: nessun comando nuovo.
   File mancante, non valido o di un altro font: la politica di oggi, con un avviso che dice come
   generarlo. `svg-text keep` resta.
6. **Test** con i font sintetici, CFF e TrueType, e documentazione di 05.03.

Da non fare: patch a LilyPond, `<use>`, testo ordinario, `@font-face`, modifiche al profilo formato 1.

### Criteri di accettazione di SVG.02

- [ ] `--svg` con contorni: nessun codepoint privato, nessun riferimento esterno; tre font, due versioni.
- [ ] Scarto di ogni glifo ≤ 0,001 spazi dal layout; 0 glifi mancanti; CFF e TrueType.
- [ ] Tolti i glifi musicali, il file è uguale a quello con `svg-text keep`.
- [ ] Stesso numero di link di `svg-text keep`; `output-attributes` conservati.
- [ ] Senza il file di contorni: uscita identica a oggi, byte per byte, avviso compreso il rimedio.
- [ ] File ostile, troncato, enorme o di un altro font: rifiutato con un codice, mai un'eccezione.
- [ ] PDF, PostScript, PNG e Cairo invariati; font spento: byte per byte uguale a LilyPond.
- [ ] Tempo con il backend `svg` misurato con `bench.py`; non peggiore del prototipo.
- [ ] Test esistenti verdi; M7 misurata e ≤ 25 %; nessuna dipendenza nuova.

### Criteri di SVG.03 (validazione)

- [ ] Chromium, **Firefox** e **Safari** veri, su almeno due sistemi; file, inline, `<img>`, più SVG
  per pagina, CSP; 0 richieste di rete.
- [ ] Un telefono o tablet iOS e uno Android: resa e tocco sui link.
- [ ] Font assente dal sistema, verificato, non simulato con un nome diverso.
- [ ] Clic: ogni glifo raggiunge il proprio grob; `textedit://` aperto da un editor vero.
- [ ] Geometria sul corpus essenziale e su quello SVG; confronto con PDF a parità di testo.
- [ ] `-dcrop`, `-dpreview`, `lilypond-book` con SVG.
- [ ] Tempi, memoria e dimensioni rimisurati con lo strumento di SVG.01; decisione su D.
- [ ] WebAssembly: provato, oppure dichiarato non verificato con il motivo.

### Criteri di GATE-SVG

- [ ] SVG.02 e SVG.03 conclusi, ogni criterio non soddisfatto qualificato.
- [ ] ADR-0016 accettata o sostituita; ADR-0012 aggiornata di conseguenza.
- [ ] Nessuna regressione nei gate 05 e 06, tolleranze e soglia M7 invariate.
- [ ] Piattaforme dichiarate soltanto se provate.
- [ ] Documentazione d'uso: come generare i contorni, quando preferire Cairo, limiti del testo.

## Compatibilità con editor e applicazioni

Il file resta un normale SVG di LilyPond: stessi `<a>`, stessi `id` e classi, un `<path>` dove c'era
un `<text>`. Un editor che oggi usa il point-and-click dei SVG con Emmentaler non deve cambiare nulla.
Non è stato provato né modificato alcun editor.
