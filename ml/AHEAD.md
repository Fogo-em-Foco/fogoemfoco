# Second phase, step 4: how many days ahead?

The author asked for a forecast of the next days, because a forecast of today says little to someone who opens the site in the afternoon. This page measures how much is lost by looking further. It is still an experimental forecast of **satellite detections**, not of fire and not a fire risk.

## Answer

**Tomorrow and the two days after it can be predicted almost as well as today, as long as the model gets the weather forecast for each of those days.** The score falls about 2% to 5%, and the average gain over the simple rules does not fall, because they get worse with distance too. The gain of the weakest month does fall, from 8.9% to 6.4%.

"Lead" counts from the last complete UTC day: 1 is the day that has just started (the model frozen before), 2 is tomorrow for whoever opens the site, 3 and 4 are the days after. Averages of the same four months as [the other steps](INPUTS.md), one sample per month:

| Lead | On screen | PR-AUC, weather for lead 1 only | PR-AUC, weather for the predicted day | Average gain over the best simple rule | Lowest month | Quiet hexagons |
|---:|---|---:|---:|---:|---:|---:|
| 1 | today | – | 0.787 | 13.7% | 8.9% | 0.166 |
| 2 | tomorrow | 0.748 | **0.768** | 13.9% | 7.7% | 0.182 |
| 3 | in 2 days | 0.725 | **0.757** | 14.2% | 7.1% | 0.190 |
| 4 | in 3 days | 0.712 | **0.747** | 14.1% | 6.4% | 0.192 |

By month, with the weather for the predicted day:

| Lead | 2026-02 | 2026-05 | 2026-08 | 2026-11 | Worst calibration error |
|---:|---:|---:|---:|---:|---:|
| 2 | 0.797 | 0.712 | 0.807 | 0.756 | 0.0052 |
| 3 | 0.789 | 0.699 | 0.797 | 0.743 | 0.0049 |
| 4 | 0.782 | 0.686 | 0.788 | 0.731 | 0.0056 |

**Rule, written before any result:** a day may be shown if, over the four months, the average gain is at least 5%, it is positive in every month and the calibration error is at most 0.02. The three days pass.

## How it was measured

- **Same model, same 38 inputs.** Only two things change: the answer is the detections of the predicted day, and the eight inputs about the weather of that day come from the forecast for it. The past stays the same.
- **No peeking:** the weather comes from the 18:00 UTC run of the last complete day, for hours 36 to 102 of that run. A test changes everything after that day and checks that no input changes.
- **A ceiling, never usable:** with the forecast issued the day before each predicted day, the scores would be 0.773, 0.767 and 0.761. The real ones are close to it.
- **The simple rules** have the same distance: the share of active days in the last 1, 7 or 30 known days.
- **Quiet hexagons** had no detection in the last 7 known days. The group is not quite the same at each distance, so compare them with care.

## Three frozen models

`freeze.py 2`, `3` and `4` trained one model for each day, exactly like the first: trees up to 2026-11-20, calibration on the 30 days after that. They have the same hexagons and do not change before the final test. The first model did not change: training it again with the new code gives the same file contents.

**Final test, written on 2026-12-25 before these models existed:** the same predicted days (2026-12-21 to 2027-02-14, used once) and the same rule as in [INPUTS.md](INPUTS.md#answer), for each day on its own. Only the days that pass go to the public site.

## What to be careful about

- **One sample per month.** Differences of a few tenths of a percent mean nothing here; the ones above are larger.
- **Four forecasts are four chances to pass.** The result must be told together with that.
- **The same four months** were already used to choose the inputs.

## Run

About 12 GB of weather are downloaded; the files can be deleted after `aggregate`, which leaves about 1.2 GB per day ahead.

```bash
uv run python weather.py download 2     # also 3 and 4
uv run python weather.py aggregate 2
uv run python ahead.py 2026-02          # also 2026-05, 2026-08 and 2026-11
uv run python ahead.py                  # the tables above and the rule
```
