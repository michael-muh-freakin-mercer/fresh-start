#!/usr/bin/env python3
"""Interactive GitHub contributions calendar for Omarchy / Hyprland.

Fetches the last 365 days of GitHub contributions via the GraphQL API, writes
the structured calendar consumed by the Quickshell widget and keeps a clean
dark backdrop applied through Omarchy's own background mechanism.

Design goals:
  * never corrupt or remove the current wallpaper/widget data on failure
  * no third-party Python dependencies (SVG + rsvg-convert/magick)
  * refresh data without touching the wallpaper, so the widget never flickers
  * legacy --static mode still renders a single PNG with the grid baked in
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.sax.saxutils as sx
from pathlib import Path

HOME = Path.home()
DATA_DIR = HOME / ".local/share/github-wallpaper"
CONFIG_DIR = HOME / ".config/github-wallpaper"
ENV_FILE = CONFIG_DIR / ".env"
OUTPUT_DIR = DATA_DIR / "output"
CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "contributions.json"
STATE_FILE = DATA_DIR / "state.json"

# Structured data consumed by the interactive Quickshell widget.
UI_DIR = HOME / ".cache/github-wallpaper"
UI_JSON = UI_DIR / "contributions.json"
AVATAR_FILE = UI_DIR / "avatar.png"
AVATAR_URL_FILE = UI_DIR / "avatar.url"
WIDGET_CONFIG = CONFIG_DIR / "widget.json"

WIDGET_CONFIG_TEMPLATE = """{
  "grid_width_factor": 0.80,
  "offset_x": 0,
  "offset_y": 0,
  "gap": 6,
  "show_avatar": true,
  "show_repos": true,
  "repos_count": 2,
  "repos_source": "recent",
  "custom_repos": [],
  "include_private": true
}
"""

MONTHS_EN_FULL = ["January", "February", "March", "April", "May", "June",
                  "July", "August", "September", "October", "November", "December"]

SLOT_A = OUTPUT_DIR / "wallpaper_a.png"
SLOT_B = OUTPUT_DIR / "wallpaper_b.png"
BACKGROUND_LINK = HOME / ".local/state/omarchy/current/background"
THEME_BG_SET = Path("/usr/share/omarchy/bin/omarchy-theme-bg-set")

ENV_TEMPLATE = """# GitHub Wallpaper configuration
# User: your GitHub login (case-insensitive)
# Token: a personal access token with read access to your profile/contributions.
#   Classic token: scope "read:user" is enough.
#   Fine-grained token: no extra scopes needed for public contribution data.
# Create one at: https://github.com/settings/tokens
# The file must stay private: chmod 600 ~/.config/github-wallpaper/.env
GH_USERNAME="your-github-username"
GH_TOKEN="ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
"""

LEVEL_COLORS = {
    "NONE": "#161b22",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}
LEGEND_COLORS = [
    LEVEL_COLORS["NONE"],
    LEVEL_COLORS["FIRST_QUARTILE"],
    LEVEL_COLORS["SECOND_QUARTILE"],
    LEVEL_COLORS["THIRD_QUARTILE"],
    LEVEL_COLORS["FOURTH_QUARTILE"],
]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    avatarUrl(size: 256)
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          nameWithOwner
          description
          url
          isPrivate
          stargazerCount
          primaryLanguage {
            name
            color
          }
        }
      }
    }
    repositories(first: 20, ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name
        nameWithOwner
        description
        url
        isPrivate
        stargazerCount
        primaryLanguage {
          name
          color
        }
      }
    }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def log(message: str) -> None:
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def notify(title: str, body: str) -> None:
    """Best-effort desktop notification (never raises)."""
    try:
        subprocess.run(
            ["notify-send", "-a", "GitHub Wallpaper", "-i", "github", title, body],
            check=False, timeout=10,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:  # noqa: BLE001 - notification is optional
        pass


def notify_once_per_day(key: str, title: str, body: str) -> None:
    stamp = CACHE_DIR / f".notified-{key}-{dt.date.today():%Y%m%d}"
    if stamp.exists():
        return
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    except OSError:
        pass
    notify(title, body)


def write_atomic(path: Path, data: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def ensure_env_file() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    if ENV_FILE.exists():
        return
    write_atomic(ENV_FILE, ENV_TEMPLATE.encode(), mode=0o600)
    log(f"Created configuration template: {ENV_FILE}")
    notify(
        "GitHub Wallpaper: setup required",
        "Edit ~/.config/github-wallpaper/.env with your GitHub username and token.",
    )


def ensure_widget_config() -> None:
    """Create the optional widget layout config once."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    if not WIDGET_CONFIG.exists():
        write_atomic(WIDGET_CONFIG, WIDGET_CONFIG_TEMPLATE.encode(), mode=0o644)


