.PHONY: setup run test eval docker fmt clean

VENV=ai-service/.venv
PY=$(VENV)/bin/python

setup:  ## create venv + install deps
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q -r ai-service/requirements.txt pytest

run:  ## start the API + dashboard on :8000
	cd ai-service && .venv/bin/uvicorn app.main:app --reload --port 8000

test:  ## run the test suite
	cd ai-service && .venv/bin/python -m pytest -q

eval:  ## run the evaluation benchmark
	$(PY) evaluation/run.py

up:  ## build + run the whole stack (frontend, backend, ai-service, infra, observability)
	docker compose up --build

down:  ## stop the stack
	docker compose down

docker: up  ## alias for `up`

clean:
	rm -rf $(VENV) ai-service/data/audit.log
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
