# Architecture

Ikshif is a single Python process in front of a local model server, on one computer inside the clinic.

## Components

| Module | Responsibility |
| --- | --- |
| `server.py` | FastAPI app: serves the offline web UI, streams drafts over server-sent events, runs one draft at a time, sends strict security headers, optional staff PIN |
| `tasks.py` | The four tasks, their form fields, and the prompts that keep the model faithful to the clinician's text |
| `llm.py` | Streams from any OpenAI-compatible server on the box; strips `<think>` blocks; a deterministic mock backend for development and CI |
| `retrieval.py` | BM25 search over the clinic's Markdown playbook, split by heading, so every answer can cite its section |
| `arabic.py` | Normalisation (diacritics, alef and ya variants, Arabic-Indic digits), light stemming, script ratio |
| `safety.py` | Post-generation checks: new numbers, new doses, missing sections, wrong language, missing citations; redaction of identifiers |
| `audit.py` | Append-only, metadata-only JSONL audit log with an allow-list of fields |
| `power.py` | Reads battery state from Linux sysfs and switches to eco mode when low |
| `updates.py` | Ed25519-signed update bundles: build, verify, apply atomically |
| `evals.py` | The Arabic clinic-task test suite runner and reports |
| `labels.py` | Signed fitness labels built from reports (counts only), and merging labels across clinics |
| `corrections.py` | Opt-in, consented, redacted corrections dataset with receipts, withdrawal and export |

## Request flow

1. A staff member submits a task from the browser. The text exists only in the request.
2. For "Ask the playbook", the server retrieves the most relevant sections first.
3. The server builds the messages and checks the power state. Eco mode lowers the token limit.
4. The draft streams to the browser as it is generated. If another draft is running, the request waits its turn: a small CPU is fastest doing one thing at a time.
5. When the draft finishes, the safety checks run and their warnings are sent with the `done` event.
6. A metadata-only audit event is written. If the clinician signs off, a second event records that.

## Why these choices

- **OpenAI-compatible API, local only.** One interface covers llamafile, llama.cpp and Ollama, so a clinic can change model or runtime without changing Ikshif. The model listens on `127.0.0.1`, so phones never talk to it directly.
- **BM25, not embeddings.** No second model to download, run or update. It works well over a short playbook, handles Arabic with light normalisation, and its matches can be explained.
- **No build step, no CDN.** The UI is three static files. It loads on a cheap Android phone with no internet, and the Content Security Policy forbids any outside resource.
- **Server-sent events over `fetch`.** Drafts appear word by word, which matters when a CPU writes a few words per second, and it works over plain HTTP on a local network.
- **Deterministic checks, not a second model.** They are fast, predictable and testable, and they target the errors that matter most in clinical paperwork.
