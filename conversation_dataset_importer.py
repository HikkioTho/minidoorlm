import argparse
from pathlib import Path

from conversation_dataset_loader import load_conversation_examples
from conversation_dataset_store import DEFAULT_CONVERSATION_DB, ConversationDatasetStore


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import OpenDoor conversation datasets into SQLite."
    )
    parser.add_argument(
        "--dataset-dir",
        action="append",
        type=Path,
        default=[],
        help="Additional dataset directory to import. Can be passed more than once.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_CONVERSATION_DB,
        help="SQLite database path.",
    )
    return parser.parse_args()


def import_conversation_datasets(dataset_dirs=None, db_path: Path = DEFAULT_CONVERSATION_DB) -> int:
    examples = load_conversation_examples(extra_dirs=dataset_dirs)
    store = ConversationDatasetStore(db_path)
    return store.bulk_upsert(
        {
            "source": item.source,
            "title": item.title,
            "text": item.text,
            "tags": list(item.tags),
        }
        for item in examples
    )


def main() -> int:
    args = parse_args()
    imported = import_conversation_datasets(dataset_dirs=args.dataset_dir, db_path=args.db)
    store = ConversationDatasetStore(args.db)

    print(f"Imported conversation examples: {imported}")
    print(f"Total examples in database: {store.count()}")
    print(f"Database: {args.db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
