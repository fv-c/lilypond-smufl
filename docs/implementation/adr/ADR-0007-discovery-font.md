# ADR-0007 — Discovery dei font e lettura dei file

Stato: proposto (task 04.01, 2026-12-17). Da confermare al gate della fase 04.

## Contesto e vincoli

La fase 04 deve trovare un font SMuFL, identificarlo e associargli i metadata giusti.
ADR-0003 vieta ricerche implicite, download e scritture accanto ai dati, e rimanda a questa
fase la scelta di come leggere la `cmap`. ADR-0006 ammette solo la libreria standard.

## Evidenze

- SMuFL 1.4 (*Font-specific metadata locations*): un font non dichiara nel file di essere
  SMuFL; i metadata stanno in directory note per piattaforma e quelle dell'utente
  precedono quelle di sistema.
- Font installati sulla macchina di sviluppo **[O]**: metadata per 10 font. Due sono di
  un'altra versione del font accanto (Petaluma 1.065 con metadata 1.12, Golden Age 1.005 con
  metadata 1.4). Leipzig 5.2.81 è TrueType, e LilyPond 2.26.0 lo stampa e lo incorpora nel PDF.
- `head.fontRevision` non è affidabile: Leland 0.80 dichiara 0.08 **[O]**.
- Ekmelos: quattro file con famiglia `Ekmelos`, che differiscono per stile **[O]**.
- I pacchetti LilyPond 2.26.0 e 2.27.6 non contengono `fc-list`; il loro Python non ha
  `_socket` **[O]**.

## Alternative

| | Alternativa | Perché no |
|---|---|---|
| A | fontTools o FreeType (via `ctypes`) | dipendenza nuova; il lettore OTF di 03.01 legge già `cmap` e nomi |
| B | `fc-list` o libfontconfig | programma esterno, assente su Windows, macOS e nei pacchetti LilyPond |
| C | ricerca predefinita nelle directory di sistema | il risultato dipenderebbe dalla macchina senza che l'utente lo sappia |
| D | riconoscere font e metadata dal nome del file | `Bravura.json` e `bravura_metadata.json` sono lo stesso file; un nome non prova nulla |
| E | variabile d'ambiente con le directory | configurazione invisibile nel comando; aggiungibile in seguito |
| **F** | **directory indicate, più quelle standard solo su richiesta; identità letta dai file** | — |

## Decisione

**F**, con la sola libreria standard (`smufl_core.fontfile`, `smufl_core.fontfinder`).

1. Si cerca solo dove il chiamante dice: file, directory (`--font-dir`) e, con `--system`, le
   directory standard di font e metadata della piattaforma.
2. I nomi vengono dalla tabella `name`, confrontati senza maiuscole né spazi come fa
   fontconfig. La famiglia identifica un file solo se lo stile è quello regolare.
3. La versione viene dal record `Version`; `head.fontRevision` non si usa.
4. Omonimi: byte uguali sono un solo font. File diversi allo stesso livello sono un errore,
   risolto da versione o SHA-256. Tra livelli vale configurato > utente > sistema, con avviso.
5. Metadata di un altro font: sempre rifiutati. Di un'altra versione: rifiutati, salvo
   richiesta esplicita, con avviso. Versione non leggibile: accettati con avviso.
6. Supportati: OpenType a faccia singola con contorni CFF o TrueType. Rifiutati in modo
   esplicito: collection, font variabili, CFF2, WOFF, Type 1, bitmap, senza `cmap` Unicode.
7. Superare un limite di scansione è un errore, mai un elenco troncato.

## Impatto

- `resolve` e `coverage` con `--otf` ora rifiutano un font che i metadata non descrivono.
- Nessuna dipendenza, rete, processo esterno, scrittura o modifica di font installati.
- Una configurazione fontconfig personalizzata non è letta: si usa `--font-dir`.

## Test e criteri di revisione

`tests/test_font_discovery.py`. Rivedere se un font SMuFL reale è distribuito solo come
collection o variabile, o se la fase 05 mostra che Pango sceglie un file diverso da quello
identificato (vedi rischi in [04.01](../contract/04.01-discovery.md)).
