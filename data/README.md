# data/

Everything here is git-ignored except this file and `labels/`.

- `raw/qmsum/`: QMSum download (run `python scripts/download_qmsum.py`). Not committed.
- `labels/`: team-reviewed labels as JSONL referencing QMSum meeting and turn IDs (no copied transcript text).
- `meetwise.db`, `cache/`: local database and LLM response cache.
