#!/usr/bin/env python3
"""Build index.html (the travelmap landing page) from results/summary.json.

The summary is embedded into the page so it also works when opened from disk.
Run after `python commute_analysis.py visualize`.
"""
import html
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
S = json.loads((ROOT / "results" / "summary.json").read_text())


def fmt(v):
    return "—" if v is None else f"{v} min"


def legs(s):
    s = (s or "").replace("walking -> ", "").replace(" -> walking", "")
    return html.escape(s.replace(" -> ", " → "))


def place_rows(rows, icon):
    out = []
    for r in rows:
        c, t = r.get("cycle"), r.get("transit")
        win = ""
        if c is not None and t is not None:
            win = "bike" if c < t else "transit" if t < c else "tie"
        out.append(
            f"<tr><td>{icon} {html.escape(r['name'])}</td>"
            f"<td class=num>{r['km']:.1f} km</td>"
            f"<td class='num {'win' if win == 'bike' else ''}'>{fmt(c)}</td>"
            f"<td class='num {'win' if win == 'transit' else ''}'>{fmt(t)}"
            f"<div class=legs>{legs(r.get('transit_legs'))}</div></td></tr>")
    return "\n".join(out)


reach = S.get("reach", {})
cards = "".join(
    f"<div class=card><div class=big>{reach[k]['best']:,}</div>"
    f"<div class=lbl>grid squares within <b>{k} min</b></div>"
    f"<div class=sub>🚲 {reach[k]['cycle']:,} · 🚇 {reach[k]['transit']:,}</div></div>"
    for k in ("20", "30", "45") if k in reach)
km2 = 0.25 * 0.25  # each grid point stands for a 250 m × 250 m square

pct_done = 100 * S["points_done"] / S["grid_total"] if S["grid_total"] else 0
complete = S.get("points_queried", 0) >= S["grid_total"]
status = (f"<p class=note style='color:#2b5a2b;background:#eef7ee'>Complete: all {S['grid_total']:,} grid points "
          f"queried. {S['points_done']:,} have both a bike and a public transport time; the other "
          f"{S['grid_total'] - S['points_done']:,} had no route (parks, reservoirs, the Thames, or points where TfL's "
          f"planner failed).</p>" if complete else
          f"<p class=note>The 250 m grid is {pct_done:.0f}% complete ({S['points_done']:,} of "
          f"{S['grid_total']:,} points). Maps are interpolated between the points we have.</p>")

