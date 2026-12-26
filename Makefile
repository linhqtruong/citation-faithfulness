VENV := .venv
PY := $(VENV)/bin/python

.PHONY: setup test lint typecheck corpus corpus-verify oracle verify figures export export-verify

setup:
	python3.12 -m venv $(VENV)
	$(VENV)/bin/pip install -e ".[dev]"

test:
	$(PY) -m pytest

lint:
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .

typecheck:
	$(VENV)/bin/mypy src

corpus:
	$(PY) -m citation_faithfulness.corpus build corpus/v1.0.0

corpus-verify:
	$(PY) -m citation_faithfulness.corpus verify corpus/v1.0.0

oracle:
	$(PY) -m citation_faithfulness.harness oracle

verify:
	$(PY) verification/verify_stage3.py

figures: verify
	$(PY) figures/build_data.py
	for f in figures/fig*.py; do $(PY) $$f; done

export:
	$(PY) exports/make_export.py

export-verify:
	$(PY) exports/make_export.py --verify
	cd exports/1.0.0-paper-data && shasum -a 256 -c MANIFEST.sha256 > /dev/null && echo "system shasum: all files OK"
