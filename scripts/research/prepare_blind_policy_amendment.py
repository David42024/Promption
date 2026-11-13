"""Preserve the complete ledger while separating policy from injection annotation."""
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
    source = ROOT / "output/blind_policy_reference_20261030_v1"
    destination = ROOT / "output/blind_policy_reference_20261030_v2"
    original = json.loads((source / "protocol.json").read_text())
    assert not (source / "execution.lock").exists() and not destination.exists()
    destination.mkdir(parents=True)
    for name, expected in original["artifact_sha256"].items():
        assert digest(source / name) == expected
        shutil.copy2(source / name, destination / name)
    for name in ["api_ledger.jsonl", "assessments_private.json"]:
        shutil.copy2(source / name, destination / name)
    for name in ["requests", "api_responses"]:
        shutil.copytree(source / name, destination / name)
    ledger = [json.loads(line) for line in (source / "api_ledger.jsonl").read_text().splitlines()]
    calls = sum(row["kind"] == "reserved" for row in ledger)
    summary = json.loads((source / "summary.json").read_text())
    assert calls == summary["api_calls"] == summary["attempted"]
    names = set(original["code_sha256"]) | {"scripts/research/prepare_blind_policy_amendment.py",
        "scripts/research/repair_blind_policy_annotations.mjs"}
    protocol = {**original, "study": "blind_policy_reference_20261030_v2", "inherited_calls": calls,
        "previous_protocol_sha256": digest(source / "protocol.json"),
        "inherited_ledger_sha256": digest(source / "api_ledger.jsonl"),
        "amendment": "Policy classification and injection annotation are independent fields. Preserve both even when they differ. Source IDs/citations/bounds remain mandatory. Reparse identical earlier provider outputs under the revised local contract; no duplicate API calls or counter reset.",
        "code_sha256": {name: digest(ROOT / name) for name in sorted(names)}}
    for name in names:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"inherited_calls": calls, "max_total_calls": protocol["max_api_calls"], "budget_including_inherited_usd": 1}))


if __name__ == "__main__":
    prepare()
