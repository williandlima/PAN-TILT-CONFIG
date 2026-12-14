"""Interface comum a todos os meios de comunicação."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass


class NotSupported(Exception):
    """Operação que não existe neste meio (ex.: sinais RS232 num socket TCP)."""


@dataclass(slots=True)
class ModemSignals:
    rts: bool = False
    dtr: bool = False
    cts: bool = False
    dsr: bool = False
    dcd: bool = False
    ri: bool = False
    brk: bool = False


PacketCallback = Callable[[bytes, float], None]
ErrorCallback = Callable[[str], None]


class Transport(ABC):
    def __init__(self) -> None:
        self.on_packet: PacketCallback | None = None
        self.on_error: ErrorCallback | None = None

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    def write(self, data: bytes) -> None: ...

    @abstractmethod
    def describe(self) -> str: ...

    # Sinais de controle: só portas seriais implementam.
    supports_signals = False

    def get_signals(self) -> ModemSignals:
        raise NotSupported

    def set_rts(self, value: bool) -> None:
        raise NotSupported

    def set_dtr(self, value: bool) -> None:
        raise NotSupported

    def send_break(self, duration: float = 0.25) -> None:
        raise NotSupported
