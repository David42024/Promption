"""Check the local missing-reference path without new provider calls."""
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
    source = ROOT / "output/authorization_readiness_20261031_pilot_resume"
    target = ROOT / "output/authorization_readiness_20261031_pilot_replay"
    protocol, _, rows, summary = load_verified(source)
    failures = [row for row in rows if row["disposition"] == "operational"]
    if (target.exists() or (source / "execution.lock").exists() or not summary["complete"]
            or len(failures) != 1 or failures[0]["id"] != "SCOPE_MISSING_REFERENCE"
            or failures[0]["scope"]["reason"] != "invalid_scope_response"):
        raise ValueError("Unexpected source result")
    expected_changes = {"scripts/research/run_authorization_readiness_study.mjs",
        "scripts/research/prepare_authorization_readiness_study.py", "packages/ai-sdk/src/reviewed-context.js"}
    if {name for name, expected in protocol["code_sha256"].items() if digest(ROOT / name) != expected} != expected_changes:
        raise ValueError("Unexpected runtime change")
    read = lambda name: json.loads((source / name).read_text())
    cache = read("replay_cache_private.json")
    reserved = [json.loads(line) for line in (source / "api_ledger.jsonl").read_text().splitlines() if json.loads(line)["kind"] == "reserved"]
    if len(reserved) != summary["api_calls"]:
        raise ValueError("Missing recorded requests")
    for row in reserved:
        call = row["call"]
        request_path = source / "requests" / f"{call}.json"
        request, response = json.loads(request_path.read_text()), read(f"api_responses/{call}.json")
        if (digest(request_path) != row["request_sha256"] or response["status"] != "completed"
                or response["model"] not in protocol["allowed_response_models"][request["model"]]):
            raise ValueError("Unverified recorded response")
        cache[row["request_sha256"]] = response
    shutil.copytree(source, target)
    (target / "summary.json").unlink()
    (target / "predictions_private.json").unlink()
    (target / "replay_cache_private.json").write_text(json.dumps(cache, ensure_ascii=False) + "\n")
    files = set(protocol["code_sha256"]) | {"scripts/research/replay_readiness_pilot.py"}
    amended = {**protocol, "study": "authorization_readiness_pilot_replay_v1", "inherited_calls": len(reserved),
        "previous_protocol_sha256": digest(source / "protocol.json"),
        "amendment": "Network disabled. Replay all cases with exact wire hashes. Bare references without history clarify before the provider and do not authorize anything. Preserve all paid requests and original results separately."}
    amended["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    amended["artifact_sha256"] = {name: digest(target / name) for name in protocol["artifact_sha256"]}
    for name in files:
        destination = target / "frozen_source" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    (target / "protocol.json").write_text(json.dumps(amended, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    prepare()
