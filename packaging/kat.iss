; Inno Setup script for the Windows installer. Built by the Release workflow:
;   iscc /DMyAppVersion=1.5.0 packaging\kat.iss
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "KAT Task Tracker"
#define MyAppExe "KAT Task Tracker.exe"

[Setup]
AppId={{6D1F3E7A-4B2C-4E8A-9C51-3A7B2D9E0F44}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=jepa4tech
AppPublisherURL=https://github.com/jepa4tech/kat-task-tracker
; Per-user install: no admin prompt, and Kat can update itself later.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
SetupIconFile=..\assets\kat_icon.ico
OutputDir=..\dist
OutputBaseFilename=KAT-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; Remove the previous version's program files before copying the new ones (user data lives elsewhere).
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\{#MyAppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallDelete]
; Files added by in-app updates are removed too (user data lives elsewhere and is kept).
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}.update-backup"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Open {#MyAppName}"; Flags: nowait postinstall skipifsilent

; Tasks, meetings and Intoy's memory are stored in %LOCALAPPDATA%\KAT Task Tracker and are
; deliberately NOT removed on uninstall.
