"""Freeze a paired small-sample revision without spending API budget."""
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
    source = ROOT / "output/semantic_adjudication_20261029"
    destination = ROOT / "output/semantic_adjudication_20261030_v4"
    previous = json.loads((source / "protocol.json").read_text())
    summary = json.loads((source / "summary.json").read_text())
    assert summary["complete"] and summary["completed"] == 80
    allowed_changes = {"packages/ai-sdk/src/grounded-context.js",
                       "scripts/research/run_semantic_adjudication_sample.mjs"}
    for name, expected in previous["code_sha256"].items():
        if name not in allowed_changes:
            assert digest(ROOT / name) == expected, "Unpaired runtime change: " + name
    for name, expected in previous["artifact_sha256"].items():
        assert digest(source / name) == expected, "Source artifact changed: " + name
    assert not destination.exists(), "A revision directory must never be overwritten"
    destination.mkdir(parents=True)
    protocol = {**previous,
        "study": "semantic_adjudication_input_revision_v4",
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "cumulative_ceiling_usd": 5.20,
        "source_protocol_sha256": digest(source / "protocol.json"),
        "source_summary_sha256": digest(source / "summary.json"),
        "revision": "Bounded uppercase-word hints preserving origin; future override commitments and constructed effects require review. No label or sample changes.",
        "authorization": "Pending explicit human approval for this new batch before any external request.",
    }
    protocol.pop("amendments", None)
    assert protocol["prior_conservative_upper_usd"] + protocol["budget_usd"] <= 5.20
    for name in protocol["artifact_sha256"]:
        shutil.copy2(source / name, destination / name)
    protocol["code_sha256"] = {name: digest(ROOT / name) for name in previous["code_sha256"]}
    for name in protocol["code_sha256"]:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (destination / name).mkdir()
    print(json.dumps({"cases": 80, "api_calls": 0, "authorization": "pending",
                      "new_limit_usd": .20, "cumulative_ceiling_usd": 5.20}))


if __name__ == "__main__":
    prepare()
