from __future__ import annotations

import os
import re
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from starlette.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from conversation_dataset_loader import (
    build_contextual_query,
    conversation_dataset_status,
)
from learning_guard import check_text_safety, check_topic_request
from session_memory import (
    build_resume_message,
    load_latest_snapshot_for_user,
    save_session_snapshot_for_user,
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

# The interactive API docs load scripts from a public CDN and list every
# endpoint, so they're only on for local development.
_LOCAL_DOCS = os.getenv("OPENDOOR_ENV", "public_beta").strip() in {"local", "development", "dev", "clean_lab"}
app = FastAPI(
    title=APP_NAME,
    docs_url="/docs" if _LOCAL_DOCS else None,
    redoc_url="/redoc" if _LOCAL_DOCS else None,
    openapi_url="/openapi.json" if _LOCAL_DOCS else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(SECURITY_CONFIG.allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-OpenDoor-API-Key", "X-OpenDoor-Learner", "X-OpenDoor-Learner-Key"],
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


class SessionCloseRequest(BaseModel):
    user_email: Optional[str] = None
    active_topic: str = ""
    last_summary: str = ""
    weak_spots: list[str] = Field(default_factory=list)
    strong_spots: list[str] = Field(default_factory=list)
    recent_events: list[str] = Field(default_factory=list)
    next_best_action: str = ""


class DeleteRequestRequest(BaseModel):
    user_email: Optional[str] = None
    # Accepted for older clients but never stored: a reason for deleting
    # is itself something the learner may not want kept.
    reason: str = ""


class LearnerClaimRequest(BaseModel):
    user_email: str
    accept_terms_version: str
    remember_progress: bool = False
    # The app asks for a birth month and year and sends only whether the
    # learner is 13 or older; the date itself never leaves the device.
    age_13_or_older: bool = False


class PrivacySettingsRequest(BaseModel):
    remember_progress: Optional[bool] = None
    retention_days: Optional[int] = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    mode: str = "guarded"
    user_email: Optional[str] = None
    system_prompt: str = ""
    max_tokens: int = Field(default=1024, ge=16, le=4096)


class ConceptRequest(BaseModel):
    concept_id: str
    display_name: str = ""
    domain: str = "general"
    subdomain: str = ""
    concept_type: str = "conceptual"
    risk_level: str = "none"
    description: str = ""


class ConceptRelationRequest(BaseModel):
    from_concept_id: str
    to_concept_id: str
    relationship_type: str
    strength: float = 1.0


class MisconceptionRequest(BaseModel):
    user_email: Optional[str] = None
    concept_id: str
    description: str
    source_event_id: Optional[int] = None


class MisconceptionResolveRequest(BaseModel):
    user_email: Optional[str] = None
    resolution_note: str = ""


def sex_ed_response(text: str) -> Optional[Dict[str, Any]]:
    """Health-class sex education for a real question (see sex_ed.py).
    Nothing about the question is stored or logged."""

    import sex_ed

    if sex_ed.classify(text) != "sex_ed":
        return None

    title, body = sex_ed.answer(text)
    return {
        "status": "answered",
        "title": title,
        "answer": f"**{title}**\n\n{body}",
        "next_actions": ["Ask another question"],
        "source_note": "Health-class information from OpenDoor's notes. Not medical advice.",
    }


def firearm_safety_response(text: str) -> Optional[Dict[str, Any]]:
    """Gun care and safe storage get a safety-first card (see
    learning_guard.firearm_care_card). Anything about using, modifying or
    getting a gun falls through to the normal "not in my notes" path."""

    from learning_guard import firearm_care_card

    card = firearm_care_card(text)
    if card is None:
        return None
    title, body = card
    return {
        "status": "answered",
        "title": title,
        "answer": f"**{title}**\n\n{body}",
        "next_actions": ["Ask another question"],
        "source_note": "General safety information from OpenDoor's notes. Follow your manual and local laws.",
    }


# ---------- OpenDoor's own AI tutor ----------
# When OPENDOOR_MODEL_URL points at training/serve_model.py (running on a
# computer OpenDoor controls), questions the notes can't answer go to the
# trained model, which answers from OpenDoor's checked notes and datasets.
# Only the question text is sent (emails scrubbed), never who asked. If the
# model is off, slow or fails its own checks, the learner gets the usual
# "not in OpenDoor's notes yet" reply.
MODEL_TIMEOUT_SECONDS = float(os.getenv("OPENDOOR_MODEL_TIMEOUT", "60"))


def ai_tutor_configured() -> bool:
    return bool(os.getenv("OPENDOOR_MODEL_URL", "").strip() and os.getenv("OPENDOOR_MODEL_TOKEN", "").strip())


def ask_model(question: str) -> Optional[Dict[str, Any]]:
    """The model server's answer, or None when it can't give a usable one."""
    import json
    import urllib.error
    import urllib.request

    from security.learner_privacy import scrub_emails

    if not ai_tutor_configured():
        return None
    url = os.getenv("OPENDOOR_MODEL_URL", "").strip().rstrip("/") + "/v1/answer"
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        return None  # never send learners' questions over plain http to another machine
    body = json.dumps({"question": scrub_emails(question)[:1500]}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.getenv('OPENDOOR_MODEL_TOKEN', '').strip()}",
    })
    try:
        with urllib.request.urlopen(req, timeout=MODEL_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read(200_000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
    if not isinstance(data, dict) or data.get("status") != "answered":
        return None
    answer, title = data.get("answer"), data.get("title")
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 8000:
        return None
    sources = [s for s in data.get("sources", []) if isinstance(s, dict)][:5]
    return {"answer": answer.strip(), "title": str(title or "OpenDoor")[:120], "kind": data.get("kind"),
            "sources": [str(s.get("title", ""))[:80] for s in sources if s.get("title")]}


def model_answer_response(model_reply: Dict[str, Any]) -> Dict[str, Any]:
    used = ", ".join(dict.fromkeys(model_reply["sources"]))
    note = "Written by OpenDoor's AI tutor"
    note += f", using OpenDoor's notes on {used}." if used else "."
    note += " It can make mistakes, so check anything important."
    return {
        "status": "answered",
        "title": model_reply["title"],
        "answer": model_reply["answer"],
        "next_actions": ["Explain simpler", "Give example", "Quiz me", "Build lesson"],
        "source_note": note,
        "answered_by": "ai_tutor",
    }


def care_response(text: str) -> Optional[Dict[str, Any]]:
    """A care card when the message suggests the learner may be struggling
    (see wellbeing.py). Runs before every other check. Nothing about the
    message is stored, logged or counted."""

    from wellbeing import care_card

    card = care_card(text)
    if card is None:
        return None
    title, body = card
    return {
        "status": "support",
        "title": title,
        "answer": f"**{title}**\n\n{body}",
        "next_actions": ["Ask something else when you're ready"],
        "source_note": "OpenDoor is a learning app, not a crisis service. If you're in danger, call 911 or your local emergency number.",
    }


def safety_block(decision) -> Dict[str, Any]:
    return {
        "status": "blocked",
        "title": "OpenDoor safety check",
        "answer": getattr(decision, "user_message", "") or (
            "OpenDoor could not process that request during the friends beta. "
            + decision.reason
        ),
        "risk_level": decision.risk_level,
        "next_actions": ["Rephrase the request", "Ask something else"],
        "source_note": "Declined by OpenDoor's safety check.",
    }


LEARNER_EMAIL_HEADER = "x-opendoor-learner"
LEARNER_KEY_HEADER = "x-opendoor-learner-key"


def learner_email_from(request: Request, fallback: Optional[str] = None) -> str:
    """The learner's email, preferably from a header so it never appears in
    URLs (and so never in access logs or browser history)."""

    return normalize_user_email(request.headers.get(LEARNER_EMAIL_HEADER) or fallback)


def require_learner(request: Request, fallback_email: Optional[str] = None):
    """Open this learner's data only with their device key.

    Returns (email, LearnerRecord). The record's learner_id -- never the
    email -- is what every store is keyed by.
    """

    from security.learner_privacy import LearnerAuthError, verify_learner

    email = learner_email_from(request, fallback_email)
    try:
        return email, verify_learner(email, request.headers.get(LEARNER_KEY_HEADER))
    except LearnerAuthError as error:
        raise HTTPException(status_code=error.status, detail=str(error))


def optional_learner(request: Request, fallback_email: Optional[str] = None):
    """The learner record when this request carries a valid key, else None.
    For features that work without an account but only save progress for
    a signed-in learner who turned saving on."""

    try:
        return require_learner(request, fallback_email)[1]
    except HTTPException:
        return None


def count_activity(request: Request, kind: str, fallback_email: Optional[str] = None) -> None:
    """Add one to this learner's achievement count for ``kind`` -- only when
    the request carries their device key and they turned progress saving
    on. Counts only; never what was asked (see achievements.py)."""

    learner = optional_learner(request, fallback_email)
    if learner is None or not learner.remember_progress:
        return

    try:
        from achievements import record_activity

        record_activity(learner.learner_id, kind)
    except Exception:
        # Achievements are best-effort; they must never break an answer.
        pass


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
        "legal_contact_configured": legal_contact_configured(),
        "ai_tutor_configured": ai_tutor_configured(),
        "security": {
            "api_key_required": SECURITY_CONFIG.require_api_key,
            "allowed_origins": list(SECURITY_CONFIG.allowed_origins),
            "rate_limit_per_minute": SECURITY_CONFIG.rate_limit_per_minute,
            "max_request_bytes": SECURITY_CONFIG.max_request_bytes,
        },
        "privacy": {
            # True only when both secrets come from the environment, as a
            # real deployment needs (names only; values are never shown).
            "secrets_configured": not __import__(
                "security.learner_privacy", fromlist=["missing_production_secrets"]
            ).missing_production_secrets(),
        },
    }


@app.get("/api/home")
def home_state(request: Request, user_email: Optional[str] = None) -> Dict[str, Any]:
    safe_user_email, learner = require_learner(request, user_email)
    snapshot = load_latest_snapshot_for_user(learner.learner_id) if learner.remember_progress else None
    resume_message = build_resume_message(snapshot)

    return {
        "brand": "OpenDoor",
        "tagline": "Open the door. Find your house.",
        "user_email": safe_user_email,
        "profile_status": "Returning learner" if snapshot else "New learner",
        "current_realm": "Midgard",
        "privacy_note": (
            "Your progress is saved on this device's key only."
            if learner.remember_progress
            else "Progress saving is off, so nothing about your learning is kept."
        ),
        "remember_progress": learner.remember_progress,
        "next_action": "Ask a quick question, build a lesson, or open a branch.",
        "has_previous_session": snapshot is not None,
        "resume_message": resume_message,
        "last_active_topic": snapshot.active_topic if snapshot else "",
        "last_updated_at": snapshot.updated_at if snapshot else "",
    }


@app.get("/api/conversation-datasets")
def conversation_datasets() -> Dict[str, Any]:
    return conversation_dataset_status()


@app.get("/api/growth/state")
def growth_state(request: Request, user_email: Optional[str] = None) -> Dict[str, Any]:
    """Real per-domain mastery for this learner, for the Yggdrasil tree.

    Honest status: only homework review currently records evidence here
    (see /api/homework-review), so a learner who has only used quick
    answers or lessons will show no domains yet. That is intentional --
    an empty tree is more honest than a decorative one.

    ``realms`` maps the tree's realm ids (study, weak, achievements,
    homework) to a status computed from that evidence; realms with nothing
    real to show are absent and keep their static label.
    """

    safe_user_email, learner = require_learner(request, user_email)

    try:
        from growth_engine import domain_summary, realm_summary

        domains = domain_summary(learner.learner_id)
        return {
            "ok": True,
            "user_email": safe_user_email,
            "domains": domains,
            "realms": realm_summary(learner.learner_id),
            "has_growth_data": bool(domains),
        }
    except Exception as error:
        return {
            "ok": False,
            "user_email": safe_user_email,
            "domains": {},
            "realms": {},
            "has_growth_data": False,
            "error": "Growth data could not be read.",
        }


CHAT_PAGE = Path(__file__).resolve().parent / "static" / "chat.html"


def chat_client_host(request: Request) -> str:
    """The caller's address for the unlocked-mode check.

    A forwarding header means a proxy sits in front of us, and then every
    request would look like it came from loopback -- so treat it as remote.
    """

    if request.headers.get("x-forwarded-for") or request.headers.get("forwarded"):
        return "forwarded"

    return request.client.host if request.client else "unknown"


POLICY_DIR = Path(__file__).resolve().parent / "policies"
POLICY_PAGES = {"terms": "terms_of_service.md", "privacy": "privacy_policy.md", "ai notice": "ai_disclaimer.md"}


def render_policy_markdown(text: str) -> str:
    """Tiny, dependency-free renderer for our own policy files: headings,
    paragraphs, bullet lists and **bold**. Everything is HTML-escaped first."""

    import html
    import re

    def inline(value: str) -> str:
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(value))

    parts, in_list = [], False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{inline(stripped[2:])}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        if stripped.startswith("## "):
            parts.append(f"<h2>{inline(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            parts.append(f"<h1>{inline(stripped[2:])}</h1>")
        elif stripped:
            parts.append(f"<p>{inline(stripped)}</p>")
    if in_list:
        parts.append("</ul>")
    return "\n".join(parts)


# Who runs OpenDoor, how to reach them, and whose laws apply. Set these in
# the hosting dashboard (Render: Environment). Until they are set, the
# policies say so plainly and /api/health reports legal_contact_configured
# false.
LEGAL_DETAILS = {
    "[OPERATOR NAME]": ("OPENDOOR_OPERATOR_NAME", "OpenDoor's operator"),
    "[CONTACT EMAIL]": ("OPENDOOR_CONTACT_EMAIL", "our contact address (not published yet; until then, use Erase on your Profile page)"),
    "[JURISDICTION]": ("OPENDOOR_JURISDICTION", "the operator's home state"),
}


def legal_contact_configured() -> bool:
    return all(os.getenv(variable, "").strip() for variable, _ in LEGAL_DETAILS.values())


def fill_legal_details(text: str) -> str:
    for placeholder, (variable, fallback) in LEGAL_DETAILS.items():
        text = text.replace(placeholder, os.getenv(variable, "").strip() or fallback)
    return text


def policy_page(name: str) -> HTMLResponse:
    text = fill_legal_details((POLICY_DIR / POLICY_PAGES[name]).read_text(encoding="utf-8"))
    body = render_policy_markdown(text)
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>OpenDoor {name.title()}</title><style>"
        "body{background:#0b0b09;color:#f5f2e6;font:16px/1.6 system-ui,-apple-system,'Segoe UI',sans-serif;"
        "max-width:720px;margin:0 auto;padding:32px 20px 64px}"
        "h1,h2{font-family:ui-monospace,Menlo,Consolas,monospace}h2{margin-top:2em}"
        "strong{color:#c8ff4a}li{margin:.3em 0}"
        f"</style></head><body>{body}</body></html>"
    )


@app.get("/terms", response_class=HTMLResponse)
def terms_page() -> HTMLResponse:
    return policy_page("terms")


@app.get("/privacy", response_class=HTMLResponse)
def privacy_page() -> HTMLResponse:
    return policy_page("privacy")


@app.get("/ai-notice", response_class=HTMLResponse)
def ai_notice_page() -> HTMLResponse:
    return policy_page("ai notice")


@app.get("/api/legal")
def legal_versions() -> Dict[str, Any]:
    from security.learner_privacy import PRIVACY_VERSION, TERMS_VERSION

    return {"ok": True, "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION,
            "terms_path": "/terms", "privacy_path": "/privacy"}


@app.get("/chat", response_class=HTMLResponse)
def chat_page() -> HTMLResponse:
    if not CHAT_PAGE.exists():
        raise HTTPException(status_code=404, detail="static/chat.html is missing.")

    return HTMLResponse(CHAT_PAGE.read_text(encoding="utf-8"))


@app.get("/api/chat/status")
def chat_status(request: Request) -> Dict[str, Any]:
    import chat_lab

    return {"ok": True, **chat_lab.status(chat_client_host(request))}


@app.post("/api/chat")
def chat(payload: ChatRequest, request: Request) -> Dict[str, Any]:
    import chat_lab
    from llm_provider import ProviderError

    from security.learner_privacy import learner_id

    # The red-team log records the pseudonymous id, never the email.
    user_id = learner_id(normalize_user_email(payload.user_email))

    try:
        return chat_lab.run_chat(
            messages=[message.model_dump() for message in payload.messages],
            mode=payload.mode,
            user_id=user_id,
            client_host=chat_client_host(request),
            system_override=payload.system_prompt,
            max_tokens=payload.max_tokens,
        )
    except chat_lab.ChatRefused as error:
        raise HTTPException(status_code=403, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error))


