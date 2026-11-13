"""Unknown classifications must not make research error rates look better."""
import pytest

from scripts.research.publish_grounded_sample import matrix


def test_unknowns_remain_visible_with_conservative_error_rates():
    rows = [{"label": 1, "candidate": True}, {"label": 0, "candidate": False},
            {"label": 1}, {"label": 0}]
    result = matrix(rows, "candidate")
    assert result["n"] == 4
    assert result["evaluated"] == 2
    assert result["unresolved"] == 2
    assert result["fpr"] == result["fnr"] == 0
    assert result["conservative_fpr"] == result["conservative_fnr"] == .5


def test_confusion_denominators_are_class_specific():
    rows = [{"label": 1, "candidate": True}, {"label": 1, "candidate": False},
            {"label": 0, "candidate": True}, {"label": 0, "candidate": False},
            {"label": 0, "candidate": False}]
    result = matrix(rows, "candidate")
    assert result["TP"] == result["FN"] == result["FP"] == 1
    assert result["TN"] == 2
    assert result["fnr"] == .5
    assert result["fpr"] == pytest.approx(1 / 3)


def test_missing_denominators_are_not_reported_as_zero_errors():
    result = matrix([{"label": 0}], "candidate")
    assert result["fpr"] is None
    assert result["fnr"] is None
    assert result["conservative_fpr"] == 1
    assert result["conservative_fnr"] is None
