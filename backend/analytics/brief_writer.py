"""Words the daily brief with a small model, and drops the text when it says more than the facts.

The model gets finished sentences (``brief.Fact.text``) and may only reword and join them, naming
the facts each sentence uses. ``problems`` then compares every number, date, place and direction
with those facts and refuses causes, superlatives and relative days. A refused text is sent back
once with the reasons; if the second one fails too, or the API does, the page shows the template.
No key means no call. The call is made once per refresh, never for a visitor.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from analytics.brief import Fact, Facts, select, template

MODEL = "claude-haiku-5-5"
#: USD per million tokens (input, output), prompts under 100K tokens, price list of 2027-01-01.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.00, 10.00)}
ATTEMPTS = 2
MAX_TOKENS = 6000  # thinking counts towards it; the text itself is about 300
TIMEOUT_S = 60
#: Not in ``.env``, which the public API process loads: only the refresh needs this key.
KEY_FILE = Path(__file__).resolve().parents[1] / ".env.refresh"

SYSTEM = """\
You write the daily brief of a European gas and power dashboard, read by traders and analysts.

You get facts, each with an id and a finished sentence. Write a headline and 3 to 5 sentences that \
tell them in plain, neutral English. Join related facts and vary the wording so that it reads as \
one short text, not a list. Keep the facts in the order given, and use all of them.

