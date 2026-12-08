#!/usr/bin/env python3
"""Draw every road in London coloured by bike vs public transport commute to Work.

Each road segment takes the travel-time difference (transit minus bike, in
minutes) of the place it is in, interpolated from the grid in results/commute.db:

    green  bike faster by more than 5 min
    blue   about the same (within 5 min either way)
    black  bike 5-10 min slower
    red    bike more than 10 min slower

Roads come from results/london_roads.npz (OpenStreetMap, made by extract_roads.py).
Output: results/roads_bike_vs_transit.svg

With --cycle-time it instead colours roads by the bike time itself (the
existing grid-point -> office cycling times, treated as the same both ways):

    green  0-10 min   blue  10-20 min   black  20-30 min   red  more than 30 min
    grey   no data yet

Output: results/roads_cycle_time.svg
"""
import sys
import math
import os
import sqlite3
from pathlib import Path

import numpy as np
from scipy.interpolate import griddata
from scipy.spatial import cKDTree

ROOT = Path(__file__).parent
DB = Path(os.environ.get("COMMUTE_DB", ROOT / "results" / "commute.db"))
OUT = ROOT / "results" / "roads_bike_vs_transit.svg"
LAT0, LON0 = 51.5426, -0.1236          # Work, Tileyard Road entrance
RADIUS_M = 20_000
MLAT = 111_320.0
MLON = 111_320.0 * math.cos(math.radians(LAT0))

WIDTH = 2400                           # px, for 2 * RADIUS_M
SCALE = WIDTH / (2 * RADIUS_M)         # px per metre
PAD_TOP, PAD_BOTTOM = 150, 40

COLOURS = {  # band -> (colour, label)
    0: ("#1f9d3a", "Bike faster by more than 5 min"),
    1: ("#2f6fdd", "About the same (within 5 min)"),
    2: ("#111111", "Bike 5–10 min slower"),
    3: ("#d7261e", "Bike more than 10 min slower"),
    4: ("#cfcfcf", "No route / outside the grid"),
}
# OSM road class -> stroke width (0 motorway/trunk, 1 primary/secondary, 2 tertiary, 3 minor)
WIDTHS = {0: 2.6, 1: 1.9, 2: 1.3, 3: 0.7}


CYCLE_MODE = "--cycle-time" in sys.argv
VIEW_M = RADIUS_M

# --compare SUBJECT OTHER  (modes: cycle, transit, car). Colours are from SUBJECT's
# point of view: green = SUBJECT faster by >5 min, red = SUBJECT >10 min slower.
NAMES = {"cycle": ("Bike", "bike"), "transit": ("Public transport", "transit"),
         "car": ("Car", "car"), "car-dft": ("Car", "car_dft"), "car-freeflow": ("Car", "car_freeflow")}
# "car" = TomTom historic-traffic time, Monday arriving 09:00 (tomtom_times.py, 1 km lattice);
# "car-dft" = OSRM distance / DfT borough speeds (car_peak.py); "car-freeflow" = OSRM traffic-free.
SUBJECT, OTHER = "cycle", "transit"
if "--compare" in sys.argv:
    i = sys.argv.index("--compare")
    SUBJECT, OTHER = sys.argv[i + 1], sys.argv[i + 2]
S_NAME, O_NAME = NAMES[SUBJECT][0], NAMES[OTHER][0].lower()
OUT = ROOT / "results" / f"roads_{NAMES[SUBJECT][1]}_vs_{NAMES[OTHER][1]}.svg"
COLOURS = {
    0: ("#1f9d3a", f"{S_NAME} faster by more than 5 min"),
    1: ("#2f6fdd", "About the same (within 5 min)"),
    2: ("#111111", f"{S_NAME} 5–10 min slower"),
    3: ("#d7261e", f"{S_NAME} more than 10 min slower"),
    4: ("#cfcfcf", "No route / outside the grid"),
}
CAR_NOTE = {"car": "car: TomTom, typical Monday traffic (1 km grid)",
            "car-dft": "car: OSRM road distance ÷ DfT 2025 morning-peak borough speeds",
            "car-freeflow": "car: OSRM, no traffic"}.get(SUBJECT if SUBJECT.startswith("car") else OTHER, "")
