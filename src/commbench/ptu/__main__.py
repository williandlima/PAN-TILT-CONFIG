"""CommBench PTU — terminal ASCII simples para o FLIR PTU-D300E.

`python -m commbench.ptu`
"""

import sys


def main() -> int:
    from commbench.ptu.app import run
    return run(selftest="--selftest" in sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
