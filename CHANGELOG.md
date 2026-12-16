# Changelog

All notable changes per release. Dates are UTC. Versions follow the course milestones
(v0.1 feasibility and baseline, v0.2 integrated workflow, v1.0 tested product).

## [0.1.0] - unreleased (feasibility and baseline)

### Added
- `scripts/download_qmsum.py`: downloads QMSum into git-ignored `data/raw/qmsum/`; falls back to
  `git clone` when the zip download is blocked; skips if already present.
- QMSum loader (`meetwise.ingest.qmsum`): keeps the official train/val/test splits (162/35/35
  meetings), turns with stable IDs and character offsets, query-answer pairs, and gold evidence
  spans mapped to turn IDs. Turn IDs use the QMSum source index, so gold spans stay aligned when
  empty turns are skipped.
- Claude client for **Claude Haiku 5.5** (`claude-haiku-5-5`) with JSON-schema structured output,
  an offline mock client (used automatically when no API key is set), a disk response cache, and
  a per-run spend cap (`MAX_RUN_COST_USD`).
- Token and cost logging: one JSON line per LLM call (tokens, USD, latency, cache hit, request ID).
- B0 single-shot baseline (`meetwise.pipeline.baseline`): one call per meeting/query returning a
  summary, decisions (proposal / tentative / confirmed) and action items, all citing turn IDs;
  citations are validated, the owner/date guard is applied, invalid JSON is retried once, and the
  raw output is kept for the invented-commitment count.
- Dependency-free BM25 over turns and the lexical extractive floor.
- Evaluation runner (`eval/run_qmsum_eval.py`, fixed configs in `eval/configs/`): ROUGE-1/2/L,
  evidence recall/precision against QMSum spans, guard statistics, cost and latency; writes a
  markdown report to `docs/reports/`.
- `scripts/run_baseline.py` demo, `Makefile` shortcuts, 27 new tests (LLM always mocked).

### Changed
- `parse_qmsum` turn IDs now follow the QMSum source index (previously renumbered after skipping
  empty turns). `Turn` has a new optional `source_index` field.
- `.env.example`: `ANTHROPIC_API_KEY`, `LLM_MODEL=claude-haiku-5-5`, `LLM_EFFORT`,
  `MAX_TRANSCRIPT_CHARS` (replaces the generic `LLM_API_KEY`).
- Proposal § 7: B0 now returns JSON with turn-ID citations and the guard applied (keeping the raw
  output), so B0 and B1 differ only in retrieval/grounding.

### Not yet done for v0.1 (see PROGRESS.md)
- Real (non-mock) Claude Haiku 5.5 numbers: need an API key on a team machine.
- SQLite schema, turn chunker and embedding index (proposal § 10 lists them under v0.1).
