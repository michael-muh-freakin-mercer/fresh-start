import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.progress import Progress
from lib.server import OnlineCheck, battery_percent, make_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "web").mkdir()
        (self.root / "web/index.html").write_text("<h1>home</h1>")
        (self.root / "content").mkdir()
        (self.root / "content/playlists.json").write_text("[]")
        (self.root / "content/phrases.json").write_text(json.dumps([
            {"id": "hello", "thai": "สวัสดี", "roman": "sà-wàt-dii", "english": "Hello", "ending": "statement"}]))
        (self.root / "secret.txt").write_text("private")
        self.commands = []
        self.server = make_server(0, self.root, Progress(self.root / "p.json"),
                                  self.commands.append, online=lambda: False)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        if data is not None:
            headers.setdefault("Content-Type", "application/json")
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def test_serves_the_page_and_content(self):
        self.assertEqual(self.ask("/"), (200, "<h1>home</h1>"))
        self.assertEqual(self.ask("/content/playlists.json"), (200, "[]"))

    def test_files_outside_web_and_content_are_not_served(self):
        for path in ("/../secret.txt", "/content/../secret.txt", "/%2e%2e/secret.txt", "/secret.txt"):
            self.assertEqual(self.ask(path)[0], 404, path)

    def test_ticking_a_step_shows_up_today(self):
        self.assertEqual(self.ask("/api/step", {"step": "review", "done": True})[0], 200)
        today = json.loads(self.ask("/api/today")[1])
        self.assertTrue(today["steps"]["review"])
        self.assertIs(today["online"], False)
        self.assertIn("battery", today)

    def test_todays_phrase_uses_your_ending(self):
        self.assertIsNone(json.loads(self.ask("/api/today")[1])["phrase"])
        self.ask("/api/settings", {"ending": "kha"})
        self.assertEqual(json.loads(self.ask("/api/today")[1])["phrase"]["thai"], "สวัสดีค่ะ")

    def test_phrases_stay_marked_unchecked_until_you_say_so(self):
        self.assertIs(json.loads(self.ask("/api/today")[1])["phrases_checked"], False)
        self.ask("/api/settings", {"phrases_checked": True})
        self.assertIs(json.loads(self.ask("/api/today")[1])["phrases_checked"], True)

    def test_bad_requests_are_refused_without_crashing(self):
        for path, body in (("/api/step", {"step": "nope", "done": True}), ("/api/step", {}),
                           ("/api/video", {"playlist": "b", "index": -1, "seconds": 0}),
                           ("/api/settings", {"ending": "x"}), ("/api/show", {"window": "chrome"}),
                           ("/api/step", [])):
            self.assertEqual(self.ask(path, body)[0], 400, (path, body))
        self.assertEqual(self.ask("/api/today")[0], 200)

    def test_post_from_another_site_is_refused(self):
        self.assertEqual(self.ask("/api/leave", {}, Origin="https://example.com")[0], 403)
        self.assertEqual(self.commands, [])

    def test_form_post_without_json_is_refused(self):
        self.assertEqual(self.ask("/api/leave", {}, **{"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.commands, [])

    def test_wrong_host_header_is_refused(self):
        self.assertEqual(self.ask("/api/today", Host="evil.test")[0], 403)

    def test_leave_and_show_run_thai_mode(self):
        self.ask("/api/show", {"window": "anki"})
        self.ask("/api/leave", {})
        self.assertEqual(self.commands, [["show", "anki"], ["leave"]])

    def test_two_batteries_are_combined(self):
        for name, now, full in (("BAT0", 10, 20), ("BAT1", 30, 40)):
            folder = self.root / "power" / name
            folder.mkdir(parents=True)
            (folder / "energy_now").write_text(f"{now}000000\n")
            (folder / "energy_full").write_text(f"{full}000000\n")
        self.assertEqual(battery_percent(self.root / "power"), 67)

    def test_slow_internet_check_does_not_hold_up_the_page(self):
        release = threading.Event()
        self.addCleanup(release.set)
        check = OnlineCheck(connect=lambda: release.wait(5), patience=0.05)
        start = time.monotonic()
        self.assertFalse(check())
        self.assertLess(time.monotonic() - start, 1)

    def test_internet_check_reports_both_answers(self):
        def fail():
            raise OSError
        self.assertTrue(OnlineCheck(connect=lambda: None, patience=1)())
        self.assertFalse(OnlineCheck(connect=fail, patience=1)())

    def test_no_battery_is_none(self):
        self.assertIsNone(battery_percent(self.root / "nothing"))


if __name__ == "__main__":
    unittest.main()
