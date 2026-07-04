import streamlit as st


def inject_global_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --od-ink: #f8efe8;
            --od-ink-soft: rgba(248, 239, 232, 0.72);
            --od-plum-950: #160f19;
            --od-plum-900: #221626;
            --od-plum-800: #34243a;
            --od-mauve: #7f627b;
            --od-lavender: #d8b7d8;
            --od-rose: #e8bfb8;
            --od-parchment: #f4e8dc;
            --od-moss: #a9b28e;
            --od-line: rgba(232, 191, 184, 0.32);
            --od-panel: rgba(244, 232, 220, 0.07);
            --od-panel-strong: rgba(244, 232, 220, 0.11);
        }

        .stApp {
            background:
                linear-gradient(145deg, rgba(22, 15, 25, 0.99), rgba(52, 36, 58, 0.97) 58%, rgba(73, 54, 68, 0.96)),
                repeating-linear-gradient(120deg, rgba(244, 232, 220, 0.035) 0 1px, transparent 1px 24px);
            color: var(--od-ink);
        }

        .stApp::before {
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            background:
                linear-gradient(28deg, rgba(216, 183, 216, 0.10), transparent 36%, rgba(169, 178, 142, 0.07)),
                repeating-linear-gradient(0deg, rgba(255, 255, 255, 0.016) 0 1px, transparent 1px 5px);
        }

        .block-container {
            max-width: 1120px;
            padding-top: 1.4rem;
        }

        h1, h2, h3, p, li, label, span {
            letter-spacing: 0;
        }

        h1, h2, h3 {
            color: var(--od-parchment);
        }

        section[data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, rgba(22, 15, 25, 0.98), rgba(38, 25, 42, 0.96)),
                repeating-linear-gradient(90deg, rgba(244, 232, 220, 0.035) 0 1px, transparent 1px 18px);
            border-right: 1px solid var(--od-line);
        }

        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label {
            color: var(--od-ink);
        }

        .od-sidebar-brand {
            border-bottom: 1px solid var(--od-line);
            padding-bottom: 0.8rem;
            margin-bottom: 0.9rem;
        }

        .od-sidebar-brand .od-small {
            color: var(--od-lavender);
            font-size: 0.76rem;
            text-transform: uppercase;
        }

        .od-sidebar-title {
            color: var(--od-parchment);
            font-size: 1.35rem;
            font-weight: 800;
            margin-top: 0.1rem;
        }

        .od-side-panel {
            border: 1px solid var(--od-line);
            border-radius: 8px;
            background: var(--od-panel);
            padding: 0.75rem 0.8rem;
            margin: 0.7rem 0;
        }

        .od-side-label {
            color: rgba(244, 232, 220, 0.58);
            font-size: 0.74rem;
            text-transform: uppercase;
        }

        .od-side-value {
            color: var(--od-parchment);
            font-weight: 760;
            margin-top: 0.16rem;
        }

        .od-side-note {
            color: var(--od-ink-soft);
            font-size: 0.82rem;
            margin-top: 0.18rem;
        }

        .od-selected-door {
            border: 1px solid var(--od-line);
            border-radius: 8px;
            padding: 1rem;
            margin: 0.8rem 0 1rem;
            background:
                linear-gradient(135deg, rgba(244, 232, 220, 0.105), rgba(216, 183, 216, 0.07)),
                rgba(22, 15, 25, 0.38);
        }

        .od-selected-door h3 {
            margin: 0.2rem 0 0.4rem;
            font-size: 1.22rem;
        }

        .od-selected-door p {
            color: var(--od-ink-soft);
            margin-bottom: 0.35rem;
        }

        .od-kicker {
            color: var(--od-moss);
            font-size: 0.78rem;
            text-transform: uppercase;
        }

        .od-hero {
            border: 1px solid var(--od-line);
            border-radius: 8px;
            padding: 1.15rem 1.25rem;
            margin: 0.75rem 0 1rem 0;
            background:
                linear-gradient(135deg, rgba(244, 232, 220, 0.11), rgba(216, 183, 216, 0.07)),
                rgba(22, 15, 25, 0.44);
            box-shadow: 0 18px 42px rgba(17, 10, 20, 0.24);
        }

        .od-hero h3 {
            margin-top: 0;
        }

        .od-muted {
            color: var(--od-ink-soft);
            font-size: 0.92rem;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--od-line);
            border-radius: 8px;
            background: var(--od-panel);
        }

        div[data-testid="stAlert"] {
            border-radius: 8px;
            border-color: var(--od-line);
            background-color: var(--od-panel);
        }

        .stButton > button {
            border-radius: 8px;
            border: 1px solid rgba(216, 183, 216, 0.44);
            background: rgba(244, 232, 220, 0.08);
            color: var(--od-parchment);
            box-shadow: none;
        }

        .stButton > button:hover {
            border-color: rgba(244, 232, 220, 0.62);
            background: rgba(232, 191, 184, 0.14);
            color: #fff7ef;
        }

        textarea, input {
            border-radius: 8px !important;
        }

        div[data-baseweb="input"],
        div[data-baseweb="textarea"],
        div[data-baseweb="select"] {
            border-color: rgba(232, 191, 184, 0.28) !important;
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
