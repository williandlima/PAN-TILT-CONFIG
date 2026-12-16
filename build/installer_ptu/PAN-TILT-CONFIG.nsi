; Instalador do PAN-TILT CONFIG — NSIS 3 (Modern UI 2)
; Não compile à mão: use  python build/installer_ptu/make_installer.py
; Defines que o script recebe: VERSION, VERSION4, SRCDIR, ASSETDIR, OUTFILE

Unicode true
Target amd64-unicode
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ManifestDPIAware true
RequestExecutionLevel admin

!define APPNAME   "PAN-TILT CONFIG"
!define APPKEY    "PanTiltConfig"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPKEY}"
!define APPEXE    "runtime\PAN-TILT CONFIG.exe"
!define DOCNAME   "Procedimento de configuracao e teste (PTC).pdf"

Name "${APPNAME} ${VERSION}"
Caption "Instalação do ${APPNAME} ${VERSION}"
BrandingText "${APPNAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$PROGRAMFILES64\${APPNAME}"
InstallDirRegKey HKLM "${UNINSTKEY}" "InstallLocation"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${VERSION4}"
VIAddVersionKey /LANG=1046 "ProductName"     "${APPNAME}"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador do ${APPNAME}"
VIAddVersionKey /LANG=1046 "FileVersion"     "${VERSION}"
VIAddVersionKey /LANG=1046 "ProductVersion"  "${VERSION}"
VIAddVersionKey /LANG=1046 "CompanyName"     "${APPNAME}"
VIAddVersionKey /LANG=1046 "LegalCopyright"  "${APPNAME}"

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"

; ---- aparência (azul-marinho e laranja) ----
!define MUI_ICON   "${ASSETDIR}\pantiltconfig.ico"
!define MUI_UNICON "${ASSETDIR}\pantiltconfig.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${ASSETDIR}\welcome.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${ASSETDIR}\welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${ASSETDIR}\header.bmp"
!define MUI_HEADERIMAGE_BITMAP_STRETCH AspectFitHeight
!define MUI_HEADERIMAGE_UNBITMAP "${ASSETDIR}\header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP_STRETCH AspectFitHeight
!define MUI_ABORTWARNING
!define MUI_UNABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC

; ---- páginas ----
!define MUI_WELCOMEPAGE_TITLE "Bem-vindo à instalação do ${APPNAME} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Este assistente instala o ${APPNAME}, programa de configuração e teste do pan-tilt FLIR PTU-D300E.$\r$\n$\r$\nAntes de continuar, feche o ${APPNAME} se ele estiver aberto.$\r$\n$\r$\nSe uma versão anterior estiver instalada, ela será substituída. A senha da engenharia e as preferências do operador são mantidas.$\r$\n$\r$\nClique em Próximo para continuar."
!insertmacro MUI_PAGE_WELCOME
!define MUI_LICENSEPAGE_RADIOBUTTONS
!insertmacro MUI_PAGE_LICENSE "${ASSETDIR}\licenca.rtf"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Instalação concluída"
!define MUI_FINISHPAGE_TEXT "O ${APPNAME} ${VERSION} foi instalado.$\r$\n$\r$\nO atalho está no menu Iniciar (pasta ${APPNAME}) e, se escolhido, na Área de Trabalho."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o ${APPNAME} agora"
!define MUI_FINISHPAGE_RUN_FUNCTION RunApp
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Abrir o procedimento de configuração e teste (PDF)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenDoc
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "PortugueseBR"

; ---- componentes ----
Section "${APPNAME} (obrigatório)" SecApp
  SectionIn RO
  SetShellVarContext all
  SetOutPath "$INSTDIR"
  File /r /x "*.bat" /x "LEIA-ME.txt" /x "__pycache__" "${SRCDIR}\*.*"
  File "${ASSETDIR}\pantiltconfig.ico"
  File "/oname=Verificar instalacao.bat" "${ASSETDIR}\verificar.bat"
  SetOutPath "$INSTDIR\runtime"
  File "${ASSETDIR}\PAN-TILT CONFIG.exe"

  DetailPrint "Preparando o programa para abrir mais rápido..."
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -I -m compileall -q -j 0 "$INSTDIR\runtime\Lib"'
  Pop $0

  ; menu Iniciar
  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  SetOutPath "$INSTDIR"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\${APPEXE}" "" "$INSTDIR\pantiltconfig.ico" 0 SW_SHOWNORMAL "" "Configuração e teste do FLIR PTU-D300E"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Verificar instalação.lnk" "$INSTDIR\Verificar instalacao.bat" "" "$INSTDIR\pantiltconfig.ico" 0
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Desinstalar ${APPNAME}.lnk" "$INSTDIR\Desinstalar.exe"

  ; desinstalador e "Aplicativos instalados"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  WriteRegStr   HKLM "${UNINSTKEY}" "DisplayName"     "${APPNAME}"
  WriteRegStr   HKLM "${UNINSTKEY}" "DisplayVersion"  "${VERSION}"
  WriteRegStr   HKLM "${UNINSTKEY}" "Publisher"       "${APPNAME}"
  WriteRegStr   HKLM "${UNINSTKEY}" "DisplayIcon"     "$INSTDIR\pantiltconfig.ico"
  WriteRegStr   HKLM "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr   HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr   HKLM "${UNINSTKEY}" "QuietUninstallString" '"$INSTDIR\Desinstalar.exe" /S'
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKLM "${UNINSTKEY}" "EstimatedSize" "$0"
SectionEnd

