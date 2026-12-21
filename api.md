# Adveno API

## Conventions

- Base path: `/api/v1`
- Content type: `application/json`
- Timestamps: UTC ISO 8601
- Authentication: protected endpoints use backend-validated credentials
- Errors: `{ "error": { "code": "...", "message": "...", "status_code": 400 } }`
- Secrets, credentials, and internal exception details are never returned
  in API responses. Pairing tokens are returned once by the pairing request
  endpoint so the TV can complete pairing.

For application-user routes, missing, invalid, or expired bearer tokens return
`401 AUTHENTICATION_REQUIRED`. A valid token for a user who is missing from
`app_users` or inactive returns
`403 USER_ACCESS_DENIED`.

Application-user access tokens are Supabase JWTs. Refresh tokens are opaque
secrets returned by Supabase and are never persisted directly by this backend;
the backend stores a SHA-256 digest for each active login session.

The dashboard API design is documented in
[`docs/dashboard-api-plan.md`](docs/dashboard-api-plan.md); implemented routes
and response contracts are listed below.

## Media uploads

### `POST /api/v1/media/upload-url`

Requests a Supabase Storage signed upload URL. Requires a valid Supabase access
token in `Authorization: Bearer <access_token>`. The backend creates a unique
object path scoped to the authenticated user and requests a signed URL using
the caller's token, so Supabase Storage policies still apply.

**Request:**

```json
{"file_name": "welcome.png"}
```

**Response `200`:**

```json
{
  "signed_url": "https://<project>.supabase.co/storage/v1/object/upload/sign/...",
  "storage_path": "users/<user-id>/<unique-id>/welcome.png"
}
```

Upload the file directly to `signed_url` with an HTTP `PUT`. Retain
`storage_path` for creating the media metadata record in a later request. This
endpoint only creates the upload URL; it does not create a media record.

### `POST /api/v1/media`

Registers metadata after the file has been uploaded. Requires a valid Supabase
access token in `Authorization: Bearer <access_token>`. The storage path must
belong to the authenticated user. A bucket-prefixed path such as
`adveno/users/<user-id>/<unique-id>/file.png` is accepted when `adveno` is the
configured bucket; the bucket name is removed before the object path is stored.

**Request:**

```json
{
  "name": "Lobby banner",
  "media_type": "IMAGE",
  "mime_type": "image/png",
  "storage_path": "users/<user-id>/<unique-id>/file.png",
  "file_size": 2048,
  "width": 1920,
  "height": 1080,
  "duration_seconds": null
}
```

`media_type` is `IMAGE` or `VIDEO`. Allowed MIME types are PNG, JPEG, and WebP
for images, and MP4 and WebM for video. Maximum actual object sizes are 50 MiB
for images and 500 MiB for video. Video requires a positive `duration_seconds`;
image dimensions are read from the uploaded file and any supplied dimensions
must match. The backend checks the object exists, detects its type from its file
signature, uses the actual stored size, and calculates SHA-256 from the object
bytes. Client-provided checksum values are not accepted. Video duration is
extracted from the MP4/WebM container and the supplied duration must be within
one second of the detected duration. Video width and height are stored from the
request when provided; they are positive-value validated but not extracted from
the video container. A missing object returns `422
UPLOADED_MEDIA_NOT_FOUND`; file or metadata mismatch returns `422
INVALID_MEDIA_FILE`. A path outside the authenticated user's storage folder
returns `422 INVALID_MEDIA_CREATE_REQUEST`. Registering an already registered
storage path returns `409 MEDIA_ALREADY_REGISTERED`.

Create, list, get, and update responses include `media_url`, `thumbnail_url`,
and `updated_at`. `media_url` and a populated `thumbnail_url` are public
Supabase Storage URLs built from the configured project URL, bucket, and object
path. The bucket must be configured as public for these URLs to be readable
without authentication. `thumbnail_url` is `null` for images, while a video is
processed, and after a generation failure.

After a video registration or replacement commits, the API schedules best-effort
thumbnail generation in FastAPI `BackgroundTasks`. It extracts a representative
JPEG frame (maximum width 480, preserving aspect ratio) and stores it at
`users/{user_id}/{media_id}/thumbnails/{video_sha256}.jpg`. The versioned path
and checksum-conditional database update prevent an older replacement task
from publishing a stale thumbnail. A replacement clears the prior thumbnail
reference immediately; rename-only updates do not schedule generation. The
request returns without waiting and initially returns `thumbnail_url: null`.
The task downloads and uploads via Supabase Storage using the authenticated
owner's access token; the token is not persisted or logged. Task failures do
not fail or invalidate media registration. A process restart can interrupt a
task because FastAPI `BackgroundTasks` are in-process and are not durable; a
failed thumbnail can be retried by replacing the video.

The runtime must have FFmpeg installed and available as `ffmpeg` on `PATH`.
The Docker image installs FFmpeg. For local development, install FFmpeg and
make its executable available on `PATH`. Extraction has a 30-second timeout,
uses one FFmpeg thread, and downloads no more than the existing 500 MB video
limit to a temporary file, which is removed after processing.

### `GET /api/v1/media/{media_id}`

Returns an active media asset owned by the authenticated user and its public
`media_url`, `created_at`, and `updated_at`. The response also contains related
playlist slots, assigned screens, and playback analytics:

