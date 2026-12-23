# GATE-SVG — Gate della sequenza SVG

**Prompt autonomo da inviare all'agente.** Esegui esclusivamente questo gate. Non serve altro contesto
oltre a questo repository.

- **Stato:** brief pronto, gate **non avviato e non autorizzato**. Comincia solo se l'utente te lo chiede.
- **Autorizzati, quando avviato:** verifiche, il rapporto del gate, `ROADMAP.md` e `phase-log.md`, commit
  locali.
- **Non autorizzati:** push, merge, PR, fase 07, strategia D, modifiche di criteri o soglie, nuove deroghe
  (le concede solo l'utente).

Il gate **giudica**, non aggiunge funzioni. Un difetto trovato si registra e si riporta all'utente; non si
corregge senza chiederlo.

## 1. Da dove si parte

| Task | Esito | Dove sta |
|---|---|---|
| SVG.01 audit e architettura | PASS, architettura approvata | [svg.01-audit](../../contract/svg.01-audit.md), [svg.01-architecture](../../contract/svg.01-architecture.md) |
| SVG.02 implementazione | PASS WITH WAIVER (tempi) | [svg.02-implementazione](../../contract/svg.02-implementazione.md), in `main` |
| SVG.03 validazione | PASS WITH WAIVER (Firefox su un secondo sistema, clic in Safari macOS, `textedit://`) | [svg.03-validazione](../../contract/svg.03-validazione.md), branch `task/svg.03-validation` |

SVG.03 **non è in `main`**. Parti dal branch `task/svg.03-validation`, oppure da `main` se nel frattempo
l'utente lo ha integrato (`git log --oneline main..origin/task/svg.03-validation`). Rispetto a `main`
prima di SVG.03, il branch non cambia `adapter/`, `src/`, `tools/`, `tests/` né `corpus/`: verificalo.

Decisione presa e non da riaprire: si mantiene la strategia C di
[ADR-0016](../../adr/ADR-0016-svg.md) (contorni `path`); D non si implementa. Attenzione ai nomi: la «C»
di [ADR-0012](../../adr/ADR-0012-backend.md) è un'altra cosa (il rifiuto del font senza contorni).

Leggi per primo [AGENT_CONTRACT](../../AGENT_CONTRACT.md), poi i documenti della tabella e le ultime voci
di [phase-log](../../phase-log.md) (la più recente prevale).

## 2. Criteri

Sono quelli di [svg.01-architecture](../../contract/svg.01-architecture.md#criteri-di-gate-svg), riportati
senza modifiche. Per ognuno: PASS, PARTIAL o BLOCKED, con che cosa hai verificato tu.

| Criterio | Dove guardare | Che cosa non dare per scontato |
|---|---|---|
| SVG.02 e SVG.03 conclusi, ogni criterio non soddisfatto qualificato. | le tabelle dei criteri e le due sezioni di deroga | che ogni parte mancante sia derogata o dichiarata; la lettura del criterio 4 di SVG.03 sui glifi senza link e sul tocco |
| ADR-0016 accettata o sostituita; ADR-0012 aggiornata di conseguenza. | i due ADR e [il loro indice](../../adr/README.md) | che il **corpo** di ADR-0012, non solo l'intestazione, non contraddica ADR-0016 |
| Nessuna regressione nei gate 05 e 06, tolleranze e soglia M7 invariate. | [gate-06](../../contract/gate-06.md), `phase-log.md` voci GATE-05 e GATE-06 | riesegui i comandi sotto; non fidarti dei numeri scritti |
| Piattaforme dichiarate soltanto se provate. | [05.03-output](../../contract/05.03-output.md), la matrice di SVG.03 | cerca le dichiarazioni anche altrove; iPad e Android sono provati via HTTP, non `file://` |
| Documentazione d'uso: come generare i contorni, quando preferire Cairo, limiti del testo. | [05.03-output](../../contract/05.03-output.md) | prova i comandi scritti, da zero, con un font fissato |

## 3. Verifiche da eseguire

Con `.cache` (binari in `baseline/pins.json`, font con gli SHA-256 di
[svg.03](svg.03.md#2-prerequisiti)). Se mancano, chiedi prima di scaricare.

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests
python3 tools/adapter_check.py check
python3 tools/output_check.py check
python3 tools/invariance_check.py
python3 tools/anchor_check.py
python3 tools/collision_check.py
python3 tools/registration_check.py
python3 tools/baseline.py verify
python3 tools/baseline.py verify --with-adapter
python3 tools/profile_corpus.py check --lilypond
python3 tools/profile_cases.py check
python3 -m smufl_core verify
python3 -m smufl_core mapping --check
python3 tools/adapter_check.py bench --repeat 5        # M7, soglia 25 %; due corse, a macchina scarica
```

- GATE-06 ha usato anche il corpus essenziale con gli strumenti di 06.01–06.03: il comando è in
  [gate-06](../../contract/gate-06.md).
- La CI del branch è consultabile con `gh run list --branch task/svg.03-validation`. Non esegue le prove
  di `experiments/svg.03`.
- Le prove su browser e dispositivi di SVG.03 non vanno ripetute per il gate. **Se vuoi usare i
  dispositivi dell'utente, chiedi prima**; non registrare gestori `textedit://` e non toccare impostazioni.

## 4. Limiti noti da portare nel rapporto

L'elenco è in [svg.03-validazione](../../contract/svg.03-validazione.md#limiti-che-restano): tocco su
touchscreen, glifi senza link, memoria, **WebAssembly non validato**, tempi, `lilypond-book`, piattaforme
non provate. Il gate li riporta; non li chiude e non li trasforma in deroghe.

## 5. Consegna

- `docs/implementation/contract/gate-svg.md`: esito per criterio, comandi eseguiti con exit code, limiti,
  che cosa resta all'utente (merge, fase 07).
- `ROADMAP.md` e `phase-log.md` secondo il protocollo di AGENT_CONTRACT.

Stato finale: PASS solo se tutti i criteri sono soddisfatti (le deroghe già concesse si citano, non si
estendono); altrimenti PARTIAL o BLOCKED, criterio per criterio. Poi **fermati**.
