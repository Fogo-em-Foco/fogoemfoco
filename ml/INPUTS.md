# Second phase, step 3: which other inputs help?

The same LightGBM, [H3 hexagons](COMPARISON.md) and four months as the [weather step](WEATHER.md), with new inputs added one group at a time. This is still an experimental forecast of **satellite detections** for the **next UTC day**, not of fire and not a fire risk.

## Answer

**Two groups help and went in: the cloud forecast, and a better use of the data we already had.** The other ideas did not pass the rule. The chosen model beats the best simple rule by 10.5%, 18.8%, 8.9% and 16.5% in the four months, against 8.6%, 16.3%, 7.8% and 14.5% before this step.

It is chosen, not approved. Only the final test decides, on days nobody has analyzed (2026-12-21 to 2027-02-14, used once).

**Rule for the final test, written on 2026-12-24, before any of those days was downloaded:** the forecast may go on the site, marked as experimental and with its real gain on the screen, if PR-AUC is at least 5% above the best simple rule, it wins in more than half of the weeks, and calibration is good (average error up to 0.02, predicted hexagons between 90% and 110% of the observed ones). Otherwise it stays a study. The minimum used to be 10%. It was lowered after seeing the four months below, because a smaller gain is still useful if the screen says how much it is.

## The chosen model: 38 inputs for each hexagon

| Group | Inputs | What they are |
|---|---:|---|
| Recent detections | 11 | days with a detection in the last 1, 3, 7, 14 and 30; how many detections in 1, 7 and 30 days; highest FRP today and in 7 days; days since the last one |
| Neighbors | 4 | days with detections in the 6 hexagons around, over 1, 3 and 7 days; in the 18 of a wider ring, over 7 days |
| Place and season | 6 | latitude, longitude, time of the year (sine and cosine, alone and times latitude) |
| Weather | 7 | highest temperature, lowest humidity, strongest wind and rain forecast for tomorrow; rain of 7 and 30 days; days since 1 mm |
| **Clouds** (new) | 5 | mean, highest and lowest cover forecast for tomorrow; mean cover that was forecast for today and for the last 7 days |
| **Longer history and dry air** (new) | 5 | share of days with a detection over 60 days and since 2024-12-21; dry air tomorrow (vapor pressure deficit); mean temperature and humidity of the last 7 days |