if CYCLE_MODE:
    OUT = ROOT / "results" / "roads_cycle_time.svg"
    COLOURS = {
        0: ("#1f9d3a", "0–10 min by bike"),
        1: ("#2f6fdd", "10–20 min by bike"),
        2: ("#111111", "20–30 min by bike"),
        3: ("#d7261e", "More than 30 min by bike"),
        4: ("#d9d9d9", "No route / outside the grid"),
    }
    TITLE = "How far can you cycle from Work? Every road, by bike time"
    SUBTITLE = ("TfL cycle routing, own bike all the way · grid point ↔ Work, around the music studios of Tileyard Road "
                "(Monday, arriving 09:00)")


def load_cycle():
    conn = sqlite3.connect(str(DB))
    rows = conn.execute("""
        SELECT g.lat, g.lon, c.duration_min FROM grid_points g
        JOIN journey_results c ON c.point_id = g.point_id AND c.mode = 'cycle' AND c.status = 'ok'
    """).fetchall()
    conn.close()
    a = np.array(rows, dtype=float)
    # The office itself is 0 min away.
    a = np.vstack([a, [LAT0, LON0, 0.0]])
    return (a[:, 1] - LON0) * MLON, (a[:, 0] - LAT0) * MLAT, a[:, 2]


def band_cycle(t):
    b = np.full(t.shape, 4, dtype=np.int8)
    for i, hi in enumerate((10, 20, 30, np.inf)):
        b[(b == 4) & (t <= hi)] = i
    b[np.isnan(t)] = 4
    return b


def load_diffs():
    conn = sqlite3.connect(str(DB))
    def src(mode, alias):
        if mode == "car":
            return (f"JOIN tomtom_results {alias} ON {alias}.point_id = g.point_id "
                    f"AND {alias}.status = 'ok'")
        if mode.startswith("car"):
            col = "duration_peak" if mode == "car-dft" else "duration_min"
            return (f"JOIN (SELECT point_id, {col} AS duration_min FROM car_results "
                    f"WHERE status = 'ok') {alias} ON {alias}.point_id = g.point_id")
        return (f"JOIN journey_results {alias} ON {alias}.point_id = g.point_id "
                f"AND {alias}.mode = '{mode}' AND {alias}.status = 'ok'")
    rows = conn.execute(f"""
        SELECT g.lat, g.lon, o.duration_min - s.duration_min
        FROM grid_points g {src(SUBJECT, 's')} {src(OTHER, 'o')}
    """).fetchall()
    conn.close()
    a = np.array(rows, dtype=float)
    return (a[:, 1] - LON0) * MLON, (a[:, 0] - LAT0) * MLAT, a[:, 2]


def band(diff):
    b = np.full(diff.shape, 4, dtype=np.int8)
    b[diff > 5] = 0
    b[np.abs(diff) <= 5] = 1
    b[(diff < -5) & (diff >= -10)] = 2
    b[diff < -10] = 3
    b[np.isnan(diff)] = 4
    return b


