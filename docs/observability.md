# Production observability

Adveno keeps the development Compose stack unchanged. The separate
`compose.production.yaml` runs the API, Redis, Prometheus, Loki, Tempo, Grafana,
an NGINX port proxy for Grafana, and Grafana Alloy on one Docker host. It is a
single-host deployment, not a high-availability observability cluster.

Use a current Docker Compose V2 release; the metrics token is supplied through
an environment-sourced Compose secret.

## Configure and start

Generate a metrics token locally with:

```sh
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

1. Copy `.env.example` to `.env` and set the production Supabase/database and
   authentication values described in the README. Set
   `SESSION_COOKIE_SECURE=true` for production.
2. Set `PROMETHEUS_METRICS_TOKEN` to a long random secret and
   `GRAFANA_ADMIN_PASSWORD` to a unique password. Compose mounts the metrics
   token into Prometheus as a secret file; the API uses the same value to
   protect its internal metrics route. The generated token must be at least
   32 characters and replace the example value.
3. Optionally adjust `OTEL_TRACE_SAMPLING_RATIO` (default `0.1`),
   `API_PORT`, and `GRAFANA_PORT`.
4. Apply migrations as an explicit deployment step, then start the services:

   ```sh
   docker compose -f compose.production.yaml run --rm --no-deps api alembic upgrade head
   docker compose -f compose.production.yaml up --build -d
   ```

The API and Grafana proxy ports bind to host loopback only. Configure the
host's existing HTTPS reverse proxy to reach `127.0.0.1:${API_PORT:-8000}`.
Keep Grafana private; access it over SSH tunnel or a separately authenticated
HTTPS proxy. Prometheus, Loki, Tempo, Alloy, and Redis have no published host
ports. Internal Docker networks separate the API scrape/trace path, telemetry
stores, and Docker socket proxy. Grafana remains on the internal telemetry
networks. The small NGINX proxy also joins a dedicated non-internal network so
Docker can publish its host port; only that proxy binds to loopback, and it
does not expose Grafana to other host interfaces. The proxy network permits
outbound connectivity for the proxy container; Grafana itself remains
outbound-isolated. `/_internal/metrics` is not in OpenAPI and requires
`Authorization: Bearer <PROMETHEUS_METRICS_TOKEN>`; only Prometheus is given
that token.

## Data flow

- **Metrics:** FastAPI request counters and duration histograms are exposed at
  the protected internal metrics route and scraped by Prometheus.
- **Traces:** OpenTelemetry auto-instrumentation traces FastAPI requests and
  selected SQLAlchemy and HTTPX operations. Alloy receives OTLP traces and
  forwards them to Tempo. OAuth callback requests are excluded because their
  query string contains a one-time authorization code.
- **Logs:** the API continues to emit structured JSON to stdout. Alloy reads
  Docker logs through a restricted Docker socket proxy and sends them to Loki.
  Logs receive low-cardinality `job` and Compose `service` labels. Active trace
  and span IDs are included in structured log records for correlation.
- **Dashboards:** Grafana provisions Prometheus, Loki, Tempo, and the
  `Adveno Production Overview` dashboard automatically.

The trace sampler is parent-based and defaults to 10% to limit storage use.
Raise it when traffic is low or when more trace coverage is needed. Metrics
labels use route templates rather than raw URL paths; do not add user, screen,
token, or other per-request identifiers as metric labels.

## Retention and operations

- Prometheus retains up to 15 days or 5 GB, whichever limit is reached first.
- Loki and Tempo retain traces/logs for seven days.
- Redis, Prometheus, Loki, Tempo, Alloy positions, and Grafana data use named
  Docker volumes. Back up these volumes according to operational needs and
  monitor host disk space. Filesystem-backed Loki and Tempo data is local to
  this host; use object storage and a designed backup/restore process for
  larger or higher-availability deployments.
- The socket proxy allows only the Docker API reads Alloy needs for container
  discovery and log retrieval. Keep this stack on a trusted host and do not
  publish the proxy port.
- Image tags in the production Compose file are pinned to explicit versions;
  review and update them regularly for security fixes.

Useful commands:

```sh
docker compose -f compose.production.yaml ps
docker compose -f compose.production.yaml logs -f api alloy loki tempo prometheus grafana grafana-port-proxy
docker compose -f compose.production.yaml down
```

`down` preserves named volumes. Do not use `down -v` unless you intend to
delete the stored telemetry and Grafana data.
