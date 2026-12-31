import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from anki.collection import Collection
from lib.cards import DECK, prepare_profile, sync_cards

PHRASES = json.loads((ROOT / "content/phrases.json").read_text())


class CardsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "anki"
        self.path = self.base / "Thai/collection.anki2"

    def open(self):
        col = Collection(str(self.path))
        self.addCleanup(col.close)
        return col

    def test_60_phrases_make_120_cards_both_ways(self):
        self.assertEqual(sync_cards(self.path, PHRASES, "khrap"), 60)
        col = self.open()
        self.assertEqual((col.note_count(), col.card_count()), (60, 120))
        self.assertEqual({c for c in col.db.list("select ord from cards")}, {0, 1})

    def test_running_again_adds_nothing(self):
        sync_cards(self.path, PHRASES, "khrap")
        self.assertEqual(sync_cards(self.path, PHRASES, "khrap"), 0)
        self.assertEqual(self.open().note_count(), 60)

    def test_cards_use_your_ending(self):
        sync_cards(self.path, PHRASES[:1], "kha")
        col = self.open()
        self.assertEqual(col.get_note(col.find_notes("")[0])["Thai"], "สวัสดีค่ะ")

    def test_corrected_phrase_updates_but_keeps_review_history(self):
        sync_cards(self.path, PHRASES[:1], "khrap")
        col = Collection(str(self.path))
        card = col.get_card(col.find_cards("")[0])
        card.reps, card.ivl = 7, 30
        col.update_card(card)
        col.close()
        self.assertEqual(sync_cards(self.path, [PHRASES[0] | {"english": "Hi"}], "khrap"), 0)
        col = self.open()
        again = col.get_card(card.id)
        self.assertEqual((again.reps, again.ivl, again.note()["English"]), (7, 30, "Hi"))

    def test_your_own_edits_in_anki_are_kept(self):
        sync_cards(self.path, PHRASES[:1], "khrap")
        col = Collection(str(self.path))
        note = col.get_note(col.find_notes("")[0])
        note["Thai"] = "หวัดดี"
        col.update_note(note)
        col.close()
        sync_cards(self.path, PHRASES[:1], "khrap")
        col = self.open()
        self.assertEqual(col.get_note(note.id)["Thai"], "หวัดดี")

    def test_ten_new_cards_a_day_unless_you_change_it(self):
        sync_cards(self.path, PHRASES, "khrap")
        col = Collection(str(self.path))
        config = col.decks.config_dict_for_deck_id(col.decks.id(DECK))
        self.assertEqual(config["new"]["perDay"], 10)
        config["new"]["perDay"] = 4
        col.decks.update_config(config)
        col.close()
        sync_cards(self.path, PHRASES, "khrap")
        col = self.open()
        self.assertEqual(col.decks.config_dict_for_deck_id(col.decks.id(DECK))["new"]["perDay"], 4)

    def test_profile_is_ready_without_setup_questions(self):
        prepare_profile(self.base)
        prepare_profile(self.base)  # A second start must not fail or start over.
        from aqt.profiles import ProfileManager
        manager = ProfileManager(self.base)
        manager.setupMeta()
        self.addCleanup(manager.db.close)
        self.assertEqual(manager.profiles(), ["Thai"])
        self.assertFalse(manager.meta["firstRun"])


if __name__ == "__main__":
    unittest.main()
