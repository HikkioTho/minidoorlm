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
        "description": "Light questions, small explanations, fast sparks.",
        "action_label": "Ask from Start Here",
        "status": "Ready",
        "locked": False,
        "x": 23,
        "y": 35,
        "curve": "M 50 78 C 43 62, 34 48, 23 35",
    },
    {
        "id": "study",
        "realm": "Midgard",
        "title": "Study Path",
        "description": "Build lessons, practice tasks, and next steps.",
        "action_label": "Open Study + Homework",
        "status": "Core path",
        "locked": False,
        "x": 38,
        "y": 23,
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
        "x": 22,
        "y": 58,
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
        "x": 62,
        "y": 23,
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
        "x": 78,
        "y": 37,
        "curve": "M 50 78 C 58 62, 68 49, 78 37",
    },
    {
        "id": "challenge",
        "realm": "Jotunheim",
        "title": "Challenge Path",
        "description": "Harder tasks and deeper questions when ready.",
        "action_label": "Build a lesson first",
        "status": "Staged",
        "locked": False,
        "x": 79,
        "y": 61,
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
                    <stop offset="0%" stop-color="#f1d7c6" stop-opacity="0.94" />
                    <stop offset="52%" stop-color="#a78393" stop-opacity="0.9" />
                    <stop offset="100%" stop-color="#6f536f" stop-opacity="0.96" />
                </linearGradient>
                <linearGradient id="od-branch-gradient" x1="0" x2="1" y1="0" y2="0">
                    <stop offset="0%" stop-color="#dcc0dc" stop-opacity="0.66" />
                    <stop offset="55%" stop-color="#efc5bd" stop-opacity="0.82" />
                    <stop offset="100%" stop-color="#a7b08e" stop-opacity="0.58" />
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
            <div class="od-tree-eyebrow">Yggdrasil map</div>
            <div class="od-tree-heading">Choose the door, then type below.</div>
            <div class="od-tree-body">
                The map is the learning world. The input underneath stays the main action.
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
            <span class="od-node-realm">${{realm.realm}}</span>
            <strong>${{realm.title}}</strong>
            <small>${{realm.status}}</small>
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
        color: #f4e8dc;
        font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}

    .od-world {{
        position: relative;
        min-height: 500px;
        overflow: hidden;
        border: 1px solid rgba(232, 191, 184, 0.32);
        border-radius: 8px;
        background:
            linear-gradient(150deg, rgba(31, 19, 36, 0.98), rgba(73, 50, 75, 0.94) 54%, rgba(105, 78, 98, 0.88)),
            repeating-linear-gradient(120deg, rgba(244, 232, 220, 0.045) 0 1px, transparent 1px 24px);
        box-shadow: 0 22px 58px rgba(17, 10, 20, 0.30);
    }}

    .od-grain {{
        position: absolute;
        inset: 0;
        pointer-events: none;
        background:
            linear-gradient(28deg, rgba(216, 183, 216, 0.16), transparent 34%, rgba(169, 178, 142, 0.10)),
            repeating-linear-gradient(0deg, rgba(255, 255, 255, 0.024) 0 1px, transparent 1px 5px);
        opacity: 0.9;
    }}

    .od-tree-svg {{
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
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
        stroke: rgba(20, 12, 22, 0.46);
        stroke-width: 9;
    }}

    .od-trunk {{
        stroke: url(#od-trunk-gradient);
        stroke-width: 6.5;
        animation: odTreeBreathe 8s ease-in-out infinite;
    }}

    .od-root {{
        stroke: rgba(232, 191, 184, 0.35);
        stroke-width: 1.6;
    }}

    .od-branch {{
        stroke: url(#od-branch-gradient);
        stroke-width: 1.45;
        animation: odBranchSway 5.4s ease-in-out infinite;
        transform-origin: 50% 80%;
    }}

    .od-branch.is-active {{
        stroke-width: 2.2;
    }}

    .od-canopy {{
        position: absolute;
        inset: 0;
    }}

    .od-node {{
        position: absolute;
        width: min(11.6rem, 24vw);
        min-height: 4.9rem;
        transform: translate(-50%, -50%);
        border: 1px solid rgba(244, 232, 220, 0.24);
        border-radius: 8px;
        padding: 0.68rem 0.75rem;
        background: rgba(38, 24, 43, 0.62);
        color: #f4e8dc;
        box-shadow: 0 12px 28px rgba(17, 10, 20, 0.26);
        backdrop-filter: blur(10px);
        animation: odNodeFloat 6.2s ease-in-out infinite;
        cursor: grab;
        touch-action: none;
        user-select: none;
    }}

    .od-node.is-active {{
        border-color: rgba(244, 232, 220, 0.58);
        background: rgba(61, 38, 66, 0.76);
    }}

    .od-node.is-dragging {{
        z-index: 3;
        cursor: grabbing;
        transform: translate(-50%, -50%) scale(1.02);
    }}

    .od-branch.is-dragging {{
        stroke-width: 2.45;
    }}

    .od-node-realm,
    .od-node strong,
    .od-node small {{
        display: block;
        letter-spacing: 0;
    }}

    .od-node-realm {{
        color: #d8b7d8;
        font-size: 0.68rem;
        font-weight: 760;
        text-transform: uppercase;
    }}

    .od-node strong {{
        margin-top: 0.18rem;
        color: #fff4ea;
        font-size: 0.94rem;
        font-weight: 780;
    }}

    .od-node small {{
        margin-top: 0.18rem;
        color: rgba(248, 239, 229, 0.68);
        font-size: 0.74rem;
    }}

    .od-tree-copy {{
        position: absolute;
        left: 1.5rem;
        bottom: 1.35rem;
        max-width: 21rem;
        padding: 0.9rem 1rem;
        border-left: 1px solid rgba(232, 191, 184, 0.44);
        background: linear-gradient(90deg, rgba(32, 21, 34, 0.64), transparent);
    }}

    .od-tree-eyebrow {{
        color: #a9b28e;
        font-size: 0.78rem;
        font-weight: 760;
        text-transform: uppercase;
    }}

    .od-tree-heading {{
        margin-top: 0.3rem;
        color: #fff4ea;
        font-size: 2rem;
        line-height: 1;
        font-weight: 820;
    }}

    .od-tree-body {{
        margin-top: 0.55rem;
        color: rgba(248, 239, 229, 0.74);
        font-size: 0.92rem;
        line-height: 1.42;
    }}

    @keyframes odTreeBreathe {{
        0%, 100% {{ transform: translateX(0); }}
        50% {{ transform: translateX(0.35px); }}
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
            min-height: 640px;
        }}

        .od-node {{
            width: min(10.8rem, 40vw);
            min-height: 4.5rem;
            padding: 0.58rem;
        }}

        .od-node small {{
            display: none;
        }}

        .od-tree-copy {{
            left: 1rem;
            right: 1rem;
            bottom: 1rem;
            max-width: none;
        }}

        .od-tree-heading {{
            font-size: 1.55rem;
        }}
    }}
    </style>
    """
    components.html(tree_html, height=520, scrolling=False)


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
