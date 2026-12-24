# Second phase, step 1: H3 hexagons and LightGBM

The same detections as the [first study](REPORT.md), now in [H3](https://h3geo.org/) hexagons, and [LightGBM](https://lightgbm.readthedocs.io/) next to the model used before. No weather yet. This is still an experimental forecast of **satellite detections**, not of fire and not a fire risk.

## Answer

- **LightGBM ties with the previous model.** Average PR-AUC over four months: 0.751 against 0.752. Its smallest version is the choice, because it is as good as the larger ones, trains faster and is lighter to run every day.
- **The gain over simple rules depends on the season.** It goes from 5.3% in February to 12.0% in May.
- **A warning for the final test.** The rule asked for 10% at this point (later 5%, see [step 3](INPUTS.md)), and the test runs from 2026-12-21 to 2027-02-14, close to the weakest month measured here. As it is, the model may well not pass.

## Results

Each month was predicted by a model that only saw earlier data: training ends two months before, and the month in between calibrates the probabilities. PR-AUC, higher is better:

| Method | 2026-02 | 2026-05 | 2026-08 | 2026-11 | Average | Gain over the best reference | Quiet hexagons |
|---|---:|---:|---:|---:|---:|---:|---:|
| Same as yesterday | 0.507 | 0.421 | 0.533 | 0.476 | 0.484 |  | 0.024 |
| Last 7 days | 0.715 | 0.616 | 0.735 | 0.668 | 0.684 |  | 0.024 |
| Last 30 days | 0.735 | 0.598 | 0.757 | 0.647 | 0.684 |  | 0.086 |
| Logistic regression | 0.768 | 0.678 | 0.792 | 0.732 | 0.742 | 4.6% to 10.0% | 0.111 |
| scikit-learn trees (first study) | 0.774 | 0.690 | 0.800 | 0.743 | 0.752 | 5.4% to 12.0% | 0.123 |
| **LightGBM, 31 leaves, 200 trees** | **0.773** | **0.690** | **0.800** | **0.742** | **0.751** | **5.3% to 12.0%** | **0.122** |
| LightGBM, 63 leaves, 300 trees | 0.773 | 0.689 | 0.800 | 0.742 | 0.751 | 5.2% to 11.9% | 0.121 |
| LightGBM, 127 leaves, 400 trees | 0.773 | 0.690 | 0.800 | 0.743 | 0.752 | 5.3% to 12.0% | 0.123 |

- **Quiet hexagons** had no detection in the last 7 days. New activity is still hard to forecast there, whatever the model.
- **Calibration** stayed good in the four months: error up to 0.005 for the chosen model, and predicted hexagons between 99.6% and 103.1% of the observed ones.
- The gain of the chosen model by month: 5.3%, 12.0%, 5.6% and 11.1%.

## Why hexagons

- Resolution 4 has hexagons of 1,770 km² on average, from about 900 to 2,100 km², without shrinking towards the poles. The 0.5 degree cells shrink from about 3,090 km² at the equator to almost nothing at the poles.
- Every neighbor shares an edge, at almost the same distance. In a square grid, the corner ones are farther.
- The 74,060,734 detections fall in 60,806 different hexagons, 5,960,762 active hexagon-days.

**These scores cannot be compared with the ones of the first study.** The areas have other sizes, which changes how often the answer is yes, and with it the PR-AUC. Each grid is only compared with the simple rules on that same grid.

## Limits

- These four months are for choosing, not for the final score. The first study had already used August and November.
- February was predicted with only 12 months of training, and November with 21.
- The limits of the first study still apply: late data, incomplete days, and only hexagons with a detection during training.

## Run

```bash
uv run python hexes.py               # about half a minute; writes hexes.npz
uv run python compare.py 2026-02     # 3 to 6 minutes a month; also 2026-05, 2026-08, 2026-11
uv run python compare.py             # the table above
```