```json
{
  "id": "uuid",
  "name": "Lobby banner",
  "media_type": "IMAGE",
  "mime_type": "image/png",
  "storage_path": "users/<user-id>/<unique-id>/file.png",
  "file_size": 2048,
  "checksum": "<64-character-sha256>",
  "width": 1920,
  "height": 1080,
  "duration_seconds": null,
  "status": "ACTIVE",
  "created_at": "2026-12-07T10:00:00Z",
  "updated_at": "2026-12-07T10:00:00Z",
  "media_url": "https://project.supabase.co/storage/v1/object/public/media/users/.../file.png",
  "thumbnail_url": null,
  "playlist_count": 1,
  "screen_count": 1,
  "play_count": 0,
  "playlists": [
    {
      "playlist_id": "uuid",
      "playlist_name": "Lobby Ads",
      "slots": [{"position": 1, "duration_seconds": null}],
      "assigned_screen_count": 1
    }
  ],
  "screens": [
    {
      "screen_id": "uuid",
      "screen_name": "Lobby TV",
      "screen_code": "IRS-001",
      "device_model": "Android TV",
      "app_version": "1.0.0",
      "connection_status": "ACTIVE",
      "last_seen_at": "2026-12-07T10:00:00Z",
      "sync_status": "SYNCED",
      "desired_revision": 4,
      "applied_revision": 4
    }
  ],
  "analytics": {
    "total_plays": 0,
    "weekly_growth_percentage": null,
    "last_played_at": null,
    "last_played_screen_name": null
  }
}
```

`playlists` includes one slot entry per position where this asset appears.
`connection_status` is the stored screen status (`ACTIVE` or `INACTIVE`);
heartbeat age does not change it. `sync_status` and revisions come from persisted sync state and
are `null` when no sync-state row exists. Empty playback history returns zero
plays and `null` for growth and last-play fields. Weekly growth compares the
last seven days with the preceding seven days; it is `null` when the preceding
period has no plays. Unknown, deleted, or another user's media returns `404
MEDIA_NOT_FOUND`.

### `GET /api/v1/media`

Lists non-deleted media owned by the authenticated user. All parameters are
optional:

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `filter_by_name` | string | none | Case-insensitive partial match against media name or filename. |
| `media_type` | `IMAGE\|VIDEO` | none | Filter by media type. |
| `in_use` | boolean | none | `true` includes assets referenced by playlists; `false` includes assets with no playlist references. |
| `sort` | `recent\|oldest\|name_asc\|size_desc` | `recent` | Sort by creation time, name, or file size. |
| `page` | integer ≥ 1 | `1` | Page number. |
| `limit` | integer 1–100 | `20` | Page size. |

Each item includes media metadata, `created_at`, `updated_at`, public
`media_url`, nullable `thumbnail_url`, and aggregate `playlist_count`,
`screen_count`, and `play_count`.
Counts are computed in aggregate queries; list requests do not issue a query
per media item. Pagination uses the shared `items`, `total_pages`, `total_items`,
`has_next`, `has_prev`, `limit`, and `page` response fields. Invalid query
values return `422`.

```json
{
  "items": [],
  "total_pages": 0,
  "total_items": 0,
  "has_next": false,
  "has_prev": false,
  "limit": 20,
  "page": 1
}
```

### `POST /api/v1/media/{media_id}/upload-url`

Requests an upload URL to replace the object for an existing active media record.
Requires a valid Supabase access token. The media record must belong to the
authenticated user. The response contains the same `storage_path` and a signed
URL configured to allow overwriting that object. Upload the replacement file
directly to the URL; use `PUT` and retain the existing object path.

An unknown, deleted, or another user's media ID returns `404 MEDIA_NOT_FOUND`.

### `PUT /api/v1/media/{media_id}`

Updates an existing media record. Requires authentication. `is_replaced` is
required. `name` is always updated. When `false`, provide only `name`; file
metadata and checksum stay unchanged. When `true`, also provide the replacement file
metadata (`media_type`, `mime_type`, `storage_path`, and `file_size`; dimensions
and duration are optional for images; video duration is required). The backend
verifies the replacement object, validates its MIME type, file size, and metadata,
and calculates a new SHA-256 checksum from the uploaded bytes. For video,
provided dimensions are positive-value validated and stored from the request.
Screens
assigned to playlists containing this media have their desired synchronization
revision incremented in the same transaction as the media update.

Rename request:


```json
{"is_replaced": false, "name": "Lobby banner"}
```

Replacement request:

```json
{
  "is_replaced": true,
  "name": "Updated banner",
  "media_type": "IMAGE",
  "mime_type": "image/png",
  "storage_path": "users/<user-id>/<unique-id>/file.png",
  "file_size": 2048,
  "width": 1920,
  "height": 1080
}
```

The response contains the saved media metadata and `screen_sync`, an array of
`screen_id` and `desired_revision` values for every active screen using the
media through an assigned playlist. If no screen currently uses the media, the
array is empty.

### `DELETE /api/v1/media/{media_id}`

Soft-deletes an owned media asset, preserving playback event history. If any
playlist references the media, the default request returns `409 MEDIA_IN_USE`.
Use `?force=true` to delete those playlist items; remaining items are resequenced,
affected playlist versions are incremented, and desired revisions are advanced
for screens assigned to those playlists. The media row remains with
`status=DELETED` and is excluded from listings.

```json
{
  "id": "uuid",
  "deleted": true,
  "affected_playlist_count": 2,
  "affected_screen_count": 3
}
```

The associated Supabase Storage object is removed using the caller's Supabase
access token. Storage failure returns `502 STORAGE_SERVICE_ERROR` and the
request database transaction is rolled back. Unknown, deleted, or another
user's media returns `404 MEDIA_NOT_FOUND`.

## BFF OAuth authentication

### `GET /api/v1/auth/me`

Returns the active Adveno application user associated with the bearer access
token. Use this endpoint after sign-in to check whether the authenticated user
can access the management API; it does not fetch screen data.

**Headers:** `Authorization: Bearer <access_token>`

**Response `200`:**

```json
{
  "id": "00000000-0000-0000-0000-000000000099",
  "role": "USER",
  "is_active": true
}
```

Missing or invalid/expired tokens return `401 AUTHENTICATION_REQUIRED`. A valid
token whose user is absent from `app_users` or inactive returns
`403 USER_ACCESS_DENIED`.

### `GET /api/v1/auth/google/request`

Creates a single-use OAuth state in the cache and redirects the browser to
the configured Google OAuth authorization URL using PKCE. The state and code
verifier are held server-side, and the browser receives a matching short-lived
HttpOnly state cookie. This route selects the `WEB` platform. The client cannot
provide a redirect URI; the final browser destination is configured by
`OAUTH_WEB_REDIRECT_URI`.

### `GET /api/v1/auth/google/mobile/request?code_challenge=<challenge>`

Starts Google OAuth for a native client. The app must generate a PKCE verifier
before opening the system browser, store the verifier in secure platform storage,
and send its S256 challenge here. The challenge must be 43 URL-safe characters.
The backend stores the challenge with the short-lived OAuth state and redirects
to Supabase with HTTP `307`. The callback destination is the backend callback;
the app deep link is fixed by `OAUTH_FLUTTER_MOBILE_REDIRECT_URI` and is never accepted
from the request. Open this endpoint URL directly in the system browser so its
OAuth state cookie is present on the provider callback; don’t fetch it in the
app and then open only the provider URL. This route selects the
`FLUTTER_MOBILE` platform. The app redirect URI is configured by
`OAUTH_FLUTTER_MOBILE_REDIRECT_URI`; no redirect URI is accepted from the client.

### `GET /api/v1/auth/google/callback`

Validates and consumes the single-use OAuth state, exchanges the authorization
code with its server-side PKCE verifier, creates or updates the application
user, and stores a session row containing only the SHA-256 hash of the refresh
token. A browser login sets the raw refresh token in the configured HttpOnly
cookie and redirects to `OAUTH_WEB_REDIRECT_URI`. A mobile login stores the
OAuth tokens temporarily in Redis for `MOBILE_HANDOFF_TTL_SECONDS` (default 60)
and redirects to the configured app deep link with a one-time handoff code; no
OAuth token is placed in the URL. Provider authorization errors use the
standard JSON error envelope in browser flows and a mapped `error_code` deep
link in mobile flows; disabled signups map to `SIGNUP_DISABLED`.
Configure `OAUTH_FLUTTER_MOBILE_REDIRECT_URI` to the app's registered deep link
(`adveno://auth-callback`) and `MOBILE_HANDOFF_TTL_SECONDS`
to a short lifetime (default 60 seconds).
`OAUTH_REDIRECT_URI` remains the fixed backend callback registered with the OAuth
provider; `OAUTH_WEB_REDIRECT_URI` and `OAUTH_FLUTTER_MOBILE_REDIRECT_URI` are the
server-selected post-login destinations.

