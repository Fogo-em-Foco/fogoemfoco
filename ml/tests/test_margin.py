"""A conta por faixas da margem dá o mesmo que a PR-AUC do estudo."""

import numpy as np
import pytest

from margin import by_day, weighted_pr_auc
from model import pr_auc


def test_weighted_pr_auc_matches_repeated_days() -> None:
    rng = np.random.default_rng(2)
    truth = (rng.random((3, 5000)) < 0.2).astype(np.uint8)
    for rank in (np.round(truth * 0.3 + rng.random(truth.shape), 1), truth * 0.3 + rng.random(truth.shape)):
        repeated = [0, 2, 2]
        expected = pr_auc(rank[repeated].ravel(), truth[repeated].ravel())
        assert weighted_pr_auc(*by_day(rank, truth), np.array([1.0, 0.0, 2.0])) == pytest.approx(expected, abs=0.003)
