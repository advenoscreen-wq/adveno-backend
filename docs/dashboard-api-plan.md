# Dashboard API Plan

**Status: implemented without database schema changes.** This plan maps the
dashboard design to existing Adveno data and defines a small read-only API set
that lets the frontend load each dashboard section independently.

## Dashboard sections

| UI section | Proposed endpoint | Data source |
| --- | --- | --- |
| Total screens, active screens, media assets, playlists | `GET /api/v1/dashboard/summary` | User-owned `screens`, `media_assets`, `playlists` |
| Playback activity chart | `GET /api/v1/dashboard/playback-activity` | `screen_playback_events.played_at` and `played_complete_at` |
| Recent screen activity | `GET /api/v1/dashboard/recent-screens` | User-owned screens ordered by `last_seen_at` |
| Recent playback activity | `GET /api/v1/dashboard/recent-playback` | User-owned playback event history |

The frontend can request these four sections in parallel and show a separate
loading or empty state for each. This avoids returning full screen, media, or
playlist records just to render dashboard counts.

## Authentication and tenant isolation

All endpoints require `Authorization: Bearer <Supabase access token>` and use
the existing `CurrentUser` dependency. Every count and list must be scoped to
`current_user.id`; client-supplied user IDs are not accepted. Existing error
responses remain `401 AUTHENTICATION_REQUIRED` for invalid authentication and
`403 USER_ACCESS_DENIED` for users who cannot access Adveno.

## Proposed endpoint contracts

### `GET /api/v1/dashboard/summary`

Returns the four KPI values in one response. `active_screens` counts screens
whose administrative `status` is `ACTIVE`; it does not mean that their last
heartbeat is recent. Media and playlist counts include all records owned by
the current user.

**Response `200`:**

```json
{
  "total_screens": 12,
  "active_screens": 9,
  "media_assets": 34,
  "playlists": 6
}
```

Implementation should return counts using one aggregate query (or scalar
subqueries) rather than loading every matching row. Empty accounts return
zeroes.

### `GET /api/v1/dashboard/playback-activity`

Returns daily playback-start counts for a bounded UTC date range. Optional
`from` and `to` query parameters must be supplied together to select the range.
When both are omitted, use the last seven complete UTC calendar days, ending at
the current UTC date, including today and the six preceding dates. Treat
`from` as inclusive and `to` as exclusive for explicitly requested ranges.
Reject a range whose end precedes its start or whose span exceeds 90 days.
Return every day in the range, including days with zero events, so the chart
can render a continuous axis.

Each event is counted in the day containing `played_at`. `played_complete_at`
is nullable, so expose `completed_count` when it is present and
`incomplete_count` when it is absent. A null completion time means completion
was not reported; it does not prove that the ad is currently playing.

**Response `200`:**

```json
{
  "from": "2026-11-24",
  "to": "2026-12-01",
  "items": [
    {
      "bucket_start": "2026-11-30T00:00:00Z",
      "play_count": 42,
      "completed_count": 39,
      "incomplete_count": 3
    }
  ]
}
```

### `GET /api/v1/dashboard/recent-screens?limit=5`

Returns screens with a recorded `last_seen_at`, newest first. `limit` defaults
to 5 and is bounded to 20. Return screen ID, name, administrative status, and
`last_seen_at`; the frontend can format the timestamp as relative time. If an
online/offline indicator is required, derive it using the configured heartbeat
timeout and return it as a separate field from administrative status. Screens
that have never reported a heartbeat are omitted from this activity list.

**Response `200`:**

```json
{
  "items": [
    {
      "screen_id": "00000000-0000-0000-0000-000000000001",
      "name": "Reception TV",
      "status": "ACTIVE",
      "last_seen_at": "2026-12-01T12:20:00Z"
    }
  ]
}
```

### `GET /api/v1/dashboard/recent-playback?limit=5`

Returns the most recent playback events by `played_at`, newest first. `limit`
defaults to 5 and is bounded to 20. Return event ID, screen ID, playlist ID,
media asset ID, playlist version, `played_at`, nullable
`played_complete_at`, and a derived completion status (`COMPLETED` or
`INCOMPLETE`). These records are immutable audit facts; do not require the
referenced playlist or media row to still exist. To scope results safely
without changing the database, join each event to its current screen and filter
by `screens.user_id`. Events remain available after playlist unassignment, but
events belonging to deleted screens are omitted from this user's dashboard.
The design supports the screenshot's ID-based display; adding deleted entity
names would require separate immutable name snapshots.

**Response `200`:**

```json
{
  "items": [
    {
      "event_id": "00000000-0000-0000-0000-000000000010",
      "screen_id": "00000000-0000-0000-0000-000000000001",
      "playlist_id": "00000000-0000-0000-0000-000000000002",
      "media_asset_id": "00000000-0000-0000-0000-000000000003",
      "playlist_version": 3,
      "played_at": "2026-12-01T12:20:00Z",
      "played_complete_at": "2026-12-01T12:20:15Z",
      "completion_status": "COMPLETED"
    }
  ]
}
```

## Data ownership without schema changes

`screen_playback_events` intentionally has no foreign keys so history survives
deletion of mutable screen, playlist, or media rows. Because events have no
owner field, dashboard playback queries must join to the existing screen row
and filter by that screen's `user_id`. This requires no migration and preserves
tenant isolation. When a screen is deleted, its events remain in the database
for audit but cannot be returned by a user-scoped dashboard query; recovering
that attribution later would require an ownership snapshot or another durable
ownership record. Existing `(screen_id, played_at)` and `screens.user_id`
indexes support these bounded queries. Keep all existing event fields and
idempotency behavior.

## Implementation notes

The implementation adds repository queries, use cases, schemas, and four
authenticated routes under a dashboard router. Focused use-case tests cover
date bounds and zero-filled days. All routes are listed in `api.md` and OpenAPI.

No database field or migration is required for this plan.
