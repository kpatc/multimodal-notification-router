# Message Notification Router

Production-oriented hybrid AI system that routes incoming WhatsApp messages to
`notify`, `digest`, or `mute`. It combines personalized metadata, historical
behavior, multimodal analysis, hybrid retrieval, expert scores, deterministic
safety rules, and an OpenRouter LLM adjudicator.

The implementation reads participant-facing files from `dataset/` and writes
the exact six-column submission file `dataset/output.csv`.

## Architecture

```text
messages.csv + user/group/business/history tables
                         │
                         ▼
                  validated data index
                         │
              ┌──────────┼──────────┐
              ▼          ▼          ▼
          text rules   image AI   audio AI
                       OCR/VLM     ASR/VLM
              └──────────┼──────────┘
                         ▼
       urgency · importance · trust · preference
                 fatigue · risk experts
                         │
              BM25 + OpenRouter embeddings
                         │
                         ▼
              deterministic rule decision
                         │
              OpenRouter JSON adjudication
                         │
             high-precision rule guardrails
                         │
                         ▼
 action · message_type · reason · confidence · evidence
```

Safety decisions such as OTP theft, fake verification, phishing, suspicious
domains, and dangerous forwarding patterns cannot be overridden by the LLM.
For lower-risk ambiguity, the LLM receives the current content, personalized
profiles, retrieved historical evidence, and all expert scores.

## Repository layout

```text
code/
├── main.py                    # submission entry point
├── pyproject.toml             # uv project and dependency groups
├── uv.lock                    # reproducible dependency lock
├── requirements.txt           # pip-compatible full environment
├── evaluation/
│   ├── main.py                # sample-only evaluation; never writes output.csv
│   └── openrouter_smoke.py    # key + embeddings connectivity test
├── tests/test_pipeline.py
└── src/
    ├── analyzers/             # text, image/OCR/vision, voice/ASR
    ├── config/                # environment-driven settings
    ├── data/                  # CSV loading, validation, joins, indexes
    ├── decision/              # rule/LLM arbitration
    ├── experts/               # urgency, importance, trust, preference, fatigue, risk
    ├── explanation/           # concise human-readable reasons
    ├── features/              # user, group, business, history features
    ├── llm/                   # Jinja prompts, OpenRouter structured outputs
    ├── models/                # typed dataclasses
    ├── output/                # exact CSV contract writer
    └── retrieval/             # BM25, embeddings, hybrid selection
```

The repository root must contain the provided `dataset/` directory next to
`code/`.

## Requirements

