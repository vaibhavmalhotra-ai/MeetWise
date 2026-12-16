# MeetWise

**Evidence-linked meeting intelligence.** MeetWise turns meeting transcripts into searchable summaries, decisions and draft action items. Every claim links to the exact speaker turns that support it, proposals are kept separate from confirmed decisions, and owners or deadlines are never filled in unless the transcript states them. Nothing becomes "confirmed" without human approval.

> Status: **pre-v0.1** (proposal + skeleton). See [docs/proposal.md](docs/proposal.md) for the full plan and [PROGRESS.md](PROGRESS.md) for the weekly log.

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
  ingest/        transcript parsers (text, QMSum JSON)
  pipeline/      retrieval, LLM calls, deterministic guards
  ui/            Streamlit app
  schemas.py     Turn, Meeting, Claim, ActionItem
scripts/         dataset download and utility scripts
eval/            evaluation scripts and configs
tests/           pytest suite and small synthetic fixtures
data/            git-ignored (datasets, DB, caches); labels/ holds reviewed labels
```

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev,ui]'
cp .env.example .env        # fill in your own keys locally; never commit .env
python scripts/download_qmsum.py   # optional: fetch QMSum into data/raw/ (not committed)
```

## Run

```bash
uvicorn meetwise.api.main:app --reload      # API on http://localhost:8000 (docs at /docs)
streamlit run src/meetwise/ui/app.py        # UI on http://localhost:8501
```

## Test

```bash
pytest -q
ruff check src tests scripts
```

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
