from __future__ import annotations

import os
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from conversation_dataset_loader import (
    build_contextual_query,
    conversation_dataset_status,
    format_conversation_context,
    retrieve_conversation_context,
)


APP_NAME = "OpenDoor React API"

app = FastAPI(title=APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    }


@app.get("/api/home")
def home_state(user_email: str = "local_beta_user@example.local") -> Dict[str, Any]:
    return {
        "brand": "OpenDoor",
        "tagline": "Open the door. Find your house.",
        "user_email": user_email,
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
    message = payload.message.strip()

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

        contextual_message = build_contextual_query(message, history=payload.history)
        conversation_hits = retrieve_conversation_context(message, history=payload.history, limit=3)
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
    topic = payload.topic.strip()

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
            name=payload.user_email or "local_beta_user",
            level=payload.level,
            goals=payload.goal,
            analogy_preferences=payload.analogy_preferences,
            weak_topics_raw=payload.weak_topics,
            strong_topics_raw=payload.strong_topics,
            owner_email=payload.user_email or "",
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
    try:
        from homework_grader import format_homework_review, review_homework_response

        review = review_homework_response(topic=payload.topic, response=payload.response)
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
    try:
        from security.audit_log import write_audit_event

        write_audit_event(
            event_type=f"feedback:{payload.event_type}",
            actor=payload.user_email or "local_beta_user@example.local",
            status="applied",
            message=payload.message,
            metadata={
                "rating": payload.rating,
                **payload.metadata,
            },
        )
    except Exception:
        pass

    return {
        "ok": True,
        "status": "logged",
        "message": "Feedback captured for OpenDoor review.",
    }
