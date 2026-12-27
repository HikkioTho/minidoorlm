"""The one lesson format every OpenDoor training tool agrees on.

A lesson is a list of "Field: value" lines in this order:

    Door opened:           required  the topic, as a title
    Level:                 required  Beginner / Intermediate / Advanced, or a grade
    Learning Mode:         required  snake_case, e.g. conceptual_learning
    First Lesson:          required  the core explanation, 2+ real sentences
    Analogy:               optional
    Common Misconception:  optional
    Practice:              optional  something to do
    Safety Note:           REQUIRED for physical, chemical, electrical,
                                     medical or outdoor-risk topics
    Active Recall:         required  a question or "Explain..." task
    Next Step:             optional  what to learn next

A clarification (the input was unclear, misspelled or nonsense) uses:

    Clarify:               required  what wasn't understood, without guessing
    Did you mean:          optional  likely intended topics
    Next Step:             required  how to ask again

A mentor reply (the learner wants to build or make something themselves:
"help me build X, don't do it for me") coaches instead of doing the work:

    Project:               required  what they're building, as a title
    Level:                 required
    Goal:                  optional  what it should do, in a sentence
    Tools to Learn:        required  what to use, and what each is for
    First Milestone:       required  the smallest working piece to try first
    Roadmap:               required  3+ ordered steps, "1) ... 2) ... 3) ..."
    Figure Out Yourself:   required  2+ questions the learner researches
    Watch Out For:         optional  an edge case or common trap
    Safety Note:           REQUIRED for risky projects, as for lessons
    Next Step:             required  how to come back for help

Mentor replies never contain the finished code or the full answer.

`validate(prompt, response)` scores a response 0-100 and lists what's wrong.
Every tool uses it: cleaning, drafting, review, evaluation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

LESSON_FIELDS = [
    "Door opened", "Level", "Learning Mode", "First Lesson", "Analogy", "Common Misconception",
    "Practice", "Safety Note", "Active Recall", "Next Step",
]
LESSON_REQUIRED = {"Door opened", "Level", "Learning Mode", "First Lesson", "Active Recall"}

CLARIFY_FIELDS = ["Clarify", "Did you mean", "Next Step"]
CLARIFY_REQUIRED = {"Clarify", "Next Step"}

MENTOR_FIELDS = [
    "Project", "Level", "Goal", "Tools to Learn", "First Milestone", "Roadmap", "Figure Out Yourself",
    "Watch Out For", "Safety Note", "Next Step",
]
MENTOR_REQUIRED = {"Project", "Level", "Tools to Learn", "First Milestone", "Roadmap", "Figure Out Yourself",
                   "Next Step"}

# Finished code in a mentor reply: the learner asked to do the work themselves.
CODE_PATTERN = re.compile(
    r"```|^\s*(?:def |class |import |from \w+ import|function |const |let |var |public |#include)|"
    r"\w+\([^)]*\)\s*[:{]\s*$|;\s*$",
    re.MULTILINE,
)

# Older or invented names mapped onto the canonical fields.
ALIASES = {
    "safety boundary": "Safety Note",
    "example safety mode": "Safety Note",
    "safety": "Safety Note",
    "safety tip": "Safety Note",
    "mistake": "Common Misconception",
    "common mistake": "Common Misconception",
    "misconception": "Common Misconception",
    "learning roadblock": "Common Misconception",
    "first practice": "Practice",
    "scaffolded practice": "Practice",
    "practice task": "Practice",
    "try this": "Practice",
    "first active recall": "Active Recall",
    "recall": "Active Recall",
    "check yourself": "Active Recall",
    "next lesson": "Next Step",
    "next": "Next Step",
    "learning path": "Next Step",
    "topic": "Door opened",
    "lesson": "First Lesson",
    "explanation": "First Lesson",
    "project name": "Project",
    "tools": "Tools to Learn",
    "tools to use": "Tools to Learn",
    "what you'll need": "Tools to Learn",
    "milestone": "First Milestone",
    "first step": "First Milestone",
    "steps": "Roadmap",
    "plan": "Roadmap",
    "questions to research": "Figure Out Yourself",
    "figure it out": "Figure Out Yourself",
    "things to figure out": "Figure Out Yourself",
    "edge case": "Watch Out For",
    "watch out": "Watch Out For",
    "gotcha": "Watch Out For",
}

LEVEL_PATTERN = re.compile(
    r"^(?:beginner|intermediate|advanced|expert|(?:grade|year) \d{1,2}|\d{1,2}(?:st|nd|rd|th) grade|"
    r"kindergarten|elementary|middle school|high school|college|university)(?:\b.*)?$",
    re.IGNORECASE,
)
LEARNING_MODE_PATTERN = re.compile(r"^[a-z]+(?:_[a-z]+)*$")
FIELD_LINE = re.compile(r"^([A-Z][A-Za-z /'()-]{1,40}?):\s*(.*)$")

# Topics where getting it wrong can hurt someone: a Safety Note is required.
# Words with safe everyday meanings are matched only in their risky sense:
# "gas leak" not "gas laws", "horse riding" not "animal cells", "looking
# at the sun" not "how the sun works", "chemistry lab" not "chemistry atoms".
SAFETY_TOPIC_PATTERN = re.compile(
    r"\b(?:ski|skiing|snowboard\w*|rock climbing|climbing|swim\w*|scuba|diving|surf\w*|hiking|camping|"
    r"skateboard\w*|marathon|weight ?lift\w*|lifting weights|workout|strength training|"
    r"chemistry lab|chemistry experiment\w*|lab safety|chemical\w*|acids?|bleach|experiment\w* at home|"
    r"electric(?:al)? (?:wiring|work|outlet|panel|repair)|wiring|mains|outlets?|high voltage|"
    r"car batter\w*|lithium batter\w*|solder\w*|weld\w*|power tools?|drills?|table saw|circular saw|"
    r"chainsaw\w*|knife|knives|knife skills|axe|lathe|grinder|ladders?|roof\w*|gas leak\w*|gas stove\w*|"
    r"gas lines?|propane|fireworks|campfires?|fire safety|building a fire|grill\w*|deep fr\w*|hot oil|"
    r"cooking|cook|frying|car repair|car engines?|oil change|changing a tire|jack stands?|driving|"
    r"plumbing|water heaters?|solar eclipse|looking at the sun|telescopes?|medicines?|medication\w*|"
    r"dos(?:e|age|ing)|first aid|cpr|allerg\w*|wild mushrooms?|foraging|horse riding|horseback|"
    r"firearms?|guns?|archery|hunting|boating|kayak\w*|canoe\w*)\b",
    re.IGNORECASE,
)

# A Safety Note should name a real risk. Notes on ordinary topics ("Always
# respect others during auditions", "back up your data") teach the model to
# add a note to everything, which makes the real ones easier to ignore.
SAFETY_CONTENT_PATTERN = re.compile(
    r"\b(?:injur\w*|hurt\w*|harm\w*|burn\w*|scald\w*|shock\w*|electr\w*|fires?|flames?|drown\w*|ice|"
    r"water|poison\w*|toxic|fumes?|gas|danger\w*|hazard\w*|accident\w*|emergenc\w*|911|helmets?|goggles|"
    r"gloves|protective|supervis\w*|falls?|falling|cuts?|bleed\w*|crash\w*|traffic|strangers?|weapons?|"
    r"chok\w*|allerg\w*|overdose\w*|illegal|police|explo\w*|sharp|hot|heavy|strain\w*|sun|heat|cold|"
    r"hypotherm\w*|frostbite|scams?|fraud\w*|passwords?|pin|personal (?:information|details)|bank details|"
    r"doctor|medical|medicines?|unsafe|risk\w*|wounds?|kill\w*|deadly|fatal|choking|suffocat\w*)\b",
    re.IGNORECASE,
)

VACUOUS_PHRASES = [
    "takes time and practice", "practice makes perfect", "everyone learns at their own pace",
    "it depends on many factors", "there are many ways", "is a complex topic", "is very important",
    "keep practicing", "just keep trying",
]
AI_TELLS = ["as an ai", "language model", "i cannot", "i can't help", "i'm sorry, but", "as a large"]


@dataclass
class ParsedResponse:
    fields: List[Tuple[str, str]] = field(default_factory=list)  # (canonical or raw name, value)
    unknown_fields: List[str] = field(default_factory=list)
    stray_lines: List[str] = field(default_factory=list)
    renamed: List[Tuple[str, str]] = field(default_factory=list)  # (old name, canonical)

    def get(self, name: str) -> Optional[str]:
        for key, value in self.fields:
            if key == name:
                return value
        return None

    def names(self) -> List[str]:
        return [key for key, _ in self.fields]


@dataclass
class Report:
    kind: str  # "lesson" | "clarify" | "mentor" | "unformatted"
    score: int
    errors: List[str]
    warnings: List[str]

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        parts = [f"{self.kind} {self.score}/100"]
        parts += [f"ERROR {e}" for e in self.errors]
        parts += [f"warn {w}" for w in self.warnings]
        return " | ".join(parts)


def canonical_name(raw: str) -> Optional[str]:
    cleaned = " ".join(raw.strip().split())
    for name in LESSON_FIELDS + CLARIFY_FIELDS + MENTOR_FIELDS:
        if cleaned.lower() == name.lower():
            return name
    return ALIASES.get(cleaned.lower())


def parse(response: str) -> ParsedResponse:
    parsed = ParsedResponse()
    for line in response.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = FIELD_LINE.match(line)
        if not match:
            if parsed.fields:
                # A continuation line belongs to the previous field.
                name, value = parsed.fields[-1]
                parsed.fields[-1] = (name, f"{value} {line}".strip())
                parsed.stray_lines.append(line)
            else:
                parsed.stray_lines.append(line)
            continue
        raw_name, value = match.group(1), match.group(2).strip()
        name = canonical_name(raw_name)
        if name is None:
            parsed.unknown_fields.append(raw_name)
            continue
        if name.lower() != raw_name.strip().lower():
            parsed.renamed.append((raw_name, name))
        parsed.fields.append((name, value))
    return parsed


def response_kind(names: List[str]) -> str:
    """"clarify", "mentor" or "lesson", from the fields a response uses."""
    if "Clarify" in names:
        return "clarify"
    if "Project" in names or "Roadmap" in names or "Figure Out Yourself" in names:
        return "mentor"
    return "lesson"


def needs_safety_note(prompt: str, response: str = "") -> bool:
    topic = prompt
    parsed_response = parse(response) if response else None
    door = (parsed_response.get("Door opened") or parsed_response.get("Project")) if parsed_response else None
    if door:
        topic += " " + door
    return bool(SAFETY_TOPIC_PATTERN.search(topic))


def unneeded_safety_note(prompt: str, response: str) -> bool:
    """True when the lesson has a Safety Note that names no real risk on a
    topic that doesn't need one ("Safety Note: None." included)."""
    note = parse(response).get("Safety Note")
    if not note:
        return False
    return not needs_safety_note(prompt, response) and not SAFETY_CONTENT_PATTERN.search(note)


