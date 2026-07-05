from pathlib import Path
import sys

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from security.app_security import (
    InMemoryRateLimiter,
    normalize_user_email,
    trim_history,
    validate_metadata,
    validate_text_field,
)


def expect_http_error(fn):
    try:
        fn()
    except HTTPException:
        return

    raise AssertionError("expected HTTPException")


def main():
    assert normalize_user_email(" Test@Example.COM ") == "test@example.com"
    expect_http_error(lambda: normalize_user_email("bad@@example.com"))

    assert validate_text_field("message", " hello ", max_chars=20) == "hello"
    expect_http_error(lambda: validate_text_field("message", "x" * 21, max_chars=20))

    history = trim_history(
        [
            {"role": "user", "content": "one"},
            {"role": "assistant", "content": "two"},
            {"role": "user", "content": "three"},
        ],
        max_items=2,
        max_chars=20,
    )
    assert [item["content"] for item in history] == ["two", "three"]

    metadata = validate_metadata(
        {"safe": "value", "nested": {"a": 1}},
        max_items=10,
        max_value_chars=80,
    )
    assert metadata["safe"] == "value"
    assert "nested" in metadata

    limiter = InMemoryRateLimiter()
    limiter.check("local", limit=2)
    limiter.check("local", limit=2)
    expect_http_error(lambda: limiter.check("local", limit=2))

    print("app security smoke test passed")


if __name__ == "__main__":
    main()
