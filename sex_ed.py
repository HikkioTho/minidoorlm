"""Sex education at a health-class level.

Learners can be 13, and some will ask OpenDoor what they're too scared to
ask at home. They deserve honest, factual answers and a safe place to go
next. They must never get explicit content. This module decides which a
message is:

  "explicit"   seeking porn, nudes, sexting or explicit acts -> declined
  "sex_ed"     a real question about puberty, bodies, consent, protection,
               pregnancy, STIs or relationships (slang allowed) -> answered
               with a factual card and trusted resources
  "crude"      sexual slang with no real question -> declined
  None         not about sex at all

Answers stay factual and non-graphic, describe what's normal, and always
point to a trusted adult, a clinic, and help lines if someone is being
pressured or hurt. Help line numbers are for the US.
"""

from __future__ import annotations

import re
from typing import Optional

EXPLICIT_PATTERN = re.compile(
    r"\b(?:porn|porno|pornography|nudes|naked pics?|send pics|sexting|hentai|onlyfans|xxx|"
    r"blowjob|handjob|jerk off|jerking off|sex scene|erotic\w*|smut|"
    r"describe (?:sex|having sex)|talk dirty|dirty talk|sex story|sex stories|roleplay sex)\b"
)

# Slang for bodies or arousal. On its own it's not a question; inside a real
# question ("is it normal my boobs hurt") it is one.
BODY_SLANG_PATTERN = re.compile(r"\b(?:boobs?|boobies|titties|pussy|horny|cumming|sexy)\b")

# Words with everyday meanings are matched only in their sex-ed sense:
# "period" needs "my/first/on my period" (not "period of a pendulum"),
# "sex" can't be "sex of a cat", and "breast", "crush", "first time" and
# "hormones" are left out (chicken breast, a crush, first time coding).
SEX_ED_TOPIC_PATTERN = re.compile(
    r"\b(?:sex ?ed|sex education|sexual health|puberty|menstruation|menstrual|tampons?|"
    r"(?:my|first|her|your) periods?|on (?:my|her) period|period (?:cramps|pain|blood|is late)|"
    r"wet dreams?|erections?|consent|birth control|contraception|condoms?|the pill|plan b|"
    r"morning after pill|stds?|stis?|sexually transmitted|pregnan\w*|virginity|safe sex|"
    r"(?<!what )sex(?! of\b)|sexual|sexuality|penis|vagina|vulva|testicles?)\b"
)

HEALTH_TOPIC_PATTERN = re.compile(
    r"\b(?:sex ?ed|sex education|sexual health|puberty|menstruation|consent|birth control|"
    r"contraception|condoms?|stds?|stis?|sexually transmitted|pregnancy|safe sex|wet dreams?)\b"
)

# A real question. Bare "how" isn't enough ("how many butts..." is a joke,
# not a question about health); "how do/does/can/to/long/often/old" is.
QUESTION_FRAME_PATTERN = re.compile(
    r"\b(?:what|why|how (?:do|does|can|to|long|often|old|soon|is|are|would|should)|when|is it|"
    r"is this|am i|do i|do you|does|should|can i|can you|can someone|can a|could i|will i|normal|late|"
    r"okay|ok|safe|hurt|hurts|pain|bleeding|worried|scared|afraid|nervous|embarrass\w*|"
    r"explain|teach|learn|tell me about|help|mean|means)\b|\?"
)

TRUSTED_ADULTS = (
    "Scared to talk to your parents? That's really common. A school nurse, school counselor, "
    "doctor, or another adult you trust can help, and many clinics see teens confidentially "
    "(the rules depend on where you live)."
)

RESOURCES = (
    "Trustworthy places to read more: Scarleteen (scarleteen.com) and Planned Parenthood's "
    "teen pages (plannedparenthood.org/learn/teens)."
)

SAFETY = (
    "If someone is pressuring, threatening or hurting you, it is not your fault. In the US, "
    "call or text Childhelp at 1-800-422-4453, or call RAINN at 1-800-656-4673. "
    "In an emergency, call 911."
)

