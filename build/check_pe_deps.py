"""Confere, sem Windows, se toda DLL/PYD da pasta portátil acha as DLLs que importa.

Uma dependência que não está na pasta tem de ser DLL do próprio Windows
(KERNEL32, USER32, api-ms-win-*...). Se faltar alguma, o programa não abre
no Windows — e daqui (Linux, Wine quebrado) não daria para ver.

    python build/check_pe_deps.py build/work/PAN-TILT-CONFIG
"""

import sys
from pathlib import Path

import pefile

SYSTEM = {"kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll", "ole32.dll",
          "oleaut32.dll", "ws2_32.dll", "comdlg32.dll", "winmm.dll", "imm32.dll", "uxtheme.dll",
          "dwmapi.dll", "version.dll", "netapi32.dll", "userenv.dll", "shlwapi.dll",
          "setupapi.dll", "dwrite.dll", "d3d11.dll", "d3d9.dll", "d3d12.dll", "dxgi.dll",
          "dcomp.dll", "d2d1.dll", "authz.dll", "mpr.dll", "ntdll.dll", "crypt32.dll",
          "bcrypt.dll", "secur32.dll", "rpcrt4.dll", "wtsapi32.dll", "comctl32.dll",
          "cfgmgr32.dll", "iphlpapi.dll", "dnsapi.dll", "winhttp.dll", "opengl32.dll",
          "shcore.dll", "msimg32.dll", "wininet.dll", "dbghelp.dll", "propsys.dll",
          "runtimeobject.dll", "combase.dll", "d3dcompiler_47.dll", "usp10.dll", "sspicli.dll",
          "api-ms-win-core-synch-l1-2-0.dll", "oleacc.dll", "winspool.drv", "mswsock.dll",
          "psapi.dll", "powrprof.dll", "hid.dll", "dxva2.dll", "mf.dll", "mfplat.dll",
          # do Windows também: o Qt 6 usa o ICU do sistema (Windows 10 1903+), e o wheel
          # do PySide6 não traz icuuc.dll; os outros são do Windows desde o 7/8
          "icuuc.dll", "uiautomationcore.dll", "cabinet.dll", "msi.dll"}


def main(root: Path) -> int:
    files = [f for f in root.rglob("*") if f.suffix.lower() in (".dll", ".pyd", ".exe")]
    present = {f.name.lower() for f in files}
    missing = 0
    for f in files:
        pe = pefile.PE(str(f), fast_load=True)
        # importações normais E as de carga atrasada (delay-load): uma DLL atrasada
        # que falte só quebra na primeira chamada, já no Windows do usuário.
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                                               pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        for imp in [*getattr(pe, "DIRECTORY_ENTRY_IMPORT", []), *getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])]:
            dll = imp.dll.decode().lower()
            if dll in present or dll in SYSTEM or dll.startswith(("api-ms-win-", "ext-ms-")):
                continue
            print(f"FALTA {dll}  (pedida por {f.relative_to(root)})")
            missing += 1
    print(f"{len(files)} binários conferidos, {missing} dependências faltando")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
