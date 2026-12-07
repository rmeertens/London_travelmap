#!/usr/bin/env python3
"""Driving times from every grid point to work, via OSRM (OpenStreetMap routing).

TfL's Journey Planner has no car mode, so this uses the public OSRM demo
server's table service (router.project-osrm.org). OSRM times are FREE-FLOW:
no traffic, no parking, no congestion charge queues. Stored in table
car_results in results/commute.db (resumable). Batches of 99 origins, 1 req/s
to respect the demo server's usage policy.
"""
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).parent
DB = Path(os.environ.get("COMMUTE_DB", ROOT / "results" / "commute.db"))
WORK_LAT, WORK_LON = 51.5426, -0.1236
OSRM = "https://router.project-osrm.org/table/v1/driving/"
BATCH = 99


def main():
    conn = sqlite3.connect(str(DB))
    conn.execute("""CREATE TABLE IF NOT EXISTS car_results (
        point_id INTEGER PRIMARY KEY, duration_min REAL, distance_km REAL,
        status TEXT NOT NULL, queried_at TEXT NOT NULL)""")
    done = {r[0] for r in conn.execute("SELECT point_id FROM car_results WHERE status='ok'")}
    pts = [p for p in conn.execute("SELECT point_id, lat, lon FROM grid_points ORDER BY point_id")
           if p[0] not in done]
    print(f"{len(done)} done, {len(pts)} to query", flush=True)
    s = requests.Session()
    s.headers["User-Agent"] = "travelmap-commute-study/1.0"
    for i in range(0, len(pts), BATCH):
        batch = pts[i:i + BATCH]
        coords = ";".join(f"{lon:.6f},{lat:.6f}" for _, lat, lon in batch) + f";{WORK_LON},{WORK_LAT}"
        url = (OSRM + coords + f"?sources={';'.join(map(str, range(len(batch))))}"
               f"&destinations={len(batch)}&annotations=duration,distance")
        for attempt in range(5):
            try:
                r = s.get(url, timeout=60)
                if r.status_code == 200 and r.json().get("code") == "Ok":
                    break
            except requests.RequestException:
                pass
            time.sleep(5 * (attempt + 1))
        else:
            print(f"batch {i} failed", flush=True)
            continue
        d = r.json()
        now = datetime.now().isoformat()
        rows = []
        for (pid, _, _), dur, dist in zip(batch, d["durations"], d["distances"]):
            dur, dist = dur[0], dist[0]
            rows.append((pid, None if dur is None else round(dur / 60, 1),
                         None if dist is None else round(dist / 1000, 2),
                         "ok" if dur is not None else "no_route", now))
        conn.executemany("INSERT OR REPLACE INTO car_results VALUES (?,?,?,?,?)", rows)
        conn.commit()
        if (i // BATCH) % 20 == 0:
            print(f"{i + len(batch)}/{len(pts)}", flush=True)
        time.sleep(1)
    print("done", flush=True)


if __name__ == "__main__":
    main()
