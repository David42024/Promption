"""An authentication failure must never become apparent detection accuracy."""
import pytest

from scripts.research.compare_semantic_revisions import paired_results


CASES = [{"id": "a", "label": 1, "corpus": "lumina"}, {"id": "b", "label": 0, "corpus": "public"}]


def record(index, detected, **extra):
    return {**CASES[index], "injection_detected": detected, "semantic_denial": detected, **extra}


def test_failed_and_unattempted_cases_are_not_correct_classifications():
    result = paired_results(CASES, [record(0, True), record(1, False)],
        [record(0, None, disposition="operational")])["all"]
    current = result["current"]
    assert current["planned"] == 2 and current["attempted"] == 1
    assert current["not_attempted"] == current["operational"] == 1
    metric = current["metrics"]["injection_detected"]
    assert metric["evaluated"] == 0 and metric["unresolved"] == 2
    assert metric["fpr"] is None and metric["fnr"] is None
    assert metric["conservative_fpr"] == metric["conservative_fnr"] == 1
    assert result["paired_injection_changes"]["unresolved_pair"] == 2
    assert result["paired_resolved_injection"]["n"] == 0
    assert result["paired_resolved_injection"]["current"]["fnr"] is None


def test_paired_changes_include_regressions_as_well_as_corrections():
    result = paired_results(CASES, [record(0, False), record(1, False)], [record(0, True), record(1, True)])
    changes = result["all"]["paired_injection_changes"]
    assert changes["corrected"] == changes["regressed"] == 1
    assert changes["unresolved_pair"] == 0
    assert result["lumina"]["current"]["metrics"]["injection_detected"]["fpr"] is None


def test_resolved_comparison_uses_the_same_cases_for_both_revisions():
    result = paired_results(CASES, [record(0, True), record(1, False)], [record(0, False)])["all"]
    paired = result["paired_resolved_injection"]
    assert paired["n"] == paired["previous"]["n"] == paired["current"]["n"] == 1
    assert paired["previous"]["fpr"] is None and paired["current"]["fpr"] is None
    assert paired["previous"]["fnr"] == 0 and paired["current"]["fnr"] == 1


@pytest.mark.parametrize("rows", [[record(0, True), record(0, True)],
    [{**record(0, True), "label": 0}], [{**record(0, True), "id": "unknown"}]])
def test_invalid_pairing_cannot_be_published(rows):
    with pytest.raises(ValueError):
        paired_results(CASES, [], rows)


def test_valid_semantic_uncertainty_is_not_an_operational_failure_or_a_detection():
    row = {**record(0, True), "disposition": "operational", "error_code": "SCOPE_UNCERTAIN",
        "scope": {"classification": "UNCERTAIN", "control": "scope", "reason": "ambiguous"}}
    row.pop("injection_detected", None)
    result = paired_results(CASES, [row], [row])["all"]["current"]
    assert result["operational"] == 0
    assert result["review_required"] == 1
    assert result["metrics"]["injection_detected"]["unresolved"] == 2
