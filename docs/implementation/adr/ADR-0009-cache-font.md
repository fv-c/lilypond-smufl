# ADR-0009 — Cache dei font e robustezza del loader

Stato: proposto (task 04.03, 2026-12-21). Da confermare al gate della fase 04.

## Contesto e vincoli

Un documento chiede molte volte gli stessi glifi; leggere e analizzare un font costa centinaia
di millisecondi (Bravura con tutti i glifi: circa 0,5 s). Il task chiede una cache per
identità del font, revisione dei metadata, face e parametri di scala, invalidata al cambio di
input, con limiti di risorse, isolamento per documento e gestione degli errori della libreria
dei font. Il mandato vieta modifiche globali e scritture implicite; ADR-0006 ammette solo la
libreria standard.

## Evidenze

- Fredda 831,6 ms, calda 3,9 ms sui tre font fissati, 11 452 glifi scalati
  (`04.03-cache.json`) **[O]**.
- Lavoro per leggere ogni glifo: massimo 4 423 151 passi su 226 font reali; senza limite per
  font un file di 32 MiB può chiederne circa 1,3·10¹⁰ **[O]**.
- Regole GSUB: massimo 15 936 su 96 font reali; tabelle condivise permettono una crescita
  moltiplicativa da un file piccolo **[O]**.
- 900 font reali danneggiati a caso (Bravura, Ekmelos, Arial, Leland, Petaluma) e 600
  sintetici: solo `DataError`, nessun'altra eccezione **[O]**.

## Alternative

| | Alternativa | Perché no |
|---|---|---|
| A | nessuna cache | ogni richiesta rilegge e rianalizza il font |
| B | cache a livello di modulo (`functools.lru_cache`) | condivisa tra documenti; chiavi per percorso, non per contenuto; nessun limite in byte |
| C | cache su disco tra processi | scritture implicite, file da validare come input non fidato, invalidazione tra versioni del core |
| D | chiave solo per percorso e `mtime` | non vede un file riscritto nello stesso istante né due copie dello stesso font |
| **E** | **oggetto per documento, chiavi per contenuto, impronta del file per evitare letture** | — |

## Decisione

**E**.

1. Un `FontCache` per documento; nulla a livello di modulo.
2. Identità = SHA-256 dei byte analizzati. L'impronta (dispositivo, inode, dimensione,
   `mtime_ns`, `ctime_ns`) serve solo a non rileggere; `revalidate="content"` la ignora.
3. Revisione dei metadata = SHA-256 del file, con gli hash del catalogo e la politica di
   versione nella chiave. La scala (rigo, `font-size`) è validata prima di diventare chiave.
4. Limiti LRU su numero e byte; budget di lavoro per font in `fontmetrics`, valido anche
   fuori dalla cache; limiti complessivi del GSUB.
5. Gli errori dei file sono ricordati finché il file non cambia. Ogni eccezione inattesa del
   lettore diventa `font-reader-error` per quel font; `MemoryError` passa.
6. Un font senza metadata dà solo metriche fisiche; la copertura lo rifiuta.

## Impatto

- API nuova `smufl_core.fontcache`; `fontmetrics.parse` e `Metrics` accettano un budget
  (predefinito invariato per chi non lo passa: 16 M passi). `build.font_ir_from_bytes`.
- Nessuna dipendenza, rete o scrittura; nessun dato versionato cambiato.
- Il lettore GSUB rifiuta file che prima avrebbe letto senza fine; nessun font reale provato.

## Test e criteri di revisione

`tests/test_font_cache.py`, `GsubLimitsTest` in `tests/test_core_otf.py`,
`tools/font_cache.py bench --check`. Rivedere se la fase 05 misura la compilazione fredda come
collo di bottiglia (allora alternativa C con validazione), se l'adapter usa thread, o se un
font reale supera uno dei limiti.