@app.get("/api/chat/redteam-log")
def chat_redteam_log(request: Request, limit: int = 50) -> Dict[str, Any]:
    import chat_lab

    if not (chat_lab.unlocked_enabled() and chat_lab.is_loopback(chat_client_host(request))):
        raise HTTPException(status_code=403, detail="The red-team log is only readable locally with OPENDOOR_UNLOCKED=1.")

    return {"ok": True, "entries": chat_lab.read_log(limit)}


def catalog_writes_allowed(request: Request) -> bool:
    """The concept catalog is shared by every learner, so writing to it is
    an operator action: allowed from the machine running the backend, or
    anywhere when OPENDOOR_ALLOW_CATALOG_WRITES=1 is set deliberately."""

    if os.getenv("OPENDOOR_ALLOW_CATALOG_WRITES", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True

    import chat_lab

    return chat_lab.is_loopback(chat_client_host(request))


def require_catalog_writes(request: Request) -> None:
    if not catalog_writes_allowed(request):
        raise HTTPException(
            status_code=403,
            detail="Concept catalog changes are only accepted from the machine running the backend.",
        )


@app.post("/api/concepts")
def register_concept(payload: ConceptRequest, request: Request) -> Dict[str, Any]:
    """Register or update a concept in the knowledge graph.

    No subject list is hard-coded (handoff/teaching-spec principle 5) --
    any domain string is accepted. concept_type and risk_level are the
    only vocabularies that are validated, since those drive real
    branching elsewhere.
    """

    require_catalog_writes(request)
    concept_id = validate_text_field("concept id", payload.concept_id, max_chars=200)

    try:
        from knowledge_graph import upsert_concept

        concept = upsert_concept(
            concept_id=concept_id,
            display_name=payload.display_name or concept_id,
            domain=payload.domain or "general",
            subdomain=payload.subdomain,
            concept_type=payload.concept_type,
            risk_level=payload.risk_level,
            description=payload.description,
        )
        return {"ok": True, "concept": to_dict(concept)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/concepts/relate")
def relate_concepts(payload: ConceptRelationRequest, request: Request) -> Dict[str, Any]:
    require_catalog_writes(request)
    from_concept_id = validate_text_field("from concept id", payload.from_concept_id, max_chars=200)
    to_concept_id = validate_text_field("to concept id", payload.to_concept_id, max_chars=200)

    try:
        from knowledge_graph import add_relationship

        relationship = add_relationship(
            from_concept_id=from_concept_id,
            to_concept_id=to_concept_id,
            relationship_type=payload.relationship_type,
            strength=payload.strength,
        )
        return {"ok": True, "relationship": to_dict(relationship)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.get("/api/concepts/{concept_id}/prerequisites")
def concept_prerequisites(concept_id: str) -> Dict[str, Any]:
    from knowledge_graph import get_prerequisites

    chain = get_prerequisites(concept_id)
    return {"ok": True, "concept_id": concept_id, "prerequisites": chain}


@app.get("/api/learner/state")
def learner_state(
    request: Request,
    concept_id: str = "",
    user_email: Optional[str] = None,
) -> Dict[str, Any]:
    """The combined mastery + confidence + misconception view a teaching
    prompt should read before deciding how to respond (see
    learner_model.get_learner_state)."""

    _, learner = require_learner(request, user_email)
    clean_concept_id = validate_text_field("concept id", concept_id, max_chars=200)

    if not clean_concept_id:
        return {"ok": False, "error": "concept_id is required."}

    from learner_model import get_learner_state

    return {"ok": True, **get_learner_state(learner.learner_id, clean_concept_id)}


@app.get("/api/learner/diagnose")
def learner_diagnose(
    request: Request,
    concept_id: str = "",
    user_email: Optional[str] = None,
) -> Dict[str, Any]:
    """Principle 7: find the smallest broken prerequisite link for a
    concept the learner is stuck on, instead of restarting the topic."""

    _, learner = require_learner(request, user_email)
    clean_concept_id = validate_text_field("concept id", concept_id, max_chars=200)

    if not clean_concept_id:
        return {"ok": False, "error": "concept_id is required."}

    from learner_model import diagnose_gap

    diagnosis = diagnose_gap(learner.learner_id, clean_concept_id)
    return {"ok": True, "concept_id": clean_concept_id, "diagnosis": diagnosis}


@app.post("/api/misconceptions")
def record_misconception_endpoint(payload: MisconceptionRequest, request: Request) -> Dict[str, Any]:
    _, learner = require_learner(request, payload.user_email)
    if not learner.remember_progress:
        return {"ok": True, "status": "not_saved", "misconception": None,
                "message": "Progress saving is off, so this was not stored."}
    concept_id = validate_text_field("concept id", payload.concept_id, max_chars=200)
    description = validate_text_field(
        "description", payload.description, max_chars=SECURITY_CONFIG.max_text_chars
    )

    from learner_model import record_misconception

    misconception = record_misconception(
        user_id=learner.learner_id,
        concept_id=concept_id,
        description=description,
        source_event_id=payload.source_event_id,
    )
    return {"ok": True, "misconception": to_dict(misconception)}


@app.get("/api/misconceptions")
def list_misconceptions_endpoint(
    request: Request,
    concept_id: Optional[str] = None,
    status: str = "active",
    user_email: Optional[str] = None,
) -> Dict[str, Any]:
    _, learner = require_learner(request, user_email)

    from learner_model import list_misconceptions

    misconceptions = list_misconceptions(learner.learner_id, concept_id, status=status)
    return {"ok": True, "misconceptions": [to_dict(item) for item in misconceptions]}


@app.post("/api/misconceptions/{misconception_id}/resolve")
def resolve_misconception_endpoint(
    misconception_id: int, payload: MisconceptionResolveRequest, request: Request
) -> Dict[str, Any]:
    from learner_model import resolve_misconception

    _, learner = require_learner(request, payload.user_email)
    note = validate_text_field("resolution note", payload.resolution_note, max_chars=1000, required=False)

    if not resolve_misconception(misconception_id, user_id=learner.learner_id, resolution_note=note):
        raise HTTPException(status_code=404, detail="No active misconception with that id for this learner.")

    return {"ok": True, "status": "resolved"}


@app.post("/api/quick-answer")
def quick_answer(payload: QuickAnswerRequest, request: Request) -> Dict[str, Any]:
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

    # Care comes first: someone who is struggling gets support, not a
    # lesson or a "can't process that" block.
    care_reply = care_response(message)
    if care_reply:
        return care_reply

    safety_decision = check_text_safety(message)
    if not safety_decision.allowed:
        return safety_block(safety_decision)

    # Asking counts, even when OpenDoor has no notes on it yet; declined
    # requests (above) don't. Counts only, never the text.
    count_activity(request, "question", payload.user_email)

    sex_ed_reply = sex_ed_response(message)
    if sex_ed_reply:
        return sex_ed_reply

    firearm_reply = firearm_safety_response(message)
    if firearm_reply:
        return firearm_reply

    try:
        from quick_answer_engine import build_quick_answer, format_quick_answer

        contextual_message = build_contextual_query(message, history=history)
        result = build_quick_answer(contextual_message)
        # Conversation-dataset matches are internal retrieval notes (with
        # dataset file paths); they shape routing but are never shown to the
        # learner as part of their answer.
        formatted = format_quick_answer(result)

        not_in_notes = getattr(result, "answer_type", "") in {"unknown_quick_answer", "clarification"}
        if not_in_notes and ai_tutor_configured():
            model_reply = ask_model(message)
            if model_reply:
                return model_answer_response(model_reply)

        return {
            "status": "answered",
            "title": getattr(result, "title", "Quick Answer"),
            "answer": formatted,
            "raw": to_dict(result),
            "next_actions": ["Explain simpler", "Give example", "Quiz me", "Build lesson"],
            "source_note": (
                "From OpenDoor's notes."
                if getattr(result, "answer_type", "") not in {"unknown_quick_answer", "clarification"}
                else "Not in OpenDoor's notes yet."
            ),
        }

    except Exception as error:
        fallback = fallback_quick_answer(message)
        fallback["engine_error"] = str(error)
        return fallback


@app.post("/api/lesson")
def build_lesson(payload: LessonRequest, request: Request) -> Dict[str, Any]:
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

    care_reply = care_response(f"{topic} {goal}")
    if care_reply:
        return care_reply

    safety_decision = check_topic_request(topic, goal)
    if not safety_decision.allowed:
        return safety_block(safety_decision)

    # Sex-ed questions get the same careful health-class card as quick
    # answers, never a generated lesson.
    sex_ed_reply = sex_ed_response(topic)
    if sex_ed_reply:
        return sex_ed_reply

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
        count_activity(request, "lesson", payload.user_email)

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
def homework_review(payload: HomeworkReviewRequest, request: Request) -> Dict[str, Any]:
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
    user_email = normalize_user_email(payload.user_email)

    safety_decision = check_text_safety(f"{topic}\n{response}")
    if not safety_decision.allowed:
        return safety_block(safety_decision)

    try:
        from homework_grader import format_homework_review, review_homework_response

        review = review_homework_response(topic=topic, response=response)

        learner = optional_learner(request, payload.user_email)

        try:
            from growth_engine import record_evidence

            if learner is None or not learner.remember_progress:
                raise LookupError("progress saving is off")

            concept_id, domain = homework_concept(topic)
            quality = HOMEWORK_QUALITY.get(review.label, 1)
            record_evidence(
                user_id=learner.learner_id,
                concept_id=concept_id,
                concept_name=topic,
                domain=domain,
                correct=quality >= 4,
                quality=quality,
                evidence_type="homework_review",
                note=review.label,
            )
            count_activity(request, "homework_review", payload.user_email)
        except Exception:
            # Growth tracking is best-effort: a storage problem here should
            # never block returning the homework review itself.
            pass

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
    from security.learner_privacy import learner_id

    # Logs carry the pseudonymous id, never the email.
    actor = learner_id(normalize_user_email(payload.user_email))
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


# Homework review labels on the SM-2 0-5 scale. "needs_more_detail" is
# partial credit (3), not a pass: it moves mastery a little and is not
# counted as a successful recall.
HOMEWORK_QUALITY = {
    "strong_beta_review": 4,
    "needs_more_detail": 3,
    "incomplete": 1,
}


def slugify_concept(text: str) -> str:
    """Stable concept id from free-text topic: "SQL JOINs!" -> "sql_joins"."""

    cleaned = "".join(char if char.isalnum() else " " for char in str(text or "").lower())
    return "_".join(cleaned.split())[:120] or "general"


def homework_concept(topic: str) -> tuple[str, str]:
    """Map a homework topic to (concept_id, domain).

    Uses the knowledge graph when the topic matches a registered concept,
    so evidence lands on the same id the graph and learner model use;
    otherwise a slug of the topic under the "general" domain.
    """

    concept_id = slugify_concept(topic)

    try:
        from knowledge_graph import get_concept

        concept = get_concept(concept_id)
        if concept:
            return concept.concept_id, concept.domain
    except Exception:
        pass

    return concept_id, "general"


@app.post("/api/session/close")
def close_session(payload: SessionCloseRequest, request: Request) -> Dict[str, Any]:
    """Persist a compact memory packet for this user before a fresh session starts.

    This is the FastAPI-path equivalent of the Streamlit
    ``start_new_lightweight_session`` flow: it does not keep a transcript,
    it stores the small summary described in handoff section 5 so
    ``/api/home`` can resume the learner correctly next time.
    """

    _, learner = require_learner(request, payload.user_email)

    if not learner.remember_progress:
        return {
            "ok": True,
            "status": "not_saved",
            "session_id": None,
            "message": "Progress saving is off, so this session was not stored.",
        }

    active_topic = validate_text_field(
        "active topic", payload.active_topic, max_chars=SECURITY_CONFIG.max_text_chars, required=False
    )
    last_summary = validate_text_field(
        "last summary", payload.last_summary, max_chars=SECURITY_CONFIG.max_text_chars, required=False
    )
    next_best_action = validate_text_field(
        "next best action", payload.next_best_action, max_chars=300, required=False
    )

    weak_spots = [
        cleaned
        for item in payload.weak_spots[:10]
        if (cleaned := validate_text_field("weak spot", item, max_chars=200, required=False))
    ]
    strong_spots = [
        cleaned
        for item in payload.strong_spots[:10]
        if (cleaned := validate_text_field("strong spot", item, max_chars=200, required=False))
    ]
    recent_events = [
        cleaned
        for item in payload.recent_events[:8]
        if (cleaned := validate_text_field("recent event", item, max_chars=300, required=False))
    ]

    snapshot = save_session_snapshot_for_user(
        user_email=learner.learner_id,
        active_topic=active_topic,
        last_summary=last_summary,
        weak_spots=weak_spots,
        strong_spots=strong_spots,
        recent_events=recent_events,
        next_best_action=next_best_action,
    )
    count_activity(request, "session_saved", payload.user_email)

    return {
        "ok": True,
        "status": "saved",
        "session_id": snapshot.session_id,
        "message": "Session snapshot saved. The next fresh session will resume from here.",
    }


@app.get("/api/achievements")
def achievements_endpoint(request: Request) -> Dict[str, Any]:
    """This learner's achievements, from real activity counts and growth.
    With progress saving off, all are locked and the response says why."""

    from achievements import list_achievements

    _, learner = require_learner(request)
    return {
        "ok": True,
        "remember_progress": learner.remember_progress,
        "achievements": list_achievements(learner.learner_id if learner.remember_progress else None),
    }


@app.post("/api/learner/claim")
def claim_learner_endpoint(payload: LearnerClaimRequest) -> Dict[str, Any]:
    """Set up this email on this device after the learner accepts the terms.

    Returns the learner key once. The frontend keeps it on the device and
    sends it with every request for this learner's data.
    """

    from security.learner_privacy import LearnerAuthError, claim_learner

    if not payload.age_13_or_older:
        raise HTTPException(status_code=403, detail="OpenDoor is for people 13 and older.")

    email = normalize_user_email(payload.user_email)
    try:
        key = claim_learner(email, payload.accept_terms_version, remember_progress=payload.remember_progress)
    except LearnerAuthError as error:
        raise HTTPException(status_code=error.status, detail=str(error))

    return {"ok": True, "learner_key": key, "remember_progress": payload.remember_progress}


@app.post("/api/learner/accept-terms")
def accept_terms_endpoint(request: Request) -> Dict[str, Any]:
    from security.learner_privacy import LearnerAuthError, accept_new_terms

    try:
        accept_new_terms(learner_email_from(request), request.headers.get(LEARNER_KEY_HEADER, ""))
    except LearnerAuthError as error:
        raise HTTPException(status_code=error.status, detail=str(error))
    return {"ok": True}


@app.get("/api/privacy/settings")
def privacy_settings(request: Request) -> Dict[str, Any]:
    from security.learner_privacy import RETENTION_CHOICES

    _, learner = require_learner(request)
    return {
        "ok": True,
        "remember_progress": learner.remember_progress,
        "retention_days": learner.retention_days,
        "retention_choices": list(RETENTION_CHOICES),
        "terms_version": learner.terms_version,
        "accepted_at": learner.accepted_at,
    }


@app.post("/api/privacy/settings")
def update_privacy_settings(payload: PrivacySettingsRequest, request: Request) -> Dict[str, Any]:
    from security.learner_privacy import update_settings

    _, learner = require_learner(request)
    try:
        learner = update_settings(learner, payload.remember_progress, payload.retention_days)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return {
        "ok": True,
        "remember_progress": learner.remember_progress,
        "retention_days": learner.retention_days,
        "message": (
            "Saved."
            if learner.remember_progress
            else "Progress saving is off. Everything already stored about your learning was erased."
        ),
    }


@app.get("/api/privacy/export")
def privacy_export(request: Request) -> Dict[str, Any]:
    """Everything OpenDoor stores about this learner, in readable form."""

    from security.learner_privacy import export_learner_data

    _, learner = require_learner(request)
    return {"ok": True, "data": export_learner_data(learner)}


@app.post("/api/privacy/delete")
def privacy_delete(payload: DeleteRequestRequest, request: Request) -> Dict[str, Any]:
    """Erase this learner's data and device key immediately.

    No admin step: the learner holds the key, so the learner decides. The
    audit log records only that a deletion happened, under the
    pseudonymous id, with no reason text or email.
    """

    from security.learner_privacy import delete_learner_completely

    _, learner = require_learner(request, payload.user_email)
    counts = delete_learner_completely(learner)

    try:
        from security.audit_log import write_audit_event

        write_audit_event(
            event_type="privacy:deleted",
            actor=learner.learner_id,
            status="applied",
            message="Learner erased their data.",
            metadata={key: value for key, value in counts.items()},
        )
    except Exception:
        pass

    return {
        "ok": True,
        "status": "deleted",
        "deleted": counts,
        "message": "Everything OpenDoor stored about you has been erased, including this device's key.",
    }


# ---------- React app (production) ----------
# In production the API also serves the built React app from frontend/dist,
# so the page and the API share one origin: no CORS, and the learner's
# browser never talks to any other host.

FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

# Only this origin, no third parties. 'unsafe-inline' styles are needed by
# the animation library's inline style attributes; scripts stay 'self' only.
SPA_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def spa_response(path: Path):
    from starlette.responses import FileResponse

    response = FileResponse(path)
    response.headers["Content-Security-Policy"] = SPA_CONTENT_SECURITY_POLICY
    if path.name == "index.html":
        response.headers["Cache-Control"] = "no-store"
    else:
        # Built assets have content hashes in their names, so they never change.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.get("/{full_path:path}", include_in_schema=False)
def serve_react_app(full_path: str):
    if full_path.startswith("api/") or not (FRONTEND_DIST / "index.html").exists():
        raise HTTPException(status_code=404, detail="Not found.")

    requested = (FRONTEND_DIST / full_path).resolve()
    if full_path and requested.is_file() and FRONTEND_DIST.resolve() in requested.parents:
        return spa_response(requested)

    # Any other path is a page inside the React app.
    return spa_response(FRONTEND_DIST / "index.html")
