# Adveno Backend

FastAPI backend for Adveno digital signage: screen pairing and management,
media and playlist APIs, synchronization, and playback history. See the
[project overview](docs/project-overview.md) for the architecture and concise
database schema, and the [Android TV API reference](docs/android-tv-api.md) for
the device workflow.

## Prerequisites

- Python 3.12 or 3.13
- [uv](https://docs.astral.sh/uv/)
- Docker and Docker Compose
- Make (optional convenience wrapper)

## Local setup

```bash
uv sync --all-groups
cp .env.example .env
uv run alembic upgrade head
uv run uvicorn main:app --reload
```

The API is available at `http://localhost:8000`. Interactive OpenAPI
documentation is available at `/docs`.

Video thumbnail generation requires FFmpeg available as `ffmpeg` on `PATH`.
The Docker image installs FFmpeg automatically. For local runs, install FFmpeg
and add its executable to `PATH` before starting the API.

## Docker setup

```bash
cp .env.example .env
docker compose up --build -d
docker compose logs -f
docker compose down
```

Compose starts Redis and the API. The API applies Alembic migrations at
startup and connects to the PostgreSQL URL configured in `.env` (normally the
Supabase PostgreSQL database); Compose does not start a local PostgreSQL
service. Redis data is stored in the named `redis_data` volume.

## Development commands

Run `make help` to list all supported commands. Common checks are:

```bash
make test
make lint
make format-check
make typecheck
make pre-commit-all
```

Install hooks with `uv run pre-commit install`.

## Production observability

The standalone production Docker Compose stack and its Prometheus, Loki,
Tempo, Alloy, and Grafana setup are documented in
[docs/observability.md](docs/observability.md).

## Architecture

Production code lives directly under `src/` and follows the requested
Clean Architecture layout:

- `domain/entities` and `domain/value_object`
- `ports/repositories` and `ports/services`
- `adapters/repositories` and `adapters/services`
- `drivers/core`, `drivers/database`, `drivers/routers`, and `drivers/schemas`
- `use_cases` for future application workflows

Unit and integration tests live under `src/tests`, organized by concern.

## Configuration

Copy `.env.example` to `.env` for local settings. Never commit `.env` or
real credentials. Production configuration must provide a non-placeholder
`JWT_SECRET`, the Supabase signing-key fields, and a managed database URL.
Protected API requests verify Supabase access-token signatures locally using
`SUPABASE_JWT_KID`, `SUPABASE_JWT_X`, and `SUPABASE_JWT_Y`; the API does not call
Supabase Auth's user-info endpoint to identify each request.
