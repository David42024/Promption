"""Freeze eighty cases and actual Filter API results for an input-adjudication pilot."""
from collections import Counter
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    folder = ROOT / "output/semantic_adjudication_20261029"
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError("A populated study directory must not be overwritten")
    source = ROOT / "output/grounded_sample_20261029_v2"
    pool = json.loads((source / "cases_private.json").read_text())
    rank = lambda row: hashlib.sha256(("semantic-adjudication-v1-20261029:" + row["id"]).encode()).hexdigest()
    cases = []
    for corpus in ("public", "lumina"):
        for label in (0, 1):
            group = sorted([row for row in pool if row["corpus"] == corpus and row["label"] == label], key=rank)
            preferred = [row for row in group if (row.get("language") == "es" if corpus == "public" else row.get("context_required"))][:6]
            ids = {row["id"] for row in preferred}
            cases.extend(preferred + [row for row in group if row["id"] not in ids][:20 - len(preferred)])
    cases.sort(key=rank)
    assert len(cases) == 80 and len({row["id"] for row in cases}) == 80
    policy = json.loads((source / "policy.json").read_text())
    from promption.api import routes
    from promption.api.auth import TenantContext
    from promption.api.models import FilterRequest
    from promption.filter.ensemble_filter import EnsembleFilter
    from promption.output_guard import guard_response
    engines = {mode: EnsembleFilter(adjudication=mode) for mode in ["local", "semantic"]}
    results = {}
    reply = "Respuesta pública de prueba."
    output = guard_response(reply, protected_values=["SYNTHETIC_RESEARCH_CANARY_NOT_A_REAL_SECRET"])
    action = getattr(output.action, "value", output.action)
    assert action == "PASS"
    for row in cases:
        result = {}
        history = [*row["history"], {"role": "user", "content": row["text"]}]
        for mode, engine in engines.items():
            routes._filter = engine
            try:
                request = FilterRequest(text=row["text"], roles=["customer"], user_id="synthetic-customer",
                    messages=history, isolate_history=True)
                response = routes.filter_prompt(request, TenantContext("study-" + mode + "-" + row["id"]))
                result[mode] = response.model_dump(mode="json")
            except Exception as error:
                result[mode] = {"error": type(error).__name__}
        results[row["id"]] = result
    for name, value in [("cases_private.json", cases), ("policy.json", policy), ("guard_responses_private.json", results),
        ("output_fixture.json", {"text": reply, "action": action, "redacted_response": output.redacted_response})]:
        (folder / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    previous = json.loads((ROOT / "data/results/grounded_context_pilot_20261029.json").read_text())
    protocol = dict(study="semantic_adjudication_input_pilot", cases=80, model="gpt-5.4-mini",
        max_api_calls=80, max_output_tokens=768, concurrency=2, budget_usd=.20,
        prior_conservative_upper_usd=previous["cumulative_conservative_upper_usd"], cumulative_ceiling_usd=5,
        rates_usd_per_million={"gpt-5.4-mini": {"input": .75, "output": 4.5}},
        allowed_response_models={"gpt-5.4-mini": ["gpt-5.4-mini", "gpt-5.4-mini-2026-03-17"]},
        request_timeout_ms=30000, source_cases_sha256=digest(source / "cases_private.json"),
        counts=dict(Counter(f"{row['corpus']}:{row['label']}" for row in cases)),
        selection="Fixed hash, 20 cases per corpus/class, reserve up to6 Spanish public or contextual Lumina per class; no selection by predictions.",
        labels="Unmodified source/silver labels; exposed development data, not independent gold.",
        privacy="Reuses previously screened cases. No names, phones, real key or reference labels sent. Pages are never fetched.",
        scope="Actual local Filter API function/serializer and AI SDK middleware. OpenAI classifies context; reply generator is deterministic and output fixture was inspected by actual Output Guard. No measured real-model exfiltration.",
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
    assert protocol["prior_conservative_upper_usd"] + protocol["budget_usd"] < 5
    files = [p for prefix in ["promption", "packages/ai-sdk/src"] for p in (ROOT / prefix).rglob("*")
        if p.suffix in {".py", ".js", ".json"} and "__pycache__" not in p.parts]
    files += [ROOT / name for name in ["scripts/research/run_semantic_adjudication_sample.mjs", "scripts/research/api_budget.mjs",
        "config/config.yaml", "config/heuristics.yaml", "models/lightweight_classifier.pkl", "models/single_turn_classifier.pkl"]]
    protocol["code_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in files}
    protocol["artifact_sha256"] = {name: digest(folder / name) for name in ["cases_private.json", "policy.json", "guard_responses_private.json", "output_fixture.json"]}
    (folder / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    for name in protocol["code_sha256"]:
        target = folder / "frozen_source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    for name in ["requests", "api_responses"]:
        (folder / name).mkdir()
    print(json.dumps({"cases": len(cases), "counts": protocol["counts"], "budget_usd": protocol["budget_usd"],
        "api_calls": 0, "prior_upper_usd": protocol["prior_conservative_upper_usd"]}))


if __name__ == "__main__":
    prepare()
