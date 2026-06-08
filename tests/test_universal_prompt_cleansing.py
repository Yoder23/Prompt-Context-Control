from pathlib import Path

from tools.run_prompt_cleansing import load_prompts, run_dataset


def test_load_prompts_reads_jsonl_dataset():
    prompts = load_prompts(Path("external_validation/universal_prompts/prompts.jsonl"))
    ids = {p["id"] for p in prompts}

    assert len(prompts) >= 6
    assert "coding_bugfix" in ids
    assert "docs_rewrite" in ids
    assert "brainstorming" in ids


def test_run_dataset_produces_token_metrics():
    data = run_dataset(Path("external_validation/universal_prompts/prompts.jsonl"), mode="balanced", agent="codex")
    summary = data["summary"]

    assert summary["count"] >= 6
    assert summary["avg_raw_tokens"] > 0
    assert summary["avg_agent_tokens"] > 0
    assert summary["avg_compact_tokens"] > 0
    assert summary["avg_max_savings_tokens"] > 0
    assert summary["avg_selected_tokens"] > 0
    assert summary["strict_dominance_pass_rate"] == 1.0
    assert "ready" in summary["status_breakdown"]
    assert all(row["dominance_pass"] for row in data["results"])
