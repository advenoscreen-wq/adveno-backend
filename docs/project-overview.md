# Adveno Backend Overview

Adveno Backend is the FastAPI service for managing digital signage screens,
media, playlists, pairing, synchronization, and playback history. It uses
Supabase Auth for app-user identity, Supabase PostgreSQL for application data,
Redis for short-lived/cache data, and Supabase Storage for media files.

## Main areas

- **Authentication:** Google OAuth callback and access-token refresh. Management
  requests use a Supabase access token.
- **Pairing:** TVs create a pairing session and poll it with the pairing token.
  A user approves a new screen or reconnect; the TV then registers the screen
  or obtains a new screen credential.
- **Screens and sync:** Screen management, playlist assignment, heartbeat and
  desired/applied sync revisions. TVs fetch the assigned playlist and media
  metadata, then acknowledge an applied revision.
- **Media:** Upload URL requests, asset create/read/update/list, and replacement
  upload URLs. Media bytes live in Supabase Storage; PostgreSQL stores metadata
  and the object path.
- **Playlists:** Create/read/update/delete/list playlists and their ordered
  media items. List and detail responses include media URLs, duration totals,
  active screen assignment summaries, and persisted sync details. Bulk screen
  assignment replaces a playlist's full active screen set transactionally.
- **Playback:** TVs submit idempotent playback events with start/completion
  times, media checksum, and playlist version for history and audit.
- **TV settings access:** A short-lived PIN session adds protection to TV logout
  and explicit session revocation. Regular sync and playback calls use only
  the screen credential.

The versioned API is mounted at `/api/v1`. Interactive API documentation is at
`/docs`; the Android TV request/response reference is in
[`android-tv-api.md`](android-tv-api.md). Management playlist contracts are
documented in [`api_contract.md`](api_contract.md).

## Architecture and runtime

Production code is under `src/` and follows Clean Architecture boundaries:

- `domain/` contains entities, value objects, and domain rules.
- `application/use_cases/` coordinates application workflows; commands and
  results are kept alongside the use cases.
- `ports/` defines repository and service contracts.
- `adapters/` implements persistence and external services.
- `drivers/` contains FastAPI routes/schemas, SQLAlchemy models, database setup,
  and exception handling.
- `config/` loads `.env` settings and configures logging; `tests/` contains unit,
  integration, and end-to-end tests.

Database changes are managed by Alembic migrations. Configure `DATABASE_URL`
with the Supabase PostgreSQL URL and `REDIS_URL` in `.env`. Compose starts the
API and Redis; it does not run a local PostgreSQL service.

## Database at a glance

| Table | Data stored |
| --- | --- |
| `public.app_users` | Application profile keyed by the Supabase Auth user UUID; role, active flag, timestamps. The ID is not a database FK to Supabase's `auth.users`. |
| `screens` | Owned TV records: human-readable screen code, name, device/app details, active status, heartbeat and successful-sync timestamps. |
| `screen_pairing_sessions` | Pairing lifecycle: pairing type, optional selected/created screen, **hashed** pairing token, status, expiry, approval and paired timestamps. |
| `screen_credentials` | **Hashed** TV credentials, last use and revocation history. A partial unique index permits at most one active credential per screen. |
| `screen_admin_sessions` | **Hashed** PIN and temporary session token, owning user, activity/expiry/revocation timestamps. A valid session can authorize protected actions on any of that user's screens. Raw PINs and tokens are not persisted. |
| `screen_sync_states` | One row per screen: desired and applied revisions, sync status, last attempt/success timestamps and last error. |
| `media_assets` | User-owned media metadata: name/type/MIME type, original and nullable generated-thumbnail storage paths, file size, checksum, dimensions, duration and status. File bytes are in Storage. |
| `playlists` | User-owned playlist name, description, version and timestamps. |
| `playlist_items` | Ordered playlist entries referencing a media asset, with optional playback duration. |
| `screen_playlist_assignments` | Assignment history between screens and playlists; `unassigned_at` marks ended assignments. At most one active assignment per screen. |
| `screen_playback_events` | TV-reported playback facts: event ID, screen/playlist/item/media IDs, playlist version, checksum, played and optional completion times, server receive time. No FKs are used so history survives deletion of referenced records. |
| `audit_logs` | Administrative action, JSON details, timestamp, and optional user/screen references. References are set null when the related record is deleted. |

### Key relationships

- A user owns screens, media assets, and playlists.
- A playlist contains ordered items; each item references one media asset.
- A screen has pairing-session and credential history, one sync-state row, and
  assignment history to playlists.
- Bulk playlist assignment updates `screen_playlist_assignments` history and
  `screen_sync_states.desired_revision`; it requires no schema migration.
- Pairing sessions can exist before a screen is created; their screen reference
  is optional during that stage.
- Playback events are deliberately independent snapshots, rather than
  foreign-key children of mutable playlist/media/screen data.

## Credentials by client

- **Management app:** `Authorization: Bearer <Supabase access token>`.
- **Paired TV:** `Authorization: Bearer <screen credential>`.
- **Pairing TV:** pairing-token header on pairing status/registration requests.
- **TV logout and admin-session revoke only:** screen credential plus
  `X-Admin-Session: <temporary token>`.

Raw screen credentials, pairing tokens, PINs, and admin-session tokens are
returned only when issued. The database stores hashes for later validation.
