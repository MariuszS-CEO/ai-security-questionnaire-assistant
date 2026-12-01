.PHONY: install api web test lint demo up down

install:            ## Install API and web dependencies
	cd api && python -m pip install -r requirements-dev.txt
	cd web && npm ci

api:                ## Run the API on :8000 (SQLite by default)
	cd api && alembic upgrade head && uvicorn app.main:app --reload --port 8000

web:                ## Run the web console on :5173 (proxies /api to :8000)
	cd web && npm run dev

lint:
	cd api && ruff check . && ruff format --check . && mypy app

test:
	cd api && pytest
	cd web && npm run build

demo:               ## Load the fictional sample, generate answers, write a draft workbook
	cd api && alembic upgrade head && python -m app.cli demo --out sample_questionnaire_draft.xlsx

up:
	docker compose up --build -d

down:
	docker compose down
