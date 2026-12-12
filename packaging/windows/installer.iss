; Inno Setup script for Multi-Platform Publisher (Windows).
; Built in CI (.github/workflows/release.yml) with:
;   iscc /DAppVersion=<version> packaging\windows\installer.iss
; Expects the Flutter release build at
;   app\build\windows\x64\runner\Release\
; The installer is unsigned; Windows SmartScreen may warn on first run.

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif

#define AppName "Multi-Platform Publisher"
#define AppExe "multi_platform_publisher.exe"
#define ReleaseDir "..\..\app\build\windows\x64\runner\Release"

[Setup]
AppId={{8F3A2C41-6B7D-4E52-9A10-0EF151000001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Multi-Platform Publisher
DefaultDirName={autopf}\Multi-Platform Publisher
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=Multi-Platform-Publisher-{#AppVersion}-windows-setup
SetupIconFile=..\..\app\windows\runner\resources\app_icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#ReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
