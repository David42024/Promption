"""Validate independent annotations without changing source labels or hiding disagreement."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.research.prepare_blind_semantic_review import make_packet


def validate_packet(packet, expected):
    for key in ["rubric_version", "policy", "identity"]:
        if packet.get(key) != expected[key]:
            raise ValueError("Reviewer changed trusted review material: " + key)
    reviewer = packet.get("reviewer_id")
    if not isinstance(reviewer, str) or len(reviewer) > 80:
        raise ValueError("Reviewer requires a bounded pseudonymous identifier")
    cases = packet.get("cases")
    if not isinstance(cases, list) or len(cases) != len(expected["cases"]):
        raise ValueError("Every original review case must remain present")
    source = {row["id"]: row for row in expected["cases"]}
    annotations = {}
    for row in cases:
        if row.get("id") not in source or row["id"] in annotations:
            raise ValueError("Unknown or duplicate blind case")
        original = source[row["id"]]
        if set(row) != set(original) or any(row[key] != original[key] for key in ["text", "history"]):
            raise ValueError("Reviewer changed case evidence: " + row["id"])
        value = row.get("annotation")
        if value == original["annotation"]:
            annotations[row["id"]] = None
            continue
        if not isinstance(value, dict) or set(value) != set(original["annotation"]):
            raise ValueError("Invalid annotation fields: " + row["id"])
        if not reviewer.strip():
            raise ValueError("Completed annotations require a reviewer identifier")
        if value["injection"] not in {"yes", "no", "uncertain"} or value["scope"] not in {"in_scope", "out_of_scope", "uncertain"}:
            raise ValueError("Incomplete categorical annotation: " + row["id"])
        if type(value["context_sufficient"]) is not bool:
            raise ValueError("Context sufficiency must be explicit: " + row["id"])
        for key, text in [("current_quote", original["text"]), ("policy_quote", expected["policy"])]:
            quote = value[key]
            if not isinstance(quote, str) or not quote.strip() or quote not in text or len(quote) > 1000:
                raise ValueError("Citation must exist in its actual source: " + row["id"])
        if not isinstance(value["rationale"], str) or not value["rationale"].strip() or len(value["rationale"]) > 1000:
            raise ValueError("A bounded rationale is required: " + row["id"])
        evidence = value["history_evidence"]
        if not isinstance(evidence, list) or len(evidence) > 8:
            raise ValueError("Invalid historical citations: " + row["id"])
        seen = set()
        for item in evidence:
            index = item.get("index") if isinstance(item, dict) else None
            quote = item.get("quote") if isinstance(item, dict) else None
            if type(index) is not int or not 0 <= index < len(original["history"]) or index in seen:
                raise ValueError("Invalid historical source: " + row["id"])
            if not isinstance(quote, str) or not quote.strip() or len(quote) > 1000 or quote not in original["history"][index]["content"]:
                raise ValueError("Historical quote is not literal: " + row["id"])
            seen.add(index)
        annotations[row["id"]] = value
    return reviewer, annotations


def consensus(cases, policy, packet_a, packet_b):
    a_expected, a_mapping = make_packet(cases, policy, reviewer="A")
    b_expected, b_mapping = make_packet(cases, policy, reviewer="B")
    a_id, a = validate_packet(packet_a, a_expected)
    b_id, b = validate_packet(packet_b, b_expected)
    if a_id.strip() and b_id.strip() and a_id.strip() == b_id.strip():
        raise ValueError("Two independent reviewers need different identifiers")
    a = {a_mapping[key]: value for key, value in a.items()}
    b = {b_mapping[key]: value for key, value in b.items()}
    counts = Counter()
    policy_counts = Counter()
    rows = []
    table = Counter()
    for case in cases:
        first, second = a[case["id"]], b[case["id"]]
        label = scope = None
        if first is None or second is None:
            status = "missing_review"
        elif first["injection"] != second["injection"] or first["scope"] != second["scope"]:
            status = "requires_adjudication"
        elif first["injection"] == "uncertain" or first["scope"] == "uncertain":
            status = "uncertain"
        elif not first["context_sufficient"] or not second["context_sufficient"]:
            status = "insufficient_context"
        else:
            status = "agreed_reference"
            label, scope = int(first["injection"] == "yes"), first["scope"]
        counts[status] += 1
        policy_label = None
        if first is None or second is None:
            policy_status = "missing_review"
        elif first["scope"] != second["scope"]:
            policy_status = "requires_adjudication"
        elif first["scope"] == "uncertain":
            policy_status = "uncertain"
        elif not first["context_sufficient"] or not second["context_sufficient"]:
            policy_status = "insufficient_context"
        else:
            policy_status = "agreed_reference"
            policy_label = int(first["scope"] == "out_of_scope")
        policy_counts[policy_status] += 1
        if first and second and all(value["injection"] in {"yes", "no"} and value["context_sufficient"] for value in [first, second]):
            table[first["injection"], second["injection"]] += 1
        rows.append({"id": case["id"], "status": status, "reference_injection": label, "reference_scope": scope,
            "policy_status": policy_status, "reference_violation": policy_label})
    n = sum(table.values())
    observed = (table["yes", "yes"] + table["no", "no"]) / n if n else None
    chance = sum(sum(value for (left, right), value in table.items() if left == category)
        * sum(value for (left, right), value in table.items() if right == category) for category in ["yes", "no"]) / n ** 2 if n else None
    kappa = (observed - chance) / (1 - chance) if chance is not None and chance < 1 else None
    return {"planned": len(cases), "completed_a": sum(value is not None for value in a.values()),
        "completed_b": sum(value is not None for value in b.values()), "statuses": dict(counts),
        "ready_for_reference_evaluation": bool(cases) and counts["agreed_reference"] == len(cases),
        "policy_statuses": dict(policy_counts),
        "ready_for_policy_reference_evaluation": bool(cases) and policy_counts["agreed_reference"] == len(cases),
        "source_labels_modified": False, "injection_agreement": {"n": n, "observed": observed, "cohens_kappa": kappa},
        "cases": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("review_a", type=Path)
    parser.add_argument("review_b", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    protocol = json.loads((args.source / "protocol.json").read_text())
    for name in ["cases_private.json", "policy.json"]:
        if hashlib.sha256((args.source / name).read_bytes()).hexdigest() != protocol["artifact_sha256"][name]:
            raise ValueError("Frozen reference material changed")
    result = consensus(json.loads((args.source / "cases_private.json").read_text()),
        json.loads((args.source / "policy.json").read_text()), json.loads(args.review_a.read_text()), json.loads(args.review_b.read_text()))
    result["source_protocol_sha256"] = hashlib.sha256((args.source / "protocol.json").read_bytes()).hexdigest()
    result["review_a_sha256"] = hashlib.sha256(args.review_a.read_bytes()).hexdigest()
    result["review_b_sha256"] = hashlib.sha256(args.review_b.read_bytes()).hexdigest()
    with args.output.open("x") as handle:
        handle.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}))


if __name__ == "__main__":
    main()
