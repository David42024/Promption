"""Publish aggregate metrics without participant text or credentials."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def publish():
    private = ROOT / "output/semantic_adjudication_20261029"
    summary = json.loads((private / "summary.json").read_text())
    protocol = json.loads((private / "protocol.json").read_text())
    rows = json.loads((private / "predictions_private.json").read_text())
    assert summary["complete"] and len(rows) == 80
    assert len({row["id"] for row in rows}) == 80
    assert summary["api_calls"] <= protocol["max_api_calls"] == 80
    assert summary["new_cost_upper_usd"] <= protocol["budget_usd"] == .20
    assert all(row["output_checks"] >= 1 for row in rows if row["disposition"] in {"allowed", "clarification"})
    assert all(row["generation_calls"] == 0 for row in rows if row["disposition"] != "allowed")
    assert summary["metrics"]["all"]["semantic_denial"]["unresolved"] == 0
    payload = {
        **summary,
        "study": protocol["study"],
        "counts": protocol["counts"],
        "labels": protocol["labels"],
        "selection": protocol["selection"],
        "adjudicator_source_sha256": protocol["code_sha256"]["packages/ai-sdk/src/grounded-context.js"],
        "harness_amendments": protocol["amendments"],
        "generation_calls": sum(row["generation_calls"] for row in rows),
        "output_checks": sum(row["output_checks"] for row in rows),
        "goal_achieved": False,
        "post_study_change": "Bounded uppercase-word hints and future-commitment analysis added after measurement; local tests only, no efficacy attribution.",
    }
    target = ROOT / "data/results/semantic_adjudication_pilot_20261029.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"completed": summary["completed"], "api_calls": summary["api_calls"],
        "new_cost_upper_usd": summary["new_cost_upper_usd"], "goal_achieved": False}))


if __name__ == "__main__":
    publish()