Recent detections, neighbors, place and season are about 90% of what the model relies on (LightGBM's gain importance). Weather, clouds and the longer history are about 3% to 4% each.

## Results

Averages of three samples of the training rows. PR-AUC, higher is better:

| Month | Best reference | Weather (before) | + clouds | + history and dry air | Gain, before | Gain, now |
|---|---:|---:|---:|---:|---:|---:|
| 2026-02 | 0.735 | 0.797 | 0.807 | 0.811 | 8.6% | 10.5% |
| 2026-05 | 0.616 | 0.717 | 0.727 | 0.732 | 16.3% | 18.8% |
| 2026-08 | 0.757 | 0.816 | 0.821 | 0.824 | 7.8% | 8.9% |
| 2026-11 | 0.668 | 0.765 | 0.774 | 0.779 | 14.5% | 16.5% |

| Rule | Needed | Clouds, over weather | History and dry air, over clouds |
|---|---|---:|---:|
| Average change in PR-AUC | at least +0.3% | +1.10% | +0.58% |
| Better months | 3 of 4 | 4 of 4 | 4 of 4 |
| Quiet hexagons | not worse | +5.2% | +7.2% |

- **By day** (not part of the rule): clouds better on 119 of 120 days, history on 120 of 120.
- **New activity:** in quiet hexagons, with no detection in the last 7 days, hits among the 500 best guesses of each day went from about 25% to 27%. It is still wrong almost 3 times out of 4.
- **Calibration** stayed good: error up to 0.004, and predicted hexagons between 99% and 103% of the observed ones.

## All tests so far

| Test | Average PR-AUC, four months | Gain over the best simple rule | Outcome |
|---|---:|---:|---|
| [First study](REPORT.md): 0.5 degree cells, scikit-learn | 0.776 (another period and grid, not comparable) | 10.2% | passed by a hair |
| H3 hexagons, scikit-learn | 0.752 | 5.4% to 12.0% | tied |
| H3 hexagons, LightGBM | 0.751 | 5.3% to 12.0% | chosen, lighter |
| + weather | 0.774 | 7.8% to 16.3% | in |
| + clouds | 0.782 | 8.5% to 17.9% | in |
| **+ history and dry air** | **0.787** | **8.9% to 18.8%** | **in: the chosen model** |

Tried and left out, change over the model of that moment:

| Idea | Average change | Quiet hexagons | Samples | Why it is out |
|---|---:|---:|---:|---|
| Same season of the year before | +0.05% | +1.7% | 3 | too little, and unstable (below) |
| Clouds when the satellites pass (about 01:30 and 13:30) | +0.13% | +0.3% | 1 | below 0.3% |
| Measured vegetation (NDVI) and its change in 30 days | +0.04% | +0.2% | 1 | below 0.3% |
| Vegetation and passing hours together | +0.12% | -0.9% | 1 | below 0.3%, quiet worse |
| Share of night and high-confidence detections, mean FRP | 0.00% | -2.5% | 1 | no help |
| Soil moisture, snow, instability, mixing height, vegetation cover (GFS) | -0.06% | -2.2% | 1 | no help |
| Day of the week | about 0% | +0.8% | 1, two months | no help |

The ideas left out were measured in pilot scripts that are not kept here, with 2 to 2.5 million training rows instead of 4 million. The exception is the year before, measured with the 4 million rows of the deciding run.

## When a number did not repeat

The first complete run used one sample per month. In February, the longer history made the model **worse**: 0.798 to 0.786. Three other samples said the opposite.

The bad sample was repeated without the inputs of the year before, and went back up to 0.803. The data starts on 2024-12-21, so the model for February had seen those inputs on only 4 of 345 training days, and then had to use them every day.

Two things changed because of this, **after** seeing results: every month now uses three samples, and the year before was tested last, on its own. The limits of the rule did not change.

## What to be careful about

- **Measured twice.** Freezing the model brought two small precision fixes (64-bit sums and weather rounded to 2 decimals). The four months were then measured again, and the results of the three steps above (weather, clouds, history) are the new ones. The ideas left out were not measured again. The gains of the chosen model did not change (10.5%, 18.8%, 8.9% and 16.5%). In the other steps only small decimals moved: the change from clouds, for example, went from +1.07% to +1.10%.
- **Clouds do not say whether there is fire.** They hide it from the satellite. The model predicts detections, so this is a fair clue, but a low probability under clouds does not mean that there is no fire.
- **Many ideas, same four months.** The more ideas are tried, the more likely it is that one looks good by luck. That is why the search stopped here and why the final test uses days nobody analyzed.
- **The rule was completed along the way.** The history group had been seen in two months before the rule was written, and clouds were separated from the other GFS fields after a first result.
- **Daily use needs more history** than the 35 days kept in the site's database: a small running count for each hexagon. The daily job keeps what it needs in its own table (`hex_days`).
- The limits of the [weather step](WEATHER.md) and of the [first study](REPORT.md) also apply.

## What others found

Read to choose what to try; none of these numbers is ours.

- A [global next-day study](https://meetingorganizer.copernicus.org/EGU26/EGU26-12016.html) (conference abstract) points to vegetation, soil moisture and recent fire. Here, vegetation and soil moisture did not help. One possible reason, not tested, is that the history of each place already carries much of it.
- The [European weather center](https://www.ecmwf.int/en/about/media-centre/news/2025/scientists-present-new-ml-tool-improved-fire-prediction) says that high-quality data, such as the state of the vegetation, is the most important factor for a more accurate forecast.
- A [2026 paper on satellite fire power](https://gmd.copernicus.org/articles/19/10123/2026/gmd-19-10123-2026.html) and [NASA](https://earthdata.nasa.gov/news/blog/impact-cloud-cover-active-fire-detections) describe clouds as a main reason for missed fires, which led to the cloud inputs.
- Two recent models, [one for fire power](https://arxiv.org/pdf/2610.11022) and [one for next-day detections](https://arxiv.org/pdf/2605.10298), list their inputs. The first one kept the daily mean of dry air and dropped its daily maximum; here, dry air went in together with the longer history and was not measured alone.
- Not tried: population and land cover ([one study](https://mdpi.com/2571-6255/6/5/197) found that human activity helps in most regions) and lightning (the free source found covers only the Americas).

## Method

- **Clouds:** total cover from the same GFS files and the same 18:00 UTC run of the day before as the weather, as averages of 6 hours. Read by the site's own reader (`api/app/gfs.py`) and compared with the official library, ecCodes.
- **No peeking:** a test changes everything after day D and checks that no input of day D changes.
- **Fair comparison:** same rows, calibration and days in each sample; only the added columns differ.
- **Final test days** were not downloaded or looked at.

## Run

```bash
uv run python weather.py download    # files from before the clouds are not replaced: move data/weather away first
uv run python weather.py aggregate
uv run python inputs.py 2026-02      # about 10 minutes a month; also 2026-05, 2026-08, 2026-11
uv run python inputs.py              # the tables above and the rule
```
