# Multimodal Notification Router

A production-oriented AI system that decides whether an incoming message should
interrupt the user now (`notify`), wait for a later summary (`digest`), or be
suppressed (`mute`). The router combines multimodal understanding, personalized
context, historical retrieval, specialist scoring, deterministic safety
guardrails, and structured LLM reasoning.

Built as an AI engineering project around the HackerRank Orchestrate Message
Notification Router challenge.

## Why this project

Notification routing is not just text classification. The same message may be
urgent for one person, irrelevant for another, and suspicious for a third. A
useful decision depends on the message as well as:

- the relationship between sender and recipient;
- the recipient's historical behavior and notification preferences;
- group and business context;
- sender credibility and safety signals;
- similar historical messages and their outcomes;
- text, image, poster, screenshot, and voice-note content.

This implementation models routing as contextual decision-making with evidence,
not as a single zero-context classifier.

## Key capabilities

- **Multimodal analysis** — text understanding, image/OCR/vision processing,
  and voice-note transcription and interpretation.
- **Personalized context** — user behavior, notification tolerance, DND state,
  group membership, business relationships, and recent notification fatigue.
- **Hybrid retrieval** — lexical BM25 and OpenRouter embeddings retrieve
  relevant historical messages for evidence-backed decisions.
- **Specialist scoring** — urgency, importance, trust, preference, risk, and
  fatigue experts provide explicit decision signals.
- **LLM adjudication** — structured OpenRouter prompts combine content,
  profiles, evidence, and expert scores.
- **Safety guardrails** — deterministic protections for phishing, OTP theft,
  fake verification, suspicious domains, and dangerous forwarding patterns.
- **Explainable output** — every decision includes a reason, calibrated
  confidence, and relevant historical evidence IDs.
- **Operational resilience** — caching, retries, atomic CSV writes,
  deterministic fallbacks, schema validation, and frozen dependencies.

## Architecture

```mermaid
flowchart TD
    A[Incoming message] --> B{Media type}
    B -->|Text| C[Text analyzer]
    B -->|Image| D[OCR and vision analyzer]
    B -->|Voice| E[Audio transcription and analyzer]

    C --> F[Content signals]
    D --> F
    E --> F

    G[User, group and business data] --> H[Personalized context]
    I[Message and event history] --> J[BM25 and embedding retrieval]

    F --> K[Specialist experts]
    H --> K
    J --> K

    K --> L[Deterministic decision baseline]
    L --> M[OpenRouter structured adjudication]
    M --> N[High-precision safety guardrails]
    N --> O[Action, type, reason, confidence, evidence]
```

The LLM can resolve ambiguous cases, but it cannot override high-confidence
safety rules. If an external model is unavailable, the router falls back to a
deterministic path while preserving the output contract.

## Output contract

For every incoming message, the system generates:

| Field | Description |
|---|---|
| `message_id` | Unique incoming message identifier |
| `action` | `notify`, `digest`, or `mute` |
| `message_type` | Predicted semantic category |
| `reason` | Concise human-readable explanation |
| `confidence` | Calibrated value from `0` to `1` |
| `evidence_message_ids` | Relevant historical messages, or `none` |

## Technology stack

- Python 3.11/3.12
- OpenRouter API
- OpenAI text embeddings through OpenRouter
- Gemini vision/audio models through OpenRouter
- BM25 and semantic retrieval
- Jinja2 structured prompt templates
- `uv` for dependency locking and reproducibility
- Pytest and Ruff for quality control

Default model configuration:

| Responsibility | Model |
|---|---|
| Embeddings | `openai/text-embedding-3-small` |
| Decision reasoning | `openai/gpt-4o-mini` |
| Image understanding | `google/gemini-2.5-flash-lite` |
| Audio understanding | `google/gemini-2.5-flash-lite` |

All models are configurable through environment variables.

## Project structure

