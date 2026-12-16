# MeetWise: Evidence-Linked Meeting Intelligence

**Project proposal** · DSC 120B GenAI Projects, Project 2 · Version 0.2 · 2026-12-16

Team: Vaibhav Malhotra, Anna Kachkaeva, Oleg Rublevskii

---

## 1. Problem statement

Meetings produce decisions and commitments, but the record of them is usually a long transcript that nobody rereads. Generic LLM summaries help, but they have two failure modes that matter in practice:

1. **Unsupported claims.** A summary says "the team agreed to launch in March" when the transcript only contains a suggestion, or the claim cannot be traced to any speaker turn.
2. **Invented commitments.** An action-item extractor fills in an owner ("Anna will…") or a deadline ("by Friday") that nobody actually stated.

MeetWise turns meeting transcripts into searchable summaries, decisions and draft action records where **every claim links to the exact speaker turns that support it**, proposals are kept separate from confirmed decisions, and **no owner or date is ever filled in unless it appears in the source**. Nothing generated becomes "confirmed" until a human approves it.

A motivating query: *"What did the team actually decide about the launch, and who agreed to follow up?"* MeetWise should find the relevant exchanges, summarize them, distinguish firm commitments from suggestions, and create draft action records for review, with clickable evidence back to the transcript.

## 2. Intended users

| User | Need | What MeetWise gives them |
|---|---|---|
| **Team lead / meeting organizer** (primary) | Publish accurate minutes and track follow-ups after recurring meetings | Grounded minutes, a decision log, an action-item review queue, export |
| **Team member who missed the meeting** | Find out what was decided and what is expected of them | Query answers with linked evidence turns |
| **Project / programme manager** | Track whether decisions are followed up across meetings | Meeting library, decision history, follow-up tracking |

Out of scope for v1.0: live audio capture and speech-to-text (we start from text transcripts), calendar or task-tool integrations (follow-up tasks are fictional/simulated, per the brief).

## 3. Functional requirements

Priority: **M** = must (required by the brief), **S** = should, **C** = could.

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| FR1 | Import transcripts (QMSum JSON, plain text `Speaker: text`, JSON upload) with speaker turns and metadata; validate input and report malformed or incomplete files without crashing | M | v0.1 |
| FR2 | Store each turn with a stable turn ID, speaker ID, and character offsets so any quote can be located exactly | M | v0.1 |
| FR3 | Meeting workspace: upload, navigate speaker turns, view generated outputs | M | v0.2 |
| FR4 | Agenda/topic segmentation and per-topic summaries | M | v0.2 |
| FR5 | Query-focused summaries ("What was decided about X?") using hybrid retrieval over bounded chunks of turns | M | v0.1 (baseline) / v0.2 |
| FR6 | Evidence viewer: every claim in a summary or answer cites turn IDs; clicking a citation highlights the turns | M | v0.2 |
| FR7 | Classify utterances as **proposal, question, tentative agreement, confirmed decision**, kept separate from **action requests** | M | v0.2 |
| FR8 | Draft action items with optional owner/date fields, explicit missing-value flags, and a confidence/uncertainty flag that routes items to a human review queue | M | v0.2 |
| FR9 | Deterministic guard: an owner or date is accepted only if it appears in the cited turns; otherwise it is nulled and flagged | M | v0.2 |
| FR10 | Human corrections to speaker attribution, decisions and action records, stored as versions; regenerate summaries without overwriting review history | M | v0.2 |
| FR11 | Approval workflow: draft → approved / rejected; nothing becomes confirmed without explicit approval | M | v0.2 |
| FR12 | Meeting comparison and follow-up tracking: link a later meeting or fictional task status to earlier reviewed decisions | M | v1.0 |
| FR13 | Searchable meeting library, timeline of decisions | M | v1.0 |
| FR14 | Access-controlled sharing (per-meeting owner + shared users) | M | v1.0 |
| FR15 | Export approved minutes and action records (Markdown, JSON, CSV) | M | v1.0 |
| FR16 | Token cost, latency and failure indicators visible per run | M | v0.2 |
| FR17 | Resume or retry a failed run on an incomplete or partially processed transcript | S | v0.2 |

