.PHONY: up down logs build test dev-backend dev-frontend

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=150

build:
	docker compose build

test:
	cd backend && PYTHONPATH=. ../.venv/bin/python -m pytest -q

dev-backend:
	cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev
