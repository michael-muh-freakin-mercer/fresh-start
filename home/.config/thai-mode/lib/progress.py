"""Your study record: which steps you did on which day, and your place in things."""
import json
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

STEPS = ("speak", "review", "listen", "read", "use")
ENDINGS = ("khrap", "kha")
LETTERS_A_DAY = 3  # web/app.js shows this many.
DAY_STARTS_AT = timedelta(hours=4)  # Studying at 1 am still counts as last night.


def study_date(now: datetime) -> date:
    return (now - DAY_STARTS_AT).date()


def _empty() -> dict:
    return {"days": {}, "video": None, "ending": None, "phrases_checked": False,
            "letters": {"start": 0, "position": 0, "date": None}}


def _looks_right(data) -> bool:
    return (
        isinstance(data, dict)
        and isinstance(data.get("days", {}), dict)
        and all(isinstance(done, list) for done in data.get("days", {}).values())
        and isinstance(data.get("letters", {}), dict)
    )


class Progress:
    def __init__(self, path: Path):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._data = self._load()

    @property
    def ending(self) -> str | None:
        return self._data["ending"]

    def _load(self) -> dict:
        try:
            data = json.loads(self._path.read_text())
        except FileNotFoundError:
            return _empty()
        except ValueError:
            data = None
        if not _looks_right(data):
            # Keep the damaged file, in case your record can be rescued by hand.
            self._path.rename(f"{self._path}.damaged-{time.time_ns()}")
            return _empty()
        fresh = _empty()
        letters = fresh["letters"] | data.get("letters", {})
        return fresh | data | {"letters": letters}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        part = self._path.with_name(self._path.name + ".part")
        part.write_text(json.dumps(self._data, indent=1, ensure_ascii=False))
        part.replace(self._path)

    def set_step(self, step: str, done: bool, now: datetime) -> None:
        if step not in STEPS:
            raise ValueError(f"Unknown step: {step!r}")
        day = study_date(now).isoformat()
        with self._lock:
            steps = set(self._data["days"].get(day, []))
            (steps.add if done else steps.discard)(step)
            if steps:
                self._data["days"][day] = [s for s in STEPS if s in steps]
            else:
                self._data["days"].pop(day, None)
            if step == "read":
                self._move_letters(done, day)
            self._save()

    def set_video(self, playlist: str, index: int, seconds: int) -> None:
        with self._lock:
            self._data["video"] = {"playlist": playlist, "index": index, "seconds": seconds}
            self._save()

    def set_ending(self, value: str) -> None:
        if value not in ENDINGS:
            raise ValueError(f"Unknown ending: {value!r}")
        with self._lock:
            self._data["ending"] = value
            self._save()

    def set_phrases_checked(self, value: bool) -> None:
        with self._lock:
            self._data["phrases_checked"] = value
            self._save()

    def _move_letters(self, done: bool, day: str) -> None:
        """Finishing Read brings new letters tomorrow. Unticking it takes that back."""
        letters = self._data["letters"]
        if done and letters["date"] != day:
            start = letters["position"]
            self._data["letters"] = {"start": start, "position": start + LETTERS_A_DAY, "date": day}
        elif not done and letters["date"] == day:
            self._data["letters"] = {"start": letters["start"], "position": letters["start"], "date": None}

    def today(self, now: datetime) -> dict:
        day = study_date(now).isoformat()
        with self._lock:
            done = self._data["days"].get(day, [])
            letters = self._data["letters"]
            return {
                "date": day,
                "steps": {step: step in done for step in STEPS},
                "study_days": len(self._data["days"]),
                "short_day_done": {"review", "listen"} <= set(done),
                "video": self._data["video"],
                "ending": self._data["ending"],
                "phrases_checked": self._data["phrases_checked"],
                "letters_position": letters["start"] if letters["date"] == day else letters["position"],
            }
