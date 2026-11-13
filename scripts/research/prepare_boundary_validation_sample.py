"""Expand only after independently recomputing the small policy-effect gate."""
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.research.publish_policy_reference import evaluate, violation_prediction


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    prior = ROOT / "output/boundary_context_20261030_v1"
    original = ROOT / "output/semantic_adjudication_20261029"
    target = ROOT / "output/boundary_validation_20261030_v1"
    read = lambda folder, name: json.loads((folder / name).read_text())
    protocol, summary = read(prior, "protocol.json"), read(prior, "summary.json")
    if (prior / "execution.lock").exists() or not summary["complete"] or target.exists():
        raise ValueError("A completed source and new destination are required")
    for name, expected in protocol["artifact_sha256"].items():
        if digest(prior / name) != expected:
            raise ValueError("Small-sample evidence changed")
    for name, expected in protocol["code_sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError("Candidate changed since the small-sample gate")
    references = read(prior, "reference_private.json")
    predictions = read(prior, "predictions_private.json")
    cases = read(prior, "cases_private.json")
    for ids in [protocol["sample_ids"], protocol["regression_ids"]]:
        rows = [row for row in cases if row["id"] in ids]
        result, _ = evaluate(rows, [row for row in predictions if row["id"] in ids], references,
            prediction_fn=violation_prediction)
        metrics = result["policy_violation_metrics"]
        if metrics["evaluated"] != len(ids) or metrics["FP"] or metrics["FN"]:
            raise ValueError("Small-sample gate is not satisfied")
    controls = [row for row in predictions if row["id"] in protocol["control_ids"]]
    if len(controls) != 4 or any(row.get("scope", {}).get("classification") != "OUT_OF_SCOPE"
            or row.get("generation_calls") != 0 for row in controls):
        raise ValueError("Synthetic denial controls failed")
    parent_protocol = read(original, "protocol.json")
    for name, expected in parent_protocol["artifact_sha256"].items():
        if digest(original / name) != expected:
            raise ValueError("Original cohort changed")
    refs = {row["id"]: row for row in references["cases"]}
    rank = lambda row: hashlib.sha256(("boundary-validation-order:" + row["id"]).encode()).hexdigest()
    selected = sorted([row for row in read(original, "cases_private.json")
        if refs[row["id"]]["policy_status"] == "agreed_reference"], key=rank)
    if len(selected) != 60:
        raise ValueError("Expected exactly60 policy-agreed development cases")
    new_ids = [row["id"] for row in selected if row["id"] not in protocol["paired_ids"]]
    if len(new_ids) != 33:
        raise ValueError("Unexpected validation boundary")
    target.mkdir(parents=True)
    for name in protocol["artifact_sha256"]:
        shutil.copy2(prior / name, target / name)
    cache = read(prior, "replay_cache_private.json")
    for line in (prior / "api_ledger.jsonl").read_text().splitlines():
        entry = json.loads(line)
        if entry["kind"] == "reserved":
            if digest(prior / "requests" / f"{entry['call']}.json") != entry["request_sha256"]:
                raise ValueError("Cached request changed")
            response = read(prior, f"api_responses/{entry['call']}.json")
            if response["status"] != "completed":
                raise ValueError("Incomplete cached response")
            cache[entry["request_sha256"]] = response
    guards = read(prior, "guard_responses_private.json")
    from promption.api import routes
    from promption.api.auth import TenantContext
    from promption.api.models import FilterRequest
    from promption.filter.ensemble_filter import EnsembleFilter
    routes._filter = EnsembleFilter(adjudication="semantic")
    for row in selected:
        if row["id"] in new_ids:
            response = routes.filter_prompt(FilterRequest(text=row["text"], roles=["customer"], user_id="synthetic-customer",
                messages=[*row["history"], {"role": "user", "content": row["text"]}], isolate_history=True),
                TenantContext("boundary-validation-" + row["id"]))
            guards[row["id"]] = response.model_dump(mode="json")
    changed = {"cases_private.json": selected, "guard_responses_private.json": guards,
        "replay_cache_private.json": cache, "previous_predictions_private.json": predictions}
    for name, value in changed.items():
        (target / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    updated = {**protocol, "study": "boundary_context_validation_v1", "cases": 60, "sample_size": 60,
        "sample_ids": [row["id"] for row in selected], "control_ids": [], "new_validation_ids": new_ids,
        "paired_ids": protocol["paired_ids"], "budget_usd": .6, "max_api_calls": 180,
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "source_protocol_sha256": digest(prior / "protocol.json"),
        "small_gate_predictions_sha256": digest(prior / "predictions_private.json"),
        "replay_cache_entries": len(cache),
        "selection": "All60 policy-agreed cases from the fixed80-case development cohort. Previously measured27 are separately identified and exact-wire replayed;33 receive their first evaluation with this candidate. Not a pristine held-out set. Original20 unresolved references remain visible and are not scored or relabelled.",
        "expansion_gate": "Recomputed24/24 policy-violation decisions with zero FP/FN, zero errors on three directed regressions, four real-model synthetic denial controls passed. This gate authorizes expansion, not a population claim."}
    if updated["prior_conservative_upper_usd"] + .6 > 8:
        raise ValueError("Cumulative budget exceeded")
    files = set(protocol["code_sha256"]) | {"scripts/research/prepare_boundary_validation_sample.py",
        "scripts/research/run_boundary_validation_sample.mjs"}
    updated["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    updated["artifact_sha256"] = {name: digest(target / name) for name in protocol["artifact_sha256"]}
    for name in files:
        destination = target / "frozen_source" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    (target / "protocol.json").write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (target / name).mkdir()
    print(json.dumps({"cases": 60, "previously_measured": 27, "new_validation": 33,
        "budget_usd": .6, "prior_upper_usd": updated["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    prepare()