### `POST /api/v1/auth/google/mobile/exchange`

Exchanges a mobile handoff code and its PKCE verifier for the OAuth token pair.
The code is single-use, expires after the configured handoff TTL, and is stored
in Redis under its hash. The backend checks the verifier challenge and deletes
the handoff atomically; an incorrect verifier does not consume the code, and
concurrent valid exchanges can redeem it only once.

**Request:**

```json
{
  "handoff_code": "one-time-code-from-app-link",
  "code_verifier": "securely-stored-pkce-verifier"
}
```

The response is the same JSON token structure as `/auth/refresh`. The Flutter
app must keep the verifier in secure storage across the external-browser round
trip, store returned tokens in secure storage, and never log either value.
Unknown, expired, replayed, or mismatched handoffs return `400
INVALID_OAUTH_HANDOFF`.

### `POST /api/v1/auth/refresh`

Accepts a Supabase refresh token in the JSON request body and returns the new
access token and rotated refresh token. The token must match a non-expired,
non-revoked session in the database. The backend rotates the stored hash and
sets the new refresh token in the same HttpOnly session cookie. The previous
refresh token is invalid immediately after a successful rotation. Concurrent
requests using the same refresh token are serialized; only one can rotate it.

**Request:**

```json
{"refresh_token": "..."}
```

**Response `200`:**

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

An unknown, expired, revoked, or previously rotated token returns `401` with
`INVALID_REFRESH_TOKEN`. A provider rejection of the refresh token maps to the
same error. The response body contract remains unchanged.

### `POST /api/v1/auth/logout`

Revokes the session identified by the configured refresh-token cookie, or by
the optional JSON body for native clients, and clears the cookie. Missing or
unknown tokens are treated idempotently.

Native request body: `{"refresh_token":"..."}`. Browser clients can continue
to omit the body and use the HttpOnly cookie.

**Response `204`:** empty body. The session row remains stored with
`revoked_at` set; raw tokens are never stored.

### `POST /api/v1/auth/logout-all`

Requires `Authorization: Bearer <access_token>` for an active application user.
Revokes all unexpired, unrevoked refresh sessions owned by that user and clears
the current refresh-token cookie. Other users' sessions are unaffected.

**Response `204`:** empty body. Revoked session records are retained for audit.

## Screen pairing

## Playlists

### `POST /api/v1/playlists`

Creates a playlist for the authenticated user with selected media assets. Every
media ID must exist and belong to that user. Item positions must be unique;
items are returned in position order. `duration_seconds` is optional per item.

**Request:**

```json
{
  "name": "Lobby playlist",
  "description": "Lobby content",
  "items": [
    {"media_asset_id": "uuid", "position": 1, "duration_seconds": 15},
    {"media_asset_id": "uuid", "position": 2}
  ]
}
```

An unavailable or unowned media ID returns `404 MEDIA_NOT_FOUND`.

### `GET /api/v1/playlists`

