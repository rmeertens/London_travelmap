#!/usr/bin/env python3
"""Export the raw TfL journey JSON from results/commute.db into data/.

The full database (raw JSON included) is too big for GitHub's 100 MB file limit,
so the raw journeys go into gzipped JSON Lines files of at most ~45 MB each:

  data/raw_journeys_partNN.jsonl.gz   one line per grid point and mode
  data/raw_places.jsonl.gz            parkruns and climbing gyms

Each line: {"point_id", "mode", "lat", "lon", "duration_min", "status", "journey"}
(places use "kind" and "name" instead of point_id/lat/lon). "journey" is TfL's best
journey for that query, as returned by the Journey Planner but without the per-leg
route geometry ("path"). It is null for queries that found no route.

Read them with:  python3 export_raw.py --restore   (puts the JSON back into commute.db)
or e.g.:         for line in gzip.open(f, "rt"): row = json.loads(line)
"""
import glob
import gzip
import json
import os
import sqlite3
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).parent
DB = Path(os.environ.get("COMMUTE_DB", ROOT / "results" / "commute.db"))
OUT = ROOT / "data"
MAX_BYTES = 45_000_000


def blob_to_json(b):
    if b is None:
        return None
    if isinstance(b, bytes) and b[:1] == b"x":
        return json.loads(zlib.decompress(b))
    return json.loads(b)


class PartWriter:
    def __init__(self, stem):
        self.stem, self.n, self.raw, self.gz = stem, 0, None, None

    def _open(self):
        self.n += 1
        self.raw = open(OUT / f"{self.stem}_part{self.n:02d}.jsonl.gz", "wb")
        self.gz = gzip.GzipFile(fileobj=self.raw, mode="wb", compresslevel=9, mtime=0)

    def write(self, row):
        if self.gz is None or self.raw.tell() > MAX_BYTES:
            self.close()
            self._open()
        self.gz.write((json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n").encode())

    def close(self):
        if self.gz:
            self.gz.close()
            self.raw.close()
            self.gz = None


def export():
    OUT.mkdir(exist_ok=True)
    for f in glob.glob(str(OUT / "raw_*.jsonl.gz")):
        os.remove(f)
    conn = sqlite3.connect(str(DB))
    w = PartWriter("raw_journeys")
    n = 0
    for pid, mode, lat, lon, dur, status, raw in conn.execute("""
            SELECT r.point_id, r.mode, g.lat, g.lon, r.duration_min, r.status, r.raw_json
            FROM journey_results r JOIN grid_points g USING (point_id)
            ORDER BY r.point_id, r.mode"""):
        w.write({"point_id": pid, "mode": mode, "lat": lat, "lon": lon, "duration_min": dur,
                 "status": status, "journey": blob_to_json(raw)})
        n += 1
    w.close()
    with gzip.open(OUT / "raw_places.jsonl.gz", "wt", compresslevel=9) as f:
        for kind, table, key in (("parkrun", "parkrun_results", "name"), ("climbing", "climbing_results", "name")):
            for name, mode, dur, status, raw in conn.execute(
                    f"SELECT {key}, mode, duration_min, status, raw_json FROM {table} ORDER BY {key}, mode"):
                f.write(json.dumps({"kind": kind, "name": name, "mode": mode, "duration_min": dur,
                                    "status": status, "journey": blob_to_json(raw)},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
    for p in sorted(OUT.glob("raw_*.jsonl.gz")):
        print(f"{p.name}: {p.stat().st_size / 1e6:.1f} MB")
    print(f"{n} journey rows exported")


def restore():
    """Put the raw JSON back into commute.db (zlib-compressed, as the collector stores it)."""
    conn = sqlite3.connect(str(DB))
    n = 0
    for p in sorted(OUT.glob("raw_journeys_part*.jsonl.gz")):
        for line in gzip.open(p, "rt"):
            r = json.loads(line)
            if r["journey"] is not None:
                conn.execute("UPDATE journey_results SET raw_json = ? WHERE point_id = ? AND mode = ?",
                             (zlib.compress(json.dumps(r["journey"]).encode(), 6), r["point_id"], r["mode"]))
                n += 1
    for line in gzip.open(OUT / "raw_places.jsonl.gz", "rt"):
        r = json.loads(line)
        table = "parkrun_results" if r["kind"] == "parkrun" else "climbing_results"
        if r["journey"] is not None:
            conn.execute(f"UPDATE {table} SET raw_json = ? WHERE name = ? AND mode = ?",
                         (zlib.compress(json.dumps(r["journey"]).encode(), 6), r["name"], r["mode"]))
    conn.commit()
    print(f"restored raw JSON for {n} journeys into {DB}")


if __name__ == "__main__":
    restore() if "--restore" in sys.argv else export()