def main():
    px, py, d = load_cycle() if CYCLE_MODE else load_diffs()
    n_points = len(d)

    r = np.load(ROOT / "results" / "london_roads.npz")
    lonlat, offs, cls = r["coords"], r["offs"], r["cls"]
    x = (lonlat[:, 0] - LON0) * MLON
    y = (lonlat[:, 1] - LAT0) * MLAT

    # Segment midpoints -> interpolated diff (linear, nearest fallback near the edge).
    first = np.ones(len(x), bool)
    first[offs[:-1]] = False          # a segment ends at every vertex except a way's first one
    seg_end = np.nonzero(first)[0]
    mx = (x[seg_end] + x[seg_end - 1]) / 2
    my = (y[seg_end] + y[seg_end - 1]) / 2
    diff = griddata((px, py), d, (mx, my), method="linear")
    near = np.isnan(diff)
    if near.any():
        diff[near] = griddata((px, py), d, (mx[near], my[near]), method="nearest")
    # Blank out roads far from any measured point (outside the grid or not collected yet).
    dist, _ = cKDTree(np.c_[px, py]).query(np.c_[mx, my])
    gap = 600 if n_points > 15_000 else 1_300
    diff[(dist > gap) | (np.hypot(mx, my) > RADIUS_M)] = np.nan
    if CYCLE_MODE:
        seg_band = band_cycle(diff)
    else:
        seg_band = band(diff)

    way_of_seg = np.searchsorted(offs, seg_end, side="right") - 1
    seg_cls = cls[way_of_seg]

    # View: a square around Work, or for the bike-time map a square just outside the
    # 20-30 min (black) band.
    cx = cy = 0.0
    half = VIEW_M
    if CYCLE_MODE:
        inner = seg_band <= 2
        x0, x1 = mx[inner].min(), mx[inner].max()
        y0, y1 = my[inner].min(), my[inner].max()
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        half = max(x1 - x0, y1 - y0) / 2 * 1.06
    scale = WIDTH / (2 * half)
    sx = np.round((x - cx + half) * scale, 1)
    sy = np.round((half - (y - cy)) * scale + PAD_TOP, 1)
    in_view = (np.abs(mx - cx) <= half * 1.02) & (np.abs(my - cy) <= half * 1.02)

    # Build one path per (band, road class); join consecutive segments of the same way and band.
    paths = {}
    prev_way, prev_key, prev_end = -1, None, -1
    for k, e in enumerate(seg_end):
        if not in_view[k]:
            continue
        key = (int(seg_band[k]), int(seg_cls[k]))
        w = way_of_seg[k]
        buf = paths.setdefault(key, [])
        if w == prev_way and key == prev_key and prev_end == e - 1:
            buf.append(f"L{sx[e]:g} {sy[e]:g}")
        else:
            buf.append(f"M{sx[e-1]:g} {sy[e-1]:g}L{sx[e]:g} {sy[e]:g}")
        prev_way, prev_key, prev_end = w, key, e

    height = int(WIDTH + PAD_TOP + PAD_BOTTOM)
    widths = {c: w * (1.5 if CYCLE_MODE else 1) for c, w in WIDTHS.items()}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
           f'width="{WIDTH}" height="{height}" font-family="Helvetica, Arial, sans-serif">',
           f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
           '<g fill="none" stroke-linecap="round" stroke-linejoin="round">']
    # Draw grey first, then minor roads under major ones.
    for b in (4, 1, 2, 3, 0):
        for c in (3, 2, 1, 0):
            if (b, c) in paths:
                out.append(f'<path stroke="{COLOURS[b][0]}" stroke-width="{widths[c]}" '
                           f'd="{"".join(paths[(b, c)])}"/>')
    out.append("</g>")

    # Office marker
    ox, oy = (half - cx) * scale, (half + cy) * scale + PAD_TOP
    out.append(f'<circle cx="{ox}" cy="{oy}" r="11" fill="#ffffff" stroke="#111" stroke-width="4"/>'
               f'<circle cx="{ox}" cy="{oy}" r="4" fill="#111"/>'
               f'<text x="{ox + 18}" y="{oy - 14}" font-size="26" font-weight="700" fill="#111" '
               f'stroke="#fff" stroke-width="6" paint-order="stroke">Work</text>')

    # Title + legend
    title = TITLE if CYCLE_MODE else f"Commute to Work: {S_NAME.lower()} vs {O_NAME}, road by road"
    sub = (SUBTITLE if CYCLE_MODE else
           "Monday, arriving at Work (around the music studios of Tileyard Road) by 09:00 · TfL Journey Planner"
           + (f" · {CAR_NOTE}" if CAR_NOTE else ""))
    out.append(f'<text x="40" y="62" font-size="44" font-weight="700" fill="#111">{title}</text>')
    out.append(f'<text x="40" y="104" font-size="24" fill="#555">{sub} · {n_points:,} grid points · '
               f'roads © OpenStreetMap contributors</text>')
    lx, ly = 40, height - 40 - 5 * 38
    out.append(f'<rect x="{lx - 16}" y="{ly - 36}" width="520" height="{5 * 38 + 30}" rx="10" '
               f'fill="#ffffff" fill-opacity="0.92" stroke="#ddd"/>')
    for i, b in enumerate((0, 1, 2, 3, 4)):
        yy = ly + i * 38
        out.append(f'<line x1="{lx}" y1="{yy - 8}" x2="{lx + 48}" y2="{yy - 8}" stroke="{COLOURS[b][0]}" '
                   f'stroke-width="8" stroke-linecap="round"/>'
                   f'<text x="{lx + 64}" y="{yy}" font-size="24" fill="#222">{COLOURS[b][1]}</text>')
    out.append("</svg>")

    OUT.write_text("\n".join(out))
    counts = np.bincount(seg_band[in_view], minlength=5)
    print(f"Saved {OUT} ({OUT.stat().st_size / 1e6:.1f} MB); segments per band: "
          + ", ".join(f"{COLOURS[b][1]}={counts[b]}" for b in range(5)))


if __name__ == "__main__":
    main()
