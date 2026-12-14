# ADR-0002 — Layout del repository

Stato: accettato (GATE-01, 2026-12-14). Proposto in 01.03.

## Contesto e vincoli

Il repository deve ospitare core, adapter, materiale per il percorso nativo,
corpus e prove, restando indipendente da IDE e repository estranei. Non deve
contenere font o dati di terzi senza licenza verificata. Le fasi 01.01–01.02
hanno creato `baseline/`, `audit/`, `experiments/`, `tools/`, `tests/`.

## Evidenze

- Struttura attuale: vedi `git ls-files` al commit `27e14c2`.
- 01.02: la ricerca dei font musicali nativi è limitata alla datadir di
  LilyPond; un fork completo di LilyPond nel repository non è necessario per le
  fasi 01–08.
- Build da sorgente bloccata (01.01): il lavoro nativo non può ancora essere
  verificato.

## Alternative

1. **Monorepo con fork di LilyPond in-tree**: tutto in un posto, ma enorme,
   difficile da proporre upstream, confonde il codice proprio con quello di
   LilyPond.
2. **Repository separati per core/adapter/nativo**: isolamento, ma versioni del
   contratto dati da sincronizzare tra repository.
3. **Monorepo leggero + serie di patch per il nativo** (scelta).

## Decisione

```
src/smufl_core/        core Python (fase 02–04): validazione, mapping, profili
data/smufl/pins.json   baseline SMuFL fissata (ADR-0003); i JSON non sono copiati
data/mapping/          mapping LilyPond → SMuFL, sorgente unica (fase 03)
adapter/ly/smufl/      include LilyPond/Scheme (fase 05–08) + dati generati
native/patches/        serie `git format-patch` sul tag LilyPond fissato (fase 09–10)
native/README.md       come applicare, compilare, testare su un clone separato
corpus/essential/      corpus minimo (vedi contratto)
corpus/specialist/     notazioni specialistiche (fase 08)
corpus/hostile/        input malevoli per i test di sicurezza
tests/                 unittest; un file per area
tools/                 script di supporto (baseline, callgraph, …)
baseline/ audit/       evidenze delle fasi 01.01–01.02, immutabili salvo correzioni
experiments/<task>/    spike e prove: non produzione, non importati dal codice
docs/implementation/   prompt, registro, adr/, audit/, contract/
.cache/                download e build (ignorata da git)
```

Regole:

- Il codice di `experiments/` non è mai importato da `src/` o `adapter/`.
- I file generati che l'adapter carica (mapping) si versionano insieme a un test
  che li rigenera e confronta byte per byte.
- I profili dei font si generano dall'utente o nei test da metadata fissati per
  hash; si versionano solo fixture con licenza registrata (decisione di fase 02).
- Nessun font nel repository.

Le directory si creano nella fase che le usa: 01.03 crea solo `data/smufl/` e
`docs/implementation/{adr,contract}/`.

## Impatto

- Il nativo resta una serie di patch revisionabili e separabili (gate fase 10).
- `src/` permette `python3 -m smufl_core` senza installazione (con `PYTHONPATH`).

## Test e criteri di revisione

Un test (fase 02) verifica che `src/` e `adapter/` non importino da
`experiments/`. Rivedere se upstream chiede una struttura diversa (fase 12).