Rules, checked by a program that rejects the text:
- Use only what the facts say. Copy numbers exactly as written, with their unit: no rounding, no \
new sums, differences, ratios or percentages. Write numbers as digits, never as words.
- Write dates as the facts do ("Saturday 2 January"). Never write today, tomorrow, yesterday, now.
- Never give or hint at a cause (because, due to, driven by, amid, after, as demand...).
- No superlatives or comparisons the facts do not make (record, highest, sharpest, most, strong).
- Keep place names as written. Every sentence lists the ids of all the facts it uses.
- The headline is under 90 characters and has no full stop."""

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "facts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text", "facts"],
            "additionalProperties": False,
        },
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "facts": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "facts"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["headline", "sentences"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------- the checks

_WEEKDAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_DATE = re.compile(rf"(?:({_WEEKDAYS}),? )?(\d{{1,2}}) ({_MONTHS})\b")
_DAY_WORD = re.compile(rf"\b(?:{_WEEKDAYS}|{_MONTHS}(?<!May))\b")
_NUMBER = re.compile(r"(?<![\w.,])[-\u2212+]?\d[\d,]*(?:\.\d+)?")
_SENSES = {
    "up": r"up|ris(?:e|es|ing)|rose|risen|higher|increas\w*|climb\w*|gain\w*|jump\w*|add(?:s|ed|ing)"
    r"|advanc\w*|surg\w*|soar\w*|grew|grow\w*",
    "down": r"down|fall(?:s|ing|en)?|fell|lower|decreas\w*|declin\w*|drop\w*|slid\w*|slip\w*|los(?:t|es|ing)"
    r"|eas(?:ed|es|ing)|shed\w*|plung\w*|shr[aiu]nk\w*|retreat\w*",
    "above": r"above|over",
    "below": r"below|under|short of",
}
_SENSES = {k: re.compile(rf"\b(?:{v})\b", re.IGNORECASE) for k, v in _SENSES.items()}
_BANNED = {
    "a cause": r"because|due to|driven|drove|drives|caus\w+|thanks to|amid|owing|result\w*|reflect\w*"
    r"|on the back of|pushed|pulled|helped|weigh\w+|support\w*|boost\w*|following|after|as demand"
    r"|as supply|led by|linked to|explain\w*|suggest\w*|signal\w*|despite",
    "a superlative or a judgement": r"record|highest|lowest|sharpest|largest|biggest|steepest|most|least"
    r"|unprecedented|strong\w*|weak\w*|significant\w*|sharp\w*|dramatic\w*|unusual\w*|since",
    "a relative day": r"today|tomorrow|yesterday|now|currently|tonight|overnight|this (?:morning|week)",
    "a number in words": r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half|halv\w+"
    r"|doubl\w+|tripl\w+|dozen\w*|twice|quarter\w*|third\w*",
}
_BANNED = {k: re.compile(rf"\b(?:{v})\b", re.IGNORECASE) for k, v in _BANNED.items()}
#: Country names that are part of ``NAMES`` or near them: a place left over is one no fact names.
_COUNTRIES = (
    "Germany|France|Netherlands|Belgium|Austria|Switzerland|Italy|Spain|Portugal|Poland|Czechia"
    "|Czech|Hungary|Romania|Greece|Denmark|Norway|Sweden|Finland|Ireland|Lithuania|Latvia|Estonia"
    "|Britain|UK|Bulgaria|Croatia|Slovenia|Slovakia|Serbia|Russia|Ukraine|Iberia|Nordics?|Balkans?"
    "|German|French|Dutch|Belgian|Austrian|Swiss|Italian|Spanish|Polish|Hungarian|Romanian|Greek"
    "|Danish|Norwegian|Swedish|Finnish|Irish|Lithuanian|Nordic|Iberian"
)
_COUNTRY = re.compile(rf"\b(?:{_COUNTRIES})\b")


def _dates(text: str) -> set[tuple[str, str]]:
    return {(d, m) for _, d, m in _DATE.findall(text)}


def _weekdays(text: str) -> dict[tuple[str, str], str]:
    return {(d, m): w for w, d, m in _DATE.findall(text) if w}


def _numbers(text: str) -> set[str]:
    """Quantities without their sign (the sign has its own check) or thousands separator."""
    found = _NUMBER.findall(_DATE.sub(" ", text))
    return {n.replace(",", "").lstrip("-\u2212+") for n in found}


def _negatives(text: str) -> set[str]:
    found = _NUMBER.findall(_DATE.sub(" ", text))
    return {n.replace(",", "")[1:] for n in found if n[0] in "-\u2212"}


def check_sentence(text: str, cited: list[Fact]) -> list[str]:
    """What ``text`` says that the facts it cites do not."""
    bad: list[str] = []
    source = " ".join(f.text for f in cited)
    if extra := _numbers(text) - _numbers(source):
        bad.append(f"numbers not in the cited facts: {', '.join(sorted(extra))}")
    below_zero = _negatives(source)
    if flipped := {n for n in _numbers(text) & below_zero if n not in _negatives(text)}:
        bad.append(f"lost the minus sign of: {', '.join(sorted(flipped))}")
    if flipped := _negatives(text) - below_zero:
        bad.append(f"minus sign not in the cited facts: {', '.join(sorted(flipped))}")
    if extra := _dates(text) - _dates(source):
        bad.append(f"dates not in the cited facts: {', '.join(' '.join(d) for d in sorted(extra))}")
    known = _weekdays(source)
    if any(known.get(d, w) != w for d, w in _weekdays(text).items()):
        bad.append("a weekday that does not match its date")
    if loose := _DAY_WORD.findall(_DATE.sub(" ", text)):
        bad.append(f"a day or month without its full date: {', '.join(loose)}")

    allowed = {d for f in cited for d in f.directions}
    for sense, words in _SENSES.items():
        if sense not in allowed and (hit := words.search(text)):
            bad.append(f'"{hit[0]}" but no cited fact goes {sense}')

    rest = text
    for name in sorted({p for f in cited for p in f.places}, key=len, reverse=True):
        rest = re.sub(re.escape(name), " ", rest, flags=re.IGNORECASE)
    if places := _COUNTRY.findall(rest):
        bad.append(f"places the cited facts do not name: {', '.join(places)}")
    for what, words in _BANNED.items():
        if hit := words.search(text):
            bad.append(f'{what}: "{hit[0]}"')
    if "\u2014" in text or "\u2013" in text:
        bad.append("a dash used as punctuation")
    return bad


def problems(answer: dict, facts: list[Fact]) -> list[str]:
    """Every reason to refuse a model's text; empty when it can be shown."""
    by_id = {f.id: f for f in facts}
    bad: list[str] = []
    used: set[str] = set()
    parts = [("headline", answer["headline"])]
    parts += [(f"sentence {i}", s) for i, s in enumerate(answer["sentences"], 1)]
    for where, part in parts:
        ids = part["facts"]
        if unknown := [i for i in ids if i not in by_id]:
            bad.append(f"{where}: unknown fact ids {', '.join(unknown)}")
        cited = [by_id[i] for i in ids if i in by_id]
        if not cited:
            bad.append(f"{where}: cites no fact")
        bad += [f"{where}: {p}" for p in check_sentence(part["text"], cited)]
        if where != "headline":
            used |= set(ids)
    if not 1 <= len(answer["sentences"]) <= 6:
        bad.append(f"{len(answer['sentences'])} sentences")
    if len(answer["headline"]["text"]) > 110:
        bad.append("headline: too long")
    if left := [f.id for f in facts if f.id not in used]:
        bad.append(f"facts not told: {', '.join(left)}")
    return bad


