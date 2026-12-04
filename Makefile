.PHONY: install setup test test-e2e lint typecheck format dev ui clean

install:
	uv sync --all-extras

setup:
	uv run python scripts/setup_db.py

test:
	uv run pytest tests/unit tests/integration -v --cov=ai --cov=backend --cov-report=term-missing

test-e2e:
	uv run pytest tests/e2e -v -m e2e

lint:
	uv run ruff check ai backend tests

typecheck:
	uv run mypy ai backend

format:
	uv run ruff format ai backend tests

dev:
	uv run uvicorn backend.app:create_app --factory --reload --host 0.0.0.0 --port 8000

ui:
	uv run streamlit run frontend/app.py --server.port 8501

clean:
	rm -rf data/chroma __pycache__ .pytest_cache .ruff_cache .mypy_cache
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null; true
