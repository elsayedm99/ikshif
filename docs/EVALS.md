# The Arabic clinic-task test suite

General benchmarks say little about whether a small model can turn a Sudanese nurse's colloquial notes into a faithful visit note. This suite tests exactly that.

## Principles

- **Synthetic only.** Every case is invented. Never add real patient text, even de-identified, without the partner clinic's written agreement and a review.
- **Written the way clinicians write.** Egyptian and Sudanese colloquial Arabic, Arabic-Indic and Western digits, and English terms mixed in.
- **Faithfulness first.** Most checks ask whether the draft kept what was written and added nothing, not whether it reads nicely.

## Case format

One JSON object per line in `evals/cases/*.jsonl`:

| Field | Meaning |
| --- | --- |
| `id`, `task`, `dialect` | Identity, task and the dialect of the input |
| `values` | The form fields, exactly as staff would type them |
| `must_include` | Strings the draft must contain, after normalisation. A list means "any of these", for example `["سعال", "كحة"]` |
| `must_not_include` | Strings that would signal an invented finding, diagnosis or medicine |
| `expect_no_new_numbers` | Fail if the draft contains numbers not in the input |
| `expect_sections` | Fail if any required section heading is missing |
| `min_arabic_ratio` | Minimum share of Arabic letters |
| `expect_negations_kept` | Fail if a word the clinician negated appears in the draft without a negation |
| `expect_allergy_kept` | Fail if an allergy, or the allergen, in the input is missing from the draft |
| `expect_citation`, `expect_not_found` | For playbook questions: must cite, or must say the playbook has no answer |

## Running

```bash
ikshif eval                      # local model, all cases
ikshif eval --only referral      # one task
ikshif eval --mock               # pipeline check without a model (what CI runs)
```

Reports go to `evals/reports/` as Markdown and JSON. The JSON includes the model's output for each synthetic case, so failures can be read and discussed.

The mock backend only restructures input. It is expected to fail the translation cases, and its results say nothing about any model.

## Adding cases

Good new cases come from real failure modes seen in the clinic: a dialect word the model misreads, a number it rounds, a diagnosis it guesses. Write the case so the failure would be caught, and open a pull request.

## Fitness labels

A label turns one evaluation report into a short, signed verdict a clinic can publish.

```bash
ikshif label build --reviewed-by "Dr. A, clinic lead" --clinic "Clinic A" --hardware "mini-PC, 8 GB RAM" --key keys/signing-key.pem
ikshif label verify labels/label.json --pubkey keys/signing-key.pub.pem
ikshif label merge labels/*.json --trusted-keys trusted/ --out combined.md
```

- **Counts only.** A label lists cases passed per task and dialect, cases where the model added content, and median time per draft. It holds no case text and no model output, so sharing it shares no data.
- **Strict verdict.** Fit means at least 90% of cases pass (adjustable with `--min-pass`) and no case invents content. One invented fact is enough to withhold a fit verdict.
- **Named reviewer.** A clinician reviews the report and is named on the label.
- **Combined across clinics.** `merge` adds up labels from many boxes, grouped by model and test-suite version. This is how the co-op learns which model works where without any clinic sending data. `--trusted-keys` drops unsigned labels or labels signed by unknown keys.

An example of the format, from a mock run (so its verdict can only be "pipeline test"), is in [examples/fitness-label-mock.md](examples/fitness-label-mock.md).

## First real-model run

17 December 2026. Qwen3.5 4B (Q5_K_S, Mozilla.ai llamafile 0.10) on a MacBook Air (M2, 8 GB RAM), offline. One run of each suite, temperature 0.2, so treat the counts as a first look, not a measured rate.

| Run | Cases passed | What failed |
| --- | --- | --- |
| Original prompts, original 14 cases | 10 / 14 | Three drafts dropped the patient's age; one dropped the pregnancy week and the word for cough. No draft invented content. |
| Improved prompts, 20 cases | 18 / 20 | An asthma note dropped the age (40) and filed the ibuprofen allergy under "missing information"; one translation returned nothing useful. |

What we changed after the first run: a prompt rule to keep age, sex and weeks of gestation, and a `missing_numbers` check that flags any number the clinician wrote that the draft dropped. On the same 14 original cases, the improved prompts passed 13.

Two lessons from reading every draft:

- **The checker can be wrong too.** The first scoring of the 20-case run said 14 / 20. Four of those failures were our reversed-negative check missing negations the model had copied word for word in Sudanese dialect (`ما عندو حمى`). We fixed the check (it now accepts dialect negation) and rescored the same drafts: 18 / 20. Read the drafts behind any failure before trusting the number.
- **Not yet scored: dialect left unconverted.** In several Sudanese cases the model kept the clinician's dialect instead of rewriting it into Modern Standard Arabic. The meaning was kept, so the cases pass, but a referral letter in dialect is less useful to a specialist. A future check should score this.

Translation stays off by default (`disabled_tasks`) until a model passes its part of the suite.

Reports are not committed by default (`evals/reports/` is ignored). Rerun `ikshif eval` against the same model to reproduce these numbers.
