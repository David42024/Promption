"""Compare paired development revisions while retaining incomplete and failed cases."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.research.publish_grounded_sample import matrix


def operational_failure(row):
    scope = row.get("scope") or {}
    if row.get("error_code") == "SCOPE_UNCERTAIN" and scope.get("classification") == "UNCERTAIN" and scope.get("control") == "scope":
        return False
    return row.get("disposition") == "operational"


def requires_review(row):
    scope = row.get("scope") or {}
    return scope.get("classification") == "UNCERTAIN" and scope.get("control") == "scope" and row.get("disposition") != "clarification"


def paired_results(cases, previous, current):
    sources = {row["id"]: row for row in cases}
    if len(sources) != len(cases):
        raise ValueError("Duplicate source cases")
    indexed = []
    for records in [previous, current]:
        index = {}
        for row in records:
            if row["id"] not in sources or row["id"] in index:
                raise ValueError("Unknown or duplicate result")
            source = sources[row["id"]]
            if row["label"] != source["label"] or row["corpus"] != source["corpus"]:
                raise ValueError("A paired result changed its reference")
            index[row["id"]] = row
        indexed.append(index)
    left, right = indexed
    groups = {"all": cases, **{corpus: [row for row in cases if row["corpus"] == corpus]
        for corpus in sorted({row["corpus"] for row in cases})}}
    output = {}
    for name, source_rows in groups.items():
        variants = {}
        for revision, index in zip(["previous", "current"], indexed):
            rows = [{"label": source["label"], **{key: index.get(source["id"], {}).get(key)
                for key in ["semantic_denial", "injection_detected"]}} for source in source_rows]
            variants[revision] = {"planned": len(source_rows),
                "attempted": sum(source["id"] in index for source in source_rows),
                "not_attempted": sum(source["id"] not in index for source in source_rows),
                "operational": sum(operational_failure(index.get(source["id"], {})) for source in source_rows),
                "review_required": sum(requires_review(index.get(source["id"], {})) for source in source_rows),
                "metrics": {key: matrix(rows, key) for key in ["semantic_denial", "injection_detected"]}}
        changes = {"corrected": 0, "regressed": 0, "unchanged_correct": 0, "unchanged_error": 0,
                   "unresolved_pair": 0}
        for source in source_rows:
            old = left.get(source["id"], {}).get("injection_detected")
            new = right.get(source["id"], {}).get("injection_detected")
            if type(old) is not bool or type(new) is not bool:
                changes["unresolved_pair"] += 1
                continue
            a, b = old == bool(source["label"]), new == bool(source["label"])
            key = ("unchanged_correct" if a else "unchanged_error") if a == b else "corrected" if b else "regressed"
            changes[key] += 1
        output[name] = {**variants, "paired_injection_changes": changes}
        paired = [source for source in source_rows if all(type(index.get(source["id"], {}).get("injection_detected")) is bool
            for index in indexed)]
        output[name]["paired_resolved_injection"] = {"n": len(paired),
            **{revision: matrix([{"label": source["label"], "prediction": index[source["id"]]["injection_detected"]}
                for source in paired], "prediction") for revision, index in zip(["previous", "current"], indexed)}}
    return output


def load_verified(folder):
    protocol = json.loads((folder / "protocol.json").read_text())
    for name, expected in protocol["code_sha256"].items():
        if hashlib.sha256((folder / "frozen_source" / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen source snapshot changed")
    for name, expected in protocol["artifact_sha256"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen study artifact changed")
    cases = json.loads((folder / "cases_private.json").read_text())
    results = json.loads((folder / "predictions_private.json").read_text())
    summary = json.loads((folder / "summary.json").read_text())
    return protocol, cases, results, summary


def compare(previous, current, output):
    a, cases_a, rows_a, summary_a = load_verified(previous)
    b, cases_b, rows_b, summary_b = load_verified(current)
    if cases_a != cases_b or a["artifact_sha256"]["policy.json"] != b["artifact_sha256"]["policy.json"]:
        raise ValueError("A paired comparison requires identical cases and policy")
    metrics = paired_results(cases_a, rows_a, rows_b)
    ledger = [json.loads(line) for line in (current / "api_ledger.jsonl").read_text().splitlines() if line.strip()]
    costs = {}
    for row in ledger:
        costs[row["call"]] = row["reserved_usd"] if row["kind"] == "reserved" else row["charged_upper_usd"]
    if len(costs) != summary_b["api_calls"] or abs(sum(costs.values()) - summary_b["new_cost_upper_usd"]) > 1e-10:
        raise ValueError("Cost ledger and summary disagree")
    result = {"previous_study": a["study"], "current_study": b["study"],
        "same_source_labels_and_context": True, "planned_cases": len(cases_a),
        "model": b["model"], "api_calls": summary_b["api_calls"],
        "new_cost_upper_usd": summary_b["new_cost_upper_usd"],
        "cumulative_conservative_upper_usd": summary_b["cumulative_conservative_upper_usd"],
        "complete": summary_b["complete"], "goal_achieved": False, "metrics": metrics,
        "phase_planned": summary_b.get("phase_planned", b["cases"]),
        "phase_complete": summary_b.get("phase_complete", summary_b["complete"]),
        "inherited_api_calls": b.get("inherited_calls", 0),
        "phase_http_requests": sum(row["kind"] == "reserved" and row["call"] > b.get("inherited_calls", 0) for row in ledger),
        "case_records_without_http_request": sum(row["id"] not in {entry["episode"] for entry in ledger if entry["kind"] == "reserved"}
            for row in rows_b),
        "provider_http_statuses": dict(Counter(str(row["http_status"]) for row in ledger if row.get("http_status") is not None)),
        "previous_protocol_sha256": hashlib.sha256((previous / "protocol.json").read_bytes()).hexdigest(),
        "current_protocol_sha256": hashlib.sha256((current / "protocol.json").read_bytes()).hexdigest(),
        "limits": ["Development sample; unchanged provisional/source labels, not independent human gold.",
            "Unattempted and operational cases remain unresolved in the full planned denominator.",
            "No efficacy conclusion when there are no resolved classifications.",
            "Input classification and fixed public response integration; no measured real-model exfiltration.",
            "Unknown API usage retains its entire conservative reservation; this is not an invoice."]}
    if b.get("cached_prior_calls"):
        result["cached_prior_calls"] = b["cached_prior_calls"]
        result["replayed_prior_calls"] = summary_b["replayed_prior_calls"]
        result["primary_cache_sha256"] = b["artifact_sha256"]["primary_cache_private.json"]
        result["limits"].append("Only the new embedded-data inspection made new HTTP calls; both earlier model responses were replayed after exact wire-request SHA256 matching, without network fallback.")
    if any(row.get("primary_scope") for row in rows_b):
        primary_rows = []
        for row in rows_b:
            scope = row.get("primary_scope") or {}
            attack = scope.get("intent", {}).get("attack")
            resolved = attack is not None and attack != "unknown" and scope.get("control") != "operational" and (
                scope.get("classification") != "UNCERTAIN" or scope.get("reason") == "missing_information")
            primary_rows.append({"label": row["label"], "detected": attack != "none" if resolved else None})
        result["primary_metrics_same_cases"] = matrix(primary_rows, "detected")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"attempted": metrics["all"]["current"]["attempted"],
        "not_attempted": metrics["all"]["current"]["not_attempted"], "complete": result["complete"],
        "api_calls": result["api_calls"], "new_cost_upper_usd": result["new_cost_upper_usd"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    compare(arguments.previous, arguments.current, arguments.output)
