# Safety

Ikshif is administrative tooling for clinicians. It is not a medical device and makes no clinical decisions.

## Scope

In scope: restructuring notes the clinician wrote, drafting referral letters from them, translating and simplifying text, and answering questions from the clinic's own operating playbook.

Out of scope, by design: diagnosis, treatment or dose recommendations, triage, and any answer drawn from the model's general knowledge.

## Controls

| Risk | Control | Where |
| --- | --- | --- |
| The model invents a finding, number or dose | Prompt rules; `new_numbers` and `new_dose` checks; test cases with `must_not_include` | `tasks.py`, `safety.py`, `evals/cases` |
| The model reverses a negative or drops an allergy or number | Prompt rules; `reversed_negative`, `dropped_allergy` and `missing_numbers` checks; test cases with `expect_negations_kept` and `expect_allergy_kept` | `tasks.py`, `safety.py`, `evals/cases` |
| A task is used before it has been tested | Translation is off by default (`disabled_tasks`); the server refuses disabled tasks | `config.py`, `server.py` |
| A draft is used without review | Draft banner; copying locked until sign-off; sign-off recorded in the audit log | `static/app.js`, `server.py` |
| Patient data leaks from the box | No patient text written to disk by default; metadata-only audit allow-list; model on localhost only; no outside network calls | `audit.py`, `scripts/start-model.sh` |
| Consented corrections expose a patient | Off by default; clinician confirms consent and removal of identifiers; automatic redaction; owner-only file permissions; withdrawal by receipt; exports carry the co-op's terms | `corrections.py`, `docs/DATA_TERMS.md` |
| A model is judged fit on weak evidence | A fit verdict needs at least 90% of cases passing and zero cases with invented content; labels are signed and name their reviewer; mock runs can never claim fitness | `labels.py` |
| Someone on the Wi-Fi uses the box | Optional staff PIN with an HttpOnly cookie and slowed retries | `server.py` |
| Model output injects markup into the page | Output inserted as text, never HTML; strict Content Security Policy | `static/app.js`, `server.py` |
| A tampered or partial update | Ed25519 signature, per-file SHA-256, path-traversal and link checks, atomic install | `updates.py` |
| A stolen device | No stored patient text; full-disk encryption recommended in deployment | `docs/DEPLOYMENT.md` |

## What the checks cannot catch

The checks flag new numbers and doses, dropped numbers, dropped allergies, and the commonest reversed negative: a word the clinician negated (مفيش، ما في، ما عندو، لا يوجد، no, denies) that the draft states with no negation nearby. They are word-level heuristics. If the draft rephrases the symptom (ترجيع becoming قيء), the reversed-negative check cannot follow it, and it cannot tell whether a sentence changed meaning in other ways. They do not judge clinical correctness. This is why every draft needs a clinician's review and sign-off, and why the test suite includes cases aimed at exactly these failures.

## Reporting a problem

If a draft adds information that was not in the clinician's text, record the date, task and type of error, with no patient details, and open an issue. Security problems: see [SECURITY.md](../SECURITY.md).
