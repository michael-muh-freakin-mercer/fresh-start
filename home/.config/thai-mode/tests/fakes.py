"""A pretend desktop: answers the same commands the real one does."""
import json
import re
import subprocess


class FakeDesk:
    def __init__(self):
        self.settings = {
            "theme": "everforest",
            "background": "/themes/everforest/1-tree-tops.webp",
            "bar_hidden": False,
            "dnd": True,
            "stay_awake": True,
            "dock": "hidden",
        }
        self.monitors = {"eDP-1": "1"}  # screen -> workspace it shows
        self.focused = "eDP-1"
        self.windows = [{"address": "0xc0de", "class": "google-chrome"}]
        self.calls = []
        self._failing = set()
        self.pings_until_ready = 0
        self.before_command = lambda text: None

    def fail_on(self, name):
        self._failing.add(name)

    def _write(self, name, value, cmd):
        if name in self._failing:
            raise subprocess.CalledProcessError(1, cmd)
        self.settings[name] = value
        return ""

    def run(self, cmd):
        self.calls.append(cmd)
        text = " ".join(cmd)
        self.before_command(text)
        s = self.settings
        if text == "omarchy-shell shell ping":
            self.pings_until_ready -= 1
            if self.pings_until_ready >= 0:
                raise subprocess.CalledProcessError(1, cmd)
            return "ok\n"
        if cmd[0] == "omarchy-shell" and self.pings_until_ready > 0:
            raise subprocess.CalledProcessError(1, cmd)  # The shell isn't up yet.
        if cmd[0] == "cat" and text.endswith("theme.name"):
            return s["theme"] + "\n"
        if cmd[0] == "readlink":
            return s["background"] + "\n"
        if text == "omarchy toggle enabled bar-off":
            if s["bar_hidden"]:
                return ""
            raise subprocess.CalledProcessError(1, cmd)
        if text == "omarchy-shell notifications isDnd":
            return "on\n" if s["dnd"] else "off\n"
        if text == "omarchy toggle idle status":
            return json.dumps({"enabled": s["stay_awake"]})
        if text == "omarchy dock visibility":
            return s["dock"] + "\n"
        if text == "hyprctl monitors -j":
            return json.dumps([
                {"name": m, "focused": m == self.focused, "activeWorkspace": {"name": w}}
                for m, w in self.monitors.items()
            ])
        if text == "hyprctl clients -j":
            return json.dumps(self.windows)
        if text.startswith("hyprctl dispatch "):
            return self._dispatch(cmd[2])
        if text.startswith("omarchy theme set "):
            self._write("theme", cmd[3], cmd)
            s["background"] = f"/themes/{cmd[3]}/default.webp"  # as the real one does
            return ""
        if text.startswith("omarchy theme bg set "):
            return self._write("background", cmd[4], cmd)
        if text.startswith("omarchy toggle bar "):
            return self._write("bar_hidden", cmd[3] == "on", cmd)
        if text.startswith("omarchy-shell notifications setDnd "):
            return self._write("dnd", cmd[3] == "on", cmd)
        if text.startswith("omarchy toggle idle "):
            return self._write("stay_awake", cmd[3] == "stay-awake", cmd)
        if text.startswith("omarchy dock visibility "):
            return self._write("dock", cmd[3], cmd)
        return ""

    def _dispatch(self, lua):
        if m := re.search(r'focus\(\{ monitor = "([^"]+)"', lua):
            self.focused = m[1]
        elif m := re.search(r'focus\(\{ workspace = "(?:name:)?([^"]+)"', lua):
            home = [mon for mon, ws in self.monitors.items() if ws == m[1]]
            self.focused = home[0] if home else self.focused
            self.monitors[self.focused] = m[1]
        elif m := re.search(r'window.move\(\{ workspace = "name:([^"]+)", .*address:([^"]+)"', lua):
            for w in self.windows:
                if w["address"] == m[2]:
                    w["workspace"] = {"name": m[1]}
        elif m := re.search(r'window = "address:([^"]+)"', lua):
            self.windows = [w for w in self.windows if w["address"] != m[1]]
        elif "exec_cmd" in lua:
            for part, cls in (("47800", "chrome-127.0.0.1__-Default"),
                              ("learn.pimsleur", "chrome-learn.pimsleur.com__-Default"),
                              ("anki", "anki")):
                if part in lua:
                    self.windows.append({"address": f"0x{len(self.calls):x}", "class": cls})
                    break
        return "ok"

    def classes(self):
        return [w["class"] for w in self.windows]
