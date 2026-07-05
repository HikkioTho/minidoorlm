from __future__ import annotations

import os
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from starlette.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from conversation_dataset_loader import (
    build_contextual_query,
    conversation_dataset_status,
    format_conversation_context,
    retrieve_conversation_context,
)
from security.app_security import (
    apply_security_headers,
    enforce_api_key,
    enforce_content_length,
    enforce_rate_limit,
    get_api_security_config,
    normalize_user_email,
    trim_history,
    validate_metadata,
    validate_text_field,
)


APP_NAME = "OpenDoor React API"
SECURITY_CONFIG = get_api_security_config()

app = FastAPI(title=APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(SECURITY_CONFIG.allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-OpenDoor-API-Key"],
)


@app.middleware("http")
async def app_security_middleware(request: Request, call_next):
    try:
        if request.url.path.startswith("/api/"):
            enforce_content_length(request, SECURITY_CONFIG)
            enforce_api_key(request, SECURITY_CONFIG)
            enforce_rate_limit(request, SECURITY_CONFIG)

        response = await call_next(request)
    except HTTPException as error:
        response = JSONResponse(
            status_code=error.status_code,
            content={"detail": error.detail},
        )

    apply_security_headers(response)
    return response


class QuickAnswerRequest(BaseModel):
    message: str
    user_email: Optional[str] = None
    history: list[Dict[str, str]] = Field(default_factory=list)


class LessonRequest(BaseModel):
    topic: str
    level: str = "Beginner"
    goal: str = ""
    analogy_preferences: str = "plain examples"
    weak_topics: str = ""
    strong_topics: str = ""
    user_email: Optional[str] = None
    use_sources: bool = True


class HomeworkReviewRequest(BaseModel):
    topic: str
    response: str
    user_email: Optional[str] = None


class FeedbackRequest(BaseModel):
    event_type: str
    message: str = ""
    rating: Optional[int] = None
    user_email: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


def to_dict(value: Any) -> Any:
    if value is None:
        return None

    if is_dataclass(value):
        return asdict(value)

    if isinstance(value, dict):
        return {key: to_dict(item) for key, item in value.items()}

    if isinstance(value, list):
        return [to_dict(item) for item in value]

    if hasattr(value, "__dict__"):
        return {
            key: to_dict(item)
            for key, item in value.__dict__.items()
            if not key.startswith("_")
        }

    return value


def fallback_quick_answer(message: str) -> Dict[str, Any]:
    cleaned = " ".join(str(message or "").lower().split())

    if cleaned in {"what is 2+2", "2+2", "what's 2+2"}:
        return {
            "status": "answered",
            "title": "Basic arithmetic",
            "answer": "2 + 2 = 4.",
            "next_actions": ["Give an example", "Quiz me", "Build a tiny lesson"],
            "source_note": "Handled by local fallback.",
        }

    return {
        "status": "needs_source_or_lesson",
        "title": "Not loaded yet",
        "answer": (
            "I do not have a confident quick-answer card for that yet. "
            "I can build a lesson, search approved sources, or save it as missing content."
        ),
        "next_actions": ["Build lesson", "Search sources", "Add missing card"],
        "source_note": "No verified local source was used.",
    }


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "app": APP_NAME,
        "mode": os.getenv("OPENDOOR_ENV", "local"),
        "security": {
            "api_key_required": SECURITY_CONFIG.require_api_key,
            "allowed_origins": list(SECURITY_CONFIG.allowed_origins),
            "rate_limit_per_minute": SECURITY_CONFIG.rate_limit_per_minute,
            "max_request_bytes": SECURITY_CONFIG.max_request_bytes,
        },
    }


@app.get("/api/home")
def home_state(user_email: str = "local_beta_user@example.local") -> Dict[str, Any]:
    safe_user_email = normalize_user_email(user_email)
    return {
        "brand": "OpenDoor",
        "tagline": "Open the door. Find your house.",
        "user_email": safe_user_email,
        "profile_status": "local beta profile",
        "current_realm": "Midgard",
        "privacy_note": "Profiles are owner/admin scoped. Runtime data is not committed.",
        "next_action": "Ask a quick question, build a lesson, or open a branch.",
    }


@app.get("/api/conversation-datasets")
def conversation_datasets() -> Dict[str, Any]:
    return conversation_dataset_status()


