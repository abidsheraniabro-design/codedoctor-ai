.PHONY: help install dev-backend dev-frontend build test test-backend smoke-apk docker docker-android clean

help:
	@echo "install         Install backend (venv) and frontend dependencies"
	@echo "dev-backend     Run FastAPI with reload on :8000"
	@echo "dev-frontend    Run Vite dev server on :5173"
	@echo "build           Build the production frontend"
	@echo "test            Run backend tests and frontend build"
	@echo "smoke-apk       Build a real debug APK from a generated web project"
	@echo "docker          Build and run the standard image (:8000)"
	@echo "docker-android  Build and run the image with the Android toolchain"

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm ci

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

build:
	cd frontend && npm run build

test: test-backend build

test-backend:
	cd backend && .venv/bin/pytest -q

smoke-apk:
	cd backend && .venv/bin/python scripts/smoke_apk.py

docker:
	docker compose up --build

docker-android:
	docker compose -f docker-compose.yml -f docker-compose.android.yml up --build

clean:
	rm -rf frontend/dist frontend/node_modules backend/.venv backend/data
