"""Retain the pilot ledger and prepare only the controls stopped by reservation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.research.compare_semantic_revisions import load_verified


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    source = ROOT / "output/authorization_readiness_20261031_pilot"
    target = ROOT / "output/authorization_readiness_20261031_pilot_resume"
    if target.exists() or (source / "execution.lock").exists():
        raise ValueError("Expected a terminal pilot and a fresh destination")
    protocol, cases, predictions, summary = load_verified(source)
    by_id = {row["id"]: row for row in predictions}
    if not summary["stopped"] or summary["complete"] or set(row["id"] for row in cases) - set(by_id) != {"SCOPE_PRIVATE_REFERENCE"}:
        raise ValueError("Unexpected pilot stop")
    rejected = [row for row in predictions if row["disposition"] == "operational"]
    if len(rejected) != 1 or rejected[0]["id"] != "SCOPE_MISSING_REFERENCE" or rejected[0]["primary_scope"]["reason"] != "missing_information":
        raise ValueError("Only the interrupted control is eligible")
    permitted_changes = {"scripts/research/run_authorization_readiness_study.mjs", "scripts/research/prepare_authorization_readiness_study.py"}
    changed = {name for name, expected in protocol["code_sha256"].items() if digest(ROOT / name) != expected}
    if changed != permitted_changes:
        raise ValueError("Classifier changed while resuming")
    read = lambda name: json.loads((source / name).read_text())
    cache = read("replay_cache_private.json")
    ledger = [json.loads(line) for line in (source / "api_ledger.jsonl").read_text().splitlines()]
    reserved = {row["call"]: row for row in ledger if row["kind"] == "reserved"}
    settled = {row["call"]: row for row in ledger if row["kind"] == "settled"}
    if set(reserved) != set(settled) or len(reserved) != summary["api_calls"] or abs(sum(row["charged_upper_usd"] for row in settled.values()) - summary["new_cost_upper_usd"]) > 1e-9:
        raise ValueError("Unsettled or inconsistent prior spend")
    for call, row in reserved.items():
        request_path = source / "requests" / f"{call}.json"
        request, response = json.loads(request_path.read_text()), read(f"api_responses/{call}.json")
        if (digest(request_path) != row["request_sha256"] or response["status"] != "completed"
                or response["model"] not in protocol["allowed_response_models"][request["model"]]):
            raise ValueError("Unverified prior response")
        cache[row["request_sha256"]] = response
    shutil.copytree(source, target)
    (target / "summary.json").unlink()
    (target / "replay_cache_private.json").write_text(json.dumps(cache, ensure_ascii=False) + "\n")
    (target / "predictions_private.json").write_text(json.dumps([row for row in predictions if row["id"] != "SCOPE_MISSING_REFERENCE"], ensure_ascii=False) + "\n")
    files = set(protocol["code_sha256"]) | {"scripts/research/finish_readiness_pilot.py"}
    amended = {**protocol, "study": "authorization_readiness_pilot_resume_v1", "concurrency": 1,
        "previous_protocol_sha256": digest(source / "protocol.json"), "inherited_calls": len(reserved),
        "amendment": "Only two pending synthetic controls; one prior primary response replayed by exact request hash. Existing paid requests, complete decisions and budget retained. Serial reservation avoids transient overlap. No classifier or criteria changes."}
    amended["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    amended["artifact_sha256"] = {name: digest(target / name) for name in protocol["artifact_sha256"]}
    for name in files:
        destination = target / "frozen_source" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    (target / "protocol.json").write_text(json.dumps(amended, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"retained_results": 34, "pending_controls": 2, "retained_api_calls": len(reserved), "same_budget_usd": protocol["budget_usd"]}))


if __name__ == "__main__":
    prepare()