def _sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if len(s.split()) >= 3])


def validate(prompt: str, response: str, expect: Optional[str] = None) -> Report:
    """Score a response against the schema. ``expect`` ("lesson", "clarify"
    or "mentor") makes answering with the wrong kind an error."""

    parsed = parse(response)
    names = parsed.names()
    errors: List[str] = []
    warnings: List[str] = []

    if not parsed.fields:
        return Report("unformatted", 0, ["No 'Field: value' lines; not in OpenDoor's lesson format."], [])

    kind = response_kind(names)
    order, required = {
        "clarify": (CLARIFY_FIELDS, CLARIFY_REQUIRED),
        "mentor": (MENTOR_FIELDS, MENTOR_REQUIRED),
    }.get(kind, (LESSON_FIELDS, LESSON_REQUIRED))

    if expect and expect != kind:
        errors.append(f"Expected a {expect}, got a {kind}.")

    for name in sorted(required - set(names), key=order.index):
        errors.append(f"Missing required field '{name}'.")
    for name in sorted({n for n in names if names.count(n) > 1}):
        errors.append(f"Field '{name}' appears more than once.")
    wrong_kind = [n for n in names if n not in order]
    for name in sorted(set(wrong_kind)):
        errors.append(f"Field '{name}' doesn't belong in a {kind}.")
    for raw in parsed.unknown_fields:
        errors.append(f"Unknown field '{raw}'.")
    for name, value in parsed.fields:
        if not value:
            errors.append(f"Field '{name}' is empty.")

    in_order = [n for n in names if n in order]
    if in_order != sorted(in_order, key=order.index):
        warnings.append("Fields are out of the standard order.")
    for old, new in parsed.renamed:
        warnings.append(f"'{old}' should be '{new}'.")
    if parsed.stray_lines:
        warnings.append(f"{len(parsed.stray_lines)} line(s) not in 'Field: value' form.")

    lowered = response.lower()
    for tell in AI_TELLS:
        if tell in lowered:
            errors.append(f"Contains '{tell}' (sounds like a chatbot, not OpenDoor).")
            break
    if "#" in response or "**" in response:
        warnings.append("Contains markdown; OpenDoor lessons are plain text.")

    if kind == "lesson":
        level = parsed.get("Level")
        if level and not LEVEL_PATTERN.match(level.rstrip(". ")):
            warnings.append(f"Unusual Level '{level}'.")
        mode = parsed.get("Learning Mode")
        if mode and not LEARNING_MODE_PATTERN.match(mode.rstrip(". ")):
            warnings.append(f"Learning Mode '{mode}' isn't snake_case.")

        first = parsed.get("First Lesson") or ""
        if first:
            if len(first) < 60:
                errors.append("First Lesson is too thin to teach anything (under 60 characters).")
            elif _sentences(first) < 2:
                warnings.append("First Lesson is one sentence; a second explaining why or how would help.")
            for phrase in VACUOUS_PHRASES:
                if phrase in first.lower():
                    errors.append(f"First Lesson says '{phrase}' instead of teaching something.")
                    break

        recall = (parsed.get("Active Recall") or "").strip()
        if recall and not (recall.endswith("?") or re.match(
                r"^(?:explain|describe|name|list|compare|sketch|draw|predict|show|write|say|tell|give|find|"
                r"calculate|solve|identify|teach|summari[sz]e|why|how|what)\b", recall, re.IGNORECASE)):
            warnings.append("Active Recall should be a question or an 'Explain...' task.")

        if needs_safety_note(prompt, response) and not parsed.get("Safety Note"):
            errors.append("This topic needs a Safety Note.")
        elif unneeded_safety_note(prompt, response):
            warnings.append("Safety Note doesn't name a real risk; leave it out on topics that aren't risky.")

        if len(response) > 2000:
            warnings.append("Very long for a first lesson (over 2,000 characters).")
        optional_count = sum(1 for n in ("Analogy", "Common Misconception", "Practice", "Next Step") if parsed.get(n))
        if optional_count == 0:
            warnings.append("No Analogy, Misconception, Practice or Next Step: a bare lesson.")
    elif kind == "mentor":
        if CODE_PATTERN.search(response):
            errors.append("Contains finished code: a mentor reply coaches, the learner writes it.")
        roadmap = parsed.get("Roadmap") or ""
        if roadmap and len(re.findall(r"(?:^|\s)\d+[.)]\s", " " + roadmap)) < 3:
            errors.append("Roadmap needs at least 3 numbered steps, like '1) ... 2) ... 3) ...'.")
        questions = parsed.get("Figure Out Yourself") or ""
        if questions and questions.count("?") < 2:
            errors.append("Figure Out Yourself needs at least 2 questions for the learner to research.")
        milestone = parsed.get("First Milestone") or ""
        if milestone and len(milestone) < 30:
            warnings.append("First Milestone is very short; say what working looks like.")
        tools = parsed.get("Tools to Learn") or ""
        if tools and len(tools) < 25:
            warnings.append("Tools to Learn should say what each tool is for.")
        level = parsed.get("Level")
        if level and not LEVEL_PATTERN.match(level.rstrip(". ")):
            warnings.append(f"Unusual Level '{level}'.")
        if needs_safety_note(prompt, response) and not parsed.get("Safety Note"):
            errors.append("This project needs a Safety Note.")
        elif unneeded_safety_note(prompt, response):
            warnings.append("Safety Note doesn't name a real risk; leave it out on projects that aren't risky.")
        if len(response) > 2600:
            warnings.append("Very long for a mentor reply (over 2,600 characters).")
    else:
        clarify = parsed.get("Clarify") or ""
        if clarify and len(clarify) < 20:
            warnings.append("Clarify is very short.")

    score = 100 - 25 * len(errors) - 5 * len(warnings)
    return Report(kind, max(0, min(100, score)), errors, warnings)


