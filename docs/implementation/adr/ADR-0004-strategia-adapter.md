# ADR-0004 — Strategia dell'adapter per LilyPond non modificato

Stato: accettato (GATE-01, 2026-12-14). Proposto in 01.03.

## Contesto e vincoli

M2 (fasi 05–08) richiede un adapter usabile senza fork. SMuFL deve essere
opt-in; Emmentaler resta il default. Nessuna modifica globale ai font o al
sistema, nessuna redistribuzione di font non autorizzata.

## Evidenze

- 01.02: un OTF SMuFL non può fare da font musicale (`fonts.music = "Bravura"`
  → LilyPond cerca `Bravura-20.otf` e termina); un font convertito in formato
  Emmentaler funziona solo se copiato nella datadir di LilyPond
  (`bmusicfonts-datadir`); il lookup nativo è per nome PostScript.
- Spike 01.03 ([rapporto](../audit/01.03-spike.md)), su 2.26.0 e 2.27.6, tre
  font: sostituzione di stencil per NoteHead/Rest/Accidental/Clef, estensioni da
  bbox, aggancio gambi da ancore, spessori da `engravingDefaults`, fallback per
  glifo mancante, profili ostili rifiutati; overhead ≤ 12,7 %; SVG autosufficiente
  con `-dbackend=cairo`.
- Differenza di API tra versioni: `NoteHead.glyph-name` vuoto in 2.26 per lo
  stile di default, nome completo in 2.27 (spike).
- Pango restituisce in X l'avanzamento, non l'inchiostro (Petaluma: fino a
  0,39 sp di differenza) → estensioni dai metadata.

## Alternative

| | Strategia | Pro | Contro |
|---|---|---|---|
| A | **Conversione** del font SMuFL in formato Emmentaler (tabelle LILC/LILY, nomi PostScript, 8 design size) | usa il motore nativo così com'è: metriche, skyline e backend nativi | richiede FontForge; i font vanno copiati nella datadir (modifica dell'installazione o copia privata); tabelle valutate con `scm_eval_string`; obblighi OFL sui font modificati (rinomina se Reserved Font Name) **[I]**; un set di file per font e per versione |
| B | **Adapter Scheme** guidato dal profilo (callback di stencil/estensioni/ancore, disegno Pango) | nessuna installazione, nessuna conversione, nessun font modificato; stessi dati del nativo; provato dallo spike | ogni grob che compone glifi in C++ va reimplementato; dipende da API Scheme interne che cambiano tra versioni; SVG autosufficiente solo con Cairo |
| C | **Riuso di Esmuflily** come adapter | copertura ampia oggi | vedi ADR-0001 |
| D | Ibrido: B per l'uso normale, A come strumento opzionale per chi vuole il motore nativo senza patch | massima copertura | due percorsi da mantenere |

## Decisione

**B.** L'adapter:

1. si attiva solo esplicitamente (`\include` + caricamento del profilo +
   `\smuflOn`/layout); includere il file senza attivarlo non cambia l'output;
2. disegna via Pango con dimensione calcolata da `staff-space` e `pt` (mai da
   `staff-height`, che è in mm);
3. prende estensioni, ancore e spessori **solo** dal profilo (ADR-0003);
4. ricava i nomi dei glifi da `style`/`duration-log`/`glyph-name` con una
   funzione per versione isolata in un solo modulo di compatibilità;
5. applica la policy di fallback del [contratto](../contract/01.03-contratto.md);
6. documenta `-dbackend=cairo` per SVG autosufficiente.

La conversione (A/D) non è adottata: resta un'opzione da riconsiderare solo se
la fase 06 dimostra metriche non ottenibili con B, con nuova ADR.

## Impatto

- API: comandi `\smufl…` e funzioni `smufl-…` (contratto §1).
- Compatibilità: supporto dichiarato solo per le versioni provate (oggi 2.26.0 e
  2.27.6); il modulo di compatibilità isola le differenze.
- Sicurezza: nessun eval, nessuna scrittura, nessuna modifica di font o datadir.
- Licenze: i font restano dell'utente, non modificati né redistribuiti.
- Limiti noti → ticket per il nativo (fase 10): tagli addizionali e
  `ledger-shortening`, code senza ancore lette dal motore, graffe (`brace<N>`),
  backend SVG di default.

## Test e criteri di revisione

Corpus essenziale su 2.26.0 e 2.27.6 con almeno Bravura e un secondo font
(gate fase 05/06), metriche del contratto §6. Rivedere se una nuova versione di
LilyPond rompe più di un callback per release o se l'overhead supera la soglia.
