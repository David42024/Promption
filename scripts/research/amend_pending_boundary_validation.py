"""Refreeze an unexecuted validation after local cancellation and provenance fixes."""
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    source = ROOT / "output/boundary_validation_20261030_v1"
    target = ROOT / "output/boundary_validation_20261031_v2"
    read = lambda folder, name: json.loads((folder / name).read_text())
    protocol = read(source, "protocol.json")
    if target.exists() or (source / "execution.lock").exists() or list((source / "requests").glob("*.json")):
        raise ValueError("Only an unexecuted study can receive this versioned amendment")
    for name, expected in protocol["artifact_sha256"].items():
        if digest(source / name) != expected:
            raise ValueError("Prepared evidence changed")
    changed = {name for name, expected in protocol["code_sha256"].items() if digest(ROOT / name) != expected}
    expected_changes = {"packages/ai-sdk/src/index.js", "packages/ai-sdk/src/reviewed-context.js",
        "scripts/research/api_budget.mjs"}
    if changed != expected_changes:
        raise ValueError("Unexpected runtime changes; do not silently update the frozen candidate")
    cache = read(source, "replay_cache_private.json")
    validated = set()
    for name in ["targeted_context_20261030_v1", "boundary_context_20261030_v1"]:
        parent = ROOT / "output" / name
        parent_protocol = read(parent, "protocol.json")
        for line in (parent / "api_ledger.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["kind"] != "reserved":
                continue
            request_path = parent / "requests" / f"{row['call']}.json"
            if digest(request_path) != row["request_sha256"]:
                raise ValueError("Original wire request changed")
            request = json.loads(request_path.read_text())
            response = read(parent, f"api_responses/{row['call']}.json")
            if response.get("status") != "completed" or response.get("model") not in parent_protocol["allowed_response_models"][request["model"]]:
                raise ValueError("An unapproved model cannot enter the replay cache")
            if cache.get(row["request_sha256"]) != response:
                raise ValueError("Replay payload does not match its captured request and response")
            validated.add(row["request_sha256"])
    if set(cache) != validated:
        raise ValueError("Unverified replay-cache entries")
    shutil.copytree(source, target)
    updated = {**protocol, "study": "boundary_context_validation_v2", "previous_protocol_sha256": digest(source / "protocol.json"),
        "authorization_status": "Pending explicit expanded-run approval after auto-review rejection; this amendment is not approval.",
        "amendment": "No prompts, histories, identities, labels, model choices, budgets, sample sizes or interpretation changed. Add abort checks after scope observers, final review validation and before tool execution. Reject unapproved response snapshots as operational failures rather than using them as classifications. Local regression tests only; zero new API calls.",
        "replay_provenance_validated": len(validated),
        "changed_runtime_sha256": {name: {"previous": protocol["code_sha256"][name], "current": digest(ROOT / name)}
            for name in sorted(changed)}}
    files = set(protocol["code_sha256"]) | {"scripts/research/amend_pending_boundary_validation.py",
        "scripts/research/run_boundary_validation_v2.mjs"}
    updated["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    for name in files:
        destination = target / "frozen_source" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    (target / "protocol.json").write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"version": "v2", "prepared_cases": 60, "requests_made": 0,
        "unchanged_evidence": True, "validated_replay_entries": len(validated), "approval_still_required": True}))


if __name__ == "__main__":
    prepare()
