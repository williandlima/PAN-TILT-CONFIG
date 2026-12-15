"""Arquivo de projeto do PAN-TILT CONFIG (.ptcfg, JSON legível).

Como o .ptp do Docklight: guarda a porta e a lista de sequências de envio.
A "configuração" do PTU É a lista — cada sequência é um comando ASCII com o
valor que se quer (ex.: "RPS500"). Editar a configuração é editar a
sequência; o projeto salvo deixa o ensaio repetível.

Versão 1 (PAN-TILT CONFIG 0.2) guardava uma tabela de parâmetros: ao abrir,
esses valores viram UMA sequência "Configuração importada", na ordem segura
em que a 0.2 os enviava.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

FORMAT = "pan-tilt-config"
VERSION = 2
EXT = ".ptcfg"

# F1–F5 = o procedimento PTC de velocidade de reset, na ordem do documento
# (RTS500, RPS500, conferir RTS, conferir RPS, DS). Depois, o dia a dia.
# '?' = valor digitado na hora do envio.
PROCEDURE_SEQUENCES: list[dict[str, str]] = [
    {"name": "PTC 1 · Vel. reset tilt = 500", "sequence": "RTS500"},
    {"name": "PTC 2 · Vel. reset pan = 500", "sequence": "RPS500"},
    {"name": "PTC 3 · Conferir vel. reset tilt", "sequence": "RTS"},
    {"name": "PTC 4 · Conferir vel. reset pan", "sequence": "RPS"},
    {"name": "PTC 5 · Gravar no PTU (DS)", "sequence": "DS"},
]

DEFAULT_SEQUENCES: list[dict[str, str]] = PROCEDURE_SEQUENCES + [
    {"name": "Versão do firmware", "sequence": "V"},
    {"name": "Ler posição", "sequence": "PP TP"},
    {"name": "Mover pan (contagens)", "sequence": "PP?"},
    {"name": "Mover tilt (contagens)", "sequence": "TP?"},
    {"name": "Ir para zero", "sequence": "PP0 TP0"},
    {"name": "Parar", "sequence": "H"},
    {"name": "Vel. de reset pan", "sequence": "RPS?"},
    {"name": "Vel. de reset tilt", "sequence": "RTS?"},
    {"name": "Ler velocidade", "sequence": "PS TS"},
    {"name": "Velocidade pan", "sequence": "PS?"},
    {"name": "Velocidade tilt", "sequence": "TS?"},
    {"name": "Ler limites", "sequence": "PN PX TN TX"},
    {"name": "Limites usuário pan (mín máx)", "sequence": "PNU? PXU?"},
    {"name": "Limites usuário tilt (mín máx)", "sequence": "TNU? TXU?"},
    {"name": "Usar limites de usuário", "sequence": "LU"},
    {"name": "Usar limites de fábrica", "sequence": "LE"},
    {"name": "Resolução (\"/contagem)", "sequence": "PR TR"},
    {"name": "Reset", "sequence": "R"},
]

# Ordem de envio da 0.2 (limites de velocidade antes da velocidade, valores
# de limite antes do modo LU) — usada só para importar arquivos v1.
_V1_ORDER = ["PL", "TL", "PU", "TU", "PB", "TB", "PA", "TA", "PS", "TS",
             "PNU", "PXU", "TNU", "TXU", "L", "C", "F", "E", "PH", "TH", "PM", "TM"]


@dataclass
class Project:
    sequences: list[dict[str, str]] = field(
        default_factory=lambda: [dict(s) for s in DEFAULT_SEQUENCES])
    port: str = ""
    baud: int = 9600

    def to_json(self) -> str:
        return json.dumps({"format": FORMAT, "version": VERSION,
                           "port": self.port, "baud": self.baud,
                           "send_sequences": self.sequences},
                          ensure_ascii=False, indent=2)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json() + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError("Este arquivo não é um projeto do PAN-TILT CONFIG")
        try:
            version = int(data.get("version", 0))
        except (TypeError, ValueError):
            raise ValueError("Arquivo de projeto danificado (versão inválida)") from None
        if version > VERSION:
            raise ValueError("Arquivo criado por uma versão mais nova do PAN-TILT CONFIG")
        raw = data.get("send_sequences", [])
        params = data.get("parameters") or {}
        if not isinstance(raw, list) or not all(isinstance(s, dict) for s in raw) \
                or not isinstance(params, dict):
            raise ValueError("Arquivo de projeto danificado (lista de sequências inválida)")
        seqs = []
        for s in raw:
            text = str(s.get("sequence", s.get("command", ""))).strip()   # v1 usava "command"
            if text:
                seqs.append({"name": str(s.get("name", "")), "sequence": text})
        if version < 2:
            cmds = [f"{k}{params[k]}" for k in _V1_ORDER if k in params]
            if cmds:
                seqs.insert(0, {"name": "Configuração importada", "sequence": " ".join(cmds)})
        try:
            baud = int(data.get("baud", 9600) or 9600)
        except (TypeError, ValueError):
            raise ValueError("Arquivo de projeto danificado (baud inválido)") from None
        return cls(sequences=seqs, port=str(data.get("port", "")), baud=baud)
