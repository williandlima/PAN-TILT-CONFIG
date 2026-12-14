"""Buffer circular de registros, seguro para várias threads."""

import threading
from collections import deque
from collections.abc import Iterator

from commbench.core.records import Record


class RingBuffer:
    def __init__(self, capacity: int = 200_000) -> None:
        self._items: deque[Record] = deque(maxlen=capacity)
        self._lock = threading.Lock()

    def append(self, rec: Record) -> None:
        with self._lock:
            self._items.append(rec)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def snapshot(self, last: int | None = None) -> list[Record]:
        """Cópia dos últimos `last` registros (ou de todos)."""
        with self._lock:
            if last is None or last >= len(self._items):
                return list(self._items)
            return list(self._items)[-last:]

    def window(self, t0: float, t1: float) -> list[Record]:
        """Registros com t0 <= ts <= t1 (base do snapshot de eventos)."""
        with self._lock:
            return [r for r in self._items if t0 <= r.ts <= t1]

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[Record]:
        return iter(self.snapshot())
