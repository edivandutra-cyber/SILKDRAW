; Instalador Windows (64 bits) do SilkDraw - gerado com Inno Setup.
#ifndef AppVersion
  #define AppVersion "9.9.12"
#endif
#ifndef SourceDir
  #define SourceDir "Z:\home\edivan\silkdraw\build\win-dist\SilkDraw"
#endif
#ifndef OutputDir
  #define OutputDir "Z:\home\edivan\silkdraw\dist-exe"
#endif
#ifndef OutputBaseFilename
  #define OutputBaseFilename "SilkDraw-9.9.12-windows-x64-setup"
#endif

[Setup]
AppId={{6F0D8C5B-2A74-4F6B-9A2D-0C5B7E4F1A65}
AppName=SilkDraw
AppVersion={#AppVersion}
AppVerName=SilkDraw {#AppVersion}
AppPublisher=SilkDraw
AppPublisherURL=https://silkdraw.local
DefaultDirName={autopf}\SilkDraw
DefaultGroupName=SilkDraw
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseFilename}
SetupIconFile=Z:\home\edivan\silkdraw\packaging\silkdraw.ico
UninstallDisplayIcon={app}\SilkDraw.exe
UninstallDisplayName=SilkDraw {#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos adicionais:"; Flags: unchecked

[InstallDelete]
; Remove a pasta interna antiga antes de atualizar para evitar arquivos
; remanescentes de versoes anteriores (modulos/DLLs antigos).
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Z:\home\edivan\silkdraw\README.md"; DestDir: "{app}"; DestName: "LEIAME.md"; Flags: ignoreversion

[Registry]
; Associacao dos arquivos .sdr com o SilkDraw (abrir com duplo clique).
Root: HKCR; Subkey: ".sdr"; ValueType: string; ValueName: ""; ValueData: "SilkDraw.sdr"; Flags: uninsdeletevalue
Root: HKCR; Subkey: ".sdr"; ValueType: string; ValueName: "Content Type"; ValueData: "application/x-silkdraw"; Flags: uninsdeletevalue
Root: HKCR; Subkey: ".sdr"; ValueType: string; ValueName: "PerceivedType"; ValueData: "document"; Flags: uninsdeletevalue
Root: HKCR; Subkey: ".sdr\OpenWithProgids"; ValueType: string; ValueName: "SilkDraw.sdr"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCR; Subkey: "SilkDraw.sdr"; ValueType: string; ValueName: ""; ValueData: "Projeto SilkDraw"; Flags: uninsdeletekey
Root: HKCR; Subkey: "SilkDraw.sdr\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\SilkDraw.exe,0"
Root: HKCR; Subkey: "SilkDraw.sdr\shell"; ValueType: string; ValueName: ""; ValueData: "open"
Root: HKCR; Subkey: "SilkDraw.sdr\shell\open"; ValueType: string; ValueName: ""; ValueData: "Abrir"
Root: HKCR; Subkey: "SilkDraw.sdr\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\SilkDraw.exe"" ""%1"""
; Provedor de miniaturas do Windows Explorer (previa dos arquivos .sdr).
Root: HKCR; Subkey: ".sdr\ShellEx\{{e357fccd-a995-4576-b01f-234630154e96}"; ValueType: string; ValueName: ""; ValueData: "{{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}"; Flags: uninsdeletekey
Root: HKCR; Subkey: "SilkDraw.sdr\ShellEx\{{e357fccd-a995-4576-b01f-234630154e96}"; ValueType: string; ValueName: ""; ValueData: "{{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}"; Flags: uninsdeletekey
Root: HKCR; Subkey: "CLSID\{{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}"; ValueType: string; ValueName: ""; ValueData: "SilkDraw Thumbnail Provider"; Flags: uninsdeletekey
Root: HKCR; Subkey: "CLSID\{{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "{app}\SilkDrawThumb.dll"
Root: HKCR; Subkey: "CLSID\{{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"

[Icons]
Name: "{group}\SilkDraw"; Filename: "{app}\SilkDraw.exe"; WorkingDir: "{app}"; IconFilename: "{app}\SilkDraw.exe"
Name: "{group}\Desinstalar SilkDraw"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SilkDraw"; Filename: "{app}\SilkDraw.exe"; WorkingDir: "{app}"; IconFilename: "{app}\SilkDraw.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SilkDraw.exe"; Description: "Abrir o SilkDraw agora"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
