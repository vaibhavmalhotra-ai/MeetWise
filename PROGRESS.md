# Progress log

Updated at least weekly. Each entry records what was completed, who contributed, experiments and results, design changes, obstacles and fixes, with links to commits, issues and PRs.

---

## 2026-12-16 (Week 1, update 2): v0.1 baseline work

**Completed**
- QMSum download script and loader with the official splits (train 162, val 35, test 35 meetings; 1,257 / 272 / 281 queries). Turn IDs keep QMSum's own turn index, so the dataset's gold evidence spans map straight onto our turn IDs.
- LLM decision recorded: **Claude Haiku 5.5** (`claude-haiku-5-5`) for all systems.
- B0 single-shot baseline: whole transcript + query in one call, JSON output (summary, decisions, action items) citing turn IDs; citation check and owner/date guard applied; one retry on invalid JSON.
- Token/cost logging per call, response cache, spend cap per run.
- Lexical (BM25) extractive floor and evaluation runner (ROUGE, evidence recall, guard counts, cost).
- Tests: 27 new (43 total), LLM always mocked.

**Experiments and results**
- `v0.1-small` config: 3 held-out test meetings (one per domain: Bed016, ES2004a, education_17), 24 queries.
- Lexical floor (real numbers): ROUGE-1 22.8, ROUGE-2 3.7, ROUGE-L 12.7; evidence recall@10 0.33.
- B0 has so far only run with the **offline mock** because no API key was available in the build environment; the mock numbers in [docs/reports/v0.1-small-mock.md](docs/reports/v0.1-small-mock.md) show the pipeline works end-to-end and are not model results. Estimated cost of the real small run on Haiku 5.5: about $0.03–0.05.

**Design changes**
- B0 now returns cited JSON with the guard applied (proposal § 7 updated). The raw LLM output is stored too, so we can still report how often the model invents owners or dates.
- Transcripts above `MAX_TRANSCRIPT_CHARS` (default 360k characters, about 90k tokens) are cut and the output is marked `truncated`. No QMSum test meeting is that long (largest is about 117k characters).

**Obstacles and fixes**
- The GitHub zip download of QMSum can be blocked on restricted networks; the script now falls back to `git clone`.
- The old QMSum parser renumbered turns after skipping empty ones, which would have misaligned gold evidence spans; fixed.

**Contributors**
- Vaibhav (with Claude Code): loader, B0, cost logging, evaluation runner, tests, docs.

**Next**
- Run `make eval` with a real API key and commit `docs/reports/v0.1-small.md`; then decide whether to run the full test split (under $1).
- Remaining v0.1 items from proposal § 10: SQLite schema, chunker, embedding index.
- Tag v0.1 once the real baseline numbers are in.

---

## 2026-12-16 (Week 1, update): Roles agreed

**Decision**
- Working role split agreed (proposal § 12):
  - Vaibhav: backend and data (ingest, DB schema and versioning, FastAPI, CI, releases)
  - Anna Kachkaeva: AI pipeline (chunking, hybrid retrieval, prompts and structured outputs, utterance classifier, owner/date guard)
  - Oleg Rublevskii: UI and evaluation (Streamlit workspace, evidence viewer, review queue, export, label set, usability review, evaluation report)
- Roles may change later if members want to take on other work; any change gets a dated entry here and an update to proposal § 12.

**Links**
- Proposal and skeleton merged in [#1](https://github.com/vaibhavmalhotra-ai/MeetWise/pull/1).

---

## 2026-12-16 (Week 1)

**Completed**
- Repository set up; project proposal committed in [docs/proposal.md](docs/proposal.md): problem statement, users, functional and non-functional requirements, QMSum access/licence review, architecture diagram, baseline, evaluation plan, five user journeys with success criteria, milestones, risks, draft responsibilities.
- Skeleton: FastAPI app (`/health`, transcript import), text and QMSum parsers that assign turn IDs and character offsets, deterministic owner/date guard for action items, Streamlit placeholder, QMSum download script, CI (ruff + pytest).
- 16 unit tests passing (ingest offsets, malformed input, guard removes invented owners/dates, guard never confirms items, API import/validation).

**Contributors**
- Vaibhav: repository setup, proposal and skeleton (PR to be linked).
- Anna, Oleg: review of proposal and role split (pending).

**Design decisions**
- Python FastAPI backend + Streamlit UI; SQLite locally with a Postgres-compatible schema.
- Hybrid retrieval (BM25 + embeddings) over bounded chunks of speaker turns.
- LLM returns structured JSON; every claim cites turn IDs; owner/date checked by code, not by the LLM.
- QMSum data stays out of the repo; reviewed labels reference meeting/turn IDs only.

**Open questions / obstacles**
- Team roles are a draft (see proposal § 12); to confirm at the next team meeting.
- LLM provider and embedding model still to choose; cost budget to confirm.

**Next week**
- Confirm roles; create backlog issues with acceptance criteria.
- SQLite schema with versioning; chunker + BM25 index; single-shot baseline (B0) on 3 QMSum test meetings.
