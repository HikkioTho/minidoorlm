import html
import os
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from assignment_builder import build_assignment
from beta_config import get_beta_config
from achievement_engine import evaluate_basic_achievements, load_achievements
from ai_quality_rules import get_quality_rules
from session_memory import load_latest_snapshot, start_new_lightweight_session
from opendoor_theme import inject_global_theme
from yggdrasil_ui import get_realm_by_id, render_yggdrasil_shell
from security.access_control import can_view_admin_page, can_view_profile, is_admin_user, normalize_email
from security.audit_log import log_admin_access, log_profile_access, write_audit_event
from security.profile_privacy import profile_to_admin_view, profile_to_owner_view, redact_profile_for_public
from beta_health_check import run_beta_health_check
from conversation_dataset_loader import (
    build_contextual_query,
    conversation_dataset_status,
    format_conversation_context,
    retrieve_conversation_context,
)
from beta_logger import log_beta_error, log_beta_event, safe_error_message
from engagement_engine import (
    build_celebration_moment,
    build_mastery_map_preview,
    build_mood_energy_check,
    build_onboarding_card,
    build_path_direction,
    build_session_summary,
    build_transparency_card,
    detect_basic_frustration,
)
from homework_grader import format_homework_review, review_homework_response
from intent_normalizer import normalize_intent
from learning_guard import check_profile_fields, check_text_safety, check_topic_request
from minidoor_persona import format_tutor_feedback
from quick_answer_engine import build_quick_answer, format_quick_answer
from rag_retriever import retrieve_relevant_chunks
from student_profile import (
    build_profile,
    list_profiles,
    load_profile,
    save_profile,
)
from upload_manager import save_uploaded_file


st.set_page_config(
    page_title="OpenDoor Beta",
    page_icon="OD",
    layout="wide",
)

CONFIG = get_beta_config()


