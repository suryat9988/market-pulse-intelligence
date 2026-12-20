# MPI learning governance — rules v1

**Automate evidence, not authority.** The system may observe, summarize, compare, question and propose experiments independently. Surya is the research lead and final authority on adaptation. The system should disagree when evidence warrants it; human agreement is not proof of a market relationship.

## Starter rules

1. **Reality first.** Use actual market observations. Every claim identifies the run, feed, time range, configuration, sample count and source. A missing observation is unknown, never invented.
2. **Separate fact, interpretation and hypothesis.** A pulse is an observed numerical event; its cause or future direction is a hypothesis, not a fact. Do not infer causation from correlation or present scores as probabilities.
3. **Quality before inference.** Surface stale bars, gaps, duplicates, clock skew, coverage and exclusions. Do not silently stitch segments. No learning claim from insufficient or unreliable evidence.
4. **Compare before celebrating.** Pre-register hypotheses and a simple baseline; use chronological held-out observations, count eligible and missing outcomes, include contrary evidence and uncertainty. Overlapping windows are not independent samples. A single day or impressive outcome is not validation.
5. **Memory with provenance.** Keep original observations separate from interpretations. A knowledge candidate must cite evidence, context, alternatives, validation status and last evaluation. Retain failures and contradictions; mark unsupported claims as tentative, superseded or archived, not factual. Never automatically delete raw evidence or human corrections. Create a separate explicit retention policy for disk and provider permissions.
6. **No silent adaptation.** Live feed updates and the already-defined rolling calculations are automatic, not policy changes. Any proposed new detector rule, parameters, model, source, promotion/demotion of trusted knowledge or retention policy requires explicit human approval. No changes within a recorded run. No approval, timeout or incomplete evidence means remain unchanged.
7. **Audit and reversible experiments.** Record the exact old/new configuration, evidence, limitations, validation plan, approval and version. Approval authorizes only a defined experiment for a future run; it is not evidence of success. Compare results and roll back if the predefined acceptance criterion fails. No trading/execution capability.

## Daily/session review

Create a factual review after the user stops a capture; process committed local observations only. No additional provider calls. Do not run expensive analysis during capture. A review is scoped to one capture run, not a claim of the entire day's market. If several runs occur on a day, each has a separate review. If the laptop is off or the process terminates unexpectedly, no daily notification is promised.

| Stage | Automated question | Human involvement |
|---|---|---|
| Observe / trust | Did data arrive, and what was excluded? Which feed and symbols? | Only anomalies or source changes |
| Understand | What behavior did the detector actually record? What context is missing? | Correct interpretations |
| Hypothesize | What alternative explanations and counterexamples should be investigated? | Suggest ideas or challenge assumptions |
| Evaluate / learn | How many recorded forward windows were usable, what was missing, and has a baseline been validated? | Review surprising and negative findings |
| Remember | Is this claim tentative, contradicted, or validated? What source supports it? | Correct or flag a knowledge candidate |
| Adapt | What exact change is proposed, why, with what validation and rollback? | **Explicit approval required** |

Default report state is insufficient evidence for adaptation; descriptive evaluation is not validation. In the initial app, the session report is a deterministic summary and the user can accept its factual interpretation, correct it, or defer. A decision is append-only, does not promote knowledge or authorize a config update. User can still manually pre-register capture settings for an independent new experiment. There is no autonomous proposer or adaptive execution endpoint yet.

## Required adaptation review (future proposal contract)

For any proposed change, show:

- **What I understood:** concise finding, scope, run IDs, evidence for and against, and what remains unknown.
- **What I want to change:** precise existing value/rule vs proposed value/rule; source or memory revision if relevant.
- **Why not retain the current behavior?** Baseline, held-out evaluation, sufficient evidence criteria, sample/coverage limitations, trade-offs.
- **How will we test it?** Next independent test, success/failure criterion, expiry and rollback plan.
- **Do you approve this exact experiment?** Approve / reject / revise / defer. Only explicit approval of a specific immutable version may allow a later experiment. Corrections generate a new proposal; approvals never transfer. A rejected/deferred proposal leaves live behavior and trusted memory untouched.

No fixed universal sample-size threshold is asserted before studying real observations. Define evidence thresholds and test design before analyzing outcomes. The AI may recommend more data or no change; it must not manufacture evidence or treat the operator's confirmation as validation.

## Storage

Use the local SQLite journal: immutable observations, pulses, capture configuration and research notes. Session review reports and human decisions are separate append-only records with run IDs and timestamps. Future validated knowledge and proposal versions will be separate records, not replacements for evidence. No market or private credentials are committed to Git. No external AI service sees market data by default.
