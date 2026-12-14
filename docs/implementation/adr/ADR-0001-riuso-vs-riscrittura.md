# ADR-0001 — Riuso vs riscrittura

Stato: proposto (task 01.03, 2026-12-14). Da approvare al gate della fase 01.

## Contesto e vincoli

Il contratto chiede di preferire il riuso legale e motivato, di non introdurre
dipendenze runtime inutili, di non duplicare parser e mapping tra adapter e
motore nativo, di trattare i dati esterni come non fidati (niente `eval`) e di
mantenere Emmentaler come default. Il repository è GPL-3.0.

## Evidenze

- Matrice in [01.02-ecosystem](../audit/01.02-ecosystem.md): solo Esmuflily
  (MIT, `6f062bb5`) + Ekmelily (GPL-3.0, `75382327`) sono mantenuti e provati su
  2.26.0/2.27.6 con Bravura, Petaluma, Leland, Ekmelos. Gli altri progetti sono
  inattivi, non compilano o non hanno licenza.
- Esmuflily: 6249 righe, di cui `esmufl.ily` 5276 (**[O]** `wc -l`); tabelle
  per font passate a `primitive-eval`; parser JSON scritto a mano senza limiti;
  rigenerazione che scrive nella directory della libreria; mapping e semantica
  codificati in Scheme, non riusabili dal C++.
- Spike 01.03 ([rapporto](../audit/01.03-spike.md)): un adapter guidato da dati
  generati offline e letti con `read` funziona sulle due versioni con tre font.

## Alternative

| | Alternativa | Pro | Contro |
|---|---|---|---|
| A | Nessuna modifica: documentare Esmuflily | zero codice | nessun percorso nativo; i problemi di sicurezza restano; fuori dagli obiettivi |
| B | Esmuflily come dipendenza runtime | copertura ampia, già provata | `primitive-eval` e parser senza limiti nel percorso dei dati; mapping non condivisibile col nativo; due implementazioni divergenti appena nasce il nativo |
| C | Fork di Esmuflily corretto | parte da codice funzionante | 5k righe da mantenere in un fork divergente; architettura a stencil di testo non trasferibile al C++ |
| D | Riscrittura ignorando l'ecosistema | libertà totale | spreco di conoscenza verificata; rischio di regressioni già risolte altrove |
| **E** | **Core e adapter nuovi, guidati da dati; riuso selettivo e attribuito** | un solo contratto dati per adapter e nativo; sicurezza dal disegno | più lavoro iniziale; copertura da ricostruire per fasi |

## Decisione e motivazione

**E.** Si scrivono un core di dati (fase 02–04) e un adapter (fase 05–08) nuovi.
Dall'ecosistema si riusa:

- **Esmuflily (MIT)**: come *oracolo di confronto* nei test delle fasi 05–08
  (stesso corpus compilato con Esmuflily) e come fonte di conoscenza sui grob da
  trattare. Eventuale codice copiato va attribuito con l'avviso MIT nel file.
- **Ekmelily (GPL-3.0)**: riferimento per le alterazioni microtonali (fase 08);
  codice copiabile solo con attribuzione e mantenendo la GPL.
- **emmentaler-bravura**: non riusato finché la licenza dei JSON non è chiarita.
- Nessun codice di terzi copiato in 01.03.

La riscrittura è motivata dal contratto dati unico (ADR-0003) e dalla sicurezza,
non da una valutazione negativa della qualità di Esmuflily.

## Impatto

- API: propria (vedi [contratto](../contract/01.03-contratto.md)), non
  compatibile con i comandi `\ekm…`. Una guida di migrazione è lavoro della fase 08.
- Licenze: codice proprio GPL-3.0; attribuzioni in `NOTICE`/intestazioni se si
  copia codice MIT o GPL.
- Rischio: copertura iniziale inferiore a Esmuflily. Mitigazione: livelli di
  copertura espliciti e confronto con Esmuflily sul corpus.

## Test e criteri di revisione

Rivedere la decisione se, entro la fase 05, l'adapter non raggiunge sul corpus
essenziale il livello L2 per teste, pause, alterazioni e chiavi con Bravura e un
secondo font, o se l'autore di Esmuflily propone un'integrazione del contratto
dati (in tal caso: ADR che sostituisce questa).
