# Ikshif · اكشف

*Ikshif (اكشف) is Egyptian Arabic for "get examined": what a patient hears before seeing the doctor. Here it is also what every model must do before it reaches a patient: sit an exam written by the clinic's own clinicians.*

**Clinics in the Global South supply AI's data and rent back the product. Ikshif lets them own the model, the data and the test of whether it works.**

Ikshif is an open-source, offline-first assistant for clinic paperwork in Arabic. It runs on one low-power computer inside the clinic, serves staff phones over the clinic's own Wi-Fi, and never sends patient data anywhere.

[![CI](https://github.com/elsayedm99/ikshif/actions/workflows/ci.yml/badge.svg)](https://github.com/elsayedm99/ikshif/actions/workflows/ci.yml)
![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)
![Status: prototype](https://img.shields.io/badge/status-prototype-orange)

[العربية](README.ar.md) · [Architecture](docs/ARCHITECTURE.md) · [Safety](docs/SAFETY.md) · [Test suite and labels](docs/EVALS.md) · [Data terms](docs/DATA_TERMS.md) · [Governance](docs/GOVERNANCE.md) · [Exit plan](docs/EXIT_PLAN.md) · [Deployment](docs/DEPLOYMENT.md)

<p align="center">
  <img src="docs/images/home.png" width="250" alt="Ikshif home screen in Arabic on a phone">
  <img src="docs/images/safety-check.png" width="250" alt="A structured visit note in which the safety check flags an antibiotic dose the clinician never wrote">
  <img src="docs/images/playbook.png" width="250" alt="An answer from the operating playbook with its sources">
</p>
<p align="center"><sub>Left to right: the home screen; a visit note where the safety check flags a dose the clinician never wrote (simulated model output, to show the check); a playbook answer with its sources (mock backend).</sub></p>

## Why

The clinics serving refugees and the urban poor in Egypt and Sudan are the last place today's AI reaches, and the place it could help most. Cloud AI assumes three things these clinics rarely have: a steady internet connection, a subscription budget, and the right to send patient data abroad. Egypt's Personal Data Protection Law now requires a licence before personal data leaves the country.

Small open-weight models now run on modest hardware, and [llamafile](https://github.com/mozilla-ai/llamafile) packages a model and its runtime into a single file. The model is no longer the hard part. What is missing is the layer around it, and the question of who owns what that layer produces.

## What clinics own

| | Today | With Ikshif |
| --- | --- | --- |
| **The model** | Rented from a foreign cloud, per seat or per word | An open model on the clinic's own box, offline, no subscription |
| **The test** | Model makers grade their own models, mostly in English | Clinicians run an open Arabic test suite and issue signed **fitness labels** per model and dialect |
| **The data** | Taken to train models elsewhere, without asking | Corrections kept only with patient consent, withdrawable by receipt, licensed on the clinics' own co-op terms |

All three are designed to outlive this project: see the [exit plan](docs/EXIT_PLAN.md).

## What it does

| Task | What staff do | What they get |
| --- | --- | --- |
| **Visit note** · ملاحظة الزيارة | Type or dictate rough notes in any dialect | A structured note in Modern Standard Arabic, with missing items listed |
| **Referral letter** · خطاب إحالة | Describe the reason and choose where to refer | A formal referral letter ready to sign |
| **Translate and simplify** · ترجمة وتبسيط | Paste instructions or notes | Plain Arabic for patients, formal Arabic, or English. **Off by default** until a model passes its part of the test suite on the clinic's box (`disabled_tasks`) |
| **Ask the playbook** · اسأل دليل التشغيل | Ask how the box or clinic policy works | A short answer citing the exact playbook section |

Ikshif does not diagnose, prescribe or triage. Every output is labelled as a draft, checked automatically, and unlocked for copying only after a clinician ticks that they reviewed it.

## Quick start (two minutes, no model needed)

```bash
git clone https://github.com/elsayedm99/ikshif.git && cd ikshif
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ikshif serve --mock
```

Open <http://localhost:8000>. The mock backend restructures your input without any model, so you can try the interface, streaming, safety checks and sign-off flow on any laptop.

## Public web demo

`app.py` runs Ikshif as a public demo on Vercel, so anyone can try the interface and safety checks with made-up notes. It is not how clinics run Ikshif: the demo sends text to a cloud copy of an open model (Qwen3.5 397B, the largest model in the same open family the clinic box runs, through [OpenRouter](https://openrouter.ai), restricted to providers that do not store prompts), so the page tells visitors to use synthetic notes only. Demo mode refuses corrections, keeps no logs, caps input length and rate-limits each visitor. The interface works in Arabic and English (button in the header, or add `?lang=en` to the link); drafts are always written in Arabic, the language of the clinic's records.

To deploy your own: import this repository in Vercel, add one environment variable, `IKSHIF_LLM_API_KEY`, holding an OpenRouter key with a monthly credit limit, and deploy. Without the key the demo uses the mock backend.

## Run it offline with a real model

```bash
./scripts/get-model.sh          # once, with internet: downloads a llamafile (~3.9 GB)
./scripts/start-model.sh        # model server on 127.0.0.1:8081, no internet needed
ikshif check                 # confirms the model answers, shows power and playbook status
./scripts/start-box.sh          # staff open http://<box-ip>:8000 on the clinic Wi-Fi
```

Ikshif talks to any OpenAI-compatible server on the box: llamafile, llama.cpp's `llama-server`, or Ollama (`--llm-base-url http://127.0.0.1:11434/v1`). Model profiles in `get-model.sh`:

| Profile | Model | Download | Suggested RAM |
| --- | --- | --- | --- |
| `small` | Qwen3.5 2B (Q8) | 2.9 GB | 4 to 8 GB |
| `default` | Qwen3.5 4B (Q5) | 3.9 GB | 8 GB |
| `quality` | Gemma 4 E4B (Q5) | 6.7 GB | 16 GB |
| `large` | Qwen3.8 27B (Q4) | 19.1 GB | 32 GB |

**Newer models.** Open models improve every few months, and Ikshif is not tied to any of them. To try one:

```bash
./scripts/get-model.sh https://huggingface.co/<org>/<repo>/resolve/main/<model>.llamafile   # or a .gguf
./scripts/start-model.sh
ikshif eval            # run the exam before staff use it
```

A `.gguf` file needs `llamafile` or llama.cpp's `llama-server` on your PATH. With Ollama, skip both scripts: `ollama pull <model>`, then `ikshif serve --llm-base-url http://127.0.0.1:11434/v1 --llm-model <model>`.

Arabic-first models such as QCRI's [Fanar](https://huggingface.co/QCRI/Fanar-1-9B) work too if you serve a GGUF build with `llama-server`. Choose a model by running the [test suite](#arabic-clinic-task-test-suite) on your own hardware, not by its general benchmark scores.

## How it works

```mermaid
flowchart LR
  subgraph Clinic["Clinic: patient data stays inside"]
    P["Staff phones<br/>clinic Wi-Fi"] -->|HTTP, optional PIN| W
    subgraph Box["Ikshif (one mini-PC)"]
      W["Web app<br/>FastAPI + offline UI"] --> T["Task prompts"]
      W --> R["Playbook search<br/>BM25, Arabic-aware"]
      W --> S["Safety checks<br/>numbers, doses, sections"]
      W --> A["Audit log<br/>metadata only"]
      W --> E["Power monitor<br/>eco mode on battery"]
      T --> M["Local model<br/>llamafile on 127.0.0.1"]
    end
  end
  U["Signed update bundle<br/>USB or brief link"] -->|Ed25519 verified| Box
```

More detail in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Safety by design

- **Faithful by instruction.** Prompts forbid adding findings, diagnoses, medicines, doses or numbers, and require `غير مذكور` ("not stated") for anything missing.
- **Checked on every draft.** Deterministic checks flag numbers or doses that are not in the clinician's text, numbers the clinician wrote that the draft dropped, a negative that became a positive ("مفيش ضيق تنفس" turning into "ضيق تنفس"), an allergy left out, missing sections, and output in the wrong language. Warnings appear above the sign-off box.
- **Human sign-off.** Copying is disabled until a clinician confirms they reviewed and corrected the draft.
- **No patient text stored by default.** Drafts live only in the browser tab. The audit log records the task type, timing, warning count and sign-off, never words; a test enforces this. The one exception, consented corrections, is opt-in, redacted and withdrawable.
- **Hidden reasoning removed.** Some small models "think out loud"; Ikshif strips that so staff only see the draft.
- **Safe by default on the network.** The model listens only on localhost, the web app sends a strict Content Security Policy, model output is inserted as text and never as HTML, and an optional staff PIN protects the API.

See [docs/SAFETY.md](docs/SAFETY.md) for the threat model and what the checks cannot catch.

## Arabic test suite and fitness labels

`evals/cases/` holds synthetic cases written the way clinicians in Egypt and Sudan actually write: colloquial Arabic, often mixed with English. Each case states what a faithful draft must and must not contain. For example, a malaria note whose test result is still pending must not say the result was positive or name a treatment.

```bash
ikshif eval                 # against the local model
ikshif eval --only visit_note --strict
```

Each run writes a Markdown and JSON report to `evals/reports/`. A clinician then turns it into a **fitness label**: a signed summary that holds counts only, with no case text, model output or patient data, so it is safe to share.

```bash
ikshif label build --reviewed-by "Dr. A, clinic lead" --hardware "mini-PC, 8 GB RAM" --key keys/signing-key.pem
ikshif label merge labels/*.json --trusted-keys trusted/        # the co-op's view across clinics
```

A model is labelled **fit** for a task only if at least 90% of cases pass and no case adds content the clinician never wrote. Labels from the mock backend can only say "pipeline test". See [docs/EVALS.md](docs/EVALS.md).

## Consented corrections: a dataset the clinic owns

Off by default. When a clinic switches on `corrections_enabled`, a clinician who has corrected a draft can save the pair (model draft, corrected text), but only after confirming the patient agreed and identifying details were removed. Phone numbers, ID numbers and e-mail addresses are masked automatically. The patient gets an eight-character receipt; quoting it deletes the record for good.

```bash
ikshif data count
ikshif data withdraw 7PR9-F93Q
ikshif data export --out corrections.jsonl --terms docs/DATA_TERMS.md
```

<p align="center"><img src="docs/images/consented-correction.png" width="300" alt="A corrected draft, the clinician sign-off, the patient-consent and de-identification checkboxes, and the receipt code shown after saving"></p>

Exports carry the co-op's [data terms](docs/DATA_TERMS.md) in their header. The clinics decide who may use the data and on what terms, for example by listing it on a platform where data holders set the terms and keep the licence fees.

## Signed offline updates

```bash
ikshif keygen --out keys                       # maintainers, once; keep the private key offline
ikshif bundle build ./release --key keys/signing-key.pem --out update.tar.gz --name playbook --version 2027.01
ikshif bundle verify update.tar.gz --pubkey signing-key.pub.pem
ikshif bundle apply  update.tar.gz --pubkey signing-key.pub.pem --dest /var/lib/ikshif/updates
```

A box refuses any bundle whose signature or file hashes do not match, and any path that would escape its folder.

## Project status

This is a working prototype, built to be co-designed with partner clinics. It is **not a medical device** and must not be used for diagnosis or treatment decisions.

**Next steps**
- [ ] Co-design the task list and wording with clinic staff in Egypt
- [x] First real-model run: Qwen3.5 4B (llamafile) on an 8 GB laptop, see [docs/EVALS.md](docs/EVALS.md#first-real-model-run)
- [ ] Run the test suite on candidate models on real clinic hardware, and publish the first fitness labels
- [ ] Grow the test suite with clinicians, using only synthetic or de-identified examples, and have clinicians review the current 20 cases
- [ ] Planted-error practice: drafts with a wrong dose, a dropped allergy or a reversed negative, to measure how many reviewers catch
- [ ] Agree the co-op data terms with partner clinics before switching on consented corrections
- [ ] On-box speech-to-text with whisperfile (needs local HTTPS so phone browsers allow the microphone)
- [ ] Rollback command and update channel for co-op maintainers
- [ ] Arabic and English operating playbook written with partner clinics

## Contributing

Issues and pull requests are welcome, especially new test cases from clinicians, dialect coverage, and reports from real hardware. See [CONTRIBUTING.md](CONTRIBUTING.md). Please never include real patient data anywhere in this repository.

## Licence and credits

Apache-2.0. Built on [llamafile](https://github.com/mozilla-ai/llamafile) by Mozilla.ai and [llama.cpp](https://github.com/ggml-org/llama.cpp). Model choices include Qwen, Gemma and QCRI's Fanar; each model has its own licence, so check it before deployment.