## 4. Non-functional requirements

| ID | Requirement | How we will check it |
|---|---|---|
| NFR1 | **Attribution:** preserve speaker IDs, turn IDs and quote offsets end to end | Unit tests on ingest; evidence-link tests |
| NFR2 | **No invented owners/dates:** never assign an owner or date absent from the source | Guard unit tests + 15+ ambiguous cases; invented-commitment rate = 0 for confirmed records |
| NFR3 | **Human-in-the-loop:** unverified suggestions are always separate from human-approved commitments | State-machine tests: no code path sets `confirmed` without an approval event |
| NFR4 | **Long transcripts:** bounded chunks, selective processing, caching of LLM calls | Process the longest QMSum meetings within the token budget |
| NFR5 | **Privacy:** uploads are private by default; store only transcript text and derived records needed; delete on request | Access-control tests; documented data retention |
| NFR6 | **Versioning:** corrections are append-only versions with author and timestamp | DB tests |
| NFR7 | **Reproducibility:** one-command local startup, `.env.example` without secrets, pinned dependencies, fixed seeds and cached LLM responses for evaluation | Fresh-clone CI run |
| NFR8 | **Cost budget:** documented API cost and compute budget; no GPU training required | Cost log per evaluation run (Section 8.5) |
| NFR9 | **Recoverable failures:** malformed input, LLM timeouts and invalid JSON produce clear errors and retries, not crashes | Failure-journey test (J5) |
| NFR10 | **Tests:** automated tests for core components run in CI | `pytest` in GitHub Actions |

## 5. Dataset access and licence review

### 5.1 QMSum

- **Source:** <https://github.com/Yale-LILY/QMSum> (Zhong et al., NAACL 2021).
- **Content:** 1,808 query–summary pairs over 232 meetings in three domains: Academic (ICSI), Product (AMI), and Committee (Welsh Parliament and Parliament of Canada committee meetings). Each meeting has speaker-labelled turns, a topic list with turn spans, general queries and specific queries with relevant turn spans. Train/validation/test splits are provided.
- **Licence:** the QMSum repository is released under the **MIT License**. The underlying transcripts come from third-party corpora with their own terms, which we will confirm before any redistribution:
  - AMI Meeting Corpus: CC BY 4.0.
  - ICSI Meeting Corpus: transcripts distributed for research use; check the current terms.
  - Welsh Parliament and Canadian House of Commons committee records: public parliamentary records under their own reuse terms (Open Government Licence / parliamentary reproduction permission).
- **Our policy:**
  - We **do not commit QMSum data** to this repository. A download script fetches it into `data/raw/` (git-ignored) at a pinned commit.
  - We cite the QMSum paper and the source corpora in the README and the final report.
  - Committed fixtures are small, hand-written synthetic transcripts, not dataset copies.
- **Gaps:** QMSum has no action-item, owner or deadline labels, and its summaries are not reviewed commitment labels. As the brief requires, we will **build a separate reviewed label set** (Section 5.2) rather than treat QMSum summaries as action labels.

### 5.2 Team-built reviewed label set

