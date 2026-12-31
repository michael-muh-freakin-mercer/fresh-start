"""The home screen's server. Only this laptop can reach it."""
import json
import os
import socket
import threading
import time
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from lib.content import phrase_of_the_day, render
from lib.progress import Progress, study_date
from lib.windows import WINDOWS

PORT = 47800
TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def battery_percent(root: Path = Path("/sys/class/power_supply")) -> int | None:
    """The laptop's batteries as one number."""
    now = full = 0
    for battery in Path(root).glob("BAT*"):
        for kind in ("energy", "charge"):
            try:
                level = int((battery / f"{kind}_now").read_text())
                size = int((battery / f"{kind}_full").read_text())
            except (OSError, ValueError):
                continue
            now, full = now + level, full + size
            break
    return round(100 * now / full) if full else None


def _reach_pimsleur() -> None:
    socket.create_connection(("learn.pimsleur.com", 443), timeout=2).close()


class OnlineCheck:
    """Can we reach Pimsleur? Remembered for a few seconds.

    Looking up the name can hang on bad Wi-Fi, so that happens in the
    background and the page gets the last known answer meanwhile.
    """

    def __init__(self, connect: Callable[[], object] = _reach_pimsleur, patience: float = 1):
        self._connect, self._patience = connect, patience
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._started = self._finished = None
        self._online = False

    def _check(self) -> None:
        try:
            self._connect()
            self._online = True
        except OSError:
            self._online = False
        self._finished = time.monotonic()
        self._done.set()

    def __call__(self) -> bool:
        with self._lock:
            now = time.monotonic()
            running = self._started is not None and not self._done.is_set()
            if not running and (self._finished is None or now - self._finished > 15):
                self._started = now
                self._done.clear()
                threading.Thread(target=self._check, daemon=True).start()
            patience = self._started + self._patience - now
        self._done.wait(max(0, patience))
        return self._online


def _whole(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Not a whole number: {value!r}")
    return value


def make_server(port: int, root: Path, progress: Progress,
                thai_mode: Callable[[list[str]], object],
                online: Callable[[], bool] | None = None) -> ThreadingHTTPServer:
    root = Path(root)
    online = online or OnlineCheck()

    def step(body):
        if not isinstance(body["done"], bool):
            raise ValueError("done must be true or false")
        progress.set_step(body["step"], body["done"], datetime.now())

    def video(body):
        progress.set_video(str(body["playlist"])[:40], _whole(body["index"]), _whole(body["seconds"]))

    def settings(body):
        if "phrases_checked" in body:
            progress.set_phrases_checked(body["phrases_checked"] is True)
        else:
            progress.set_ending(body["ending"])

    def todays_phrase(now, ending):
        if not ending:
            return None
        phrases = json.loads((root / "content/phrases.json").read_text())
        return render(phrase_of_the_day(phrases, study_date(now)), ending)

    def show(body):
        if body["window"] not in WINDOWS:
            raise ValueError("Unknown window")
        thai_mode(["show", body["window"]])

    def leave(_body):
        thai_mode(["leave"])

    actions = {
        "/api/step": step, "/api/video": video, "/api/settings": settings,
        "/api/show": show, "/api/leave": leave,
    }

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: bytes, kind: str = TYPES[".json"]) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status: int, message: str) -> None:
            self._reply(status, json.dumps({"error": message}).encode())

        def _trusted(self) -> bool:
            """Refuse other websites that try to talk to this server."""
            here = f"127.0.0.1:{self.server.server_address[1]}"
            origin = self.headers.get("Origin")
            return self.headers.get("Host") == here and origin in (None, f"http://{here}")

        def do_GET(self):
            if not self._trusted():
                return self._error(403, "Refused")
            path = self.path.split("?")[0]
            if path == "/api/today":
                now = datetime.now()
                today = progress.today(now)
                today |= {"phrase": todays_phrase(now, today["ending"]),
                          "battery": battery_percent(), "online": online()}
                return self._reply(200, json.dumps(today, ensure_ascii=False).encode())
            folder, name = ("content", path[9:]) if path.startswith("/content/") else ("web", path[1:] or "index.html")
            file = root / folder / name
            # Plain file names only, so nothing outside the two folders can be asked for.
            if "/" in name or "%" in name or name.startswith(".") or file.suffix not in TYPES or not file.is_file():
                return self._error(404, "Not found")
            self._reply(200, file.read_bytes(), TYPES[file.suffix])

        def do_POST(self):
            is_json = (self.headers.get("Content-Type") or "").split(";")[0] == "application/json"
            if not self._trusted() or not is_json:
                return self._error(403, "Refused")
            action = actions.get(self.path)
            if not action:
                return self._error(404, "Not found")
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 10_000)
                action(json.loads(self.rfile.read(size) or b"{}"))
            except (KeyError, TypeError, ValueError) as error:
                return self._error(400, str(error))
            self._reply(200, b"{}")

        def log_message(self, *_args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def tell_systemd_ready() -> None:
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.connect("\0" + address[1:] if address.startswith("@") else address)
            sock.sendall(b"READY=1")
