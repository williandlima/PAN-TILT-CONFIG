"""Registro unitário de tudo que acontece numa sessão."""

from dataclasses import dataclass, field
from enum import Enum

from commbench.core import clock


class Direction(str, Enum):
    TX = "TX"        # enviado pelo PC
    RX = "RX"        # recebido do equipamento
    COMMENT = "#"    # comentário do operador
    EVENT = "!"      # evento do sistema (abriu porta, erro, break...)
    ERROR = "E"


@dataclass(slots=True)
class Record:
    direction: Direction
    data: bytes = b""
    text: str = ""
    channel: str = "A"
    ts: float = field(default_factory=clock.now)