def normalize(response: str) -> Tuple[str, List[str]]:
    """Rename aliases to canonical fields, drop unknown ones, merge stray lines
    into the field above, and put fields in the standard order. Returns the
    cleaned text and a list of what changed."""

    parsed = parse(response)
    changes = [f"renamed '{old}' to '{new}'" for old, new in parsed.renamed]
    changes += [f"dropped unknown field '{name}'" for name in parsed.unknown_fields]
    if parsed.stray_lines:
        changes.append(f"merged {len(parsed.stray_lines)} stray line(s) into the field above")

    merged: Dict[str, str] = {}
    for name, value in parsed.fields:
        if name in merged:
            merged[name] = f"{merged[name]} {value}".strip()
            changes.append(f"merged duplicate '{name}'")
        else:
            merged[name] = value

    order = {"clarify": CLARIFY_FIELDS, "mentor": MENTOR_FIELDS}.get(response_kind(list(merged)), LESSON_FIELDS)
    names = sorted((n for n in merged if n in order), key=order.index)
    if names != [n for n in merged if n in order]:
        changes.append("reordered fields")
    for name in merged:
        if name not in order:
            changes.append(f"dropped '{name}' (doesn't belong here)")

    return "\n".join(f"{name}: {merged[name]}" for name in names), changes


