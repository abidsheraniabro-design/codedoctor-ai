.PHONY: help install dev-backend dev-frontend build test test-backend smoke-apk docker docker-android antigem-setup antigem-setup-android antigem-install-command antigem-start antigem-start-bg antigem-stop antigem-doctor clean

help:
	@echo "install               Install backend (venv) and frontend dependencies"
	@echo "dev-backend           Run FastAPI with reload on :8000"
	@echo "dev-frontend          Run Vite dev server on :5173"
	@echo "build                 Build the production frontend"
	@echo "test                  Run backend tests and frontend build"
	@echo "smoke-apk             Build a real debug APK from a generated web project"
	@echo "docker                Build and run the standard image (:8000)"
	@echo "docker-android        Build and run the image with the Android toolchain"
	@echo "antigem-setup         One-time setup inside Ubuntu (proot-distro)"
	@echo "antigem-setup-android Setup + JDK, Gradle and Android SDK for APKs"
	@echo "antigem-install-command  Install the codedoctor command on PATH"
	@echo "antigem-start         Run the server in the foreground"
	@echo "antigem-start-bg      Run the server in the background"
	@echo "antigem-stop          Stop the background server"
	@echo "antigem-doctor        Report the Android/proot environment"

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

antigem-setup:
	bash scripts/antigem-setup.sh

antigem-setup-android:
	bash scripts/antigem-setup.sh --with-android

antigem-install-command:
	bash scripts/install-antigem-command.sh

antigem-start:
	bash scripts/antigem-start.sh

antigem-start-bg:
	bash scripts/antigem-start.sh --bg

antigem-stop:
	bash scripts/antigem-stop.sh

antigem-doctor:
	bash scripts/antigem-doctor.sh

clean:
	rm -rf frontend/dist frontend/node_modules backend/.venv backend/data