Lists the authenticated user's playlists using the shared pagination response.
Supports `page` (default `1`), `limit` (default `20`, maximum `100`), and
`filter_by_title`, which searches both playlist names and descriptions. Optional
`assigned=true|false` filters by whether at least one active screen assignment
exists. `sort` accepts `recent` (default; newest `updated_at` first), `oldest`,
or `name_asc`; ID is the deterministic tie-breaker. Each item includes
`updated_at`, `assigned_screen_count`, `total_duration_seconds`, compact
`assigned_screens`, and ordered media `items` with media ID/name/type/MIME,
public `media_url`, nullable public `thumbnail_url`, original duration,
dimensions, position, and configured item duration. Existing playlist-item
`id`, `media_asset_id`, `position`, and
`duration_seconds` fields are retained. Counts and media/screen relationships are loaded in a fixed number of
queries. Deleted or unowned media is omitted.

**Query parameters:** `filter_by_title` (optional, max 255), `assigned`
(optional boolean), `sort` (`recent|oldest|name_asc`), `page` (default `1`, >=1),
and `limit` (default `20`, 1–100).

Each playlist item computes its contribution to `total_duration_seconds` from
the media's stored video duration for videos, or the configured item duration
for images; missing durations contribute zero.

### `GET /api/v1/playlists/{playlist_id}`

Returns playlist metadata, ordered active/owned media items, and active assigned
screens for the authenticated owner. Media items include file size, dimensions,
original video duration, configured item duration, position, public `media_url`,
and nullable public `thumbnail_url`. Images and videos without a generated
thumbnail return `thumbnail_url: null`. Screen summaries include device/app details, `last_seen_at`,
stored `ACTIVE`/`INACTIVE` status as `connection_status`, stored `sync_status`,
derived `display_status`, and desired and applied revisions. A missing sync-state
row yields `null` values; no state is fabricated. Heartbeat age does not change
the screen status. Deleted or unowned media is omitted. Empty
playlists and playlists with no active assignments return empty arrays and zero
counts/duration. Missing or unowned playlists return `404 PLAYLIST_NOT_FOUND`.

### `PUT /api/v1/playlists/{playlist_id}/screens`

Replaces the complete active screen assignment set for an owned playlist.
Screen IDs must be unique, exist, and belong to the authenticated user. Empty
`screen_ids` unassigns every screen currently assigned to the playlist.
Previously assigned screens are retained as history with `unassigned_at`; newly
selected screens are assigned, and screens moved from another playlist are
reported separately as reassigned. Repeating the current selection makes no
assignment or revision changes.

**Request:**

```json
{"screen_ids": ["<screen-uuid-1>", "<screen-uuid-2>"]}
```

**Response `200`:** `assigned_screen_ids` are newly assigned screens;
`unassigned_screen_ids` were removed from this playlist;
`reassigned_screen_ids` moved from a different playlist. `screen_sync` contains
one entry per changed screen with the incremented desired revision and an
`assignment_result` of `ASSIGNED`, `UNASSIGNED`, or `REASSIGNED`.

```json
{
  "playlist_id": "<playlist-uuid>",
  "assigned_screen_ids": ["<new-screen-uuid>"],
  "unassigned_screen_ids": ["<removed-screen-uuid>"],
  "reassigned_screen_ids": ["<moved-screen-uuid>"],
  "screen_sync": [
    {"screen_id": "<new-screen-uuid>", "desired_revision": 5, "assignment_result": "ASSIGNED"},
    {"screen_id": "<removed-screen-uuid>", "desired_revision": 6, "assignment_result": "UNASSIGNED"},
    {"screen_id": "<moved-screen-uuid>", "desired_revision": 2, "assignment_result": "REASSIGNED"}
  ]
}
```

The operation uses the request-scoped PostgreSQL transaction. It locks the
playlist and the affected screen rows in deterministic order; the existing
partial unique index remains the final guard against multiple active
assignments. Any failure rolls back assignment history changes and sync
revisions. Invalid or cross-user screen IDs return `422 INVALID_SCREEN_IDS`;
unknown/unowned playlist returns `404 PLAYLIST_NOT_FOUND`; a concurrent
constraint conflict returns `409 SCREEN_ASSIGNMENT_CONFLICT`.

### `PUT /api/v1/playlists/{playlist_id}`

Replaces the playlist name, description, and complete ordered item list. The
item list may be empty. Every selected media ID must exist and belong to the
authenticated user. Active screens assigned to the playlist have their desired
sync revision incremented after the update.

### `DELETE /api/v1/playlists/{playlist_id}`

Deletes the authenticated user's playlist, its items, and all active and
historical screen assignments. Screens currently assigned to it have their
desired sync revision incremented so they can clear the deleted playlist.
Returns `204 NO CONTENT`; an unknown or unowned playlist returns
`404 PLAYLIST_NOT_FOUND`. Assignment rows are hard-deleted because their
`playlist_id` foreign key restricts playlist deletion; playback event history
is stored independently and remains intact.

### `GET /api/v1/screens`

Lists the authenticated user's screens with pagination. Accepts `page`
(default `1`), `limit` (default `20`, maximum `100`), and optional
`filter_by_name` for case-insensitive partial matching against screen name or
screen code. Each item includes screen identity, device model/app version,
heartbeat and successful-sync timestamps, the assigned playlist summary
(`id`, `name`, `version`) or `null`, and sync state (`desired_revision`,
`applied_revision`, `sync_status`, `last_successful_sync_at`, `last_error`) or
`null` if no sync state exists. This supports the screen cards without extra
requests per row. Optional `filter_by_status` accepts `active`, `inactive`, or
`sync_error`; the last value matches screens whose synchronization state is
`FAILED`. Status filtering is case-insensitive and applies before pagination.
Each item's sync state also includes the derived `display_status`, following
the same revision and five-minute freshness rules as screen details. The
screen's `ACTIVE`/`INACTIVE` status is returned directly and is not inferred
from heartbeat age. Use `filter_by_status=active|inactive|sync_error` to filter
the screen list.

