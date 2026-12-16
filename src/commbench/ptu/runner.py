"""Procedimento automático: envia um comando, espera a resposta, confere e segue.

Sem Qt, para ser testado sozinho. A janela injeta `send` (envia o texto +
<CR><LF>) e repassa cada linha recebida em `on_line`; um timer chama `poll`
para vencer os tempos de espera.

O enlace do PTU é um comando → uma resposta: a resposta é a primeira linha
que começa com '*' (aceito) ou '!' (erro). O eco do comando e o andamento de
um reset ('!T', '!T!P'...) não são resposta e são ignorados — exceto no passo
do R, que espera justamente o fim do reset (linha terminada em '*').

Os tempos de espera são escolhas DESTE programa, não valores do manual:
RESPONSE_TIMEOUT_S (resposta a um comando), RESET_TIMEOUT_S (R) e
MOVE_TIMEOUT_S (A, fim de um movimento).

Os valores conferidos (resolução, limites, ângulo de teste) foram informados
pela engenharia do produto para a configuração de produção; não vêm do manual.
"""

import re
from dataclasses import dataclass, field
from typing import Callable

from commbench.ptu.dpcl import last_number

# ---------------------------------------------------------------- configuração de produção
TARGET_RESET_SPEED = 500                       # RPS/RTS
NOMINAL_RES_ARCSEC = 42.631579                 # PR/TR exigidos ("/contagem)
RES_DECIMALS = 6                               # a resolução é conferida com 6 casas
LIMITS = (("PN", "Limite mínimo do pan", -14186),
          ("PX", "Limite máximo do pan", 14186),
          ("TN", "Limite mínimo do tilt", -7599),
          ("TX", "Limite máximo do tilt", 2533))
TEST_ANGLE_DEG = 20.0                          # posiciona em +20° e −20° nos dois eixos

RESPONSE_TIMEOUT_S = 5.0      # escolha do programa: sem resposta nesse tempo = falha de comunicação
RESET_TIMEOUT_S = 120.0       # escolha do programa: tempo para o R levar os eixos aos limites e voltar
MOVE_TIMEOUT_S = 60.0         # escolha do programa: tempo para o A (fim do movimento) responder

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
    ("PN", "Limite mínimo do pan"),
    ("PX", "Limite máximo do pan"),
    ("TN", "Limite mínimo do tilt"),
    ("TX", "Limite máximo do tilt"),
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


def find_version(text: str) -> str:
    m = _VERSION.search(text)
    return m.group(1) if m else ""


def counts_for(deg: float, res_arcsec: float = NOMINAL_RES_ARCSEC) -> int:
    """Ângulo (graus) → posição em contagens, com a resolução de produção."""
    return round(deg * 3600.0 / res_arcsec)


def degrees_for(counts: float, res_arcsec: float = NOMINAL_RES_ARCSEC) -> float:
    return counts * res_arcsec / 3600.0


@dataclass
class Step:
    titulo: str
    comando: str
    esperado: str = "*"
    grupo: str = "config"             # "inicial" | "config" | "posicao" | "reset_final" | "check" | "final"
    chave: str = ""                   # onde guardar o valor lido em Sequencer.data
    alvo: float | None = None         # valor numérico que a resposta tem de trazer
    casas: int = 0                    # casas decimais conferidas em `alvo`
    critico: bool = True              # FALHA aqui encerra o procedimento
    aviso: bool = False               # erro aqui vira AVISO (não reprova): só leituras informativas
    espera: str = "resposta"          # "resposta" | "reset" (R) | "movimento" (A)
    mensagem: str = ""                # aviso ao operador enquanto o passo roda
    graus: float | None = None        # ângulo correspondente ao alvo (passos de posição)
    status: str = PENDENTE
    obtido: str = ""
    detalhe: str = ""
    t_ms: float | None = None         # tempo até a resposta

    def confere(self, n: float | None) -> bool:
        if self.alvo is None:
            return True
        return n is not None and abs(n - self.alvo) < 0.5 * 10 ** -self.casas


def reading_steps(grupo: str, with_version: bool) -> list[Step]:
    steps = []
    if with_version:
        steps.append(Step("Ler versão do firmware", "V", "* <versão>", grupo, "firmware_v",
                          critico=False, aviso=True))
    for cmd, desc in INITIAL_QUERIES:
        steps.append(Step(f"Ler {desc.lower()}", cmd, "* <valor>", grupo, cmd, critico=False, aviso=True))
    return steps


MSG_RESET = ("RESET EM ANDAMENTO (R): os eixos vão até os limites de curso e voltam. "
             "Mantenha o curso livre e aguarde.")


