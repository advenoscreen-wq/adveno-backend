# Playlist Management API Contract

All routes below are under `/api/v1` and require
`Authorization: Bearer <Supabase access token>`. Playlist and screen IDs are
scoped to the authenticated user. OpenAPI exposes the request/response models
used by these routes; the full API reference is in [`../api.md`](../api.md).

## `GET /playlists`

### Query parameters

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `filter_by_title` | string, max 255 | none | Case-insensitive partial match against playlist name or description. |
| `assigned` | boolean | none | `true` requires an active assignment; `false` requires none. |
| `sort` | `recent\|oldest\|name_asc` | `recent` | Sort by `updated_at` descending/ascending or name ascending; playlist ID breaks ties. |
| `page` | integer >= 1 | `1` | Page number. |
| `limit` | integer 1–100 | `20` | Page size. |

Returns the shared pagination envelope (`items`, `total_pages`, `total_items`,
`has_next`, `has_prev`, `limit`, `page`). Each item uses
`PlaylistListItemResponse` and contains existing playlist fields plus
`updated_at`, `assigned_screen_count`, `total_duration_seconds`, compact
`assigned_screens` (`screen_id`, `screen_name`, `screen_code`), and ordered
`items`. Each item entry retains the existing item `id`, `media_asset_id`,
`position`, and configured `duration_seconds`, and adds `media_name`, `media_type`,
`mime_type`, `media_url`, nullable `thumbnail_url`, `media_duration_seconds`, `width`, `height`,
`position`, and configured `duration_seconds`.

Playlist duration sums actual stored video duration for videos and configured
item duration for images; missing durations contribute zero. Deleted or
unowned media rows are not exposed. Media and screen data are fetched in bulk
for the page, avoiding per-playlist relationship queries.

## `GET /playlists/{playlist_id}`

Returns `PlaylistDetailsResponse`: playlist metadata, the same playlist item
order, plus each item's `file_size`; and active assigned screens. Screen entries
include screen identity, device model, app version, `last_seen_at`,
`connection_status`, stored `sync_status`, derived `display_status`,
`desired_revision`, and `applied_revision`. Missing sync state is returned as
null. `connection_status` is the stored `ACTIVE`/`INACTIVE` screen status;
heartbeat age does not change it. Empty playlist and screen collections are valid. Deleted or
unowned media is omitted. Missing or unowned playlists return
`404 PLAYLIST_NOT_FOUND`.

## `PUT /playlists/{playlist_id}/screens`

Replaces the complete active assignment set for the playlist.

### Request model: `AssignPlaylistScreensRequest`

```json
{
  "screen_ids": [
    "00000000-0000-0000-0000-000000000101",
    "00000000-0000-0000-0000-000000000102"
  ]
}
```

`screen_ids` is required, may be empty, and cannot contain duplicates. Every ID
must identify a screen owned by the authenticated user. Invalid or cross-user
IDs return `422 INVALID_SCREEN_IDS`; an unknown or unowned playlist returns
`404 PLAYLIST_NOT_FOUND`.

### Response model: `AssignPlaylistScreensResponse`

```json
{
  "playlist_id": "00000000-0000-0000-0000-000000000201",
  "assigned_screen_ids": ["00000000-0000-0000-0000-000000000101"],
  "unassigned_screen_ids": [],
  "reassigned_screen_ids": ["00000000-0000-0000-0000-000000000102"],
  "screen_sync": [
    {
      "screen_id": "00000000-0000-0000-0000-000000000101",
      "desired_revision": 5,
      "assignment_result": "ASSIGNED"
    },
    {
      "screen_id": "00000000-0000-0000-0000-000000000102",
      "desired_revision": 8,
      "assignment_result": "REASSIGNED"
    }
  ]
}
```

`assigned_screen_ids` are newly assigned; `unassigned_screen_ids` were removed
from this playlist; `reassigned_screen_ids` moved here from another playlist.
`screen_sync` has one record per changed screen and uses `ASSIGNED`,
`UNASSIGNED`, or `REASSIGNED`. No-op requests are idempotent and return empty
change lists without incrementing sync revisions. An empty set unassigns every
screen currently assigned to the playlist.

Assignment history is retained by setting `unassigned_at`; newly assigned
screens receive new history rows. Every actually changed screen has its desired
sync revision incremented exactly once. The endpoint uses the request-scoped
database transaction, locks the target playlist and then affected screen rows
in sorted UUID order, and preserves the partial unique index limiting each
screen to one active assignment. Any failure rolls back assignment and sync
changes. A concurrent constraint conflict returns `409
SCREEN_ASSIGNMENT_CONFLICT`.

The legacy `PUT /screens/{screen_id}/playlist` and
`DELETE /screens/{screen_id}/playlist` remain supported and use compatible row
locking. Playlist deletion still permanently removes its assignment rows because
the assignment foreign key restricts deleting the playlist; playback event
history is independent and remains preserved.

## `GET /screens` status filter

`filter_by_status=active|inactive|sync_error` uses persisted screen and sync
statuses. The screen status is returned directly from `screens.status`; heartbeat
age does not produce an online/offline value.

## Persistence/schema inventory

This phase adds no database columns, tables, constraints, or migration. It uses
existing `playlists.updated_at`, `playlist_items`,
`screen_playlist_assignments.unassigned_at`, `screens.last_seen_at`, and
`screen_sync_states`. The existing partial unique index on active assignments
continues to enforce one playlist per screen.