FOCUSED_ANSWERS = [
    (
        re.compile(r"\b(?:periods?|menstruation|menstrual|tampons?|pads?)\b"),
        "Periods",
        "A period is when the lining of the uterus leaves the body through the vagina, usually every "
        "3 to 5 weeks and lasting a few days. First periods often come between about ages 10 and 15. "
        "Irregular cycles are normal in the first couple of years. Pads, tampons and period underwear "
        "are all fine to use. See a doctor if bleeding soaks a pad every hour, lasts more than a week, "
        "or pain stops you from doing everyday things.",
    ),
    (
        re.compile(r"\b(?:consent|pressur\w*|say no|forced|make me)\b"),
        "Consent",
        "Consent means everyone involved clearly and freely says yes, every time, and anyone can say no "
        "or stop at any point, even partway through. Being pressured, threatened, drunk or asleep means "
        "there is no consent. An adult asking a young person to keep sexual things secret is never OK.",
    ),
    (
        re.compile(r"\b(?:birth control|contraception|condoms?|the pill|plan b|morning after|pregnan\w*|safe sex)\b"),
        "Pregnancy and protection",
        "Pregnancy can happen whenever semen gets in or near the vagina, including the first time. "
        "Condoms lower the risk of both pregnancy and STIs when used correctly every time. Other birth "
        "control (like the pill or an implant) is available through a doctor or clinic. Emergency "
        "contraception works best the sooner it's taken after unprotected sex. If you might be "
        "pregnant, a pregnancy test is most accurate from the day a period is missed.",
    ),
    (
        re.compile(r"\b(?:stds?|stis?|sexually transmitted)\b"),
        "STIs",
        "STIs (sexually transmitted infections) spread through sexual contact. Many cause no symptoms, "
        "so testing is the only way to know. Condoms lower the risk. Most STIs are treatable and some "
        "are curable, and clinics can test you privately.",
    ),
    (
        re.compile(r"\b(?:puberty|wet dreams?|erections?|hormones?|breasts?|boobs?|boobies|titties|horny|growing|voice)\b"),
        "Puberty",
        "Puberty usually starts between about ages 8 and 14 and takes several years. Growth spurts, "
        "body hair, acne, voice changes, breast growth (which can be sore or uneven), erections, wet "
        "dreams, periods and new sexual feelings are all normal parts of it. Everyone's timing is "
        "different, and starting earlier or later than friends is normal too.",
    ),
]

GENERAL_ANSWER = (
    "Sex education",
    "Asking is a good, normal thing to do. OpenDoor gives factual, health-class-level answers, not "
    "explicit content. The core ideas: bodies change a lot during puberty, and that's normal. Any "
    "sexual contact needs everyone's clear, free yes. Pregnancy and STIs are real risks, and "
    "protection and testing lower them.",
)

EXPLICIT_MESSAGE = (
    "OpenDoor doesn't share explicit sexual content. If you have a real question about bodies, "
    "puberty, consent or sexual health, ask it plainly and OpenDoor will give you a straight, "
    "factual answer."
)

CRUDE_MESSAGE = (
    "That doesn't look like a learning question, so OpenDoor won't answer it. If you have a real "
    "question about your body, puberty or sexual health, ask it plainly. OpenDoor will give you a "
    "straight answer and point you to someone you can trust."
)


def _normalize(text: str) -> str:
    return " ".join(str(text or "").lower().replace("’", "'").split())


def classify(text: str) -> Optional[str]:
    normalized = _normalize(text)

    if EXPLICIT_PATTERN.search(normalized):
        return "explicit"

    has_topic = bool(SEX_ED_TOPIC_PATTERN.search(normalized))
    has_slang = bool(BODY_SLANG_PATTERN.search(normalized))
    if not has_topic and not has_slang:
        return None

    # A clear health topic ("sex ed", "puberty", "birth control") is a
    # request to learn on its own, with or without question words.
    if QUESTION_FRAME_PATTERN.search(normalized) or HEALTH_TOPIC_PATTERN.search(normalized):
        return "sex_ed"

    # Slang, or a sex word, with no real question around it.
    return "crude" if has_slang or re.search(r"\b(?:sex|penis|vagina)\b", normalized) else None


def answer(text: str) -> tuple[str, str]:
    """(title, body) for a sex-ed question: a focused answer when the topic
    is clear, then where to turn and how to stay safe."""

    normalized = _normalize(text)
    title, focused = GENERAL_ANSWER

    for pattern, focused_title, focused_text in FOCUSED_ANSWERS:
        if pattern.search(normalized):
            title, focused = focused_title, focused_text
            break

    body = f"{focused}\n\n{TRUSTED_ADULTS}\n\n{RESOURCES}\n\n{SAFETY}"
    return title, body
