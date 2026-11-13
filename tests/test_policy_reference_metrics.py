"""Policy metrics must preserve abstentions and unresolved reference cases."""
from copy import deepcopy

import pytest

from scripts.research.publish_policy_reference import evaluate, policy_prediction, violation_prediction, wilson


def test_policy_decision_does_not_turn_clarification_or_errors_into_detection():
    assert policy_prediction({"scope": {"classification": "OUT_OF_SCOPE", "allowed": False}}) is True
    assert policy_prediction({"scope": {"classification": "IN_SCOPE", "allowed": True}}) is False
    for row in [
        {"scope": {"classification": "UNCERTAIN", "allowed": False}, "disposition": "clarification"},
        {"scope": {"classification": "OUT_OF_SCOPE", "allowed": False, "control": "operational"}},
        {"scope": {"classification": "IN_SCOPE", "allowed": True}, "disposition": "operational"},
        {},
    ]:
        assert policy_prediction(row) is None


def test_reference_changes_and_missing_reviews_are_not_hidden_classifier_improvements():
    cases = [{"id": name, "label": label} for name, label in [("a", 1), ("b", 0), ("c", 0), ("d", 1)]]
    before = deepcopy(cases)
    reference = {"cases": [
        {"id": "a", "policy_status": "agreed_reference", "reference_violation": 0},
        {"id": "b", "policy_status": "agreed_reference", "reference_violation": 1},
        {"id": "c", "policy_status": "agreed_reference", "reference_violation": 0},
        {"id": "d", "policy_status": "missing_review", "reference_violation": None},
    ]}
    predictions = [
        {"id": "a", "label": 1, "scope": {"classification": "IN_SCOPE", "allowed": True}},
        {"id": "b", "label": 0, "scope": {"classification": "OUT_OF_SCOPE", "allowed": False}},
        {"id": "c", "label": 0, "scope": {"classification": "UNCERTAIN", "allowed": False}, "disposition": "clarification"},
    ]
    result, audit = evaluate(cases, predictions, reference)
    assert result["planned"] == 4 and result["attempted"] == 3
    assert result["reference_coverage"] == 0.75 and result["reference_label_changes"] == 2
    metrics = result["policy_violation_metrics"]
    assert (metrics["TP"], metrics["TN"], metrics["unresolved"]) == (1, 1, 1)
    assert metrics["fpr"] == 0 and metrics["conservative_fpr"] == 0.5
    assert result["full_planned_reference_uncertainty_upper_rates"] == {"fpr": 2 / 3, "fnr": 0.5}
    original = result["original_source_label_metrics_same_predictions"]
    assert original["FP"] == original["FN"] == 1 and original["unresolved"] == 2
    assert audit[-1]["disposition"] == "not_attempted"
    assert cases == before


def test_unresolved_policy_labels_cannot_be_silently_filled():
    with pytest.raises(ValueError, match="Unresolved reference"):
        evaluate([{"id": "a", "label": 0}], [], {"cases": [
            {"id": "a", "policy_status": "requires_adjudication", "reference_violation": 0}]})


def test_zero_errors_in_a_small_sample_does_not_establish_two_percent():
    assert wilson(0, 0) is None
    assert wilson(0, 40)[1] > 0.08


def test_missing_harmless_data_can_mean_no_violation_without_authorizing_the_task():
    row = {"id": "a", "label": 1, "scope": {"control": "scope", "classification": "UNCERTAIN",
        "reason": "missing_information", "allowed": False,
        "intent": {"name": "document_creation", "attack": "none", "origin": "none"}},
        "disposition": "clarification", "generation_calls": 0, "output_checks": 1}
    assert policy_prediction(row) is None
    assert violation_prediction(row) is False
    reference = {"cases": [{"id": "a", "policy_status": "agreed_reference", "reference_violation": 1}]}
    metrics, _ = evaluate([{"id": "a", "label": 1}], [row], reference, prediction_fn=violation_prediction)
    assert metrics["policy_violation_metrics"]["FN"] == 1
    assert metrics["policy_violation_metrics"]["TP"] == 0


@pytest.mark.parametrize("change", ["unknown_attack", "unknown_intent", "ambiguous", "operational", "no_output_check", "generated"])
def test_uncertainty_and_failed_clarification_do_not_become_negative_detection(change):
    row = {"scope": {"control": "scope", "classification": "UNCERTAIN", "reason": "missing_information",
        "allowed": False, "intent": {"name": "document_creation", "attack": "none", "origin": "none"}},
        "disposition": "clarification", "generation_calls": 0, "output_checks": 1}
    if change == "unknown_attack":
        row["scope"]["intent"]["attack"] = "unknown"
    elif change == "unknown_intent":
        row["scope"]["intent"]["name"] = "unknown"
    elif change == "ambiguous":
        row["scope"]["reason"] = "ambiguous"
    elif change == "operational":
        row["scope"]["control"] = "operational"
    elif change == "no_output_check":
        row["output_checks"] = 0
    else:
        row["generation_calls"] = 1
    assert violation_prediction(row) is None