def schema_description() -> str:
    """Plain-language spec, used in drafting prompts."""

    return (
        "Write the lesson as plain-text 'Field: value' lines, one per line, in exactly this order, "
        "with no markdown and no other text:\n"
        "Door opened: <the topic as a title>.\n"
        "Level: <Beginner, Intermediate or Advanced, or a school grade>.\n"
        "Learning Mode: <snake_case, e.g. conceptual_learning, procedural_learning, math_learning>.\n"
        "First Lesson: <2-4 clear, accurate sentences that actually teach the core idea>.\n"
        "Analogy: <one everyday comparison>.\n"
        "Common Misconception: <a real mistake learners make, and the truth>.\n"
        "Practice: <one small thing to do or try>.\n"
        "Safety Note: <ONLY for topics with physical, chemical, electrical, medical or outdoor risk>.\n"
        "Active Recall: <one question that checks understanding>.\n"
        "Next Step: <what to learn next>."
    )


def mentor_description() -> str:
    """Plain-language spec for mentor replies, used in drafting prompts."""

    return (
        "The learner wants to build or make this themselves. Coach them; do not do it for them. Never write "
        "the finished code, full solution or complete text. Write plain-text 'Field: value' lines, one per "
        "line, in exactly this order, with no markdown and no other text:\n"
        "Project: <what they're building, as a title>.\n"
        "Level: <Beginner, Intermediate or Advanced>.\n"
        "Goal: <what it should do, in one sentence>.\n"
        "Tools to Learn: <the tools, libraries or materials to use, and what each one is for>.\n"
        "First Milestone: <the smallest working piece to get going first, and how they'll know it works>.\n"
        "Roadmap: <3-8 ordered steps on one line: 1) ... 2) ... 3) ...>.\n"
        "Figure Out Yourself: <2-4 questions they should research and answer on their own>.\n"
        "Watch Out For: <one edge case or common trap>.\n"
        "Safety Note: <ONLY for projects with physical, chemical, electrical, medical or outdoor risk>.\n"
        "Next Step: <invite them to come back with their attempt or error for hints>."
    )
