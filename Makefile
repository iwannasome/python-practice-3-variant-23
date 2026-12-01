PYTHON = .venv/bin/python

.PHONY: lint test coverage demo build

lint:
	$(PYTHON) -m pycodestyle src tests scripts
	.venv/bin/ruff check src tests scripts
	.venv/bin/ruff format --check src tests scripts
	.venv/bin/flake8 src tests scripts
	$(PYTHON) scripts/audit_project.py

test:
	$(PYTHON) -m pytest -q

coverage:
	$(PYTHON) -m coverage erase
	$(PYTHON) -m coverage run --branch -m pytest -q
	$(PYTHON) -m coverage combine
	$(PYTHON) -m coverage report
	$(PYTHON) -m coverage html

demo:
	PYTHONPATH=src:tests $(PYTHON) scripts/demo.py

build:
	$(PYTHON) -m build --wheel
