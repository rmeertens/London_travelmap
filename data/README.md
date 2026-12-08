# Raw TfL journeys

Gzipped [JSON Lines](https://jsonlines.org/), one JSON object per line.

| File | Contents |
|---|---|
| `raw_journeys_part01..04.jsonl.gz` | Every grid query: 20,077 points × bike and public transport = 40,154 lines, ordered by `point_id` |
| `raw_places.jsonl.gz` | Parkrun and climbing-gym queries, from Work |

Fields: `point_id`, `mode` (`cycle` or `transit`), `lat`, `lon`, `duration_min`, `status`, `journey`
(places have `kind` and `name` instead of `point_id`/`lat`/`lon`).

`journey` is the quickest journey TfL's Journey Planner returned for that query (Monday 7 December 2026,
arriving at Work by 09:00): legs, modes, durations, instructions and stops, without the per-leg route geometry.
It is `null` when there was no route (`status` is then `http_404` or `tfl_error`).

```python
import gzip, json, glob
for f in sorted(glob.glob("data/raw_journeys_part*.jsonl.gz")):
    for line in gzip.open(f, "rt"):
        row = json.loads(line)
```

`python3 export_raw.py --restore` loads them back into `results/commute.db`.

Data: Transport for London Journey Planner API (powered by TfL Open Data; contains OS data © Crown copyright and
database rights).