def init_state():
    defaults = {
        "chat_history": [],
        "assignment": None,
        "retrieved_chunks": [],
        "last_topic": "",
        "profile": None,
        "onboarding_card": None,
        "celebration": None,
        "session_energy": "Normal lesson",
        "home_input": "",
        "home_review_text": "",
        "home_enter_autorun": False,
        "active_page": "Home",
        "active_realm": "",
        "last_snapshot": None,
        "achievement_updates": [],
        "session_started_logged": False,
        "profile_view_logged_for": "",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def request_home_autorun():
    st.session_state["home_enter_autorun"] = True


def clear_home_action_state():
    st.session_state["home_input"] = ""
    st.session_state["home_review_text"] = ""
    st.session_state["home_input_box"] = ""
    st.session_state["home_review_box"] = ""
    st.session_state["home_enter_autorun"] = False


def install_home_enter_submit_bridge() -> None:
    components.html(
        """
        <script>
        const inputLabel = "What do you want to learn, ask, or review?";
        const runLabel = "Run OpenDoor";

        function findStartInput() {
            return Array.from(window.parent.document.querySelectorAll('input[type="text"]'))
                .find((element) => element.getAttribute("aria-label") === inputLabel);
        }

        function findRunButton() {
            return Array.from(window.parent.document.querySelectorAll("button"))
                .find((button) => (button.innerText || "").trim() === runLabel);
        }

        function submitPromptThroughPython(input) {
            const prompt = (input.value || "").trim();
            if (!prompt) {
                const button = findRunButton();
                if (button && !button.disabled) {
                    button.click();
                }
                return;
            }

            const parentWindow = input.ownerDocument.defaultView || window.parent;
            const nextUrl = new URL(parentWindow.location.href);
            nextUrl.searchParams.set("home_enter_prompt", prompt);
            parentWindow.location.assign(nextUrl.toString());
        }

        function bindEnterSubmit() {
            const input = findStartInput();
            if (!input) {
                return;
            }

            if (input.dataset.odEnterSubmitVersion === "query-param-v2") {
                return;
            }

            input.dataset.odEnterSubmitBound = "true";
            input.dataset.odEnterSubmitVersion = "query-param-v2";
            const handler = (event) => {
                if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) {
                    return;
                }

                event.preventDefault();
                event.stopPropagation();
                submitPromptThroughPython(input);
            };
            input.addEventListener("keydown", handler, true);
            input.addEventListener("keyup", handler, true);
        }

        bindEnterSubmit();
        new MutationObserver(bindEnterSubmit).observe(window.parent.document.body, {
            childList: true,
            subtree: true,
        });
        </script>
        """,
        height=0,
    )


def get_active_profile():
    return st.session_state.get("profile")


def get_current_user_email() -> str:
    value = st.session_state.get("user_email") or os.getenv("OPENDOOR_LOCAL_USER_EMAIL")
    return normalize_email(value or "local_beta_user@example.local")


def is_local_beta_environment() -> bool:
    environment = str(CONFIG.environment or "").strip().lower()
    return environment not in {"production", "prod"}


def current_user_is_admin() -> bool:
    return is_admin_user(get_current_user_email())


def get_profile_owner_email(profile) -> str:
    if not profile:
        return ""

    if isinstance(profile, dict):
        owner_email = profile.get("owner_email", "")
    else:
        owner_email = getattr(profile, "owner_email", "")

    return normalize_email(owner_email)


def get_visible_profile_names_for_current_user():
    current_email = get_current_user_email()
    visible_profiles = []

    for profile_name in list_profiles():
        try:
            profile = load_profile(profile_name)
        except Exception:
            continue

        owner_email = get_profile_owner_email(profile)

        if can_view_profile(current_email, owner_email):
            visible_profiles.append(profile_name)

    return visible_profiles


def log_session_start_once() -> None:
    if st.session_state.get("session_started_logged"):
        return

    actor = get_current_user_email()
    write_audit_event(
        event_type="session_started",
        actor=actor,
        status="allowed",
        message="OpenDoor beta session started.",
        metadata={"environment": CONFIG.environment},
    )
    st.session_state["session_started_logged"] = True


def inject_clean_css():
    st.markdown(
        """
        <style>
        :root {
            --od-ink: #f8efe5;
            --od-ink-soft: rgba(248, 239, 229, 0.74);
            --od-plum-night: #201522;
            --od-warm-plum: #3a283c;
            --od-mauve: #6d526c;
            --od-lavender: #d8b7d8;
            --od-rose: #e6beb7;
            --od-parchment: #f3e8dc;
            --od-moss: #9daa8a;
            --od-border: rgba(230, 190, 183, 0.34);
            --od-surface: rgba(50, 33, 52, 0.72);
            --od-surface-soft: rgba(243, 232, 220, 0.075);
        }

        .stApp {
            background:
                linear-gradient(145deg, rgba(32, 21, 34, 0.98) 0%, rgba(58, 40, 60, 0.96) 43%, rgba(86, 63, 83, 0.94) 100%),
                repeating-linear-gradient(115deg, rgba(243, 232, 220, 0.045) 0 1px, transparent 1px 22px);
            color: var(--od-ink);
        }

        .stApp::before {
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            background:
                linear-gradient(30deg, rgba(216, 183, 216, 0.10), transparent 34%, rgba(230, 190, 183, 0.08) 64%, transparent),
                repeating-linear-gradient(0deg, rgba(255,255,255,0.018) 0 1px, transparent 1px 4px);
            opacity: 0.82;
        }

        .block-container {
            padding-top: 2rem;
            padding-bottom: 4rem;
            max-width: 1120px;
        }

        h1, h2, h3 {
            color: var(--od-parchment);
            letter-spacing: 0;
        }

        p, li, label, span {
            letter-spacing: 0;
        }

        div[data-testid="stAlert"] {
            border-radius: 8px;
            border-color: var(--od-border);
            background-color: rgba(243, 232, 220, 0.08);
        }

        section[data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, rgba(32, 21, 34, 0.96), rgba(54, 38, 56, 0.94)),
                repeating-linear-gradient(90deg, rgba(243, 232, 220, 0.035) 0 1px, transparent 1px 18px);
            border-right: 1px solid var(--od-border);
        }

        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
            color: var(--od-ink-soft);
        }

        .od-app-header {
            padding: 0.7rem 0 1.1rem 0;
            border-bottom: 1px solid rgba(230, 190, 183, 0.22);
            margin-bottom: 0.9rem;
        }

        .od-app-title {
            margin: 0;
            font-size: clamp(2rem, 5vw, 3.8rem);
            line-height: 1;
            color: var(--od-parchment);
            font-weight: 800;
        }

        .od-app-subtitle {
            margin-top: 0.4rem;
            color: var(--od-lavender);
            font-size: 1rem;
        }

        .od-hero {
            border: 1px solid var(--od-border);
            border-radius: 8px;
            padding: 1.15rem 1.25rem;
            margin: 0.75rem 0 1rem 0;
            background:
                linear-gradient(135deg, rgba(243, 232, 220, 0.11), rgba(216, 183, 216, 0.07)),
                rgba(32, 21, 34, 0.44);
            box-shadow: 0 18px 42px rgba(20, 12, 22, 0.24);
        }

        .od-hero h3 {
            margin-top: 0;
        }

        .od-muted {
            color: var(--od-ink-soft);
            font-size: 0.92rem;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--od-border);
            border-radius: 8px;
            background: var(--od-surface-soft);
        }

        .stButton > button {
            border-radius: 8px;
            border: 1px solid rgba(216, 183, 216, 0.44);
            background: linear-gradient(135deg, rgba(216, 183, 216, 0.22), rgba(230, 190, 183, 0.16));
            color: var(--od-parchment);
            box-shadow: 0 8px 20px rgba(20, 12, 22, 0.22);
        }

        .stButton > button:hover {
            border-color: rgba(243, 232, 220, 0.62);
            background: linear-gradient(135deg, rgba(216, 183, 216, 0.30), rgba(157, 170, 138, 0.18));
            color: #fff7ef;
        }

        textarea, input {
            border-radius: 8px !important;
        }

        div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] {
            border-color: rgba(230, 190, 183, 0.28) !important;
        }

        [data-testid="stProgress"] > div > div {
            background-color: var(--od-moss);
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

            .od-app-title {
                font-size: 2.25rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_app_header():
    st.markdown(
        """
        <div class="od-app-header">
            <h1 class="od-app-title">OpenDoor</h1>
            <div class="od-app-subtitle">Open the door. Find your house.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_health_check():
    if not CONFIG.show_admin_diagnostics:
        return

    actor = get_current_user_email()

    if not can_view_admin_page(actor):
        log_admin_access(actor, "Admin Diagnostics", False)
        return

    log_admin_access(actor, "Admin Diagnostics", True)

    with st.expander("Admin Diagnostics", expanded=False):
        health = run_beta_health_check()

        if health.passed:
            st.success("Required beta folders are ready.")
        else:
            st.error("Beta health check failed.")

        for error in health.errors:
            st.error(error)

        for warning in health.warnings:
            st.warning(warning)


def show_sidebar():
    current_email = get_current_user_email()
    profile = get_active_profile()
    active_realm_id = st.session_state.get("active_realm") or "study"
    active_realm = get_realm_by_id(active_realm_id) or get_realm_by_id("study")

    st.sidebar.markdown(
        """
        <div class="od-sidebar-brand">
            <div class="od-small">Open the door. Find your house.</div>
            <div class="od-sidebar-title">OpenDoor</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if is_local_beta_environment():
        st.sidebar.text_input(
            "Current user",
            value=current_email,
            key="user_email",
        )

    st.sidebar.markdown(
        f"""
        <div class="od-side-panel is-current-realm">
            <div class="od-side-label">Current realm</div>
            <div class="od-side-value">{active_realm['realm']} / {active_realm['title']}</div>
            <div class="od-side-note">{active_realm['description']}</div>
            <div class="od-realm-active"><span></span>Active</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if profile:
        st.sidebar.markdown(
            f"""
            <div class="od-side-panel">
                <div class="od-side-label">Profile</div>
                <div class="od-side-value">{profile.name}</div>
                <div class="od-side-note">{profile.level}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            """
            <div class="od-side-panel">
                <div class="od-side-label">Profile</div>
                <div class="od-side-value">No profile yet</div>
                <div class="od-side-note">Quick answers still work. Profile memory unlocks adaptive lessons.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    dataset_status = conversation_dataset_status()
    st.sidebar.markdown(
        f"""
        <div class="od-side-panel">
            <div class="od-side-label">Conversation memory</div>
            <div class="od-side-value">{dataset_status['examples']} examples</div>
            <div class="od-side-note">{dataset_status['files']} local dataset files loaded.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    question_count = sum(
        1
        for item in st.session_state.get("chat_history", [])
        if item.get("role") == "user"
    )
    session_count = len(st.session_state.get("session_snapshots", [])) + 1
    raw_streak = 0
    if profile:
        raw_streak = (
            getattr(profile, "streak_days", 0)
            or getattr(profile, "current_streak", 0)
            or getattr(profile, "streak", 0)
            or 0
        )
    try:
        streak_days = int(raw_streak)
    except (TypeError, ValueError):
        streak_days = 0

    st.sidebar.markdown(
        f"""
        <div class="od-side-panel od-side-stats">
            <div class="od-side-label">Today</div>
            <div class="od-stat-row"><span>Sessions</span><strong>{session_count}</strong></div>
            <div class="od-stat-row"><span>Questions</span><strong>{question_count}</strong></div>
            <div class="od-stat-row"><span>Streak</span><strong>{streak_days} days</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    log_session_start_once()

    page_options = [
        "Home",
        "Chat",
        "Profile",
        "Study + Homework",
        "Achievements",
        "Build Rules",
    ]

    if current_user_is_admin():
        page_options.append("Fix Logs")
        st.sidebar.markdown('<div class="od-side-chip">Admin mode</div>', unsafe_allow_html=True)

    current_page = st.session_state.get("active_page", "Home")

    if current_page not in page_options:
        current_page = "Home"

    st.sidebar.markdown("### Navigation doors")
    page = st.sidebar.radio(
        "Navigation doors",
        page_options,
        index=page_options.index(current_page),
        label_visibility="collapsed",
    )

    st.session_state["active_page"] = page

    st.sidebar.markdown("### Session")

    if st.sidebar.button("Start New Session", use_container_width=True):
        snapshot = start_new_lightweight_session(st.session_state)
        write_audit_event(
            event_type="new_session_started",
            actor=get_current_user_email(),
            status="allowed",
            message="New lightweight session started.",
            metadata={"snapshot_id": snapshot.session_id},
        )
        profile = get_active_profile()
        updates = evaluate_basic_achievements("new_session_started", profile=profile)
        st.session_state["achievement_updates"] = [
            item.title
            for item in updates
            if item.unlocked and not getattr(item, "metadata_already_unlocked", False)
        ]
        st.sidebar.markdown('<div class="od-side-chip">New session started.</div>', unsafe_allow_html=True)
        st.sidebar.caption(f"Saved snapshot: {snapshot.active_topic or 'general session'}")
        st.rerun()

    st.sidebar.caption("Private/debug doors only appear for admins.")
    return page

def run_quick_answer(message: str, history=None) -> str:
    decision = check_text_safety(message)

    if not decision.allowed:
        restrictions = "\n".join(f"- {item}" for item in decision.restrictions)
        return f"I cannot help with that request.\n\nReason: {decision.reason}\n\n{restrictions}"

    history = history if history is not None else st.session_state.get("chat_history", [])
    contextual_message = build_contextual_query(message, history=history)
    conversation_hits = retrieve_conversation_context(message, history=history, limit=3)

    quick_answer = build_quick_answer(contextual_message)
    profile = get_active_profile()
    formatted = format_quick_answer(quick_answer, profile=profile)
    context_note = format_conversation_context(conversation_hits)

    if context_note:
        formatted += f"\n\n**Local conversation context:**\n{context_note}"

    return formatted


def build_lesson_from_topic(topic: str, use_rag: bool = True):
    profile = get_active_profile()
    intent = normalize_intent(topic)

    if intent.needs_clarification:
        st.warning(intent.clarification_question)

        if intent.suggested_topics:
            st.write("Try one of these instead:")

            for suggestion in intent.suggested_topics:
                st.markdown(f"- {suggestion}")

        return None, []

    if not profile:
        st.warning("Create a profile for full adaptive lesson generation. Quick answers still work without one.")
        return None, []

    decision = check_topic_request(
        topic=topic,
        profile_goals=profile.goals,
    )

    if not decision.allowed:
        st.error(decision.reason)

        for restriction in decision.restrictions:
            st.warning(restriction)

        return None, []

    retrieved_chunks = []

    if use_rag:
        retrieved_chunks = retrieve_relevant_chunks(
            query=topic,
            limit=4,
            knowledge_file=CONFIG.knowledge_file,
        )

    assignment = build_assignment(
        profile=profile,
        topic=topic,
        source_chunks=[chunk.text for chunk in retrieved_chunks],
    )

    st.session_state["assignment"] = assignment
    st.session_state["retrieved_chunks"] = retrieved_chunks
    st.session_state["last_topic"] = topic
    st.session_state["celebration"] = build_celebration_moment(
        event_type="door_unlocked",
        concept=assignment.topic,
    )

    log_beta_event(
        event_type="assignment_created",
        message="Assignment created.",
        metadata={
            "raw_topic": topic,
            "clean_topic": assignment.topic,
            "profile": profile.name,
            "rag_chunks": len(retrieved_chunks),
        },
    )

    return assignment, retrieved_chunks


def show_home_action_center():
    st.markdown(
        """
        <div class="od-hero">
            <h3>Start here</h3>
            <p class="od-muted">
            Ask a quick question, build a lesson, or paste homework.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    enter_prompt = str(st.query_params.get("home_enter_prompt", "") or "").strip()
    if enter_prompt:
        st.session_state["home_input_box"] = enter_prompt
        st.session_state["home_input"] = enter_prompt
        st.session_state["home_enter_autorun"] = True
        try:
            del st.query_params["home_enter_prompt"]
        except KeyError:
            pass
        st.rerun()

    if "home_input_box" not in st.session_state:
        st.session_state["home_input_box"] = st.session_state.get("home_input", "")

    install_home_enter_submit_bridge()

    user_input = st.text_input(
        "What do you want to learn, ask, or review?",
        placeholder="Example: how do I start a plumbing career?",
        key="home_input_box",
        on_change=request_home_autorun,
    )

    st.session_state["home_input"] = user_input

    action = st.radio(
        "What should OpenDoor do?",
        [
            "Quick answer",
            "Build lesson",
            "Review homework",
        ],
        index=0,
        horizontal=True,
    )

    use_rag = st.checkbox(
        "Use source library if available",
        value=True,
        help="Uses approved local source chunks when a knowledge base exists.",
    )

    if action == "Review homework":
        if "home_review_box" not in st.session_state:
            st.session_state["home_review_box"] = st.session_state.get("home_review_text", "")

        review_text = st.text_area(
            "Paste the homework answer or Feynman explanation here",
            height=160,
            key="home_review_box",
        )
        st.session_state["home_review_text"] = review_text

    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        run_button = st.button("Run OpenDoor", type="primary", use_container_width=True)

    with col2:
        clear_button = st.button("Clear", use_container_width=True, on_click=clear_home_action_state)

    if clear_button:
        st.rerun()

    run_requested = run_button or st.session_state.pop("home_enter_autorun", False)

    if not run_requested:
        return

    if not user_input.strip():
        st.error("Type what you want to learn, ask, or review first.")
        return

    try:
        if action == "Quick answer":
            history = list(st.session_state["chat_history"])
            answer = run_quick_answer(user_input, history=history)
            st.session_state["chat_history"].append({"role": "user", "content": user_input})
            st.session_state["chat_history"].append({"role": "assistant", "content": answer})

            with st.container(border=True):
                st.markdown("### Quick answer")
                st.write(answer)

            updates = evaluate_basic_achievements(
                event_type="quick_answer",
                profile=get_active_profile(),
            )
            st.session_state["achievement_updates"] = [
                item.title
                for item in updates
                if item.unlocked and not getattr(item, "metadata_already_unlocked", False)
            ]

            log_beta_event(
                event_type="home_quick_answer",
                message="Home quick answer created.",
                metadata={"message_length": len(user_input)},
            )

        elif action == "Build lesson":
            assignment, retrieved_chunks = build_lesson_from_topic(user_input, use_rag=use_rag)

            if assignment:
                updates = evaluate_basic_achievements(
                    event_type="lesson_built",
                    profile=get_active_profile(),
                    assignment=assignment,
                )
                st.session_state["achievement_updates"] = [
                    item.title
                    for item in updates
                    if item.unlocked and not getattr(item, "metadata_already_unlocked", False)
                ]
                st.success("Lesson built. Scroll down or open Study + Homework to keep working.")
                show_lesson_card(assignment, retrieved_chunks)

        elif action == "Review homework":
            review_text = st.session_state.get("home_review_text", "")

            if not review_text.strip():
                st.error("Paste the homework answer before reviewing.")
                return

            decision = check_text_safety(review_text)

            if not decision.allowed:
                st.error(decision.reason)
                return

            review = review_homework_response(user_input, review_text)
            st.markdown("### Homework review")
            st.write(format_homework_review(review))

            updates = evaluate_basic_achievements(
                event_type="homework_reviewed",
                profile=get_active_profile(),
            )
            st.session_state["achievement_updates"] = [
                item.title
                for item in updates
                if item.unlocked and not getattr(item, "metadata_already_unlocked", False)
            ]

            log_beta_event(
                event_type="homework_reviewed",
                message="Homework reviewed from Home.",
                metadata={"topic_length": len(user_input), "response_length": len(review_text)},
            )

    except Exception as error:
        log_beta_error(
            error=error,
            user_action="home_action_center",
            metadata={"action": action, "message_length": len(user_input)},
        )

        st.error(safe_error_message(error))

        if CONFIG.show_debug_errors:
            st.exception(error)


def _clean_html(value) -> str:
    return html.escape(str(value or ""))


def show_selected_realm_panel(realm_id: str | None) -> None:
    realm = get_realm_by_id(realm_id) or get_realm_by_id("study")
    action = realm.get("action_label", "Use Start Here")
    safe_realm = _clean_html(realm["realm"])
    safe_title = _clean_html(realm["title"])
    safe_description = _clean_html(realm["description"])
    safe_action = _clean_html(action)
    safe_status = _clean_html(realm.get("status", "Ready"))
    st.markdown(
        f"""
        <div class="od-selected-door">
            <div class="od-door-main">
                <div class="od-kicker">Selected door</div>
                <h3>{safe_realm} / {safe_title}</h3>
                <p>{safe_description}</p>
                <div class="od-door-tags">
                    <span class="od-door-tag is-main">{safe_status}</span>
                    <span class="od-door-tag">Adaptive</span>
                    <span class="od-door-tag">Recommended</span>
                </div>
            </div>
            <div class="od-door-detail">
                <div>
                    <span>What it does</span>
                    <p>{safe_description}</p>
                </div>
                <div>
                    <span>Next step</span>
                    <p>{safe_action}</p>
                </div>
            </div>
            <div class="od-door-art" aria-hidden="true">
                <div class="od-door-portal"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_home_world_cards(realm_id: str | None) -> None:
    realm = get_realm_by_id(realm_id) or get_realm_by_id("study")
    assignment = st.session_state.get("assignment")
    latest_snapshot = st.session_state.get("last_snapshot") or load_latest_snapshot()
    chat_history = st.session_state.get("chat_history", [])
    question_count = sum(1 for item in chat_history if item.get("role") == "user")
    achievement_updates = st.session_state.get("achievement_updates", [])

    continue_title = getattr(assignment, "topic", "") or getattr(latest_snapshot, "active_topic", "") or "Build your first path"
    continue_note = f"{realm['title']} - ready"
    recent_title = getattr(latest_snapshot, "active_topic", "") or "No saved session yet"
    recent_note = f"{question_count} questions in this room"
    achievement_title = achievement_updates[-1] if achievement_updates else "First Steps"
    achievement_note = "Open a door or start a session"

    st.markdown(
        f"""
        <div class="od-dashboard-grid">
            <div class="od-dash-card">
                <div class="od-dash-media od-dash-media-path"></div>
                <div>
                    <h4>Continue learning</h4>
                    <strong>{_clean_html(continue_title)}</strong>
                    <p>{_clean_html(continue_note)}</p>
                </div>
            </div>
            <div class="od-dash-card">
                <div class="od-dash-icon is-session"></div>
                <div>
                    <h4>Recent sessions</h4>
                    <strong>{_clean_html(recent_title)}</strong>
                    <p>{_clean_html(recent_note)}</p>
                </div>
            </div>
            <div class="od-dash-card">
                <div class="od-dash-icon is-achievement"></div>
                <div>
                    <h4>Achievements</h4>
                    <strong>{_clean_html(achievement_title)}</strong>
                    <p>{_clean_html(achievement_note)}</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_home_page():
    st.header("Home")
    st.caption("One place to start. Ask, learn, or review.")

    active_realm = st.session_state.get("active_realm") or "study"
    selected_realm = render_yggdrasil_shell(active_realm=active_realm)

    if selected_realm:
        st.session_state["active_realm"] = selected_realm
        active_realm = selected_realm

    show_selected_realm_panel(active_realm)
    show_home_action_center()
    show_home_world_cards(active_realm)
    show_latest_session_snapshot()

    st.divider()

    profile = get_active_profile()
    assignment = st.session_state.get("assignment")
    retrieved_chunks = st.session_state.get("retrieved_chunks", [])

    if not profile:
        with st.container(border=True):
            st.markdown("### No profile yet")
            st.write(
                "Quick answers work now. Create a profile when you want OpenDoor to adapt "
                "to your goals, level, and weak spots."
            )
            st.write("Go to Profile when ready.")
        return

    summary = build_session_summary(profile, assignment)

    st.subheader("Your learner model")

    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.markdown("### Since last session")
            for item in summary.since_last_session:
                st.markdown(f"- {item}")

    with col2:
        with st.container(border=True):
            st.markdown("### Next best action")
            st.write(summary.next_best_action)

            if summary.door_unlocked:
                st.success(summary.door_unlocked)

    with st.expander("Forgetting and repair alerts", expanded=False):
        for item in summary.forgetting_alerts:
            st.markdown(f"- {item}")

    with st.expander("Mastery map preview", expanded=False):
        mastery_nodes = build_mastery_map_preview(profile)

        for node in mastery_nodes:
            with st.container(border=True):
                st.markdown(f"**{node.name}**")
                st.caption(f"Status: {node.status}")
                st.progress(min(max(node.mastery, 0.0), 1.0))
                st.caption(f"Forgetting risk: {node.forgetting_risk:.0%}")
                st.write(node.note)

    mood = build_mood_energy_check()

    with st.expander("Session mode", expanded=False):
        selected_energy = st.radio(
            mood.prompt,
            mood.options,
            horizontal=True,
        )
        st.caption(mood.use_for)
        st.session_state["session_energy"] = selected_energy

    if assignment:
        with st.expander("Why this was assigned", expanded=False):
            transparency = build_transparency_card(profile, assignment, retrieved_chunks)

            st.write(f"**Assigned:** {transparency.assigned}")
            st.write(transparency.why)
            st.markdown("**Learner model used:**")

            for item in transparency.learner_model_used:
                st.markdown(f"- {item}")

            st.caption(transparency.source_note)
            st.caption(transparency.user_can_override)

        with st.expander("Where this could go", expanded=False):
            for path in build_path_direction(assignment.topic):
                st.markdown(f"- {path}")

def show_chat_page():
    st.header("Chat")
    st.caption("Ask quick questions without creating homework or a full course.")

    prompt = st.chat_input("Ask OpenDoor")

    if prompt:
        if not prompt.strip():
            st.error("Type a question first.")
            return

        try:
            history = list(st.session_state["chat_history"])
            answer = run_quick_answer(prompt, history=history)
            st.session_state["chat_history"].append({"role": "user", "content": prompt})
            st.session_state["chat_history"].append({"role": "assistant", "content": answer})
            st.rerun()

        except Exception as error:
            log_beta_error(
                error=error,
                user_action="chat_message",
                metadata={"message_length": len(prompt)},
            )

            st.error(safe_error_message(error))

            if CONFIG.show_debug_errors:
                st.exception(error)

    if st.session_state["chat_history"]:
        st.divider()
        st.subheader("Conversation")

    for entry in st.session_state["chat_history"]:
        with st.chat_message(entry["role"]):
            st.write(entry["content"])


def show_profile_page():
    st.header("Profile")
    st.caption("Create the learner model. This is what lets OpenDoor adapt.")

    current_email = get_current_user_email()
    is_admin = current_user_is_admin()
    existing_profiles = get_visible_profile_names_for_current_user()

    with st.container(border=True):
        st.subheader("Guided start")

        active_profile = get_active_profile()

        name = st.text_input("Name or nickname", value=getattr(active_profile, "name", ""))
        level_options = ["Beginner", "Intermediate", "Advanced"]
        active_level = getattr(active_profile, "level", "Beginner")

        try:
            level_index = level_options.index(active_level)
        except ValueError:
            level_index = 0

        level = st.selectbox("Current level", level_options, index=level_index)

        goals = st.text_area(
            "Why are you here?",
            value=getattr(active_profile, "goals", ""),
            placeholder="Example: I want to start a plumbing career, learn electronics, or pass Security+.",
        )

        analogy_preferences = st.text_area(
            "What examples help you learn?",
            value=getattr(active_profile, "analogy_preferences", ""),
            placeholder="Example: gaming, cars, electronics, real projects, money examples.",
        )

        weak_topics = st.text_area(
            "What feels weak or confusing?",
            value=", ".join(getattr(active_profile, "weak_topics", [])),
            placeholder="Example: algebra, tools, circuits, networking, code errors",
        )

        strong_topics = st.text_area(
            "What do you already feel good at?",
            value=", ".join(getattr(active_profile, "strong_topics", [])),
            placeholder="Example: Python basics, hands-on work, troubleshooting",
        )

        current_streak = st.number_input(
            "Current streak",
            min_value=0,
            value=int(getattr(active_profile, "current_streak", 0)),
        )

        last_review_date = st.text_input(
            "Last review date",
            value=getattr(active_profile, "last_review_date", "") or "",
            placeholder="Optional. Example: 2026-06-29",
        )

        if st.button("Save Profile", type="primary"):
            try:
                decision = check_profile_fields(
                    name=name,
                    level=level,
                    goals=goals,
                    analogy_preferences=analogy_preferences,
                    weak_topics=weak_topics,
                    strong_topics=strong_topics,
                )

                if not decision.allowed:
                    st.error(decision.reason)

                    for restriction in decision.restrictions:
                        st.warning(restriction)

                    return

                profile = build_profile(
                    name=name,
                    level=level,
                    goals=goals,
                    analogy_preferences=analogy_preferences,
                    weak_topics_raw=weak_topics,
                    strong_topics_raw=strong_topics,
                    current_streak=current_streak,
                    last_review_date=last_review_date or None,
                    owner_email=current_email,
                )

                if CONFIG.allow_profile_saving:
                    save_profile(profile)
                    st.success("Profile saved.")
                else:
                    st.info("Profile saving is disabled in this environment.")

                st.session_state["profile"] = profile
                log_profile_access(current_email, get_profile_owner_email(profile) or current_email, True)

                seed_topic = profile.weak_topics[0] if profile.weak_topics else profile.goals

                onboarding_card = build_onboarding_card(
                    name=profile.name,
                    learner_reason=profile.goals,
                    starting_topic=seed_topic,
                    level=profile.level,
                    analogy_preferences=profile.analogy_preferences,
                )

                st.session_state["onboarding_card"] = onboarding_card
                updates = evaluate_basic_achievements(
                    event_type="profile_saved",
                    profile=profile,
                )
                st.session_state["achievement_updates"] = [
                    item.title
                    for item in updates
                    if item.unlocked and not getattr(item, "metadata_already_unlocked", False)
                ]


                log_beta_event(
                    event_type="profile_saved",
                    message="Profile created or updated.",
                    metadata={
                        "name": profile.name,
                        "level": profile.level,
                    },
                )

            except Exception as error:
                log_beta_error(
                    error=error,
                    user_action="save_profile",
                    metadata={"name": name},
                )

                st.error(safe_error_message(error))

                if CONFIG.show_debug_errors:
                    st.exception(error)

    if existing_profiles:
        expander_title = "Admin profile inspector" if is_admin else "Load your profile"

        with st.expander(expander_title, expanded=False):
            selected_name = st.selectbox("Saved profiles", existing_profiles)

            if st.button("Load Profile"):
                try:
                    profile = load_profile(selected_name)
                    owner_email = get_profile_owner_email(profile)
                    allowed = can_view_profile(current_email, owner_email)
                    log_profile_access(current_email, owner_email or selected_name, allowed)

                    if not allowed:
                        write_audit_event(
                            event_type="access_denied",
                            actor=current_email,
                            status="denied",
                            message="Profile load denied.",
                            metadata={"requested_profile": selected_name},
                        )
                        st.warning("You can only view your own learner profile.")
                        st.json(redact_profile_for_public(profile))
                        return

                    st.session_state["profile"] = profile
                    st.success(f"Loaded {profile.name}")

                    if is_admin:
                        log_admin_access(current_email, "Admin profile inspector", True)
                        st.json(profile_to_admin_view(profile))

                    log_beta_event(
                        event_type="profile_loaded",
                        message="Profile loaded.",
                        metadata={"name": profile.name},
                    )

                except Exception as error:
                    log_beta_error(
                        error=error,
                        user_action="load_profile",
                        metadata={"selected_name": selected_name},
                    )
                    st.error(safe_error_message(error))

    profile = get_active_profile()

    if profile:
        st.divider()
        st.subheader("Your starting point")

        owner_email = get_profile_owner_email(profile) or current_email
        allowed = can_view_profile(current_email, owner_email)
        log_key = f"{current_email}:{owner_email}:{allowed}"

        if st.session_state.get("profile_view_logged_for") != log_key:
            log_profile_access(current_email, owner_email, allowed)
            st.session_state["profile_view_logged_for"] = log_key

        if not allowed:
            write_audit_event(
                event_type="access_denied",
                actor=current_email,
                status="denied",
                message="Profile render denied.",
                metadata={"owner": owner_email},
            )
            st.warning("This learner profile is private.")
            st.json(redact_profile_for_public(profile))
            return

        profile_view = profile_to_admin_view(profile) if is_admin else profile_to_owner_view(profile)

        with st.container(border=True):
            st.write(f"**Learner:** {profile_view.get('name', 'Unknown')}")
            st.write(f"**Level:** {profile_view.get('level', 'Not set yet')}")
            st.write(f"**Goal:** {profile_view.get('goals') or 'Not set yet'}")
            st.write(f"**Examples that help:** {profile_view.get('analogy_preferences') or 'Not set yet'}")

            weak_topics = profile_view.get("weak_topics") or []
            strong_topics = profile_view.get("strong_topics") or []

            if weak_topics:
                st.write(f"**Things to repair:** {', '.join(weak_topics)}")

            if strong_topics:
                st.write(f"**Strengths:** {', '.join(strong_topics)}")

        onboarding_card = st.session_state.get("onboarding_card")

        if onboarding_card:
            st.subheader("Your first door")

            with st.container(border=True):
                st.markdown(f"### {onboarding_card.first_door}")
                st.write(onboarding_card.delight_moment)
                st.write(onboarding_card.next_step)


def show_source_note(assignment, retrieved_chunks):
    if retrieved_chunks:
        with st.expander("Sources used", expanded=False):
            for index, chunk in enumerate(retrieved_chunks, start=1):
                st.markdown(f"**Source {index}: {chunk.source_name}**")
                st.caption(f"Chunk ID: {chunk.chunk_id}")
                st.write(chunk.text)
    else:
        st.info(assignment.source_note)


def show_lesson_card(assignment, retrieved_chunks):
    st.header("Lesson Card")

    if assignment.safety_note:
        st.warning(assignment.safety_note)

    with st.container(border=True):
        st.subheader("What OpenDoor understood")
        st.write(assignment.summary_card)

    celebration = st.session_state.get("celebration")

    if celebration:
        with st.container(border=True):
            st.markdown(f"### {celebration.title}")
            st.write(celebration.message)

            if celebration.unlocked:
                st.success(celebration.unlocked)

            st.caption(celebration.next_hint)

    with st.container(border=True):
        st.subheader("Why this matters")
        st.write(assignment.why_this_matters)

    with st.expander("Learn", expanded=True):
        st.write(assignment.virtual_lesson)

    with st.expander("Check before going deeper", expanded=True):
        for item in assignment.prerequisite_check:
            st.markdown(f"- {item}")

    with st.expander("Learning questions", expanded=True):
        st.markdown("**Comprehension**")
        for item in assignment.learning_questions.comprehension:
            st.markdown(f"- {item}")

        st.markdown("**Misconception checks**")
        for item in assignment.learning_questions.misconception_checks:
            st.markdown(f"- {item}")

        st.markdown("**Application**")
        for item in assignment.learning_questions.application:
            st.markdown(f"- {item}")

    with st.expander("Practice", expanded=True):
        for item in assignment.practice_tasks:
            st.markdown(f"- {item}")

    with st.expander("Active recall", expanded=False):
        for item in assignment.active_recall:
            st.markdown(f"- {item}")

        st.markdown("**Feynman prompt**")
        st.write(assignment.feynman_prompt)

    with st.expander("Mini project and review", expanded=False):
        st.markdown("**Mini project**")
        st.write(assignment.mini_project)

        st.markdown("**Review schedule**")
        for item in assignment.review_schedule:
            st.markdown(f"- {item}")

    show_source_note(assignment, retrieved_chunks)


def show_study_page():
    st.header("Study + Homework")
    st.caption("Turn a topic into a lesson, learning questions, practice, and review.")

    profile = get_active_profile()

    if not profile:
        st.warning("Create or load a profile first for personalized lessons.")
        st.info("Quick answers still work from Home or Chat.")
        return

    topic = st.text_input(
        "What do you want to learn?",
        value=st.session_state.get("last_topic", ""),
        placeholder="Example: how do I start a plumbing career?",
    )

    use_rag = st.checkbox(
        "Use local source library if available",
        value=True,
        help="Uses approved local source chunks when the knowledge base exists.",
    )

    if st.button("Build my lesson", type="primary"):
        if not topic.strip():
            st.error("Enter a topic first.")
            return

        try:
            assignment, retrieved_chunks = build_lesson_from_topic(topic, use_rag=use_rag)

            if assignment:
                st.success("Lesson built.")

        except Exception as error:
            log_beta_error(
                error=error,
                user_action="generate_assignment",
                metadata={
                    "topic": topic,
                    "profile": getattr(profile, "name", None),
                },
            )

            st.error(safe_error_message(error))

            if CONFIG.show_debug_errors:
                st.exception(error)

    assignment = st.session_state.get("assignment")
    retrieved_chunks = st.session_state.get("retrieved_chunks", [])

    if assignment:
        st.divider()
        show_lesson_card(assignment, retrieved_chunks)

    st.divider()
    st.header("Upload study material or homework")

    uploaded_file = st.file_uploader(
        "Upload notes, homework, screenshot, PDF, image, or video.",
        type=["txt", "md", "csv", "json", "pdf", "png", "jpg", "jpeg", "webp", "mp4", "mov"],
    )

    if uploaded_file:
        try:
            saved_upload = save_uploaded_file(uploaded_file, owner_email=get_current_user_email())

            st.success("File uploaded.")

            if CONFIG.show_admin_diagnostics and current_user_is_admin():
                st.caption(f"Saved to: {saved_upload.display_path}")

            st.caption(f"Size: {saved_upload.size_bytes} bytes")

            if saved_upload.readable_as_text and saved_upload.text_preview:
                with st.expander("Text preview", expanded=True):
                    st.text(saved_upload.text_preview)
            else:
                st.info("File saved for beta review. Deeper image/PDF/video grading comes later.")

            log_beta_event(
                event_type="file_uploaded",
                message="User uploaded file.",
                metadata={
                    "filename": saved_upload.original_name,
                    "extension": saved_upload.extension,
                    "size_bytes": saved_upload.size_bytes,
                },
            )

        except Exception as error:
            log_beta_error(
                error=error,
                user_action="file_upload",
                metadata={"filename": getattr(uploaded_file, "name", None)},
            )

            st.error(safe_error_message(error))

            if CONFIG.show_debug_errors:
                st.exception(error)

    st.divider()
    st.header("Review my answer")

    assignment_topic = ""
    if assignment:
        assignment_topic = assignment.topic

    review_topic = st.text_input(
        "Homework topic",
        value=assignment_topic,
        placeholder="Example: plumbing fundamentals",
    )

    response = st.text_area(
        "Paste homework answer or Feynman explanation",
        placeholder="Explain the topic in your own words...",
    )

    if st.button("Review response"):
        try:
            if not response.strip():
                st.error("Paste a response first.")
                return

            if len(response) > CONFIG.max_submission_chars:
                st.error(f"Submission is too long. Limit: {CONFIG.max_submission_chars} characters.")
                return

            decision = check_text_safety(response)

            if not decision.allowed:
                st.error(decision.reason)

                for restriction in decision.restrictions:
                    st.warning(restriction)

                return

            review = review_homework_response(
                topic=review_topic,
                response=response,
            )

            st.text(format_homework_review(review))

            frustration_signal = detect_basic_frustration(response)

            if frustration_signal:
                st.warning(frustration_signal)
                st.info(
                    format_tutor_feedback(
                        correct_piece="You submitted enough text for OpenDoor to inspect your reasoning.",
                        weak_piece="The response shows signs that the current explanation may not be landing.",
                        next_step="Try a shorter explanation style or ask OpenDoor to explain it another way.",
                    )
                )

            log_beta_event(
                event_type="homework_reviewed",
                message="Homework response reviewed.",
                metadata={
                    "topic": review_topic,
                    "label": review.label,
                    "score": review.score,
                    "word_count": len(response.split()),
                },
            )

        except Exception as error:
            log_beta_error(
                error=error,
                user_action="homework_review",
                metadata={"topic": review_topic},
            )

            st.error(safe_error_message(error))

            if CONFIG.show_debug_errors:
                st.exception(error)



def show_achievements_page():
    st.header("Achievements")
    st.caption("Goals, unlocked doors, streaks, repair milestones, and builder progress.")

    profile = get_active_profile()
    profile_name = getattr(profile, "name", "local_beta_user") if profile else "local_beta_user"

    achievements = load_achievements(profile_name)
    unlocked = [item for item in achievements.values() if item.unlocked]
    locked = [item for item in achievements.values() if not item.unlocked]

    updates = st.session_state.get("achievement_updates", [])

    if updates:
        st.success("New unlocks: " + ", ".join(updates))

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Unlocked")

        if not unlocked:
            st.info("No achievements unlocked yet. Open a door first.")

        for item in unlocked:
            with st.container(border=True):
                st.markdown(f"### {item.title}")
                st.write(item.description)
                st.caption(f"Category: {item.category}")

                if item.unlocked_at:
                    st.caption(f"Unlocked: {item.unlocked_at}")

    with col2:
        st.subheader("In Progress")

        for item in locked:
            with st.container(border=True):
                st.markdown(f"### {item.title}")
                st.write(item.description)
                st.progress(min(1.0, item.progress / max(1, item.target)))
                st.caption(f"{item.progress}/{item.target} • {item.category}")


def show_build_rules_page():
    st.header("OpenDoor Build Rules")
    st.caption("Rules to avoid generic AI slop, fake confidence, and overbuilt features.")

    for rule in get_quality_rules():
        with st.container(border=True):
            st.markdown(f"### {rule.title}")
            st.write(f"**Rule:** {rule.rule}")
            st.write(f"**Why it matters:** {rule.why_it_matters}")
            st.write(f"**Check:** {rule.check}")

    st.divider()
    st.markdown("### Current direction")
    st.write(
        "Keep Streamlit for the beta shell. Add modular routing, memory-safe sessions, "
        "achievements, and data-backed learning objects first. Move to JavaScript/React only "
        "when the interaction model is proven."
    )




def show_fix_logs_page():
    actor = get_current_user_email()
    allowed = can_view_admin_page(actor)
    log_admin_access(actor, "Fix Logs", allowed)

    if not allowed:
        write_audit_event(
            event_type="access_denied",
            actor=actor,
            status="denied",
            message="Fix logs page denied.",
            metadata={"page": "Fix Logs"},
        )
        st.error("Fix logs are admin-only.")
        return

    st.header("Fix Logs")
    st.caption("Honest statuses only: planned, scaffolded, applied, verified, failed, skipped, or blocked.")
    path = CONFIG.project_root / "docs" / "private" / "fix_log.md"

    if not path.exists():
        st.info("No fix log has been created yet.")
        return

    st.markdown(path.read_text(encoding="utf-8"))


def show_latest_session_snapshot():
    snapshot = st.session_state.get("last_snapshot") or load_latest_snapshot()

    if not snapshot:
        return

    with st.expander("Last lightweight session", expanded=False):
        st.write(snapshot.last_summary)

        if snapshot.next_best_action:
            st.write(f"**Next best action:** {snapshot.next_best_action}")

        if snapshot.weak_spots:
            st.write(f"**Weak spots:** {', '.join(snapshot.weak_spots)}")

        if snapshot.strong_spots:
            st.write(f"**Strong spots:** {', '.join(snapshot.strong_spots)}")


def require_terms_acceptance() -> bool:
    """Show the Terms and Privacy Policy and stop until they're accepted.

    Acceptance is kept in this browser session only, so nothing about the
    visitor is written down just for agreeing.
    """

    from security.learner_privacy import TERMS_VERSION

    if st.session_state.get("accepted_terms_version") == TERMS_VERSION:
        return True

    policy_dir = Path(__file__).resolve().parent / "policies"
    st.subheader("Before you start")
    st.write(
        "OpenDoor treats what you're learning, and what you're still unsure about, as private. "
        "Please read these, then agree to continue."
    )
    with st.expander("Privacy Policy"):
        st.markdown((policy_dir / "privacy_policy.md").read_text(encoding="utf-8"))
    with st.expander("Terms of Service"):
        st.markdown((policy_dir / "terms_of_service.md").read_text(encoding="utf-8"))

    agreed = st.checkbox(
        "I've read and agree to the Terms of Service and Privacy Policy. I'm 13 or older, "
        "and if I'm under 18 a parent or guardian agrees too."
    )
    if st.button("Continue", disabled=not agreed, type="primary"):
        st.session_state["accepted_terms_version"] = TERMS_VERSION
        st.rerun()

    return False


def main():
    init_state()
    inject_clean_css()
    inject_global_theme()
    show_app_header()

    if not require_terms_acceptance():
        return

    show_health_check()

    page = show_sidebar()

    if page == "Home":
        show_home_page()
    elif page == "Chat":
        show_chat_page()
    elif page == "Profile":
        show_profile_page()
    elif page == "Study + Homework":
        show_study_page()
    elif page == "Achievements":
        show_achievements_page()
    elif page == "Build Rules":
        show_build_rules_page()
    elif page == "Fix Logs":
        show_fix_logs_page()


if __name__ == "__main__":
    main()