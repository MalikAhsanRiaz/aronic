; ARONIC AI — Inno Setup installer script
; Build order on Windows:
;   1. BUILD-APP.bat          (creates dist\ARONIC.exe via PyInstaller)
;   2. Install Inno Setup 6   (https://jrsoftware.org/isinfo.php)
;   3. Open this file in Inno Setup and press Compile
;      (or:  ISCC.exe installer\ARONIC.iss  from the project folder)
; Output: installer\Output\ARONIC-Setup.exe
; Autostart is an opt-in task, unchecked by default.

#define MyAppName "ARONIC AI"
#define MyAppVersion "4.0.0"
#define MyAppPublisher "Malik Ahsan"
#define MyAppExeName "ARONIC.exe"

[Setup]
AppId={{8F3A2C41-6B7D-4E1A-9C2F-1A2B3C4D5E60}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=ARONIC-Setup
SetupIconFile=..\aronic.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop par shortcut banao"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Laptop on hote hi ARONIC khud khule (sirf agar tum chaho)"; GroupDescription: "Autostart:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "ARONIC AI abhi chalao"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; User settings/memory in %APPDATA%\ARONIC AI are deliberately kept.
Type: files; Name: "{userstartup}\{#MyAppName}.lnk"
