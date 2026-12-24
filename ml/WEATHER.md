# Second phase, step 2: does the weather forecast help?

The same LightGBM and the same [H3 hexagons](COMPARISON.md), with and without NOAA's weather forecast. This is still an experimental forecast of **satellite detections**, not of fire and not a fire risk.

## Answer

**Yes, clearly.** It passed the four points of the rule written before any result:

| Rule, set beforehand | Needed | Result |
|---|---|---|
| Average change in PR-AUC | at least +1% | +3.0% |
| Better months | 3 of 4 | 4 of 4 |
| Better days | more than half | 120 of 120 |
| Quiet hexagons | not worse | better in the four months |

**It may still not be enough for the site.** At this point the final rule asked for a gain of 10% (later 5%, see [step 3](INPUTS.md)) over the best simple rule. With weather, February reaches 8.6% and August 7.8%, against 5.3% and 5.6% without it. The final test, 2026-12-21 to 2027-02-14, is close to February.

**Later:** clouds and a longer history were added in [step 3](INPUTS.md).

## Results

PR-AUC, higher is better. "Gain" is over the best simple rule of that month:

| Month | Best reference | Without weather | With weather | Change | Gain without | Gain with | Quiet, without | Quiet, with | Days better |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-02 | 0.735 | 0.773 | 0.798 | +3.1% | 5.3% | 8.6% | 0.127 | 0.156 | 28 of 28 |
| 2026-05 | 0.616 | 0.690 | 0.717 | +3.8% | 12.0% | 16.3% | 0.116 | 0.146 | 31 of 31 |
| 2026-08 | 0.757 | 0.800 | 0.816 | +2.0% | 5.6% | 7.8% | 0.125 | 0.146 | 31 of 31 |
| 2026-11 | 0.668 | 0.742 | 0.766 | +3.2% | 11.1% | 14.6% | 0.121 | 0.143 | 30 of 30 |

- **New activity:** in quiet hexagons, with no detection in the last 7 days, hits among the 500 best guesses of each day went from 21% to 25%. It is still wrong 3 times out of 4.
- **Calibration** stayed good: error up to 0.002, and predicted hexagons between 99% and 102% of the observed ones.
- **What the model uses:** the inputs it already had, mostly recent detections, are still about 94% of what it relies on (LightGBM's gain importance). Among the weather inputs, the rain forecast for the next day counts most, then humidity.

## Is the gain real?

An independent check gave the model the wrong weather on purpose. It used a smaller sample (about 900,000 training rows) and two months; its script is not kept here. Change in PR-AUC against the model without weather:

| Weather given to the model | 2026-02 | 2026-08 |
|---|---:|---:|
| Right day | +3.11% | +2.00% |
| One day older | +1.18% | +0.61% |
| Two days older | +0.42% | +0.08% |
| Days shuffled | +0.03% | 0.00% |

The help fades as the forecast gets older and disappears when the days are shuffled. So it comes from the forecast for the right day, not from the place, the season or chance.

## What to be careful about

- **The rain result has two possible reasons.** Rain makes fire harder, but clouds also hide it from the satellite. The model predicts detections, so it profits from both, and this study cannot tell them apart. The same may be true, in part, of humidity and temperature. A low probability on a rainy day does not mean that there is no fire.
- **Four moments, not the whole day.** Highest temperature, lowest humidity and strongest wind come from 06, 12, 18 and 24 UTC, so they are not the true daily extremes.
- **Forecasts have errors**, and a grid point covers about 55 km. Local rain can be missed.
- **The first weeks of training** know little past rain: "days without rain" starts at its maximum.
- These four months are for choosing, not for the final score. The limits of the [first study](REPORT.md) also apply.

## Method

- **Source:** GFS, NOAA's world forecast model, from the public bucket the site already uses for the wind. No key and no cost. All 729 days needed exist; 3.25 GB with only the fields used.
- **No peeking:** for day D+1, only the 18:00 UTC run of day D, published at about 21:45 UTC. Past rain also comes from forecasts issued the day before each day. Observed weather is never used.
- **Inputs added** (7): highest temperature, lowest humidity, strongest wind and total rain for the next day; forecast rain of the last 7 and 30 days; days since 1 mm.
- **Fair comparison:** same rows, same calibration, same days; only the weather columns differ. The version without weather repeats step 1 exactly in the four months.
- **Reading the files:** the site's own reader (`api/app/gfs.py`), compared with the official library, ecCodes, on 240 fields from 12 days, with the same values.
- The run of 2026-12-19 is the last one downloaded. The days of the final test were not downloaded or looked at.

## Run

```bash
uv run python weather.py download    # about 20 minutes; can be stopped and repeated
uv run python weather.py aggregate   # about 1 minute; writes weather.npz
uv run python climate.py 2026-02     # about 2 minutes a month; also 2026-05, 2026-08, 2026-11
uv run python climate.py             # the table above and the rule
```
