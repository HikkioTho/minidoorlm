import html
import json
from typing import Dict, Optional

import streamlit as st
import streamlit.components.v1 as components


REALMS = [
    {
        "id": "quick_answer",
        "realm": "Alfheim",
        "title": "Quick Answer",
        "description": "Short questions and concise explanations.",
        "action_label": "Ask from Start Here",
        "status": "Ready",
        "locked": False,
        "x": 23,
        "y": 38,
        "curve": "M 50 78 C 43 62, 34 48, 23 35",
    },
    {
        "id": "study",
        "realm": "Midgard",
        "title": "Study Path",
        "description": "Lessons, practice tasks, and next steps.",
        "action_label": "Open Study + Homework",
        "status": "Core path",
        "locked": False,
        "x": 51,
        "y": 22,
        "curve": "M 50 78 C 47 58, 43 41, 38 23",
    },
    {
        "id": "weak_spots",
        "realm": "Niflheim",
        "title": "Weak Spots",
        "description": "Review confusion, forgetting risk, and repair paths.",
        "action_label": "Name a weak spot",
        "status": "Needs profile",
        "locked": False,
        "x": 26,
        "y": 61,
        "curve": "M 50 82 C 39 76, 30 68, 22 58",
    },
    {
        "id": "achievements",
        "realm": "Asgard",
        "title": "Achievements",
        "description": "Unlocked doors, milestones, streaks, and goals.",
        "action_label": "Open Achievements",
        "status": "Tracking",
        "locked": False,
        "x": 72,
        "y": 30,
        "curve": "M 50 78 C 54 58, 58 41, 62 23",
    },
    {
        "id": "homework",
        "realm": "Svartalfheim",
        "title": "Homework Forge",
        "description": "Submit explanations, homework, or Feynman checks.",
        "action_label": "Paste homework below",
        "status": "Ready",
        "locked": False,
        "x": 82,
        "y": 45,
        "curve": "M 50 78 C 58 62, 68 49, 78 37",
    },
    {
        "id": "challenge",
        "realm": "Jotunheim",
        "title": "Challenge Path",
        "description": "Harder tasks when the foundation is ready.",
        "action_label": "Build a lesson first",
        "status": "Staged",
        "locked": False,
        "x": 70,
        "y": 65,
        "curve": "M 50 82 C 62 78, 72 70, 79 61",
    },
]


def realm_map() -> Dict[str, dict]:
    return {realm["id"]: realm for realm in REALMS}


def get_realm_by_id(realm_id: str | None) -> Optional[dict]:
    if not realm_id:
        return None
    return realm_map().get(realm_id)


def _realm_payload() -> str:
    keys = ["id", "realm", "title", "description", "status", "locked", "x", "y", "curve"]
    return json.dumps([{key: item[key] for key in keys} for item in REALMS])


