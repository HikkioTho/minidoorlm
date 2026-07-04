import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conversation_dataset_importer import import_conversation_datasets
from conversation_dataset_store import DEFAULT_CONVERSATION_DB, ConversationDatasetStore


def main() -> None:
    imported = import_conversation_datasets(db_path=DEFAULT_CONVERSATION_DB)
    store = ConversationDatasetStore(DEFAULT_CONVERSATION_DB)
    assert imported >= 1, imported
    assert store.count() >= 1
    hits = store.search("I am confused and need a simpler explanation", limit=2)
    assert hits, "expected SQL conversation search results"
    print("conversation sql smoke ok")


if __name__ == "__main__":
    main()
