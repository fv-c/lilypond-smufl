# GATE-06 — Verifica sul corpus essenziale e gap per la fase 10

## Perché una verifica in più

Gli strumenti di 06.01–06.03 compilano ciascuno il proprio corpus. Il gate chiede il corpus
essenziale: il gate ha eseguito gli stessi strumenti sui 10 file di `corpus/essential/`, con
Bravura, Leland e Petaluma su 2.26.0 e 2.27.6, con le stesse tolleranze (0,001 spazi).

Per ripetere, dalla radice:

```bash
python3 -c 'import sys,pathlib; sys.path[:0]=["tools","src"]; import anchor_check as a, collision_check as c, registration_check as r; [(setattr(m,"CORPUS",f), print(m.__name__, f.name, m.check(["bravura","leland","petaluma"]), flush=True)) for m in (a,c,r) for f in sorted(pathlib.Path("corpus/essential").resolve().glob("*.ly"))]'
```

## Esito

- Gambi e code: 0 problemi in tutti i file. Lo strumento andava in errore su un file senza
  gambi (`02-rests.ly`); corretto.
- Collisioni e registrazione: le differenze sono tutte nella tabella. Nessuna ha richiesto di
  cambiare l'adapter.

| File | Segnalazione | Causa | Esito |
|---|---|---|---|
| `05-time` | gli strumenti non appaiano i grob | con le cifre di Petaluma le righe vanno a capo diversamente | con `line-width = 400\mm` 0 problemi nei due strumenti, tre font, due versioni |
| `06-flags-beams` | tratto addizionale e coda: 0,042 oltre Emmentaler, i tre font | la coda della croma attraversa il proprio taglio addizionale già in Emmentaler (0,148; ora 0,190) | accettato: nel file le coppie coda/taglio che si toccano scendono da 8 a 3 |
| `02-rests` | `MultiMeasureRest`, altezza dell'origine di 1 spazio | lo strumento confronta il primo glifo, e l'ordine dei glifi è invertito; le altezze sono uguali | falso positivo |
| `07-…` | `scripts.stopped`, `scripts.open` in Emmentaler | dichiarato dal 05.01 | atteso |
| `07-…` | staccato e staccatissimo, centro x fino a 0,062 | LilyPond li centra sul gambo (`toward-stem-shift` 1), e il gambo segue la larghezza della testa | atteso: lo strumento presume il centro sulle teste |
| `07-…` | staccato di Petaluma uno spazio più lontano | il glifo è alto 0,62 spazi contro 0,4; LilyPond con Emmentaler e un riquadro di quella altezza fa lo stesso | decisione di LilyPond sulle sagome |

### Limite nuovo: simboli di più battute di pausa

Nei gruppi (`R1*2` … `R1*9` con `\compressMMRests`) l'adapter centra ogni glifo su quello di
Emmentaler: la distanza fra i glifi cambia da −0,2 a +0,33 spazi. Nessuna sovrapposizione (restano
almeno 2,3 spazi). La regola dei grob composti (ADR-0014) non copre `MultiMeasureRest`.

## Gap per la fase 10

La [macro 10](../macro/10.md) chiede di chiuderli o motivarli con un test riproducibile.

| # | Gap | Effetto oggi | Riproduzione | Fonte |
|---|---|---|---|---|
| G1 | `\note` e `\tempo 4 = 60`: glifi e attacco dal font di LilyPond | restano Emmentaler | `\markup \note {4} #UP` | 06.01 |
| G2 | teste a forme e teste fuse "fa": manca il contesto | Emmentaler con avviso | `\aikenHeads` | 05.01, 06.01 |
| G3 | `splitStem…`: LilyPond non ha il gambo a squadra | non disponibile | — | 06.01 |
| G4 | lunghezze di gambi e travature non conoscono il font | corretti solo i gambi con coda | `anchor_check.py` | 06.01 |
| G5 | coda di Leland nella propria testa | 0,027–0,029 spazi, dichiarato | `collision_check.py` | 06.02 |
| G6 | `Parentheses` di `\parenthesize` | Emmentaler | `\parenthesize c'` | 06.02 |
| G7 | punti: passo di Emmentaler | nessuna sovrapposizione misurata | `collision_check.py` | 06.02 |
| G8 | `SegnoMark`, `CodaMark`, pedale, arpeggio, trillo, "8" delle chiavi, numeri di pausa e volta | Emmentaler | `adapter_check.LEFT` | 05.01, 06.03 |
| G9 | chiave di `TabStaff` | Emmentaler senza avviso; rimedio `\smuflStaffUse` | `registration_check.py` | 06.03 |
| G10 | varianti ottiche e stilistiche non selezionate | un solo disegno scalato | Bravura `ss01` | 06.03 |
| G11 | distanze fra i simboli di più battute di pausa | da −0,2 a +0,33 spazi | `02-rests.ly` | GATE-06 |

Spessori, lunghezza dei tratti ed `engravingDefaults` non sono gap della fase 10: sono la fase 07.

## Non verificato

Chiavi antiche, tempi mensurali, ambitus e trilli per le alterazioni, 2.24, altre piattaforme.
