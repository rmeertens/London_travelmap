# Commute to Work: cycling, public transport and car

A redo of `clawbot-musings/fastest_commute`, pointed at Work
(around the music studios of Tileyard Road, London N7) instead of from home.

Open `index.html` for the write-up, headline numbers, the main map, and the parkrun and climbing tables.

## What changed from fastest_commute

| | fastest_commute | travelmap |
|---|---|---|
| Reference point | Hilldrop Crescent (home) | Work, around the music studios of Tileyard Road |
| Direction | home → grid point | grid point → office |
| Time | Monday departing 09:00 | Monday 7 Dec 2026, arriving by 09:00 |
| Grid | 200 m spacing | 250 m spacing, 20 km radius (~20k points) |
| Climbing gyms | from home | from the office, leaving 18:00 |
| Parkruns (≤20 km) | from home | from the office, Saturday arriving 09:00 |
| Raw JSON | full response | best journey only, zlib-compressed, no route geometry |
| API key | in the source | `TFL_API_KEY` env var (key kept in `.tfl_key`, gitignored) |

## Re-running

```bash
pip install -r requirements.txt
export TFL_API_KEY=$(cat .tfl_key)
python3 commute_analysis.py run-parkruns
python3 commute_analysis.py run-climbing
python3 commute_analysis.py run            # resumable; failed queries are retried on the next run
python3 commute_analysis.py visualize      # maps + results/summary.json
python3 build_site.py                      # index.html
```

`TFL_RPM` sets the request rate (default 400/min). Requests are spaced evenly, because the
Cloudflare layer in front of TfL blocks bursts (error 1015) even below the keyed 500/min limit.
SQLite cannot use WAL on some mounted folders; set `COMMUTE_DB=/some/local/path.db` there.

To go back to a 200 m grid, change `GRID_SPACING_M` in `commute_analysis.py`
(about 63k queries, around 2.5 hours).

## Road map

```bash
python3 extract_roads.py   # needs greater-london-latest.osm.pbf from Geofabrik + `pip install osmium`
python3 road_svg.py              # results/roads_bike_vs_transit.svg
python3 road_svg.py --cycle-time # results/roads_cycle_time.svg: green ≤10, blue ≤20, black ≤30, red >30 min by bike
```

Each road segment gets the (transit − bike) difference interpolated from the grid:
green bike >5 min faster, blue within 5 min, black bike 5–10 min slower, red bike >10 min slower.

## Car

Main car maps: `tomtom_times.py` (TomTom Routing API, historic traffic, Monday arriving 09:00, 1 km lattice;
key in `.tomtom_key`, gitignored; ~1,250 requests, inside the free 2,500/day). `road_svg.py --compare cycle car`
uses these; `car-dft` and `car-freeflow` give the alternatives below.


TfL has no car mode, so `car_times.py` gets road distances and traffic-free times from the public
OSRM server (OpenStreetMap, car profile) for every grid point into table `car_results`.
`car_peak.py` turns them into rush-hour times: OSRM road distance ÷ the average of the morning-peak speeds of the
boroughs on the straight line to Work (DfT CGN0503d 2025 borough speeds on local 'A' roads, scaled by 22.7/24.0 for the
7–10am weekday peak). Borough polygons: `extract_boroughs.py` → `results/borough_raster.npz`.
Use `car-freeflow` instead of `car` in `road_svg.py` for the unadjusted OSRM times.

```bash
python3 car_times.py
python3 car_peak.py
python3 road_svg.py --compare cycle car     # results/roads_bike_vs_car.svg
python3 road_svg.py --compare car transit   # results/roads_car_vs_transit.svg
```

## Data

- `results/commute.db`: every travel time and route summary (TfL grid, parkruns, climbing gyms, OSRM, DfT and TomTom
  car times), without the raw journey JSON. With the JSON included the database is ~210 MB, over GitHub's 100 MB
  file limit.
- `data/raw_journeys_partNN.jsonl.gz`: the raw TfL journey for every grid query (40,154 lines), split into parts of
  at most 45 MB. `data/raw_places.jsonl.gz` has the parkrun and climbing-gym queries. See `data/README.md`.
- `python3 export_raw.py` writes the parts from a full database; `python3 export_raw.py --restore` puts the raw JSON
  back into `results/commute.db`.

The 250 m grid is complete: all 20,077 points were queried, and 19,398 have both a bike and a transit time.
TfL's Cloudflare layer throttles bursts and sustained high rates per IP (error 1015, about 2-minute penalties), so
`commute_analysis.py` spaces requests evenly and backs off automatically; `TFL_RPM` sets the ceiling.
