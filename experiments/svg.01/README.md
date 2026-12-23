# SVG.01 — diagnostica e prototipi SVG

Materiale dell'audit SVG.01. **Non è codice di produzione**: niente qui è usato dall'adapter,
e nessun file di `adapter/` è modificato. Contratto: `docs/implementation/contract/svg.01-audit.md`.

## Tolleranze (fissate prima dei confronti)

Unità: spazi di rigo del rigo da 20 pt (l'unità delle pagine di LilyPond).

| Grandezza | Tolleranza | Origine |
|---|---|---|
| ogni bordo del riquadro d'inchiostro di ogni glifo musicale, rispetto al layout | 0,001 | la stessa delle fasi 06.01–06.03 |
| dimensioni della pagina | 0,01 mm | risoluzione con cui LilyPond scrive `width` |

Un'uscita che supera la tolleranza è riportata con lo scarto misurato; la tolleranza non cambia.
Il riferimento è il layout finito (`truth.ily`), non un altro SVG: i contorni vengono dal file
del font letto con `smufl_core.outline`, posizione, scala e rotazione dallo stencil della pagina.
