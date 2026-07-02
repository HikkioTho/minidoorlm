import argparse
import json
from pathlib import Path
from typing import List

from learning_object_schema import LearningObject, learning_object_from_dict
from learning_object_store import DEFAULT_LEARNING_DB, LearningObjectStore
from learning_object_validator import validate_learning_objects


DEFAULT_PACK_DIR = Path("data/learning_packs")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import OpenDoor learning object packs into SQLite."
    )

    parser.add_argument(
        "--pack",
        type=Path,
        default=None,
        help="Import one JSON learning pack.",
    )

    parser.add_argument(
        "--pack-dir",
        type=Path,
        default=DEFAULT_PACK_DIR,
        help="Import all JSON packs from this directory recursively.",
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_LEARNING_DB,
        help="SQLite database path.",
    )

    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on validation warnings as well as errors.",
    )

    return parser.parse_args()


def load_pack(path: Path) -> List[LearningObject]:
    payload = json.loads(path.read_text(encoding="utf-8"))

    if isinstance(payload, dict):
        raw_items = payload.get("learning_objects", [])
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raise ValueError(f"Unsupported pack format: {path}")

    return [learning_object_from_dict(item) for item in raw_items]


def collect_pack_files(pack: Path | None, pack_dir: Path) -> List[Path]:
    if pack:
        return [pack]

    if not pack_dir.exists():
        return []

    return sorted(pack_dir.rglob("*.json"))


def import_packs(pack_files: List[Path], db_path: Path, strict: bool = False) -> int:
    all_items: List[LearningObject] = []

    for pack_file in pack_files:
        print(f"Loading: {pack_file}")
        items = load_pack(pack_file)
        all_items.extend(items)

    validation = validate_learning_objects(all_items)

    for warning in validation.warnings:
        print(f"WARNING: {warning}")

    for error in validation.errors:
        print(f"ERROR: {error}")

    if not validation.valid:
        raise ValueError("Learning pack validation failed.")

    if strict and validation.warnings:
        raise ValueError("Strict mode failed because warnings were found.")

    store = LearningObjectStore(db_path)
    imported = store.bulk_upsert(all_items)

    return imported


def main() -> int:
    args = parse_args()
    pack_files = collect_pack_files(args.pack, args.pack_dir)

    if not pack_files:
        print("No learning packs found.")
        print("Add JSON files under data/learning_packs/ or pass --pack.")
        return 0

    imported = import_packs(
        pack_files=pack_files,
        db_path=args.db,
        strict=args.strict,
    )

    store = LearningObjectStore(args.db)

    print("")
    print(f"Imported objects: {imported}")
    print(f"Total objects in database: {store.count()}")
    print(f"Database: {args.db}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())