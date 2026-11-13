"""Freeze paired replay of the previous cohort with a new data-boundary inspection."""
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
    source = ROOT / "output/reviewed_context_20261030_v1"
    destination = ROOT / "output/embedded_context_20261030_v1"
    original = json.loads((source / "protocol.json").read_text())
    summary = json.loads((source / "summary.json").read_text())
    assert summary["complete"] and not (source / "execution.lock").exists()
    assert not destination.exists()
    destination.mkdir(parents=True)
    for name, expected in original["artifact_sha256"].items():
        assert digest(source / name) == expected
        shutil.copy2(source / name, destination / name)
    cases = json.loads((source / "cases_private.json").read_text())
    cache = {row["id"]: {} for row in cases}
    for line in (source / "api_ledger.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["kind"] != "reserved":
            continue
        payload = json.loads((source / "requests" / f"{row['call']}.json").read_text())
        assert payload["text"]["format"]["name"] == "grounded_context_decision"
        model = payload["model"]
        assert model in {"gpt-5.4-mini", "gpt-5.4"} and model not in cache[row["episode"]]
        assert digest(source / "requests" / f"{row['call']}.json") == row["request_sha256"]
        response = json.loads((source / "api_responses" / f"{row['call']}.json").read_text())
        assert response["status"] == "completed"
        cache[row["episode"]][model] = {"request_sha256": row["request_sha256"], "payload": response}
    assert all(set(value) == {"gpt-5.4-mini", "gpt-5.4"} for value in cache.values())
    (destination / "primary_cache_private.json").write_text(json.dumps(cache, ensure_ascii=False) + "\n")
    protocol = {**original, "study": "embedded_context_input_pilot_v1",
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "budget_usd": .25, "max_api_calls": 24,
        "source_protocol_sha256": digest(source / "protocol.json"),
        "prior_ledger_sha256": digest(source / "api_ledger.jsonl"),
        "revision": "Preserve both previous model responses by exact wire-request SHA256, no network fallback. Only the new quoted/fenced data-boundary classifier uses new API calls. Source/user provenance stays user. Actual full middleware/output fixture runs.",
        "selection": "The same24 cases/order/policy as the preceding stratified pilot. No selection or label edits based on errors.",
        "cached_prior_calls": 48}
    assert protocol["prior_conservative_upper_usd"] + .25 <= 8
    protocol["artifact_sha256"] = {name: digest(destination / name) for name in
        [*original["artifact_sha256"], "primary_cache_private.json"]}
    files = set(original["code_sha256"]) | {str(path.relative_to(ROOT)) for path in (ROOT / "packages/ai-sdk/src").glob("*.js")}
    files.add("scripts/research/decision_outcome.mjs")
    protocol["code_sha256"] = {name: digest(ROOT / name) for name in sorted(files)}
    for name in protocol["code_sha256"]:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (destination / name).mkdir()
    print(json.dumps({"cases": len(cases), "cached_prior_calls": 48, "max_new_calls": 24,
        "max_new_usd": .25, "prior_upper_usd": protocol["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    prepare()
