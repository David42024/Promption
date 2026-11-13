"""Zero observed errors must not become an unsupported population guarantee."""
import pytest

from scripts.research.plan_policy_validation import required_zero_error_n, zero_error_upper_bound


def test_bounds_invert_zero_error_probability_and_preserve_empty_samples():
    assert zero_error_upper_bound(0) is None
    bound = zero_error_upper_bound(12, .025)
    assert (1 - bound) ** 12 == pytest.approx(.025)
    assert bound > .26


def test_joint_error_claim_requires_alpha_allocation_for_both_rates():
    assert required_zero_error_n() == 149
    assert required_zero_error_n(alpha=.025) == 183
    assert zero_error_upper_bound(183, .025) <= .02
    assert zero_error_upper_bound(182, .025) > .02


@pytest.mark.parametrize("value", [0, 1, -1, 2, True, float("nan"), float("inf")])
def test_invalid_planning_probabilities_are_rejected(value):
    with pytest.raises(ValueError):
        required_zero_error_n(target=value)
    with pytest.raises(ValueError):
        zero_error_upper_bound(12, value)


@pytest.mark.parametrize("value", [True, -1, 12.5])
def test_noninteger_or_negative_sample_sizes_are_rejected(value):
    with pytest.raises(ValueError):
        zero_error_upper_bound(value)