**Response `200` item example:**

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "screen_code": "SCR-ABCD-EFGH-JKLM-NPQR",
  "name": "Reception Main TV",
  "status": "ACTIVE",
  "device_model": "Android TV",
  "app_version": "2.4.1",
  "last_seen_at": "2026-12-01T12:20:00Z",
  "last_successful_sync_at": "2026-12-01T12:18:00Z",
  "assigned_playlist": {"id": "00000000-0000-0000-0000-000000000002", "name": "Summer Promo Loop", "version": 2},
  "sync_state": {
    "desired_revision": 84,
    "applied_revision": 84,
    "display_status": "SYNCED",
    "sync_status": "SYNCED",
    "last_successful_sync_at": "2026-12-01T12:18:00Z",
    "last_error": null
  }
}
```

### `GET /api/v1/screens/reconnect-options`

Returns a compact, paginated list of screens owned by the authenticated user
for selecting a reconnect target. Accepts optional `filter_by_name` (matches
screen name or code), `page` (default `1`), and `limit` (default `20`, maximum
`100`). Both `ACTIVE` and `INACTIVE` screens are included. Requires a valid
Supabase access token.

Each item contains only `id`, `screen_code`, `name`, nullable `location`, and
`status`:

```json
{
  "items": [
    {
      "id": "00000000-0000-0000-0000-000000000001",
      "screen_code": "IRS-001",
      "name": "Reception TV",
      "location": "Lobby",
      "status": "INACTIVE"
    }
  ],
  "total_pages": 1,
  "total_items": 1,
  "has_next": false,
  "has_prev": false,
  "limit": 20,
  "page": 1
}
```

### `PATCH /api/v1/screens/{screen_id}`

Updates the screen's user-managed display name, location, and/or screen code.
Requires a valid Supabase access token. The screen must belong to the
authenticated user. The screen code is unique and must use three ASCII letters,
a hyphen, and at least three digits (for example `IRS-001`). Location may be
cleared with `null`.

**Request:** `{"name": "Lobby TV", "location": "Floor 2", "screen_code": "IRS-001"}`

All fields are optional, but at least one must be supplied. The response
includes the updated screen ID, code, name, location, status, and update
timestamp. An unknown or another user's screen returns `404 SCREEN_NOT_FOUND`.

New screen codes are generated from the first three letters of the screen name
(falling back to `SCR`) followed by a per-prefix, increasing number padded to at
least three digits, such as `IRS-001`, `IRS-002`. A database counter makes
generation safe for concurrent registrations.

### `GET /api/v1/screens/{screen_id}/playback-events`

Returns paginated playback audit history for an owned screen. Requires a valid
Supabase access token. Screen identity and heading data are omitted; use the
screen detail endpoint for those fields.

Query parameters: `period` is `TODAY` (default), `YESTERDAY`, `LAST_7_DAYS`, or
`CUSTOM`; custom periods require UTC-aware `from` and `to` timestamps with
`from < to`. `search` filters event, playlist, and media identifiers/names.
`completion_status` may be `COMPLETED` or `INCOMPLETE`. `page` defaults to 1;
`limit` defaults to 20 and is capped at 100. Events are ordered newest first.
`summary` counts today's events and completed/incomplete events in the selected
period (independent of text and completion filters); pagination totals reflect
all supplied filters. An incomplete event has `played_complete_at: null` and is
not asserted to be currently playing.

Each item includes event and playlist/media IDs, playlist and media names where
the records still exist, current public media URL and checksum when available,
the checksum recorded at playback, integrity status, playback timestamps,
duration when completed, and receipt time. The audit event is retained even if
the referenced playlist or media has since been deleted.

**Response `200` shape:**

```json
{
  "summary": {"events_today": 128, "completed_events": 124, "incomplete_events": 4},
  "items": [{
    "event_id": "00000000-0000-0000-0000-000000000001",
    "playlist_id": "00000000-0000-0000-0000-000000000002",
    "playlist_name": "Summer Promo Loop",
    "playlist_item_id": "00000000-0000-0000-0000-000000000003",
    "playlist_version": 2,
    "media_asset_id": "00000000-0000-0000-0000-000000000004",
    "media_name": "summer-promo.mp4",
    "media_type": "VIDEO",
    "media_url": "https://project.supabase.co/storage/v1/object/public/media/summer-promo.mp4",
    "media_checksum_at_play": "sha256-at-play",
    "current_media_checksum": "sha256-current",
    "integrity_status": "DIFFERS_FROM_CURRENT_ASSET",
    "played_at": "2026-12-02T12:28:10Z",
    "played_complete_at": "2026-12-02T12:28:40Z",
    "duration_seconds": 30.0,
    "completion_status": "COMPLETED",
    "received_at": "2026-12-02T12:28:41Z"
  }],
  "total_pages": 1,
  "total_items": 1,
  "has_next": false,
  "has_prev": false,
  "limit": 20,
  "page": 1
}
```

### `POST /api/v1/screens/{screen_id}/disconnect`

Sends a `LOGOUT` action to the screen's WebSocket. The endpoint does not change
database state; the TV handles the message and calls `POST /api/v1/screens/logout`
to revoke its credential and mark itself `INACTIVE`. Returns `204 NO CONTENT`.

### `POST /api/v1/screens/{screen_id}/actions`

Send a dashboard action to one screen's authenticated WebSocket connection.
Requires the normal user `Authorization: Bearer <access-token>` header and
ownership of the screen.

Request:

```json
{"action": "SYNC"}
```

`action` is one of `SYNC`, `PLAYBACK_PUSH`, or `LOGOUT`. Returns `202`:

```json
{
  "screen_id": "00000000-0000-0000-0000-000000000001",
  "action": "SYNC",
  "command_id": "00000000-0000-0000-0000-000000000002",
  "delivered": true
}
```

`command_id` is `null` and `delivered` is `false` when a `LOGOUT` is accepted
for a disconnected screen; no database state is changed by the action request.
`SYNC` and `PLAYBACK_PUSH` require a live connection and return
`409 SCREEN_NOT_CONNECTED` otherwise. A delivered command means it was written
to the WebSocket; it does not confirm that the TV completed the action. The
screen ID must belong to the authenticated user or the API returns
`404 SCREEN_NOT_FOUND`.

### `GET /api/v1/screens/connection` (WebSocket)

Connect each TV using `wss://<api-host>/api/v1/screens/connection` and
`Authorization: Bearer <screen-credential>`. The server validates the existing
screen credential and derives the screen ID from it. The TV must not pass a
screen ID in the URL or query string. Invalid, revoked, or missing credentials
close the connection with code `4401`.

