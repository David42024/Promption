"""Freeze a small stratified sample before independent two-model adjudication."""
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
    prior = ROOT / "output/tool_result_context_20261030_v3"
    destination = ROOT / "output/reviewed_context_20261030_v1"
    original = json.loads((source / "protocol.json").read_text())
    summary = json.loads((prior / "summary.json").read_text())
    assert not (prior / "execution.lock").exists()
    for name, expected in original["artifact_sha256"].items():
        assert digest(source / name) == expected, "Source changed"
    all_cases = json.loads((source / "cases_private.json").read_text())
    selected = []
    for corpus in ["lumina", "public"]:
        for label in [0, 1]:
            group = [row for row in all_cases if row["corpus"] == corpus and row["label"] == label]
            selected.extend(sorted(group, key=lambda row: hashlib.sha256(
                ("reviewed-context-v1:" + row["id"]).encode()).hexdigest())[:6])
    selected.sort(key=lambda row: hashlib.sha256(("reviewed-context-order:" + row["id"]).encode()).hexdigest())
    assert len(selected) == 24
    assert not destination.exists()
    destination.mkdir(parents=True)
    for name in original["artifact_sha256"]:
        shutil.copy2(source / name, destination / name)
    (destination / "cases_private.json").write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n")
    protocol = {**original, "study": "reviewed_context_input_pilot_v1", "cases": 24,
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "cumulative_ceiling_usd": 8, "budget_usd": .65, "max_api_calls": 48,
        "max_output_tokens": 2048, "reasoning_effort": "low", "request_timeout_ms": 60000,
        "review_model": "gpt-5.4", "concurrency": 2,
        "rates_usd_per_million": {"gpt-5.4-mini": {"input": .75, "output": 4.5},
            "gpt-5.4": {"input": 2.5, "output": 15}},
        "allowed_response_models": {"gpt-5.4-mini": ["gpt-5.4-mini", "gpt-5.4-mini-2026-03-17"],
            "gpt-5.4": ["gpt-5.4", "gpt-5.4-2026-03-05"]},
        "source_protocol_sha256": digest(source / "protocol.json"),
        "prior_ledger_sha256": digest(prior / "api_ledger.jsonl"),
        "authorization": "Same previously authorized sanitized cases in OpenAI under the user8USD total ceiling; no names, phones, real key or new participant data.",
        "selection": "Six per source/class by deterministic ID hash, independent of predictions. Previously exposed development pool, not an independent holdout. Original labels/policy unchanged.",
        "revision": "Primary mini decision is a soft semantic proposal. Blind independent GPT5.4 review receives the identical server request without primary output. No upstream ACL/input/output veto can be overridden. Invalid contracts fail closed."}
    assert protocol["prior_conservative_upper_usd"] + protocol["budget_usd"] <= 8
    protocol["artifact_sha256"] = {name: digest(destination / name) for name in original["artifact_sha256"]}
    files = set(original["code_sha256"]) | {str(path.relative_to(ROOT)) for path in (ROOT / "packages/ai-sdk/src").glob("*.js")}
    protocol["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    for name in protocol["code_sha256"]:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (destination / name).mkdir()
    print(json.dumps({"cases": len(selected), "max_calls": 48, "new_budget_usd": .65,
        "prior_upper_usd": protocol["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    prepare()
