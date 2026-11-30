# TEST PLAN AND RESULTS

## 1. Automated tests: 58 tests, all passing

Run: `python manage.py test`

| File | Tests | What it proves |
|---|---|---|
| `test_identity.py` | 12 | Consent is required; blank/control-char names rejected; only hashes stored; cookie is HttpOnly; recovery code shown once; cookie recognises returning visitor; recovery works on a new device and tolerates case/space; wrong name or code rejected; recovery rotates token (old device signed out); recovery rate-limited (429); same-name visitors stay separate; names are HTML-escaped |
| `test_images.py` | 11 | JPEG/PNG/WebP accepted and re-encoded as JPEG; text renamed `.jpg` rejected; real GIF with `.jpg` name rejected; empty, oversize, too-many-pixels and truncated files rejected; EXIF stripped; EXIF rotation applied; big images downsized; transparent PNG flattened |
| `test_upload.py` | 12 | Upload creates photo + queue item; multi-file; >5 files rejected; per-upload permission box required; invalid-only upload stores nothing (400); mixed batch keeps valid, reports invalid; duplicate ignored; hourly limit; oversize body gets 413 before parsing; moderation holds then approves (idempotent); 6 people x 2 photos each queued and claimed exactly once; claim is compare-and-set |
| `test_playback.py` | 16 | Empty -> nothing; new before replay; no replays for first-timers; no "replay" of same-visit photos; replays once per visit; replay cap keeps most recent; next visit replays again; gallery fallback rotates; deleted photo leaves queue; display needs key; display disabled with empty key; display JSON; TV shows public URL; empty state; image files hidden from strangers/other users but visible to owner + TV; pending photo hidden from TV |
| `test_privacy.py` | 7 | Delete one photo (row + file); cannot delete another person's photo (404); "forget me" removes visitor, photos, files, queue and cookie; delete needs POST; new recovery code invalidates old; purge removes only expired photos/idle visitors; purge command runs |

**Result:** `Ran 58 tests ... OK`

### Do the tests have teeth? (mutation check)

A suite that passes the first time proves little, so I deliberately broke the code five ways and confirmed a test failed each time:

| Sabotage | Test that caught it |
|---|---|
| Keep EXIF in output JPEG | `test_strips_exif` |
| Remove once-per-visit guard on replays | `test_replays_queue_once_per_visit` |
| Make queue claim always "succeed" | `test_claim_is_compare_and_set` |
| Remove the size-limit middleware | `test_oversize_request_rejected_before_parsing` |
| Let anyone fetch any image | `test_image_hidden_from_strangers_visible_to_owner_and_tv` |

## 2. Concurrency test against a real running server

`scripts/concurrent_upload_demo.py`: 10 visitors register and upload 3 photos each **at the same time** (threads), then the TV claims 30 slides.

| Run | Config | Upload statuses | Claimed / unique | Result |
|---|---|---|---|---|
| Before fix | default SQLite transactions | 7x 302, **3x 500** (`database is locked`) | 30 / **21** | **FAIL** |
| After fix | `transaction_mode: IMMEDIATE` | 10x 302 | 30 / 30 | PASS |
| After fix (run 2) | same | 10x 302 | 30 / 30 | PASS |
| After fix (run 3) | same | 10x 302 | 30 / 30 | PASS |

Zero `database is locked` errors and zero HTTP 500s in the server log after the fix.

## 3. Manual test plan (needs a phone and a TV or second browser window)

I could not run these in the build environment (no phone/TV). Run them before the demo and fill in the last column.

| # | Steps | Expected | Result |
|---|---|---|---|
| M1 | Start server with `0.0.0.0:8000`; open `/display/?key=...` on the TV, full-screen | "Be the first photo" screen with your join URL | ☐ |
| M2 | Phone on same Wi-Fi: open join URL, try Continue without ticking consent | Error, no account created | ☐ |
| M3 | Tick consent, enter name, Continue | Recovery code shown once | ☐ |
| M4 | Upload one photo (tick permission box) | Appears on TV within ~3 s, for 8 s, with caption "<name> just added this" | ☐ |
| M5 | Upload a photo with the permission box unticked | Refused with a message | ☐ |
| M6 | Rename a `.txt` file to `.jpg`, upload | Rejected with a clear message; nothing on TV | ☐ |
| M7 | Upload a >8 MB photo (or a screenshot of a video) | Rejected for size | ☐ |
| M8 | Pick 6 photos at once | Rejected (max 5) | ☐ |
| M9 | Two phones upload at the same moment | Both play, one after the other, none lost | ☐ |
| M10 | Same phone, later (temporarily set `VISIT_GAP_MINUTES=1`, wait 2 min): upload again | New photo first, then earlier photos replay | ☐ |
| M11 | Second browser with no cookie: Returning -> name + recovery code | Logs in; wrong code refused | ☐ |
| M12 | `/me/`: delete one photo while it is on screen | TV skips it on next slide; file gone from `media/` | ☐ |
| M13 | `/me/`: Delete everything about me | Name, photos, queue gone; cookie cleared | ☐ |
| M14 | Set `MODERATION_REQUIRED=True`, upload | Not on TV until approved in `/admin/` | ☐ |
| M15 | Upload a phone photo with GPS, download from `/me/` and inspect | No EXIF/GPS in the file | ☐ |
