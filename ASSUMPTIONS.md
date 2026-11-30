# ASSUMPTIONS

Every gap in the brief, the option I chose, and why. Numbers are settings in `config/settings.py` / `.env`.

## Scope and setting

| # | Gap in the brief | What I assumed | Why |
|---|---|---|---|
| A1 | Where is this used? | One venue (a shop, event or reception) with **one display** and visitors on their phones on the same Wi-Fi or internet. | The brief says "a smart TV or computer display" (singular). Multiple displays would need per-screen queues; the claim step is already atomic, so this is a later extension, not a rewrite. |
| A2 | What is "visitor"? | A person who opens the web page on their own phone/laptop. No app install. | Lowest friction; works on any phone. |
| A3 | How does the TV show the slideshow? | Open `/display/?key=<DISPLAY_KEY>` once in the TV's browser (full screen). The key is remembered by a session cookie for 30 days. | Smart TVs have a browser; a laptop on HDMI works too. The key stops random people watching or scraping the feed. |
| A4 | "Specific duration" | A single global value, `SLIDE_SECONDS` (default 8). | Simple and predictable. Per-photo duration adds UI nobody asked for. |
| A5 | Does a photo interrupt the current slide? | No. The current slide finishes, then the new photo is next. The only exception: if the TV is showing a filler (gallery) slide, it cuts to the new photo within ~2 s. | "As soon as an upload completes, the photo plays" is met without cutting off someone else's photo mid-view. |
| A6 | What plays when nothing is queued? | The whole gallery loops, least-recently-shown first. If there are no photos, a "scan to join" screen. | A blank TV in a venue looks broken. |

## Returning visitors

| # | Gap | Assumption | Why |
|---|---|---|---|
| B1 | How to recognise a returning visitor | Primary: a random 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie (1 year). Only its HMAC is stored in the database. | Name alone is not an identity (two "Sam"s; anyone could type "Sam" and trigger or hijack Sam's history). A cookie needs no login. |
| B2 | New phone / cleared cookies | Name + one-time **recovery code** (8 chars, shown once at sign-up, stored hashed). Recovering rotates the token, which signs the old device out. | Gives a way back without email or phone number (less personal data). Rotation protects against a lost phone. Rate limited to 10 attempts / 15 min / IP. |
| B3 | Lost both cookie and code | The visitor registers again as a new person. Old photos expire by retention. | No email/phone is collected, so there is nothing to verify identity against. This is a deliberate privacy trade-off. |
| B4 | Same name, different people | Allowed. Identity is the token, not the name. | See B1. |
| B5 | What is a "visit"? | A run of activity with gaps under 120 minutes (`VISIT_GAP_MINUTES`). A new visit starts on the first request after a longer gap. | Needed to decide "previous photos". |
| B6 | Which previous photos play, and when? | When a returning visitor uploads a photo in a new visit, their **5 most recent photos from earlier visits** are queued after the new photo, once per visit. | Visiting without uploading should not take over the screen. A cap stops one person dominating. "Previous" means earlier visits only, so uploading twice in one visit does not replay the first photo as a "previous" one. |

## Privacy and consent

| # | Gap | Assumption | Why |
|---|---|---|---|
| C1 | Consent to public display | Unticked checkbox at sign-up stating that name + photos are shown publicly, the retention period, and the right to delete. We store the time and consent text version (`consent_at`, `consent_version`). | Explicit, informed, provable opt-in. |
| C2 | Photos of other people | A checkbox on **every** upload: "I took these or have permission, and anyone shown is happy to appear." | The uploader can consent for themselves, not for strangers in the frame. Cannot be verified, but it shifts responsibility and is logged by the UI flow. |
| C3 | Withdrawal | `/me/`: delete one photo, or "delete everything about me" (visitor + photos + files). Takes effect immediately: the queue rows cascade-delete, and the display skips an image that 404s. | GDPR-style right to erasure. |
| C4 | Retention | Photos auto-delete after 30 days (`RETENTION_DAYS`) via `manage.py purge_expired` (run daily from cron / scheduler). Idle visitors with no photos are deleted too. | Data minimisation. |
| C5 | Metadata | Every upload is decoded and re-encoded as JPEG. EXIF (GPS, camera, timestamps) is dropped; orientation is applied first. | Phones embed home GPS in photos; it must never be re-served. |
| C6 | Personal data collected | Name (display), cookie token hash, recovery hash, timestamps. **No** email, phone, IP storage, analytics or third-party scripts. | Minimal. (IP is used transiently as a rate-limit key in memory only.) |
| C7 | Moderation | Off by default. `MODERATION_REQUIRED=True` holds photos as *pending* until approved in Django admin. Admins can take down any photo. | A public screen can get abused; a host may want a gate. Default off keeps the demo "instant". |
| C8 | Who can view photo files | Image URLs are access-checked: the TV session or the photo's owner. Others get 404. Pending photos are visible only to the owner. | Files are not in a public static folder. |

## Validation, limits and concurrency

| # | Gap | Assumption | Why |
|---|---|---|---|
| D1 | Allowed types | JPEG, PNG, WebP, judged by decoding the bytes (not extension or Content-Type). GIF, HEIC, SVG, PDF etc. are rejected. | SVG/GIF bring scripting/animation risks. HEIC needs extra libraries; iPhones usually convert to JPEG in the browser picker when `accept` lists JPEG. |
| D2 | Size limits | 8 MB per file, 25 MB per request (checked from `Content-Length` before the body is parsed), 5 files per request, max ~40 megapixels (checked from the header, stops decompression bombs). | Phone photos are 2-6 MB; limits are generous but bounded. |
| D3 | Abuse limits | 20 photos / visitor / hour. Rate limits are counted in per-process memory. | Enough for a fun event; stops scripts. Per-process counters are fine for one server; a multi-server deploy needs Redis. |
| D4 | Output | Re-encoded to JPEG q85, longest side 1920 px. | A TV needs no more; smaller files load fast and unify format. |
| D5 | Duplicate upload | Same visitor + identical processed bytes = ignored (DB unique constraint + early check). | Double-taps and retries on bad Wi-Fi. |
| D6 | Simultaneous uploads | Each upload is independent and saved under a random UUID filename. Database writes use SQLite WAL + `BEGIN IMMEDIATE` with a 20 s wait. The display claims a queue slot with a compare-and-set `UPDATE ... WHERE claimed_at IS NULL`, so no photo plays twice. Queue order is by database id (arrival order). | Verified by `scripts/concurrent_upload_demo.py` (10 people x 3 photos at once). |
| D7 | Database | SQLite. | One venue, low write volume, zero setup. Swapping to PostgreSQL is a settings change. |
| D8 | Photo filenames | Original filenames are never stored or used on disk (only shown back in error messages, escaped). | Avoids path tricks and leaking personal filenames. |

## Out of scope (stated, not forgotten)

- Video uploads, captions, likes.
- Multiple displays or multiple venues/events.
- Face detection or automated content moderation (a human host reviews via admin if moderation is on).
- Email/SMS recovery.
- Real HTTPS termination (do it at the reverse proxy; `DJANGO_SECURE_COOKIES` follows `DEBUG`).
