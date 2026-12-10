# Repository Guidelines

## Information Retrieval

- Use model-trained knowledge only. Do not fetch information from the internet or other online sources.
- Do not use web search/browsing, Context7, or other tools or services that retrieve online information.
- If a question depends on current or changing information, explain that it cannot be verified under this workspace rule.

## Project Structure & Module Organization

Production code lives under `src/` and follows Clean Architecture: `domain/` contains framework-independent rules; `application/use_cases/` coordinates workflows; `ports/` defines interfaces; `adapters/` implements repositories and services; `drivers/` contains FastAPI routers, schemas, database models, and Alembic migrations. Routers are feature-grouped, with routes and dependencies together (for example, `src/drivers/routers/screens/`). Tests are organized under `src/tests/unit/`, `integration/`, and `e2e/`. Operational documentation is in `docs/`; `api.md` is the canonical API reference.

Keep dependencies pointing inward: domain and application code must not depend on FastAPI, SQLAlchemy, or provider SDKs. When changing an API, update `api.md`; when changing the schema, add an Alembic migration.

## Build, Test, and Development Commands

- `uv sync --all-groups` installs locked dependencies.
- Copy `.env.example` to `.env`, then run `uv run alembic upgrade head` to apply migrations.
- `uv run uvicorn main:app --reload` starts the local API at `http://localhost:8000`.
- `docker compose up --build -d` starts the API and Redis; PostgreSQL comes from `.env` (typically Supabase).
- `uv run pytest src/tests/unit` runs unit tests; `uv run pytest src/tests/integration -m integration` runs integration tests, requiring PostgreSQL/Testcontainers and Docker.
- Run one test with `uv run pytest path/to/test_file.py`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src` run lint, formatting validation, and strict type checking. Coverage is configured to require 80%.

## Coding Style & Naming Conventions

Use Python 3.12 or 3.13, four-space indentation, type annotations, and `snake_case` for modules and functions. Ruff enforces a 100-character line limit, double quotes, import sorting, and the configured lint rules. Mypy runs in strict mode. Name tests `test_*.py`; keep tests aligned with the corresponding domain, use case, repository, or API feature.

## Testing Guidelines

Use pytest and pytest-asyncio; async tests are enabled automatically. Keep service-dependent tests marked `integration`. The full suite runs with `uv run pytest`.

## Commit & Pull Request Guidelines

Recent commits use Conventional Commit prefixes such as `feat:` and `fix:`. Prefer those forms with a concise imperative summary. Fill in `.github/pull_request_template.md`: describe the change, classify it, report testing, and complete the checklist. Update relevant documentation and include the exact verification commands run.

## Security & Configuration

Use `.env` for local secrets and environment-specific settings; never commit `.env`, tokens, or database credentials. Keep `.env.example` populated only with safe placeholders. Do not expose Supabase service-role credentials to clients.
