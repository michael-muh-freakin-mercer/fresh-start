import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lib.content import phrase_of_the_day, render


def load(name):
    return json.loads((ROOT / "content" / name).read_text())


class ContentTest(unittest.TestCase):
    def test_all_44_consonants_appear_once(self):
        consonants = [x["char"] for x in load("letters.json") if x["class"] in ("mid", "high", "low")]
        self.assertEqual(sorted(consonants), [chr(c) for c in range(0x0E01, 0x0E2F) if c not in (0x0E24, 0x0E26)])

    def test_consonant_classes_have_the_right_sizes(self):
        classes = [x["class"] for x in load("letters.json")]
        self.assertEqual([classes.count(c) for c in ("mid", "high", "low")], [9, 11, 24])

    def test_letters_have_every_field(self):
        for x in load("letters.json"):
            self.assertTrue(all(x[k] for k in ("char", "name_th", "name_en", "sound", "class")), x)

    def test_sounds_say_how_a_letter_ends_a_word(self):
        finals = {"k": "กขคฆ", "t": "จชซฎฏฐฑฒดตถทธศษส", "p": "บปพฟภ", "n": "ญณนรลฬ"}
        sounds = {x["char"]: x["sound"] for x in load("letters.json")}
        for final, letters in finals.items():
            for letter in letters:
                if sounds[letter] != final:  # น is n everywhere.
                    self.assertIn(f"{final} at the end", sounds[letter], letter)

    def test_there_are_60_complete_phrases_with_unique_ids(self):
        phrases = load("phrases.json")
        self.assertEqual(len(phrases), 60)
        for key in ("id", "thai"):
            self.assertEqual(len({p[key] for p in phrases}), 60, key)
        for p in phrases:
            self.assertTrue(all(p[k] for k in ("id", "thai", "roman", "english")), p)
            self.assertIn(p["ending"], ("statement", "question", "none"))

    def test_polite_ending_follows_you_and_the_sentence(self):
        for kind, ending, thai, roman in (
            ("statement", "khrap", "ครับ", "khráp"), ("question", "khrap", "ครับ", "khráp"),
            ("statement", "kha", "ค่ะ", "khâ"), ("question", "kha", "คะ", "khá"),
        ):
            shown = render({"thai": "ก", "roman": "g", "english": "x", "id": "1", "ending": kind}, ending)
            self.assertEqual((shown["thai"], shown["roman"]), ("ก" + thai, "g " + roman))

    def test_phrases_between_you_two_get_no_ending(self):
        phrase = {"thai": "รักนะ", "roman": "rák ná", "english": "I love you", "id": "1", "ending": "none"}
        self.assertEqual(render(phrase, "kha"), phrase)

    def test_phrase_changes_daily_and_goes_round(self):
        phrases = load("phrases.json")
        days = [phrase_of_the_day(phrases, date.fromordinal(740000 + n))["id"] for n in range(61)]
        self.assertEqual(len(set(days[:60])), 60)
        self.assertEqual(days[0], days[60])

    def test_every_typing_word_can_be_typed_on_the_chart(self):
        keys = "".join(k["base"] + k["shift"] for row in load("keyboard.json") for k in row)
        words = load("typing.json")
        self.assertGreaterEqual(len(words), 30)
        for word in words:
            self.assertEqual([c for c in word["thai"] if c not in keys], [], word)

    def test_playlists_are_in_order_with_ids(self):
        lists = load("playlists.json")
        self.assertEqual([p["id"] for p in lists][:3], ["beginner0", "beginner1", "beginner2"])
        self.assertTrue(all(p["youtube"].startswith("PL") for p in lists))


if __name__ == "__main__":
    unittest.main()
