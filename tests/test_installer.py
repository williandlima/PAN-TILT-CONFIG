"""Instalador do PAN-TILT CONFIG: script NSIS, lançador e junção das partes."""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "build/installer_ptu"
spec = importlib.util.spec_from_file_location("make_installer", HERE / "make_installer.py")
mi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mi)


def test_uninstall_never_wipes_the_whole_install_folder():
    # se o usuário instalar em C:\ ou numa pasta com outros arquivos,
    # "RMDir /r $INSTDIR" apagaria tudo: só as pastas do programa podem sair com /r
    nsi = (HERE / "PAN-TILT-CONFIG.nsi").read_text(encoding="utf-8")
    assert 'RMDir /r "$INSTDIR"' not in nsi
    assert 'RMDir "$INSTDIR"' in nsi


def test_launcher_runs_the_ptu_package():
    c = (HERE / "launcher.c").read_text(encoding="utf-8")
    assert 'L"-I"' in c and 'L"commbench.ptu"' in c
    assert (ROOT / "src/commbench/ptu/__main__.py").exists()


def test_join_bat_checks_every_part_and_the_hash():
    sha = hashlib.sha256(b"x").hexdigest()
    bat = mi.JOIN_BAT.format(exe="Setup.exe", n=6, sha=sha)
    assert "set N=6" in bat and sha in bat and "certutil -hashfile" in bat
    assert "Falta a parte" in bat and "copy /b" in bat


def test_license_rtf_escapes_accents():
    r = mi.rtf([("b", "Instalação {ok}")])
    assert r.isascii()
    assert r"Instala\u231?\u227?o \{ok\}" in r


def test_parts_fit_the_4mb_limit():
    assert mi.PART_BYTES + 4096 < 4_000_000      # pedaço + cabeçalho do zip + .bat


def test_installer_has_only_program_and_desktop_shortcut():
    # 0.7.2: o PDF do procedimento e a associação .ptcfg saíram do instalador
    nsi = (HERE / "PAN-TILT-CONFIG.nsi").read_text(encoding="utf-8")
    sections = [l for l in nsi.splitlines() if l.startswith("Section ")]
    assert sections == ['Section "${APPNAME} (obrigatório)" SecApp',
                        'Section "Atalho na Área de Trabalho" SecDesk',
                        'Section "Uninstall"']
    assert "procedimento.pdf" not in nsi and "SHOWREADME" not in nsi
    assert "WriteRegStr HKLM \"Software\\Classes" not in nsi
