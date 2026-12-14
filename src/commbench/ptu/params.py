"""Parâmetros configuráveis do PTU-D300E (comandos ASCII DPCL da FLIR).

Proveniência (mesma marcação de docs/PROTOCOL.md do PAN-TILT-SIMULATOR):
  ✅ comando confirmado em driver que fala com PTU real ou em página do manual
  🟡 nomenclatura da família DPCL, sem confirmação byte a byte

As consultas de modo (L, C, F, E, PH, PM) respondem com texto livre cujo
formato exato no equipamento real não foi confirmado. Por isso a leitura guarda
SEMPRE a resposta crua, e a interpretação por palavra-chave é só uma ajuda: se
não reconhecer, o campo fica sem valor e a resposta crua fica visível.
"""

import re
from dataclasses import dataclass, field

_NUM = re.compile(r"[-+]?\d+")


@dataclass(frozen=True)
class Param:
    key: str                 # identificador no arquivo (= comando de consulta)
    label: str
    group: str
    kind: str                # "int" | "choice" | "readonly"
    unit: str = ""
    set_prefix: str = ""     # comando de escrita sem o valor (default = key)
    choices: dict[str, str] = field(default_factory=dict)   # letra -> descrição
    keywords: dict[str, str] = field(default_factory=dict)  # palavra na resposta -> letra
    confirmed: bool = True
    tip: str = ""
    angle: bool = False      # valor em contagens de POSIÇÃO (converte para graus)
    rate: bool = False       # valor em contagens/s (converte para °/s)

    @property
    def mark(self) -> str:
        return "✅" if self.confirmed else "🟡"

    def set_command(self, value) -> str:
        return f"{self.set_prefix or self.key}{value}"


_POWER_HOLD = {"O": "Desligada", "L": "Baixa", "R": "Normal"}
_POWER_MOVE = {"L": "Baixa", "R": "Normal", "H": "Alta"}
_KW_HOLD = {"off": "O", "low": "L", "reg": "R"}
_KW_MOVE = {"low": "L", "reg": "R", "high": "H"}

