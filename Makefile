.PHONY: install data test lint baseline eval eval-full

install:
	pip install -e '.[dev,ui]'

data:
	python scripts/download_qmsum.py

test:
	pytest -q

lint:
	ruff check src tests scripts eval

baseline:
	python scripts/run_baseline.py

eval:
	python eval/run_qmsum_eval.py --config eval/configs/v0.1-small.json

eval-full:
	python eval/run_qmsum_eval.py --config eval/configs/v0.1-test-full.json
