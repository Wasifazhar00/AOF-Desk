#define AppName "AOF Desk"
#define AppVersion "0.2.0"
#define Publisher "AOF Desk"
#define ExeName "AOF-Desk.exe"

[Setup]
AppId={{D80D48D4-4A4D-4A51-A9EA-0F0000000002}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
DefaultDirName={autopf}\AOF Desk
DefaultGroupName=AOF Desk
OutputDir=..\dist\installer
OutputBaseFilename=AOF-Desk-Setup-x64
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#ExeName}

[Files]
Source: "..\dist\AOF-Desk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AOF Desk"; Filename: "{app}\{#ExeName}"
Name: "{autodesktop}\AOF Desk"; Filename: "{app}\{#ExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Run]
Filename: "{app}\{#ExeName}"; Description: "Launch AOF Desk"; Flags: postinstall nowait skipifsilent
