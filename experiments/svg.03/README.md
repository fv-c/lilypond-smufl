# SVG.03 — strumenti della validazione

**Non è codice di produzione**: niente qui è usato dall'adapter. Rapporto:
[svg.03-validazione](../../docs/implementation/contract/svg.03-validazione.md). Riusa
[experiments/svg.01](../svg.01/README.md) per compilare e misurare.

| File | A che cosa serve |
|---|---|
| `browsers.py`, `checks.js`, `drive.mjs` | pagine di prova; Chrome e Firefox pilotati; Safari che le percorre da sé |
| `pdf_compare.py`, `shoot.mjs` | PDF contro SVG con gli stessi font di testo: layout e immagini |
| `outputs_check.py` | `-dcrop`, `-dpreview`, `lilypond-book` |
| `kit.py` | un solo file HTML da aprire su un telefono, un tablet o un altro computer |
| `android.mjs` | le pagine sul Chrome di un dispositivo Android via USB: controlli, schermate, tocchi |
| `android_open.mjs` | tempo di apertura sul dispositivo Android |
| `ipad.py` | server per un tablet che nessuno pilota: pagine automatiche e kit, risultati al Mac |
| `memory.py` | picco di memoria, un passo dell'adapter alla volta |
| `open_cost.mjs` | tempo di apertura in Firefox (per Chrome: `../svg.01/browser_cost.mjs`) |
| `results/` | risultati in JSON, macchina della validazione |

Servono `.cache` (binari e font fissati), Python ≥ 3.10, Node ≥ 22, Chrome, Pillow e numpy; Firefox è un
binario indicato a mano. Il progetto non dipende da nessuno di questi. `OUT` è una cartella fuori dal
repository: contiene contorni di font, che non si versionano.

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 experiments/svg.03/browsers.py build $OUT/br
python3 experiments/svg.03/browsers.py run $OUT/br chrome "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless
python3 experiments/svg.03/browsers.py run $OUT/br firefox /percorso/Firefox.app/Contents/MacOS/firefox
python3 experiments/svg.03/browsers.py safari $OUT/br     # apre l'applicazione Safari
python3 experiments/svg.03/browsers.py report $OUT/br --json experiments/svg.03/results/browsers.json
python3 experiments/svg.03/pdf_compare.py --out $OUT/pdf --json experiments/svg.03/results/pdf-compare.json
python3 experiments/svg.03/outputs_check.py --out $OUT/outputs --json experiments/svg.03/results/outputs.json
python3 experiments/svg.03/kit.py $OUT/br                  # dopo browsers.py build
python3 experiments/svg.03/memory.py --out $OUT/mem --json experiments/svg.03/results/memory.json
```

In `results/` ci sono anche i risultati degli strumenti di SVG.01 eseguiti in questa validazione:
`bench.json`, `bench-long.json`, `preflight.json`, `geometry.json` (solo le righe dell'adapter),
`browser-cost.json` e `m7.json` (da `adapter_check.py bench`).

Sui dispositivi (dopo `browsers.py build` e `kit.py`):

```bash
node experiments/svg.03/android.mjs $OUT/br/web adb SERIALE
python3 experiments/svg.03/ipad.py $OUT/br INDIRIZZO_DEL_CAVO
```

Per includerli in `browsers.py report`, copiare `$OUT/br/ipad/safari.json` in `$OUT/br/web/ipad.json` e le
immagini in `$OUT/br/web/ipad/`. `results/devices.json` raccoglie tocchi e risposte del kit,
`results/open-android.json` i tempi di apertura. Con i tocchi a vuoto di Android `report` esce con 1.

Il raccoglitore dei risultati di Safari ascolta solo su `127.0.0.1`, porta 8765, per la durata della
prova.
