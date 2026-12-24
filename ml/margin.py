"""Quanto o ganho do teste oscila. Feito depois do resultado: só descreve, não muda a regra.

Sorteia de novo as semanas inteiras do teste, com repetição, e refaz a conta. São poucas semanas
de uma só estação, então a faixa não diz o que aconteceria em outras épocas do ano.
"""

import json
from datetime import date

import numpy as np

from model import DATA

METHODS = ["last_7_days", "last_30_days", "logistic", "trees"]
DRAWS = 2000
BANDS = 4000


def by_day(rank: np.ndarray, truth: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[dia, faixa] de quadrados e de acertos, da faixa de valor mais alto para a mais baixa."""
    edges = np.unique(rank)
    if len(edges) > BANDS:
        edges = np.unique(np.quantile(rank, np.linspace(0, 1, BANDS + 1)[:-1]))
    band = np.searchsorted(edges, rank, "right") - 1
    size = [np.bincount(day, minlength=len(edges))[::-1] for day in band]
    hits = [np.bincount(day, weights=right, minlength=len(edges))[::-1] for day, right in zip(band, truth)]
    return np.stack(size).astype(float), np.stack(hits)


def weighted_pr_auc(size: np.ndarray, hits: np.ndarray, weight: np.ndarray) -> float:
    """PR-AUC com cada dia valendo ``weight``; dentro de uma faixa, a ordem é ao acaso."""
    n, p = weight @ size, weight @ hits
    n, p = n[n > 0], p[n > 0]
    seen, found = np.cumsum(n) - n, np.cumsum(p) - p
    share = p / n
    inside = share * n + np.where(seen > 0, (found - share * seen) * np.log((seen + n) / np.maximum(seen, 1)), 0)
    return float((share * inside).sum() / p.sum())


def main() -> None:
    stored = np.load(DATA / "test_scores.npz")
    result = json.loads((DATA / "test.json").read_text())
    first = date.fromisoformat(result["first"])
    week = np.array([(date.fromisoformat(str(day)) - first).days // 7 for day in stored["dates"]])
    bands = {name: by_day(stored[f"{name}_rank"], stored["truth"].astype(float)) for name in METHODS}

    def score(weight: np.ndarray) -> dict[str, float]:
        return {name: weighted_pr_auc(*bands[name], weight) for name in METHODS}

    for name, value in score(np.ones(len(week))).items():
        assert abs(value - result["models"][name]["pr_auc"]) < 0.001, name
    rng = np.random.default_rng(0)
    count = week.max() + 1
    gains, over_logistic = [], []
    for _ in range(DRAWS):
        drawn = score(np.bincount(rng.integers(0, count, count), minlength=count)[week].astype(float))
        gains.append(drawn["trees"] / max(drawn["last_7_days"], drawn["last_30_days"]) - 1)
        over_logistic.append(drawn["trees"] / drawn["logistic"] - 1)
    for text, values in (("over the best reference", gains), ("over logistic regression", over_logistic)):
        low, high = np.quantile(values, [0.025, 0.975])
        print(f"gain {text}: {low:.1%} to {high:.1%} in 95% of the draws")
    print(f"draws with a gain of 10% or more: {np.mean(np.array(gains) >= 0.10):.0%}")


if __name__ == "__main__":
    main()
