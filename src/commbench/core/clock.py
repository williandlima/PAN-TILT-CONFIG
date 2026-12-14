"""Relógio de alta resolução para timestamps.

`time.time()` no Windows pode ter resolução ruim; `perf_counter_ns()` é
monotônico e preciso. Ancoramos os dois uma vez e derivamos o horário de parede
a partir do contador de alta resolução.
"""

import time

_ANCHOR_WALL = time.time()
_ANCHOR_PERF = time.perf_counter_ns()


def now() -> float:
    """Horário de parede (segundos desde a época) com resolução de microssegundos."""
    return _ANCHOR_WALL + (time.perf_counter_ns() - _ANCHOR_PERF) / 1e9


def format_ts(ts: float) -> str:
    """HH:MM:SS.mmm no fuso local."""
    lt = time.localtime(ts)
    ms = int((ts - int(ts)) * 1000)
    return f"{lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}.{ms:03d}"
