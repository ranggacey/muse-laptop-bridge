; Muse Laptop Bridge - Inno Setup installer
; Build the app first:  scripts\windows\Build-Installer.ps1
; Then compile this file with Inno Setup 6 (ISCC.exe).

#define AppName "Muse Laptop Bridge"
#define AppVersion "1.7.0"
#define AppPublisher "Rangga Figo Hidayat"
#define AppExe "MuseLaptopBridge.exe"

[Setup]
AppId={{8F3B2E4A-6C1D-4E5F-9A2B-1C3D5E7F9A0B}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=MuseLaptopBridge-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start automatically when I sign in"; GroupDescription: "Startup:"

[Files]
Source: "..\dist\MuseLaptopBridge\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Token and audit log live in %LOCALAPPDATA%\MuseLaptopBridge and are kept
; on purpose, so reinstalling does not rotate the token Muse already has.
Type: filesandordirs; Name: "{app}"
