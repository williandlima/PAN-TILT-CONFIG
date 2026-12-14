"""Arquivo de configuração do PAN-TILT CONFIG (.ptcfg, JSON legível).

Os valores ficam em CONTAGENS, a unidade que o PTU usa. Junto vai a
resolução (PR/TR) lida no momento em que o arquivo foi salvo: se o
equipamento estiver em outro micropasso, as mesmas contagens são outro
ângulo, e o programa avisa antes de enviar.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from commbench.ptu.params import BY_KEY, WRITABLE

FORMAT = "pan-tilt-config"
VERSION = 1
EXT = ".ptcfg"

DEFAULT_SEQUENCES = [
    {"name": "Ler posição", "command": "PP TP"},
    {"name": "Ir para zero", "command": "PP0 TP0"},
    {"name": "Parar", "command": "H"},
    {"name": "Aguardar fim do movimento", "command": "A"},
    {"name": "Resolução", "command": "PR TR"},
    {"name": "Limites vigentes", "command": "PN PX TN TX"},
    {"name": "Velocidades", "command": "PS TS PA TA"},
    {"name": "Versão", "command": "V"},
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Profile:
    name: str = "Nova configuração"
    description: str = ""
    values: dict[str, object] = field(default_factory=dict)      # só parâmetros incluídos
    resolution: dict[str, float] | None = None                   # {"pan": 43.2, "tilt": 43.2}
    sequences: list[dict[str, str]] = field(default_factory=lambda: [dict(s) for s in DEFAULT_SEQUENCES])
    created: str = field(default_factory=_now)
    modified: str = field(default_factory=_now)

    def to_json(self) -> str:
        data = {
            "format": FORMAT, "version": VERSION,
            "name": self.name, "description": self.description,
            "created": self.created, "modified": self.modified,
            "resolution_arcsec_per_count": self.resolution,
            "parameters": {k: self.values[k] for k in (p.key for p in WRITABLE) if k in self.values},
            "send_sequences": self.sequences,
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    def save(self, path: str | Path) -> None:
        self.modified = _now()
        Path(path).write_text(self.to_json() + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Profile":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("format") != FORMAT:
            raise ValueError("Este arquivo não é uma configuração do PAN-TILT CONFIG")
        if int(data.get("version", 0)) > VERSION:
            raise ValueError("Arquivo criado por uma versão mais nova do PAN-TILT CONFIG")
        values: dict[str, object] = {}
        for key, val in (data.get("parameters") or {}).items():
            p = BY_KEY.get(key)
            if p is None or p.kind == "readonly":
                continue                      # parâmetro desconhecido: ignora, não quebra
            if p.kind == "int":
                values[key] = int(val)
            elif str(val).upper() in p.choices:
                values[key] = str(val).upper()
            else:
                raise ValueError(f"{key}: opção inválida '{val}'")
        seqs = [{"name": str(s.get("name", "")), "command": str(s.get("command", ""))}
                for s in data.get("send_sequences", []) if s.get("command")]
        return cls(name=data.get("name", Path(path).stem), description=data.get("description", ""),
                   values=values, resolution=data.get("resolution_arcsec_per_count"),
                   sequences=seqs, created=data.get("created", _now()),
                   modified=data.get("modified", _now()))

    def commands(self) -> list[str]:
        """Comandos de escrita, na ordem segura de envio."""
        return [p.set_command(self.values[p.key]) for p in WRITABLE if p.key in self.values]
