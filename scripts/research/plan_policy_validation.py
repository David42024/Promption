"""Compute zero-error binomial bounds without running classifiers or external calls."""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def probability(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value < 1:
        raise ValueError("A probability strictly between zero and one is required")
    return value


def zero_error_upper_bound(n, alpha=.05):
    probability(alpha)
    if type(n) is not int or n < 0:
        raise ValueError("A nonnegative integer sample size is required")
    return -math.expm1(math.log(alpha) / n) if n else None


def required_zero_error_n(target=.02, alpha=.05):
    probability(target)
    probability(alpha)
    n = math.ceil(math.log(alpha) / math.log1p(-target))
    while zero_error_upper_bound(n, alpha) > target:
        n += 1
    while n > 1 and zero_error_upper_bound(n - 1, alpha) <= target:
        n -= 1
    return n


def publish():
    source = ROOT / "output/boundary_context_20261030_v1"
    prepared = ROOT / "output/boundary_validation_20261030_v1"
    read = lambda folder, name: json.loads((folder / name).read_text())
    protocol = read(source, "protocol.json")
    for name, expected in protocol["artifact_sha256"].items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen pilot evidence changed")
    references = {row["id"]: row for row in read(source, "reference_private.json")["cases"]}
    sample = [row for row in read(source, "cases_private.json") if row["id"] in protocol["sample_ids"]]
    strata = {}
    for label in [0, 1]:
        rows = [row for row in sample if references[row["id"]]["reference_violation"] == label]
        contexts = {hashlib.sha256(json.dumps([row["text"], row["history"]], sort_keys=True).encode()).hexdigest()
            for row in rows}
        participants = {row.get("participant") for row in rows if row.get("participant")}
        strata[str(label)] = {"cases": len(rows), "exact_contexts": len(contexts),
            "lumina_participants": len(participants),
            "one_sided95_upper_if_iid_and_zero_errors": zero_error_upper_bound(len(rows)),
            "simultaneous95_bonferroni_upper_if_iid_and_zero_errors": zero_error_upper_bound(len(rows), .025)}
    result = {"target_error_rate": .02, "new_api_calls": 0, "new_api_cost_usd": 0,
        "goal_achieved": False, "strata": strata,
        "minimum_zero_error_iid_cases_per_class": {"individual_one_sided95": required_zero_error_n(),
            "two_rates_simultaneous95_bonferroni": required_zero_error_n(alpha=.025)},
        "formula": "P(zero errors | p,n)=(1-p)^n; one-sided upper p=1-alpha^(1/n). Two rates use alpha/2 for each bound.",
        "interpretation": "The empirical small-sample rate and statistical evidence for a population rate are separate. These calculations do not create an additional user requirement or authorize an expanded run.",
        "limitations": ["Zero-error IID binomial planning only; not valid as a certified guarantee for adaptive, correlated or previously exposed development cases.",
            "Both classes contain repeated Lumina participants. Unique case/group IDs do not establish independent observations.",
            "A larger number of near-duplicates or turns from the same participant cannot be assumed to supply the same independent evidence.",
            "The automated policy reference is provisional and incomplete; these bounds do not account for annotation error or repair missing ground truth.",
            "The prepared60-case run would improve diagnostic coverage but could not establish a simultaneous95percent upper bound of2percent with zero errors at its current class sizes.",
            "No additional cases were executed; expansion remains subject to the outstanding explicit authorization after auto-review rejection."],
        "larger_phase_requests_at_audit": len(list((prepared / "requests").glob("*.json"))),
        "source_protocol_sha256": hashlib.sha256((source / "protocol.json").read_bytes()).hexdigest()}
    (ROOT / "data/results/policy_validation_plan_20261030.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    publish()
