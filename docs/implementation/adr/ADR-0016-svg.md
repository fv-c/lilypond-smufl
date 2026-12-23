# ADR-0016 — Glifi SMuFL nel backend `svg`

Stato: accettato (approvazione formale dell'utente, 2026-12-23). Proposto in SVG.01. Estende
[ADR-0012](ADR-0012-backend.md), che resta il comportamento senza file di contorni.
**Implementato** in SVG.02 ([rapporto](../contract/svg.02-implementazione.md)), approvato con una deroga
(sotto), e integrato in `main` il 2026-12-23.

## Contesto e vincoli

ADR-0012 rifiuta il backend `svg` perché scrive i glifi come testo, e indica Cairo. Il SVG di Cairo
però non ha link: nessun point-and-click. Vincoli: Emmentaler predefinito, SMuFL opt-in, altri
formati invariati, geometria della fase 06, nessuna dipendenza nuova, build da sorgente bloccata.

## Evidenze (2.26.0 `3596756b`, 2.27.6 `f9a83be0`)

- La causa è `Pango_font::text_stencil`: il testo che non ha un `font-encoding` musicale è avvolto in
  `utf-8-string`, e il backend lo scrive com'è.
- La primitiva `path` e `ly:stencil-outline` sono pubbliche e uguali nelle due versioni.
- Prototipo `path`: 2684 glifi, 0 mancanti, 0 oltre 0,001 spazi; il resto del file identico; 132 clic
  su 132 al grob giusto in Chrome e WebKit; due SVG nella stessa pagina corretti.
- Cairo: 0 link; id uguali in ogni file; 1882 glifi su 2684 oltre 0,001 spazi (massimo 0,0029).

Dettagli: [svg.01-audit](../contract/svg.01-audit.md).

## Alternative

| | Strategia | Contro |
|---|---|---|
| A | font esterno | riquadri vuoti dove manca |
| B | font incorporato | vietato da CSP comuni; sottoinsiemi da creare; clic su grob vicini in Chrome |
| **C** | contorni come stencil `path`, da un file del core | un file in più; SVG non compressi più grandi |
| C′ | gli stessi contorni chiesti a Cairo durante la compilazione | formato non documentato; file temporanei |
| D | `<defs>`/`<use>` dopo LilyPond | uno strumento in più, legato al testo scritto da LilyPond |
| E | solo Cairo, come oggi | niente point-and-click |
| F | patch al backend o procedura C++ | patch per versione; C++ bloccato dalla build |

L'obiezione di ADR-0012 ai contorni («il profilo non li ha; secondo lettore di font in Scheme»)
cade: li legge e li scrive il core Python, che ha già quel lettore (ADR-0008).

## Decisione

**C.** Il core scrive, accanto al profilo, un file di contorni facoltativo. L'adapter lo legge solo
con il backend `svg` e disegna il glifo con `path`, conservando riquadro e skyline di oggi. Senza
quel file, o se non è valido, vale ADR-0012. Il profilo formato 1 non cambia (ADR-0003).

Conseguenze approvate insieme alla strategia:

1. con un file di contorni valido, `--svg` disegna i glifi **senza altre opzioni**; prima ripiegava
   su Emmentaler con un avviso;
2. `\smuflSet svg-text keep` continua a dare il testo, anche se i contorni ci sono;
3. D (`<defs>`/`<use>`) e la patch di F sono rinviate: restano possibili dopo, senza rifare C.

## Impatto

- **API**: nessun comando nuovo. Cambia l'esito di `--svg` quando i contorni ci sono.
- **ADR-0004**: il font non si converte e non si installa; il file contiene dati derivati, come il
  profilo, ma con i disegni.
- **Sicurezza**: un formato di dati in più, letto con il lettore ristretto e limiti propri.
- **Licenze**: il file di contorni si genera dal proprio font e non si distribuisce col progetto.
- **Prestazioni**: nessun costo con gli altri backend.

## Implementazione (SVG.02) e deroga

Due precisazioni sulla decisione, decise in SVG.02:

- **tutti** i contorni del file sono validati al caricamento del font; la traduzione in stencil resta al
  primo disegno. Un file malformato non produce mai una partitura in parte SMuFL;
- il controllo usa le espressioni regolari di LilyPond, con la grammatica di `outlines-check`.

**Deroga (utente, 2026-12-23): PASS WITH WAIVER.** Il criterio «tempo non peggiore del prototipo» non è
soddisfatto (+0,05–0,17 s nella stessa corsa); è accettato per la robustezza data dalla validazione
preventiva. Nessuna soglia è modificata. Dettagli:
[svg.02-implementazione](../contract/svg.02-implementazione.md#deroga-sui-tempi).

Restavano aperti memoria, dimensioni degli SVG e strategia D: li riprende la sezione seguente.

## Validazione (SVG.03) e decisione su D

SVG.03 è **PASS WITH WAIVER** ([rapporto](../contract/svg.03-validazione.md)).

**Decisione dell'utente (2026-12-23): si mantiene C; D (`<defs>`/`<use>`) non si implementa.** Sostituisce
il «rinviate» del punto 3 per D; la patch di F resta com'era. Motivi misurati: D toglie il 65 % dei byte,
non apre prima sui browser desktop provati e sul tablet Android provato apre nove pagine in 15,7 s contro
10,0 s. È un solo tablet, vecchio: una nuova decisione richiederebbe nuove misure.

Restano come limiti: il picco di memoria sugli spartiti brevi (lettura del file di contorni), il peso
degli SVG non compressi, il point-and-click sul touchscreen, WebAssembly non validato.

## Test e criteri di revisione

Criteri di SVG.02, SVG.03 e GATE-SVG in [svg.01-architecture](../contract/svg.01-architecture.md). Da
rivedere se cairo scrive i link nel SVG, se LilyPond toglie il backend `svg`, dichiarato *legacy*, o
se la fase 09 offre una procedura nativa per i contorni.
