"""Learner privacy: who may open a learner's data, and how it is stored.

OpenDoor learners admit what they don't know. That record has to be
treated as private by default. This module is the one place that decides:

  Pseudonymous ids   Learner data is stored under learner_id(email), an
                     HMAC of the email with a server-side secret. Databases,
                     snapshot files and logs never contain the email, so a
                     leaked database does not say who anyone is.

  Learner keys       The first device to sign in with an email (after
                     accepting the current terms) gets a random key. Every
                     request that reads or changes that learner's data must
                     carry it. Only a hash of the key is stored.

  Opt-in memory      Nothing about a learner's progress is kept unless they
                     turn on remember_progress.

  Retention          Learning data is erased after retention_days without
                     use (default 180; the learner can pick 30-365).

  Export / delete    The learner can download everything stored about them,
                     or erase it immediately.

  Encryption         Free text that describes the learner (session
                     summaries, misconception notes) is encrypted at rest
                     with OPENDOOR_DATA_KEY.

Secrets: set OPENDOOR_PSEUDONYM_SECRET and OPENDOOR_DATA_KEY in the host's
environment for any real deployment. Without them, a key is generated
once into runtime/secrets/ (fine for local use; on a host, losing that
folder means stored data can no longer be matched to learners or read).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from beta_config import get_beta_config

TERMS_VERSION = "2026-12-10"
PRIVACY_VERSION = "2026-12-11"

DEFAULT_RETENTION_DAYS = 180
RETENTION_CHOICES = (30, 90, 180, 365)
ENCRYPTED_PREFIX = "odenc1:"
PURGE_INTERVAL_SECONDS = 3600

_last_purge_at: Optional[datetime] = None


class LearnerAuthError(Exception):
    """The request may not open this learner's data. ``status`` is the HTTP code."""

    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


@dataclass
class LearnerRecord:
    learner_id: str
    terms_version: str
    accepted_at: str
    remember_progress: bool
    retention_days: int
    created_at: str
    last_seen_at: str


# ---------- secrets ----------


def _secrets_dir() -> Path:
    path = get_beta_config().runtime_dir / "secrets"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _stored_secret(env_name: str, file_name: str, generate) -> bytes:
    from_env = os.getenv(env_name, "").strip()
    if from_env:
        return from_env.encode("utf-8")

    path = _secrets_dir() / file_name
    if not path.exists():
        path.write_bytes(generate())
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return path.read_bytes().strip()


def _pseudonym_secret() -> bytes:
    return _stored_secret(
        "OPENDOOR_PSEUDONYM_SECRET", "pseudonym.key", lambda: secrets.token_hex(32).encode("ascii")
    )


def _fernet():
    from cryptography.fernet import Fernet

    def generate() -> bytes:
        return Fernet.generate_key()

    raw = _stored_secret("OPENDOOR_DATA_KEY", "data.key", generate)
    try:
        return Fernet(raw)
    except ValueError:
        # Any passphrase-style value in the env var is stretched to a valid key.
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw).digest()))


def missing_production_secrets() -> List[str]:
    """Secrets a real deployment should set instead of relying on generated files."""

    return [name for name in ("OPENDOOR_PSEUDONYM_SECRET", "OPENDOOR_DATA_KEY") if not os.getenv(name, "").strip()]


# ---------- pseudonyms and encryption ----------


def normalize_email(email: str) -> str:
    return " ".join(str(email or "").strip().lower().split())


def learner_id(email: str) -> str:
    """Stable pseudonymous id for an email. Not reversible without the secret."""

    digest = hmac.new(_pseudonym_secret(), normalize_email(email).encode("utf-8"), hashlib.sha256).hexdigest()
    return "l_" + digest[:32]


