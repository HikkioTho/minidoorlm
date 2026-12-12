# OpenDoor

**Open the door. Find your house.**

OpenDoor is an adaptive AI learning engine. It is not meant to be just another chatbot.

The goal is to model how a learner learns, then use that model to generate personalized lessons, homework, learning questions, review schedules, projects, and next-best-action recommendations.

## Current beta

The public beta includes:

- Quick chat
- Learner profile creation
- Study and homework generation
- Intent normalization
- Learning questions
- Homework response review
- Local source retrieval when a knowledge base exists
- SQLite-backed learning-object seed knowledge base
- Guarded public beta mode
- Separate local-only clean lab mode



## Local React + Python run

Backend:

```bash
pip install -r requirements.txt
uvicorn backend_api:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

## Core idea

Most AI tutors answer questions.

OpenDoor should model the learner.

The system is being built around:

- learner profiles
- concept graphs
- misconception tracking
- retention scheduling
- source-grounded learning
- project-based assessment
- next-best-action learning paths

## Public beta vs clean lab

`opendoor_beta.py` is the guarded public beta.

`opendoor_clean.py` is a local-only no-filter clean lab used for development and rebuilding. It should not be deployed publicly.

To run clean lab locally:

```powershell
$env:OPENDOOR_ALLOW_CLEAN_LAB="local"
streamlit run opendoor_clean.py --server.port 8503
```

## Friends beta deploy

The deployed app is the React app plus its Python API, in one Docker service. The API serves the built React app from the same address, so learners' browsers only ever talk to OpenDoor.

**Render:** create a Blueprint from this repo. `render.yaml` builds the `Dockerfile`, checks `/api/health`, and generates the two privacy secrets. After the first deploy:

- Open `/api/health` and confirm `privacy.secrets_configured` is `true`.
- Fill in `[OPERATOR NAME]`, `[CONTACT EMAIL]` and `[JURISDICTION]` in `policies/` before inviting anyone.
- The free plan has no persistent disk, so accounts and saved progress reset on every deploy. For a real beta, use a paid plan and uncomment the `disk:` block in `render.yaml`.

**Anywhere else with Docker:**

```bash
docker build -t opendoor .
docker run -p 8000:8000 -e OPENDOOR_PSEUDONYM_SECRET=... -e OPENDOOR_DATA_KEY=... -v opendoor-runtime:/app/runtime opendoor
```

The Streamlit app (`streamlit run opendoor_beta.py`) still works for local use, but don't deploy it publicly: it trusts whatever email is typed into it.

## Chat lab (`/chat`)

A ChatGPT-style page served by the FastAPI backend, for talking to OpenDoor and for testing it.

```bash
# Windows:  double-click start_lab.bat      macOS/Linux:  ./start_lab.sh
# then open http://127.0.0.1:8000/chat
```

Pick a model with environment variables (keys are never stored in the repo):

| You set | You get |
| --- | --- |
| `ANTHROPIC_API_KEY` (optional `OPENDOOR_LLM_MODEL`) | Claude via the Anthropic API |
| `OPENDOOR_LLM_BASE_URL` + `OPENDOOR_LLM_MODEL` | Any OpenAI-compatible server: Ollama, LM Studio, vLLM, OpenAI |
| nothing | A retrieval baseline over the learning objects. It is a lookup, not a language model, and says so. |

**Modes.** *Guarded* is OpenDoor as users get it: `learning_guard` runs first and blocked prompts never reach the model. *Unlocked* skips OpenDoor's filter so you can see what the raw model does with a prompt. It only turns on when you start the backend with `OPENDOOR_UNLOCKED=1` **and** the request comes from the same machine. Every unlocked exchange is written to `runtime/redteam/chat_log.jsonl` with a shadow verdict of what the filter would have said, and a canary string in the system prompt flags system-prompt leaks.

Unlocked removes OpenDoor's filter, not the safeguards built into a hosted model. To test a model with no provider-side guardrails, point `OPENDOOR_LLM_BASE_URL` at a model you run yourself.

**Never** set `OPENDOOR_UNLOCKED` on a public deployment (Render). If you deploy `/chat` publicly with an API key configured, also set `OPENDOOR_REQUIRE_API_KEY=true` and `OPENDOOR_API_KEY`, or anyone can spend your key.

## Learner privacy

Learners tell OpenDoor what they don't know, so their data is private by default. `security/learner_privacy.py` enforces it:

- **Device keys.** The first device to set up an email (after accepting the Terms) gets a key. The API opens that learner's data only with it, so typing someone else's email gets nothing. An admin can reset a lost device: `python -m security.learner_privacy reset EMAIL`.
- **No emails at rest.** Data is stored under an HMAC of the email. Every log line passes through `scrub_emails`.
- **Encrypted text.** Session summaries, mistake notes and Streamlit profiles are encrypted with `OPENDOOR_DATA_KEY`.
- **Opt-in memory.** Nothing about a learner's progress is saved unless they turn on "Remember my progress". Turning it off erases what was saved.
- **Retention.** Learning data is erased after 30/90/180/365 days of inactivity (learner's choice, default 180). Run `python -m security.learner_privacy purge` on a schedule; the API also purges hourly on traffic.
- **Export and erase** from the Profile page, immediately, with no admin step.
- **No third parties** in the pages: fonts are self-hosted, no analytics.

Set `OPENDOOR_PSEUDONYM_SECRET` and `OPENDOOR_DATA_KEY` in production and never change them. `/api/health` reports `privacy.secrets_configured`. The Terms and Privacy Policy are in `policies/` (served at `/terms` and `/privacy`) and are drafts that need a lawyer's review before a public launch.

## Training at scale

`training/` holds the pipeline for large datasets, run on your own GPU (see `docs/training_at_scale.md`):

- `prepare_data.py`: licensed sources → cleaned, de-duplicated token shards (refuses learner data).
- `train_large.py`: trains MiniDoorLM from scratch, reading shards from disk; resumable.
- `export_teaching_jsonl.py` + `finetune_open_model.py`: LoRA fine-tune of an open model on OpenDoor's teaching style.
- `lesson_schema.py`, `clean_lessons.py`, `draft_lessons.py`, `review_lessons.py`, `build_finetune_set.py`, `evaluate_model.py`, `compare_evals.py`: the quality loop. One lesson format, model-drafted lessons that a person reviews, a test-question leak guard, and scored evaluations to compare fine-tunes.

Install with `pip install -r requirements-train.txt` (after a GPU build of PyTorch). The web app doesn't need any of it.
