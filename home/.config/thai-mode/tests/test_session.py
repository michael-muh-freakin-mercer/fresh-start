import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import FakeDesk
from lib import session, windows
from lib.session import enter, is_active, leave, recover, toggle


class SessionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = {
            "XDG_RUNTIME_DIR": str(root / "run"),
            "XDG_STATE_HOME": str(root / "state"),
            "HYPRLAND_INSTANCE_SIGNATURE": "this-login",
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.active_marker = root / "run/thai-mode/active"
        self.saved = root / "state/thai-mode/session.json"
        self.desk = FakeDesk()
        pause = mock.patch.object(session, "PAUSE", 0)
        pause.start()
        self.addCleanup(pause.stop)

    def test_enter_applies_the_thai_settings(self):
        enter(self.desk.run)
        s = self.desk.settings
        self.assertEqual(s["theme"], "flexoki-light")
        self.assertEqual((s["bar_hidden"], s["dnd"], s["stay_awake"], s["dock"]), (True, True, True, "off"))
        self.assertTrue(is_active())

    def test_round_trip_restores_every_setting(self):
        before = dict(self.desk.settings)
        enter(self.desk.run)
        self.assertEqual(leave(self.desk.run), [])
        self.assertEqual(self.desk.settings, before)
        self.assertFalse(self.saved.exists())

    def test_settings_that_were_off_go_back_to_off(self):
        self.desk.settings.update(dnd=False, stay_awake=False)
        before = dict(self.desk.settings)
        enter(self.desk.run)
        leave(self.desk.run)
        self.assertEqual(self.desk.settings, before)

    def test_double_toggle_ends_in_normal_mode(self):
        before = dict(self.desk.settings)
        toggle(self.desk.run)
        toggle(self.desk.run)
        self.assertFalse(is_active())
        self.assertEqual(self.desk.settings, before)

    def test_entering_twice_keeps_the_original_settings(self):
        before = dict(self.desk.settings)
        enter(self.desk.run)
        enter(self.desk.run)
        leave(self.desk.run)
        self.assertEqual(self.desk.settings, before)

    def test_enter_after_crash_keeps_original_snapshot(self):
        enter(self.desk.run)
        self.active_marker.unlink()
        enter(self.desk.run)
        leave(self.desk.run)
        self.assertEqual(self.desk.settings["theme"], "everforest")
        self.assertEqual(self.desk.settings["dock"], "hidden")

    def test_one_failed_setting_does_not_stop_the_rest(self):
        enter(self.desk.run)
        self.desk.fail_on("dock")
        self.assertEqual(leave(self.desk.run), ["dock"])
        self.assertEqual(self.desk.settings["theme"], "everforest")
        self.assertFalse(self.desk.settings["bar_hidden"])

    def test_failed_setting_is_retried_by_recover(self):
        enter(self.desk.run)
        self.desk.fail_on("dock")
        leave(self.desk.run)
        self.desk._failing.clear()
        recover(self.desk.run)
        self.assertEqual(self.desk.settings["dock"], "hidden")
        self.assertFalse(self.saved.exists())

    def test_marker_from_another_login_is_not_active(self):
        self.active_marker.parent.mkdir(parents=True)
        self.active_marker.write_text("old-signature")
        self.assertFalse(is_active())

    def test_recover_after_restart_restores_everything(self):
        before = dict(self.desk.settings)
        enter(self.desk.run)
        with mock.patch.dict(os.environ, HYPRLAND_INSTANCE_SIGNATURE="next-login"):
            recover(self.desk.run)
            self.assertFalse(is_active())
        self.assertEqual(self.desk.settings, before)

    def test_recover_during_a_live_session_changes_nothing(self):
        enter(self.desk.run)
        recover(self.desk.run)
        self.assertTrue(is_active())
        self.assertEqual(self.desk.settings["theme"], "flexoki-light")

    def test_leave_unlocks_before_the_slow_theme_change(self):
        enter(self.desk.run)
        self.desk.calls.clear()
        leave(self.desk.run)
        calls = [" ".join(c) for c in self.desk.calls]
        self.assertLess(calls.index("hyprctl reload"), calls.index("omarchy theme set everforest"))

