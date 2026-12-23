"""Simple task scheduler: in-memory, with optional JSON persistence.

``add(name, run_at, payload=None)`` schedules (re-adding a name replaces
it).  ``due(now=None)`` returns tasks whose time has come **and removes
them** -- they are handed off for execution exactly once.  ``cancel``
removes by name, ``list`` shows pending tasks sorted by time.

Tasks are plain dicts: ``{"name", "run_at" (ISO-8601), "payload"}``.
``run_at`` may be a datetime or ISO string; naive datetimes are treated
as local time.  With a persistence *path*, pending tasks survive a
restart (payload must then be JSON-serializable).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def _aware(value) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime):
        raise TypeError("run_at must be a datetime or ISO-8601 string")
    if value.tzinfo is None:
        value = value.replace(
            tzinfo=datetime.now().astimezone().tzinfo)
    return value


class TaskScheduler:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self._tasks: dict[str, dict] = {}
        if self.path and self.path.is_file():
            try:
                for task in json.loads(
                        self.path.read_text(encoding="utf-8")):
                    self._tasks[task["name"]] = {
                        "name": task["name"],
                        "run_at": _aware(task["run_at"]).isoformat(),
                        "payload": task.get("payload")}
            except (OSError, json.JSONDecodeError, KeyError, TypeError,
                    ValueError):
                self._tasks = {}

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.list(), ensure_ascii=False, indent=2),
            encoding="utf-8")

    def add(self, name: str, run_at, payload=None) -> dict:
        task = {"name": str(name),
                "run_at": _aware(run_at).isoformat(),
                "payload": payload}
        self._tasks[task["name"]] = task
        self._save()
        return dict(task)

    def due(self, now=None) -> list[dict]:
        """Tasks due at *now* (default: now), removed as handed off."""
        moment = _aware(now) if now is not None else datetime.now(
            timezone.utc)
        ready = [t for t in self.list()
                 if _aware(t["run_at"]) <= moment]
        for task in ready:
            del self._tasks[task["name"]]
        if ready:
            self._save()
        return ready

    def cancel(self, name: str) -> bool:
        if str(name) not in self._tasks:
            return False
        del self._tasks[str(name)]
        self._save()
        return True

    def list(self) -> list[dict]:
        return [dict(t) for t in sorted(
            self._tasks.values(), key=lambda t: _aware(t["run_at"]))]