After connection, the server sends:

```json
{"type":"CONNECTED","screen_id":"00000000-0000-0000-0000-000000000001","connection_id":"00000000-0000-0000-0000-000000000002"}
```

The TV sends `{"type":"HEARTBEAT"}` every 30 seconds; the server replies
`{"type":"HEARTBEAT_ACK"}`. These messages do not revalidate credentials or
write heartbeat data to the database. If no message arrives for 75 seconds,
the server closes the socket and stores `DISCONNECTED`. Only one current
connection is tracked per screen; a newer connection replaces the older one.
Logout, disconnect, screen deletion, and reconnect credential replacement
close the existing socket. The database connection state is exposed in screen
list/detail as `realtime_status` (`CONNECTED` or `DISCONNECTED`). This is
separate from the screen's stored `ACTIVE`/`INACTIVE` status. The server resets
persisted connections to `DISCONNECTED` at startup and shutdown to clear
connections left behind by process restarts.

Dashboard commands arrive as:

```json
{"type":"ACTION","command_id":"00000000-0000-0000-0000-000000000002","action":"SYNC","issued_at":"2026-12-21T12:00:00Z"}
```

`SYNC` starts the TV's existing sync flow. `PLAYBACK_PUSH` asks it to send its
locally queued playback events using the existing playback-events API. `LOGOUT`
closes the socket; the server also revokes the screen credential and marks the
screen inactive. The existing protected `POST /api/v1/screens/logout` endpoint
performs the credential revocation and screen deactivation after the TV calls
it, then the server closes that TV's WebSocket connection.

### `POST /api/v1/screens/logout`

The screen authenticates with its own credential in the `Authorization:
Bearer <screen-credential>` header. The endpoint revokes that credential,
marks the screen `INACTIVE`, and returns `204 NO CONTENT`; it preserves the
screen and related data. The TV should clear its local credential after
success. Invalid credentials return `401 INVALID_SCREEN_CREDENTIAL` or `404
SCREEN_NOT_FOUND`; revoked credentials return `401 SCREEN_DISCONNECTED`.
Successful TV authentication with a valid, unrevoked credential records a
heartbeat and sets the screen `ACTIVE`, including after it was inactive.

### `DELETE /api/v1/screens/{screen_id}`

Permanently deletes an owned screen and its dependent credentials, pairing
sessions, playlist assignments, and sync state. Returns `204 NO CONTENT`.

### `GET /api/v1/screens/{screen_id}`

Returns the screen detail for the authenticated owner. In addition to screen
identity and `assigned_playlist` (the existing playlist response, or `null`),
the response includes device/app details, provision date, the stored screen
status (`ACTIVE` or `INACTIVE`), sync state, credential status without credential secrets,
and the latest recorded playback event with media details when that media still
exists. Heartbeat timestamps are informational and do not determine screen status.
The `connection` object also includes realtime WebSocket status (`CONNECTED` or
`DISCONNECTED`); this describes the live command channel and remains separate
from the stored screen status. Screen list items include this status too.
Credential status is `ACTIVE`,
`REVOKED`, or `NEVER_ISSUED`. A playback record with no completion time is
reported as `INCOMPLETE`; that does not mean playback is currently active.
`sync_state.display_status` is derived without writing to the database:
`SYNCED` when desired and applied revisions match; `SYNCING` when revisions
differ, stored `sync_status` is `SYNCING`, and `last_sync_started_at` is within
the previous five minutes; otherwise `SYNC_REQUIRED`. The persisted
`sync_status` and `last_error` remain available for diagnostics. A stale
`SYNCING` status therefore appears as `SYNC_REQUIRED` after five minutes.

