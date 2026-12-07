#!/usr/bin/env python3
"""Rush-hour driving times to Work from TomTom's Routing API (historic traffic).

One calculateRoute request per grid point, car, fastest route, arriving at
Work by 09:00 on Monday 7 December 2026. For a future time TomTom predicts the
journey from its historic traffic patterns (IQ Routes / TomTom Traffic).

By default only the 1 km lattice (~1,250 points) is queried, which fits in
the free 2,500 requests/day. --tier 1 adds the 500 m lattice (~3,800 more).
Key: .tomtom_key (gitignored). Results: table tomtom_results in commute.db.
"""
import math
import os
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).parent
DB = Path(os.environ.get("COMMUTE_DB", ROOT / "results" / "commute.db"))
KEY = (ROOT / ".tomtom_key").read_text().strip()
WORK = (51.5426, -0.1236)
ARRIVE = "2026-12-07T09:00:00"
SPACING_M = 250
QPS = 4.5
URL = "https://api.tomtom.com/routing/1/calculateRoute/{:.6f},{:.6f}:{:.6f},{:.6f}/json"

_lock = threading.Lock()
_next = [0.0]


def throttle():
    with _lock:
        now = time.monotonic()
        slot = max(now, _next[0])
        _next[0] = slot + 1 / QPS
    time.sleep(max(0.0, slot - time.monotonic()))


def tier(lat, lon):
    ls = SPACING_M / 111_320
    lo = SPACING_M / (111_320 * math.cos(math.radians(WORK[0])))
    i, j = round((lat - WORK[0]) / ls), round((lon - WORK[1]) / lo)
    return 0 if i % 4 == 0 and j % 4 == 0 else 1 if i % 2 == 0 and j % 2 == 0 else 2


def query(lat, lon, s):
    params = dict(key=KEY, travelMode="car", traffic="true", routeType="fastest",
                  arriveAt=ARRIVE, computeTravelTimeFor="all", routeRepresentation="summaryOnly")
    for attempt in range(4):
        throttle()
        try:
            r = s.get(URL.format(lat, lon, *WORK), params=params, timeout=30)
        except requests.RequestException as e:
            err = str(e)
            time.sleep(3)
            continue
        if r.status_code == 200:
            sm = r.json()["routes"][0]["summary"]
            return dict(status="ok", min=sm["travelTimeInSeconds"] / 60,
                        free=sm.get("noTrafficTravelTimeInSeconds", 0) / 60,
                        km=sm["lengthInMeters"] / 1000)
        if r.status_code in (400, 404):
            return dict(status=f"http_{r.status_code}")
        if r.status_code == 403:
            sys.exit(f"TomTom refused the key or quota is used up: {r.text[:200]}")
        err = f"http_{r.status_code}"
        time.sleep(5 * (attempt + 1))
    return dict(status=err)


def main():
    max_tier = int(sys.argv[sys.argv.index("--tier") + 1]) if "--tier" in sys.argv else 0
    conn = sqlite3.connect(str(DB))
    conn.execute("""CREATE TABLE IF NOT EXISTS tomtom_results (
        point_id INTEGER PRIMARY KEY, duration_min REAL, no_traffic_min REAL,
        distance_km REAL, status TEXT NOT NULL, queried_at TEXT NOT NULL)""")
    done = {r[0] for r in conn.execute(
        "SELECT point_id FROM tomtom_results WHERE status IN ('ok','http_400','http_404')")}
    pts = [p for p in conn.execute("SELECT point_id, lat, lon FROM grid_points")
           if p[0] not in done and tier(p[1], p[2]) <= max_tier]
    print(f"{len(done)} done, {len(pts)} to query", flush=True)
    s = requests.Session()
    n = 0
    with ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(query, lat, lon, s): pid for pid, lat, lon in pts}
        for f in as_completed(futs):
            r = f.result()
            conn.execute("INSERT OR REPLACE INTO tomtom_results VALUES (?,?,?,?,?,?)",
                         (futs[f], r.get("min"), r.get("free"), r.get("km"), r["status"],
                          datetime.now().isoformat()))
            n += 1
            if n % 100 == 0:
                conn.commit()
                print(f"{n}/{len(pts)}", flush=True)
    conn.commit()
    print("done", flush=True)


if __name__ == "__main__":
    main()