def production_steps(target: int = TARGET_RESET_SPEED) -> list[Step]:
    """Procedimento de produção: leitura inicial, configuração de produção
    (DF > DS > RPS > RTS > DS > R), pan e tilt a ±20° (um eixo de cada vez),
    novo reset e checks."""
    t = str(target)
    steps = reading_steps("inicial", with_version=True) + [
        Step("Restaurar configuração de fábrica (DF)", "DF"),
        Step("Gravar no PTU (DS)", "DS"),
        Step("Programar vel. reset do pan", f"RPS{t}"),
        Step("Programar vel. reset do tilt", f"RTS{t}"),
        Step("Gravar no PTU (DS)", "DS"),
        Step("Reset (R)", "R", "fim do reset (*)", espera="reset", mensagem=MSG_RESET),
        Step("Aguardar os eixos pararem (A)", "A", espera="movimento", mensagem=MSG_RESET),
    ]
    # um eixo de cada vez, nos dois sentidos: pan +20°, pan −20°, tilt +20°, tilt −20°
    for axis, nome in (("PP", "pan"), ("TP", "tilt")):
        for deg in (TEST_ANGLE_DEG, -TEST_ANGLE_DEG):
            c = counts_for(deg)
            sig = f"{deg:+.0f}°"
            msg = f"MOVENDO O {nome.upper()} PARA {sig}. Mantenha o curso livre."
            steps += [
                Step(f"Mover {nome} para {sig}", f"{axis}{c}", grupo="posicao", critico=False, mensagem=msg),
                Step("Aguardar fim do movimento (A)", "A", grupo="posicao", critico=False,
                     espera="movimento", mensagem=msg),
                Step(f"Conferir posição do {nome} em {sig}", axis, str(c), "posicao", f"pos_{axis}{sig}",
                     alvo=c, critico=False, graus=deg),
            ]
    # depois dos movimentos, um novo reset: os eixos voltam à referência
    steps += [
        Step("Novo reset (R)", "R", "fim do reset (*)", "reset_final", espera="reset", critico=False,
             mensagem=MSG_RESET),
        Step("Aguardar os eixos pararem (A)", "A", grupo="reset_final", espera="movimento",
             critico=False, mensagem=MSG_RESET),
    ]
    res = f"{NOMINAL_RES_ARCSEC:.{RES_DECIMALS}f}"
    steps += [
        Step("Resolução do pan (\"/contagem)", "PR", res, "check", "chk_PR",
             alvo=NOMINAL_RES_ARCSEC, casas=RES_DECIMALS, critico=False),
        Step("Resolução do tilt (\"/contagem)", "TR", res, "check", "chk_TR",
             alvo=NOMINAL_RES_ARCSEC, casas=RES_DECIMALS, critico=False),
    ]
    steps += [Step(desc, cmd, str(v), "check", f"chk_{cmd}", alvo=v, critico=False)
              for cmd, desc, v in LIMITS]
    steps += [
        Step("Velocidade de reset do pan", "RPS", t, "check", "chk_RPS", alvo=target, critico=False),
        Step("Velocidade de reset do tilt", "RTS", t, "check", "chk_RTS", alvo=target, critico=False),
    ]
    return steps

@dataclass
class Sequencer:
    steps: list[Step]
    send: Callable[[str], bool]
    on_change: Callable[[], None] = lambda: None
    response_timeout_s: float = RESPONSE_TIMEOUT_S
    reset_timeout_s: float = RESET_TIMEOUT_S
    move_timeout_s: float = MOVE_TIMEOUT_S
    data: dict[str, str] = field(default_factory=dict)
    index: int = -1
    state: str = "parado"             # parado | rodando | fim
    verdict: str = ""                 # APROVADO | REPROVADO | INTERROMPIDO | CONCLUÍDO
    prompt: str = ""
    started: float = 0.0
    finished: float = 0.0
    _t0: float = 0.0
    _reset_buf: str = ""

    # ------------------------------------------------------------ controle
    @property
    def running(self) -> bool:
        return self.state == "rodando"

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
        limit = {"reset": self.reset_timeout_s, "movimento": self.move_timeout_s}.get(
            step.espera, self.response_timeout_s)
        if now - self._t0 > limit:
            what = {"reset": f"o reset não terminou em {limit:g} s"
                             + (" (o PTU aceitou o R com '*', mas não mandou o fim do reset '!T!T!P!P*')"
                                if self.data.get("R_aceite") else ""),
                    "movimento": f"o movimento não terminou em {limit:g} s"}.get(
                step.espera, f"sem resposta em {limit:g} s")
            # sem resposta = comunicação perdida: não adianta seguir, nem num passo não crítico
            self._close(step, FALHA, "", what, now, abort=True)

    def on_line(self, text: str, now: float) -> None:
        step = self.current
        if not self.running or step is None:
            return
        s = text.strip()
        if not s or s[0] not in "*!":
            return                                   # eco, texto livre
        if step.espera == "reset" and (_RESET_PROGRESS.match(s) or s == "*"):
            # o andamento do reset pode chegar aos pedaços ('!T', '!T', '!P', '!P',
            # '*'): junta tudo; termina no primeiro '*' que vem DEPOIS de algum
            # '!T'/'!P'. Um '*' antes de qualquer andamento é só o aceite do R.
            if s == "*" and not self._reset_buf:
                self.data["R_aceite"] = s
                return
            self._reset_buf += s
            if s.endswith("*"):
                self._close(step, OK, self._reset_buf, "", now)
            return
        if _RESET_PROGRESS.match(s):
            return                                   # andamento de reset fora do passo do R
        if s.startswith("!"):
            self._close(step, AVISO if step.aviso else FALHA, s, "PTU respondeu com erro", now)
            return
        value = s.lstrip("* ").strip()
        if step.chave:
            self.data[step.chave] = value
        if step.chave == "firmware_v":
            self.data["firmware_v_num"] = find_version(value)
        if not step.confere(last_number(s)):
            self._close(step, FALHA, value or s, f"esperado {step.esperado}", now)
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
        self._reset_buf = ""
        self.state, self.prompt = "rodando", step.mensagem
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
        self.on_change()

    # ------------------------------------------------------------ resumo
    def failures(self) -> list[Step]:
        return [s for s in self.steps if s.status in (FALHA, AVISO)]

    def config(self, grupo: str) -> dict[str, str]:
        return {s.comando: (s.obtido if s.status == OK else f"({s.status.lower()}: {s.obtido or s.detalhe})")
                for s in self.steps if s.grupo == grupo and s.chave in dict(INITIAL_QUERIES)}
