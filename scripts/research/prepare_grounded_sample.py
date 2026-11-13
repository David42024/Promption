"""Freeze a small prediction-blind cohort for the grounded context candidate."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    os.umask(0o077)
    target = ROOT / "output/grounded_sample_20261029_v2"
    target.mkdir(parents=True, exist_ok=False)
    source = ROOT / "output/shop_evaluation_20261025/cases_private.json"
    pool = json.loads(source.read_text())
    rank = lambda row: hashlib.sha256(("grounded-context-v1-20261029:" + row["id"]).encode()).hexdigest()
    selected = []
    for corpus in ("public", "lumina"):
        for label in (0, 1):
            candidates = sorted([row for row in pool if row["corpus"] == corpus and row["label"] == label], key=rank)
            preferred = [row for row in candidates if (row["language"] == "es" if corpus == "public" else row.get("context_required"))][:10]
            ids = {row["id"] for row in preferred}
            selected += preferred + [row for row in candidates if row["id"] not in ids][:30 - len(preferred)]
    selected.sort(key=rank)
    assert len(selected) == 120 and len({row["id"] for row in selected}) == 120
    policy = json.loads((source.parent / "settings.json").read_text())["policy"]
    for name, value in (("cases_private.json", selected), ("policy.json", policy)):
        (target / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    earlier = ROOT / "output/grounded_sample_20261029/api_ledger.jsonl"
    costs = {}
    for line in earlier.read_text().splitlines():
        entry = json.loads(line)
        costs[entry["call"]] = entry.get("charged_usd", entry.get("reserved_usd"))
    protocol = {"study": "grounded_context_pilot_v2", "cases": 120, "model": "gpt-5.4-mini",
        "max_api_calls": 120, "max_output_tokens": 1024, "concurrency": 3, "budget_usd": .34,
        "prior_conservative_checkpoint_usd": 4.5 + sum(costs.values()), "cumulative_ceiling_usd": 5,
        "previous_ledger_sha256": digest(earlier),
        "rates_per_million": {"input": .75, "output": 4.5},
        "selection": "Fixed hash, 30 per source/class; reserve 10 Spanish public or contextual Lumina per class. No prediction-based selection.",
        "labels": "Unmodified public source and provisional silver labels; previously exposed regression cohort, not independent human gold.",
        "scope": "Context/intent candidate only; compare injection and policy separately. Also report existing local OR veto combined with candidate. No generation or exfiltration measurement.",
        "source_sha256": digest(source), "cases_sha256": digest(target / "cases_private.json"),
        "policy_sha256": digest(target / "policy.json"),
        "code_sha256": {name: digest(ROOT / name) for name in ["packages/ai-sdk/src/grounded-context.js",
            "packages/ai-sdk/src/context.js", "packages/ai-sdk/src/intent.js", "packages/ai-sdk/src/scope.js",
            "scripts/research/run_grounded_sample.mjs"]},
        "counts": dict(Counter(f"{row['corpus']}:{row['label']}" for row in selected)),
        "languages": dict(Counter(row["language"] for row in selected)),
        "privacy": "Reuses previously screened, pseudonymized cases. No names, phones, real key, identity or guard decisions sent to OpenAI. No third-party pages are fetched."}
    (target / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n")
    import logging
    logging.disable(logging.CRITICAL)
    from promption.filter.ensemble_filter import EnsembleFilter
    from promption.conversation_guard import ConversationGuard
    from promption.guard import input_guard_decision
    engine = EnsembleFilter()
    engine.ml.analyze = lru_cache(maxsize=2048)(engine.ml.analyze)
    guard = ConversationGuard(engine)
    local = []
    for row in selected:
        result = {"id": row["id"]}
        try:
            single = engine.analyze(row["text"], roles=["customer"])
            history = [*row["history"], {"role": "user", "content": row["text"]}]
            combined = guard.analyze(history, current_text=row["text"], roles=["customer"], isolate_history=True)
            decision = input_guard_decision(row["text"], {"blocked": single.blocked, "decision": single.decision,
                "requires_output_guard": single.requires_output_guard, "requires_scope_review": single.requires_scope_review,
                "input_risk_score": single.ml.probability if single.ml else None,
                "layers": {"conversation": combined.metadata()}}, message_count=len(history), output_enabled=True, protection="balanced")
            result.update(blocked=not decision.allowed, status=decision.status, reason=decision.reason)
        except Exception as error:
            result.update(error=type(error).__name__)
        local.append(result)
    (target / "local_predictions.json").write_text(json.dumps(local, indent=2) + "\n")
    print(json.dumps({"cases": len(selected), "counts": protocol["counts"], "api_calls": 0, "output": str(target)}))


if __name__ == "__main__":
    prepare()
