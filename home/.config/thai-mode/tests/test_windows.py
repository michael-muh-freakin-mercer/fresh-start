import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import FakeDesk
from lib.windows import close_all, show


class WindowsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.desk = FakeDesk()

    def launches(self):
        return [c for c in self.desk.calls if "exec_cmd" in " ".join(c)]

    def test_show_focuses_existing_window_instead_of_opening_another(self):
        show(self.desk.run, "anki")
        show(self.desk.run, "home")
        show(self.desk.run, "anki")
        self.assertEqual(self.desk.classes().count("anki"), 1)
        self.assertEqual(self.desk.monitors["eDP-1"], "thai-anki")

    def test_second_press_while_still_opening_does_not_launch_twice(self):
        show(self.desk.run, "study")
        self.desk.windows.pop()  # launched, but its window isn't up yet
        show(self.desk.run, "study")
        self.assertEqual(len(self.launches()), 1)

    def test_show_rejects_unknown_name(self):
        with self.assertRaises(ValueError):
            show(self.desk.run, "chrome")
        self.assertEqual(self.launches(), [])

    def test_close_all_leaves_other_windows_alone(self):
        for name in ("home", "study", "anki"):
            show(self.desk.run, name)
        close_all(self.desk.run)
        self.assertEqual(self.desk.classes(), ["google-chrome"])

    def test_window_can_be_opened_again_right_after_closing(self):
        show(self.desk.run, "home")
        close_all(self.desk.run)
        show(self.desk.run, "home")
        self.assertEqual(len(self.launches()), 2)

    def test_study_window_left_open_elsewhere_is_brought_back(self):
        self.desk.windows.append({"address": "0xbeef", "class": "chrome-learn.pimsleur.com__-Default",
                                  "workspace": {"name": "9"}})
        show(self.desk.run, "study")
        self.assertEqual(self.launches(), [])
        self.assertEqual(self.desk.windows[-1]["workspace"]["name"], "thai-study")

    def test_each_extra_monitor_gets_a_blank_workspace(self):
        self.desk.monitors = {"eDP-1": "1", "DP-1": "4"}
        show(self.desk.run, "home")
        self.assertEqual(self.desk.monitors, {"eDP-1": "thai-home", "DP-1": "thai-blank-DP-1"})
        self.assertEqual(self.desk.focused, "eDP-1")



if __name__ == "__main__":
    unittest.main()