_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def scrub_emails(value):
    """Replace every email address inside strings, lists and dicts with its
    pseudonymous learner id. Applied to every log line OpenDoor writes, so
    no call site can leak an email into a log by accident."""

    if isinstance(value, str):
        return _EMAIL_PATTERN.sub(lambda match: learner_id(match.group(0)), value)
    if isinstance(value, dict):
        return {scrub_emails(key) if isinstance(key, str) else key: scrub_emails(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub_emails(item) for item in value]
    return value


def encrypt_text(text: str) -> str:
    if not text:
        return ""
    return ENCRYPTED_PREFIX + _fernet().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_text(value: str) -> str:
    """Decrypt a value written by encrypt_text. Plain (older) values pass through."""

    if not value or not str(value).startswith(ENCRYPTED_PREFIX):
        return value or ""

    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(value[len(ENCRYPTED_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return "[unreadable: encrypted with a different OPENDOOR_DATA_KEY]"


# ---------- learner accounts ----------

CREATE_LEARNERS_SQL = """
CREATE TABLE IF NOT EXISTS learners (
    learner_id TEXT PRIMARY KEY,
    key_hash TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    accepted_at TEXT NOT NULL,
    remember_progress INTEGER NOT NULL DEFAULT 0,
    retention_days INTEGER NOT NULL DEFAULT 180,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);
"""


def _db_path() -> Path:
    path = get_beta_config().runtime_dir / "privacy" / "learners.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_db_path())
    connection.row_factory = sqlite3.Row
    connection.execute(CREATE_LEARNERS_SQL)
    return connection


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_key(key: str) -> str:
    return hashlib.sha256(str(key or "").encode("utf-8")).hexdigest()


def _row_to_record(row: sqlite3.Row) -> LearnerRecord:
    return LearnerRecord(
        learner_id=row["learner_id"],
        terms_version=row["terms_version"],
        accepted_at=row["accepted_at"],
        remember_progress=bool(row["remember_progress"]),
        retention_days=int(row["retention_days"]),
        created_at=row["created_at"],
        last_seen_at=row["last_seen_at"],
    )


def claim_learner(email: str, accepted_terms_version: str, remember_progress: bool = False) -> str:
    """Register this email on this device and return its learner key.

    Requires acceptance of the current terms. An email that already has a
    key cannot be claimed again from another device -- that is what stops
    one person typing another's email and reading their history.
    """

    if accepted_terms_version != TERMS_VERSION:
        raise LearnerAuthError("Please read and accept the current Terms and Privacy Policy first.", status=428)

    lid = learner_id(email)
    key = secrets.token_urlsafe(32)
    now = _now().isoformat()

    with _connect() as connection:
        try:
            connection.execute(
                """
                INSERT INTO learners (learner_id, key_hash, terms_version, accepted_at,
                                      remember_progress, retention_days, created_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (lid, _hash_key(key), TERMS_VERSION, now, 1 if remember_progress else 0, DEFAULT_RETENTION_DAYS, now, now),
            )
        except sqlite3.IntegrityError as error:
            raise LearnerAuthError(
                "This email is already set up on another device. Use that device, or ask the admin to reset it.",
                status=409,
            ) from error
        connection.commit()

    return key


def verify_learner(email: str, key: Optional[str]) -> LearnerRecord:
    """Return the learner's record if ``key`` opens this email's data."""

    lid = learner_id(email)

    with _connect() as connection:
        row = connection.execute("SELECT * FROM learners WHERE learner_id = ?;", (lid,)).fetchone()

        if row is None:
            raise LearnerAuthError("Accept the Terms and Privacy Policy to start.", status=401)

        if not key or not hmac.compare_digest(row["key_hash"], _hash_key(key)):
            raise LearnerAuthError("This device doesn't have the key for that learner.", status=403)

        if row["terms_version"] != TERMS_VERSION:
            raise LearnerAuthError("The Terms or Privacy Policy changed. Please review and accept them again.", status=428)

        now = _now().isoformat()
        connection.execute("UPDATE learners SET last_seen_at = ? WHERE learner_id = ?;", (now, lid))
        connection.commit()
        record = _row_to_record(row)
        record.last_seen_at = now

    maybe_purge_expired()
    return record


def accept_new_terms(email: str, key: str) -> LearnerRecord:
    """Re-accept after a terms update, without needing a new key."""

    lid = learner_id(email)
    with _connect() as connection:
        row = connection.execute("SELECT key_hash FROM learners WHERE learner_id = ?;", (lid,)).fetchone()
        if row is None or not hmac.compare_digest(row["key_hash"], _hash_key(key)):
            raise LearnerAuthError("This device doesn't have the key for that learner.", status=403)
        connection.execute(
            "UPDATE learners SET terms_version = ?, accepted_at = ? WHERE learner_id = ?;",
            (TERMS_VERSION, _now().isoformat(), lid),
        )
        connection.commit()
    return verify_learner(email, key)


def update_settings(record: LearnerRecord, remember_progress: Optional[bool], retention_days: Optional[int]) -> LearnerRecord:
    if retention_days is not None and retention_days not in RETENTION_CHOICES:
        raise ValueError(f"retention_days must be one of {list(RETENTION_CHOICES)}.")

    if remember_progress is not None:
        record.remember_progress = bool(remember_progress)
    if retention_days is not None:
        record.retention_days = int(retention_days)

    with _connect() as connection:
        connection.execute(
            "UPDATE learners SET remember_progress = ?, retention_days = ? WHERE learner_id = ?;",
            (1 if record.remember_progress else 0, record.retention_days, record.learner_id),
        )
        connection.commit()

    # Turning memory off also clears what was already kept: "off" should
    # mean nothing about my learning is stored, not just "stop adding".
    if remember_progress is False:
        delete_learning_data(record.learner_id)

    return record


def reset_learner(email: str) -> bool:
    """Admin action (run locally): forget the device key so the email can be
    claimed again. Learning data is erased too, since the new device may
    not belong to the same person."""

    lid = learner_id(email)
    delete_learning_data(lid)
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM learners WHERE learner_id = ?;", (lid,))
        connection.commit()
    return cursor.rowcount > 0


# ---------- export, delete, retention ----------


def _learning_db_path() -> Path:
    import growth_engine

    return Path(growth_engine.DEFAULT_DB_PATH)


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", (name,)).fetchone() is not None


def _snapshot_files(lid: str) -> List[Path]:
    from session_memory import get_session_dir

    return sorted(get_session_dir().glob(f"{lid}__*.json"))


def export_learner_data(record: LearnerRecord) -> Dict[str, Any]:
    """Everything stored about this learner, decrypted, as one document."""

    from session_memory import read_snapshot_file

    lid = record.learner_id
    data: Dict[str, Any] = {
        "exported_at": _now().isoformat(),
        "learner_id": lid,
        "settings": {k: v for k, v in asdict(record).items() if k != "learner_id"},
        "growth_concepts": [],
        "growth_events": [],
        "misconceptions": [],
        "activity_counts": [],
        "session_snapshots": [],
    }

    db_path = _learning_db_path()
    if db_path.exists():
        with sqlite3.connect(db_path) as connection:
            connection.row_factory = sqlite3.Row
            for table in ("growth_concepts", "growth_events", "misconceptions", "activity_counts"):
                if _table_exists(connection, table):
                    rows = [dict(row) for row in connection.execute(f"SELECT * FROM {table} WHERE user_id = ?;", (lid,))]
                    for row in rows:
                        if "description" in row:
                            row["description"] = decrypt_text(row["description"])
                        if "resolution_note" in row:
                            row["resolution_note"] = decrypt_text(row["resolution_note"])
                    data[table] = rows

    for path in _snapshot_files(lid):
        snapshot = read_snapshot_file(path)
        if snapshot is not None:
            data["session_snapshots"].append(asdict(snapshot))

    return data


def delete_learning_data(lid: str) -> Dict[str, int]:
    """Erase every learning record for this learner. Keeps the account row."""

    counts = {"growth_concepts": 0, "growth_events": 0, "misconceptions": 0, "activity_counts": 0, "session_snapshots": 0}

    db_path = _learning_db_path()
    if db_path.exists():
        with sqlite3.connect(db_path) as connection:
            for table in ("growth_concepts", "growth_events", "misconceptions", "activity_counts"):
                if _table_exists(connection, table):
                    counts[table] = connection.execute(f"DELETE FROM {table} WHERE user_id = ?;", (lid,)).rowcount
            connection.commit()
            # Reclaim the pages so deleted rows don't linger in the file.
            connection.execute("VACUUM;")

    for path in _snapshot_files(lid):
        try:
            path.unlink()
            counts["session_snapshots"] += 1
        except OSError:
            pass

    return counts


def delete_learner_completely(record: LearnerRecord) -> Dict[str, int]:
    counts = delete_learning_data(record.learner_id)
    with _connect() as connection:
        connection.execute("DELETE FROM learners WHERE learner_id = ?;", (record.learner_id,))
        connection.commit()
    counts["account"] = 1
    return counts


def purge_expired(now: Optional[datetime] = None) -> int:
    """Erase learning data for learners unseen for longer than their retention period."""

    now = now or _now()
    purged = 0

    with _connect() as connection:
        rows = connection.execute("SELECT learner_id, retention_days, last_seen_at FROM learners;").fetchall()

    for row in rows:
        try:
            last_seen = datetime.fromisoformat(row["last_seen_at"])
        except ValueError:
            continue
        if now - last_seen > timedelta(days=int(row["retention_days"])):
            delete_learning_data(row["learner_id"])
            purged += 1

    return purged


def maybe_purge_expired() -> None:
    global _last_purge_at
    now = _now()
    if _last_purge_at and (now - _last_purge_at).total_seconds() < PURGE_INTERVAL_SECONDS:
        return
    _last_purge_at = now
    try:
        purge_expired(now)
    except Exception:
        # Retention runs best-effort on traffic; it must never break a request.
        pass


def _main(argv: List[str]) -> int:
    if len(argv) == 3 and argv[1] == "reset":
        found = reset_learner(argv[2])
        print("Reset." if found else "No learner with that email; nothing to reset.")
        return 0
    if len(argv) == 2 and argv[1] == "purge":
        print(f"Purged learning data for {purge_expired()} inactive learner(s).")
        return 0
    print("Usage: python -m security.learner_privacy reset EMAIL | purge")
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
