; Inno Setup script for the Windows installer. Build with:
;   bash scripts/build_windows_installer.sh
; after the PyInstaller build has made dist\Throughline\.
;
; Installs for the current user only (no administrator prompt) into
; %LOCALAPPDATA%\Programs\Throughline, with a Start menu shortcut, an optional
; desktop shortcut and a normal entry in Settings > Apps for uninstalling.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Throughline"
#define AppExe "Throughline.exe"
; Must match WINDOWS_APP_USER_MODEL_ID in src/throughline/branding.py.
#define AppUserModelID "Throughline.Desktop"

[Setup]
; Never change AppId: it is how Windows recognises an upgrade of this app.
AppId={{290633CC-33A0-48A0-A338-1522D6488B62}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
AppPublisherURL=https://github.com/prishakhichadi/teleprompter
AppSupportURL=https://github.com/prishakhichadi/teleprompter/issues
AppUpdatesURL=https://github.com/prishakhichadi/teleprompter/releases
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Close a running copy before replacing its files on upgrade.
CloseApplications=force
RestartApplications=no
WizardStyle=modern
SetupIconFile=..\icons\Throughline.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
OutputDir=..\..\dist
OutputBaseFilename=Throughline-Windows-Setup

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[InstallDelete]
; An upgrade replaces the bundled runtime wholesale, so files a newer build
; dropped don't linger and get loaded by mistake.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\Throughline\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; The speech models (about 300 MB) download again if needed, so uninstalling
; removes them. Settings, decks and reports stay, in case of a reinstall.
Type: filesandordirs; Name: "{localappdata}\Throughline\throughline\Cache"
