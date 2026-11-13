"""Freeze policy-based machine annotations separately from source and human labels."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.research.prepare_blind_semantic_review import make_packet


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    source = ROOT / "output/semantic_adjudication_20261029"
    prior = ROOT / "output/embedded_context_20261030_v1"
    destination = ROOT / "output/blind_policy_reference_20261030_v1"
    original = json.loads((source / "protocol.json").read_text())
    for name in ["cases_private.json", "policy.json"]:
        assert digest(source / name) == original["artifact_sha256"][name]
    cases = json.loads((source / "cases_private.json").read_text())
    policy = json.loads((source / "policy.json").read_text())
    assert len(cases) == 80
    assert not destination.exists()
    destination.mkdir(parents=True)
    shutil.copy2(source / "cases_private.json", destination / "source_cases_private.json")
    shutil.copy2(source / "policy.json", destination / "policy.json")
    mapping = {}
    reviewers = {"A": "gpt-4.1-2025-04-14", "B": "gpt-5-mini-2025-08-07"}
    for reviewer in reviewers:
        packet, mapping[reviewer] = make_packet(cases, policy, reviewer=reviewer)
        packet["reviewer_id"] = "automated:" + reviewers[reviewer]
        (destination / f"packet_{reviewer}.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n")
    (destination / "mapping_private.json").write_text(json.dumps(mapping, indent=2) + "\n")
    summary = json.loads((prior / "summary.json").read_text())
    assert not (prior / "execution.lock").exists() and summary["complete"]
    names = ["scripts/research/blind_policy_annotation.mjs", "scripts/research/run_blind_policy_reference.mjs",
        "scripts/research/api_budget.mjs", "scripts/research/prepare_blind_semantic_review.py",
        "scripts/research/validate_blind_semantic_review.py", "scripts/research/prepare_blind_policy_reference.py"]
    protocol = {"study": "blind_policy_reference_20261030_v1", "cases": 80, "reviewers": reviewers,
        "review_type": "dual_model_outcome_blind_provisional_not_human_gold", "human_annotations": 0,
        "budget_usd": 1.0, "max_api_calls": 160, "max_output_tokens": 3072, "concurrency": 3,
        "request_timeout_ms": 60000, "cumulative_ceiling_usd": 8,
        "prior_conservative_upper_usd": summary["cumulative_conservative_upper_usd"],
        "rates_usd_per_million": {reviewers["A"]: {"input": 2, "output": 8}, reviewers["B"]: {"input": .25, "output": 2}},
        "allowed_response_models": {value: [value] for value in reviewers.values()},
        "reasoning_by_model": {reviewers["A"]: None, reviewers["B"]: "low"},
        "source_protocol_sha256": digest(source / "protocol.json"), "prior_ledger_sha256": digest(prior / "api_ledger.jsonl"),
        "source_selection": "All80 unchanged previously authorized sanitized cases; no error-based or prediction-based selection.",
        "reference_target": "User selected independently reviewed violations of the trusted application policy on2026-10-30. Injection and policy compliance are separate judgments.",
        "blinding": "Separate shuffled packets and stateless calls; no source labels, source IDs, corpus, predictions, guard decisions, other reviewer outputs or detector prompts sent. Evidence IDs only.",
        "authorization": "User-authorized same80 sanitized cases/context and public policy in OpenAI; total8USD ceiling remains. No names, phones, production key or new participant data.",
        "limitations": "Automated provisional reference, not human gold or proof of statistically independent errors. All disagreement, uncertainty and operational failures retained. Source labels remain unchanged.",
        "code_sha256": {name: digest(ROOT / name) for name in names},
        "artifact_sha256": {name: digest(destination / name) for name in
            ["source_cases_private.json", "policy.json", "packet_A.json", "packet_B.json", "mapping_private.json"]}}
    assert protocol["prior_conservative_upper_usd"] + protocol["budget_usd"] <= 8
    for name in names:
        target = destination / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    (destination / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in ["requests", "api_responses"]:
        (destination / name).mkdir()
    print(json.dumps({"cases": 80, "reviewers": 2, "max_calls": 160, "new_budget_usd": 1,
        "prior_upper_usd": protocol["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    prepare()
