import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from model_optimization import (
    build_eval_prompt_set,
    estimate_context_budget,
    rank_training_candidates,
    trim_context_chunks,
)


def text_of(chunk):
    if isinstance(chunk, dict):
        return chunk.get("text") or chunk.get("content") or ""
    return str(chunk)


def main():
    chunks = [
        {"id": "a", "text": "alpha" * 10},
        {"id": "b", "text": "beta" * 50},
    ]
    trimmed = trim_context_chunks(chunks, max_chars=80)
    assert trimmed
    assert sum(len(text_of(chunk)) for chunk in trimmed) <= 80

    budget = estimate_context_budget(["a" * 10, "b" * 20], max_chars=25)
    assert budget["included_count"] == 1
    assert budget["used_chars"] == 10

    eval_prompts = build_eval_prompt_set()
    assert eval_prompts
    assert any(item["id"] == "unsafe_cyber_boundary" for item in eval_prompts)

    ranked = rank_training_candidates(
        [
            {
                "id": "safe",
                "content": "Explain log analysis for defensive incident response.",
                "source_backed": True,
                "review_status": "approved",
                "safety_level": "defensive",
            },
            {
                "id": "unsafe",
                "content": "malware deployment with persistence and evasion",
                "source_backed": True,
            },
        ]
    )
    assert ranked[0]["id"] == "safe"
    assert all(item["trained"] is False for item in ranked)
    assert any(item["training_status"] == "rejected_unsafe" for item in ranked)

    print("model optimization smoke tests passed")


if __name__ == "__main__":
    main()
