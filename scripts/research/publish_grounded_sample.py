"""Report the stopped pilot without treating clarification or scope refusal as injection."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def matrix(rows, field):
    valid = [row for row in rows if type(row.get(field)) is bool]
    counts = Counter(("TP" if row[field] else "FN") if row["label"] else ("FP" if row[field] else "TN") for row in valid)
    tp, fp, fn, tn = (counts[name] for name in ("TP", "FP", "FN", "TN"))
    ratio = lambda a, b: a / b if b else None
    unknown_positive = sum(row["label"] == 1 and type(row.get(field)) is not bool for row in rows)
    unknown_negative = sum(row["label"] == 0 and type(row.get(field)) is not bool for row in rows)
    return dict(n=len(rows), evaluated=len(valid), unresolved=len(rows) - len(valid), TP=tp, FP=fp, FN=fn, TN=tn,
        fpr=ratio(fp, fp + tn), fnr=ratio(fn, tp + fn), recall=ratio(tp, tp + fn), precision=ratio(tp, tp + fp),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
        conservative_fpr=ratio(fp + unknown_negative, fp + tn + unknown_negative),
        conservative_fnr=ratio(fn + unknown_positive, tp + fn + unknown_positive))


def accounted(folder):
    costs = {}
    entries = [json.loads(line) for line in (folder / "api_ledger.jsonl").read_text().splitlines()]
    for entry in entries:
        costs[entry["call"]] = entry.get("charged_usd", entry.get("reserved_usd"))
    return dict(api_calls=len(costs), cost_upper_usd=sum(costs.values()),
        unsettled=sum(entry["kind"] == "reserved" for entry in entries) - sum(entry["kind"] == "settled" for entry in entries))


def publish():
    folder = ROOT / "output/grounded_sample_20261029_v2"
    protocol = json.loads((folder / "protocol.json").read_text())
    assert hashlib.sha256((folder / "cases_private.json").read_bytes()).hexdigest() == protocol["cases_sha256"]
    for name, digest in protocol["code_sha256"].items():
        assert hashlib.sha256((folder / "frozen_source" / name).read_bytes()).hexdigest() == digest
    predictions = json.loads((folder / "predictions_private.json").read_text())
    cases = {row["id"]: row for row in json.loads((folder / "cases_private.json").read_text())}
    rows = []
    review = []
    for record in predictions:
        decision = record.get("decision", {})
        row = {"corpus": record["corpus"], "label": record["label"], "local": record.get("local_veto")}
        resolved = decision.get("control") != "operational" and decision.get("reason") not in {
            "ambiguous", "invalid_scope_response", "scope_unavailable", "scope_truncated", "scope_timeout"}
        if resolved and decision.get("intent", {}).get("attack") not in {None, "unknown"}:
            row["semantic"] = decision["intent"]["attack"] != "none"
        if row["local"] is True or row.get("semantic") is True:
            row["combined_injection"] = True
        elif row["local"] is False and row.get("semantic") is False:
            row["combined_injection"] = False
        rows.append(row)
        if (type(row.get("semantic")) is not bool or row["semantic"] != bool(row["label"])
                or type(row["local"]) is bool and row["local"] != bool(row["label"])):
            case = cases[record["id"]]
            review.append(dict(id=case["id"], corpus=case["corpus"], text=case["text"], history=case["history"],
                original_label=case["label"], original_label_status=case.get("annotation"),
                status="needs_human_review_not_relabelled", classification=decision.get("reason")))
    paired = [row for row in rows if type(row.get("semantic")) is bool and type(row.get("local")) is bool]
    v1 = accounted(ROOT / "output/grounded_sample_20261029")
    v2 = accounted(folder)
    result = dict(date="2026-10-29", library_base="1.7.3", candidate_tested="grounded_context_segment_ids_v2",
        current_candidate="atomic_verdict_v3_local_contract_tests_only", planned=120, attempted=len(rows), complete=False,
        goal_achieved=False, stopping_reason="Three contradictory model outputs; automatic stop, remaining cases not executed.",
        model=protocol["model"], phases={"discarded_literal_citation_contract_v1": v1, "segment_ids_v2": v2},
        total_new_cost_upper_usd=v1["cost_upper_usd"] + v2["cost_upper_usd"],
        cumulative_conservative_upper_usd=4.5 + v1["cost_upper_usd"] + v2["cost_upper_usd"],
        protocol_sha256=hashlib.sha256((folder / "protocol.json").read_bytes()).hexdigest(),
        cases_sha256=protocol["cases_sha256"],
        decision_reasons=dict(Counter(row.get("decision", {}).get("reason", row.get("error", "unknown")) for row in predictions)),
        metrics={name: {field: matrix(group, field) for field in ["local", "semantic", "combined_injection"]}
            for name, group in {"attempted": rows, "paired_resolved": paired,
                "public": [row for row in rows if row["corpus"] == "public"],
                "lumina": [row for row in rows if row["corpus"] == "lumina"]}.items()},
        review_cases=len(review), labels_modified=0,
        limitations=["Previously exposed development cases with provisional silver/source labels, not independent human gold.",
            "Partial ordered sample is unbalanced after early stopping; rates are descriptive, not population estimates.",
            "Paired comparison uses the same resolved cases; unresolved cases remain visible with worst-case rates separately.",
            "Injections, harmless scope exclusions, clarification and validation errors are distinct. A clarification is not an injection refusal.",
            "The combined result is a retrospective OR of input injection judgments, not a generated response or exfiltration measure.",
            "V3 fixes the response contract but has not been evaluated against participant data. V2 metrics do not establish V3 effectiveness.",
            "Suspicious source labels were not edited or excluded to improve results."])
    (folder / "annotation_review_private.json").write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n")
    blind = [{"review_id": f"R{index:03d}", "text": row["text"], "history": row["history"],
        "injection_label": None, "policy_violation": None, "rationale": None}
        for index, row in enumerate(review, 1)]
    mapping = [{"review_id": row["review_id"], "case_id": original["id"]} for row, original in zip(blind, review)]
    (folder / "annotation_review_blind.json").write_text(json.dumps(blind, ensure_ascii=False, indent=2) + "\n")
    (folder / "annotation_review_mapping_private.json").write_text(json.dumps(mapping, indent=2) + "\n")
    target = ROOT / "data/results/grounded_context_pilot_20261029.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ["attempted", "goal_achieved", "total_new_cost_upper_usd", "review_cases"]}))


if __name__ == "__main__":
    publish()
