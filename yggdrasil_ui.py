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
        "x": 28,
        "y": 49,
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
        "x": 64,
        "y": 26,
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
        "x": 25,
        "y": 67,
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
        "x": 80,
        "y": 38,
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
        "x": 79,
        "y": 55,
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
        "x": 66,
        "y": 75,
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
        <div class="od-tree-aura"></div>
        <div class="od-tree-crown"></div>
        <div class="od-cosmic-ring"></div>
        <div class="od-ground"></div>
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
            <path class="od-root od-root-long" d="M 50 90 C 36 89, 25 91, 8 95" />
            <path class="od-root od-root-long" d="M 50 90 C 63 90, 78 91, 95 96" />
            <path class="od-trunk-shadow" d="M 48 96 C 46 84, 46 72, 48 61 C 49 49, 48 39, 46 26" />
            <path class="od-trunk-wide" d="M 51 96 C 49 82, 49 70, 51 58 C 52 47, 52 36, 50 24" />
            <path class="od-trunk" d="M 52 96 C 51 82, 52 69, 53 58 C 54 46, 53 36, 51 24" />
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
        const c1x = rootX + pullX * 0.16;
        const c1y = rootY - pullY * 0.32;
        const c2x = rootX + pullX * 0.68;
        const c2y = rootY - pullY * 0.82;
        return `M ${{rootX}} ${{rootY}} C ${{c1x.toFixed(1)}} ${{c1y.toFixed(1)}}, ${{c2x.toFixed(1)}} ${{c2y.toFixed(1)}}, ${{realm.x.toFixed(1)}} ${{realm.y.toFixed(1)}}`;
    }}

    function twigPath(realm, index, side) {{
        const rootX = 50;
        const rootY = 82;
        const pullX = realm.x - rootX;
        const pullY = rootY - realm.y;
        const startX = rootX + pullX * 0.56;
        const startY = rootY - pullY * 0.62;
        const endX = realm.x + side * (4.5 + (index % 3));
        const endY = realm.y - 4.2 - (index % 2);
        const c1x = startX + side * 2.4;
        const c1y = startY - 3.5;
        const c2x = endX - side * 2.0;
        const c2y = endY + 2.2;
        return `M ${{startX.toFixed(1)}} ${{startY.toFixed(1)}} C ${{c1x.toFixed(1)}} ${{c1y.toFixed(1)}}, ${{c2x.toFixed(1)}} ${{c2y.toFixed(1)}}, ${{endX.toFixed(1)}} ${{endY.toFixed(1)}}`;
    }}

    realms.forEach((realm, index) => {{
        const realmClass = `is-${{realm.id.replace(/_/g, "-")}}`;
        const branch = document.createElementNS("http://www.w3.org/2000/svg", "path");
        branch.setAttribute("class", `od-branch ${{realmClass}} ${{realm.id === activeRealm ? "is-active" : ""}}`);
        branch.setAttribute("d", branchPath(realm));
        branch.style.animationDelay = `${{index * -0.48}}s`;
        branchLayer.appendChild(branch);

        [-1, 1].forEach((side) => {{
            const twig = document.createElementNS("http://www.w3.org/2000/svg", "path");
            twig.setAttribute("class", `od-twig ${{realmClass}}`);
            twig.setAttribute("d", twigPath(realm, index, side));
            twig.style.animationDelay = `${{(index + side) * -0.34}}s`;
            branchLayer.appendChild(twig);
        }});

        const node = document.createElement("div");
        node.className = `od-node ${{realmClass}} ${{realm.id === activeRealm ? "is-active" : ""}}`;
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
        min-height: 640px;
        overflow: hidden;
        border: 1px solid rgba(199, 162, 245, 0.38);
        border-radius: 8px;
        background:
            radial-gradient(circle at 50% 30%, rgba(214, 181, 123, 0.13), transparent 10rem),
            radial-gradient(circle at 51% 42%, rgba(141, 99, 217, 0.48), transparent 18rem),
            radial-gradient(circle at 58% 57%, rgba(228, 178, 196, 0.24), transparent 18rem),
            radial-gradient(circle at 18% 70%, rgba(127, 185, 199, 0.16), transparent 17rem),
            linear-gradient(150deg, #020307 0%, #070914 42%, #120e22 74%, #03040a 100%);
        box-shadow: 0 32px 80px rgba(0, 0, 0, 0.48);
    }}

    .od-world::before {{
        content: "";
        position: absolute;
        inset: 0;
        pointer-events: none;
        background-image:
            radial-gradient(circle, rgba(251, 241, 232, 0.70) 0 1px, transparent 1.45px),
            radial-gradient(circle, rgba(199, 162, 245, 0.42) 0 1px, transparent 1.6px),
            radial-gradient(circle at center, rgba(127, 185, 199, 0.14), transparent 46%);
        background-size: 90px 90px, 148px 148px, 100% 100%;
        background-position: 12px 16px, 50px 28px, center;
        opacity: 0.58;
    }}

    .od-world::after {{
        content: "";
        position: absolute;
        inset: auto 0 0;
        height: 12rem;
        pointer-events: none;
        background: linear-gradient(180deg, transparent, rgba(2, 3, 7, 0.56));
    }}

    .od-grain {{
        position: absolute;
        inset: 0;
        pointer-events: none;
        background:
            radial-gradient(circle at 52% 31%, rgba(246, 214, 184, 0.20), transparent 12rem),
            radial-gradient(circle at 49% 58%, rgba(141, 99, 217, 0.24), transparent 16rem),
            linear-gradient(28deg, rgba(214, 181, 123, 0.08), transparent 35%, rgba(158, 180, 135, 0.07));
        opacity: 0.95;
    }}

    .od-tree-aura {{
        position: absolute;
        left: 37%;
        top: 11%;
        width: 28rem;
        height: 31rem;
        transform: translateX(-8%);
        border-radius: 999px 999px 44% 44%;
        background:
            radial-gradient(circle at 52% 25%, rgba(251, 241, 232, 0.11), transparent 7rem),
            radial-gradient(circle at 50% 47%, rgba(141, 99, 217, 0.26), transparent 15rem),
            linear-gradient(90deg, transparent 0 36%, rgba(251, 241, 232, 0.08) 37% 42%, transparent 43% 56%, rgba(199, 162, 245, 0.18) 57% 64%, transparent 65%);
        filter: blur(0.2px);
        opacity: 0.95;
    }}

    .od-tree-crown {{
        position: absolute;
        left: 43%;
        top: 8%;
        width: 23rem;
        height: 18rem;
        transform: translateX(-20%);
        border-radius: 48% 52% 45% 55%;
        background:
            radial-gradient(circle at 52% 32%, rgba(246, 214, 184, 0.18), transparent 3.8rem),
            radial-gradient(circle at 34% 46%, rgba(158, 180, 135, 0.12), transparent 5rem),
            radial-gradient(circle at 68% 53%, rgba(199, 162, 245, 0.18), transparent 6rem),
            radial-gradient(circle at 50% 70%, rgba(5, 6, 11, 0.18), transparent 7rem);
        filter: blur(1px);
        opacity: 0.72;
    }}

    .od-cosmic-ring {{
        position: absolute;
        right: -2.5rem;
        top: 4.8rem;
        width: 19rem;
        height: 19rem;
        border-radius: 50%;
        background:
            radial-gradient(circle, transparent 0 56%, rgba(127, 185, 199, 0.08) 57%, transparent 58%),
            repeating-radial-gradient(circle, rgba(199, 162, 245, 0.20) 0 1px, transparent 1px 8px);
        opacity: 0.43;
        filter: blur(0.2px);
    }}

    .od-ground {{
        position: absolute;
        left: 12%;
        right: 10%;
        bottom: 2rem;
        height: 6rem;
        border-radius: 50%;
        border-top: 0.42rem solid rgba(246, 214, 184, 0.45);
        opacity: 0.68;
        transform: rotate(-1deg);
        filter: blur(0.1px);
    }}

    .od-tree-svg {{
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
        filter: drop-shadow(0 0 24px rgba(141, 99, 217, 0.40));
        z-index: 2;
    }}

    .od-trunk,
    .od-trunk-wide,
    .od-trunk-shadow,
    .od-root,
    .od-branch,
    .od-twig {{
        fill: none;
        stroke-linecap: round;
        stroke-linejoin: round;
    }}

    .od-trunk-shadow {{
        stroke: rgba(0, 0, 0, 0.58);
        stroke-width: 11;
    }}

    .od-trunk-wide {{
        stroke: rgba(199, 162, 245, 0.30);
        stroke-width: 10;
    }}

    .od-trunk {{
        stroke: url(#od-trunk-gradient);
        stroke-width: 7.4;
        animation: odTreeBreathe 8s ease-in-out infinite;
    }}

    .od-root {{
        stroke: rgba(246, 214, 184, 0.40);
        stroke-width: 1.85;
    }}

    .od-root-long {{
        stroke: rgba(251, 241, 232, 0.34);
        stroke-width: 1.25;
    }}

    .od-branch {{
        stroke: url(#od-branch-gradient);
        stroke-width: 1.65;
        animation: odBranchSway 5.4s ease-in-out infinite;
        transform-origin: 50% 80%;
        filter: drop-shadow(0 0 9px rgba(141, 99, 217, 0.25));
    }}

    .od-twig {{
        stroke: rgba(246, 214, 184, 0.38);
        stroke-width: 0.82;
        animation: odBranchSway 6.4s ease-in-out infinite;
        transform-origin: 50% 80%;
    }}

    .od-branch.is-active {{
        stroke-width: 2.55;
        filter: drop-shadow(0 0 18px rgba(199, 162, 245, 0.66));
    }}

    .od-canopy {{
        position: absolute;
        inset: 0;
        z-index: 3;
    }}

    .od-node {{
        position: absolute;
        display: grid;
        grid-template-columns: 2.8rem minmax(0, 1fr);
        align-items: center;
        gap: 0.72rem;
        width: clamp(11rem, 20vw, 13.6rem);
        min-height: 4.85rem;
        transform: translate(-50%, -50%);
        border: 1px solid rgba(251, 241, 232, 0.20);
        border-radius: 8px;
        padding: 0.7rem 0.82rem;
        background:
            radial-gradient(circle at 18% 20%, rgba(251, 241, 232, 0.07), transparent 5rem),
            rgba(5, 6, 11, 0.70);
        color: #fbf1e8;
        box-shadow: 0 20px 42px rgba(0, 0, 0, 0.38);
        backdrop-filter: blur(16px);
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
        border: 1px solid rgba(214, 181, 123, 0.78);
        background: rgba(5, 6, 11, 0.88);
        transform: translateY(-50%);
        box-shadow: 0 0 12px rgba(214, 181, 123, 0.24);
    }}

    .od-node.is-active {{
        border-color: rgba(199, 162, 245, 0.92);
        background:
            radial-gradient(circle at 18% 18%, rgba(199, 162, 245, 0.25), transparent 6rem),
            rgba(14, 10, 23, 0.83);
        box-shadow: 0 0 0 1px rgba(199, 162, 245, 0.30), 0 0 34px rgba(141, 99, 217, 0.62), 0 20px 46px rgba(0, 0, 0, 0.42);
    }}

    .od-node.is-dragging {{
        z-index: 5;
        cursor: grabbing;
        transform: translate(-50%, -50%) scale(1.025);
    }}

    .od-branch.is-dragging {{
        stroke-width: 2.65;
    }}

    .od-node-icon {{
        position: relative;
        width: 2.65rem;
        height: 2.65rem;
        border: 1px solid rgba(199, 162, 245, 0.44);
        border-radius: 999px;
        background:
            radial-gradient(circle at 50% 42%, rgba(251, 241, 232, 0.17), transparent 48%),
            rgba(251, 241, 232, 0.035);
        box-shadow: inset 0 0 22px rgba(141, 99, 217, 0.20), 0 0 16px rgba(141, 99, 217, 0.14);
    }}

    .od-node-icon::before,
    .od-node-icon::after {{
        content: "";
        position: absolute;
        left: 50%;
        top: 50%;
        width: 1.12rem;
        height: 1px;
        background: rgba(251, 241, 232, 0.68);
        transform-origin: left center;
    }}

    .od-node-icon::before {{
        transform: translate(-0.1rem, -50%) rotate(55deg);
    }}

    .od-node-icon::after {{
        transform: translate(-0.1rem, -50%) rotate(125deg);
    }}

    .od-node.is-quick-answer .od-node-icon::before {{
        width: 1.28rem;
        transform: translate(-50%, -50%) rotate(0deg);
        transform-origin: center;
    }}

    .od-node.is-quick-answer .od-node-icon::after {{
        width: 1.28rem;
        transform: translate(-50%, -50%) rotate(90deg);
        transform-origin: center;
    }}

    .od-node.is-achievements .od-node-icon::before {{
        width: 1.18rem;
        transform: translate(-0.52rem, 0.24rem) rotate(-60deg);
    }}

    .od-node.is-achievements .od-node-icon::after {{
        width: 1.18rem;
        transform: translate(-0.52rem, 0.24rem) rotate(-120deg);
    }}

    .od-node.is-homework .od-node-icon::before {{
        width: 1.2rem;
        height: 0.55rem;
        border: 1px solid rgba(251, 241, 232, 0.62);
        border-top: 0;
        background: transparent;
        transform: translate(-50%, -25%);
    }}

    .od-node.is-homework .od-node-icon::after {{
        width: 0.72rem;
        transform: translate(-50%, -0.74rem) rotate(0deg);
        transform-origin: center;
    }}

    .od-node.is-weak-spots .od-node-icon::before {{
        width: 1.38rem;
        transform: translate(-50%, -50%) rotate(45deg);
        transform-origin: center;
    }}

    .od-node.is-weak-spots .od-node-icon::after {{
        width: 1.38rem;
        transform: translate(-50%, -50%) rotate(135deg);
        transform-origin: center;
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
        font-size: 0.95rem;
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
        left: 1.65rem;
        top: 3.6rem;
        max-width: 19rem;
        padding: 0;
        background: transparent;
        text-shadow: 0 12px 28px rgba(0, 0, 0, 0.54);
        z-index: 4;
    }}

    .od-tree-eyebrow {{
        color: rgba(251, 241, 232, 0.56);
        font-size: 0.76rem;
        font-weight: 760;
        text-transform: uppercase;
    }}

    .od-tree-heading {{
        margin-top: 0.58rem;
        color: #fff7ef;
        font-size: 2.08rem;
        line-height: 1.04;
        font-weight: 820;
    }}

    .od-tree-body {{
        margin-top: 0.72rem;
        color: rgba(251, 241, 232, 0.74);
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
            min-height: 680px;
        }}

        .od-tree-aura {{
            left: 35%;
            width: 24rem;
        }}

        .od-tree-crown {{
            left: 41%;
            width: 19rem;
        }}

        .od-cosmic-ring {{
            opacity: 0.25;
            right: -6rem;
        }}

        .od-node {{
            width: 10.7rem;
            min-height: 4.35rem;
            grid-template-columns: 2rem minmax(0, 1fr);
            gap: 0.52rem;
            padding: 0.58rem;
        }}

        .od-node-icon {{
            width: 1.95rem;
            height: 1.95rem;
        }}

        .od-node small {{
            display: none;
        }}

        .od-tree-copy {{
            left: 1rem;
            right: 1rem;
            top: 1.1rem;
            max-width: 16.5rem;
        }}

        .od-tree-heading {{
            font-size: 1.72rem;
        }}
    }}
    </style>
    """
    components.html(tree_html, height=660, scrolling=False)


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
