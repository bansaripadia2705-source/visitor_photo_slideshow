# AI_LOG

Tool used: Claude (Anthropic) in a single build session. Each entry: what I asked, what the AI did, what went wrong (if anything), how it was noticed, how it was fixed.

---

## 1. The brief → a design before code
**Prompt:** I pasted the full assignment and added "do this properly".
**What the AI did:** Turned the three required design questions into concrete decisions before writing code: identity = hashed cookie token + recovery code (not name); consent = unticked checkbox at sign-up plus a permission tick on each upload; validation = decode with Pillow, re-encode, strip EXIF; concurrency = a queue table claimed with compare-and-set. It split the backend into small modules (`images`, `identity`, `playback`, `retention`) so each could be committed and tested on its own.
**Outcome:** Decisions are recorded in ASSUMPTIONS.md with reasons; the module split is the commit history.

## 2. ❌ AI was wrong: CSS and JS written to the wrong folder
**What happened:** When creating the static files, the AI ran `cd ../static/slideshow` from inside `templates/slideshow`. The path doesn't exist (`static/` is under `slideshow/`, not under `templates/`), the `cd` failed, and the three files were silently written into the templates folder. It then committed, and the commit said "templates, styles and display client".
**How it was noticed:** The command's stderr showed `cd: can't cd to ../static/slideshow` even though the overall command reported success. Listing the folders confirmed `style.css`, `display.css` and `display.js` were in `templates/`.
**Fix:** `git mv` into `slideshow/static/slideshow/`, with a separate commit that says what the mistake was ("fix: move css/js into static/"). Lesson: a command that "succeeds" can hide a failed `cd`; chain with `&&` or check stderr.

## 3. First green test run is not proof
**What happened:** All 57 tests passed on the first run. That is suspicious for a first draft.
**Prompt/approach:** Instead of trusting it, I had the AI sabotage the code in five places (keep EXIF, drop the once-per-visit replay guard, make the queue claim always succeed, remove the size middleware, let anyone fetch any image) and re-run the suite after each.
**Result:** Every sabotage was caught by a specific test (table in docs/TEST_PLAN.md). This is evidence the tests check behaviour, not just that code runs.

## 4. ❌ AI was wrong: "works" under tests, breaks under real parallel uploads
**What happened:** The AI's design said uploads were safe to run simultaneously (SQLite + WAL + a 20 s timeout), and all 58 tests agreed. But Django's `TestCase` runs each test single-threaded inside one transaction, so none of them exercised real concurrency.
**How it was noticed:** I asked for a real test: `scripts/concurrent_upload_demo.py` fires 10 visitors x 3 photos at a running server at once. Result: **3 of 10 uploads returned HTTP 500**, the server log said `sqlite3.OperationalError: database is locked`, and the TV claimed only 21 unique slides out of 30.
**Diagnosis:** Django's default SQLite transactions are *deferred*: the upload reads first (duplicate check), then tries to upgrade to a write lock. If another upload committed in between, SQLite fails the upgrade immediately and the 20 s timeout is never used.
**Fix:** `"transaction_mode": "IMMEDIATE"` in the database `OPTIONS` (needs Django >= 5.1, so `requirements.txt` was bumped). Re-ran the demo three times: 10/10 uploads succeed, 30/30 unique claims, zero lock errors. Documented as a design decision in ARCHITECTURE.md.

## 5. ❌ AI was wrong: the TV would tell people to visit "localhost"
**What happened:** The display page built the "Add yours: <url>" text from `request.build_absolute_uri()`. When the TV browser is on the server itself (a laptop on HDMI, the normal setup), that URL is `http://localhost:8000/`, which phones cannot reach.
**How it was noticed:** By walking through the real venue setup against the display template, not from a failing test (the existing tests used the test client's host).
**Fix:** A `PUBLIC_BASE_URL` setting that overrides the shown address, a test (`test_tv_shows_public_url_not_localhost`), a line in `.env.example` and in the README setup steps.

## 6. Self-review of the AI's own first draft
Reading the diff before the docs, I found and fixed several leftovers:
- `admin.py` had a nonsense expression (`... if False else obj.id`) left from an abandoned thumbnail idea. Replaced with a short id.
- `views.py` used `timezone.timedelta`, which only works because Django happens to import it. Switched to `datetime.timedelta`.
- `_is_owner` was defined after use and image access was checked twice; reordered into one clear rule (TV session or owner, else 404).
- A test had a dead line (`... if False else (None, None)`). Removed.
- While running the demo, `pkill -f runserver` killed the AI's own shell (the command line contains the word "runserver"). Switched to saving the server's PID and `kill $PID`.

---

### Limits of this log
It covers one build session and one initial prompt. It does not claim any manual testing on a phone or TV: that checklist (docs/TEST_PLAN.md, M1-M15) is for me to run before the demo.
