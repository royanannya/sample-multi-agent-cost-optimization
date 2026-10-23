.PHONY: setup tables run api web web-install test clean deploy

setup:
	python3 -m venv .venv
	. .venv/bin/activate && pip install -r requirements.txt

tables:
	PYTHONPATH=src python3 scripts/create_tables.py

# Legacy Streamlit console (still works, runs the same orchestrator in-process).
run:
	PYTHONPATH=src streamlit run app/streamlit_app.py

# New React UI = two processes. Run `make api` and `make web` in two terminals.
api:
	PYTHONPATH=src python3 -m uvicorn api.server:app --reload --port 8000

web-install:
	cd web && npm install

web:
	cd web && npm run dev

test:
	PYTHONPATH=src python3 -m pytest tests/ -v

deploy:
	bash infra/deploy.sh

clean:
	find . -name "__pycache__" -type d -exec rm -rf {} +
	rm -rf .venv
