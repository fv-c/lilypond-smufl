# SMuFL for LilyPond — Agent implementation prompts

Set di prompt in italiano per un coding agent con accesso a repository, terminale e toolchain. Non è codice già implementato.

## Avvio

1. Estrai lo ZIP. Apri un repository di lavoro dedicato (o quello autorizzato) nell'agente. Non è richiesto un repository LilyForge.
2. Invia il contenuto di `macro/01.md`. L'audit stabilisce revisioni, compatibilità, riuso, licenze e strategia reale. Non preimpostare un fork pubblico.
3. Verifica report e gate. Se PASS, passa a `macro/02.md`, poi in sequenza fino a `12.md`. Se PARTIAL o BLOCKED, non avanzare: chiedi all'agente di risolvere i blocker o modifica esplicitamente il perimetro.
4. Per un agente con limiti di contesto o runtime, usa invece i prompt in `operativi/01/01.01.md`, `01.02.md`, `01.03.md`, poi verifica il gate del macro-prompt 01 prima di avanzare. Ripeti per ogni fase. **Non eseguire entrambe le modalità integralmente:** i task sono la scomposizione dei macro-prompt, non lavoro aggiuntivo.

Ogni prompt contiene il mandato permanente, i prerequisiti e criteri di accettazione, quindi può essere incollato integralmente anche in una nuova sessione. Conserva nel repository target il registro di implementazione, le ADR e le evidenze; il nuovo agente deve leggerli.

## Contenuto

- `macro/`: 12 prompt completi, 3 task ciascuno.
- `operativi/`: 36 prompt autonomi numerati; `operativi/svg/` per i task straordinari SVG, fuori dalle 12 fasi.
- `AGENT_CONTRACT.md`: regole condivise (già incluse nei 48 prompt).
- `ROADMAP.md`: milestones e gate.
- `FONTI.md`: fonti pubbliche per verifica tecnica.
- `templates/`: modelli di registro, ADR e struttura mapping non operativa.

## Architettura e scelte preliminari

M1 (01–04): core indipendente; M2 (05–08): adapter per LilyPond non modificato; M3 (09–10): integrazione C++ nativa opt-in; M4 (11–12): validazione e packaging. L'adapter può avere limitazioni che diventano ticket per il percorso nativo. Il progetto deve evitare due implementazioni divergenti del mapping e della semantica dei dati. SMuFL 1.4 e LilyPond 2.26 sono baseline proposte, da verificare e fissare nell'audit. Nessun linguaggio imposto al core prima dell'ADR; C++ per l'integrazione nativa, nel rispetto delle convenzioni upstream. Il supporto non è legato a un solo font. I test iniziano dalla fase 01.

La roadmap non presuppone che Esmuflily sia abbandonato o che debba essere riscritto. Se il riuso è preferibile, aggiornare le ADR e adattare la roadmap conservando i gate. La compatibilità SMuFL non equivale a copertura semantica completa della notazione musicale. Le API effettive e la fattibilità dei singoli call site devono essere confermate dal codice. Nessuna modifica o pubblicazione remota è autorizzata da questi prompt.
