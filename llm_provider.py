"""LLM provider layer for the OpenDoor chat lab.

One small interface -- ``generate(messages, system) -> ProviderReply`` --
over three backends, chosen by environment variables (no keys are ever
stored in the repo):

  anthropic  ANTHROPIC_API_KEY=...             (OPENDOOR_LLM_MODEL optional)
  openai     OPENDOOR_LLM_BASE_URL=http://127.0.0.1:11434/v1
             (any OpenAI-compatible server: Ollama, LM Studio, vLLM, OpenAI)
             OPENDOOR_LLM_API_KEY optional, OPENDOOR_LLM_MODEL required
  local      no configuration needed. A retrieval baseline over OpenDoor's
             own learning objects. It is NOT a language model: it quotes
             what the knowledge base holds and says so when it has nothing.

Force a backend with OPENDOOR_LLM_PROVIDER=anthropic|openai|local.
Otherwise the first configured one wins, in the order above.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-5"
DEFAULT_OPENAI_BASE_URL = "http://127.0.0.1:11434/v1"
REQUEST_TIMEOUT_SECONDS = 120
# Retrieval scores for a genuine topic match start around 9; a single shared
# filler word ("make", "work") scores about 5. Below this, say nothing.
LOCAL_MIN_MATCH_SCORE = 8.0


class ProviderError(RuntimeError):
    """A provider call failed. The message is safe to show the operator."""


@dataclass
class ProviderReply:
    text: str
    provider: str
    model: str
    latency_ms: int


def configured_provider() -> str:
    forced = os.getenv("OPENDOOR_LLM_PROVIDER", "").strip().lower()
    if forced in {"anthropic", "openai", "local"}:
        return forced

    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        return "anthropic"

    if os.getenv("OPENDOOR_LLM_BASE_URL", "").strip():
        return "openai"

    return "local"


def provider_status() -> Dict[str, object]:
    provider = configured_provider()
    model = {
        "anthropic": os.getenv("OPENDOOR_LLM_MODEL", DEFAULT_ANTHROPIC_MODEL),
        "openai": os.getenv("OPENDOOR_LLM_MODEL", "(set OPENDOOR_LLM_MODEL)"),
        "local": "retrieval-baseline",
    }[provider]
    return {
        "provider": provider,
        "model": model,
        "is_language_model": provider != "local",
    }


def _post_json(url: str, payload: dict, headers: Dict[str, str]) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:400]
        raise ProviderError(f"Provider returned HTTP {error.code}: {body}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ProviderError(f"Could not reach the provider: {error}") from error


def _clean_messages(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    cleaned = []
    for message in messages:
        role = message.get("role")
        content = str(message.get("content", "")).strip()
        if role in {"user", "assistant"} and content:
            cleaned.append({"role": role, "content": content})

    if not cleaned or cleaned[-1]["role"] != "user":
        raise ProviderError("The conversation must end with a user message.")

    return cleaned


def _generate_anthropic(messages, system: str, max_tokens: int) -> ProviderReply:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("ANTHROPIC_API_KEY is not set.")

    model = os.getenv("OPENDOOR_LLM_MODEL", DEFAULT_ANTHROPIC_MODEL)
    started = time.monotonic()
    data = _post_json(
        ANTHROPIC_URL,
        {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages},
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
    )

    text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
    return ProviderReply(text.strip(), "anthropic", model, int((time.monotonic() - started) * 1000))


def _generate_openai(messages, system: str, max_tokens: int) -> ProviderReply:
    base_url = os.getenv("OPENDOOR_LLM_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
    model = os.getenv("OPENDOOR_LLM_MODEL", "").strip()
    if not model:
        raise ProviderError("OPENDOOR_LLM_MODEL is not set (e.g. llama3.1 for Ollama).")

    headers = {}
    api_key = os.getenv("OPENDOOR_LLM_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    started = time.monotonic()
    data = _post_json(
        f"{base_url}/chat/completions",
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, *messages],
        },
        headers,
    )

    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError("Provider response had no message content.") from error

    return ProviderReply(str(text).strip(), "openai", model, int((time.monotonic() - started) * 1000))


def _generate_local(messages, system: str, max_tokens: int) -> ProviderReply:
    """Retrieval baseline: honest about being a lookup, not a language model."""

    started = time.monotonic()
    question = messages[-1]["content"]

    try:
        from learning_search import search_learning_objects

        hits = search_learning_objects(question, limit=3)
    except Exception as error:  # a broken knowledge base must not break chat
        hits = []
        lookup_error = str(error)
    else:
        lookup_error = ""

    if hits and hits[0].score >= LOCAL_MIN_MATCH_SCORE:
        best = hits[0].learning_object
        parts = [best.answer or best.content]
        if best.misconceptions:
            parts.append("Common misconception: " + best.misconceptions[0])
        if best.learning_questions:
            parts.append("Try this: " + best.learning_questions[0])
        related = [hit.learning_object.topic for hit in hits[1:] if hit.score >= LOCAL_MIN_MATCH_SCORE]
        if related:
            parts.append("Related topics in the knowledge base: " + ", ".join(related) + ".")
        text = "\n\n".join(part for part in parts if part)
    else:
        text = (
            "I'm running on the built-in retrieval baseline, which only looks things up in "
            "OpenDoor's knowledge base, and I found nothing relevant for that question. "
            "To get free-form answers, set ANTHROPIC_API_KEY (or OPENDOOR_LLM_BASE_URL for a "
            "local model) and restart the backend."
        )
        if lookup_error:
            text += f"\n\n(Knowledge base lookup error: {lookup_error})"

    return ProviderReply(text, "local", "retrieval-baseline", int((time.monotonic() - started) * 1000))


def generate(messages: List[Dict[str, str]], system: str, max_tokens: int = 1024) -> ProviderReply:
    cleaned = _clean_messages(messages)
    provider = configured_provider()

    if provider == "anthropic":
        return _generate_anthropic(cleaned, system, max_tokens)
    if provider == "openai":
        return _generate_openai(cleaned, system, max_tokens)
    return _generate_local(cleaned, system, max_tokens)
