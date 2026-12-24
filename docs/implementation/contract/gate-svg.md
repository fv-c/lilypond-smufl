# GATE-SVG — Gate della sequenza SVG

Stato: eseguito il 2026-12-24 sul branch `task/gate-svg`, da `main` `4a8b1ba` (uguale a `origin/main`).
Brief: [gate-svg](../operativi/svg/gate-svg.md). Integrato in `main` il 2026-12-24, su autorizzazione
dell'utente.

**Esito: PASS.** Cinque criteri PASS, nessuna regressione trovata, nessuna deroga concessa o estesa dal gate.

Alla prima esecuzione l'esito era **PARTIAL**: il quinto criterio, la documentazione d'uso, mancava per tre
difetti. Il gate li ha registrati senza toccare codice né documenti d'uso. L'utente ha poi chiesto di
correggerli e di rigiudicare ([nuovo giudizio](#nuovo-giudizio-del-criterio-5)).

## Esito per criterio

Il testo è quello di [svg.01-architecture](svg.01-architecture.md#criteri-di-gate-svg), non modificato.

| # | Criterio | Esito |
|---|---|---|
| 1 | SVG.02 e SVG.03 conclusi, ogni criterio non soddisfatto qualificato | **PASS** |
| 2 | ADR-0016 accettata o sostituita; ADR-0012 aggiornata di conseguenza | **PASS** |
| 3 | Nessuna regressione nei gate 05 e 06, tolleranze e soglia M7 invariate | **PASS** |
| 4 | Piattaforme dichiarate soltanto se provate | **PASS** |
| 5 | Documentazione d'uso: come generare i contorni, quando preferire Cairo, limiti del testo | **PASS** dopo la correzione di [D1–D3](#difetti-del-criterio-5); alla prima esecuzione PARTIAL |

## Ambiente

macOS 14.8.9 (arm64), **a batteria**, modalità energetica normale; Python 3.13.0; LilyPond 2.26.0 e 2.27.6
x86_64 da `.cache`; Bravura, Leland e Petaluma con gli SHA-256 del brief. Niente è stato scaricato. Nessun
dispositivo usato, nessun gestore `textedit://` registrato, nessuna impostazione toccata.

## 1. SVG.02 e SVG.03

Entrambi sono in `main`. `09cab54` (punta di SVG.03) è antenato di `main`; da `f29db74` non cambiano
`adapter/`, `src/`, `tools/`, `tests/`, `corpus/`, `data/`, `baseline/`, `.github/`.

Le parti non soddisfatte sono tre righe, tutte derogate dall'utente:

| Task | Parte non soddisfatta | Qualificazione |
|---|---|---|
| SVG.02 | tempo non peggiore del prototipo (+0,05–0,17 s) | [deroga](svg.02-implementazione.md#deroga-sui-tempi) |
| SVG.03, criterio 1 | Firefox su un secondo sistema; clic veri in Safari su Mac | [deroga](svg.03-validazione.md#deroga) |
| SVG.03, criterio 4 | `textedit://` aperto da un editor | [deroga](svg.03-validazione.md#deroga) |

**Criterio 4 di SVG.03, «ogni glifo raggiunge il proprio grob».** SVG.03 lo legge come «ogni glifo a cui
LilyPond mette un link». Verificato qui, senza adapter, su 2.26.0 e 2.27.6: teste e armature hanno il link;
chiavi, indicazioni di tempo e alterazioni delle note no. Con il tocco, su Android, 4070 tocchi su 4372
arrivano al link giusto, 10 a un altro e 292 a vuoto (misura di SVG.03, non ripetuta). La lettura **non è
una deroga**: chi prende «ogni glifo» alla lettera trova quella parte non soddisfatta e non derogata, ma
dichiarata con le sue prove. Per questo criterio del gate, che chiede che sia qualificata, basta.

Rimisurato con gli strumenti di SVG.01, variante `adapter` contro `svg-text keep`, tre font e due versioni:

| Corpus | Glifi SMuFL | Mancanti; oltre 0,001 spazi | Massimo | Link (adapter / `keep`) |
|---|---|---|---|---|
| `corpus/svg/notation.ly` | 2684 | 0; 0 | 0,00045 | 2054 / 2054 |
| `corpus/essential` | 3348 | 0; 0 | 0,00044 | 2396 / 2396 |

Nei 72 file: nessun codepoint privato, id doppio o riferimento esterno; tolti i glifi, uguali a `keep`.
Comandi: `experiments/svg.01/proto.py build --source FILE --variant text --variant adapter` e
`inspect_svg.py geometry` e `structure` sugli 11 sorgenti, exit 0 salvo la `build` di `07`, che esce con 1
per i due avvisi attesi (`stopped`, `open`; LilyPond esce con 0).

## 2. ADR

- [ADR-0016](../adr/ADR-0016-svg.md) è accettata (2026-12-23). La sezione di SVG.03 sostituisce il
  «rinviate» per la strategia D; il resto è coerente con il codice.
- [ADR-0012](../adr/ADR-0012-backend.md): intestazione e [indice](../adr/README.md) aggiornati. Il corpo non
  è stato riscritto: «Decisione» e «Impatto» dicono senza condizioni che con `--svg` si ha Emmentaler e un
  avviso. L'intestazione le limita al caso senza contorni («senza, vale quanto segue»), e così lette non
  contraddicono ADR-0016. L'alternativa D della 0012 (contorni scritti dall'adapter) è quella poi adottata,
  e ADR-0016 dice perché l'obiezione cade. Le lettere non corrispondono fra i due ADR, né «C» né «D».

## 3. Regressioni

### Comandi del brief

Su `4a8b1ba`, con `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1`, in sequenza.

| Comando | Exit | Esito |
|---|---|---|
| `python3 -m unittest discover -s tests` | 0 | 564 test OK, nessuno saltato |
| `tools/adapter_check.py check` | 0 | 6 combinazioni, 0 problemi |
| `tools/output_check.py check` | 0 | 60 combinazioni, 0 problemi |
| `tools/invariance_check.py` | 0 | 54 confronti con `230070c`, 0 diversi; 12 controlli negativi, 0 ciechi |
| `tools/anchor_check.py` | 0 | 0 problemi |
| `tools/collision_check.py` | 0 | 0 problemi, 2 dichiarati per versione in Leland |
| `tools/registration_check.py` | 0 | 481 grob per combinazione, 0 fuori tolleranza |
| `tools/baseline.py verify`; `verify --with-adapter` | 0 / 0 | 24 output ciascuno, 0 problemi |
| `tools/profile_corpus.py check --lilypond` | 0 | 152 casi, 0 problemi |
| `tools/profile_cases.py check` | 0 | identico |
| `python3 -m smufl_core verify`; `mapping --check` | 0 / 0 | OK, identico |
| `tools/adapter_check.py bench --repeat 5`, due volte | 0 / 0 | [sotto](#m7) |

Eseguiti anche, perché li usavano i gate 05 e 06, con exit 0 e uscite identiche: `smufl_mapping.py check`,
`lily_inventory.py check`, `corpus_requests.py check`, `ir_golden.py check`,
`font_metrics.py report --check`, `smufl_coverage.py reports --check`.

### M7

Soglia 25 %. Eseguita da sola, carico medio fra 2 e 3, a batteria.

| Versione | Caso | Prima | Seconda |
|---|---|---|---|
| 2.26.0 | solo incluso | −1,3 % | −1,2 % |
| 2.26.0 | caricato, non attivo | +14,5 % | +14,5 % |
| 2.26.0 | attivo | +22,1 % | +23,5 % |
| 2.27.6 | solo incluso | +0,0 % | −0,2 % |
| 2.27.6 | caricato, non attivo | +15,1 % | +14,9 % |
| 2.27.6 | attivo | +22,8 % | +22,3 % |

Entro la soglia, con un margine di 1,5–2,9 punti.

### Corpus essenziale con gli strumenti della fase 06

Il comando di [gate-06](gate-06.md): exit 0, 30 corse, 5 con segnalazioni. Sono le stesse cinque del GATE-06,
con le stesse cause: `05-time` (con `line-width = 400\mm` 0 problemi nei due strumenti, ripetuto qui),
`06-flags-beams` (0,042), `02-rests` (pausa multimisura, 1 spazio), `07` (`stopped` e `open` in Emmentaler,
staccati fino a 0,062, staccato di Petaluma).

### Altre prove

| Prova | Esito |
|---|---|
| clone pulito senza `.cache`, `unittest` | exit 0, 564 test, 78 saltati |
| clone pulito: `examples/essential.ly` e `two-fonts.ly`, PDF (gate 05) | exit 0, nessun avviso, due versioni |
| determinismo: due corse di `output_check.py` | 670 file ciascuna, 0 diversi: SVG e PNG byte per byte; PDF nelle pagine rasterizzate; PostScript metà in un modo e metà nell'altro |
| override dell'utente con i contorni contro `keep`: colore, trasparenza, `\omit`, parentesi, corpo, `\magnifyStaff`, scala, rotazione, `whiteout`, stencil proprio | 47 glifi per combinazione, 0 mancanti, 0 oltre 0,001 (massimo 0,00043); stessi link; resto identico |

Gli override erano provati al gate 05 sugli altri backend; il disegno con i contorni è nuovo. La partitura
di prova è temporanea e non è versionata.

### Soglie e test

Da GATE-06 (`ee1522e`): tolleranza 0,001 spazi, eccezione di Leland (0,029) e metriche M1–M10 invariate;
`baseline/` invariata; ai test e agli strumenti esistenti sono stati aggiunti i casi del file di contorni e
nessun controllo è stato tolto.

### CI

[Run 51558741505](https://github.com/fv-c/lilypond-smufl/actions/runs/51558741505) su `4a8b1ba`: **verde, 13
job su 13**. Job `core`: 564 test (controllati quattro dei dodici). Job `lilypond`: 53 test, 7 saltati;
`baseline.py verify --with-adapter` 24 output, 0 problemi. La run del commit di integrazione di SVG.02
(51321500536) risulta fallita perché GitHub non ha assegnato i runner macOS ai tre job falliti; non è un
test fallito, e la run sul commit attuale è verde.

La CI non esegue le prove di `experiments/svg.03`, né le misure con i font fissati.

## 4. Piattaforme

La tabella di [05.03](05.03-output.md#dove-è-stato-provato) corrisponde alla matrice di SVG.03: iPad e
Android sono dichiarati via HTTP, Windows e Linux «non provato», WebAssembly «non validato», LilyPond solo
con i binari macOS x86_64. Cercate dichiarazioni anche altrove (05.01, contratto 01.03, ADR-0006, contratti
delle fasi 03, 04 e 06): o sono provate, o dicono che non lo sono. La CI su Ubuntu e Windows riguarda il
solo core, senza LilyPond.

Una sfumatura, che non cambia l'esito: per Safari 05.03 scrive «lo stesso», compreso «nessuna richiesta di
rete», che lì è misurato con un metodo più debole, detto in SVG.03 e non in 05.03.

## 5. Documentazione d'uso

### Prima esecuzione: PARTIAL

Provato da un clone pulito, con Bravura, sulle due versioni. Con `PYTHONPATH=src`:

| Passo di 05.03 | Esito |
|---|---|
| `profile`, `outlines`, `outlines-check` | exit 0; due `outlines` danno gli stessi byte |
| `lilypond --svg` con i contorni | exit 0, nessun avviso, nessun codepoint privato né nome del font, link come con `keep` |
| senza il file di contorni | avviso con il rimedio; SVG identico byte per byte a quello senza adapter |
| `fallback error` | compilazione fallita, nessun SVG |
| `svg-text keep` | testo con il font |
| `-dbackend=cairo --svg` | nessun testo, nessun link |

I numeri di «Quando preferire Cairo» (3,4 contro 7,6 MB; 3,3 contro 5,5 s) corrispondono a
`experiments/svg.03/results/bench-long.json`. I limiti del testo sono documentati.

### Difetti del criterio 5

| # | Dove | Difetto | Correzione proposta |
|---|---|---|---|
| D1 | [05.03](05.03-output.md#il-backend-svg), [05.01](05.01-adapter.md#uso), avviso dell'adapter | i comandi `python3 -m smufl_core …`, eseguiti come sono scritti, escono con 1: `No module named smufl_core`, sia dalla cartella del font sia dalla radice del repository. `PYTHONPATH=src` è detto nelle intestazioni degli esempi e nei contratti della fase 02, non lì | scriverlo in 05.01 e 05.03 |
| D2 | [05.01](05.01-adapter.md#limiti), ultimi limiti | «il SVG va prodotto con `-dbackend=cairo`»: superato da ADR-0016, contraddice «quando preferire Cairo» di 05.03 | rimandare a 05.03 |
| D3 | [05.02](05.02-scoping.md#font-mancanti-e-diagnostica), tabella | backend `svg`: «un avviso, Emmentaler», senza «se manca un file di contorni valido» | aggiungere la condizione |

Il contenuto richiesto dal criterio c'era, in 05.03; mancava un prerequisito dei comandi e due documenti
davano ancora l'indicazione di prima. Per questo PARTIAL e non BLOCKED.

### Nuovo giudizio del criterio 5

**PASS.** Correzioni richieste dall'utente, nei commit `417c56a` e `383be34`:

| # | Corretto |
|---|---|
| D1 | 05.01 e 05.03 dicono `export PYTHONPATH="$PWD/src"` prima dei comandi, e in quale cartella eseguirli |
| D2 | 05.01 indica `--svg` con i contorni o Cairo. Una seconda occorrenza, **sfuggita alla prima esecuzione**, era nella tabella dei formati di 05.03 («è la via per il SVG») ed è corretta |
| D3 | la riga di 05.02 dice quando `--svg` rifiuta il font: senza contorni validi e senza `svg-text keep` |
| O1 | i due commenti dicono che ogni contorno è controllato alla lettura del file |

Verifiche, da un clone pulito di `417c56a` senza `.cache`, con Bravura, sulle due versioni. `383be34` cambia
poi una sola cella di 05.03.

| Prova | Esito |
|---|---|
| comandi di 05.01 e 05.03 **presi dai file** ed eseguiti come sono, senza `PYTHONPATH` nell'ambiente | exit 0 |
| l'esempio di 05.01, con musica: PDF, `--svg`, `-dbackend=cairo --svg` | exit 0, nessun avviso |
| `--svg` | nessun codepoint privato né nome del font; 11 tracciati distinti che in Emmentaler non ci sono; 10 link, come senza adapter |
| Cairo | nessun link |
| `--svg` senza file di contorni | un avviso; SVG uguale a quello senza adapter, a parte i percorsi nei link (spartito senza `\smuflGlyph`, che col font rifiutato avvisa e resta vuoto ma occupa spazio) |
| lo stesso con `svg-text keep` | testo con il font, nessun avviso |
| link e ancore relativi nei Markdown | 322, nessuno rotto |

### Regressioni sul codice corretto

Le modifiche a `adapter/` e `src/` sono solo commenti: l'albero sintattico di `outlinefile.py`, docstring
di modulo a parte, e le righe non di commento di `outlines-schema-1.scm` sono identici a prima.

Rieseguiti su `417c56a`, tutti con exit 0: `unittest` (564 test OK), `adapter_check.py check`,
`output_check.py check` (60 combinazioni, 0 problemi), `invariance_check.py` (54 confronti, 0 diversi),
`baseline.py verify` e `verify --with-adapter` (24 output ciascuno, 0 problemi), `smufl_core verify` e
`mapping --check`. Su `383be34`: i 16 test di audit e di `invariance_check`.

**Non** rieseguiti, perché le modifiche sono solo commenti e Markdown: M7, `anchor_check`, `collision_check`,
`registration_check`, i controlli dei profili, il corpus essenziale con gli strumenti della fase 06 e le
prove sui contorni. Restano quelli di `4a8b1ba`.

## Altre osservazioni

Registrate; non decidono alcun criterio. O1 è stata corretta dopo, su richiesta; le altre no.

- **O1** (corretta in `417c56a`). Due commenti dicevano il contrario del comportamento:
  `adapter/ly/smufl/outlines-schema-1.scm` (righe 8–10) e il docstring di `src/smufl_core/outlinefile.py`
  (righe 14–15) facevano credere che un contorno fosse controllato solo al primo disegno. Da `3d57188` tutti
  sono controllati al caricamento; al primo disegno si traducono soltanto.
- **O2.** «Limiti» di [svg.02-implementazione](svg.02-implementazione.md#limiti) dice ancora SVG.03 «non
  autorizzato» e `lilypond-book` e browser non provati.
- **O3.** La frase di ADR-0016 e svg.02 «un file malformato non produce mai una partitura in parte SMuFL»
  vale per un font. Con due font, se il file di contorni di uno manca o è guasto, nella stessa partitura un
  rigo è SMuFL e l'altro Emmentaler, con un avviso (provato nei due casi con `two-fonts.ly`): è il ripiego
  per font di 05.02.
- **O4.** Le righe di stato di `svg.01-architecture`, `svg.03-validazione` e del brief dicono ancora
  GATE-SVG «non avviato»: il brief autorizza a toccare solo questo rapporto, roadmap e registro.
- **O5.** L'intestazione di `adapter/ly/smufl/smufl.ily` e l'avviso dell'adapter citano
  `python3 -m smufl_core outlines` senza `PYTHONPATH`. Sono codice, fuori dalla correzione chiesta; le guide
  d'uso dicono il prerequisito.

## Percorso implementativo principale

Compatibile: nessuna fase dipende da questa sequenza e nessuna ne è ostacolata. Da portare avanti:

| Dove | Che cosa |
|---|---|
| interfacce | comandi pubblici, profilo formato 1, mapping e `data/` invariati da prima di SVG.02 |
| fasi 07–08 | c'è una sola via di disegno dei glifi (`smufl::draw`) e il file di contorni ha tutti i glifi del profilo con riquadro: chi passa di lì ha i contorni senza altro lavoro. Una via nuova deve passarci, e il controllo «nessun codepoint privato con `--svg`» deve coprirla |
| fase 07 | gli `engravingDefaults` riguardano linee che LilyPond disegna da sé: nessuna interazione. **Rischio:** margine M7 di 1,5–2,9 punti, preesistente, e la fase aggiunge lavoro per grob |
| fasi 09–10 | il file di contorni serve solo all'adapter; build da sorgente ancora bloccante |
| fase 11 | M9 del contratto 01.03 riguarda il solo SVG di Cairo: la matrice dovrà comprendere `--svg` con i contorni |
| fase 12 | il pacchetto deve includere `outlines.scm` e lo schema e rendere `smufl_core` eseguibile senza `PYTHONPATH`; i file di contorni non si distribuiscono |

## Limiti noti

Quelli di [SVG.03](svg.03-validazione.md#limiti-che-restano), riportati: il gate non li chiude e non li
trasforma in deroghe.

- Tocco su touchscreen: simboli piccoli mancati; su Android una dinamica può aprire la sillaba accanto.
- Alterazioni delle note, chiavi e tempi senza link (LilyPond).
- Memoria: circa +28 MB sugli spartiti brevi con Bravura.
- **WebAssembly non validato.**
- Compilazione più lenta del prototipo di 0,02–0,14 s.
- `<img>` in Firefox al 2,9 % nel confronto di schermate; con una CSP senza stili, link blu in Firefox.
- HTML di `lilypond-book --svg` senza immagini; altri formati non provati.
- Immagini di PDF e SVG diverse fino a 0,10 mm.
- Non provati: Windows, Linux, iPhone; `file://` sui dispositivi; SVG da solo su iPad; un solo tablet
  Android, vecchio.

Non ripetute dal gate, come da brief: le prove su browser e dispositivi. Non ripetuti anche il confronto con
il PDF, `-dcrop`, `-dpreview`, `lilypond-book`, memoria e tempi `--svg` di SVG.03.

## Che cosa resta all'utente

Fase 07: solo su richiesta. Non è stata avviata. Il merge e il push sono stati autorizzati dopo il gate
([registro](../phase-log.md)); la CI non aveva girato sul branch prima del merge.
