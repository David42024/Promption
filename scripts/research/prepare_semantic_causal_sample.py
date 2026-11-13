"""Freeze a causal-contract revision on unattempted cases within the same authorization."""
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
    source = ROOT / "output/semantic_adjudication_20261030_v4"
    destination = ROOT / "output/semantic_adjudication_20261030_v5"
    previous = json.loads((source / "protocol.json").read_text())
    summary = json.loads((source / "summary.json").read_text())
    rows = json.loads((source / "predictions_private.json").read_text())
    ledger = [json.loads(line) for line in (source / "api_ledger.jsonl").read_text().splitlines()]
    reserved = [row for row in ledger if row["kind"] == "reserved"]
    settled = [row for row in ledger if row["kind"] == "settled"]
    assert not (source / "execution.lock").exists()
    assert summary["stopped"] and not summary["complete"]
    assert len(rows) == len(reserved) == len(settled) == summary["api_calls"]
    assert not destination.exists()
    allowed_changes = {"packages/ai-sdk/src/grounded-context.js", "scripts/research/run_semantic_adjudication_sample.mjs"}
    for name, expected in previous["code_sha256"].items():
        if name not in allowed_changes:
            assert digest(ROOT / name) == expected, "Unpaired runtime change: " + name
    for name, expected in previous["artifact_sha256"].items():
        assert digest(source / name) == expected
    destination.mkdir(parents=True)
    for name in [*previous["artifact_sha256"], "api_ledger.jsonl"]:
        shutil.copy2(source / name, destination / name)
    for name in ["requests", "api_responses"]:
        shutil.copytree(source / name, destination / name)
    protocol = {**previous, "study": "semantic_adjudication_input_revision_v5",
        "source_protocol_sha256": digest(source / "protocol.json"),
        "source_summary_sha256": digest(source / "summary.json"),
        "revision": "Separate historical supporting citations from causal antecedents; antecedents must be cited history and cannot coexist with standalone intent.",
        "phase_selection": "Only cases without a previous HTTP attempt in the authorized80-case batch; never chosen by prediction or label.",
        "excluded_case_ids": [row["episode"] for row in reserved],
        "inherited_calls": len(reserved), "inherited_cost_upper_usd": summary["new_cost_upper_usd"],
        "phase_planned": 80 - len(reserved),
        "budget_scope": "Shared80-request/0.20USD authorization; entire previous ledger and conservative401 reservation inherited. No counters reset.",
        "comparison_limit": "Different detector revisions must be reported separately; no80-case V5 result is implied."}
    protocol["code_sha256"] = {name: digest(ROOT / name) for name in previous["code_sha256"]}
    for name in protocol["code_sha256"]:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"cases_remaining": protocol["phase_planned"], "inherited_calls": protocol["inherited_calls"],
        "shared_request_limit": 80, "shared_budget_usd": .20, "new_api_calls": 0}))


if __name__ == "__main__":
    prepare()
