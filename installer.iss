[Setup]
AppId={{8C4F2A1B-9E3D-4B7A-A1D2-6E5C995A0001}
AppName=GK-995W Studio
AppVersion=1.0.0
AppPublisher=Daniyal Tariq
DefaultDirName={autopf}\GK-995W Studio
DefaultGroupName=GK-995W Studio
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\GK-995W Studio.exe
OutputDir=release
OutputBaseFilename=GK-995W-Studio-Setup-1.0.0
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\GK-995W Studio.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\GK-995W Studio\GK-995W Studio"; Filename: "{app}\GK-995W Studio.exe"
Name: "{autoprograms}\GK-995W Studio\Uninstall GK-995W Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\GK-995W Studio"; Filename: "{app}\GK-995W Studio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GK-995W Studio.exe"; Description: "Launch GK-995W Studio"; Flags: nowait postinstall skipifsilent
