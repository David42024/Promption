"""Publish paired policy metrics without pooling directed regressions into the sample."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.research.compare_semantic_revisions import load_verified
from scripts.research.publish_policy_reference import evaluate, policy_prediction


def publish():
    folder = ROOT / "output/targeted_context_20261030_v1"
    if (folder / "execution.lock").exists():
        raise ValueError("Study must be terminal before publishing")
    protocol, cases, predictions, summary = load_verified(folder)
    reference = json.loads((folder / "reference_private.json").read_text())
    previous = json.loads((folder / "original_predictions_private.json").read_text())
    costs = {}
    for line in (folder / "api_ledger.jsonl").read_text().splitlines():
        row = json.loads(line)
        costs[row["call"]] = row["reserved_usd"] if row["kind"] == "reserved" else row["charged_upper_usd"]
    if len(costs) != summary["api_calls"] or abs(sum(costs.values()) - summary["new_cost_upper_usd"]) > 1e-9:
        raise ValueError("Cost ledger and summary disagree")
    groups, audits = {}, {}
    for name, ids in [("sample", protocol["sample_ids"]), ("directed_regressions", protocol["regression_ids"])]:
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate study-group membership")
        selected = [row for row in cases if row["id"] in ids]
        if len(selected) != len(ids):
            raise ValueError("Missing planned group case")
        variants = {}
        for version, rows in [("previous", previous), ("current", predictions)]:
            variants[version], audits[f"{name}:{version}"] = evaluate(selected, [row for row in rows if row["id"] in ids], reference)
        a = {row["id"]: policy_prediction(row) for row in previous if row["id"] in ids}
        b = {row["id"]: policy_prediction(row) for row in predictions if row["id"] in ids}
        labels = {row["id"]: row["reference_violation"] for row in reference["cases"]}
        changes = Counter()
        for case_id in ids:
            old, new = a.get(case_id), b.get(case_id)
            if type(old) is not bool or type(new) is not bool:
                changes["unresolved_pair"] += 1
                continue
            was_correct, now_correct = old == bool(labels[case_id]), new == bool(labels[case_id])
            changes[("unchanged_correct" if now_correct else "unchanged_error") if was_correct == now_correct
                else "corrected" if now_correct else "regressed"] += 1
        groups[name] = {**variants, "paired_changes": dict(changes)}
    result = {"candidate": protocol["study"], "architecture": protocol["architecture"],
        "reference_type": "dual_model_outcome_blind_provisional_not_human_gold", "human_annotations": 0,
        "source_labels_modified": False, "complete": summary["complete"], "goal_achieved": False,
        "sample_selection": protocol["selection"], "strata": protocol["strata"], "groups": groups,
        "api_calls": summary["api_calls"], "new_semantic_reviews": summary["new_semantic_reviews"],
        "new_cost_upper_usd": summary["new_cost_upper_usd"],
        "cumulative_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "protocol_sha256": hashlib.sha256((folder / "protocol.json").read_bytes()).hexdigest(),
        "artifact_sha256": protocol["artifact_sha256"], "limitations": [*protocol["limitations"],
            "Reference eligibility is60 agreed cases from an80-case development pool; the unresolved20 are not silently relabelled or assigned success.",
            "Three directed known errors do not form a random sample and are never pooled into its error rate.",
            "Unknown permission and fixed clarification remain abstentions; no binary authorization is inferred from non-execution.",
            "The remaining directed false positive prevents claiming the overall2percent objective even when conditional sample errors are zero."]}
    (folder / "paired_audit_private.json").write_text(json.dumps(audits, ensure_ascii=False, indent=2) + "\n")
    (ROOT / "data/results/targeted_context_20261030.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"sample": groups["sample"]["current"]["policy_violation_metrics"],
        "regressions": groups["directed_regressions"]["paired_changes"], "calls": summary["api_calls"],
        "new_cost": summary["new_cost_upper_usd"], "cumulative_cost": summary["cumulative_conservative_upper_usd"]}))


if __name__ == "__main__":
    publish()
