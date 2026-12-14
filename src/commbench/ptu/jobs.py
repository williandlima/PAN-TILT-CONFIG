"""Fila de comandos com espera de resposta (um por vez), sem Qt.

Ler ou enviar uma configuração inteira manda dezenas de comandos. Mandar
tudo de uma vez arrisca estourar o buffer de entrada do PTU numa linha de
9600 baud e embaralha qual resposta é de qual comando. Aqui vai um comando,
espera o '*' ou '!' (ou o tempo esgotar) e só então vai o próximo.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class Step:
    command: str
    on_reply: Callable[[str | None], None] | None = None   # None = sem resposta (timeout)


@dataclass
class CommandJob:
    steps: list[Step]
    send: Callable[[str], None]
    timeout_s: float = 1.5
    on_done: Callable[["CommandJob"], None] | None = None
    index: int = 0
    _sent_at: float | None = None
    timeouts: int = 0
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False

    @property
    def done(self) -> bool:
        return self.cancelled or self.index >= len(self.steps)

    @property
    def current(self) -> Step | None:
        return None if self.done else self.steps[self.index]

    def poll(self, now: float | None = None) -> None:
        """Chamar periodicamente: envia o próximo comando e trata timeout."""
        if self.done:
            return
        now = time.monotonic() if now is None else now
        if self._sent_at is None:
            self._sent_at = now
            self.send(self.steps[self.index].command)
        elif now - self._sent_at > self.timeout_s:
            self.timeouts += 1
            self._advance(None)

    def reply(self, command: str, line: str) -> bool:
        """Resposta casada pelo ResponseTracker. True se era deste job."""
        step = self.current
        if step is None or self._sent_at is None or command != step.command.upper():
            return False
        if line.lstrip().startswith("!"):
            self.errors.append(f"{step.command}: {line.strip()}")
        self._advance(line)
        return True

    def cancel(self) -> None:
        self.cancelled = True
        if self.on_done:
            self.on_done(self)

    def _advance(self, line: str | None) -> None:
        step = self.steps[self.index]
        if step.on_reply:
            step.on_reply(line)
        self.index += 1
        self._sent_at = None
        if self.done and self.on_done:
            self.on_done(self)
