import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conversation_dataset_loader import (
    build_contextual_query,
    conversation_dataset_status,
    retrieve_conversation_context,
)


def main() -> None:
    status = conversation_dataset_status()
    assert status["examples"] >= 1, status
    hits = retrieve_conversation_context("I am confused and need help studying", limit=2)
    assert hits, "expected at least one conversation context hit"
    query = build_contextual_query(
        "make it simpler",
        history=[{"role": "user", "content": "What is gravity?"}],
    )
    assert "gravity" in query.lower(), query
    print("conversation dataset smoke ok")


if __name__ == "__main__":
    main()
