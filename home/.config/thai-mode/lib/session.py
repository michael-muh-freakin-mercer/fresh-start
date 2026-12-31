"""Save the normal desktop, switch to Thai mode, and put everything back."""
import contextlib
import fcntl
import json
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from lib import windows

Run = Callable[[list[str]], str]

THAI = {
    "theme": "flexoki-light",
    "bar_hidden": True,
    "dnd": True,
    "stay_awake": True,
    "dock": "off",
}
# Quick changes first. The background belongs to the theme, so it follows it.
RESTORE_ORDER = ("bar_hidden", "dock", "dnd", "stay_awake", "theme", "background")
COMMAND = str(Path.home() / ".local/bin/thai-mode")
TIMER = "thai-mode-timer"
SERVER = "thai-mode-home"
PAUSE = 0.5  # Seconds between tries while the desktop starts up.


def _state_home() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")


def _runtime() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(base) / "thai-mode"


def _marker() -> Path:
    return _runtime() / "active"


def _saved() -> Path:
    return _state_home() / "thai-mode/session.json"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text)
    part.replace(path)


def _load_saved() -> dict:
    try:
        data = json.loads(_saved().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


@contextlib.contextmanager
def _lock(patience: float = 60):
    """One switch at a time. A second key press waits for the first to finish."""
    _runtime().mkdir(parents=True, exist_ok=True)
    with open(_runtime() / "lock", "w") as handle:
        deadline = time.monotonic() + patience
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    break  # A stuck switch must never keep you locked in.
                time.sleep(0.05)
        yield


def _succeeds(run: Run, cmd: list[str]) -> bool:
    try:
        run(cmd)
    except (subprocess.SubprocessError, OSError):
        return False
    return True


def is_active() -> bool:
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
    try:
        return bool(signature) and _marker().read_text().strip() == signature
    except OSError:
        return False


def snapshot(run: Run) -> dict:
    current = _state_home() / "omarchy/current"
    return {
        "theme": run(["cat", str(current / "theme.name")]).strip(),
        "background": run(["readlink", "-f", str(current / "background")]).strip(),
        "bar_hidden": _succeeds(run, ["omarchy", "toggle", "enabled", "bar-off"]),
        "dnd": run(["omarchy-shell", "notifications", "isDnd"]).strip() == "on",
        "stay_awake": bool(json.loads(run(["omarchy", "toggle", "idle", "status"]))["enabled"]),
        "dock": run(["omarchy", "dock", "visibility"]).strip(),
        "workspaces": _workspaces(run),
    }


def _workspaces(run: Run) -> list[list[str]]:
    """[screen, workspace] for each screen, with the one you're on last."""
    monitors = json.loads(run(["hyprctl", "monitors", "-j"]))
    return [[m["name"], m["activeWorkspace"]["name"]] for m in sorted(monitors, key=lambda m: m["focused"])]


def _attempt(action, *args) -> None:
    """A window that won't move must not stop the switch."""
    with contextlib.suppress(subprocess.SubprocessError, OSError, ValueError):
        action(*args)


def _setter(name: str, value) -> list[str]:
    return {
        "theme": ["omarchy", "theme", "set", value],
        "background": ["omarchy", "theme", "bg", "set", value],
        "bar_hidden": ["omarchy", "toggle", "bar", "on" if value else "off"],
        "dnd": ["omarchy-shell", "notifications", "setDnd", "on" if value else "off"],
        "stay_awake": ["omarchy", "toggle", "idle", "stay-awake" if value else "allow-idle"],
        "dock": ["omarchy", "dock", "visibility", value],
    }[name]


def restore(run: Run, snap: dict) -> list[str]:
    """Put saved settings back. Returns the ones that failed."""
    return [
        name
        for name in RESTORE_ORDER
        if name in snap and not _succeeds(run, _setter(name, snap[name]))
    ]


def _still_thai(saved: dict, current: dict) -> dict:
    """Leftovers worth restoring: skips whatever you've changed yourself since."""
    keep = {name: value for name, value in saved.items()
            if name in THAI and current.get(name, THAI[name]) == THAI[name]}
    if "background" in saved and ("theme" in keep or current.get("theme") == saved.get("theme")):
        keep["background"] = saved["background"]
    return keep


def _finish_restore(run: Run, leftovers: bool = False) -> list[str]:
    snap = _load_saved()
    if leftovers and snap:
        try:
            current = snapshot(run)
        except (subprocess.SubprocessError, OSError, ValueError):
            current = {}
        snap = _still_thai(snap, current)
    failed = restore(run, snap)
    if failed:
        # A background only makes sense with its theme, so remember both.
        keep = {*failed, "theme"} if "background" in failed else failed
        _write(_saved(), json.dumps({name: snap[name] for name in keep if name in snap}))
    else:
        _saved().unlink(missing_ok=True)
    return failed


def _enter(run: Run, seconds: int | None) -> None:
    if is_active():
        return
    # Anything still saved is from a session that never ended properly. Those
    # are the real originals; what's on screen now may be Thai mode's.
    current, saved = snapshot(run), _load_saved()
    snap = current | _still_thai(saved, current)
    if "workspaces" in saved and any(name.startswith("thai-") for _, name in current["workspaces"]):
        snap["workspaces"] = saved["workspaces"]
    _write(_saved(), json.dumps(snap))
    _write(_runtime() / "workspace", windows.workspace_id(snap["workspaces"][-1][1]))
    _write(_marker(), os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""))
    if seconds:
        _succeeds(run, [
            "systemd-run", "--user", "--quiet", "--collect", f"--unit={TIMER}", "--property=KillMode=process",
            f"--on-active={seconds}", "--timer-property=AccuracySec=1s",
            COMMAND, "leave", "--force",
        ])
    # Type=notify waits until the home screen can answer.
    _succeeds(run, [
        "systemd-run", "--user", "--quiet", "--collect", f"--unit={SERVER}",
        "--property=Type=notify", "--property=Restart=on-failure", COMMAND, "serve",
    ])
    _succeeds(run, ["hyprctl", "reload"])  # Loads the lock in hypr/thai-mode.lua.
    if is_active():
        _attempt(windows.show, run, "home")
    for name, value in THAI.items():
        if is_active():
            _succeeds(run, _setter(name, value))
    if not is_active():
        # `leave --force` ended the session while this was still starting it.
        _write(_saved(), json.dumps(snap))
        _leave(run, everything=True)