def format_date_en(date: dt.date) -> str:
    return f"{MONTHS_EN_FULL[date.month - 1]} {date.day}, {date.year}"


def load_env() -> dict[str, str]:
    """Parse the .env file without executing it."""
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        values[key] = value
    return values


def monitor_resolution() -> tuple[int, int, list[int]]:
    """Return (width, height, reserved) of the focused monitor."""
    try:
        out = subprocess.run(
            ["hyprctl", "monitors", "-j"], capture_output=True, text=True, timeout=15
        )
        monitors = json.loads(out.stdout) if out.returncode == 0 else []
    except Exception:  # noqa: BLE001
        monitors = []
    monitor = next((m for m in monitors if m.get("focused")), None)
    if monitor is None and monitors:
        monitor = monitors[0]
    if not monitor:
        return 1920, 1080, [0, 0, 0, 0]
    width = int(monitor.get("width") or 1920)
    height = int(monitor.get("height") or 1080)
    reserved = monitor.get("reserved") or [0, 0, 0, 0]
    reserved = [int(v) for v in reserved] + [0, 0, 0, 0]
    return width, height, reserved[:4]


def _normalize_repo(node: dict | None) -> dict | None:
    if not node or not node.get("name"):
        return None
    lang = node.get("primaryLanguage") or {}
    return {
        "name": node.get("name", ""),
        "name_with_owner": node.get("nameWithOwner", node.get("name", "")),
        "description": (node.get("description") or "").strip(),
        "url": node.get("url", ""),
        "is_private": bool(node.get("isPrivate", False)),
        "stars": int(node.get("stargazerCount") or 0),
        "language": lang.get("name") or "",
        "language_color": lang.get("color") or "#8b949e",
    }


