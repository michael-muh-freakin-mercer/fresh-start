import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

LOCK = Path.home() / ".config/hypr/thai-mode.lua"


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class LockTest(unittest.TestCase):
    def test_second_screen_stays_blank_after_a_config_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "thai-mode").mkdir()
            (Path(tmp) / "thai-mode/active").write_text("sig")
            done = subprocess.run(
                ["lua", Path(__file__).with_name("lock_reload.lua"), LOCK], capture_output=True, text=True,
                env=os.environ | {"XDG_RUNTIME_DIR": tmp, "HYPRLAND_INSTANCE_SIGNATURE": "sig"},
            )
        self.assertEqual(done.stderr, "")
        self.assertEqual(done.stdout.split(), ["thai-home", "thai-blank-DP-1", "eDP-1"])


if __name__ == "__main__":
    unittest.main()
