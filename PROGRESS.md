# Progress log

Updated at least weekly. Each entry records what was completed, who contributed, experiments and results, design changes, obstacles and fixes, with links to commits, issues and PRs.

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
