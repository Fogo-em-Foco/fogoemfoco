# Next-day detections: offline study

Part A of [issue #29](https://github.com/Fogo-em-Foco/fire-in-focus/issues/29). Question: using only past NASA FIRMS detections, can we estimate which areas of the world will have a new detection on the next UTC day, better than simple rules?

This folder is not part of the site. It is never deployed and does not touch the database. A forecast of detections is not a forecast of fire risk.

**Result:** the model passed the rules set beforehand, the main one by a hair (10.17% better than the best simple reference; 10% was needed). See [REPORT.md](REPORT.md).

**Second phase:** the same detections in H3 hexagons, with LightGBM. Step 1 is in [COMPARISON.md](COMPARISON.md). Step 2 adds NOAA's weather forecast, which helps clearly: [WEATHER.md](WEATHER.md). Step 3 adds the cloud forecast and a longer history, and compares every test so far: [INPUTS.md](INPUTS.md). Step 4 predicts the next three days instead of today: [AHEAD.md](AHEAD.md).

**Frozen model:** `freeze.py` trained the chosen model once more, up to 2026-11-20, and calibrated it on the 30 days after that. The file `api/data/forecast-model.npz` holds the trees, the calibration, the 60,585 hexagons and how many days each one was active; no raw detections. It does not change before the final test. `forecast-model-2.npz`, `-3` and `-4` are the same for the next three days. The inputs are calculated by `api/app/forecast_inputs.py`, for training and for the daily forecast alike, and the trees run with numpy alone, with the same result as LightGBM.

## Data

- NOAA-20 and NOAA-21 (VIIRS), 2024-12-21 to 2026-12-20, from the FIRMS area API in windows of up to 5 days.
- Up to 2026-09-30, the final version (`_SP`). After that, the near real-time one (`_NRT`), which the site uses.
- Added up in 0.5 degree cells per UTC day: number of detections and highest FRP. Only active cells are kept.
- Result: 74,060,734 detections (37,786,325 from NOAA-20 and 36,274,409 from NOAA-21) in 730 days, 4,902,219 active cell-days in 45,665 different cells, and 2 invalid lines. Two days are below the limit for incomplete days: 2025-09-18 (NOAA-21) and 2026-10-12 (NOAA-20). 2026-10-13 is just above it (NOAA-21 at 50.07% of the expected) and was kept, because the limit was set beforehand. No longer outage: in blocks of two weeks, NOAA-20 has a median of 1.04 times the detections of NOAA-21 (from 0.96 to 1.14, the highest in the block with the incomplete day of NOAA-21).
- Known limits: some days have partial satellite coverage, listed by `aggregate` in `incomplete_days.csv` (a satellite below half of what the days around or the other satellite suggest). The same heat can be counted by both satellites.

**Do both versions count the same?** NOAA-21, seven windows of 5 days (`compare_versions.py`):

| Start | SP detections | NRT detections | Same cells | Cells with 3+ detections also in NRT |
|---|---:|---:|---:|---:|
| 2024-12-10 | 204,637 | 207,215 | 98.78% | 99.98% |
| 2025-06-10 | 200,982 | 200,992 | 98.67% | 99.78% |
| 2025-08-10 | 314,728 | 315,703 | 99.41% | 99.97% |
| 2026-03-10 | 183,281 | 180,339 | 98.53% | 99.37% |
| 2026-06-10 | 185,095 | 185,095 | 99.84% | 99.96% |
| 2026-09-10 | 322,311 | 322,275 | 99.97% | 99.98% |
| 2026-09-25 | 267,514 | 267,478 | 99.99% | 100.00% |

The difference is small. NOAA-20 cannot be checked this way: its final version ends the day before the near real-time one begins.

## Run

Needs [uv](https://docs.astral.sh/uv/) and `FIRMS_MAP_KEY` in the environment. Data goes to `ml/data/`, which Git ignores; charts and maps go to `ml/report/`.

```bash
uv sync --group dev
uv run python history.py download    # can be stopped and repeated; waits when the key's quota is high
uv run python history.py aggregate   # writes cells.npz and the daily totals
uv run python model.py train         # about 2 minutes, up to 4 GB of memory
uv run python model.py test          # once only: refuses to run again
uv run python report.py              # charts, maps and table in report/
uv run python margin.py              # how much the gain varies between weeks
uv run python hexes.py               # second phase: the same detections in H3 hexagons
uv run python compare.py 2026-02     # second phase: compares the models in one month
uv run python weather.py download    # second phase: weather forecasts, about 4 GB
uv run python weather.py aggregate   # second phase: weather of each hexagon and day
uv run python climate.py 2026-02     # second phase: the model with and without weather
uv run python inputs.py 2026-02      # second phase: clouds and longer history, one at a time
uv run python ahead.py 2026-02       # second phase: the next days; see AHEAD.md for the weather it needs
uv run python freeze.py              # writes the model the server uses; refuses to run twice
uv run pytest -q                     # no key, network or data needed
```

The key is shared with the site. The download checks its quota before each request and leaves about 30% of it free.
