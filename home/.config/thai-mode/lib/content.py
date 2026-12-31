"""Phrases, with the polite ending you use."""
from datetime import date

# ค่ะ ends a statement and คะ ends a question. ครับ does both.
POLITE = {
    ("khrap", "statement"): ("ครับ", "khráp"),
    ("khrap", "question"): ("ครับ", "khráp"),
    ("kha", "statement"): ("ค่ะ", "khâ"),
    ("kha", "question"): ("คะ", "khá"),
}


def render(phrase: dict, ending: str) -> dict:
    thai, roman = POLITE.get((ending, phrase["ending"]), ("", ""))
    return phrase | {"thai": phrase["thai"] + thai, "roman": f"{phrase['roman']} {roman}".strip()}


def phrase_of_the_day(phrases: list[dict], day: date) -> dict:
    return phrases[day.toordinal() % len(phrases)]
