"""Ponto de entrada: `python -m commbench` ou o executável instalado."""

import argparse
import sys

from commbench import APP_NAME, __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="commbench", description=f"{APP_NAME} {__version__}")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("project", nargs="?", help="arquivo de projeto .cbp (Fase 2)")
    parser.add_argument("--selftest", action="store_true",
                        help="abre a janela, testa envio/recepção em loopback e fecha (usado no build)")
    args = parser.parse_args(argv)

    from commbench.gui.app import run_gui

    return run_gui(project_path=args.project, selftest=args.selftest)


if __name__ == "__main__":
    sys.exit(main())