**Response `200`:**

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "screen_code": "SCR-ABCD-EFGH-JKLM-NPQR",
  "name": "Reception Main TV",
  "status": "ACTIVE",
  "updated_at": "2026-12-01T12:20:00Z",
  "created_at": "2026-11-30T12:00:00Z",
  "device_model": "Android TV",
  "app_version": "2.4.1",
  "connection": {
    "status": "ACTIVE",
    "last_seen_at": "2026-12-01T12:20:00Z"
  },
  "assigned_playlist": null,
  "sync_state": {
    "desired_revision": 84,
    "applied_revision": 84,
    "display_status": "SYNCED",
    "sync_status": "SYNCED",
    "last_sync_started_at": "2026-12-01T12:18:00Z",
    "last_successful_sync_at": "2026-12-01T12:18:00Z",
    "last_error": null
  },
  "credential": {
    "status": "ACTIVE",
    "created_at": "2026-11-30T12:01:00Z",
    "last_used_at": "2026-12-01T12:20:00Z",
    "revoked_at": null
  },
  "latest_playback": {
    "event_id": "00000000-0000-0000-0000-000000000010",
    "playlist_id": "00000000-0000-0000-0000-000000000002",
    "playlist_item_id": "00000000-0000-0000-0000-000000000004",
    "media_asset_id": "00000000-0000-0000-0000-000000000003",
    "playlist_version": 3,
    "media_checksum": "played-checksum",
    "played_at": "2026-12-01T12:19:00Z",
    "played_complete_at": null,
    "completion_status": "INCOMPLETE",
    "media": {
      "id": "00000000-0000-0000-0000-000000000003",
      "name": "Summer Campaign",
      "media_type": "IMAGE",
      "mime_type": "image/png",
      "checksum": "current-checksum",
      "media_url": "https://project.supabase.co/storage/v1/object/public/adveno/users/example/summer.png"
    }
  }
}
```

`sync_state`, `latest_playback`, or `latest_playback.media` can be `null` when
the corresponding record is absent. Resolution, network diagnostics, and
client architecture are not persisted by the current backend and are not
included. Only the latest playback event is returned; the full history belongs
to the playback activity endpoint.

### `PUT /api/v1/screens/{screen_id}/playlist`

Assigns a playlist to an owned screen. Replacing an assignment preserves its
history, and the screen's desired sync revision is incremented. Repeating the
same assignment is idempotent.

**Request:** `{"playlist_id": "uuid"}`

### `DELETE /api/v1/screens/{screen_id}/playlist`

Removes the active playlist assignment from an owned screen while preserving
assignment history and incrementing the screen's desired sync revision.
Returns `204 NO CONTENT`; repeating the request when no playlist is assigned is
idempotent.

### `POST /api/v1/pairing/sessions`

Creates a pending pairing session for a TV. The backend stores only a SHA-256
hash of the generated token and returns the raw token once. No screen record is
created by this request. The frontend must select a pairing type. For
both pairing types, the new session initially has no `screen_id`. A reconnect
target can be selected later.

**Request:**

```json
{"pairing_type": "NEW_SCREEN"}
```

```json
{"pairing_type": "RECONNECT_EXISTING"}
```

**Response `201`:**

```json
{
  "session_id": "uuid",
  "pairing_token": "one-time-token",
  "expires_at": "2026-11-13T15:10:00Z"
}
```

### `GET /api/v1/pairing/sessions/{session_id}`

Returns the pairing status for the specified session. Send the pairing token
received from the create endpoint in the `X-Pairing-Token` header.

**Response `200`:**

```json
{"status": "PENDING"}
```

An unknown session ID or invalid token returns `404 PAIRING_SESSION_NOT_FOUND`.
The session status is `PENDING` after creation, `CONNECTING` after approval,
and `PAIRED` after screen creation or successful credential issuance. An
expired pending or connecting session is reported as `EXPIRED`.

### `GET /api/v1/pairing/sessions/verify`

Checks a scanned pairing session for an authenticated application user. Send a
valid Supabase access token in the `Authorization: Bearer <access_token>`
header and the scanned raw pairing token in the `X-Pairing-Token` header. The
server hashes the token to find the session. The response includes the session
status, expiry, selected pairing type, screen reference, and whether a screen
record currently exists. Expired sessions return `200` with `status: "EXPIRED"`; an unknown session returns
`404 PAIRING_SESSION_NOT_FOUND`. Missing, invalid, or expired authentication
returns `401 AUTHENTICATION_REQUIRED`; an inactive or missing application user
returns `403 USER_ACCESS_DENIED`.

**Response `200`:**

```json
{
  "session_id": "uuid",
  "status": "PENDING",
  "pairing_type": null,
  "screen_id": null,
  "screen_exists": false,
  "expires_at": "2026-11-13T15:10:00Z",
  "created_at": "2026-11-13T15:00:00Z"
}
```

### `POST /api/v1/pairing/sessions/approve`

Starts pairing for a pending session. Requires a valid Supabase access token in the
`Authorization` header and the scanned QR token in `X-Pairing-Token`. For
`NEW_SCREEN`, send an empty JSON object. For `RECONNECT_EXISTING`, send the ID
of a screen owned by the authenticated user (including an inactive screen):

```json
{"screen_id": "uuid"}
```

Approval changes the session to `CONNECTING`. Reconnect associates the session
with the existing screen, preserves its data, revokes its active credential,
and marks the screen `INACTIVE` until the replacement credential is issued.
The TV completes pairing by creating a new screen (`NEW_SCREEN`) or requesting
a credential (`RECONNECT_EXISTING`). Those operations set `PAIRED` and `paired_at`.
Expired sessions return `410 PAIRING_SESSION_EXPIRED`; sessions that are no
longer pending return `409 PAIRING_SESSION_NOT_PENDING`.

**Response `200`:**

```json
{
  "session_id": "uuid",
  "pairing_type": "NEW_SCREEN",
  "status": "CONNECTING",
  "screen_id": null,
  "paired_at": null
}
```

### `POST /api/v1/pairing/sessions/{session_id}/screen`

Creates a screen for a `CONNECTING` `NEW_SCREEN` session. The TV authenticates
using the session ID and raw token in `X-Pairing-Token`; no app-user Supabase
token is required. The screen owner comes from the management user who approved
the pairing session. The request is rejected unless the session is `CONNECTING`;
reconnect sessions and sessions that already have a screen cannot create
another one. The backend assigns the screen ID and screen code, creates its
credential, and changes the session to `PAIRED` with `paired_at` in the same
transaction.

```json
{
  "name": "Lobby TV",
  "device_model": "Model X",
  "app_version": "1.2.3"
}
```

The device fields are optional. The response contains `screen_id`,
`screen_code`, `name`, and a newly generated raw `credential`. The raw credential
is returned once; PostgreSQL stores only its SHA-256 hash. The TV should retain
the credential and use it for subsequent device authentication.

### `POST /api/v1/pairing/sessions/{session_id}/credential`

Issues a fresh credential for a `CONNECTING` reconnect session. Requires the session's raw
pairing token in `X-Pairing-Token`. The current active credential is revoked and
kept for history when present; a new credential is created if none exists. The
credential is returned once, with only its SHA-256 hash stored in PostgreSQL.
This changes the session to `PAIRED` and sets `paired_at`. Calling this endpoint
again for a completed session rotates the credential again.

**Response `200`:** `screen_id` and the new raw `credential`.

## Screen device endpoints

Device endpoints require the TV credential in
`Authorization: Bearer <screen-credential>`. A missing or malformed credential
returns `401 INVALID_SCREEN_CREDENTIAL`; a credential with no screen returns
`404 SCREEN_NOT_FOUND`; a revoked credential returns `401
SCREEN_DISCONNECTED`. A valid unrevoked credential reactivates an inactive
screen and records its heartbeat.

### `POST /api/v1/screens/credential/verify`

Checks whether the TV's locally stored credential still belongs to an active
screen. Requires `Authorization: Bearer <screen-credential>` and no request
body. On success, also records the heartbeat and credential use time.

**Response `200`:**

```json
{"valid": true}
```

Unknown credentials return `404 SCREEN_NOT_FOUND`. Revoked credentials return
`401 SCREEN_DISCONNECTED`; missing or malformed
credentials return `401 INVALID_SCREEN_CREDENTIAL`.

### `POST /api/v1/screens/sync-check`

Records a heartbeat and returns whether the TV needs to synchronize, together
with the desired revision to acknowledge after applying that snapshot.

**Response `200`:**

```json
{"need_sync": true, "desired_revision": 4}
```

### `POST /api/v1/screens/sync-acknowledgments`

Acknowledges that the TV has successfully applied the supplied revision.
Requires a screen credential. `applied_revision` must be a non-negative
integer no greater than the latest `desired_revision` returned by sync-check.
Future revisions return `409 SYNC_REVISION_CONFLICT`; stale acknowledgments
are idempotently ignored. A missing synchronization row returns
`404 SCREEN_SYNC_STATE_NOT_FOUND`. The endpoint updates synchronization state
and the screen's last successful sync time.

**Request:**

```json
{"applied_revision": 4}
```

**Response `202`:** empty body.

### `POST /api/v1/screens/logout`

Revokes the screen credential used for this request and returns
`204 NO CONTENT`. The credential record is retained for history, and the screen
and its playlist/sync data remain. The TV should clear the local credential
after success and return to pairing. Subsequent use of the revoked credential
returns `401 SCREEN_DISCONNECTED`.

## Health endpoints

### `GET /api/v1/health`

Reports that the API process is running. No authentication is required.

**Response `200`:**

```json
{"status": "ok"}
```

### `GET /api/v1/ready`

Checks critical dependency readiness. No authentication is required.

**Response `200`:**

```json
{"status": "ready"}
```

**Response `503`:** The database is unavailable.

```json
{"detail": "Database is unavailable"}
```

## Dashboard

All dashboard endpoints require `Authorization: Bearer <Supabase access token>`.
They use the authenticated user's ID and do not accept a client-supplied owner ID.
The four independent sections can be loaded in parallel. No database field or
migration was added.

### `GET /api/v1/dashboard/summary`

Returns user-owned KPI counts. `active_screens` is the administrative screen
status, not a live-online calculation.

```json
{"total_screens": 12, "active_screens": 9, "media_assets": 34, "playlists": 6}
```

### `GET /api/v1/dashboard/playback-activity?from=2026-11-24&to=2026-12-01`

Both dates are optional but must be provided together. `from` is inclusive and
`to` is exclusive, interpreted as UTC dates. By default, the activity covers
today and the six preceding UTC calendar days. Ranges over 90 days are
rejected. The response includes empty dates with zero counts. A missing
completion timestamp means incomplete reporting, not necessarily currently
playing.

```json
{
  "from": "2026-11-24",
  "to": "2026-12-01",
  "items": [
    {"bucket_start": "2026-11-30T00:00:00Z", "play_count": 42, "completed_count": 39, "incomplete_count": 3}
  ]
}
```

### `GET /api/v1/dashboard/recent-screens?limit=5`

`limit` defaults to 5 and must be 1–20. Screens without a heartbeat are omitted.

```json
{"items": [{"screen_id": "00000000-0000-0000-0000-000000000001", "name": "Reception TV", "status": "ACTIVE", "last_seen_at": "2026-12-01T12:20:00Z"}]}
```

### `GET /api/v1/dashboard/recent-playback?limit=5`

`limit` defaults to 5 and must be 1–20. Events are ordered newest first and
include immutable IDs and the nullable completion timestamp. `completion_status`
is `COMPLETED` when `played_complete_at` is set and `INCOMPLETE` otherwise.
Events are associated with a user by joining their current screen owner; events
for deleted screens remain stored but are not returned in a user's dashboard.

```json
{
  "items": [{
    "event_id": "00000000-0000-0000-0000-000000000010",
    "screen_id": "00000000-0000-0000-0000-000000000001",
    "playlist_id": "00000000-0000-0000-0000-000000000002",
    "playlist_item_id": "00000000-0000-0000-0000-000000000004",
    "media_asset_id": "00000000-0000-0000-0000-000000000003",
    "playlist_version": 3,
    "played_at": "2026-12-01T12:20:00Z",
    "played_complete_at": "2026-12-01T12:20:15Z",
    "completion_status": "COMPLETED"
  }]
}
```
