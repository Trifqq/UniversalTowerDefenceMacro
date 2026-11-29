; Inno Setup script: builds one compressed installer (setup .exe) from dist\.
; Build with:  "ISCC.exe" installer\setup.iss   (or run build_installer.bat)

#define MyAppName "Universal Tower Defence Macro"
#define MyAppVersion "1.4.2"
#define MyAppExe "Universal Tower Defence Macro.exe"

[Setup]
AppId={{6E1F2B7A-3C4D-4E5F-9A8B-7C6D5E4F3A21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExe}
OutputDir=..\installer_out
OutputBaseFilename=UniversalTowerDefenceMacro-Setup-{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
; Asks for permission (UAC) before unpacking into Program Files.
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Stop the app if it is still running before its files are removed.
Filename: "{cmd}"; Parameters: "/C taskkill /IM ""{#MyAppExe}"" /F"; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
; Saved macros and settings live in %APPDATA%\UniversalTowerDefenceMacro and are deliberately NOT removed.
Type: filesandordirs; Name: "{app}"

