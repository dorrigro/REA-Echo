"""JSON-persisted Routines CRUD and safe local executor."""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable


DEFAULT_ROUTINES: list[dict[str, Any]] = [
    {
        "id": "rtn_good_morning",
        "name": "Bom dia",
        "trigger": "phrase:bom dia",
        "enabled": True,
        "actions": [
            {"type": "ring", "pattern": "aurora", "brightness": 0.8},
            {"type": "volume", "value": 16},
            {"type": "say", "text": "Bom dia! EchoOS local pronto."},
        ],
        "run_count": 0,
        "last_run_ts": None,
    },
    {
        "id": "rtn_night_mode",
        "name": "Modo noite",
        "trigger": "phrase:modo noite",
        "enabled": True,
        "actions": [
            {"type": "ring", "pattern": "breathe", "color": "#1E3A8A", "brightness": 0.25},
            {"type": "volume", "value": 8},
            {"type": "dnd", "value": True},
        ],
        "run_count": 0,
        "last_run_ts": None,
    },
    {
        "id": "rtn_focus",
        "name": "Foco 25 min (Pomodoro)",
        "trigger": "manual",
        "enabled": True,
        "actions": [
            {"type": "ring", "pattern": "comet", "color": "#06B6D4", "brightness": 0.6},
            {"type": "timer", "name": "Pomodoro", "seconds": 1500},
        ],
        "run_count": 0,
        "last_run_ts": None,
    },
]


class RoutinesStore:
    """Thread-safe CRUD store backed by data/routines.json."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, dict) and item.get("id"):
                        self._items[str(item["id"])] = item
                return
        except FileNotFoundError:
            pass
        except (OSError, json.JSONDecodeError):
            pass
        for item in DEFAULT_ROUTINES:
            self._items[item["id"]] = dict(item)
        self._save_unlocked()

    def _save_unlocked(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(self._items.values()), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._path)

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self._items.values()]

    def get(self, routine_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get(routine_id)
            return dict(item) if item else None

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("Routine 'name' is required")
        actions = payload.get("actions")
        if not isinstance(actions, list):
            actions = []
        sanitized_actions: list[dict[str, Any]] = []
        allowed_types = {"ring", "volume", "dnd", "timer", "say", "mute"}
        for act in actions[:12]:
            if not isinstance(act, dict):
                continue
            atype = str(act.get("type") or "").strip().lower()
            if atype not in allowed_types:
                raise ValueError(f"Unsupported routine action type: {atype!r}")
            sanitized_actions.append(dict(act, type=atype))

        rid = str(payload.get("id") or f"rtn_{uuid.uuid4().hex[:8]}")
        item = {
            "id": rid,
            "name": name[:80],
            "trigger": str(payload.get("trigger") or "manual")[:80],
            "enabled": bool(payload.get("enabled", True)),
            "actions": sanitized_actions,
            "run_count": 0,
            "last_run_ts": None,
        }
        with self._lock:
            self._items[rid] = item
            self._save_unlocked()
            return dict(item)

    def delete(self, routine_id: str) -> bool:
        with self._lock:
            removed = self._items.pop(routine_id, None) is not None
            if removed:
                self._save_unlocked()
            return removed

    def run(
        self,
        routine_id: str,
        executor: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        with self._lock:
            item = self._items.get(routine_id)
            if not item:
                raise KeyError(f"Routine not found: {routine_id}")
            actions = list(item.get("actions") or [])
        results: list[dict[str, Any]] = []
        for act in actions:
            results.append(executor(act))
        with self._lock:
            item = self._items.get(routine_id)
            if item:
                item["run_count"] = int(item.get("run_count", 0)) + 1
                item["last_run_ts"] = round(time.time(), 3)
                self._save_unlocked()
                snapshot = dict(item)
            else:
                snapshot = {"id": routine_id}
        return {"routine": snapshot, "executed": results}
