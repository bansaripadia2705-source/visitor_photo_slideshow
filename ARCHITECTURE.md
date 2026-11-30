# ARCHITECTURE

## Stack and why

| Choice | Why this, not that |
|---|---|
| **Django 5.2 (Python)** | I already work in Django. Batteries I need are built in: CSRF protection, sessions, forms/validation, ORM + migrations, an admin I reuse for moderation. A Node/Express version would mean hand-building each of those. |
| **SQLite (WAL mode)** | One venue, small writes, no server to run. WAL lets the TV read while phones write. Honest limit: one writer at a time, handled with `BEGIN IMMEDIATE` (see below). PostgreSQL is a config change if it ever grows. |
| **Pillow** | Decodes the bytes to prove it's a real image, fixes rotation, strips EXIF and re-encodes. This is the core of the file-validation story. |
| **Server-rendered templates + ~60 lines of vanilla JS (display only)** | The visitor side is two forms; no framework needed. The TV page is one small script. Fewer moving parts = easier to explain and to secure. |
| **Polling instead of WebSockets/SSE** | TV calls `/api/display/next/` when a slide ends and `/api/display/status/` every 2 s while a filler slide shows. 0.5 requests/s is trivial, works behind any proxy, and no extra infrastructure (channels/Redis). Trade-off: up to ~2 s latency for "instant" cut-in. |
| **WhiteNoise** | Serves CSS/JS in production with no nginx. Photos are *not* served by it; they go through an access-checked view. |

## Components

```mermaid
flowchart LR
    subgraph Phone["Visitor's phone (browser)"]
        F1[Join form + consent]
        F2[Upload form]
        F3[My photos / delete]
    end
    subgraph Server["Django app"]
        MW[RequestSizeLimitMiddleware<br/>413 if body too big]
        V[views.py]
        ID[identity.py<br/>cookie token, recovery code]
        IM[images.py<br/>validate, re-encode, strip EXIF]
        PB[playback.py<br/>queue, replays, atomic claim]
        RT[retention.py<br/>delete, purge]
    end
    DB[(SQLite WAL<br/>Visitor / Photo / QueueItem)]
    FS[(media/photos/<uuid>.jpg)]
    subgraph TV["TV or computer (browser)"]
        D[display.js<br/>crossfade slideshow]
    end
    F1 & F2 & F3 --> MW --> V
    V --> ID --> DB
    V --> IM --> PB
    PB --> DB
    IM -. bytes .-> FS
    V --> RT --> DB
    RT --> FS
    D -- "GET /api/display/next/ (display session)" --> V
    D -- "GET /photos/<id>/image/" --> V
    V --> FS
```

## Upload-to-screen sequence

```mermaid
sequenceDiagram
    participant P as Phone
    participant S as Django
    participant DB as SQLite
    participant T as TV (display.js)
    P->>S: POST /upload/ (cookie + photos + confirm)
    S->>S: middleware: Content-Length <= 25 MB?
    S->>DB: identify visitor by HMAC(token); touch visit
    loop each file
        S->>S: Pillow: real format, <= 40 MP, decode, strip EXIF, JPEG
        S->>DB: BEGIN IMMEDIATE; insert Photo; insert QueueItem(new)
        S->>DB: UPDATE visitor ... (once per visit) -> insert QueueItem(replay) x <=5
    end
    S-->>P: 302 (success message)
    T->>S: GET /api/display/next/
    S->>DB: SELECT oldest unclaimed ORDER BY priority, id
    S->>DB: UPDATE ... SET claimed_at WHERE claimed_at IS NULL (compare-and-set)
    S-->>T: {url, caption, duration}
    T->>S: GET /photos/<id>/image/ (display session)
    T->>T: crossfade, wait duration, ask for next
```

## Data model

```mermaid
erDiagram
    VISITOR ||--o{ PHOTO : uploads
    PHOTO ||--o{ QUEUEITEM : "is scheduled as"
    VISITOR {
        uuid id PK
        string name "shown on screen"
        string token_hash UK "HMAC of cookie token"
        string recovery_hash UK "HMAC of recovery code"
        datetime consent_at
        string consent_version
        datetime last_seen_at
        datetime visit_started_at
        datetime replayed_visit_at "replays queued for this visit"
    }
    PHOTO {
        uuid id PK
        uuid visitor_id FK
        file image "photos/YYYY/MM/uuid.jpg"
        string sha256 "UNIQUE with visitor"
        int size_bytes
        int width
        int height
        string status "pending or approved"
        datetime created_at
        datetime last_shown_at
        int play_count
    }
    QUEUEITEM {
        int id PK "arrival order"
        uuid photo_id FK
        string kind "new or replay"
        int priority "0 new, 1 replay"
        datetime claimed_at "NULL until played"
    }
```

## Key design decisions

1. **Identity = secret token, not name.** Cookie holds a random token; the DB holds only `HMAC-SHA256(SECRET_KEY, token)`. A database leak does not let anyone log in. Recovery code is handled the same way and rotating it/the token is a single UPDATE.
2. **Queue as a table, claimed with compare-and-set.** `UPDATE queueitem SET claimed_at=now WHERE id=? AND claimed_at IS NULL` succeeds for exactly one caller. That makes "each photo plays once" true even with two displays or double requests, with no locks held in Python.
3. **Replay once per visit via a conditional UPDATE.** `UPDATE visitor SET replayed_visit_at = visit_started_at WHERE replayed_visit_at IS NULL OR replayed_visit_at < visit_started_at`. If two uploads race, only one wins and queues the replays.
4. **New before replay, replay before filler.** `ORDER BY priority, id`. Fresh uploads feel instant, replays fill the gaps, and the gallery loop only runs when both are empty.
5. **Validate by decoding, then re-encode.** Never trust extension/Content-Type. Header check (format, pixel count) happens *before* full decode so a decompression bomb is rejected cheaply. Re-encoding drops EXIF and any trailing/polyglot bytes.
6. **Size limit in middleware.** Django's CSRF middleware reads `request.POST`, which would parse and spool the whole multipart body before any view code runs, so the limit has to sit in front of it. A reverse proxy limit (`client_max_body_size 25m`) should back this up in production, because `Content-Length` can be absent with chunked uploads.
7. **SQLite `BEGIN IMMEDIATE`.** Found by the live concurrency test: with default deferred transactions, parallel uploads failed instantly with `database is locked`. Immediate mode waits for the write lock (up to 20 s) instead.
8. **Files are not static.** Served by a view that allows only the TV session or the owner; unauthorised requests get 404 (not 403) so IDs aren't confirmable.
9. **Deleting a row deletes its file** (`post_delete` signal), so user delete, admin take-down, retention purge and cascade all behave the same.

## Known limitations

- Rate-limit counters are per-process memory (fine for one server, not for several).
- A crash between writing the file and committing the row can leave an orphan file; it is invisible and harmless but not auto-cleaned.
- Polling means "instant" is up to ~2 s when a filler slide is showing.
- Recovery code is the only cross-device path; losing both cookie and code means starting over (by design, see ASSUMPTIONS B3).