- Python 3.11 or 3.12
- [`uv`](https://docs.astral.sh/uv/) recommended
- An OpenRouter API key for the production multimodal path
- Internet access for the first OpenRouter run

The production OpenRouter path only needs the base environment. The `full`
extra installs local EasyOCR/faster-whisper and data/retrieval libraries for
offline fallbacks and experimentation.

## Reproducible setup with uv

Run all commands from the repository root.

Install the locked base environment:

```bash
uv sync --project code --frozen
```

Install local multimodal fallbacks and development tools:

```bash
uv sync --project code --frozen --extra full --extra dev
```

If the lock file must be refreshed intentionally:

```bash
uv lock --project code
```

### pip alternative

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r code/requirements.txt
```

## Configuration

Create `.env` in the repository root. It is ignored by git and excluded from
`code.zip`.

```dotenv
OPENROUTER_API_KEY=your_key_here
# OPEN_ROUTER_KEY is also accepted for compatibility.

OPENROUTER_EMBEDDING_MODEL=openai/text-embedding-3-small
OPENROUTER_REASONING_MODEL=openai/gpt-4o-mini
OPENROUTER_VISION_MODEL=google/gemini-2.5-flash-lite
OPENROUTER_AUDIO_MODEL=google/gemini-2.5-flash-lite

ROUTER_TOP_K_HISTORY=1
ROUTER_LLM_TEMPERATURE=0.1
ROUTER_LLM_TIMEOUT_SECONDS=60
```

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | unset | OpenRouter bearer token |
| `OPEN_ROUTER_KEY` | unset | compatible key alias |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | API base URL |
| `OPENROUTER_EMBEDDING_MODEL` | `openai/text-embedding-3-small` | semantic retrieval |
| `OPENROUTER_REASONING_MODEL` | `openai/gpt-4o-mini` | final structured decision |
| `OPENROUTER_VISION_MODEL` | `google/gemini-2.5-flash-lite` | OCR/image understanding |
| `OPENROUTER_AUDIO_MODEL` | `google/gemini-2.5-flash-lite` | audio transcription/analysis |
| `ROUTER_USE_LLM` | `1` when a key exists | enable OpenRouter path |
| `ROUTER_TOP_K_HISTORY` | `1` | evidence count |
| `ROUTER_LLM_TIMEOUT_SECONDS` | `60` | API/media timeout |

Secrets are never included in prompts, outputs, logs, caches, or archives.

## Verify OpenRouter before a full run

This sends a minimal embedding request and checks batch dimensions:

```bash
uv run --project code python code/evaluation/openrouter_smoke.py
```

Expected shape:

```text
embedding_ok model=openai/text-embedding-3-small dimensions=1536 ...
batch_ok count=40 dimensions=1536
```

## Evaluate on labelled samples

Offline deterministic baseline:

```bash
uv run --project code python code/evaluation/main.py
```

Real OpenRouter evaluation with embeddings, image understanding, audio
transcription, prompts, and LLM arbitration:

```bash
uv run --project code python code/evaluation/main.py --llm
```

The evaluator reads only `dataset/sample_messages.csv`. It never writes
`dataset/output.csv`. By default it writes diagnostics to
`code/evaluation/sample_predictions.csv`; disable that with `--no-save`.

Reported metrics include action accuracy/macro-F1, message-type
accuracy/macro-F1, joint accuracy, confidence error, evidence
precision/recall/F1, and reason coverage.

## Generate the submission

After the evaluation passes:

```bash
uv run --project code python code/main.py
```

This processes every row in `dataset/messages.csv` and atomically produces the
required columns in `dataset/output.csv`:

```text
message_id,action,message_type,reason,confidence,evidence_message_ids
```

Fully offline deterministic fallback:

```bash
ROUTER_USE_LLM=0 uv run --project code python code/main.py
```

The offline path uses deterministic hashed embeddings and rule-based media
fallbacks. It is useful for testing but the OpenRouter path is the intended
competition submission path.

## Tests and quality checks

```bash
uv run --project code --extra dev pytest code/tests -q
uv run --project code --extra dev ruff check code
python3 -m compileall -q code
```

The tests cover output schema and row coverage, allowed values, confidence
ranges, valid historical evidence IDs, OTP social engineering, and forwarded
phishing behavior.

## Reliability and caching

OpenRouter embeddings, decisions, OCR/vision results, and audio transcripts are
cached under `code/.cache/`. Cache keys include the selected model and request
content. This makes retries fast and deterministic while avoiding repeated API
charges. The cache is ignored by git and excluded from the submission archive.

API failures emit visible diagnostics and fall back safely. Embedding fallback
is dimension-consistent: documents and queries always use the same backend.
Transient decision failures are retried before the deterministic rule result is
used.

## Submission artifacts

Submit:

1. `code.zip` — source, prompts, configs, README, tests, lock file.
2. `dataset/output.csv` — final predictions.
3. `$HOME/hackerrank_orchestrate_august26/log.txt` — chat transcript.

Never include `.env` or API credentials in an archive.

## Troubleshooting

- **401 Unauthorized:** verify `OPENROUTER_API_KEY`/`OPEN_ROUTER_KEY` and remove
  surrounding whitespace.
- **400 embedding request:** keep the provided batching logic and avoid empty
  embedding inputs.
- **Media timeout:** leave `ROUTER_LLM_TIMEOUT_SECONDS=60` or increase it for
  unusually large files.
- **Slow first run:** the initial history index and media analysis are cached;
  later runs are much faster.
- **No OpenRouter access:** set `ROUTER_USE_LLM=0` to exercise the deterministic
  fallback and validate the output contract.
