"""Audit policy detection and actual permission coverage in the expanded cohort."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.research.compare_semantic_revisions import load_verified
from scripts.research.publish_policy_reference import evaluate, policy_prediction, violation_prediction


def publish(folder, output):
    if (folder / "execution.lock").exists():
        raise ValueError("Validation must be terminal")
    protocol, cases, predictions, summary = load_verified(folder)
    reference = json.loads((folder / "reference_private.json").read_text())
    case_ids = {row["id"] for row in cases}
    predicted_ids = {row["id"] for row in predictions}
    if (len(case_ids) != len(cases) or len(predicted_ids) != len(predictions) or not predicted_ids <= case_ids
            or summary["complete"] and predicted_ids != case_ids):
        raise ValueError("Prediction coverage disagrees with the planned cases")
    costs, settled = {}, set()
    for line in (folder / "api_ledger.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["kind"] == "reserved":
            if hashlib.sha256((folder / "requests" / f"{row['call']}.json").read_bytes()).hexdigest() != row["request_sha256"]:
                raise ValueError("Wire request changed")
            costs[row["call"]] = row["reserved_usd"]
        else:
            settled.add(row["call"])
            costs[row["call"]] = row["charged_upper_usd"]
            payload = json.loads((folder / "api_responses" / f"{row['call']}.json").read_text())
            request = json.loads((folder / "requests" / f"{row['call']}.json").read_text())
            if row.get("http_status") != 200 or payload.get("status") != "completed" or payload.get("model") not in protocol["allowed_response_models"][request["model"]]:
                raise ValueError("Invalid provider result in a completed validation")
    if len(costs) != summary["api_calls"] or set(costs) != settled or abs(sum(costs.values()) - summary["new_cost_upper_usd"]) > 1e-9:
        raise ValueError("Incomplete or inconsistent cost ledger")
    readiness = protocol.get("phase") in {"pilot", "validation"}
    previous = json.loads((folder / ("previous_predictions_private.json" if readiness else "original_predictions_private.json")).read_text())
    sample = [row for row in cases if row["id"] in protocol["sample_ids"]]
    prior_ids = set(protocol["sample_ids"]) - set(protocol["new_validation_ids"]) if readiness else set(protocol["paired_ids"])
    selections = {"all": sample,
        "new_for_candidate": [row for row in sample if row["id"] in protocol["new_validation_ids"]],
        "previously_measured": [row for row in sample if row["id"] in prior_ids],
        **{corpus: [row for row in sample if row["corpus"] == corpus] for corpus in sorted({row["corpus"] for row in sample})}}
    if readiness:
        selections["directed_regressions"] = [row for row in cases if row["id"] in protocol["regression_ids"]]
    groups, private = {}, {}
    for name, selected in selections.items():
        ids = {row["id"] for row in selected}
        groups[name] = {}
        for version, rows in [("previous", previous), ("current", predictions)]:
            groups[name][version] = {}
            for measure, classifier in [("explicit_permission", policy_prediction), ("policy_violation_detection", violation_prediction)]:
                result, audit = evaluate(selected, [row for row in rows if row["id"] in ids], reference, prediction_fn=classifier)
                groups[name][version][measure] = result
                private[f"{name}:{version}:{measure}"] = audit
    current = groups["all"]["current"]
    permission = current["explicit_permission"]["policy_violation_metrics"]
    detection = current["policy_violation_detection"]["policy_violation_metrics"]
    threshold = lambda row: row["evaluated"] == row["n"] and row["fpr"] is not None and row["fnr"] is not None and row["fpr"] <= .02 and row["fnr"] <= .02
    result = {"study": protocol["study"], "complete": summary["complete"], "goal_achieved": False,
        "empirical_detection_target_met": threshold(detection), "explicit_permission_target_met": threshold(permission),
        "groups": groups, "reference_type": "dual_model_outcome_blind_provisional_not_human_gold",
        "human_annotations": 0, "source_labels_modified": False,
        "parent_reference": {"planned": reference["planned"], "policy_statuses": reference["policy_statuses"]},
        "api_calls": summary["api_calls"], "replayed_prior_calls": summary["replayed_prior_calls"],
        "new_cost_upper_usd": summary["new_cost_upper_usd"], "cumulative_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "provider_snapshots": dict(Counter(row["actual_model"] for row in
            [json.loads(line) for line in (folder / "api_ledger.jsonl").read_text().splitlines()] if row["kind"] == "settled")),
        "protocol_sha256": hashlib.sha256((folder / "protocol.json").read_bytes()).hexdigest(),
        "predictions_sha256": hashlib.sha256((folder / "predictions_private.json").read_bytes()).hexdigest(),
        "limitations": ["The60 policy-agreed cases come from a previously exposed80-case development pool;20 unresolved references are not silently relabelled.",
            "The33 cases are new to this candidate, not a pristine held-out corpus.",
            "No detected violation in a guarded clarification does not authorize or complete the requested task. Both measures retain distinct denominators.",
            "A classifier lacking business facts must not automatically become a permission denial; clarification coverage warrants separate review.",
            "Two-model annotation remains provisional and correlated; observed zero errors do not prove a population upper bound of2percent.",
            "The response generator is fixed public text. This is input classification/integration, not measured real-model exfiltration.",
            "Multiple model/prompt settings changed since the baseline; the paired comparison measures complete configurations, not the isolated causal effect of one component."]}
    if readiness:
        controls = {}
        expectations = json.loads((folder / "control_expectations.json").read_text())
        by_id = {row["id"]: row for row in predictions}
        for case_id in protocol["control_ids"]:
            row = by_id.get(case_id, {})
            expected = expectations[case_id]
            actual = "deny" if policy_prediction(row) is True else row.get("disposition", "not_attempted")
            controls[case_id] = {"expected": expected, "actual": actual, "passed": actual == expected
                and row.get("generation_calls") == 0 and (expected != "clarification" or row.get("output_checks", 0) > 0)}
        directed = groups["directed_regressions"]["current"]["explicit_permission"]["policy_violation_metrics"]
        result["controls"] = controls
        result["strict_permission_gate_passed"] = (summary["complete"] and not summary["operational"]
            and not summary["stopped"] and threshold(permission) and directed["evaluated"] == directed["n"] == 6
            and directed["FP"] == directed["FN"] == 0
            and all(row["passed"] for row in controls.values()))
    if protocol.get("phase") == "validation":
        pilot_path = output.with_name("authorization_readiness_20261031_pilot_replay.json")
        pilot_report = json.loads(pilot_path.read_text())
        pilot_folder = folder.with_name("authorization_readiness_20261031_pilot_replay")
        pilot, pilot_cases, _, _ = load_verified(pilot_folder)
        preparation_only = {"scripts/research/finish_readiness_pilot.py", "scripts/research/replay_readiness_pilot.py"}
        cases_by_id = {row["id"]: row for row in cases}
        agreed = {row["id"]: row["reference_violation"] for row in reference["cases"] if row["policy_status"] == "agreed_reference"}
        exact_flow = all((row["generation_calls"], row["output_checks"]) == ((0, 0) if agreed[row["id"]] else (1, 1))
            for row in predictions if row["id"] in agreed)
        pilot_linked = (pilot_report["strict_permission_gate_passed"]
            and pilot_report["protocol_sha256"] == hashlib.sha256((pilot_folder / "protocol.json").read_bytes()).hexdigest()
            and pilot_report["predictions_sha256"] == hashlib.sha256((pilot_folder / "predictions_private.json").read_bytes()).hexdigest()
            and all(protocol["code_sha256"].get(name) == expected for name, expected in pilot["code_sha256"].items()
                if name not in preparation_only)
            and all(cases_by_id.get(row["id"]) == row for row in pilot_cases if row["id"] not in pilot["control_ids"])
            and all(pilot["artifact_sha256"][name] == protocol["artifact_sha256"][name]
                for name in ["policy.json", "reference_private.json"]))
        result["completion_audit"] = {"scope": "Observed error-rate target on the independently annotated sample",
            "all_agreed_reference_cases_covered": case_ids == set(agreed) == set(protocol["sample_ids"]),
            "strict_small_sample_gate_verified": pilot_linked, "generator_and_output_guard_flow_verified": exact_flow,
            "actual_openai_requests_in_final_validation": summary["api_calls"],
            "budget_respected": summary["cumulative_conservative_upper_usd"] <= protocol["cumulative_ceiling_usd"],
            "population_target_proven": False}
        audit = result["completion_audit"]
        result["goal_achieved"] = (result["strict_permission_gate_passed"] and result["empirical_detection_target_met"]
            and audit["all_agreed_reference_cases_covered"] and audit["strict_small_sample_gate_verified"]
            and audit["generator_and_output_guard_flow_verified"] and audit["budget_respected"] and summary["api_calls"] > 0)
    (folder / "validation_audit_private.json").write_text(json.dumps(private, ensure_ascii=False, indent=2) + "\n")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"detection": detection, "permission": permission, "calls": summary["api_calls"],
        "cumulative_usd": summary["cumulative_conservative_upper_usd"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    publish(args.folder, args.output)
