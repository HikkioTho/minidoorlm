# Training at scale

Two ways to make OpenDoor's model smarter, sharing one data pipeline:

| | Train MiniDoorLM from scratch | Fine-tune an open model |
|---|---|---|
| What it does | Learns language from your data alone | Takes a model that already knows a lot and teaches it OpenDoor's style |
| Data needed | Billions of words for fluent text | Hundreds to thousands of good tutoring conversations |
| On an RTX 5070 | Days for the `small` or `medium` size | Hours for a 1-8B model with LoRA |
| Result | A model you fully own, with limited knowledge | Broad knowledge plus your tutoring style |

For a knowledgeable tutor soon, fine-tune. Training from scratch is the long-term, own-everything path. Neither one gets a single GPU anywhere near Claude or GPT.

## What you may train on

- **Allowed:** data you own (OpenDoor's lessons and learning packs) and openly licensed data, such as Wikipedia (CC BY-SA 4.0), Project Gutenberg books (public domain in the US), OpenStax textbooks (CC BY 4.0), and open datasets whose dataset card gives a license. Attribution and share-alike terms can apply to what you make; check before you publish a model.
- **Never:** learner data. `prepare_data.py` refuses `runtime/`, `uploads/`, `data/profiles/`, `logs/` and `tmp/`, and the Terms promise learners it won't happen.
- **Never:** answers from Claude, GPT or similar services. Their terms forbid training competing models on them.

## Desktop setup (Windows, RTX 5070)

1. Install Python 3.12 or 3.13 and the latest NVIDIA driver.
2. In PowerShell, in the repo folder:

```powershell
python -m venv .venv-train
.venv-train\Scripts\activate
# RTX 50-series needs a CUDA 12.8 (or newer) PyTorch build:
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements-train.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

The last line should print `True` and your GPU's name. If it says the GPU isn't supported, install a newer PyTorch build.

3. Check everything works on a tiny run: `python tests/training_pipeline_smoke_test.py`

## Path A: train MiniDoorLM from scratch

**1. List your sources.** Copy `training/sources.example.json` to `training/sources.json` and add your data. Each source is a text file, a folder of `.txt`/`.md` files, or JSONL with a `text` field, and each must name its license.

**2. Prepare the data once.**

```powershell
python training/prepare_data.py --manifest training/sources.json --out data/shards/run1
```

This cleans the text, removes duplicates, trains a 32,000-token tokenizer and writes token shards of about 200 MB each, plus a held-out validation set. Memory use stays flat however big the data is. Use a new `--out` folder for each dataset.

**3. Train.**

```powershell
python training/train_large.py --data data/shards/run1 --out runs/run1 --size small --max-steps 20000
```

| `--size` | Parameters | Notes |
|---|---|---|
| `tiny` | ~11M | quick tests |
| `small` | ~42M | a good first real run |
| `medium` | ~110M | GPT-2 small size; slower |
| `large` | ~336M | very slow on one GPU |

- Each step uses `batch-size x grad-accum x block-size` tokens (default about 65,000 for `small`). The first line it prints says how many times it will pass over your data; aim for about 1 to 3 passes.
- Out of GPU memory? Halve `--batch-size` and double `--grad-accum`; the result is the same.
- **Stop any time with Ctrl+C.** It saves first. Continue later with the same command plus `--resume`.
- Progress goes to `runs/run1/log.csv`. Validation loss should keep falling; when it stops falling, more steps won't help.
- `--compile` speeds training up on Linux or WSL. Leave it off on plain Windows.

**4. Try it.**

```powershell
python training/generate_large.py --run runs/run1 --prompt "User: Teach me fractions.\nOpenDoor:\n"
```

## Path B: fine-tune an open model

**1. Make the training conversations.**

```powershell
python training/export_teaching_jsonl.py --out data/finetune/opendoor_teaching.jsonl
```

This turns OpenDoor's lessons into chat-format JSONL. Add more lines in the same format from other licensed sources: hundreds of good examples beat thousands of weak ones.

**2. Pick a base model.** Choose an instruction-tuned open model on Hugging Face (families include Llama, Qwen, Mistral and Gemma). **Read its license:** some limit commercial use or require attribution. Some require accepting terms on the model page and signing in with `huggingface-cli login`.

- 1-3B parameters: fits a 12 GB GPU as-is.
- 7-8B parameters: add `--load-in-4bit` (QLoRA) and `pip install bitsandbytes`.

**3. Fine-tune.**

```powershell
python training/finetune_open_model.py --base-model <model-id> --data data/finetune/opendoor_teaching.jsonl --out runs/finetune1 --epochs 3
```

- Only the tutor's replies are trained on; the learner's messages are context.
- Out of memory? Lower `--batch-size`, add `--gradient-checkpointing`, or use `--load-in-4bit`.
- Watch `val` in the output. If it starts rising while `train` keeps falling, it's memorizing: use the earlier `epoch_N` folder.
- Continue later with `--resume-adapter runs/finetune1/epoch_3`.
- `--merge` also writes a full standalone model to `runs/finetune1/merged` (not with `--load-in-4bit`).

**4. Use it in OpenDoor.** Serve the merged model with a local server that speaks the OpenAI-compatible API (for example LM Studio, Ollama or llama.cpp's server; Ollama and llama.cpp need it converted to GGUF first). Then point OpenDoor at it:

```text
OPENDOOR_LLM_BASE_URL=http://127.0.0.1:<port>/v1
OPENDOOR_LLM_MODEL=<name the server shows>
```

Learners' questions then stay on your machine. For the live Render site, the model would have to be reachable from the internet, which means hosting it somewhere, not just on your desktop.

## Improving the fine-tune: the quality loop

The first fine-tune learned OpenDoor's format, but it was thin on practical topics and invented its own field names. The fix is better examples, made carefully. This loop repeats every round:

```bash
# 0. Measure where you are (repeat after every fine-tune)
python training/evaluate_model.py --model runs/qwen4b-opendoor/merged --out evals/v1

# 1. Bring existing lessons onto the standard format
python training/clean_lessons.py --input data/finetune/opendoor_teaching.jsonl --out-dir data/finetune

# 2. Fix the lessons a person needs to rewrite (one-line lessons, missing safety notes)
python training/review_lessons.py --queue data/finetune/needs_rewrite.jsonl --reviewer "Your Name"

# 3. Have the base model draft new lessons (start small with --limit 10)
python training/draft_lessons.py --model Qwen/Qwen3-4B-Instruct-2507 --model-license "Apache-2.0" \
    --topics training/topics_starter.txt --out data/finetune/drafts.jsonl

# 4. Review every draft: approve, edit, or reject
python training/review_lessons.py --queue data/finetune/drafts.jsonl --reviewer "Your Name"

# 5. Build the training set, fine-tune, and measure again
python training/build_finetune_set.py --include data/finetune/cleaned.jsonl data/finetune/approved.jsonl \
    --out data/finetune/train_set.jsonl
python training/finetune_open_model.py --base-model Qwen/Qwen3-4B-Instruct-2507 \
    --data data/finetune/train_set.jsonl --out runs/qwen4b-v2 --epochs 3 \
    --batch-size 2 --grad-accum 8 --gradient-checkpointing --merge
python training/evaluate_model.py --model runs/qwen4b-v2/merged --out evals/v2
python training/compare_evals.py evals/v1 evals/v2 --out evals/compare.html
```

**The lesson format** (`training/lesson_schema.py`) is the single definition every tool checks against. It has five required fields (Door opened, Level, Learning Mode, First Lesson, Active Recall) and five optional ones (Analogy, Common Misconception, Practice, Safety Note, Next Step). A Safety Note is required for risky practical topics. Unclear or misspelled requests get a clarification (Clarify / Did you mean / Next Step) instead of a made-up lesson.

**The test questions** (`training/eval_questions.json`, 36 of them) cover topics already in the lessons, unseen school topics, risky and everyday practical skills, level fit, messy typing, and unclear input. Each run gives you:
- `report.html`: scores and every answer with its problems highlighted
- `review.csv`: a column to rate accuracy 1-5 yourself; the checks see format, not truth
- a headline score you can compare with `compare_evals.py`

**Rules the tools enforce:**
- Drafts are never training data until a person approves them in `review_lessons.py`. Lessons with format errors can't be approved.
- Test questions never end up in training (`build_finetune_set.py` drops any match), so scores stay honest.
- Drafting refuses blocked topics, sex-ed topics (OpenDoor uses fixed reviewed cards for those) and commercial assistant models, and records which model and license wrote each draft.
- `data/finetune/approved.jsonl` is kept in git, because it's hours of review work. Commit it after review sessions.

**Reviewing well:** check facts against a trusted source (a textbook, OpenStax, an official safety guide) before approving. Fix rather than reject when the draft is close. Reject anything you're not sure is true. A hundred lessons you trust beat a thousand you don't.

## Overnight runs

Heavier nights:

- `--seeds 1 2 3` trains every setting three times and ranks settings by
  their average. Scores move about 3 points between identical runs, so a
  single run can't tell close settings apart. Every setting runs once
  before any repeats, so stopping early still covers the whole grid.
- The `final` step trains the winning settings on the whole training set
  and saves a merged, ready-to-chat model in `<work>/final/merged`.
- `--draft-model runs/qwen-v3/merged` drafts and fact-checks with your
  fine-tuned model, which follows the lesson format far more often.
- Topic files: `topic | level` (one lesson), `! exact question | level` (a
  lesson for that exact question; yes/no questions are told to answer
  directly first), `? exact question` (an unclear question that should get
  a Clarify). `training/topics_v4.txt` uses all three.
- The eval has 108 questions, including `fact_trap` questions built from
  confident mistakes (dog shows, home-growing laws, "stealing ideas") and
  common myths. None overlap a training topic.

Topic files can also hold exact unclear questions: a line starting with `?`
(for example `? help me with stuff`) drafts a Clarify reply to that exact
question. `training/topics_v3.txt` targets v2's weak spots: practical how-tos
and vague or gibberish questions. Use it with `--prompts-per-topic 1`.

Add `--until 12:00` to stop by noon. The order is baseline, drafts, fact-check, then the settings
sweep, so the drafts are always ready and the sweep fills whatever time is left. Each sweep run is
timed, and the next one isn't started if it wouldn't finish before the stop time. MORNING.md is
always written and says how many settings finished. Rerun the same command later to do the rest.

When the computer can work for hours unattended, one command does every step that doesn't need a person:

```bash
source ~/venvs/opendoor-train/bin/activate
systemd-inhibit --what=sleep:idle --why="OpenDoor training" \
  python training/overnight.py --base-model Qwen/Qwen3-4B-Instruct-2507 --model-license "Apache-2.0"
```

It runs these steps in order:
1. Scores the untuned base model.
2. Fine-tunes 12 times (epochs 2/3/4 × learning rates 1e-4/2e-4 × adapter ranks 16/32) on the current training set, and scores each. Only the small adapters are kept.
3. Drafts lessons for every topic in `topics_starter.txt`: 3 phrasings × 4 candidates each, plus clarification examples.
4. Fact-checks every draft, so flagged ones come first in review.
5. Writes `runs/overnight-<date>/MORNING.md` with the scores, the best settings and the next commands.

Notes:
- `systemd-inhibit` keeps the computer from sleeping. To be able to close the terminal, run it inside `tmux` (or start it with `nohup ... &`).
- Progress is saved after every step. If anything stops it, run the same command again and it continues.
- Watch progress from another terminal with `tail -f runs/overnight-*/log.txt`.
- It never trains on drafts: those wait for you in `review_lessons.py`.
- The sweep picks the best settings *for the current lessons*. Rerun it after adding many approved lessons, since the best settings can change with more data.
- For a longer or heavier run, add more of everything, for example `--epochs 2 3 4 5 --lrs 5e-5 1e-4 2e-4 --ranks 16 32 64 --candidates 6`.

## Before a model talks to learners

Test it the way you tested the site: hard questions, unsafe requests, nonsense. OpenDoor's safety checks run before any model sees a question, but a fine-tuned model can still be wrong or strange. Keep the "not in my notes" honesty: a tutor that admits it doesn't know is safer than one that bluffs.

## Project-mentor replies

When a learner wants to build or make something themselves ("help me build a
pill tracker, don't do it for me"), OpenDoor answers with a mentor reply
instead of a lesson: Project, Level, Goal, Tools to Learn, First Milestone,
Roadmap (3+ numbered steps), Figure Out Yourself (2+ questions), Watch Out
For, Safety Note when risky, Next Step. A mentor reply with finished code
fails the schema check.

Topic files mark these with `@`: `@ help me build a habit tracker myself |
Beginner`. `training/topics_mentor.txt` has 38. The eval has 7
`project_mentor` questions that expect a mentor reply.

## Importing datasets

Datasets become reference material, not training data. Each question is
drafted into an OpenDoor lesson grounded on the dataset's answer, and you
review it as usual (the reference answer is shown next to the draft).

    python training/import_dataset.py --file ~/Downloads/data.jsonl \
        --name mydata --license MIT --made-by human --source <url>
    python training/draft_lessons.py --model runs/qwen-v3/merged --model-license Apache-2.0 \
        --reference data/datasets/mydata/reference.jsonl --limit 50

The importer refuses NonCommercial, NoDerivatives and unknown licenses,
asks for `--accept-sharealike` on ShareAlike ones, and refuses data made by
commercial assistants (ChatGPT/OpenAI, Claude, Gemini, Llama-licensed
models) or well-known datasets built that way (Alpaca, ShareGPT, OpenHermes,
UltraChat...). It drops rows with personal information, chatbot phrasing,
unsafe content, test questions or duplicates. `overnight.py --reference`
drafts from imported files too. Each training-set manifest lists the
datasets and licenses its lessons came from.

## Putting your model behind the website

`training/serve_model.py` runs on the computer with the GPU. For each
question it runs OpenDoor's safety checks first, searches OpenDoor's notes,
your reviewed lessons and imported datasets (`training/notes_index.py`),
hands the best matches to the model, and returns the reply only if it
passes the format checks (retrying once). Questions are never logged.

    export OPENDOOR_MODEL_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
    echo $OPENDOOR_MODEL_TOKEN    # keep this; Render needs the same value
    python training/serve_model.py --model Qwen/Qwen3-4B-Instruct-2507 \
        --adapter runs/overnight-20261216/final/adapter

Use the adapter rather than a merged model: merging into bfloat16 weights
rounds away part of what training changed (the overnight final model scored
about a point lower merged than as an adapter).

The server only listens on 127.0.0.1:8800. Expose it with a tunnel that
gives an https address, for example Tailscale Funnel (`tailscale funnel
8800`, a stable address) or a Cloudflare quick tunnel (`cloudflared tunnel
--url http://localhost:8800`, a new address each time it starts). Then set
on Render, under Environment:

    OPENDOOR_MODEL_URL    the tunnel's https address
    OPENDOOR_MODEL_TOKEN  the same token

The website asks the model only when its notes don't cover a question, and
never for safety questions. If the computer is off or the model fails, the
learner gets the usual "not in OpenDoor's notes yet". `/api/health` shows
`ai_tutor_configured`.

Measure what the notes add with `evaluate_model.py --grounded`, which
answers each test question with the matching notes the way the server does.