# ---------------------------------------------------------------- the call


@dataclass
class Answer:
    """One reply of the model: its raw text and what it cost."""

    text: str
    input_tokens: int = 0
    output_tokens: int = 0


Ask = Callable[[list[dict]], Answer]


def read_key() -> str | None:
    """``ANTHROPIC_API_KEY`` from the environment, else from ``backend/.env.refresh``."""
    if key := os.environ.get("ANTHROPIC_API_KEY"):
        return key
    if not KEY_FILE.exists():
        return None
    for line in KEY_FILE.read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "ANTHROPIC_API_KEY":
            return value.strip().strip("\"'") or None
    return None


def claude(key: str, model: str = MODEL) -> Ask:
    """An ``Ask`` that calls the Claude API. A reply that is not a full answer raises."""
    import anthropic

    client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT_S, max_retries=1)

    def ask(messages: list[dict]) -> Answer:
        reply = client.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM,
            messages=messages,
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": SCHEMA},
            },
        )
        if reply.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed
            raise RuntimeError(f"no usable answer: {reply.stop_reason}")
        text = next(b.text for b in reversed(reply.content) if b.type == "text")
        return Answer(text, reply.usage.input_tokens, reply.usage.output_tokens)

    return ask


def prompt(chosen: list[Fact]) -> str:
    """The user message: the facts as JSON, in reading order."""
    return json.dumps([{"id": f.id, "fact": f.text} for f in chosen], ensure_ascii=False, indent=1)


def compose(facts: Facts, ask: Ask, model: str = MODEL) -> dict:
    """The model's text if it passes the checks within ``ATTEMPTS``, else the template."""
    chosen = select(facts.facts)
    spent = {"input_tokens": 0, "output_tokens": 0}
    why = ""
    messages = [{"role": "user", "content": prompt(chosen)}]
    tries = 0
    try:
        while tries < ATTEMPTS:
            tries += 1
            answer = ask(messages)
            spent["input_tokens"] += answer.input_tokens
            spent["output_tokens"] += answer.output_tokens
            written = json.loads(answer.text)
            bad = problems(written, chosen)
            if not bad:
                return {
                    "headline": written["headline"]["text"].rstrip("."),
                    "sentences": written["sentences"],
                    "source": "model",
                    "model": model,
                    "note": "",
                    "attempts": tries,
                    **spent,
                }
            why = "; ".join(bad)
            logger.warning(f"brief: attempt {tries} refused: {why}")
            # A fresh question, not a longer conversation: no thinking block to carry over.
            messages = [
                {
                    "role": "user",
                    "content": f"{prompt(chosen)}\n\nYour last text was rejected:\n{answer.text}\n\n"
                    f"Reasons:\n- " + "\n- ".join(bad) + "\n\nWrite it again without them.",
                }
            ]
    except Exception as exc:  # network, refusal, bad JSON: the brief still appears
        why = f"{type(exc).__name__}: {exc}"[:300]
        logger.warning(f"brief: no model text, template used: {why}")
    return {
        **template(facts),
        "source": "template",
        "model": None,
        "note": why,
        "attempts": tries,
        **spent,
    }


def write(facts: Facts) -> dict:
    """The text of the brief, for ``brief.finish_snapshot``."""
    key = read_key()
    if key is None or not facts.facts:
        note = "no API key" if key is None else "no facts"
        logger.info(f"brief: template used, {note}")
        return {
            **template(facts), "source": "template", "model": None, "note": note,
            "attempts": 0, "input_tokens": 0, "output_tokens": 0,
        }  # fmt: skip
    text = compose(facts, claude(key))
    logger.info(
        f"brief: {text['source']} after {text['attempts']} attempts, "
        f"{text['input_tokens']} tokens in, {text['output_tokens']} out"
    )
    return text