- **30 commitment/decision examples:** turns from held-out QMSum test meetings, labelled by two team members independently with the utterance classes (proposal, question, tentative agreement, confirmed decision, action request) plus owner/date where stated. Disagreements are resolved by the third member, and agreement (Cohen's κ) is reported.
- **15+ ambiguous owner/deadline cases:** e.g. "someone should look at that", "let's sort it out next week", "I can maybe do it", plus synthetic variants. Each case has an expected output (owner = null, date = null, flagged).
- **Failure fixtures:** truncated transcripts, missing speaker labels, malformed JSON, empty file, very long meeting.
- Stored under `data/labels/` as JSONL that references QMSum meeting and turn IDs, not copied text, so labels can be committed without redistributing the dataset.

## 6. Architecture

### 6.1 Components

- **Backend:** Python 3.11, FastAPI. Pydantic schemas for every LLM output.
- **UI:** Streamlit for v0.1–v0.2 (fast to build). React is an option for v1.0 if time allows; the API stays the same.
- **Storage:** SQLite locally (Postgres-compatible schema via SQLAlchemy). Tables: meetings, speakers, turns (turn_id, speaker_id, char_start, char_end, text), chunks, claims and citations, utterance labels, action items, review events, versions, users/shares.
- **Retrieval:** hybrid **BM25 + embeddings** over **bounded chunks of consecutive turns** (e.g. ≤ 12 turns / ≤ 1,500 tokens with 2-turn overlap), merged with reciprocal-rank fusion.
- **LLM layer:** a provider-agnostic client (hosted API, model configurable in `.env`) with response caching, retry on invalid JSON, and token/cost logging. The LLM must return **structured JSON**, and every claim must carry `turn_ids`.
- **Validators (deterministic code, not the LLM):**
  - citation check: cited turn IDs exist and belong to the meeting;
  - owner/date guard: an owner must match a speaker or a name in the cited turns; a date must appear as a date expression in the cited turns; otherwise set to `null` with a `missing_owner` / `missing_date` flag;
  - state guard: only a review event can move an item to `approved`.
- **Review queue:** draft items, low-confidence classifications and flagged action items wait for human approval. Corrections are stored as new versions; regeneration never overwrites review history.

### 6.2 Architecture and data-flow diagram

```mermaid
flowchart LR
    subgraph Input
        U[User upload<br/>JSON / text] --> V[Input validation]
        Q[QMSum download<br/>script] --> V
    end

    V --> P[Parser<br/>turn IDs, speaker IDs,<br/>char offsets]
    P --> DB[(SQLite / Postgres<br/>meetings, turns, versions)]
    P --> C[Chunker<br/>bounded turn windows]
    C --> IDX[Hybrid index<br/>BM25 + embeddings]

    subgraph Pipeline
        IDX --> R[Retriever<br/>RRF fusion]
        R --> L[LLM<br/>structured JSON<br/>claims cite turn IDs]
        L --> G[Validators<br/>citation check,<br/>owner/date guard]
        G --> CL[Utterance classifier<br/>proposal / question /<br/>tentative / confirmed]
    end

    CL --> RQ[Human review queue<br/>draft → approved / rejected]
    G --> RQ
    RQ -->|versioned corrections| DB
    DB --> API[FastAPI]
    API --> UI[Streamlit UI<br/>workspace, evidence viewer,<br/>review, export]
    L -.cost, tokens, errors.-> LOG[Run log]
    LOG --> UI
```

### 6.3 Core output schema (simplified)

```json
{
  "claims": [
    {"text": "The team agreed to move the launch to March.",
     "type": "confirmed_decision",
     "turn_ids": ["m12-t0141", "m12-t0143"]}
  ],
  "action_items": [
    {"description": "Prepare the revised launch budget",
     "owner": null, "owner_flag": "missing_owner",
     "due_date": null, "date_flag": "missing_date",
     "turn_ids": ["m12-t0150"],
     "status": "draft"}
  ]
}
```

## 7. Baseline and improved pipeline

| System | Description | Role |
|---|---|---|
| **B0: Single-shot summary** | Whole transcript (cut at a fixed size if too long) + query → one LLM call → JSON summary, decisions and action items that cite turn IDs. No retrieval. Turn IDs are checked and the owner/date guard is applied; the raw LLM output is kept so unsupported owners/dates can be counted. | Baseline |
| **B1: Passage-grounded summary** | Hybrid retrieval over turn chunks → LLM sees only retrieved passages, with structured JSON output, mandatory turn-ID citations, citation validator and owner/date guard. | Improved pipeline |
| **B2: Review-assisted workflow** | B1 + utterance classification + review queue; flagged items are approved or corrected by a human before becoming confirmed. | Improved product design |

All three use the same LLM (Claude Haiku 5.5, `claude-haiku-5-5`, chosen 2026-12-16) and the same prompts where possible, so differences come from grounding and review, not model choice. A lexical extractive baseline (BM25 top-k turns as the "summary") is reported as a sanity floor for ROUGE.

## 8. Evaluation plan

### 8.1 Data splits

- Query summarization: QMSum **test** split, held out. The train/validation split is used only for prompt and chunk-size tuning.
- Commitments/decisions: the 30 reviewed examples (Section 5.2), taken from test meetings only.
- Owner/deadline robustness: 15+ ambiguous cases.

### 8.2 Metrics

| Metric | Definition | Target (v1.0) |
|---|---|---|
| Query-summary quality | ROUGE-1/2/L and BERTScore vs QMSum reference answers; small human rating sample (1–5 faithfulness) | B1 ≥ B0 on ROUGE-L; B1 > B0 on faithfulness |
| Evidence recall | Share of QMSum `relevant_text_span` turns retrieved / cited | ≥ 0.70 recall@k for B1 |
| Evidence support | Share of claims whose cited turns actually support them (human-judged sample) | ≥ 0.90 for B1 |
| Omitted decisions | Confirmed decisions in the reviewed set that the output misses | Report per system; B2 lowest |
| Reviewed action-item precision | Extracted action items that match a reviewed label | ≥ 0.80 for B2 |
| **Invented-commitment rate** | Action items with an owner or date not present in the source | **0% for confirmed records**; report raw LLM rate before the guard |
| Utterance classification | Macro-F1 over the 4 classes + action request | Report vs majority-class baseline |
| Silent confirmation | Draft records that became confirmed without an approval event | **0** (hard requirement) |
| Cost and latency | Tokens, USD and seconds per meeting and per query | Within budget (8.5) |

### 8.3 Reporting

We report **all** results, including failures and cost/quality trade-offs, not hand-picked examples. Each evaluation run is a script in `eval/` with a fixed config and cached LLM responses, so it is reproducible.

### 8.4 Usability review

At least three people outside the team complete journeys J1–J4. We log their difficulties, reproduce critical defects as issues, and ship at least one improvement (or a written justification for not changing the product).

### 8.5 API cost and compute budget (initial estimate)

- No GPU training; CPU for BM25 and a small local embedding model (or a hosted embedding API).
- LLM: a low-cost hosted model for bulk evaluation, a stronger one for a smaller comparison sample.
- Rough estimate: 35 test meetings × ~10 queries × 3 systems ≈ 1,000 LLM calls at ~8k tokens each ≈ 8M tokens per full evaluation run. We will cap spend per run in config, cache responses, and record the actual cost in `PROGRESS.md`.

## 9. End-to-end user journeys and success criteria

Each journey has reproducible inputs (fixtures in `tests/fixtures/` or a named QMSum test meeting) and an expected outcome, and will be run as an automated or scripted test after integration.

| # | Journey | Steps | Measurable success criteria |
|---|---|---|---|
| **J1** | Import and navigate | Organizer uploads a QMSum product meeting → sees parsed turns grouped by topic → jumps to a speaker's turns | 100% of turns imported with unique turn IDs and correct speaker labels; char offsets reproduce each turn's text exactly; import of a 1-hour meeting in < 10 s (excluding embedding) |
| **J2** | Ask a decision question with evidence | Member asks "What did the team decide about the remote control design, and who follows up?" | Answer returned in < 30 s; every claim has ≥ 1 cited turn; 100% of cited turn IDs exist; human judge rates ≥ 90% of claims as supported; proposals and confirmed decisions shown in separate sections |
| **J3** | Generate minutes and review action items | Organizer generates minutes → reviews the action queue → approves two items, edits one owner, rejects one | No item is `approved` without an approval event; items with no stated owner/date show `missing_owner` / `missing_date`; edited owner stored as a new version with the old value retained |
| **J4** | Correct and regenerate, then export | Organizer fixes a wrong speaker attribution → regenerates the summary → exports approved minutes and actions | Regenerated summary reflects the correction; review history of earlier versions is unchanged; export contains only approved records, each with turn references |
| **J5** | Failure and recovery (incomplete transcript) | Upload a truncated or malformed transcript; LLM returns invalid JSON once | Clear validation message naming the problem (no crash, no partial silent save); valid portion can be imported on confirmation; invalid LLM JSON is retried, then reported with a visible error and cost; the run can be resumed |

Planned additional journey for v1.0: **J6 follow-up tracking**: import a later meeting, link a decision to an earlier approved decision, and mark a fictional task as done; the decision timeline shows both meetings.

The full **import → search → minutes → human correction → action approval → export** journey from the brief is covered by J1 → J2 → J3 → J4 run in sequence, and the recovery case by J5.

## 10. Milestones

| Tag | Target date | Theme | Deliverables | Release check |
|---|---|---|---|---|
| **v0.1** | Week 3 | Feasibility and baseline | QMSum download script; ingest with turn IDs and offsets; chunker + BM25 + embeddings index; B0 baseline; first ROUGE and evidence-recall numbers; CI with tests | `make test` + `scripts/run_baseline.py` on 3 test meetings |
| **v0.2** | Week 6 | Integrated end-to-end workflow | B1 grounded pipeline with citations and validators; utterance classifier; action-item guard; review queue with versioning; Streamlit workspace and evidence viewer; cost indicators; J1–J5 scripted | Demo script runs J1–J5 on fixtures |
| **v1.0** | Week 9 | Tested product and final evidence | B2 review workflow; follow-up tracking and comparison; library, sharing, export; full evaluation (30 reviewed + 15 ambiguous cases); usability review; final report, metrics, limitations, roadmap | Evaluation report + reproducible demo from a fresh clone |

Each release gets a short changelog and a reproducible demo or test run. `PROGRESS.md` is updated at least weekly.

## 11. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LLM invents owners/dates or uncited claims | High | High | Deterministic guards in code; null-by-default fields; claims without valid citations are dropped and counted |
| Long meetings exceed context or budget | Medium | Medium | Bounded chunks, retrieval-first, caching, per-run spend cap |
| QMSum lacks action labels; our labels are small or noisy | High | Medium | Double annotation, κ reported, clear labelling guide; report confidence intervals |
| Third-party transcript terms restrict redistribution | Low | Medium | Never commit dataset copies; labels reference IDs only |
| API cost overrun or provider outage | Medium | Medium | Cached responses; cheap model for bulk runs; provider-agnostic client |
| Utterance classes are ambiguous (tentative vs confirmed) | High | Medium | Written definitions with examples; low-confidence items go to review instead of being auto-labelled |
| Scope creep (React UI, sharing, comparison) | Medium | Medium | Must-haves first; React only after v0.2 if time allows |
| Uneven contribution / integration late | Medium | High | Weekly PROGRESS.md, PR reviews by another member, integration at v0.2 not at the end |
| Private data leaks via uploads or logs | Low | High | No transcript text in logs; uploads git-ignored; `.env` never committed |

## 12. Team responsibilities (agreed 2026-12-16, may change)

> Agreed on 2026-12-16 as the working split. It **can change later** if members want to take on other roles or the project's needs shift. Any change is recorded in a dated PROGRESS.md entry and in this section. Every member reviews others' PRs and must be able to explain the whole system.

| Member | Primary ownership | Secondary |
|---|---|---|
| **Vaibhav Malhotra** | Backend and data: ingest/parsers, DB schema and versioning, FastAPI, CI, release tagging | Evaluation harness |
| **Anna Kachkaeva** | AI pipeline: chunking, hybrid retrieval, prompts and structured outputs, utterance classifier, owner/date guard | Label set |
| **Oleg Rublevskii** | Product and evaluation: Streamlit UI (workspace, evidence viewer, review queue, export), reviewed label set, usability review, evaluation report | Cost/latency logging |

Shared: weekly PROGRESS.md entry (rotating), annotation of the 30 reviewed examples (two annotators + one adjudicator), demo preparation.

## 13. Repository conventions

- `main` is protected; work happens on feature branches with PRs reviewed by another member.
- Issues hold the prioritized backlog with acceptance criteria; PRs link their issue.
- Never commit API keys, private transcripts or dataset copies (`data/` is git-ignored except small synthetic fixtures).

## References

- Zhong, M. et al. (2021). *QMSum: A New Benchmark for Query-based Multi-domain Meeting Summarization.* NAACL. <https://arxiv.org/abs/2104.05938>
- QMSum repository: <https://github.com/Yale-LILY/QMSum>
