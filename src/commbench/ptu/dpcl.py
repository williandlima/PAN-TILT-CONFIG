"""Leitura do tráfego ASCII do PTU (DPCL) — sem Qt, testável.

Regras do protocolo usadas aqui (as mesmas validadas no PAN-TILT-SIMULATOR e
no PAN-TILT-COMMANDER, ver docs/PROTOCOL.md daqueles projetos):

- comando: ASCII terminado em espaço, CR ou LF; vários por linha ("PP TP ");
- resposta de sucesso começa com '*', de erro com '!';
- modo terso: "* 1000"; modo verboso: "* Current Pan position is 1000";
- com eco ligado (EE, padrão de fábrica) o comando volta antes da resposta;
- PR/TR devolvem a resolução em SEGUNDOS DE ARCO por contagem. Nenhuma
  resolução é fixada neste código: graus só aparecem depois de ler PR/TR
  do próprio equipamento (o valor depende do modelo e do micropasso).
"""

import re
import time
from collections import deque
from dataclasses import dataclass, field

_NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")
# andamento do reset: "!T", "!T!P", "!T!T!P!P*" (mesma regra de docklight/runner)
_RESET_LINE = re.compile(r"^\s*(?:![TP])+\*?\s*$")
# várias respostas na mesma linha ("* *", "* 10 ! Illegal"): um '*'/'!' SOLTO
# (seguido de espaço ou do fim da linha) depois de um espaço começa uma resposta
# nova. Só se divide quando há mais de um comando esperando, e nunca em mais
# pedaços do que comandos esperando: com um comando só, a linha inteira é dele.
_RESPONSE_SPLIT = re.compile(r"\s+(?=[*!](?:\s|$))")


class LineAssembler:
    """Junta bytes recebidos em linhas de texto (CR, LF ou CRLF).

    Texto sem fim de linha (prompt, resposta incompleta) sai depois de
    `idle_s` sem bytes novos, para nada ficar escondido.
    """

    def __init__(self, idle_s: float = 0.3) -> None:
        self.idle_s = idle_s
        self._buf = bytearray()
        self._ts = 0.0
        self._last = 0.0
        self._skip_lf = False

    def feed(self, data: bytes, ts: float) -> list[tuple[float, bytes]]:
        out: list[tuple[float, bytes]] = []
        for b in data:
            if self._skip_lf and b == 0x0A:      # LF logo após CR: mesmo fim de linha
                self._skip_lf = False
                continue
            self._skip_lf = False
            if b in (0x0D, 0x0A):
                out.append((self._ts or ts, bytes(self._buf)))
                self._buf.clear()
                self._ts = 0.0
                self._skip_lf = b == 0x0D
                continue
            if not self._buf:
                self._ts = ts
            self._buf.append(b)
        self._last = time.monotonic()
        return out

    def flush_idle(self) -> list[tuple[float, bytes]]:
        if self._buf and time.monotonic() - self._last >= self.idle_s:
            line = (self._ts, bytes(self._buf))
            self._buf.clear()
            self._ts = 0.0
            return [line]
        return []


def to_text(data: bytes) -> str:
    """ASCII legível; o que não for imprimível aparece como <XX>."""
    return "".join(chr(b) if 0x20 <= b < 0x7F else f"<{b:02X}>" for b in data)


def split_commands(text: str) -> list[str]:
    """'PP1000 TP-500' -> ['PP1000', 'TP-500'] (o terminador é o espaço)."""
    return [t for t in re.split(r"[ \r\n]+", text) if t]


def last_number(line: str) -> float | None:
    nums = _NUMBER.findall(line)
    return float(nums[-1]) if nums else None


@dataclass
class PtuState:
    pan_counts: int | None = None
    tilt_counts: int | None = None
    pan_res_arcsec: float | None = None     # lido de PR
    tilt_res_arcsec: float | None = None    # lido de TR
    values: dict[str, str] = field(default_factory=dict)   # última resposta de cada consulta
    last_error: str = ""

    def pan_deg(self) -> float | None:
        if self.pan_counts is None or not self.pan_res_arcsec:
            return None
        return self.pan_counts * self.pan_res_arcsec / 3600.0

    def tilt_deg(self) -> float | None:
        if self.tilt_counts is None or not self.tilt_res_arcsec:
            return None
        return self.tilt_counts * self.tilt_res_arcsec / 3600.0

    def deg_to_counts(self, axis: str, degrees: float) -> int:
        res = self.pan_res_arcsec if axis == "P" else self.tilt_res_arcsec
        if not res:
            raise ValueError("Resolução desconhecida: leia PR/TR do equipamento primeiro")
        return round(degrees * 3600.0 / res)


@dataclass
class Exchange:
    """Um comando e o que voltou, para a folha de engenharia."""
    ts: float                     # hora do envio (relógio de parede, epoch)
    command: str
    response: str | None          # None = não veio resposta
    latency_ms: float | None

    @property
    def is_error(self) -> bool:
        if self.response is None:
            return True
        r = self.response.strip()
        if self.command == "R" and _RESET_LINE.match(r) and r.endswith("*"):
            return False                      # '!T!T!P!P*' = reset concluído, não é erro
        return r.startswith("!")


MAX_EXCHANGES = 5000