# A ORDEM desta lista é a ordem de envio: limites de velocidade antes da
# velocidade desejada (PS não pode passar de PU), valores de limite de curso
# antes de ligar o modo que os usa (LU).
PARAMS: list[Param] = [
    # ---- velocidade
    Param("PL", "Pan · vel. mínima", "Velocidade", "int", "cont./s", confirmed=False, rate=True),
    Param("TL", "Tilt · vel. mínima", "Velocidade", "int", "cont./s", confirmed=False, rate=True),
    Param("PU", "Pan · vel. máxima", "Velocidade", "int", "cont./s", rate=True),
    Param("TU", "Tilt · vel. máxima", "Velocidade", "int", "cont./s", rate=True),
    Param("PB", "Pan · vel. base", "Velocidade", "int", "cont./s",
          confirmed=False, rate=True, tip="Velocidade de início da rampa de aceleração."),
    Param("TB", "Tilt · vel. base", "Velocidade", "int", "cont./s",
          confirmed=False, rate=True),
    Param("PA", "Pan · aceleração", "Velocidade", "int", "cont./s²", confirmed=False, rate=True),
    Param("TA", "Tilt · aceleração", "Velocidade", "int", "cont./s²", confirmed=False, rate=True),
    Param("PS", "Pan · velocidade", "Velocidade", "int", "cont./s", rate=True,
          tip="Velocidade dos movimentos de posição (PP). Não pode passar de PU."),
    Param("TS", "Tilt · velocidade", "Velocidade", "int", "cont./s", rate=True,
          tip="Velocidade dos movimentos de posição (TP). Não pode passar de TU."),
    # ---- limites de curso
    Param("PNU", "Pan · mín. usuário", "Limites de curso", "int", "cont.", angle=True,
          tip="Limite mínimo de curso de usuário (vale com o modo LU)."),
    Param("PXU", "Pan · máx. usuário", "Limites de curso", "int", "cont.", angle=True),
    Param("TNU", "Tilt · mín. usuário", "Limites de curso", "int", "cont.", angle=True),
    Param("TXU", "Tilt · máx. usuário", "Limites de curso", "int", "cont.", angle=True),
    Param("L", "Modo dos limites", "Limites de curso", "choice",
          choices={"E": "Fábrica (LE)", "U": "Usuário (LU)", "D": "Desligados (LD)"},
          keywords={"user": "U", "disab": "D", "factory": "E", "enab": "E"},
          tip="LU usa os limites de usuário acima. LD desliga os limites: o eixo pode ir ao batente."),
    Param("PN", "Pan · mín. vigente", "Limites de curso", "readonly", "cont.", angle=True),
    Param("PX", "Pan · máx. vigente", "Limites de curso", "readonly", "cont.", angle=True),
    Param("TN", "Tilt · mín. vigente", "Limites de curso", "readonly", "cont.", angle=True),
    Param("TX", "Tilt · máx. vigente", "Limites de curso", "readonly", "cont.", angle=True),
    # ---- operação
    Param("C", "Modo de controle", "Operação", "choice",
          choices={"I": "Posição (CI)", "V": "Velocidade contínua (CV)"},
          keywords={"veloc": "V", "posit": "I", "indep": "I"}),
    Param("F", "Respostas", "Operação", "choice",
          choices={"T": "Terso (FT)", "V": "Verboso (FV)"},
          keywords={"terse": "T", "verbose": "V"}),
    Param("E", "Eco", "Operação", "choice",
          choices={"E": "Ligado (EE)", "D": "Desligado (ED)"},
          keywords={"disab": "D", "enab": "E"}),
    Param("PH", "Pan · potência parado", "Operação", "choice", choices=_POWER_HOLD,
          keywords=_KW_HOLD, confirmed=False),
    Param("TH", "Tilt · potência parado", "Operação", "choice", choices=_POWER_HOLD,
          keywords=_KW_HOLD, confirmed=False),
    Param("PM", "Pan · potência movendo", "Operação", "choice", choices=_POWER_MOVE,
          keywords=_KW_MOVE, confirmed=False),
    Param("TM", "Tilt · potência movendo", "Operação", "choice", choices=_POWER_MOVE,
          keywords=_KW_MOVE, confirmed=False),
    # ---- somente leitura (informação)
    Param("PR", "Pan · resolução", "Informação", "readonly", '"/cont.',
          tip="Segundos de arco por contagem. Depende do modelo e do micropasso."),
    Param("TR", "Tilt · resolução", "Informação", "readonly", '"/cont.'),
    Param("V", "Versão", "Informação", "readonly"),
]

BY_KEY = {p.key: p for p in PARAMS}
WRITABLE = [p for p in PARAMS if p.kind != "readonly"]


def parse_reply(param: Param, reply: str):
    """Resposta crua ('* ...') -> valor do parâmetro, ou None se não reconheceu."""
    body = reply.strip().lstrip("*").strip()
    if param.kind == "int":
        nums = _NUM.findall(body)
        return int(nums[-1]) if nums else None
    if param.kind == "choice":
        low = body.lower()
        for word, letter in param.keywords.items():   # ordem importa: "disab" antes de "enab"
            if word in low:
                return letter
        token = body.split()[-1].upper() if body.split() else ""
        return token if token in param.choices else None
    if param.key in ("PR", "TR"):
        m = re.findall(r"[-+]?\d+(?:\.\d+)?", body)
        return float(m[-1]) if m else None
    if param.angle:
        nums = _NUM.findall(body)
        return int(nums[-1]) if nums else None
    return body or None


def describe(param: Param, value) -> str:
    if value is None:
        return ""
    if param.kind == "choice":
        return param.choices.get(str(value), str(value))
    return str(value)
