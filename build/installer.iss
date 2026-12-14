; Instalador do CommBench — Inno Setup 6
; Compilar: ISCC.exe /DAppVersion=0.1.0 build\installer.iss
; (o build\build_windows.ps1 faz tudo automaticamente)

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "CommBench"
#define AppExe "CommBench.exe"
#define Publisher "CommBench"

[Setup]
; GUID fixo: identifica o programa para atualizações e desinstalação. NÃO alterar.
AppId={{7E3C2A61-5B0D-4C8F-9A47-2F1D6B8E5C30}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Permite instalar para todos (admin) ou só para o usuário atual (sem admin)
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\installer
OutputBaseFilename=CommBench-Setup-{#AppVersion}
SetupIconFile=..\src\commbench\assets\commbench.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
WizardImageFile=installer_assets\wizard_large_1x.bmp,installer_assets\wizard_large_2x.bmp
WizardSmallImageFile=installer_assets\wizard_small_1x.bmp,installer_assets\wizard_small_2x.bmp
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} — terminal e analisador de comunicação

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assoc"; Description: "Abrir arquivos de projeto .cbp com o {#AppName}"; GroupDescription: "Integração:"

[Files]
Source: "..\dist\CommBench\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} — Exemplos"; Filename: "{app}\examples"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Associação do arquivo de projeto (HKA = HKLM se admin, HKCU se instalação por usuário)
Root: HKA; Subkey: "Software\Classes\.cbp"; ValueType: string; ValueName: ""; ValueData: "CommBench.Project"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\CommBench.Project"; ValueType: string; ValueName: ""; ValueData: "Projeto CommBench"; Flags: uninsdeletekey; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\CommBench.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\CommBench.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assoc

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Preferências do usuário (HKCU\Software\CommBench) e logs em Documentos são mantidos ao desinstalar.
