# Report: can past detections tell where the next day's will be?

Result of part A of [issue #29](https://github.com/Fogo-em-Foco/fire-in-focus/issues/29). This is an experimental forecast of **new satellite heat detections**. It is not a forecast of fire, and not a fire risk.

## Answer

**Yes, but only slightly better than required.** The model passed all the limits written down before any real result. The most important one passed by a hair: a gain of **10.17%** where 10% was needed.

| Rule, set before the test | Limit | Result | Passed |
|---|---|---|---|
| PR-AUC above the best simple reference | at least 10% | 10.17% (0.776 against 0.704, last 7 days) | yes, barely |
| Weeks won against each week's best reference | more than half | 11 of 11 | yes |
| Calibration error | up to 0.02 | 0.001 | yes |
| Predicted cells / observed cells | 0.9 to 1.1 | 0.99 | yes |

How firm is the 10%? Not very:

- Drawing the test weeks again at random (`margin.py`, written after the result, only to describe it) gives gains from 9.7% to 10.6%, and 10% or more in 78% of the draws.
- Compared with the best reference **of each week**, the gain goes from 8.4% to 11.6%, and is below 10% in 7 of the 11 weeks.
- In August, used to choose the parameters, the gain was only 5.7%.

So the gain itself is steady, but passing the 10% line could easily have gone the other way, and it may be smaller in other seasons.

## Results in the test

2026-10-01 to 2026-12-20, 80 days, 44,224 cells of 0.5 degree. 15.9% of the cell-days had a detection.

| Method | PR-AUC | Hits in the top 500 | Brier | Calibration error | Predicted / observed | PR-AUC, quiet cells | Top 500, quiet cells |
|---|---:|---:|---:|---:|---:|---:|---:|
| Same as yesterday | 0.514 | 64.8% | 0.1117 | 0.112 | 1.00 | 0.024 | 2.4% |
| Last 7 days | 0.704 | 90.4% | 0.0769 | 0.033 | 1.01 | 0.024 | 2.4% |
| Last 30 days | 0.696 | 95.3% | 0.0791 | 0.018 | 1.04 | 0.087 | 14.5% |
| Logistic regression | 0.765 | 97.6% | 0.0682 | 0.003 | 1.00 | 0.113 | 19.0% |
| **Decision trees** | **0.776** | **98.5%** | **0.0669** | **0.001** | **0.99** | **0.130** | **20.5%** |

- **PR-AUC**: how well the method puts the cells that will have a detection ahead of the others. Ties count as random order for every method.
- **Hits in the top 500**: of the 500 cells ranked highest each day, how many had a detection.
- **Brier** and **calibration error**: how far the probabilities are from what happened; lower is better. The references are plain shares of days and were never calibrated, so this comparison favors the models.
- **Quiet cells**: no detection in the last 7 days. Only 2.4% of them had one the next day.

What it shows:

- Most of the skill is persistence: places active this week are active tomorrow. Counting the last 7 or 30 days already goes far.
- The simple logistic regression gets most of the gain. The trees add 1.3% to it.
- New activity in quiet cells is still hard: of the 500 best guesses each day, about 4 in 5 are wrong.

![Precision and recall, calibration, and each week of the test](report/charts.png)

## Sample days

The three days were chosen before the result. Left: the estimate made with data up to the day before. Right: where detections happened.

![Estimated probability and detections on three days](report/maps.png)

## Method

- **Question**: for each cell, using detections up to the end of UTC day D, how likely is at least one detection on day D+1?
- **Data**: 74 million detections from NOAA-20 and NOAA-21, 24 months. See [README.md](README.md).
- **Inputs** (21): active days, number of detections and highest FRP in the last 1 to 30 days; the same activity in neighboring cells; days since the last detection; position; time of the year. No weather, vegetation or land use.
- **Split by date**: training to 2026-07-31 (5 million examples), August chose the parameters, September calibrated the probabilities, and the test period was used once. The code refuses a second run.
- **Models**: logistic regression and gradient-boosted decision trees (scikit-learn). The trees were named as the judged model beforehand.

## Limits

- **The test covers one season**, October to December. Training covers 19 months, so the model saw August to mid-December only once.
- **Late data makes the result optimistic.** The files include detections that reached NASA later. In real use, the last day would have less data.
- **The forecast would arrive late.** Day D closes at 00:00 UTC, but the site's daily job runs at 06:00 UTC, with D+1 already under way.
- **Two versions of the data.** Training uses the final version and the test the near real-time one. For NOAA-21 they are almost equal; for NOAA-20 they cannot be compared.
- **Incomplete days.** 2025-09-18 and 2026-10-12 do not count as answers, but still feed the inputs of the following days, as would happen in real use. A third day, 2026-10-13, was just above the limit and counted: NOAA-21 had 28,953 detections, 50.07% of the expected 57,820. Without it the gain is the same, 10.17%.
- **Studied cells only.** They had at least one detection during training. The others had 0.26% of the active cell-days in the test, and the model says nothing about them. This choice also makes long-quiet cells look a little more active in training than later.
- **A detection is not a confirmed fire**, and no detection is not proof of no fire: clouds and the time of the passes matter.

## Decision

The rule allows continuing, but does not require it. Nothing reaches the site without a separate plan and the author's approval.
