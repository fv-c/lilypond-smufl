# Architecture Decision Records

Formato: `docs/implementation/templates/adr.md`. Proposte in 01.03, approvate
dalla revisione tecnica esterna al GATE-01 (2026-12-14).

| ADR | Titolo | Stato | Decisione in breve |
|---|---|---|---|
| [0001](ADR-0001-riuso-vs-riscrittura.md) | Riuso vs riscrittura | accettato | core e adapter nuovi guidati da dati; Esmuflily come oracolo di test, riuso attribuito |
| [0002](ADR-0002-layout-repository.md) | Layout del repository | accettato | monorepo leggero; nativo come serie di patch |
| [0003](ADR-0003-pipeline-dati.md) | Pipeline dei dati | accettato (riserve chiuse al GATE-04) | SMuFL 1.4 fissato; un generatore Python; profilo di soli dati, formato 1 stabile, letto e validato da un solo lettore Scheme ristretto, guidato da uno schema-dato |
| [0004](ADR-0004-strategia-adapter.md) | Strategia adapter | accettato | adapter Scheme su stencil/estensioni/ancore; niente conversione di font |
| [0005](ADR-0005-nativo-upstream.md) | Nativo e upstream | accettato, provvisorio; non verificabile senza build | provider `Font_metric` SMuFL opt-in; dopo build locale e autorizzazione |
| [0006](ADR-0006-dipendenze-linguaggi.md) | Dipendenze e linguaggi | accettato | Python stdlib, Scheme LilyPond, C++ con dipendenze esistenti; 2.26.0 e 2.27.6, 2.24 escluso finché non provato |
| [0007](ADR-0007-discovery-font.md) | Discovery dei font | accettato (GATE-04) | directory indicate, quelle di sistema solo su richiesta; identità dai file; nessuna scelta silenziosa; sola libreria standard |
| [0008](ADR-0008-metriche.md) | Metriche e coordinate | accettato (GATE-04) | misure dal file del font, con un lettore proprio verificato contro tre librerie; metadata solo confrontati; staff space con y in alto |
| [0009](ADR-0009-cache-font.md) | Cache dei font e robustezza | accettato (GATE-04) | una cache per documento, chiavi per contenuto, impronta del file per non rileggere; limiti LRU, budget per font, errori ricordati |
| [0010](ADR-0010-sostituzione-stencil.md) | Sostituzione negli stencil | accettato (GATE-05) | i glifi si sostituiscono nello stencil già calcolato da LilyPond; file del font obbligatorio e verificato a ogni disegno |
| [0011](ADR-0011-scoping.md) | Scoping del font | accettato (GATE-05) | il font è la proprietà di grob `smufl-font`; variabile di `\layout`/`\paper` per libro; ripiego scelto al caricamento |
| [0012](ADR-0012-backend.md) | Backend e glifi nel file | accettato (GATE-05) | con il backend `svg` e senza contorni (0016) il font è rifiutato; testo solo con `\smuflSet svg-text keep` |
| [0013](ADR-0013-anchor.md) | Anchor di gambi e code | accettato (GATE-06) | anchor SMuFL su `stem-attachment` e `Stem.length`; coda mai più vicina alla testa di quella di Emmentaler; gambo al centro nelle teste mensurali e nessun anchor sul lato opposto (GATE-08); ripiego dichiarato |
| [0014](ADR-0014-collisioni.md) | Collisioni e grob composti | accettato (GATE-06) | skyline dai contorni di LilyPond; nei grob composti le distanze di Emmentaler; cut-out non usati |
| [0015](ADR-0015-registrazione.md) | Registrazione dei simboli | accettato (GATE-06) | dinamiche sull'`opticalCenter` tramite `X-offset`; corone su pause e cesure; intavolature con `\smuflStaffUse`; varianti ottiche non scelte |
| [0016](ADR-0016-svg.md) | Glifi SMuFL nel backend `svg` | accettato (2026-12-23); SVG.02 PASS WITH WAIVER sui tempi, in `main`; SVG.03 PASS WITH WAIVER; D non si implementa | contorni come stencil `path` da un file scritto dal core; senza quel file vale la 0012 |
| [0017](ADR-0017-precedenza-engraving.md) | Precedenza di `engravingDefaults` | accettato (GATE-07) | il font sostituisce solo la definizione distribuita da LilyPond, scritta sul grob in `before-line-breaking`; l'utente vince sempre; `\smuflSet engraving-defaults lilypond` torna ai soli glifi |
| [0018](ADR-0018-glifi-diretti.md) | Accesso diretto ai glifi e varianti | proposto (task 08.01) | glifi propri, varianti e contorni in un file accanto al profilo, letto solo su richiesta; catena di font esplicita; la mappatura non li usa |
| [0019](ADR-0019-microtoni-tecniche.md) | Microtoni e tecniche estese | proposto (task 08.02) | tabella `alterationGlyphs` con `smufl.NOME`; segno, altezza e resa separati; tecnica dichiarata; si compone in Scheme solo dove serve |
| [0020](ADR-0020-compositi.md) | Segni di più glifi, catalogo e matrice | proposto (task 08.03) | si ricompone lo stencil di LilyPond con i segmenti di un solo font; legature e glifi opzionali solo per nome; matrice dichiarata e verificata sul corpus |