def render_tree_hero(active_realm: str | None = None) -> None:
    active_realm = active_realm or "study"
    tree_html = f"""
    <div class="od-world" id="od-world" data-active="{html.escape(active_realm)}">
        <div class="od-grain"></div>
        <svg class="od-tree-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <defs>
                <linearGradient id="od-trunk-gradient" x1="0" x2="1" y1="0" y2="1">
                    <stop offset="0%" stop-color="#f6d6b8" stop-opacity="0.96" />
                    <stop offset="52%" stop-color="#9b6bcf" stop-opacity="0.94" />
                    <stop offset="100%" stop-color="#432d66" stop-opacity="0.98" />
                </linearGradient>
                <linearGradient id="od-branch-gradient" x1="0" x2="1" y1="0" y2="0">
                    <stop offset="0%" stop-color="#d7b8ff" stop-opacity="0.70" />
                    <stop offset="55%" stop-color="#f3c5b3" stop-opacity="0.86" />
                    <stop offset="100%" stop-color="#9eb487" stop-opacity="0.60" />
                </linearGradient>
            </defs>
            <path class="od-root" d="M 50 92 C 39 93, 31 95, 18 98" />
            <path class="od-root" d="M 50 92 C 62 94, 73 95, 88 98" />
            <path class="od-trunk-shadow" d="M 49 95 C 47 82, 47 70, 49 59 C 50 48, 49 38, 47 25" />
            <path class="od-trunk" d="M 51 95 C 50 82, 51 69, 52 58 C 53 46, 52 36, 50 24" />
            <g id="od-branches"></g>
        </svg>
        <div class="od-canopy" id="od-canopy"></div>
        <div class="od-tree-copy">
            <div class="od-tree-eyebrow">YGGDRASIL</div>
            <div class="od-tree-heading">Choose the door,<br>then begin your journey.</div>
            <div class="od-tree-body">
                The map is the learning world.
            </div>
        </div>
    </div>

    <script>
    const realms = {_realm_payload()};
    const activeRealm = "{html.escape(active_realm)}";
    const branchLayer = document.getElementById("od-branches");
    const canopy = document.getElementById("od-canopy");
    const world = document.getElementById("od-world");

    function clamp(value, min, max) {{
        return Math.max(min, Math.min(max, value));
    }}

    function branchPath(realm) {{
        const rootX = 50;
        const rootY = 82;
        const pullX = realm.x - rootX;
        const pullY = rootY - realm.y;
        const c1x = rootX + pullX * 0.18;
        const c1y = rootY - pullY * 0.34;
        const c2x = rootX + pullX * 0.70;
        const c2y = rootY - pullY * 0.78;
        return `M ${{rootX}} ${{rootY}} C ${{c1x.toFixed(1)}} ${{c1y.toFixed(1)}}, ${{c2x.toFixed(1)}} ${{c2y.toFixed(1)}}, ${{realm.x.toFixed(1)}} ${{realm.y.toFixed(1)}}`;
    }}

    realms.forEach((realm, index) => {{
        const branch = document.createElementNS("http://www.w3.org/2000/svg", "path");
        branch.setAttribute("class", `od-branch ${{realm.id === activeRealm ? "is-active" : ""}}`);
        branch.setAttribute("d", branchPath(realm));
        branch.style.animationDelay = `${{index * -0.48}}s`;
        branchLayer.appendChild(branch);

        const node = document.createElement("div");
        node.className = `od-node ${{realm.id === activeRealm ? "is-active" : ""}}`;
        node.style.left = `${{realm.x}}%`;
        node.style.top = `${{realm.y}}%`;
        node.style.animationDelay = `${{index * -0.4}}s`;
        node.setAttribute("role", "button");
        node.setAttribute("tabindex", "0");
        node.setAttribute("aria-label", `${{realm.realm}} ${{realm.title}}`);
        node.title = "Move this door";
        node.innerHTML = `
            <span class="od-node-icon" aria-hidden="true"></span>
            <span class="od-node-copy">
                <span class="od-node-realm">${{realm.realm}}</span>
                <strong>${{realm.title}}</strong>
                <small>${{realm.status}}</small>
            </span>
        `;
        canopy.appendChild(node);

        let dragging = false;

        function moveNode(event) {{
            if (!dragging) {{
                return;
            }}

            const rect = world.getBoundingClientRect();
            realm.x = clamp(((event.clientX - rect.left) / rect.width) * 100, 14, 86);
            realm.y = clamp(((event.clientY - rect.top) / rect.height) * 100, 18, 74);
            node.style.left = `${{realm.x}}%`;
            node.style.top = `${{realm.y}}%`;
            branch.setAttribute("d", branchPath(realm));
        }}

        function stopDrag(event) {{
            if (!dragging) {{
                return;
            }}
            dragging = false;
            node.classList.remove("is-dragging");
            branch.classList.remove("is-dragging");
            if (node.hasPointerCapture(event.pointerId)) {{
                node.releasePointerCapture(event.pointerId);
            }}
        }}

        node.addEventListener("pointerdown", (event) => {{
            event.preventDefault();
            dragging = true;
            node.classList.add("is-dragging");
            branch.classList.add("is-dragging");
            node.setPointerCapture(event.pointerId);
            moveNode(event);
        }});
        node.addEventListener("pointermove", moveNode);
        node.addEventListener("pointerup", stopDrag);
        node.addEventListener("pointercancel", stopDrag);
    }});
    </script>

    <style>
    html, body {{
        margin: 0;
        background: transparent;
        color: #fbf1e8;
        font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}

    .od-world {{
        position: relative;
        min-height: 560px;
        overflow: hidden;
        border: 1px solid rgba(199, 162, 245, 0.34);
        border-radius: 8px;
        background:
            radial-gradient(circle at 50% 38%, rgba(141, 99, 217, 0.40), transparent 16rem),
            radial-gradient(circle at 58% 55%, rgba(228, 178, 196, 0.22), transparent 17rem),
            radial-gradient(circle at 18% 70%, rgba(127, 185, 199, 0.15), transparent 16rem),
            linear-gradient(150deg, #030409 0%, #080915 42%, #151022 74%, #05060b 100%);
        box-shadow: 0 28px 70px rgba(0, 0, 0, 0.42);
    }}

    .od-world::before {{
        content: "";
        position: absolute;
        inset: 0;
        pointer-events: none;
        background-image:
            radial-gradient(circle, rgba(251, 241, 232, 0.65) 0 1px, transparent 1.5px),
            radial-gradient(circle, rgba(199, 162, 245, 0.42) 0 1px, transparent 1.7px),
            radial-gradient(circle at center, rgba(127, 185, 199, 0.14), transparent 46%);
        background-size: 88px 88px, 146px 146px, 100% 100%;
        background-position: 12px 16px, 48px 28px, center;
        opacity: 0.55;
    }}

    .od-world::after {{
        content: "";
        position: absolute;
        right: -3rem;
        top: 2rem;
        width: 18rem;
        height: 18rem;
        border-radius: 50%;
        background:
            radial-gradient(circle, transparent 0 55%, rgba(127, 185, 199, 0.08) 56%, transparent 57%),
            repeating-radial-gradient(circle, rgba(199, 162, 245, 0.22) 0 1px, transparent 1px 8px);
        opacity: 0.42;
        filter: blur(0.2px);
    }}

    .od-grain {{
        position: absolute;
        inset: 0;
        pointer-events: none;
        background:
            radial-gradient(circle at 51% 35%, rgba(246, 214, 184, 0.19), transparent 11rem),
            radial-gradient(circle at 48% 61%, rgba(141, 99, 217, 0.22), transparent 15rem),
            linear-gradient(28deg, rgba(214, 181, 123, 0.07), transparent 35%, rgba(158, 180, 135, 0.06));
        opacity: 0.95;
    }}

    .od-tree-svg {{
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
        filter: drop-shadow(0 0 22px rgba(141, 99, 217, 0.34));
    }}

    .od-trunk,
    .od-trunk-shadow,
    .od-root,
    .od-branch {{
        fill: none;
        stroke-linecap: round;
        stroke-linejoin: round;
    }}

    .od-trunk-shadow {{
        stroke: rgba(0, 0, 0, 0.55);
        stroke-width: 10;
    }}

    .od-trunk {{
        stroke: url(#od-trunk-gradient);
        stroke-width: 7.2;
        animation: odTreeBreathe 8s ease-in-out infinite;
    }}

    .od-root {{
        stroke: rgba(246, 214, 184, 0.38);
        stroke-width: 1.75;
    }}

    .od-branch {{
        stroke: url(#od-branch-gradient);
        stroke-width: 1.55;
        animation: odBranchSway 5.4s ease-in-out infinite;
        transform-origin: 50% 80%;
        filter: drop-shadow(0 0 9px rgba(141, 99, 217, 0.24));
    }}

    .od-branch.is-active {{
        stroke-width: 2.35;
        filter: drop-shadow(0 0 16px rgba(199, 162, 245, 0.58));
    }}

    .od-canopy {{
        position: absolute;
        inset: 0;
    }}

    .od-node {{
        position: absolute;
        display: grid;
        grid-template-columns: 2.65rem minmax(0, 1fr);
        align-items: center;
        gap: 0.72rem;
        width: min(13.2rem, 25vw);
        min-height: 4.75rem;
        transform: translate(-50%, -50%);
        border: 1px solid rgba(251, 241, 232, 0.20);
        border-radius: 8px;
        padding: 0.68rem 0.78rem;
        background: rgba(5, 6, 11, 0.64);
        color: #fbf1e8;
        box-shadow: 0 18px 36px rgba(0, 0, 0, 0.34);
        backdrop-filter: blur(14px);
        animation: odNodeFloat 6.2s ease-in-out infinite;
        cursor: grab;
        touch-action: none;
        user-select: none;
    }}

    .od-node::after {{
        content: "";
        position: absolute;
        right: -0.38rem;
        top: 50%;
        width: 0.62rem;
        height: 0.62rem;
        border-radius: 50%;
        border: 1px solid rgba(214, 181, 123, 0.74);
        background: rgba(5, 6, 11, 0.86);
        transform: translateY(-50%);
    }}

    .od-node.is-active {{
        border-color: rgba(199, 162, 245, 0.86);
        background:
            radial-gradient(circle at 18% 18%, rgba(199, 162, 245, 0.22), transparent 6rem),
            rgba(13, 10, 22, 0.78);
        box-shadow: 0 0 0 1px rgba(199, 162, 245, 0.26), 0 0 28px rgba(141, 99, 217, 0.55), 0 18px 42px rgba(0, 0, 0, 0.40);
    }}

    .od-node.is-dragging {{
        z-index: 3;
        cursor: grabbing;
        transform: translate(-50%, -50%) scale(1.025);
    }}

    .od-branch.is-dragging {{
        stroke-width: 2.55;
    }}

    .od-node-icon {{
        position: relative;
        width: 2.5rem;
        height: 2.5rem;
        border: 1px solid rgba(199, 162, 245, 0.42);
        border-radius: 999px;
        background:
            radial-gradient(circle at 50% 42%, rgba(251, 241, 232, 0.16), transparent 48%),
            rgba(251, 241, 232, 0.035);
        box-shadow: inset 0 0 22px rgba(141, 99, 217, 0.18);
    }}

    .od-node-icon::before,
    .od-node-icon::after {{
        content: "";
        position: absolute;
        left: 50%;
        top: 50%;
        width: 1.05rem;
        height: 1px;
        background: rgba(251, 241, 232, 0.66);
        transform-origin: left center;
    }}

    .od-node-icon::before {{
        transform: translate(-0.08rem, -50%) rotate(55deg);
    }}

    .od-node-icon::after {{
        transform: translate(-0.08rem, -50%) rotate(125deg);
    }}

    .od-node-copy,
    .od-node-realm,
    .od-node strong,
    .od-node small {{
        display: block;
        min-width: 0;
        letter-spacing: 0;
    }}

    .od-node-realm {{
        color: #c7a2f5;
        font-size: 0.66rem;
        font-weight: 760;
        text-transform: uppercase;
    }}

    .od-node strong {{
        margin-top: 0.18rem;
        color: #fff7ef;
        font-size: 0.94rem;
        font-weight: 780;
        line-height: 1.15;
    }}

    .od-node small {{
        margin-top: 0.18rem;
        color: rgba(251, 241, 232, 0.66);
        font-size: 0.72rem;
    }}

    .od-tree-copy {{
        position: absolute;
        left: 1.7rem;
        top: 4rem;
        max-width: 21.5rem;
        padding: 0;
        background: transparent;
        text-shadow: 0 12px 28px rgba(0, 0, 0, 0.48);
    }}

    .od-tree-eyebrow {{
        color: rgba(251, 241, 232, 0.54);
        font-size: 0.76rem;
        font-weight: 760;
        text-transform: uppercase;
    }}

    .od-tree-heading {{
        margin-top: 0.58rem;
        color: #fff7ef;
        font-size: 2.2rem;
        line-height: 1.06;
        font-weight: 820;
    }}

    .od-tree-body {{
        margin-top: 0.7rem;
        color: rgba(251, 241, 232, 0.72);
        font-size: 0.94rem;
        line-height: 1.42;
    }}

    @keyframes odTreeBreathe {{
        0%, 100% {{ transform: translateX(0); }}
        50% {{ transform: translateX(0.45px); }}
    }}

    @keyframes odBranchSway {{
        0%, 100% {{ transform: rotate(-0.45deg); }}
        50% {{ transform: rotate(0.55deg); }}
    }}

    @keyframes odNodeFloat {{
        0%, 100% {{ margin-top: 0; }}
        50% {{ margin-top: -0.36rem; }}
    }}

    @media (max-width: 760px) {{
        .od-world {{
            min-height: 660px;
        }}

        .od-world::after {{
            opacity: 0.18;
        }}

        .od-node {{
            width: min(11.2rem, 42vw);
            min-height: 4.25rem;
            grid-template-columns: 2rem minmax(0, 1fr);
            gap: 0.52rem;
            padding: 0.58rem;
        }}

        .od-node-icon {{
            width: 1.9rem;
            height: 1.9rem;
        }}

        .od-node small {{
            display: none;
        }}

        .od-tree-copy {{
            left: 1rem;
            right: 1rem;
            top: 1.1rem;
            max-width: none;
        }}

        .od-tree-heading {{
            font-size: 1.55rem;
        }}
    }}
    </style>
    """
    components.html(tree_html, height=590, scrolling=False)


def inject_yggdrasil_css() -> None:
    st.markdown(
        """
        <style>
        .od-door-controls {
            margin-top: 0.55rem;
            margin-bottom: 0.65rem;
        }

        .od-door-help {
            color: rgba(248, 239, 229, 0.64);
            font-size: 0.88rem;
            margin: 0.35rem 0 0.65rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_yggdrasil_shell(active_realm: str | None = None) -> str | None:
    inject_yggdrasil_css()
    active_realm = active_realm or "study"
    render_tree_hero(active_realm=active_realm)

    st.markdown('<div class="od-door-controls">', unsafe_allow_html=True)
    st.caption("Choose a door")

    selected = None
    columns = st.columns(6)

    for index, realm in enumerate(REALMS):
        label = f"{realm['realm']} / {realm['title']}"
        if realm.get("locked"):
            label = f"Locked / {realm['title']}"

        with columns[index]:
            if st.button(label, key=f"realm_chip_{realm['id']}", use_container_width=True):
                selected = realm["id"]

    st.markdown("</div>", unsafe_allow_html=True)
    return selected


def render_realm_cards() -> str | None:
    return render_yggdrasil_shell()