    def test_enter_opens_the_home_screen(self):
        enter(self.desk.run)
        self.assertIn("chrome-127.0.0.1__-Default", self.desk.classes())
        self.assertEqual(self.desk.monitors, {"eDP-1": "thai-home"})

    def test_leave_unlocks_closes_study_windows_and_goes_back(self):
        enter(self.desk.run)
        leave(self.desk.run)
        self.assertIn(["hyprctl", "dispatch", 'hl.dsp.submap("reset")'], self.desk.calls)
        self.assertEqual(self.desk.classes(), ["google-chrome"])
        self.assertEqual(self.desk.monitors, {"eDP-1": "1"})

    def test_two_screens_both_return_to_their_workspaces(self):
        self.desk.monitors = {"eDP-1": "1", "DP-1": "4"}
        enter(self.desk.run)
        self.assertEqual(self.desk.monitors, {"eDP-1": "thai-home", "DP-1": "thai-blank-DP-1"})
        leave(self.desk.run)
        self.assertEqual(self.desk.monitors, {"eDP-1": "1", "DP-1": "4"})
        self.assertEqual(self.desk.focused, "eDP-1")

    def test_server_runs_only_during_a_session(self):
        enter(self.desk.run)
        calls = [" ".join(c) for c in self.desk.calls]
        start = next(i for i, c in enumerate(calls) if "--unit=thai-mode-home" in c)
        self.assertTrue(calls[start].endswith("thai-mode serve"))
        self.assertLess(start, next(i for i, c in enumerate(calls) if "47800" in c))
        leave(self.desk.run)
        self.assertIn(["systemctl", "--user", "stop", "thai-mode-home.service"], self.desk.calls)

    def test_timed_session_schedules_its_own_end(self):
        enter(self.desk.run, seconds=120)
        timers = [c for c in self.desk.calls if c[0] == "systemd-run" and "--on-active=120" in c]
        self.assertEqual(len(timers), 1)
        self.assertEqual(timers[0][-2:], ["leave", "--force"])
        # Otherwise the theme's background jobs are killed when the timer ends.
        self.assertIn("--property=KillMode=process", timers[0])

    def test_forced_leave_during_a_slow_start_keeps_your_settings(self):
        before = dict(self.desk.settings)
        done = []

        def force_leave_mid_theme(text):
            if text == "omarchy theme set flexoki-light" and not done:
                done.append(True)
                leave(self.desk.run, patience=0)

        self.desk.before_command = force_leave_mid_theme
        enter(self.desk.run)
        self.assertTrue(done)
        self.assertFalse(is_active())
        self.assertEqual(self.desk.settings, before)
        self.assertEqual(self.desk.classes(), ["google-chrome"])

    def test_recover_waits_for_the_desktop_shell(self):
        self.desk.settings["dnd"] = False
        enter(self.desk.run)
        self.desk.pings_until_ready = 5
        with mock.patch.dict(os.environ, HYPRLAND_INSTANCE_SIGNATURE="next-login"):
            recover(self.desk.run)
        self.assertFalse(self.desk.settings["dnd"])
        self.assertFalse(self.saved.exists())

    def test_old_leftovers_do_not_undo_a_theme_you_chose_since(self):
        enter(self.desk.run)
        self.desk.fail_on("theme")
        leave(self.desk.run)
        self.desk._failing.clear()
        self.desk.run(["omarchy", "theme", "set", "nord"])
        recover(self.desk.run)
        self.assertEqual(self.desk.settings["theme"], "nord")
        enter(self.desk.run)
        leave(self.desk.run)
        self.assertEqual(self.desk.settings["theme"], "nord")

    def test_study_window_that_opens_late_is_closed_too(self):
        enter(self.desk.run)
        windows.show(self.desk.run, "anki")
        self.desk.windows = [w for w in self.desk.windows if w["class"] != "anki"]  # Still loading.

        def anki_appears(text):
            if text == "omarchy theme set everforest":
                self.desk.windows.append({"address": "0x1a7e", "class": "anki"})

        self.desk.before_command = anki_appears
        leave(self.desk.run)
        self.assertEqual(self.desk.classes(), ["google-chrome"])

    def test_leave_in_normal_mode_changes_nothing(self):
        before = dict(self.desk.settings)
        self.assertEqual(leave(self.desk.run), [])
        self.assertEqual(self.desk.settings, before)


if __name__ == "__main__":
    unittest.main()
