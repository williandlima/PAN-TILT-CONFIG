"""Sessão de comunicação: liga um transporte ao buffer e às vistas.

Não depende de Qt: a GUI consome `drain()` periodicamente e a CLI (Fase 5)
usa a mesma classe.
"""

import queue
import threading

from commbench.core.records import Direction, Record
from commbench.core.ringbuffer import RingBuffer
from commbench.transports.base import Transport


class Session:
    def __init__(self, capacity: int = 200_000) -> None:
        self.buffer = RingBuffer(capacity)
        self.transport: Transport | None = None
        self.tx_bytes = 0
        self.rx_bytes = 0
        self._pending: "queue.SimpleQueue[Record]" = queue.SimpleQueue()
        self._lock = threading.Lock()

    # ---- ciclo de vida -------------------------------------------------
    def open(self, transport: Transport) -> None:
        self.close()
        transport.on_packet = self._on_rx
        transport.on_error = self._on_error
        transport.open()
        self.transport = transport
        self._add(Record(Direction.EVENT, text=f"Conectado: {transport.describe()}"))

    def close(self) -> None:
        t, self.transport = self.transport, None
        if t is not None:
            desc = t.describe()
            t.close()
            self._add(Record(Direction.EVENT, text=f"Desconectado: {desc}"))

    @property
    def is_open(self) -> bool:
        return self.transport is not None and self.transport.is_open

    # ---- dados ---------------------------------------------------------
    def send(self, data: bytes) -> None:
        if not self.is_open:
            raise RuntimeError("Nenhuma conexão aberta")
        assert self.transport is not None
        self.transport.write(data)
        with self._lock:
            self.tx_bytes += len(data)
        self._add(Record(Direction.TX, data=data))

    def comment(self, text: str) -> None:
        self._add(Record(Direction.COMMENT, text=text))

    def event(self, text: str) -> None:
        self._add(Record(Direction.EVENT, text=text))

    def clear(self) -> None:
        self.buffer.clear()
        with self._lock:
            self.tx_bytes = self.rx_bytes = 0

    def drain(self, limit: int = 5000) -> list[Record]:
        """Registros novos desde a última chamada (para a GUI/log)."""
        out: list[Record] = []
        try:
            while len(out) < limit:
                out.append(self._pending.get_nowait())
        except queue.Empty:
            pass
        return out

    # ---- internos ------------------------------------------------------
    def _add(self, rec: Record) -> None:
        self.buffer.append(rec)
        self._pending.put(rec)

    def _on_rx(self, data: bytes, ts: float) -> None:
        with self._lock:
            self.rx_bytes += len(data)
        self._add(Record(Direction.RX, data=data, ts=ts))

    def _on_error(self, message: str) -> None:
        self._add(Record(Direction.ERROR, text=message))