def sync_avatar(avatar_url: str) -> str:
    """Download and cache the user's GitHub avatar locally for the widget."""
    if not avatar_url:
        return str(AVATAR_FILE) if AVATAR_FILE.exists() else ""
    try:
        UI_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(UI_DIR, 0o700)
        cached_url = AVATAR_URL_FILE.read_text(encoding="utf-8").strip() if AVATAR_URL_FILE.exists() else ""
        if AVATAR_FILE.exists() and cached_url == avatar_url:
            return str(AVATAR_FILE)
        request = urllib.request.Request(
            avatar_url,
            headers={"User-Agent": "omarchy-github-wallpaper/1.0"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            image_bytes = response.read()
        if image_bytes:
            write_atomic(AVATAR_FILE, image_bytes, mode=0o644)
            write_atomic(AVATAR_URL_FILE, avatar_url.encode("utf-8"), mode=0o644)
            return str(AVATAR_FILE)
    except Exception as error:  # noqa: BLE001 - avatar is optional
        log(f"Avatar sync skipped: {error}")
    return str(AVATAR_FILE) if AVATAR_FILE.exists() else ""


def fetch_contributions(login: str, token: str) -> dict:
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    tz = dt.datetime.now().astimezone().tzinfo
    payload = {
        "query": QUERY,
        "variables": {
            "login": login,
            "from": dt.datetime.combine(start, dt.time(0, 0), tzinfo=tz).isoformat(),
            "to": dt.datetime.now(tz).isoformat(),
        },
    }
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "omarchy-github-wallpaper/1.0",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.loads(response.read().decode())
    if body.get("errors"):
        raise RuntimeError("GraphQL: " + "; ".join(e.get("message", "?") for e in body["errors"]))
    user = (body.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {login}")
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = calendar.get("weeks") or []
    total = int(calendar.get("totalContributions") or 0)
    if not weeks:
        raise RuntimeError("GitHub returned an empty contribution calendar")
    pinned_nodes = (user.get("pinnedItems") or {}).get("nodes") or []
    recent_nodes = (user.get("repositories") or {}).get("nodes") or []
    pinned_repos = [r for r in (_normalize_repo(n) for n in pinned_nodes) if r]
    recent_repos = [r for r in (_normalize_repo(n) for n in recent_nodes) if r]
    avatar_url = user.get("avatarUrl") or ""
    avatar_path = sync_avatar(avatar_url)
    result = {
        "username": login,
        "avatar_url": avatar_url,
        "avatar_path": avatar_path,
        "pinned_repos": pinned_repos,
        "recent_repos": recent_repos,
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "start": start.isoformat(),
        "end": today.isoformat(),
        "total": total,
        "weeks": weeks,
    }
    write_atomic(
        CACHE_FILE,
        json.dumps(result, ensure_ascii=False, indent=1).encode(),
        mode=0o644,
    )
    return result


def load_cache(login: str) -> dict | None:
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if str(data.get("username", "")).lower() != login.lower():
        return None
    if not data.get("weeks"):
        return None
    data["stale"] = True
    return data


def demo_data(login: str) -> dict:
    import random

    rng = random.Random(20261203)
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    first_sunday = start - dt.timedelta(days=(start.weekday() + 1) % 7)
    levels = list(LEVEL_COLORS)
    day_map: dict[str, dict] = {}
    day = first_sunday
    while day <= today:
        if day < start:
            count, level = 0, "NONE"
        else:
            roll = rng.random()
            if day.weekday() >= 5:
                count = rng.choice([0, 0, 0, 1, 2, 3, 5])
            else:
                count = rng.choice([0, 0, 1, 2, 2, 3, 4, 5, 7, 9, 12, 15, 22])
            count = (count + 18) if roll > 0.94 else count
            if count == 0:
                level = "NONE"
            elif count <= 2:
                level = "FIRST_QUARTILE"
            elif count <= 5:
                level = "SECOND_QUARTILE"
            elif count <= 9:
                level = "THIRD_QUARTILE"
            else:
                level = "FOURTH_QUARTILE"
        day_map[day.isoformat()] = {
            "date": day.isoformat(),
            "contributionCount": count,
            "contributionLevel": level,
        }
        day += dt.timedelta(days=1)
    weeks = []
    for week_start in range(0, (today - first_sunday).days + 1, 7):
        sunday = first_sunday + dt.timedelta(days=week_start)
        days = [
            day_map.get((sunday + dt.timedelta(days=i)).isoformat(),
                        {"date": (sunday + dt.timedelta(days=i)).isoformat(),
                         "contributionCount": 0, "contributionLevel": "NONE"})
            for i in range(7)
        ]
        weeks.append({"contributionDays": days})
    total = sum(d["contributionCount"] for d in day_map.values())
    return {
        "username": login,
        "avatar_url": "",
        "avatar_path": str(AVATAR_FILE) if AVATAR_FILE.exists() else "",
        "pinned_repos": [
            {
                "name": "github-wallpaper-interactive",
                "name_with_owner": f"{login}/github-wallpaper-interactive",
                "description": "Interactive GitHub contributions wallpaper and desktop widget for Omarchy & Hyprland using Quickshell.",
                "url": f"https://github.com/{login}/github-wallpaper-interactive",
                "is_private": False,
                "stars": 12,
                "language": "Python",
                "language_color": "#3572A5",
            },
            {
                "name": "omarchy-config",
                "name_with_owner": f"{login}/omarchy-config",
                "description": "Personal Omarchy configuration including custom color themes, OSD settings, and handy scripts for daily workflow.",
                "url": f"https://github.com/{login}/omarchy-config",
                "is_private": False,
                "stars": 7,
                "language": "Shell",
                "language_color": "#89e051",
            },
        ],
        "recent_repos": [
            {
                "name": "github-wallpaper-interactive",
                "name_with_owner": f"{login}/github-wallpaper-interactive",
                "description": "Interactive GitHub contributions wallpaper and desktop widget for Omarchy & Hyprland using Quickshell.",
                "url": f"https://github.com/{login}/github-wallpaper-interactive",
                "is_private": False,
                "stars": 12,
                "language": "Python",
                "language_color": "#3572A5",
            },
            {
                "name": "omarchy-config",
                "name_with_owner": f"{login}/omarchy-config",
                "description": "Personal Omarchy configuration including custom color themes, OSD settings, and handy scripts for daily workflow.",
                "url": f"https://github.com/{login}/omarchy-config",
                "is_private": False,
                "stars": 7,
                "language": "Shell",
                "language_color": "#89e051",
            },
        ],
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "start": start.isoformat(),
        "end": today.isoformat(),
        "total": total,
        "weeks": weeks,
        "demo": True,
    }


def build_weeks(data: dict) -> tuple[list[list[dict | None]], int, dt.date, dt.date]:
    """Return week columns aligned Sunday..Saturday, total and date range."""
    start = dt.date.fromisoformat(data["start"])
    end = dt.date.fromisoformat(data["end"])
    day_map: dict[str, dict] = {}
    for week in data.get("weeks", []):
        for day in week.get("contributionDays", []):
            day_map[day.get("date", "")] = day

    first_sunday = start - dt.timedelta(days=(start.weekday() + 1) % 7)
    columns: list[list[dict | None]] = []
    cursor = first_sunday
    while cursor <= end:
        column: list[dict | None] = []
        for offset in range(7):
            current = cursor + dt.timedelta(days=offset)
            if current < start or current > end:
                column.append(None)
            else:
                column.append(day_map.get(current.isoformat(), {
                    "date": current.isoformat(),
                    "contributionCount": 0,
                    "contributionLevel": "NONE",
                }))
        columns.append(column)
        cursor += dt.timedelta(days=7)
    return columns, int(data.get("total") or 0), start, end


def read_widget_config() -> dict:
    config = {"grid_width_factor": 0.80, "offset_x": 0, "offset_y": 0, "gap": 6}
    try:
        raw = json.loads(WIDGET_CONFIG.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key in config:
                if key in raw:
                    config[key] = raw[key]
    except Exception:  # noqa: BLE001 - config is optional
        pass
    config["grid_width_factor"] = min(0.95, max(0.30, float(config["grid_width_factor"])))
    config["gap"] = max(2.0, float(config["gap"]))
    config["offset_x"] = float(config["offset_x"])
    config["offset_y"] = float(config["offset_y"])
    return config


def layout_metrics(width: int, height: int, ncols: int, config: dict | None = None) -> dict:
    config = config or read_widget_config()
    gap = config["gap"]
    target_grid = width * config["grid_width_factor"]
    cell = max(9, int((target_grid - (ncols - 1) * gap) / ncols))
    pitch = cell + gap
    radius = max(2.0, cell * 0.22)
    grid_w = ncols * pitch - gap
    grid_h = 7 * pitch - gap
    day_label_w = int(cell * 2.4)
    total_w = day_label_w + grid_w
    x_grid = (width - total_w) // 2 + day_label_w + config["offset_x"]

    title_h = 160
    gap_title_grid = 48
    legend_h = 42
    content_h = title_h + gap_title_grid + grid_h + legend_h
    top = max(60, (height - content_h) // 2) + config["offset_y"]
    grid_top = top + title_h + gap_title_grid
    return {
        "gap": gap, "cell": cell, "pitch": pitch, "radius": radius,
        "grid_w": grid_w, "grid_h": grid_h, "x_grid": x_grid,
        "title_top": top, "grid_top": grid_top,
    }


def build_svg(width: int, height: int, login: str, total: int,
              columns: list[list[dict | None]], start: dt.date, end: dt.date) -> str:
    esc = sx.escape
    ncols = len(columns)
    metrics = layout_metrics(width, height, ncols)
    gap = metrics["gap"]
    cell = metrics["cell"]
    pitch = metrics["pitch"]
    radius = metrics["radius"]
    grid_w = metrics["grid_w"]
    grid_h = metrics["grid_h"]
    x_grid = metrics["x_grid"]
    top = metrics["title_top"]
    grid_top = metrics["grid_top"]

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
    )
    parts.append(
        "<defs>"
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0d1117"/>'
        '<stop offset="0.55" stop-color="#0a0e14"/>'
        '<stop offset="1" stop-color="#04060a"/>'
        "</linearGradient>"
        '<radialGradient id="glow" cx="50%" cy="50%" r="50%">'
        '<stop offset="0" stop-color="#39d353" stop-opacity="0.10"/>'
        '<stop offset="0.55" stop-color="#26a641" stop-opacity="0.035"/>'
        '<stop offset="1" stop-color="#26a641" stop-opacity="0"/>'
        "</radialGradient>"
        '<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#e6edf3" stop-opacity="0.9"/>'
        '<stop offset="1" stop-color="#e6edf3" stop-opacity="0.75"/>'
        "</linearGradient>"
        "</defs>"
    )
    parts.append(f'<rect width="{width}" height="{height}" fill="url(#bg)"/>')
    # soft green glow behind the grid
    parts.append(
        f'<ellipse cx="{x_grid + grid_w / 2:.0f}" cy="{grid_top + grid_h / 2:.0f}" '
        f'rx="{grid_w * 0.62:.0f}" ry="{grid_h * 2.1:.0f}" fill="url(#glow)"/>'
    )
    # subtle vignette
    parts.append(
        f'<rect width="{width}" height="{height}" fill="none" '
        f'stroke="#ffffff" stroke-opacity="0.03" stroke-width="2"/>'
    )

    sans = "Noto Sans, Inter, DejaVu Sans, sans-serif"
    mono = "JetBrainsMono NF, JetBrains Mono, Noto Sans Mono, monospace"

    title_x = x_grid
    parts.append(
        f'<text x="{title_x}" y="{top + 30}" font-family="{mono}" font-size="24" '
        f'letter-spacing="2.5" fill="#7d8590">@{esc(login)}</text>'
    )
    parts.append(
        f'<text x="{title_x}" y="{top + 96}" font-family="{sans}" font-size="58" '
        f'font-weight="600" fill="url(#fade)">{total:,} contributions</text>'
    )
    parts.append(
        f'<text x="{title_x}" y="{top + 134}" font-family="{sans}" font-size="21" '
        f'fill="#6e7681">in the last 365 days</text>'
    )

    # month labels
    previous_month = None
    label_y = grid_top - 14
    for index, column in enumerate(columns):
        first_day = next((d for d in column if d), None)
        if not first_day:
            continue
        date = dt.date.fromisoformat(first_day["date"])
        if previous_month is None or date.month != previous_month:
            # skip labels too close to the right edge
            if index < ncols - 2:
                parts.append(
                    f'<text x="{x_grid + index * pitch:.1f}" y="{label_y}" '
                    f'font-family="{sans}" font-size="16" fill="#8b949e">'
                    f'{MONTHS[date.month - 1]}</text>'
                )
        previous_month = date.month

    # weekday labels (Mon / Wed / Fri)
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        parts.append(
            f'<text x="{x_grid - 12}" y="{grid_top + row * pitch + cell * 0.82:.1f}" '
            f'font-family="{sans}" font-size="15" fill="#6e7681" '
            f'text-anchor="end">{label}</text>'
        )

    # contribution cells
    for col, column in enumerate(columns):
        for row, day in enumerate(column):
            if not day:
                continue
            level = day.get("contributionLevel", "NONE")
            color = LEVEL_COLORS.get(level, LEVEL_COLORS["NONE"])
            x = x_grid + col * pitch
            y = grid_top + row * pitch
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" '
                f'rx="{radius:.1f}" fill="{color}">'
                f'<title>{esc(day.get("date", ""))}: {int(day.get("contributionCount", 0))}</title>'
                f'</rect>'
            )

    # legend
    legend_y = grid_top + grid_h + 28
    swatch = 15
    swatch_gap = 5
    legend_w = len(LEGEND_COLORS) * swatch + (len(LEGEND_COLORS) - 1) * swatch_gap
    legend_right = x_grid + grid_w
    less_w = 42
    more_w = 48
    start_x = legend_right - (less_w + legend_w + more_w + 22)
    parts.append(
        f'<text x="{start_x}" y="{legend_y + swatch - 2}" font-family="{sans}" '
        f'font-size="16" fill="#6e7681" text-anchor="end">Less</text>'
    )
    swatch_x = start_x + 8
    for i, color in enumerate(LEGEND_COLORS):
        parts.append(
            f'<rect x="{swatch_x + i * (swatch + swatch_gap)}" y="{legend_y}" '
            f'width="{swatch}" height="{swatch}" rx="3" fill="{color}"/>'
        )
    parts.append(
        f'<text x="{swatch_x + legend_w + 14}" y="{legend_y + swatch - 2}" '
        f'font-family="{sans}" font-size="16" fill="#6e7681">More</text>'
    )

    # footer
    parts.append(
        f'<text x="{width - 56}" y="{height - 44}" font-family="{mono}" font-size="14" '
        f'fill="#484f58" text-anchor="end">github.com/{esc(login)} · updated '
        f'{end.strftime("%b %d, %Y")}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def build_backdrop_svg(width: int, height: int) -> str:
    """Dark minimal backdrop only; the interactive widget draws all content.

    The glow is deliberately independent of the widget layout so changing the
    grid size or position never requires re-rendering the wallpaper.
    """
    cx = width / 2
    cy = height * 0.52
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        "<defs>"
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0d1117"/>'
        '<stop offset="0.55" stop-color="#0a0e14"/>'
        '<stop offset="1" stop-color="#04060a"/>'
        "</linearGradient>"
        '<radialGradient id="glow" cx="50%" cy="50%" r="50%">'
        '<stop offset="0" stop-color="#39d353" stop-opacity="0.10"/>'
        '<stop offset="0.55" stop-color="#26a641" stop-opacity="0.035"/>'
        '<stop offset="1" stop-color="#26a641" stop-opacity="0"/>'
        "</radialGradient>"
        "</defs>"
        f'<rect width="{width}" height="{height}" fill="url(#bg)"/>'
        f'<ellipse cx="{cx:.0f}" cy="{cy:.0f}" rx="{width * 0.45:.0f}" '
        f'ry="{height * 0.55:.0f}" fill="url(#glow)"/>'
        f'<rect width="{width}" height="{height}" fill="none" '
        f'stroke="#ffffff" stroke-opacity="0.03" stroke-width="2"/>'
        "</svg>"
    )


def write_ui_json(data: dict, columns: list[list[dict | None]],
                  total: int, start: dt.date, end: dt.date) -> None:
    """Write the structured calendar consumed by the interactive widget."""
    weeks = []
    for column in columns:
        days = []
        for day in column:
            if day is None:
                days.append(None)
                continue
            date = dt.date.fromisoformat(day["date"])
            days.append({
                "date": day["date"],
                "count": int(day.get("contributionCount", 0)),
                "level": day.get("contributionLevel", "NONE"),
                "formatted_date_en": format_date_en(date),
            })
        weeks.append({"days": days})
    payload = {
        "username": data.get("username", ""),
        "avatar_path": data.get("avatar_path") or (str(AVATAR_FILE) if AVATAR_FILE.exists() else ""),
        "pinned_repos": data.get("pinned_repos") or [],
        "recent_repos": data.get("recent_repos") or [],
        "total": total,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "updated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "updated_label_en": format_date_en(dt.date.today()),
        "weeks": weeks,
    }
    UI_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(UI_DIR, 0o700)
    write_atomic(UI_JSON, json.dumps(payload, ensure_ascii=False).encode(), mode=0o644)
    log(f"Structured calendar written: {UI_JSON}")


def convert_svg(svg: str, destination: Path, width: int, height: int) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fd, svg_name = tempfile.mkstemp(prefix=".wallpaper-", suffix=".svg", dir=str(OUTPUT_DIR))
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(svg)
    tmp_png = destination.with_name(f".{destination.name}.tmp")
    try:
        if shutil.which("rsvg-convert"):
            cmd = ["rsvg-convert", "-w", str(width), "-h", str(height),
                   "-o", str(tmp_png), svg_name]
        elif shutil.which("magick"):
            cmd = ["magick", "-background", "none", "-density", "96",
                   svg_name, "-resize", f"{width}x{height}!", str(tmp_png)]
        else:
            raise RuntimeError("No SVG renderer found (install librsvg or imagemagick)")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"SVG render failed: {result.stderr.strip()[:300]}")
        if not tmp_png.exists() or tmp_png.stat().st_size < 1024:
            raise RuntimeError("Rendered PNG is missing or empty")
        os.chmod(tmp_png, 0o644)
        os.replace(tmp_png, destination)
    finally:
        try:
            os.unlink(svg_name)
        except OSError:
            pass
        if tmp_png.exists():
            try:
                tmp_png.unlink()
            except OSError:
                pass


def current_background() -> str | None:
    try:
        return os.path.realpath(BACKGROUND_LINK)
    except OSError:
        return None


def apply_wallpaper(path: Path) -> bool:
    """Apply through Omarchy's own mechanism, with daemon fallbacks."""
    if THEME_BG_SET.exists():
        result = subprocess.run([str(THEME_BG_SET), str(path)],
                                capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            log(f"Applied wallpaper via omarchy theme bg set: {path.name}")
            return True
        log(f"omarchy theme bg set failed: {result.stderr.strip()[:300]}")
    # Fallbacks for non-Omarchy setups
    for daemon, command in (
        ("swww", ["swww", "img", str(path), "--transition-type", "fade"]),
        ("hyprpaper", ["hyprctl", "hyprpaper", "wallpaper", f",{path}"]),
        ("swaybg", ["pkill", "-x", "swaybg"]),
    ):
        if shutil.which(daemon):
            try:
                if daemon == "swaybg":
                    subprocess.Popen(["swaybg", "-i", str(path), "-m", "fill"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
                    log("Applied wallpaper via swaybg")
                    return True
                subprocess.run(command, check=True, timeout=30,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                log(f"Applied wallpaper via {daemon}")
                return True
            except Exception as error:  # noqa: BLE001
                log(f"{daemon} fallback failed: {error}")
    log("Could not apply wallpaper: no supported mechanism available")
    return False


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def write_state(state: dict) -> None:
    write_atomic(STATE_FILE, json.dumps(state, indent=1).encode(), mode=0o644)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="use deterministic demo data")
    parser.add_argument("--no-apply", action="store_true",
                        help="update data/backdrop but do not change the wallpaper")
    parser.add_argument("--apply-only", action="store_true",
                        help="re-apply the last rendered backdrop without fetching")
    parser.add_argument("--force", action="store_true", help="rebuild and apply even if unchanged")
    parser.add_argument("--preview", metavar="PATH",
                        help="write a static full preview PNG and exit")
    parser.add_argument("--static", action="store_true",
                        help="legacy mode: static wallpaper with the grid baked in")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ensure_env_file()
    ensure_widget_config()

    state = read_state()
    if args.apply_only:
        last_path = Path(state.get("last_path", ""))
        if last_path.is_file():
            return 0 if apply_wallpaper(last_path) else 1
        log("No rendered wallpaper yet; running a full update instead")

    env = load_env()
    login = (env.get("GH_USERNAME") or "").strip()
    token = (env.get("GH_TOKEN") or "").strip()
    configured = bool(login and token and "your-github-username" not in login
                      and "xxxx" not in token)

    if args.demo:
        data = demo_data(login or "octocat")
    elif not configured:
        log(f"GitHub credentials missing or placeholder in {ENV_FILE}")
        notify_once_per_day(
            "missing-config",
            "GitHub Wallpaper: missing configuration",
            f"Edit {ENV_FILE} with GH_USERNAME and GH_TOKEN. Keeping current wallpaper.",
        )
        return 0
    else:
        try:
            log(f"Fetching contributions for {login} from GitHub GraphQL")
            data = fetch_contributions(login, token)
            log(f"Fetched {data['total']:,} contributions "
                f"({data['start']} → {data['end']})")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                RuntimeError, ValueError, KeyError) as error:
            log(f"GitHub API error: {error}")
            cached = load_cache(login)
            if not cached:
                log("No cached data available; keeping the current wallpaper untouched")
                notify_once_per_day(
                    "api-failure",
                    "GitHub Wallpaper: sin datos",
                    "No se pudo consultar GitHub y no hay caché. Se mantiene el fondo actual.",
                )
                return 0
            log(f"Using cached data from {cached.get('fetched_at', 'unknown')}")
            data = cached

    width, height, _reserved = monitor_resolution()
    columns, total, start, end = build_weeks(data)
    username = data.get("username") or login or "github"

    if args.preview:
        svg = build_svg(width, height, username, total, columns, start, end)
        destination = Path(args.preview).expanduser()
        convert_svg(svg, destination, width, height)
        log(f"Preview written to {destination} ({width}x{height})")
        return 0

    if args.static:
        # Legacy static wallpaper with the grid baked into the PNG.
        svg = build_svg(width, height, username, total, columns, start, end)
        digest = hashlib.sha256(svg.encode()).hexdigest()
        existing = current_background() or ""
        last_path = state.get("last_path", "")
        same_content = digest == state.get("last_hash") and not args.force
        still_applied = existing and last_path and os.path.realpath(last_path) == existing
        if same_content and still_applied and not args.no_apply:
            log("Static wallpaper unchanged; nothing to do")
            return 0
        next_slot = SLOT_A
        if last_path and Path(last_path).name == SLOT_A.name:
            next_slot = SLOT_B
        elif existing and Path(existing).name == SLOT_A.name:
            next_slot = SLOT_B
        convert_svg(svg, next_slot, width, height)
        log(f"Rendered static {width}x{height} wallpaper: {next_slot.name}")
        if args.no_apply:
            state.update({"last_hash": digest, "last_path": str(next_slot)})
            write_state(state)
            return 0
        if not apply_wallpaper(next_slot):
            log("Static wallpaper rendered but could not be applied")
            return 1
        state.update({
            "last_hash": digest, "last_path": str(next_slot),
            "applied_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "resolution": f"{width}x{height}", "total": total,
        })
        write_state(state)
        return 0

    # Interactive mode: data for the widget + clean backdrop behind it.
    write_ui_json(data, columns, total, start, end)
    backdrop = OUTPUT_DIR / f"backdrop_{width}x{height}.png"
    svg = build_backdrop_svg(width, height)
    digest = hashlib.sha256(svg.encode()).hexdigest()
    needs_render = (args.force or not backdrop.exists()
                    or state.get("backdrop_hash") != digest
                    or state.get("resolution") != f"{width}x{height}")

    if needs_render:
        convert_svg(svg, backdrop, width, height)
        log(f"Rendered clean backdrop {width}x{height}: {backdrop.name}")
    else:
        log("Backdrop unchanged; widget data refreshed")

    if args.no_apply:
        state.update({
            "backdrop_hash": digest, "last_path": str(backdrop),
            "resolution": f"{width}x{height}", "total": total,
            "rendered_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        })
        write_state(state)
        log("Skipped applying (--no-apply)")
        return 0

    existing = current_background() or ""
    already_applied = existing == os.path.realpath(backdrop)
    applied = False
    if needs_render or not already_applied or args.force:
        if not apply_wallpaper(backdrop):
            log("Backdrop rendered but could not be applied; previous wallpaper remains")
            return 1
        applied = True

    state.update({
        "backdrop_hash": digest,
        "last_path": str(backdrop),
        "resolution": f"{width}x{height}",
        "total": total,
    })
    if applied:
        state["applied_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    write_state(state)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:  # noqa: BLE001 - never destroy the current wallpaper
        log(f"Unexpected error: {error}")
        sys.exit(1)
