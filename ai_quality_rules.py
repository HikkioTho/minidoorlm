from dataclasses import dataclass
from typing import List


@dataclass
class QualityRule:
    id: str
    title: str
    rule: str
    why_it_matters: str
    check: str


AI_BUILD_RULES: List[QualityRule] = [
    QualityRule(
        id="problem_first",
        title="Problem first, technology second",
        rule="Do not add a model, database, animation, agent, or frontend framework unless it solves a named user problem.",
        why_it_matters="AI projects fail when they start with technology instead of a real user need.",
        check="Can we explain what user pain this change fixes in one sentence?",
    ),
    QualityRule(
        id="no_fake_confidence",
        title="No fake confidence",
        rule="If OpenDoor does not understand the user, it must clarify or admit the content is not loaded yet.",
        why_it_matters="Fake confidence destroys trust faster than missing content.",
        check="Does the output say what OpenDoor understood and what it is unsure about?",
    ),
    QualityRule(
        id="no_generic_ai_copy",
        title="No generic AI copy",
        rule="Avoid hollow phrases like unlock your potential, seamless experience, cutting-edge, revolutionary, and digital landscape.",
        why_it_matters="Generic AI copy makes the product feel fake, lazy, and untrustworthy.",
        check="Would a real founder, teacher, tutor, or learner actually say this?",
    ),
    QualityRule(
        id="no_ai_slop_ui",
        title="No AI-slop UI",
        rule="Avoid default purple gradient hero sections, identical three-card layouts, random glow buttons, and decorative effects that do not improve use.",
        why_it_matters="The interface should feel designed around OpenDoor's identity, not generated from a generic SaaS prompt.",
        check="Does every visual element help the learner know where to go next?",
    ),
    QualityRule(
        id="lightweight_first_load",
        title="Lightweight first load",
        rule="The first page should load a shell and route users into sections, not render every heavy component at once.",
        why_it_matters="Users should not pay a memory or performance cost for sections they have not opened.",
        check="Does this view render only the active section?",
    ),
    QualityRule(
        id="evaluation_loop",
        title="Every feature needs evaluation",
        rule="Every new feature needs a test prompt, expected behavior, and failure condition.",
        why_it_matters="Without evaluation loops, OpenDoor cannot tell improvement from drift.",
        check="Did we add smoke tests or manual tests for this change?",
    ),
    QualityRule(
        id="data_quality",
        title="Learning data must be structured",
        rule="Do not dump raw content into OpenDoor without schema, source notes, safety level, aliases, and object type.",
        why_it_matters="Poor data quality creates bad answers and broken routing.",
        check="Can this content be searched, cited, routed, and reused?",
    ),
    QualityRule(
        id="maintenance",
        title="Design for maintenance",
        rule="New systems should be modular, logged, and easy to disable.",
        why_it_matters="AI apps need ongoing tuning, bug fixing, and content repair.",
        check="Can we remove or replace this feature without breaking the app?",
    ),
]


def get_quality_rules() -> List[QualityRule]:
    return AI_BUILD_RULES


def format_quality_rules() -> str:
    lines = ["OpenDoor AI Build Rules", ""]

    for rule in AI_BUILD_RULES:
        lines.append(rule.title)
        lines.append(f"Rule: {rule.rule}")
        lines.append(f"Why: {rule.why_it_matters}")
        lines.append(f"Check: {rule.check}")
        lines.append("")

    return "\n".join(lines)
