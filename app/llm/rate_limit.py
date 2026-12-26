"""Request-rate limits for external chat-completion providers."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path


class DailyLimitReachedError(RuntimeError):
    """Raised when the configured daily request budget is exhausted."""


class RateLimiter:
    """Track requests per minute and per day, persisting the daily counter."""

    def __init__(
        self,
        *,
        requests_per_minute: int,
        requests_per_day: int,
        state_path: Path,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.requests_per_minute = max(0, int(requests_per_minute))
        self.requests_per_day = max(0, int(requests_per_day))
        self.state_path = state_path
        self.clock = clock or time.time
        self.sleeper = sleeper or time.sleep
        self._minute_stamps: list[float] = []
        self._day = self._today()
        self._day_count = 0
        self._load()

    def acquire(self) -> None:
        """Block for the per-minute budget, or stop when the daily budget is gone."""
        self._roll_day()
        if self.requests_per_day and self._day_count >= self.requests_per_day:
            raise DailyLimitReachedError(
                "Daily Groq request limit reached. Rerun with the same --out "
                "directory to resume from the cache."
            )
        if self.requests_per_minute:
            self._wait_for_minute_slot()
        now = self.clock()
        self._minute_stamps.append(now)
        self._day_count += 1
        self._save()

    def _wait_for_minute_slot(self) -> None:
        while True:
            now = self.clock()
            self._minute_stamps = [stamp for stamp in self._minute_stamps if now - stamp < 60.0]
            if len(self._minute_stamps) < self.requests_per_minute:
                return
            wait_for = 60.0 - (now - self._minute_stamps[0]) + 0.01
            self.sleeper(max(wait_for, 0.01))

    def _today(self) -> str:
        return datetime.fromtimestamp(self.clock(), tz=UTC).date().isoformat()

    def _roll_day(self) -> None:
        today = self._today()
        if today != self._day:
            self._day = today
            self._day_count = 0
            self._save()

    def _load(self) -> None:
        if not self.state_path.exists():
            return
        payload = json.loads(self.state_path.read_text(encoding="utf-8"))
        stored_day = str(payload.get("day") or "")
        if stored_day == self._today():
            self._day = stored_day
            self._day_count = int(payload.get("count") or 0)

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps({"day": self._day, "count": self._day_count}, indent=2) + "\n",
            encoding="utf-8",
        )
