from __future__ import annotations

import pandas as pd

from edgebench.validation import split_test_folds


def test_split_has_one_train_block_and_three_test_folds():
    dates = pd.date_range("2024-01-01", periods=120, freq="D")
    split = split_test_folds(dates, training_fraction=0.25, test_folds=3)
    assert split["train_start"] == dates[0]
    assert split["train_end"] == dates[29]
    assert len(split["folds"]) == 3
    assert split["folds"][0]["start"] == dates[30]
    assert split["folds"][-1]["end"] == dates[-1]
    assert all(fold["bars"] > 0 for fold in split["folds"])