def _leave(run: Run, everything: bool = False) -> list[str]:
    if not _saved().exists() and not _marker().exists():
        return []
    everything = everything or is_active()
    workspaces = _load_saved().get("workspaces", [])
    _marker().unlink(missing_ok=True)
    _succeeds(run, ["hyprctl", "reload"])  # Unlock first; the theme takes longer.
    _succeeds(run, ["hyprctl", "dispatch", 'hl.dsp.submap("reset")'])
    for monitor, workspace in workspaces:
        _attempt(windows.focus_monitor, run, monitor)
        _attempt(windows.focus_workspace, run, workspace)
    still_opening = windows.opening()
    _attempt(windows.close_all, run)
    _succeeds(run, ["systemctl", "--user", "stop", f"{SERVER}.service"])
    failed = _finish_restore(run, leftovers=not everything)
    _attempt(windows.close_all, run, still_opening)
    _succeeds(run, ["systemctl", "--user", "stop", f"{TIMER}.timer"])
    return failed


def enter(run: Run, seconds: int | None = None) -> None:
    with _lock():
        _enter(run, seconds)


def leave(run: Run, patience: float = 60) -> list[str]:
    with _lock(patience):
        return _leave(run)


def toggle(run: Run) -> list[str]:
    with _lock():
        if is_active():
            return _leave(run)
        _enter(run, None)
        return []


def _wait_for_shell(run: Run) -> None:
    """The bar and notifications start alongside this at login. Give them 30 s."""
    for _ in range(60):
        if _succeeds(run, ["omarchy-shell", "shell", "ping"]):
            return
        time.sleep(PAUSE)


def recover(run: Run) -> None:
    """At login: clean up after a session that a restart or crash cut short."""
    with _lock():
        if is_active():
            return
        _marker().unlink(missing_ok=True)
        if not _saved().exists():
            return
        _wait_for_shell(run)
        for _ in range(3):
            if not _finish_restore(run, leftovers=True):
                break
            time.sleep(PAUSE)
