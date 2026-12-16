# MeetWise

**Evidence-linked meeting intelligence.** MeetWise turns meeting transcripts into searchable summaries, decisions and draft action items. Every claim links to the exact speaker turns that support it, proposals are kept separate from confirmed decisions, and owners or deadlines are never filled in unless the transcript states them. Nothing becomes "confirmed" without human approval.

> Status: **v0.1 in progress** (QMSum loader, B0 baseline with Claude Haiku 5.5, first evaluation). See [docs/proposal.md](docs/proposal.md) for the full plan and [PROGRESS.md](PROGRESS.md) for the weekly log.

Team: Vaibhav Malhotra, Anna Kachkaeva, Oleg Rublevskii (DSC 120B, Project 2).

## Architecture

```mermaid
flowchart LR
    A[Transcript upload / QMSum] --> B[Parser: turn IDs + offsets]
    B --> C[(SQLite / Postgres)]
    B --> D[Chunker + hybrid index<br/>BM25 + embeddings]
    D --> E[LLM: structured JSON,<br/>claims cite turn IDs]
    E --> F[Validators: citations,<br/>owner/date guard]
    F --> G[Human review queue<br/>versioned corrections]
    G --> C
    C --> H[FastAPI] --> I[Streamlit UI]
```

Details: [docs/proposal.md § 6](docs/proposal.md#6-architecture).

## Repository layout

```
docs/            proposal and design docs
src/meetwise/
  api/           FastAPI app
  ingest/        transcript parsers (text, QMSum JSON) and the QMSum split loader
  llm/           Claude client, mock client, response cache, pricing, cost log
  pipeline/      B0 baseline, deterministic guards
  retrieval/     BM25 over speaker turns (lexical floor)
  eval/          metrics (ROUGE, evidence recall) and the QMSum evaluation runner
  ui/            Streamlit app
  schemas.py     Turn, Meeting, Claim, ActionItem
scripts/         dataset download and utility scripts
eval/            evaluation entry point and fixed run configs
docs/reports/    evaluation reports (aggregate numbers only)
tests/           pytest suite and small synthetic fixtures
data/            git-ignored (datasets, DB, caches); labels/ holds reviewed labels
```

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev,ui]'
cp .env.example .env        # fill in your own keys locally; never commit .env
python scripts/download_qmsum.py   # fetch QMSum into data/raw/qmsum (git-ignored, ~100 MB)
```

### Claude API access (for real B0 runs)

The team model is **Claude Haiku 5.5** (`claude-haiku-5-5`). Each person uses their own credentials:

- Easiest: install the `ant` CLI and run `ant auth login` once (browser sign-in to a Claude Console account; no key to copy), **or**
- create an API key at <https://platform.claude.com/> and put it in `.env` as `ANTHROPIC_API_KEY=...`.

`.env` is git-ignored; never commit it. Without credentials every command still runs, using an offline **mock** model, and prints a warning; mock results are not model results. Set `LLM_PROVIDER=mock` to force the mock.

## Run

```bash
uvicorn meetwise.api.main:app --reload      # API on http://localhost:8000 (docs at /docs)
streamlit run src/meetwise/ui/app.py        # UI on http://localhost:8501
```

### Baseline (B0) and evaluation

```bash
python scripts/run_baseline.py                 # B0 on the first 3 QMSum test meetings
python scripts/run_baseline.py --meeting-ids ES2004a --query "What was decided about the price?"
python eval/run_qmsum_eval.py --config eval/configs/v0.1-small.json   # 3 meetings, 24 queries
python eval/run_qmsum_eval.py --config eval/configs/v0.1-test-full.json  # all 35 test meetings
```

Every LLM call is logged with tokens, USD cost and latency to `data/runs/<run>/calls.jsonl`. Runs stop before going over `MAX_RUN_COST_USD` (default $5). Responses are cached in `data/cache/llm/`, so re-running a config is free and reproducible. Reports with aggregate numbers go to `docs/reports/`.

Approximate cost on Haiku 5.5: the small config is about $0.03–0.05, the full test split under $1 (thinking tokens add some output cost).

## Test

```bash
make test      # or: pytest -q
make lint      # or: ruff check src tests scripts eval
```

Tests never call the API: the LLM is mocked.

CI runs both on every pull request.

## Data and licences

- QMSum (MIT; transcripts from AMI, ICSI and parliamentary sources with their own terms): <https://github.com/Yale-LILY/QMSum>. We **do not** commit dataset copies; see [docs/proposal.md § 5](docs/proposal.md#5-dataset-access-and-licence-review).
- Never commit API keys, private transcripts or dataset copies.

## Milestones

| Tag | Theme |
|---|---|
| v0.1 | Feasibility and baseline |
| v0.2 | Integrated end-to-end workflow |
| v1.0 | Tested product and final evidence |