Section "Procedimento de configuração e teste (PDF)" SecDoc
  SetShellVarContext all
  SetOutPath "$INSTDIR\docs"
  File "/oname=${DOCNAME}" "${ASSETDIR}\procedimento.pdf"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Procedimento de configuração e teste.lnk" "$INSTDIR\docs\${DOCNAME}"
SectionEnd

Section "Atalho na Área de Trabalho" SecDesk
  SetShellVarContext all
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${APPEXE}" "" "$INSTDIR\pantiltconfig.ico" 0 SW_SHOWNORMAL "" "Configuração e teste do FLIR PTU-D300E"
SectionEnd

Section /o "Abrir projetos .ptcfg com o ${APPNAME} (engenharia)" SecAssoc
  WriteRegStr HKLM "Software\Classes\.ptcfg" "" "${APPKEY}.Projeto"
  WriteRegStr HKLM "Software\Classes\${APPKEY}.Projeto" "" "Projeto do ${APPNAME}"
  WriteRegStr HKLM "Software\Classes\${APPKEY}.Projeto\DefaultIcon" "" "$INSTDIR\pantiltconfig.ico"
  WriteRegStr HKLM "Software\Classes\${APPKEY}.Projeto\shell\open\command" "" '"$INSTDIR\${APPEXE}" "%1"'
  WriteRegDWORD HKLM "${UNINSTKEY}" "Associacao" 1
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecApp}   "O programa e tudo o que ele precisa para rodar (não depende de Python instalado)."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDoc}   "O procedimento PTC em PDF, com atalho no menu Iniciar."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesk}  "Cria o atalho do ${APPNAME} na Área de Trabalho de todos os usuários."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAssoc} "Duplo clique num arquivo .ptcfg abre o projeto. Projetos só abrem no modo engenharia."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ---- funções ----
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "O ${APPNAME} precisa do Windows 64 bits."
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "O ${APPNAME} precisa do Windows 10 ou mais novo."
    Abort
  ${EndIf}
  SetRegView 64
  ; versão anterior: desinstala em silêncio antes de instalar esta
  ReadRegStr $R0 HKLM "${UNINSTKEY}" "UninstallString"
  ReadRegStr $R1 HKLM "${UNINSTKEY}" "DisplayVersion"
  ReadRegStr $R2 HKLM "${UNINSTKEY}" "InstallLocation"
  ${If} $R0 != ""
    IfSilent +3
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "O ${APPNAME} $R1 está instalado e será substituído pela versão ${VERSION}.$\r$\n$\r$\nFeche o ${APPNAME} antes de continuar." IDOK +2
    Abort
    ExecWait '$R0 /S _?=$R2'
    Delete "$R2\Desinstalar.exe"
    RMDir "$R2"
  ${EndIf}
FunctionEnd

Function RunApp
  ; abre sem privilégio de administrador (como o usuário que fez login)
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\${APPEXE}"'
FunctionEnd

Function OpenDoc
  ${If} ${FileExists} "$INSTDIR\docs\${DOCNAME}"
    ExecShell "open" "$INSTDIR\docs\${DOCNAME}"
  ${EndIf}
FunctionEnd

Function un.onInit
  SetRegView 64
FunctionEnd

Section "Uninstall"
  SetShellVarContext all
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APPNAME}"
  ReadRegDWORD $0 HKLM "${UNINSTKEY}" "Associacao"
  ${If} $0 == 1
    DeleteRegKey HKLM "Software\Classes\.ptcfg"
    DeleteRegKey HKLM "Software\Classes\${APPKEY}.Projeto"
    System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  ${EndIf}
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\docs"
  Delete "$INSTDIR\pantiltconfig.ico"
  Delete "$INSTDIR\Verificar instalacao.bat"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${UNINSTKEY}"
  ; a senha da engenharia e as preferências (HKCU\Software\PanTiltConfig) e os
  ; projetos, logs e folhas em Documentos ficam: são do usuário, não do programa
SectionEnd
