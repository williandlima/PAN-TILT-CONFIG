"""PAN-TILT CONFIG — configuração e comando do FLIR PTU-D300E.

`python -m commbench.ptu [arquivo.ptcfg] [--selftest]`
"""

import sys


def main() -> int:
    from commbench.ptu.app import run
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    return run(selftest="--selftest" in sys.argv[1:], path=args[0] if args else None)


if __name__ == "__main__":
    sys.exit(main())
