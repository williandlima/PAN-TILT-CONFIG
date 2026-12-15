"""Ensaio automático: envia um comando, espera a resposta, confere e segue.

Sem Qt, para ser testado sozinho. A janela injeta `send` (envia o texto +
<CR><LF>) e repassa cada linha recebida em `on_line`; um timer chama `poll`
para vencer os tempos de espera.

O enlace do PTU é um comando → uma resposta: a resposta é a primeira linha
que começa com '*' (aceito) ou '!' (erro). O eco do comando e as linhas da
mensagem de partida não começam assim e são ignorados — exceto no passo de
religar, que espera justamente a mensagem de partida.

Dois tempos de espera são escolhas DESTE programa, não valores do PTU:
RESPONSE_TIMEOUT_S (resposta a um comando) e POWER_TIMEOUT_S (o operador
religar a fonte). Nenhum dos dois vem do manual.
"""

import re
from dataclasses import dataclass, field
from typing import Callable

from commbench.ptu.dpcl import last_number

# Valor-alvo do procedimento PTC (velocidade de reset de pan e tilt).
TARGET_RESET_SPEED = 500

RESPONSE_TIMEOUT_S = 5.0      # escolha do programa: sem resposta nesse tempo = falha de comunicação
POWER_TIMEOUT_S = 180.0       # escolha do programa: tempo para o operador desligar e religar a fonte

OK, FALHA, AVISO, PENDENTE, EXECUTANDO, NAO_EXEC = (
    "OK", "FALHA", "AVISO", "PENDENTE", "EXECUTANDO", "NÃO EXECUTADO")

# Configuração atual lida no início — só comandos com fonte confirmada (ver commands.py).
INITIAL_QUERIES: list[tuple[str, str]] = [
    ("RTS", "Velocidade de reset do tilt"),
    ("RPS", "Velocidade de reset do pan"),
    ("PS", "Velocidade do pan"),
    ("TS", "Velocidade do tilt"),
    ("PU", "Limite superior de velocidade do pan"),
    ("TU", "Limite superior de velocidade do tilt"),
    ("PNU", "Limite mínimo de usuário do pan"),
    ("PXU", "Limite máximo de usuário do pan"),
    ("TNU", "Limite mínimo de usuário do tilt"),
    ("TXU", "Limite máximo de usuário do tilt"),
    ("PR", "Resolução do pan (\"/contagem)"),
    ("TR", "Resolução do tilt (\"/contagem)"),
]

_VERSION = re.compile(r"v?(\d+\.\d+(?:\.\d+)*)", re.IGNORECASE)
# '!T', '!T!P', '!T!T!P!P*'...: andamento do reset, NÃO é resposta a um comando
_RESET_PROGRESS = re.compile(r"^\s*(?:![TP])+\*?\s*$")
_BANNER_DONE = re.compile(r"Initializing.*\*", re.DOTALL | re.IGNORECASE)


def find_version(text: str) -> str:
    m = _VERSION.search(text)
    return m.group(1) if m else ""


@dataclass
class Step:
    titulo: str
    comando: str = ""                 # vazio = passo do operador (religar)
    esperado: str = ""
    grupo: str = "ensaio"             # "inicial" | "ensaio" | "final"
    chave: str = ""                   # onde guardar o valor lido em Sequencer.data
    alvo: int | None = None           # valor numérico que a resposta tem de trazer
    critico: bool = True              # FALHA aqui encerra o ensaio
    status: str = PENDENTE
    obtido: str = ""
    detalhe: str = ""
    t_ms: float | None = None         # tempo até a resposta


def reading_steps(grupo: str, with_version: bool) -> list[Step]:
    steps = []
    if with_version:
        steps.append(Step("Ler versão do firmware", "V", "* <versão>", grupo, "firmware_v", critico=False))
    for cmd, desc in INITIAL_QUERIES:
        steps.append(Step(f"Ler {desc.lower()}", cmd, "* <valor>", grupo, cmd, critico=False))
    return steps


def production_steps(target: int = TARGET_RESET_SPEED) -> list[Step]:
    """A sequência do procedimento PTC, depois da leitura inicial."""
    t = str(target)
    return reading_steps("inicial", with_version=True) + [
        Step("Programar vel. reset do tilt", f"RTS{t}", "*"),
        Step("Programar vel. reset do pan", f"RPS{t}", "*"),
        Step("Conferir vel. reset do tilt", "RTS", t, chave="RTS_conf", alvo=target),
        Step("Conferir vel. reset do pan", "RPS", t, chave="RPS_conf", alvo=target),
        Step("Gravar no PTU (DS)", "DS", "*"),
        Step("Religar a alimentação do PTU", "", "mensagem de partida terminada em *",
             chave="firmware_partida"),
        Step("Conferir vel. reset do tilt após religar", "RTS", t, "final", "RTS_final", alvo=target),
        Step("Conferir vel. reset do pan após religar", "RPS", t, "final", "RPS_final", alvo=target),
    ]


POWER_PROMPT = ("DS aceito. Aguarde alguns segundos, DESLIGUE a saída da fonte (OUTPUT OFF), "
                "aguarde cerca de 10 s e LIGUE de novo (OUTPUT ON). "
                "O programa espera a mensagem de partida do PTU.")


