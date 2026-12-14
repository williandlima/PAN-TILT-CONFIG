"""Gera a versão PORTÁTIL para Windows (zip: descompactar e usar), a partir de qualquer SO.

Não compila nada: junta o Python oficial para Windows (pacote "python" do NuGet,
publicado pela Python Software Foundation), as wheels win_amd64 do PyPI e o código.

Uso:  python build/make_portable.py            -> dist/CommBench-<versão>-portatil-win64.zip
      python build/make_portable.py --ptu      -> dist/PAN-TILT-CONFIG-<versão>-portatil-win64.zip
"""

import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_VERSION = "3.12.8"
WHEELS = ["PySide6_Essentials==6.10.1", "shiboken6==6.10.1", "pyserial==3.5"]

# Itens do PySide6 que um app de widgets não usa (ferramentas, QML, traduções do Qt...)
PRUNE_PYSIDE = ["*.exe", "qml", "translations", "metatypes", "typesystems", "include", "glue",
                "doc", "scripts", "opengl32sw.dll", "Qt6Designer*.dll", "plugins/designer",
                "plugins/qmltooling", "plugins/qmllint", "plugins/sqldrivers"]
PRUNE_RUNTIME = ["include", "libs", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo",
                 "Lib/ensurepip", "tcl", "Scripts"]


def rm(base: Path, pattern: str) -> None:
    for p in base.glob(pattern):
        shutil.rmtree(p) if p.is_dir() else p.unlink()


def main() -> None:
    ptu = "--ptu" in sys.argv[1:]
    name = "PAN-TILT-CONFIG" if ptu else "CommBench"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    if ptu:   # o PAN-TILT CONFIG tem versão própria
        import re
        version = re.search(r'APP_VERSION = "([^"]+)"',
                            (ROOT / "src/commbench/ptu/app.py").read_text(encoding="utf-8")).group(1)
    cache = ROOT / "build" / "work" / "portable_cache"
    out = ROOT / "build" / "work" / name
    dist = ROOT / "dist"
    cache.mkdir(parents=True, exist_ok=True)

    nupkg = cache / f"python.{PY_VERSION}.nupkg"
    if not nupkg.exists():
        url = f"https://api.nuget.org/v3-flatcontainer/python/{PY_VERSION}/python.{PY_VERSION}.nupkg"
        print("baixando", url)
        urllib.request.urlretrieve(url, nupkg)
    wheels = cache / "wheels"
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", PY_VERSION.rsplit(".", 1)[0],
                    "--implementation", "cp", "--no-deps", "-d", str(wheels), *WHEELS], check=True)

    if out.exists():
        shutil.rmtree(out)
    runtime = out / "runtime"
    with zipfile.ZipFile(nupkg) as z:
        for info in z.infolist():
            if info.filename.startswith("tools/") and not info.is_dir():
                target = runtime / info.filename[len("tools/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))
    site = runtime / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    for whl in sorted(wheels.glob("*.whl")):
        with zipfile.ZipFile(whl) as z:
            z.extractall(site)
    shutil.copytree(ROOT / "src" / "commbench", site / "commbench",
                    ignore=shutil.ignore_patterns("__pycache__"))
    for pat in PRUNE_PYSIDE:
        rm(site / "PySide6", pat)
    for pat in PRUNE_RUNTIME:
        rm(runtime, pat)

    for f in (ROOT / "build" / ("portable_ptu" if ptu else "portable")).iterdir():
        shutil.copy2(f, out / f.name)
    if not ptu:   # os exemplos usam a sintaxe do CommBench (#dec, %bin, CRC), não a do PAN-TILT CONFIG
        shutil.copytree(ROOT / "examples", out / "exemplos")
    for f in list(out.glob("*.bat")) + list(out.glob("*.txt")) + list((out / "exemplos").glob("*.txt")):
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    dist.mkdir(exist_ok=True)
    zpath = dist / f"{name}-{version}-portatil-win64.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file():
                z.write(f, Path(name) / f.relative_to(out))
    print(f"ok: {zpath} ({zpath.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