MAPS = [
    ("results/comparison.html", "Bike vs transit (main map)",
     "Where cycling beats public transport on the way in, in 5/10-minute bands, with parkruns, climbing gyms, tube lines and cycleways as layers."),
    ("results/heatmap_best.html", "Fastest commute, either mode",
     "Door-to-door minutes to the office using whichever of bike or transit is quicker."),
    ("results/isochrone_best.html", "Isochrones, fastest mode", "10–90 minute bands."),
    ("results/heatmap_cycle.html", "Cycling times", "Every grid point, by bike."),
    ("results/heatmap_transit.html", "Public transport times", "Tube, bus, Overground, DLR, Elizabeth line, tram and National Rail."),
    ("results/isochrone_cycle.html", "Cycling isochrones", "10–90 minute bands."),
    ("results/isochrone_transit.html", "Transit isochrones", "10–90 minute bands."),
]
map_list = "\n".join(
    f"<li><a href='{u}' target=_blank rel=noopener>{t}</a><span>{d}</span></li>" for u, t, d in MAPS)

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Commute to Work: bike, public transport and car</title>
<meta name="description" content="TfL Journey Planner door-to-door times from across London to Work, around the music studios of Tileyard Road, N7, by bike and by public transport.">
<style>
  :root {{ --ink:#1b1f24; --muted:#5f6b76; --line:#e3e6ea; --accent:#0b6bcb; --bike:#1a8a1a; --bg:#fafbfc; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font:16px/1.65 -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }}
  main {{ max-width:980px; margin:0 auto; padding:3rem 1.5rem 4rem; }}
  h1 {{ font-size:2.4rem; line-height:1.15; margin:0 0 .5rem; letter-spacing:-.02em; }}
  h2 {{ font-size:1.45rem; margin:3rem 0 .8rem; }}
  .meta {{ color:var(--muted); margin-bottom:2rem; }}
  a {{ color:var(--accent); }}
  .box {{ background:#eef5fd; border-left:4px solid var(--accent); padding:1rem 1.25rem; border-radius:4px; margin:1.5rem 0; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:1rem; margin:1.5rem 0; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:1rem 1.2rem; }}
  .big {{ font-size:2rem; font-weight:700; letter-spacing:-.02em; }}
  .lbl {{ color:var(--ink); }} .sub {{ color:var(--muted); font-size:.9rem; }}
  .frame {{ width:100%; height:72vh; min-height:480px; border:1px solid var(--line); border-radius:10px; background:#fff; }}
  ul.maps {{ list-style:none; padding:0; }}
  ul.maps li {{ margin:.6rem 0; }} ul.maps a {{ font-weight:600; text-decoration:none; }}
  ul.maps span {{ display:block; color:var(--muted); font-size:.93rem; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid var(--line); border-radius:10px; overflow:hidden; font-size:.95rem; }}
  th, td {{ text-align:left; padding:.55rem .8rem; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ background:#f3f5f7; font-weight:600; }}
  td.num {{ white-space:nowrap; font-variant-numeric:tabular-nums; }}
  td.win {{ color:var(--bike); font-weight:700; }}
  .legs {{ color:var(--muted); font-size:.8rem; font-weight:400; white-space:normal; }}
  .note {{ color:#8a5a00; background:#fff7e6; padding:.6rem .9rem; border-radius:6px; }}
  .scroll {{ max-height:520px; overflow:auto; border-radius:10px; }}
  code {{ background:#eef0f2; padding:.1rem .35rem; border-radius:3px; font-size:.9em; }}
  .assume h3 {{ font-size:1.05rem; margin:1.4rem 0 .3rem; }}
  .assume ul {{ margin:.2rem 0 0; padding-left:1.2rem; }} .assume li {{ margin:.3rem 0; }}
  img.roads {{ width:100%; height:auto; border:1px solid var(--line); border-radius:10px; background:#fff; }}
  footer {{ margin-top:3rem; color:var(--muted); font-size:.9rem; }}
</style>
</head>
<body>
<main>
<h1>Commute to Work: bike, public transport and car</h1>
<div class="meta">London · TfL Journey Planner · built {date.today():%-d %B %Y}</div>

<p><strong>The question:</strong> if you work around the music studios of Tileyard Road (N7), where in London can you live and
still get in quickly, and where is the bike quicker than the tube or bus? I asked the
<a href="https://api.tfl.gov.uk/" target=_blank rel=noopener>TfL Journey Planner</a> for the door-to-door time from
every point of a grid around the office to Work, once by bike and once by public transport.</p>

<div class="box">
<strong>Destination:</strong> Work, around the music studios of Tileyard Road ·
<strong>Grid:</strong> 20 km radius, 250 m spacing, {S['grid_total']:,} points ·
<strong>When:</strong> Monday 7 December 2026, arriving by 09:00 ·
<strong>Modes:</strong> cycle, public transport, car
</div>
{status}

<div class="cards">{cards}
<div class=card><div class=big>{S.get('bike_faster_pct', 0):.0f}%</div><div class=lbl>of the grid: <b>bike is faster</b></div>
<div class=sub>transit faster at {S.get('transit_faster_pct', 0):.0f}%</div></div>
</div>
<p class=sub style="color:var(--muted);font-size:.9rem">Each grid square is 250 m × 250 m ({km2:.4f} km²), so 1,000 squares ≈ {1000 * km2:.1f} km².</p>

<h2>When, and what we assume</h2>
<div class=assume>
<h3>The commute</h3>
<ul>
<li><b>Day and time:</b> Monday 7 December 2026, an ordinary weekday, <b>arriving by 09:00</b>
(<code>timeIs=arriving</code>). TfL plans backwards from 09:00, so each time is what you would spend if you left home
just in time, with no waiting at home.</li>
<li><b>From:</b> the exact grid point. TfL snaps it to the nearest street or footpath, so the walk or ride
starts from there.</li>
<li><b>To:</b> Work, around the music studios of Tileyard Road.</li>
<li><b>Which journey counts:</b> TfL suggests up to three journeys per query, and we keep the <b>shortest</b>.
Times are door to door, in whole minutes.</li>
<li><b>Timetable:</b> the scheduled timetable for that date, including any engineering works TfL knew about when
we asked. It does not include delays, strikes or crowding on the day.</li>
</ul>
<h3>By bike</h3>
<ul>
<li><code>mode=cycle</code> with <code>cyclePreference=AllTheWay</code>: your own bike, ridden the whole way.
No hire bikes, and no taking the bike on a train.</li>
<li>Uses TfL's default cycling speed (we don't set a speed or routing style) and TfL's preferred cycle routes.</li>
<li>Doesn't include locking up, getting changed or showering at the office.</li>
</ul>
<h3>By public transport</h3>
<ul>
<li>Tube, bus, Overground, DLR, Elizabeth line, tram and National Rail can all be combined. TfL's default walking
speed and walking limits apply, and there are no accessibility settings (stairs are allowed).</li>
<li>Includes the walk to the first stop, any changes, waiting between legs, and the walk at the end. Ticket prices are
not considered.</li>
</ul>
<h3>By car</h3>
<ul>
<li>TfL's Journey Planner has no car mode, so car times come from TomTom's
<a href="https://docs.tomtom.com/routing-api/" target=_blank rel=noopener>Routing API</a>: fastest car route,
<b>arriving by 09:00 on Monday 7 December 2026</b>. For a future date TomTom predicts the trip from its historic
traffic patterns, so this is a typical Monday-morning rush hour, not today's traffic.</li>
<li>To stay within the free daily quota, TomTom is asked for the 1 km grid (1,253 points), and each road takes the
value interpolated between those points. Car maps are therefore smoother than the bike and transit ones.</li>
<li>Results: typical rush-hour driving is about 12 min from 2 km out, 26 min from 5 km, 46 min from 10 km and
72 min from 20 km. That's roughly 1.6× the traffic-free time. With these times, the car is faster than public
transport from 95% of the points.</li>
<li><b>Not included:</b> parking and the walk from the car park (parking is scarce around the music studios of Tileyard Road), the
Congestion Charge and ULEZ, and day-to-day variation. Driving is the least predictable of the three.</li>
<li>Two other estimates are linked below each car map. One divides OSRM road distances (OpenStreetMap routing) by
the DfT's measured 2025 average speeds on each borough's 'A' roads (<a href="https://www.gov.uk/government/statistical-data-sets/average-speed-delay-and-reliability-of-travel-times-cgn" target=_blank rel=noopener>table CGN0503d</a>,
e.g. Camden 7.7 mph, Islington 8.7, Barnet 17.4), scaled to the 7–10am weekday peak. It comes out 5–10% slower than
TomTom. The other is OSRM with no traffic at all.</li>
</ul>
<h3>Climbing and parkrun</h3>
<ul>
<li><b>Climbing:</b> from the office to the gym, <b>leaving at 18:00</b> on the same Monday.</li>
<li><b>Parkrun:</b> from the office to the parkrun, <b>arriving by 09:00</b> on Saturday 12 December 2026.
Parkruns start at 9:00, so allow a few minutes extra. This shows how far each parkrun is from the office area,
not from your home.</li>
</ul>
<h3>Colours</h3>
<ul>
<li>"Bike faster" means transit takes longer than the bike. The bands are based on transit time minus bike
time: more than 5 min, within 5 min, 5–10 min the other way, and more than 10 min the other way.</li>
<li>Grid points are 250 m apart. The road map gives each road the value of where it is, interpolated between
grid points.</li>
</ul>
</div>

<h2>Every road, coloured</h2>
<p>Every road in London (OpenStreetMap), coloured by how the bike compares with public transport for a commute
from there to Work: <span style="color:#1f9d3a;font-weight:700">green</span> bike faster by more than 5 min,
<span style="color:#2f6fdd;font-weight:700">blue</span> within 5 min,
<b>black</b> bike 5–10 min slower, <span style="color:#d7261e;font-weight:700">red</span> bike more than 10 min slower.
<a href="results/roads_bike_vs_transit.svg" target=_blank rel=noopener>Open the full-size SVG</a>.</p>
<a href="results/roads_bike_vs_transit.svg" target=_blank rel=noopener><img class=roads src="results/roads_bike_vs_transit.svg" alt="London roads coloured by bike vs public transport commute time to Work" loading="lazy"></a>

<h2>Bike vs car</h2>
<p>Every road, coloured from the bike's point of view against driving:
<span style="color:#1f9d3a;font-weight:700">green</span> bike faster by more than 5 min,
<span style="color:#2f6fdd;font-weight:700">blue</span> within 5 min,
<b>black</b> bike 5–10 min slower, <span style="color:#d7261e;font-weight:700">red</span> bike more than 10 min slower.
Car times are TomTom's typical Monday-9am rush-hour times, with no parking time.
<a href="results/roads_bike_vs_car.svg" target=_blank rel=noopener>Open the full-size SVG</a> ·
<a href="results/roads_bike_vs_car_dft.svg" target=_blank rel=noopener>DfT borough-speed estimate</a> ·
<a href="results/roads_bike_vs_car_freeflow.svg" target=_blank rel=noopener>no-traffic version</a>.</p>
<a href="results/roads_bike_vs_car.svg" target=_blank rel=noopener><img class=roads src="results/roads_bike_vs_car.svg" alt="London roads coloured by bike vs car commute time to Work" loading="lazy"></a>

<h2>Car vs public transport</h2>
<p>The same, from the car's point of view against public transport:
<span style="color:#1f9d3a;font-weight:700">green</span> car faster by more than 5 min,
<span style="color:#2f6fdd;font-weight:700">blue</span> within 5 min,
<b>black</b> car 5–10 min slower, <span style="color:#d7261e;font-weight:700">red</span> car more than 10 min slower.
Car times are TomTom's typical Monday-9am rush-hour times, with no parking time.
<a href="results/roads_car_vs_transit.svg" target=_blank rel=noopener>Open the full-size SVG</a> ·
<a href="results/roads_car_dft_vs_transit.svg" target=_blank rel=noopener>DfT borough-speed estimate</a> ·
<a href="results/roads_car_freeflow_vs_transit.svg" target=_blank rel=noopener>no-traffic version</a>.</p>
<a href="results/roads_car_vs_transit.svg" target=_blank rel=noopener><img class=roads src="results/roads_car_vs_transit.svg" alt="London roads coloured by car vs public transport commute time to Work" loading="lazy"></a>

<h2>How far can you cycle from the office?</h2>
<p>The same roads, now coloured by bike time from Work:
<span style="color:#1f9d3a;font-weight:700">green</span> 0–10 min,
<span style="color:#2f6fdd;font-weight:700">blue</span> 10–20 min,
<b>black</b> 20–30 min, <span style="color:#d7261e;font-weight:700">red</span> more than 30 min.
This reuses the grid's cycling times (from each point to Work, arriving by 09:00) and assumes the
ride takes about as long in either direction.
<a href="results/roads_cycle_time.svg" target=_blank rel=noopener>Open the full-size SVG</a>.</p>
<a href="results/roads_cycle_time.svg" target=_blank rel=noopener><img class=roads src="results/roads_cycle_time.svg" alt="Roads around Work coloured by cycling time from the office" loading="lazy"></a>

<h2>Main map</h2>
<iframe class="frame" src="results/comparison.html" title="Bike vs transit commute map" loading="lazy"></iframe>

<h2>All maps</h2>
<ul class="maps">
{map_list}
</ul>

<h2>Climbing after work</h2>
<p>From the office to each climbing gym, leaving at 18:00 on a Monday. Faster mode in green.</p>
<div class=scroll><table>
<tr><th>Gym</th><th>Distance</th><th>🚲 Bike</th><th>🚇 Transit</th></tr>
{place_rows(S.get('climbing', []), '🧗')}
</table></div>

<h2>Parkruns</h2>
<p>From the office to every parkrun within 20 km, arriving by 09:00 on Saturday 12 December 2026. Sorted by the quicker of the two.</p>
<div class=scroll><table>
<tr><th>Parkrun</th><th>Distance</th><th>🚲 Bike</th><th>🚇 Transit</th></tr>
{place_rows(S.get('parkruns', []), '🏃')}
</table></div>

<h2>Method</h2>
<p><code>commute_analysis.py</code> builds the grid, then queries TfL from each point to the office with
<code>timeIs=arriving</code>, so the times are what you would actually spend on a 9 o'clock commute. Cycling uses TfL's
"all the way" cycle routing; public transport may combine tube, bus, Overground, DLR, Elizabeth line, tram and
National Rail, including the walks at either end. For each query the quickest suggested journey is kept.</p>
<p><code>tomtom_times.py</code> gets the rush-hour car times from TomTom; <code>car_times.py</code> and <code>car_peak.py</code> make the OSRM and DfT alternatives. Every result goes into SQLite (<code>results/commute.db</code>), with the chosen journey's JSON stored compressed,
so the maps can be rebuilt without asking TfL again. The run can be stopped and resumed. <code>visualize.py</code>
draws the maps and <code>build_site.py</code> writes this page.</p>
<p><code>road_svg.py</code> draws the road map from <code>results/london_roads.npz</code>, which
<code>extract_roads.py</code> builds from the Geofabrik Greater London OpenStreetMap extract (motorway down to
residential streets). TfL's planner is a model, not a stopwatch, and a few points in parks or on water have no route.</p>

<footer>Data: <a href="https://api.tfl.gov.uk/" target=_blank rel=noopener>Transport for London Journey Planner API</a> ·
Parkrun locations from parkrun.org.uk · Car traffic: TomTom Routing API · Borough speeds: DfT CGN0503 (Open Government Licence) · Map tiles © Esri · Roads © OpenStreetMap contributors (ODbL).</footer>
</main>
</body>
</html>
"""
(ROOT / "index.html").write_text(page)
print("Saved index.html")
