import streamlit as st


def inject_global_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --od-ink: #fbf1e8;
            --od-ink-soft: rgba(251, 241, 232, 0.72);
            --od-ink-muted: rgba(251, 241, 232, 0.52);
            --od-space: #05060b;
            --od-night: #0b0d18;
            --od-violet: #8d63d9;
            --od-lavender: #c7a2f5;
            --od-rose: #e4b2c4;
            --od-amber: #d6b57b;
            --od-moss: #9eb487;
            --od-cyan: #7fb9c7;
            --od-line: rgba(222, 184, 214, 0.24);
            --od-line-strong: rgba(199, 162, 245, 0.48);
            --od-panel: rgba(11, 13, 24, 0.66);
            --od-panel-strong: rgba(17, 18, 31, 0.84);
        }

        .stApp {
            background:
                radial-gradient(circle at 49% 22%, rgba(141, 99, 217, 0.30), transparent 19rem),
                radial-gradient(circle at 74% 38%, rgba(127, 185, 199, 0.15), transparent 18rem),
                radial-gradient(circle at 24% 70%, rgba(228, 178, 196, 0.16), transparent 18rem),
                linear-gradient(145deg, #030409 0%, #090a13 42%, #151021 73%, #07080f 100%);
            color: var(--od-ink);
        }

        .stApp::before {
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            background-image:
                radial-gradient(circle, rgba(251, 241, 232, 0.48) 0 1px, transparent 1.4px),
                radial-gradient(circle, rgba(199, 162, 245, 0.35) 0 1px, transparent 1.6px),
                linear-gradient(115deg, rgba(214, 181, 123, 0.08), transparent 34%, rgba(158, 180, 135, 0.07));
            background-size: 86px 86px, 141px 141px, 100% 100%;
            background-position: 8px 12px, 44px 18px, center;
            opacity: 0.44;
        }

        .block-container {
            max-width: 1240px;
            padding-top: 1.2rem;
            padding-bottom: 2rem;
        }

        h1, h2, h3, p, li, label, span {
            letter-spacing: 0;
        }

        h1, h2, h3 {
            color: var(--od-ink);
        }

        section[data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, rgba(5, 6, 11, 0.94), rgba(11, 13, 24, 0.92)),
                radial-gradient(circle at 55% 5%, rgba(141, 99, 217, 0.15), transparent 14rem);
            border-right: 1px solid var(--od-line);
        }

        section[data-testid="stSidebar"] > div {
            padding-top: 1rem;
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
            border: 1px solid var(--od-line);
            border-radius: 8px;
            padding: 0.9rem 0.95rem;
            margin-bottom: 0.9rem;
            background: linear-gradient(145deg, rgba(251, 241, 232, 0.06), rgba(141, 99, 217, 0.08));
            box-shadow: 0 18px 42px rgba(0, 0, 0, 0.24);
        }

        .od-sidebar-brand .od-small {
            color: var(--od-ink-muted);
            font-size: 0.75rem;
            text-transform: uppercase;
        }

        .od-sidebar-title {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            color: var(--od-ink);
            font-size: 1.42rem;
            font-weight: 800;
            margin-top: 0.12rem;
        }

        .od-sidebar-title::before {
            content: "";
            width: 0.72rem;
            height: 0.72rem;
            border: 1px solid rgba(251, 241, 232, 0.66);
            transform: rotate(45deg);
            background: radial-gradient(circle, rgba(251, 241, 232, 0.62), rgba(141, 99, 217, 0.18));
            box-shadow: 0 0 18px rgba(199, 162, 245, 0.42);
        }

        .od-side-panel {
            border: 1px solid var(--od-line);
            border-radius: 8px;
            background: linear-gradient(150deg, rgba(251, 241, 232, 0.055), rgba(127, 185, 199, 0.035)), var(--od-panel);
            padding: 0.78rem 0.82rem;
            margin: 0.72rem 0;
            box-shadow: 0 16px 34px rgba(0, 0, 0, 0.20);
        }

        .od-side-label {
            color: var(--od-ink-muted);
            font-size: 0.72rem;
            font-weight: 720;
            text-transform: uppercase;
        }

        .od-side-value {
            color: var(--od-ink);
            font-weight: 760;
            margin-top: 0.18rem;
        }

        .od-side-note {
            color: var(--od-ink-soft);
            font-size: 0.82rem;
            margin-top: 0.22rem;
            line-height: 1.38;
        }

        .od-side-stats {
            display: grid;
            gap: 0.45rem;
        }

        .od-stat-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.7rem;
            color: var(--od-ink-soft);
            font-size: 0.84rem;
        }

        .od-stat-row strong {
            color: var(--od-ink);
            font-weight: 760;
        }

        .od-side-chip {
            border: 1px solid rgba(158, 180, 135, 0.34);
            border-radius: 8px;
            background: rgba(158, 180, 135, 0.08);
            color: var(--od-ink);
            padding: 0.55rem 0.65rem;
            margin: 0.55rem 0;
            font-size: 0.86rem;
        }

        .od-selected-door {
            border: 1px solid var(--od-line-strong);
            border-radius: 8px;
            padding: 1.05rem;
            margin: 0.8rem 0 1rem;
            background:
                radial-gradient(circle at 93% 18%, rgba(214, 181, 123, 0.16), transparent 11rem),
                linear-gradient(135deg, rgba(141, 99, 217, 0.16), rgba(127, 185, 199, 0.06)),
                rgba(5, 6, 11, 0.72);
            box-shadow: 0 22px 54px rgba(0, 0, 0, 0.30);
        }

        .od-selected-door h3 {
            margin: 0.2rem 0 0.4rem;
            font-size: 1.34rem;
        }

        .od-selected-door p {
            color: var(--od-ink-soft);
            margin-bottom: 0.35rem;
        }

        .od-kicker {
            color: var(--od-lavender);
            font-size: 0.76rem;
            font-weight: 760;
            text-transform: uppercase;
        }

        .od-hero {
            border: 1px solid var(--od-line);
            border-radius: 8px;
            padding: 1rem 1.08rem;
            margin: 0.75rem 0 1rem 0;
            background:
                linear-gradient(135deg, rgba(251, 241, 232, 0.055), rgba(141, 99, 217, 0.08)),
                rgba(5, 6, 11, 0.64);
            box-shadow: 0 18px 42px rgba(0, 0, 0, 0.24);
        }

        .od-hero h3 {
            margin-top: 0;
            margin-bottom: 0.35rem;
        }

        .od-muted {
            color: var(--od-ink-soft);
            font-size: 0.92rem;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--od-line);
            border-radius: 8px;
            background: rgba(5, 6, 11, 0.46);
        }

        div[data-testid="stAlert"] {
            border-radius: 8px;
            border-color: var(--od-line);
            background-color: rgba(5, 6, 11, 0.58);
        }

        .stButton > button {
            min-height: 2.45rem;
            border-radius: 8px;
            border: 1px solid rgba(199, 162, 245, 0.42);
            background: linear-gradient(135deg, rgba(251, 241, 232, 0.075), rgba(141, 99, 217, 0.12));
            color: var(--od-ink);
            box-shadow: none;
        }

        .stButton > button:hover {
            border-color: rgba(251, 241, 232, 0.64);
            background: linear-gradient(135deg, rgba(251, 241, 232, 0.11), rgba(141, 99, 217, 0.20));
            color: #fffaf2;
        }

        .stButton > button[kind="primary"] {
            border-color: rgba(199, 162, 245, 0.70);
            background: linear-gradient(135deg, rgba(141, 99, 217, 0.86), rgba(122, 89, 176, 0.80));
        }

        textarea, input {
            border-radius: 8px !important;
        }

        div[data-baseweb="input"],
        div[data-baseweb="textarea"],
        div[data-baseweb="select"] {
            border-color: rgba(199, 162, 245, 0.30) !important;
            background-color: rgba(5, 6, 11, 0.56) !important;
        }


        .od-side-panel.is-current-realm {
            background:
                radial-gradient(circle at 17% 20%, rgba(251, 241, 232, 0.12), transparent 4rem),
                linear-gradient(150deg, rgba(127, 185, 199, 0.055), rgba(141, 99, 217, 0.10)),
                rgba(11, 13, 24, 0.72);
        }

        .od-realm-active {
            display: inline-flex;
            align-items: center;
            gap: 0.38rem;
            margin-top: 0.62rem;
            color: #9ee08c;
            font-size: 0.76rem;
            font-weight: 720;
        }

        .od-realm-active span {
            width: 0.48rem;
            height: 0.48rem;
            border-radius: 999px;
            background: #77d36b;
            box-shadow: 0 0 12px rgba(119, 211, 107, 0.52);
        }

        .od-stat-row span::before {
            content: "";
            display: inline-block;
            width: 0.58rem;
            height: 0.58rem;
            margin-right: 0.48rem;
            border: 1px solid rgba(199, 162, 245, 0.58);
            border-radius: 999px;
            vertical-align: -0.06rem;
            background: rgba(199, 162, 245, 0.12);
        }

        .od-selected-door {
            display: grid;
            grid-template-columns: minmax(0, 1.25fr) minmax(15rem, 0.9fr) 10.5rem;
            gap: 1rem;
            align-items: stretch;
            overflow: hidden;
            position: relative;
        }

        .od-selected-door::after {
            content: "";
            position: absolute;
            inset: 0;
            pointer-events: none;
            background:
                radial-gradient(circle at 93% 38%, rgba(199, 162, 245, 0.22), transparent 8rem),
                linear-gradient(90deg, transparent, rgba(251, 241, 232, 0.035));
        }

        .od-door-main,
        .od-door-detail,
        .od-door-art {
            position: relative;
            z-index: 1;
        }

        .od-door-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 0.42rem;
            margin-top: 0.72rem;
        }

        .od-door-tag {
            display: inline-flex;
            align-items: center;
            gap: 0.38rem;
            min-height: 1.65rem;
            border: 1px solid rgba(251, 241, 232, 0.15);
            border-radius: 8px;
            padding: 0.28rem 0.55rem;
            color: var(--od-ink-soft);
            background: rgba(5, 6, 11, 0.34);
            font-size: 0.78rem;
        }

        .od-door-tag::before {
            content: "";
            width: 0.55rem;
            height: 0.55rem;
            border-radius: 999px;
            background: var(--od-lavender);
            box-shadow: 0 0 10px rgba(199, 162, 245, 0.48);
        }

        .od-door-tag.is-main::before {
            background: var(--od-moss);
            box-shadow: 0 0 10px rgba(158, 180, 135, 0.45);
        }

        .od-door-detail {
            display: grid;
            gap: 0.7rem;
            border-left: 1px solid rgba(251, 241, 232, 0.11);
            padding-left: 1rem;
        }

        .od-door-detail span {
            color: var(--od-ink);
            font-size: 0.78rem;
            font-weight: 760;
        }

        .od-door-detail p {
            color: var(--od-ink-soft);
            font-size: 0.82rem;
            line-height: 1.42;
            margin: 0.16rem 0 0;
        }

        .od-door-art {
            min-height: 8.5rem;
            border-radius: 8px;
            background:
                radial-gradient(circle at 50% 68%, rgba(246, 214, 184, 0.18), transparent 4rem),
                linear-gradient(160deg, rgba(127, 185, 199, 0.18), rgba(141, 99, 217, 0.12)),
                rgba(5, 6, 11, 0.38);
        }

        .od-door-portal {
            position: absolute;
            left: 50%;
            bottom: 0.8rem;
            width: 3.3rem;
            height: 5.4rem;
            transform: translateX(-50%);
            border: 1px solid rgba(251, 241, 232, 0.58);
            border-radius: 999px 999px 0.8rem 0.8rem;
            background:
                radial-gradient(circle at 50% 26%, rgba(251, 241, 232, 0.82), transparent 1.1rem),
                linear-gradient(180deg, rgba(199, 162, 245, 0.62), rgba(141, 99, 217, 0.12));
            box-shadow: 0 0 28px rgba(199, 162, 245, 0.42);
        }

        .od-dashboard-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 1rem;
            margin: 0.9rem 0 1.1rem;
        }

        .od-dash-card {
            display: grid;
            grid-template-columns: 4rem minmax(0, 1fr);
            gap: 0.85rem;
            align-items: center;
            min-height: 7.25rem;
            border: 1px solid var(--od-line);
            border-radius: 8px;
            padding: 0.9rem;
            background:
                radial-gradient(circle at 18% 20%, rgba(127, 185, 199, 0.12), transparent 5rem),
                rgba(5, 6, 11, 0.58);
            box-shadow: 0 20px 42px rgba(0, 0, 0, 0.22);
        }

        .od-dash-card h4 {
            margin: 0 0 0.25rem;
            color: var(--od-ink);
            font-size: 1rem;
        }

        .od-dash-card strong {
            display: block;
            color: var(--od-ink);
            font-size: 0.94rem;
            line-height: 1.25;
        }

        .od-dash-card p {
            color: var(--od-ink-soft);
            font-size: 0.78rem;
            margin: 0.22rem 0 0;
        }

        .od-dash-media,
        .od-dash-icon {
            position: relative;
            width: 3.8rem;
            height: 3.8rem;
            border-radius: 8px;
            border: 1px solid rgba(199, 162, 245, 0.28);
            background:
                radial-gradient(circle at 45% 35%, rgba(251, 241, 232, 0.16), transparent 1.4rem),
                linear-gradient(145deg, rgba(127, 185, 199, 0.18), rgba(141, 99, 217, 0.16));
            box-shadow: inset 0 0 28px rgba(141, 99, 217, 0.12);
        }

        .od-dash-media-path::after {
            content: "";
            position: absolute;
            inset: 0.65rem 0.4rem 0.45rem;
            border-radius: 42% 52% 22% 24%;
            border-top: 2px solid rgba(251, 241, 232, 0.56);
            transform: rotate(-12deg);
        }

        .od-dash-icon::before,
        .od-dash-icon::after {
            content: "";
            position: absolute;
            left: 50%;
            top: 50%;
            width: 1.45rem;
            height: 1px;
            background: rgba(251, 241, 232, 0.62);
            transform-origin: center;
        }

        .od-dash-icon::before {
            transform: translate(-50%, -50%) rotate(0deg);
        }

        .od-dash-icon::after {
            transform: translate(-50%, -50%) rotate(90deg);
        }

        .od-dash-icon.is-achievement::before {
            transform: translate(-50%, -50%) rotate(45deg);
        }

        .od-dash-icon.is-achievement::after {
            transform: translate(-50%, -50%) rotate(135deg);
        }

        @media (max-width: 900px) {
            .od-selected-door,
            .od-dashboard-grid {
                grid-template-columns: 1fr;
            }

            .od-door-detail {
                border-left: 0;
                border-top: 1px solid rgba(251, 241, 232, 0.11);
                padding-left: 0;
                padding-top: 0.9rem;
            }

            .od-door-art {
                min-height: 6.5rem;
            }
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
