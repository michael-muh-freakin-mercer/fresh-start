"""Open, focus and close the study windows. Each has a workspace to itself."""
import json
import os
import shlex
import subprocess
import time
from pathlib import Path

HOME_URL = "http://127.0.0.1:47800/"
DATA = Path.home() / ".local/share/thai-mode"
OPENING_SECONDS = 8  # How long a launch may take before a key press retries it.


def _browser(url: str) -> list[str]:
    return [
        "chromium", f"--user-data-dir={DATA / 'chromium'}", "--no-first-run",
        "--disable-extensions", f"--app={url}",
    ]


# name: (window class prefix, command). hypr/thai-mode.lua lists the same classes.
WINDOWS = {
    "home": ("chrome-127.0.0.1__", _browser(HOME_URL)),
    "study": ("chrome-learn.pimsleur.com__", _browser("https://learn.pimsleur.com/")),
    "anki": ("anki", [str(Path.home() / ".local/bin/thai-mode"), "anki"]),
}


def workspace_id(name: str) -> str:
    return name if name.lstrip("-").isdigit() else f"name:{name}"


def dispatch(run, lua: str) -> None:
    run(["hyprctl", "dispatch", lua])


def focus_workspace(run, name: str) -> None:
    dispatch(run, f"hl.dsp.focus({{ workspace = {json.dumps(workspace_id(name))} }})")


def focus_monitor(run, name: str) -> None:
    dispatch(run, f"hl.dsp.focus({{ monitor = {json.dumps(name)} }})")


def _clients(run, name: str) -> list[dict]:
    prefix = WINDOWS[name][0]
    return [c for c in json.loads(run(["hyprctl", "clients", "-j"])) if c["class"].startswith(prefix)]


def _opening_file(name: str) -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(base) / "thai-mode" / f"opening-{name}"


def _is_opening(name: str) -> bool:
    try:
        return time.time() - _opening_file(name).stat().st_mtime < OPENING_SECONDS
    except OSError:
        return False


def _blank_other_monitors(run) -> None:
    """Other screens show an empty workspace, not your projects."""
    monitors = json.loads(run(["hyprctl", "monitors", "-j"]))
    focused = next((m["name"] for m in monitors if m["focused"]), None)
    moved = False
    for monitor in monitors:
        blank = f"thai-blank-{monitor['name']}"
        if monitor["name"] == focused or monitor["activeWorkspace"]["name"] == blank:
            continue
        focus_monitor(run, monitor["name"])
        focus_workspace(run, blank)
        moved = True
    if moved and focused:
        focus_monitor(run, focused)


def show(run, name: str) -> None:
    if name not in WINDOWS:
        raise ValueError(f"No study window called {name!r}")
    _blank_other_monitors(run)
    focus_workspace(run, f"thai-{name}")
    already_open = _clients(run, name)
    for client in already_open:
        if client.get("workspace", {}).get("name") != f"thai-{name}":
            dispatch(run, f'hl.dsp.window.move({{ workspace = "name:thai-{name}", follow = false, '
                          f'window = "address:{client["address"]}" }})')
    if already_open or _is_opening(name):
        return
    marker = _opening_file(name)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    command = shlex.join(["uwsm-app", "--", *WINDOWS[name][1]])
    dispatch(run, f"hl.dsp.exec_cmd({json.dumps(command)})")


def opening() -> list[str]:
    """Windows asked for moments ago, which may not have appeared yet."""
    return [name for name in WINDOWS if _is_opening(name)]


def close_all(run, names=tuple(WINDOWS)) -> None:
    for name in names:
        _opening_file(name).unlink(missing_ok=True)
        for client in _clients(run, name):
            try:
                dispatch(run, f"hl.dsp.window.close({{ window = \"address:{client['address']}\" }})")
            except (subprocess.SubprocessError, OSError):
                pass  # It closed by itself in the meantime.
