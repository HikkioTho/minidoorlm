"""Tutor-voice replies for the no-model baseline.

This is NOT a language model. It looks things up in OpenDoor's learning
objects and wraps what it finds in the way a close tutor would say it:
short, plain, one check question, no list of "related topics". It also
handles the three small moments a lookup would otherwise fumble:

  - a greeting or thanks   -> answered like a person, not searched
  - "I don't get it"       -> re-teaches the PREVIOUS topic from a different
                              angle (analogy, then a hands-on task), instead
                              of repeating the same explanation
  - no match               -> says plainly that it doesn't have this one and
                              asks what the learner is trying to do, rather
                              than bluffing

Anything open-ended beyond the knowledge base needs a real model; the chat
lab's system prompt (chat_lab.GUARDED_SYSTEM) is what gives that model the
same voice.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

MIN_MATCH_SCORE = 8.0

GREETING = re.compile(r"^\s*(hi|hello|hey|yo|sup|good (morning|afternoon|evening))\b[\s!.?,]*$", re.I)
THANKS = re.compile(r"^\s*(thanks|thank you|thx|ty|cheers|appreciate it)\b", re.I)
CONFUSED = re.compile(
    r"(don'?t (really )?(get|understand)|do not (get|understand)|confus|i'?m lost|makes? no sense"
    r"|still (don'?t|not)|explain (it )?(again|differently|simpler)|another way|simpler|what do you mean)",
    re.I,
)


def _find_topic(question: str):
    """Best learning-object match for a message, or None, plus sibling objects."""

    from learning_search import search_learning_objects

    hits = search_learning_objects(question, limit=4)
    if not hits or hits[0].score < MIN_MATCH_SCORE:
        return None, []

    best = hits[0].learning_object
    same_topic = [
        hit.learning_object
        for hit in hits
        if hit.learning_object.topic.lower() == best.topic.lower() and hit.score >= MIN_MATCH_SCORE
    ]
    return best, same_topic


def _first(values: List[str]) -> str:
    return next((value.strip() for value in values if value and value.strip()), "")


def _analogy(objects) -> str:
    for item in objects:
        if isinstance(item.metadata, dict):
            analogy = str(item.metadata.get("analogy", "")).strip()
            if analogy:
                return analogy
    return ""


def _previous_topic(messages: List[Dict[str, str]]):
    for message in reversed(messages[:-1]):
        if message["role"] != "user":
            continue
        best, siblings = _find_topic(message["content"])
        if best:
            return best, siblings
    return None, []


def _explain(best, siblings) -> str:
    body = (best.answer or best.content).strip()
    parts = [body]

    slip = _first(best.misconceptions)
    if slip:
        parts.append("One thing people often get wrong: " + slip[0].lower() + slip[1:].rstrip(".") + ".")

    question = _first(best.learning_questions)
    if question:
        parts.append(
            "Quick check, in your own words: " + question + "\nTell me where it gets fuzzy and we'll work on that part."
        )
    else:
        parts.append("Tell me what you make of that, and where it gets fuzzy.")

    return "\n\n".join(parts)


def _reteach(best, siblings) -> str:
    analogy = _analogy(siblings or [best])
    task = _first(best.practice_tasks)

    if analogy:
        return (
            f"Okay, let me come at {best.topic} from a different angle instead of saying it again.\n\n"
            f"{analogy}\n\n"
            "That's a comparison, not the real thing, so it will break down if you push it hard. "
            "If part of it feels wrong, tell me which part and we'll fix that piece."
        )

    if task:
        return (
            f"Let's skip the definition for {best.topic} and try it instead.\n\n{task}\n\n"
            "Have a go and tell me what you get. A wrong attempt is useful here, "
            "it shows me exactly which piece to explain."
        )

    return (
        f"Fair enough, my first explanation of {best.topic} clearly didn't land.\n\n"
        "Which part lost you: a word I used, or the idea itself? Point at the first spot "
        "that stopped making sense and I'll start there."
    )


def tutor_reply(messages: List[Dict[str, str]]) -> Tuple[str, Optional[str]]:
    """Return (text, error). error is set only if the knowledge base failed."""

    question = messages[-1]["content"].strip()

    if GREETING.match(question):
        return "Hey, good to see you. What are you working on, or what do you want to get your head around today?", None

    if THANKS.match(question):
        return "Anytime. When you're ready, try explaining it back to me without looking. That's the real test.", None

    try:
        if CONFUSED.search(question):
            best, siblings = _previous_topic(messages)
            if best:
                return _reteach(best, siblings), None
            return (
                "No problem, that's what I'm here for. What's the thing that isn't clicking? "
                "Tell me the topic and the last bit that still made sense.",
                None,
            )

        best, siblings = _find_topic(question)
    except Exception as error:  # a broken knowledge base must not break chat
        return "I couldn't reach my notes just now.", str(error)

    if best:
        return _explain(best, siblings), None

    return (
        "I don't have that one in my notes yet, and I'd rather say so than guess. "
        "What are you trying to do with it, and what do you already know about it? "
        "Even without my notes I can help you work out what to look at first.\n\n"
        "(I'm the built-in baseline, a lookup over my notes rather than a full language model. "
        "Connect a model for open-ended answers.)",
        None,
    )
