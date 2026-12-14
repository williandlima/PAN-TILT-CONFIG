# -*- mode: python ; coding: utf-8 -*-
# PyInstaller — gera dist/CommBench/ (modo onedir: abre rápido, menos alarmes de antivírus)
# Uso: pyinstaller build/commbench.spec --noconfirm --distpath dist --workpath build/work

from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

# Módulos Qt que o programa não usa: deixar de fora reduz muito o instalador
EXCLUDES = [
    "tkinter", "unittest", "pydoc_data", "test",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.Qt3DCore", "PySide6.Qt3DRender",
    "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DExtras", "PySide6.Qt3DAnimation",
    "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQuickWidgets", "PySide6.QtQml",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtLocation", "PySide6.QtPositioning", "PySide6.QtSensors", "PySide6.QtBluetooth",
    "PySide6.QtNfc", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvgWidgets", "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtStateMachine",
    "PySide6.QtHttpServer", "PySide6.QtNetworkAuth", "PySide6.QtSerialBus", "PySide6.QtSerialPort",
]

a = Analysis(
    [str(ROOT / "build" / "launcher.py")],
    pathex=[str(SRC)],
    datas=[(str(SRC / "commbench" / "assets"), "commbench/assets")],
    hiddenimports=["serial.tools.list_ports_windows", "serial.urlhandler.protocol_loop"],
    excludes=EXCLUDES,
    noarchive=False,
)
# Plugins do Qt arrastam bibliotecas que um app de widgets não usa. Remove-as.
DROP = ("Qt6Quick", "Qt6Qml", "Qt6VirtualKeyboard", "Qt6Pdf", "qtvirtualkeyboard", "qpdf",
        "opengl32sw", "Qt6Wayland", "Qt6WlShell", "Qt6EglFS", "wayland", "eglfs",
        "PySide6/translations", "PySide6\\translations", "PySide6/Qt/translations",
        "PySide6\\Qt\\translations", "qtwebengine", "libgtk-3",
        "libgdk-3", "platformthemes")


def _keep(entry):
    dest = entry[0].replace("\\", "/")
    return not any(k.replace("\\", "/") in dest for k in DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CommBench",
    icon=str(SRC / "commbench" / "assets" / "commbench.ico"),
    version=str(ROOT / "build" / "work" / "version_info.txt") if (ROOT / "build" / "work" / "version_info.txt").exists() else None,
    console=False,          # aplicativo de janela (sem console preto)
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CommBench")
