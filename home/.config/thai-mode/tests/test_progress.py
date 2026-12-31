import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.progress import STEPS, Progress, study_date

NOON = datetime(2027, 1, 1, 12, 0)


class ProgressTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "data/progress.json"
        self.progress = Progress(self.path)

    def test_after_midnight_counts_as_the_same_day(self):
        self.assertEqual(study_date(datetime(2027, 1, 2, 1, 30)), date(2027, 1, 1))
        self.assertEqual(study_date(datetime(2027, 1, 2, 4, 0)), date(2027, 1, 2))

    def test_new_record_is_empty(self):
        today = self.progress.today(NOON)
        self.assertEqual(today["steps"], {step: False for step in STEPS})
        self.assertEqual((today["study_days"], today["ending"], today["letters_position"]), (0, None, 0))

    def test_steps_survive_a_restart(self):
        self.progress.set_step("speak", True, NOON)
        self.assertTrue(Progress(self.path).today(NOON)["steps"]["speak"])

    def test_step_can_be_unticked(self):
        self.progress.set_step("speak", True, NOON)
        self.progress.set_step("speak", False, NOON)
        self.assertEqual(self.progress.today(NOON)["study_days"], 0)

    def test_review_and_listen_make_a_short_day(self):
        self.progress.set_step("review", True, NOON)
        self.assertFalse(self.progress.today(NOON)["short_day_done"])
        self.progress.set_step("listen", True, NOON)
        today = self.progress.today(NOON)
        self.assertTrue(today["short_day_done"])
        self.assertEqual(today["study_days"], 1)

    def test_missed_days_do_not_reduce_study_days(self):
        self.progress.set_step("speak", True, NOON)
        self.progress.set_step("speak", True, datetime(2027, 1, 8, 12, 0))
        self.assertEqual(self.progress.today(datetime(2027, 1, 20, 12, 0))["study_days"], 2)

    def test_unknown_step_is_refused(self):
        with self.assertRaises(ValueError):
            self.progress.set_step("sleep", True, NOON)

    def test_video_place_is_remembered(self):
        self.progress.set_video("beginner1", 3, 95)
        self.assertEqual(Progress(self.path).today(NOON)["video"],
                         {"playlist": "beginner1", "index": 3, "seconds": 95})

    def test_ending_accepts_only_the_two_choices(self):
        self.progress.set_ending("kha")
        self.assertEqual(self.progress.today(NOON)["ending"], "kha")
        with self.assertRaises(ValueError):
            self.progress.set_ending("other")

    def test_letters_move_on_once_a_day(self):
        self.progress.set_step("read", True, NOON)
        self.progress.set_step("read", True, NOON)
        self.assertEqual(self.progress.today(NOON)["letters_position"], 0)
        self.assertEqual(self.progress.today(datetime(2027, 1, 2, 12, 0))["letters_position"], 3)

    def test_unticking_read_keeps_the_same_letters(self):
        self.progress.set_step("read", True, NOON)
        self.progress.set_step("read", False, NOON)
        self.assertEqual(self.progress.today(datetime(2027, 1, 2, 12, 0))["letters_position"], 0)

    def test_damaged_file_is_kept_and_a_new_one_started(self):
        self.path.parent.mkdir(parents=True)
        for text in ('{"days": {"2027', "[]", '{"days": 5}'):
            self.path.write_text(text)
            self.assertEqual(Progress(self.path).today(NOON)["study_days"], 0)
        self.assertTrue(list(self.path.parent.glob("progress.json.damaged-*")))


if __name__ == "__main__":
    unittest.main()