class ResponseTracker:
    """Casa cada resposta ('*'/'!') com o comando que a pediu, na ordem.

    O enlace DPCL é um comando → uma resposta, em ordem. Se algo se perder
    (outro mestre no barramento, ruído), as pendências vencem em `stale_s`
    para o casamento não ficar torto para sempre.
    """

    def __init__(self, stale_s: float = 3.0, reset_stale_s: float = 120.0) -> None:
        self.state = PtuState()
        self._pending: deque[tuple[float, str, float]] = deque()
        self.stale_s = stale_s
        # o R só responde quando os dois eixos chegam ao fim de curso e voltam
        # ('!T!T!P!P*', dezenas de segundos): não pode vencer no tempo de um comando comum
        self.reset_stale_s = reset_stale_s
        self._reset_buf = ""                  # andamento do reset do R pendente ('!T!T...')
        self.log: list[Exchange] = []

    def sent(self, text: str, wall_ts: float | None = None) -> None:
        now = time.monotonic()
        wall = time.time() if wall_ts is None else wall_ts
        for cmd in split_commands(text):
            self._pending.append((now, cmd.upper(), wall))

    def pending(self) -> list[str]:
        """Comandos ainda esperando resposta, na ordem."""
        return [cmd for _t, cmd, _w in self._pending]

    def _record(self, ex: Exchange) -> None:
        self.log.append(ex)
        if len(self.log) > MAX_EXCHANGES:
            del self.log[: len(self.log) - MAX_EXCHANGES]

    def _limit(self, cmd: str) -> float:
        return self.reset_stale_s if cmd == "R" else self.stale_s

    def expire(self, now: float | None = None) -> None:
        """Comando sem resposta no seu tempo-limite entra no registro como 'sem resposta'.

        O limite é por comando: `reset_stale_s` para o R, `stale_s` para os outros.
        Um comando enviado durante o reset vence no seu próprio tempo, mesmo com
        o R ainda esperando na frente dele.
        """
        now = time.monotonic() if now is None else now
        keep: deque[tuple[float, str, float]] = deque()
        for i, (t0, cmd, wall) in enumerate(self._pending):
            if now - t0 > self._limit(cmd):
                if i == 0 and cmd == "R":
                    self._reset_buf = ""
                self._record(Exchange(wall, cmd, None, None))
            else:
                keep.append((t0, cmd, wall))
        self._pending = keep

    def received(self, line: str) -> str | None:
        """Processa uma linha recebida. Devolve o (último) comando casado, ou None."""
        pairs = self.received_all(line)
        return pairs[-1][0] if pairs else None

    def received_all(self, line: str) -> list[tuple[str, str]]:
        """Processa uma linha recebida. Devolve cada (comando, resposta) casado, na ordem.

        Uma linha pode trazer várias respostas ("PP0 TP0" -> "* *"): cada uma
        casa com o seu comando.
        """
        s = line.strip()
        if not s or s[0] not in "*!":
            return []                         # eco do comando ou texto livre
        now = time.monotonic()
        self.expire(now)
        if _RESET_LINE.match(s):
            parts = [s]
        else:
            takers = sum(1 for c in self.pending() if c != "R")
            parts = (_RESPONSE_SPLIT.split(s, maxsplit=takers - 1) if takers > 1 else [s])
        out = []
        for part in parts:
            got = self._one(part, now)
            if got is not None:
                out.append(got)
        return out

    def _take(self, idx: int, resp: str, now: float) -> tuple[str, str]:
        t0, cmd, wall = self._pending[idx]
        del self._pending[idx]
        if cmd == "R":
            self._reset_buf = ""
        self._record(Exchange(wall, cmd, resp, (now - t0) * 1000.0))
        self._apply(cmd, resp)
        return cmd, resp

    def _one(self, s: str, now: float) -> tuple[str, str] | None:
        reset_head = bool(self._pending) and self._pending[0][1] == "R"
        if _RESET_LINE.match(s):
            # andamento de um reset ('!T', '!T!P'...): não é resposta. Junta os
            # pedaços; o '*' final responde ao R pendente. Sem R esperando na
            # frente (reset de ligar o PTU), é ignorado.
            if not reset_head:
                return None
            self._reset_buf += s
            return self._take(0, self._reset_buf, now) if s.endswith("*") else None
        if not self._pending:
            return None
        if not reset_head:
            return self._take(0, s, now)
        others = [i for i, (_t, cmd, _w) in enumerate(self._pending) if cmd != "R"]
        # R esperando na frente: '*' depois do andamento fecha o reset. Com outro
        # comando esperando, só fecha depois das marcas dos DOIS eixos ('!T' e
        # '!P'); antes disso o '*' é a resposta daquele comando.
        both_axes = "!T" in self._reset_buf and "!P" in self._reset_buf
        if s == "*" and self._reset_buf and (both_axes or not others):
            return self._take(0, self._reset_buf + s, now)
        # outra resposta durante o reset (H/PARAR, consulta...) é do comando
        # enviado depois do R, não do R
        if others:
            return self._take(others[0], s, now)
        if s == "*":
            return None                       # só o aceite do R: continua esperando o reset
        return self._take(0, s, now)          # '!' de recusa do R, ou outra resposta só dele

    def _apply(self, cmd: str, resp: str) -> None:
        st = self.state
        if resp.startswith("!") and cmd != "R":
            st.last_error = f"{cmd}: {resp}"
            return
        value = last_number(resp)
        is_query = not any(ch.isdigit() for ch in cmd) and cmd[-1:] not in ("-",)
        if is_query and resp.strip() != "*":
            st.values[cmd] = resp.lstrip("*! ").strip()
        if value is None or not is_query:
            return
        if cmd == "PP":
            st.pan_counts = int(value)
        elif cmd == "TP":
            st.tilt_counts = int(value)
        elif cmd == "PR":
            st.pan_res_arcsec = value
        elif cmd == "TR":
            st.tilt_res_arcsec = value
