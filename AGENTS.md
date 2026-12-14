# AGENTS.md — LuminaStream Repository Rules

## Project Overview
LuminaStream is an AI-first global movie, web series, and YouTube discovery web application powered by a Python FastAPI backend, Scikit-learn ML recommendation engine, and a bright, well-lit 3D card-flip frontend.

## Setup & Verification Commands
- Install dependencies: `pip install -r requirements.txt`
- Run backend & serve frontend: `uvicorn backend.main:app --reload --port 8000`
- Run automated endpoint verification: `python -c "from fastapi.testclient import TestClient; from backend.main import app; c = TestClient(app); assert c.get('/').status_code == 200; assert c.get('/api/shelves').status_code == 200; print('ALL CHECKS PASSED')"`

## Architecture & Module Boundaries
- `backend/`: All Python FastAPI routes, SQLAlchemy models, SQLite auto-seeding, and AI/ML services.
- `frontend/`: Pure HTML5, CSS3, and modular ES6 JavaScript. Do not introduce Node/npm build tools.
- `data/`: Local SQLite database (`luminastream.db`), auto-created on startup and ignored by Git.

## Code Style & Quality Rules
- Write complete, runnable code with zero `TODO` comments, mock stubs, or placeholder functions.
- Always implement graceful fallbacks: the app must run 100% offline/without external API keys using local Scikit-learn ML models and pre-seeded global catalog data.
- Never hardcode API keys; read optional keys strictly from environment variables via `python-dotenv`.

## Boundaries
- **Always:** Validate all API responses using FastAPI `TestClient` before finishing.
- **Ask First:** Before adding external heavy dependencies not listed in `requirements.txt`.
- **Never:** Commit `.env`, `*.db`, or `__pycache__/` files; never use dark-mode-only backgrounds—maintain the well-lit daylight aesthetic with dynamic ambient poster lighting.
