"""A passagem das árvores do LightGBM para tabelas, com o formato do ``dump_model``."""

from datetime import date

import numpy as np
import pytest

from freeze import LAST_DAY, TRAIN_END, flatten


def split(feature: int, threshold: float, left: dict, right: dict, kind: str = "<=") -> dict:
    return {"split_feature": feature, "threshold": threshold, "decision_type": kind, "left_child": left, "right_child": right}


def test_trees_of_different_sizes_keep_their_answers() -> None:
    big = split(0, 1.5, {"leaf_value": -1.0}, split(1, 0.0, {"leaf_value": 0.5}, {"leaf_value": 2.0}))
    trees = flatten({"tree_info": [{"tree_structure": big}, {"tree_structure": {"leaf_value": 0.25}}]})
    found = trees.score(np.array([[1.5, 9], [2.0, 0.0], [2.0, 0.1]]))
    assert found == pytest.approx(1 / (1 + np.exp(-np.array([-0.75, 0.75, 2.25]))))


def test_an_unknown_kind_of_split_is_refused() -> None:
    with pytest.raises(ValueError, match="inesperada"):
        flatten({"tree_info": [{"tree_structure": split(0, 1.0, {"leaf_value": 0}, {"leaf_value": 1}, "==")}]})


def test_the_final_test_days_stay_out() -> None:
    assert (TRAIN_END, LAST_DAY) == (date(2026, 11, 20), date(2026, 12, 20))
