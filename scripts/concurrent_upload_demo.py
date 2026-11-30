"""Fires N visitors x M photos at a running server at the same time and checks
that every photo is stored once, queued once and claimed once.

    python manage.py runserver &
    DISPLAY_KEY=... python scripts/concurrent_upload_demo.py http://127.0.0.1:8000
"""
import os
import re
import sys
import threading
from io import BytesIO

import requests
from PIL import Image

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
VISITORS, PHOTOS_EACH = 10, 3
KEY = os.environ.get("DISPLAY_KEY", "")
results, lock = [], threading.Lock()


def jpeg(seed):
    buf = BytesIO()
    Image.new("RGB", (200 + seed, 150), ((seed * 37) % 255, (seed * 91) % 255, 80)).save(buf, "JPEG")
    return buf.getvalue()


def csrf(s, url):
    r = s.get(url)
    return s.cookies.get("csrftoken") or re.search(r'csrfmiddlewaretoken" value="([^"]+)', r.text).group(1)


def visitor(n):
    s = requests.Session()
    tok = csrf(s, f"{BASE}/join/")
    r = s.post(f"{BASE}/join/", data={"name": f"Load{n}", "consent": "on", "csrfmiddlewaretoken": tok}, allow_redirects=False)
    assert r.status_code == 302, r.status_code
    tok = csrf(s, f"{BASE}/upload/")
    files = [("photos", (f"p{n}_{k}.jpg", jpeg(n * 10 + k), "image/jpeg")) for k in range(PHOTOS_EACH)]
    r = s.post(f"{BASE}/upload/", data={"confirm": "on", "csrfmiddlewaretoken": tok}, files=files, allow_redirects=False)
    with lock:
        results.append(r.status_code)


threads = [threading.Thread(target=visitor, args=(n,)) for n in range(VISITORS)]
[t.start() for t in threads]
[t.join() for t in threads]
print("upload statuses:", sorted(results))

tv = requests.Session()
tv.get(f"{BASE}/display/?key={KEY}")
seen = []
for _ in range(VISITORS * PHOTOS_EACH):
    d = tv.get(f"{BASE}/api/display/next/").json()
    seen.append((d["kind"], d["url"]))
unique = {u for _, u in seen}
print("claimed:", len(seen), "unique:", len(unique), "kinds:", {k for k, _ in seen})
ok = all(c == 302 for c in results) and len(unique) == VISITORS * PHOTOS_EACH
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
