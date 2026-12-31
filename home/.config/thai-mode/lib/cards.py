"""Puts the phrases into Anki. Run only while Anki is closed."""
import contextlib
import io
import json
from pathlib import Path

from anki.collection import Collection

from lib.content import render

PROFILE = "Thai"
DECK = "Thai phrases"
NOTE_TYPE = "Thai phrase"
FIELDS = ("Id", "Thai", "Roman", "English", "Source")
NEW_CARDS_A_DAY = 10
CSS = """.card { font: 24px "Noto Sans", sans-serif; text-align: center; color: #100F0F; background: #FFFCF0; }
.thai { font: 56px/1.6 "Noto Sans Thai Looped", sans-serif; }
.roman { color: #205EA6; }"""
THAI_SIDE = '<div class="thai" lang="th">{{Thai}}</div>'
CARDS = (
    ("Thai to English", THAI_SIDE,
     "{{FrontSide}}<hr id=answer><div class=roman>{{Roman}}</div><div>{{English}}</div>"),
    ("English to Thai", "<div>{{English}}</div>",
     "{{FrontSide}}<hr id=answer>" + THAI_SIDE + "<div class=roman>{{Roman}}</div>"),
)


def _note_type(col: Collection) -> dict:
    existing = col.models.by_name(NOTE_TYPE)
    if existing:
        return existing
    kind = col.models.new(NOTE_TYPE)
    for field in FIELDS:
        col.models.add_field(kind, col.models.new_field(field))
    for name, front, back in CARDS:
        template = col.models.new_template(name)
        template["qfmt"], template["afmt"] = front, back
        col.models.add_template(kind, template)
    kind["css"] = CSS
    col.models.add_dict(kind)
    return col.models.by_name(NOTE_TYPE)


def _deck(col: Collection) -> int:
    existing = col.decks.id_for_name(DECK)
    if existing:
        return existing  # Leaves alone any limits you've changed.
    deck = col.decks.id(DECK)
    config = col.decks.add_config(DECK)
    config["new"]["perDay"] = NEW_CARDS_A_DAY
    config["new"]["bury"] = True  # The two sides of a phrase come on different days.
    col.decks.update_config(config)
    col.decks.set_config_id_for_deck_dict(col.decks.get(deck), config["id"])
    col.decks.select(deck)
    return deck


def sync_cards(collection_path: Path, phrases: list[dict], ending: str) -> int:
    """Add new phrases and pass on corrections. Returns how many were added."""
    collection_path.parent.mkdir(parents=True, exist_ok=True)
    col = Collection(str(collection_path))
    try:
        kind, deck, added = _note_type(col), _deck(col), 0
        known = {note["Id"]: note for note in map(col.get_note, col.find_notes(f'note:"{NOTE_TYPE}"'))}
        for phrase in phrases:
            shown = render(phrase, ending)
            source = json.dumps([shown["thai"], shown["roman"], shown["english"]], ensure_ascii=False)
            note = known.get(phrase["id"])
            if note and note["Source"] == source:
                continue  # Unchanged here, so any edit you made in Anki stays.
            is_new = note is None
            if is_new:
                note = col.new_note(kind)
                note["Id"] = phrase["id"]
            note["Thai"], note["Roman"], note["English"] = shown["thai"], shown["roman"], shown["english"]
            note["Source"] = source
            if is_new:
                col.add_note(note, deck)
                added += 1
            else:
                col.update_note(note)
        return added
    finally:
        col.close()


def prepare_profile(base: Path) -> None:
    """Make the Thai profile, so Anki opens without its setup questions."""
    if (base / "prefs21.db").exists():
        return
    base.mkdir(parents=True, exist_ok=True)
    with contextlib.redirect_stderr(io.StringIO()):  # Anki's note about an optional module.
        from aqt.profiles import ProfileManager
        from aqt.theme import Theme
    manager = ProfileManager(base)
    manager.setupMeta()
    try:
        manager.create(PROFILE)
        manager.meta["firstRun"] = False
        manager.meta["updates"] = False  # Updates come with the rest of the system.
        manager.set_theme(Theme.LIGHT)
        manager.setLang("en_US")
    finally:
        manager.db.close()


def prepare(base: Path, phrases_file: Path, ending: str | None) -> None:
    prepare_profile(base)
    if ending:
        sync_cards(base / PROFILE / "collection.anki2", json.loads(phrases_file.read_text()), ending)
