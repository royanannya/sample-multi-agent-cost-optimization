.PHONY: setup tables run test clean deploy

setup:
	python3 -m venv .venv
	. .venv/bin/activate && pip install -r requirements.txt

tables:
	PYTHONPATH=src python3 scripts/create_tables.py

run:
	PYTHONPATH=src streamlit run app/streamlit_app.py

test:
	PYTHONPATH=src python3 -m pytest tests/ -v

deploy:
	bash infra/deploy.sh

clean:
	find . -name "__pycache__" -type d -exec rm -rf {} +
	rm -rf .venv