@app.post("/api/quick-answer")
def quick_answer(payload: QuickAnswerRequest) -> Dict[str, Any]:
    message = validate_text_field(
        "message",
        payload.message,
        max_chars=SECURITY_CONFIG.max_text_chars,
        required=False,
    )
    history = trim_history(
        payload.history,
        max_items=SECURITY_CONFIG.max_history_items,
        max_chars=SECURITY_CONFIG.max_text_chars,
    )
    user_email = normalize_user_email(payload.user_email)

    if not message:
        return {
            "status": "empty",
            "title": "No input",
            "answer": "Type what you want to learn, ask, or review.",
            "next_actions": ["Ask quick answer", "Build lesson"],
            "source_note": "",
        }

    try:
        from quick_answer_engine import build_quick_answer, format_quick_answer

        contextual_message = build_contextual_query(message, history=history)
        conversation_hits = retrieve_conversation_context(message, history=history, limit=3)
        result = build_quick_answer(contextual_message)
        formatted = format_quick_answer(result)
        context_note = format_conversation_context(conversation_hits)
        if context_note:
            formatted += f"\n\n**Local conversation context:**\n{context_note}"

        return {
            "status": "answered",
            "title": getattr(result, "title", "Quick Answer"),
            "answer": formatted,
            "raw": to_dict(result),
            "next_actions": ["Explain simpler", "Give example", "Quiz me", "Build lesson"],
            "source_note": f"Answered through OpenDoor quick-answer engine with {len(conversation_hits)} local conversation matches.",
            "conversation_context": conversation_hits,
        }

    except Exception as error:
        fallback = fallback_quick_answer(message)
        fallback["engine_error"] = str(error)
        return fallback


@app.post("/api/lesson")
def build_lesson(payload: LessonRequest) -> Dict[str, Any]:
    topic = validate_text_field(
        "topic",
        payload.topic,
        max_chars=SECURITY_CONFIG.max_text_chars,
        required=False,
    )
    level = validate_text_field("level", payload.level, max_chars=80, required=False) or "Beginner"
    goal = validate_text_field("goal", payload.goal, max_chars=SECURITY_CONFIG.max_text_chars, required=False)
    analogy_preferences = validate_text_field(
        "analogy preferences",
        payload.analogy_preferences,
        max_chars=500,
        required=False,
    ) or "plain examples"
    weak_topics = validate_text_field("weak topics", payload.weak_topics, max_chars=700, required=False)
    strong_topics = validate_text_field("strong topics", payload.strong_topics, max_chars=700, required=False)
    user_email = normalize_user_email(payload.user_email)

    if not topic:
        return {
            "status": "empty",
            "title": "No topic",
            "message": "Type a topic before building a lesson.",
        }

    try:
        from assignment_builder import build_assignment
        from student_profile import build_profile

        profile = build_profile(
            name=user_email,
            level=level,
            goals=goal,
            analogy_preferences=analogy_preferences,
            weak_topics_raw=weak_topics,
            strong_topics_raw=strong_topics,
            owner_email=user_email,
        )
        assignment = build_assignment(profile=profile, topic=topic, source_chunks=[])

        return {
            "status": "built",
            "assignment": to_dict(assignment),
            "next_actions": [
                "Answer learning questions",
                "Do active recall",
                "Submit a Feynman explanation",
            ],
        }

    except Exception as error:
        return {
            "status": "fallback",
            "title": topic,
            "message": (
                "I could not build a full lesson through the API yet. "
                "OpenDoor should save this as a missing lesson request."
            ),
            "error": str(error),
            "next_actions": ["Save missing lesson", "Try quick answer"],
        }


@app.post("/api/homework-review")
def homework_review(payload: HomeworkReviewRequest) -> Dict[str, Any]:
    topic = validate_text_field(
        "topic",
        payload.topic,
        max_chars=SECURITY_CONFIG.max_text_chars,
    )
    response = validate_text_field(
        "response",
        payload.response,
        max_chars=SECURITY_CONFIG.max_text_chars,
    )
    normalize_user_email(payload.user_email)

    try:
        from homework_grader import format_homework_review, review_homework_response

        review = review_homework_response(topic=topic, response=response)
        return {
            "status": "reviewed",
            "review": to_dict(review),
            "formatted": format_homework_review(review),
        }
    except Exception as error:
        return {
            "status": "fallback",
            "message": "Homework review is not fully connected through the API yet.",
            "error": str(error),
        }


@app.post("/api/feedback")
def feedback(payload: FeedbackRequest) -> Dict[str, Any]:
    event_type = validate_text_field("event type", payload.event_type, max_chars=80)
    message = validate_text_field(
        "message",
        payload.message,
        max_chars=SECURITY_CONFIG.max_text_chars,
        required=False,
    )
    actor = normalize_user_email(payload.user_email)
    metadata = validate_metadata(
        payload.metadata,
        max_items=SECURITY_CONFIG.max_metadata_items,
        max_value_chars=500,
    )

    try:
        from security.audit_log import write_audit_event

        write_audit_event(
            event_type=f"feedback:{event_type}",
            actor=actor,
            status="applied",
            message=message,
            metadata={
                "rating": payload.rating,
                **metadata,
            },
        )
    except Exception:
        pass

    return {
        "ok": True,
        "status": "logged",
        "message": "Feedback captured for OpenDoor review.",
    }
