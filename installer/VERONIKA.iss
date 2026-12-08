; VERONIKA AI — per-user installer (PC-only release)
; Build: ISCC.exe installer\VERONIKA.iss

#define AppName "VERONIKA AI"
#define AppVersion "1.0.0"
#define AppPublisher "Swapnil Kumar"
#define AppExeName "VERONIKA.exe"

[Setup]
AppId={{3ACF8DBE-E320-4843-9047-8D600A145F25}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\VERONIKA
DefaultGroupName=VERONIKA AI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\artifacts
OutputBaseFilename=VERONIKA-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile=..\LICENSE
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "..\dist\VERONIKA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\VERONIKA AI"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\VERONIKA AI"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch VERONIKA AI"; Flags: nowait postinstall skipifsilent