```text
.
├── code/
│   ├── main.py                  # CLI entry point
│   ├── pyproject.toml           # uv project configuration
│   ├── uv.lock                  # reproducible dependency lock
│   ├── requirements.txt         # pip-compatible environment
│   ├── evaluation/              # sample evaluation and API smoke test
│   ├── tests/                   # contract and behavior tests
│   └── src/
│       ├── analyzers/           # text, image, OCR, voice and sender analysis
│       ├── data/                # loading, validation, joins and indexes
│       ├── decision/            # deterministic and LLM arbitration
│       ├── experts/             # urgency, trust, risk, preference and fatigue
│       ├── features/            # personalized contextual features
│       ├── llm/                 # prompts and OpenRouter integration
│       ├── retrieval/           # BM25, embeddings and hybrid ranking
│       └── output/              # validated atomic CSV writer
├── dataset/                     # challenge data and generated predictions
├── DATASET_SCHEMA_ANALYSIS.md   # relational schema analysis
└── EDA_RESULTS.md               # exploratory data analysis
```

See [`code/README.md`](code/README.md) for the complete implementation,
configuration, evaluation, troubleshooting, and reproducibility guide.

## Quick start with uv

Run the commands from the repository root.

```bash
uv sync --project code --frozen
```

Create a local `.env` file:

```dotenv
OPENROUTER_API_KEY=your_key_here
```

The compatibility alias `OPEN_ROUTER_KEY` is also supported. Secrets and local
runtime artifacts are excluded by `.gitignore`.

Verify API connectivity:

```bash
uv run --project code python code/evaluation/openrouter_smoke.py
```

Evaluate on the labelled sample without touching the final output:

```bash
uv run --project code python code/evaluation/main.py --llm
```

Generate predictions for all incoming messages:

```bash
uv run --project code python code/main.py
```

## Offline mode

The complete output path can be exercised without an external API:

```bash
ROUTER_USE_LLM=0 uv run --project code python code/main.py
```

Offline mode uses deterministic hashed embeddings and rule-based media
fallbacks. The OpenRouter path remains the intended production configuration.

## Evaluation and validation

The evaluation harness reports:

- action accuracy and macro-F1;
- message-type accuracy and macro-F1;
- exact joint accuracy;
- confidence calibration error;
- evidence precision, recall, and F1;
- reason coverage.

On the provided 30-message labelled sample, the validated system achieved 100%
action accuracy, 100% message-type accuracy, and 100% exact joint accuracy.
These figures describe the supplied development sample and are not presented as
hidden-test or production performance.

Run the quality checks with:

```bash
uv run --project code --extra dev pytest code/tests -q
uv run --project code --extra dev ruff check code
python3 -m compileall -q code
```

## Engineering decisions

### Context before content

Relationships and historical behavior often carry more predictive value than
message wording alone. The pipeline therefore builds personalized context before
the final decision.

### Retrieval before reasoning

Only relevant historical messages are added to the decision context. This keeps
prompts focused and makes `evidence_message_ids` meaningful.

### Rules around probabilistic models

Deterministic guardrails protect critical safety behavior, while the LLM handles
contextual ambiguity and produces structured output.

### Reproducibility by default

The project includes a frozen `uv.lock`, explicit model configuration, cached
request results, deterministic fallbacks, contract tests, and exact terminal
commands for evaluation and generation.

## Limitations

- Sample metrics are based on a small labelled development set.
- Cloud-model behavior may change when providers update model versions.
- Local OCR and ASR fallbacks require the optional `full` dependency group.
- Real-world deployment would require privacy review, encrypted storage,
  monitoring, feedback loops, and continuous calibration.

## Challenge context and attribution

This portfolio implementation was developed by **KPATCHA Josue** for the
HackerRank Orchestrate Message Notification Router challenge. The challenge
statement, starter dataset, and media assets were supplied as challenge
materials by HackerRank and remain subject to any terms attached to those
materials. The architecture, routing pipeline, retrieval system, prompts,
evaluation tooling, tests, and reproducibility setup in `code/` are the project
implementation presented here.

This project is not affiliated with or endorsed by WhatsApp or Meta.

## License

The original implementation is available under the [MIT License](LICENSE).
Challenge-provided data and media may be governed by separate terms.
