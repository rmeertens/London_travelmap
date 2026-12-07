#!/usr/bin/env python3
"""Rush-hour car times to Work from measured London borough speeds.

OSRM (car_times.py) gives the real road distance but traffic-free times, which
are far too quick for London at 9am. Instead:

  car time = OSRM road distance / average morning-peak speed along the way

Speeds: DfT table CGN0503d, average speed on local 'A' roads by local
authority, 2025 (GPS-measured, flow-weighted, cars and vans), scaled from
all-day to the weekday morning peak (7-10am) with DfT's 2025 national ratio
from CGN0503a: 22.7 mph morning peak / 24.0 mph all day = 0.946.

"Along the way" = 60 samples on the straight line from the grid point to
Work; each sample takes the speed of the borough it lies in (outside Greater
London: the Outer London average). The samples are combined as a harmonic
mean, i.e. average time per km. No parking time is added.

Writes car_results.duration_peak (minutes) in results/commute.db.
"""
import csv
import math
import os
import sqlite3
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
DB = Path(os.environ.get("COMMUTE_DB", ROOT / "results" / "commute.db"))
WORK_LAT, WORK_LON = 51.5426, -0.1236
MLAT = 111_320.0
MLON = 111_320.0 * math.cos(math.radians(WORK_LAT))
AM_PEAK_RATIO = 22.7 / 24.0          # CGN0503a, England 2025
OUTER_LONDON_MPH = 17.5              # CGN0503d, Outer London 2025 (used outside the boroughs)
MPH_TO_KMH = 1.609344
N_SAMPLES = 60


def main():
    speeds = {r["code"]: float(r["mph2025"]) for r in csv.DictReader(
        open(ROOT / "results" / "london_borough_speeds_2025.csv"))}
    r = np.load(ROOT / "results" / "borough_raster.npz")
    idx, codes, R, STEP = r["idx"], [str(c) for c in r["codes"]], int(r["R"]), int(r["STEP"])
    kmh_by_idx = np.array([speeds[c] for c in codes] + [OUTER_LONDON_MPH]) * AM_PEAK_RATIO * MPH_TO_KMH

    conn = sqlite3.connect(str(DB))
    cols = [c[1] for c in conn.execute("PRAGMA table_info(car_results)")]
    if "duration_peak" not in cols:
        conn.execute("ALTER TABLE car_results ADD COLUMN duration_peak REAL")
    rows = conn.execute("""SELECT c.point_id, g.lat, g.lon, c.distance_km, c.duration_min
                           FROM car_results c JOIN grid_points g USING (point_id)
                           WHERE c.status = 'ok'""").fetchall()
    a = np.array(rows, dtype=float)
    pid, lat, lon, dist_km, free_min = a.T
    x = (lon - WORK_LON) * MLON
    y = (lat - WORK_LAT) * MLAT
    t = np.linspace(0, 1, N_SAMPLES)[None, :]
    sx, sy = x[:, None] * (1 - t), y[:, None] * (1 - t)
    i = np.clip(np.round((sy + R) / STEP).astype(int), 0, idx.shape[0] - 1)
    j = np.clip(np.round((sx + R) / STEP).astype(int), 0, idx.shape[1] - 1)
    b = idx[i, j]
    v = kmh_by_idx[np.where(b < 0, len(codes), b)]
    v_eff = N_SAMPLES / (1.0 / v).sum(axis=1)          # harmonic mean
    peak = dist_km / v_eff * 60
    conn.executemany("UPDATE car_results SET duration_peak = ? WHERE point_id = ?",
                     [(round(float(p), 1), int(q)) for p, q in zip(peak, pid)])
    conn.commit()
    ratio = peak / np.maximum(free_min, 0.5)
    print(f"{len(peak)} points; effective speed {np.median(v_eff):.1f} km/h median "
          f"({v_eff.min():.1f}–{v_eff.max():.1f}); rush-hour / OSRM free-flow time: median "
          f"{np.median(ratio):.2f}x")
    for d in (2, 5, 10, 15, 20):
        m = np.abs(np.hypot(x, y) / 1000 - d) < 0.3
        print(f"  ~{d} km from Work: car {np.median(peak[m]):.0f} min (free-flow {np.median(free_min[m]):.0f})")


if __name__ == "__main__":
    main()