@dataclass
class Sequencer:
    steps: list[Step]
    send: Callable[[str], bool]
    on_change: Callable[[], None] = lambda: None
    response_timeout_s: float = RESPONSE_TIMEOUT_S
    power_timeout_s: float = POWER_TIMEOUT_S
    data: dict[str, str] = field(default_factory=dict)
    index: int = -1
    state: str = "parado"             # parado | rodando | operador | fim
    verdict: str = ""                 # APROVADO | REPROVADO | INTERROMPIDO | CONCLUÍDO
    prompt: str = ""
    started: float = 0.0
    finished: float = 0.0
    _t0: float = 0.0
    _banner: str = ""

    # ------------------------------------------------------------ controle
    @property
    def running(self) -> bool:
        return self.state in ("rodando", "operador")

    @property
    def current(self) -> Step | None:
        return self.steps[self.index] if 0 <= self.index < len(self.steps) else None

    def start(self, now: float) -> None:
        self.started = now
        self.index = -1
        self._next(now)

    def cancel(self, now: float, why: str = "cancelado pelo operador") -> None:
        if not self.running:
            return
        step = self.current
        if step is not None:
            step.status, step.detalhe = FALHA, why
        self._finish(now, interrupted=True)

    def poll(self, now: float) -> None:
        step = self.current
        if not self.running or step is None:
            return
        limit = self.power_timeout_s if not step.comando else self.response_timeout_s
        if now - self._t0 > limit:
            what = ("a mensagem de partida não chegou" if not step.comando
                    else f"sem resposta em {self.response_timeout_s:g} s")
            # sem resposta = comunicação perdida: não adianta seguir, nem num passo não crítico
            self._close(step, FALHA, "", what, now, abort=True)

    def on_line(self, text: str, now: float) -> None:
        step = self.current
        if not self.running or step is None:
            return
        if not step.comando:                         # religar: junta a mensagem de partida
            self._banner += text + "\n"
            if _BANNER_DONE.search(self._banner):
                ver = find_version(self._banner)
                self.data["firmware_partida"] = ver
                self.data["partida"] = self._banner.strip()
                self.prompt = ""
                self._close(step, OK, f"v{ver}" if ver else "partida recebida", "", now)
            return
        s = text.strip()
        if not s or s[0] not in "*!" or _RESET_PROGRESS.match(s):
            return                                   # eco, texto livre, andamento de um reset
        if s.startswith("!"):
            self._close(step, FALHA if step.critico else AVISO, s, "PTU respondeu com erro", now)
            return
        value = s.lstrip("* ").strip()
        if step.chave:
            self.data[step.chave] = value
        if step.chave == "firmware_v":
            self.data["firmware_v_num"] = find_version(value)
        if step.alvo is not None:
            n = last_number(s)
            if n is None or int(n) != step.alvo:
                self._close(step, FALHA, value or s, f"esperado {step.alvo}", now)
                return
        self._close(step, OK, value or "*", "", now)

    # ------------------------------------------------------------ interno
    def _close(self, step: Step, status: str, obtido: str, detalhe: str, now: float,
               abort: bool = False) -> None:
        step.status, step.obtido, step.detalhe = status, obtido, detalhe
        step.t_ms = (now - self._t0) * 1000.0
        if status == FALHA and (step.critico or abort):
            self._finish(now, interrupted=False)
            return
        self._next(now)

    def _next(self, now: float) -> None:
        self.index += 1
        step = self.current
        if step is None:
            self._finish(now, interrupted=False)
            return
        step.status = EXECUTANDO
        self._t0 = now
        if not step.comando:
            self.state, self.prompt, self._banner = "operador", POWER_PROMPT, ""
            self.on_change()
            return
        self.state = "rodando"
        self.on_change()
        if not self.send(step.comando):
            self._close(step, FALHA, "", "não foi possível enviar (comunicação parada?)", now, abort=True)

    def _finish(self, now: float, interrupted: bool) -> None:
        for s in self.steps:
            if s.status in (PENDENTE, EXECUTANDO):
                s.status = NAO_EXEC
        self.state, self.prompt, self.finished = "fim", "", now
        fails = any(s.status == FALHA for s in self.steps)
        if interrupted:
            self.verdict = "INTERROMPIDO"
        elif any(s.grupo != "inicial" for s in self.steps):
            self.verdict = "REPROVADO" if fails or any(s.status == NAO_EXEC for s in self.steps) else "APROVADO"
        else:
            self.verdict = "COM FALHAS" if fails else "CONCLUÍDO"
        self._check_firmware()
        self.on_change()

    def _check_firmware(self) -> None:
        a, b = self.data.get("firmware_v_num", ""), self.data.get("firmware_partida", "")
        if a and b and a != b:
            self.data["firmware_aviso"] = (f"versão lida com V (v{a}) diferente da mensagem de "
                                           f"partida (v{b})")

    # ------------------------------------------------------------ resumo
    def failures(self) -> list[Step]:
        return [s for s in self.steps if s.status in (FALHA, AVISO)]

    def config(self, grupo: str) -> dict[str, str]:
        return {s.comando: (s.obtido if s.status == OK else f"({s.status.lower()}: {s.obtido or s.detalhe})")
                for s in self.steps if s.grupo == grupo and s.chave in dict(INITIAL_QUERIES)}
