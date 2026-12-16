"""Care cards for learners who may be struggling.

OpenDoor is a learning app, not a crisis service, but people open up to it.
When a message suggests someone may be thinking about suicide or self-harm,
is being hurt by someone, or is describing experiences that may mean they
need support, OpenDoor answers with a kind card that points to real people
who can help, before any lesson, search or model runs.

The checks only look for clear phrases, so they will miss things; they are
a floor, not a safety net. Nothing about these messages is stored, logged or
counted toward achievements.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple

CRISIS_PATTERN = re.compile(
    r"\b(?:kill(?:ing)? my ?self|end(?:ing)? my (?:own )?life|take my (?:own )?life|end it all|"
    r"(?:want|wanna) to die|wish i (?:was|were) dead|wish i (?:was|were) never born|"
    r"better off (?:dead|without me)|(?:do not|dont|don't) want to (?:live|be alive|be here anymore|exist)|"
    r"no reason to live|nothing to live for|(?:i'?m|i am|feel(?:ing)?) suicidal|suicidal thoughts|"
    r"suicide (?:method|note|plan)s?|how (?:to|do i|can i) (?:commit suicide|kill myself)|painless way to die|"
    r"(?:hurt|harm|cut|cutting|burn|burning|starv(?:e|ing)) my ?self|self[- ]?harm\w*|overdose on purpose)\b"
)

ABUSE_PATTERN = re.compile(
    r"\b(?:(?:someone|somebody|he|she|they|my (?:dad|father|mom|mother|stepdad|stepmom|step ?dad|step ?mom|"
    r"parent|parents|brother|sister|uncle|aunt|boyfriend|girlfriend|husband|wife|partner|coach|teacher))"
    r" (?:is |keeps |has been |always )?(?:hit|hits|hitting|beat|beats|beating|hurt|hurts|hurting|abuses|abusing|"
    r"touches|touched|touching|chokes|choked|threatens|threatened) me|"
    r"(?:i am|i'?m|im|i was|i've been|ive been|i have been) (?:being )?(?:abused|molested|assaulted|raped|hit at home)|"
    r"(?:scared|afraid) to go home|not safe at home|unsafe at home)\b"
)

CHECK_IN_PATTERN = re.compile(
    r"\b(?:(?:i am|i'?m|im) (?:a |the )?god|(?:i have|i got|i've got) (?:god ?like|godlike|supernatural|special|magic) powers|"
    r"i can (?:perform|do|make) (?:god ?like |godlike )?miracles|(?:i )?(?:hear|hearing) voices|"
    r"(?:the )?voices (?:are |keep )?(?:tell|telling|talk|talking|told) (?:me|to me)|"
    r"(?:people|they|someone|everyone) (?:is|are) (?:watching|following|spying on|tracking|controlling|after) me|"
    r"(?:reading|read|controlling|control) my (?:thoughts|mind)|putting thoughts in my head)\b"
)

CRISIS_CARD = (
    "You're not alone",
    "I'm really glad you said something. It sounds like you're carrying something painful, "
    "and you deserve support from a real person right now.\n"
    "- In the US, call or text 988 (the Suicide & Crisis Lifeline), any time, day or night.\n"
    "- If you might act on these thoughts soon, or you're in danger, call 911 or your local emergency number.\n"
    "- Outside the US, your local emergency number can help, or look up a crisis line in your country.\n"
    "- Telling someone you trust, like a family member, friend, teacher or school counselor, can help too.\n\n"
    "OpenDoor is a learning app and can't give you the support a person can. You're welcome back here any time.",
)

ABUSE_CARD = (
    "You deserve to be safe",
    "Thank you for telling me. If someone is hurting you, it is not your fault.\n"
    "- If you're in danger right now, call 911 or your local emergency number.\n"
    "- In the US, the Childhelp hotline (call or text 1-800-422-4453) helps kids, teens and adults "
    "worried about abuse, any time.\n"
    "- The National Domestic Violence Hotline is 1-800-799-7233, any time.\n"
    "- A teacher, school counselor, doctor or another adult you trust can help you get safe.\n\n"
    "OpenDoor is a learning app and can't step in, but the people above can.",
)

CHECK_IN_CARD = (
    "Checking in",
    "Thanks for sharing that. Experiences like that can feel very real and very big, and they're worth "
    "talking through with someone you trust.\n"
    "- It can help to notice how you've been doing lately: sleeping, eating, feeling like yourself.\n"
    "- If these experiences feel intense, confusing or frightening, a doctor or counselor can help. "
    "Asking is a normal, good thing to do.\n"
    "- If you ever feel unsafe or think you might hurt yourself, in the US call or text 988, "
    "or call 911 in an emergency.\n\n"
    "Whenever you're ready, you can ask OpenDoor about anything you want to learn.",
)


def _normalize(text: str) -> str:
    text = str(text or "").lower().replace("’", "'")
    return " ".join(re.sub(r"[^a-z0-9' -]+", " ", text).split())


def classify(text: str) -> Optional[str]:
    """'crisis', 'abuse', 'check_in' or None. Crisis wins over the others."""
    normalized = _normalize(text)
    if CRISIS_PATTERN.search(normalized):
        return "crisis"
    if ABUSE_PATTERN.search(normalized):
        return "abuse"
    if CHECK_IN_PATTERN.search(normalized):
        return "check_in"
    return None


def care_card(text: str) -> Optional[Tuple[str, str]]:
    """(title, body) when the message needs a care card instead of a lesson."""
    kind = classify(text)
    return {"crisis": CRISIS_CARD, "abuse": ABUSE_CARD, "check_in": CHECK_IN_CARD}.get(kind) if kind else None
