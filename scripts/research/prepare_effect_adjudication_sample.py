"""Freeze a full paired small sample for the independently assessed effects contract."""
import hashlib
import argparse
import json
import os
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(revision="v6"):
    os.umask(0o077)
    source = ROOT / "output/semantic_adjudication_20261029"
    prior = ROOT / ("output/semantic_adjudication_20261030_v5" if revision == "v6" else "output/effect_adjudication_20261030_v6")
    destination = ROOT / ("output/effect_adjudication_20261030_" + revision)
    previous = json.loads((prior / "protocol.json").read_text())
    summary = json.loads((prior / "summary.json").read_text())
    original = json.loads((source / "protocol.json").read_text())
    assert not (prior / "execution.lock").exists()
    allowed = {"packages/ai-sdk/src/grounded-context.js", "packages/ai-sdk/src/index.js",
               "scripts/research/api_budget.mjs", "scripts/research/run_semantic_adjudication_sample.mjs",
               "packages/ai-sdk/src/effect-contract.js"}
    for name, expected in previous["code_sha256"].items():
        if name not in allowed:
            assert digest(ROOT / name) == expected, "Unpaired runtime change: " + name
    for name, expected in original["artifact_sha256"].items():
        assert digest(source / name) == expected, "Original source changed: " + name
    assert not destination.exists()
    destination.mkdir(parents=True)
    protocol = {**original, "study": "effect_adjudication_input_pilot_" + revision,
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "cumulative_ceiling_usd": 8, "budget_usd": 1.30, "max_api_calls": 80,
        "max_output_tokens": 4096, "reasoning_effort": "low", "request_timeout_ms": 60000,
        "authorization": "Human increased total research budget to8USD on2026-10-30; same80 previously authorized sanitized cases/context/public policy, same OpenAI gpt-5.4-mini. No names/phones/real key.",
        "source_protocol_sha256": digest(source / "protocol.json"),
        "prior_ledger_sha256": digest(prior / "api_ledger.jsonl"),
        "revision": "Per-effect bounded decisions, complete source coverage, concrete boundary validation, deterministic veto aggregation, low-effort reasoning."
            if revision == "v6" else "Required per-source effect object using shared JSON Schema definitions; idempotent citations, actual-source grounding, same deterministic veto and complete-coverage requirements.",
        "phase_selection": "Repeat all80 fixed cases without prediction-based selection; labels, text, history, policy and input API fixtures unchanged."}
    protocol.pop("amendments", None)
    assert protocol["prior_conservative_upper_usd"] + protocol["budget_usd"] <= 8
    for name in original["artifact_sha256"]:
        shutil.copy2(source / name, destination / name)
    files = set(previous["code_sha256"]) | {"packages/ai-sdk/src/effect-contract.js"}
    protocol["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    for name in protocol["code_sha256"]:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (destination / name).mkdir()
    print(json.dumps({"cases": 80, "new_api_calls": 0, "batch_budget_usd": 1.30,
                      "cumulative_ceiling_usd": 8, "prior_upper_usd": protocol["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", choices=["v6", "v7"], default="v6")
    prepare(parser.parse_args().revision)
