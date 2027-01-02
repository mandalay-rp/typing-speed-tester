#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\package\pyinstaller-dist\Typspeed"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef IconFile
  #define IconFile "..\src\typspeed\gui\assets\typspeed.ico"
#endif
#ifndef LicenseFile
  #define LicenseFile "..\LICENSE"
#endif

[Setup]
AppId={{4D9D8E6E-8B67-4B1D-9E5A-2F3E7C6A1B20}
AppName=Typspeed
AppVersion={#AppVersion}
AppVerName=Typspeed {#AppVersion}
AppPublisher=mandalay-rp
AppPublisherURL=https://github.com/mandalay-rp/typing-speed-tester
AppSupportURL=https://github.com/mandalay-rp/typing-speed-tester/issues
AppUpdatesURL=https://github.com/mandalay-rp/typing-speed-tester/releases
VersionInfoVersion={#AppVersion}
VersionInfoCompany=mandalay-rp
VersionInfoDescription=Typspeed desktop GUI installer
VersionInfoProductName=Typspeed
DefaultDirName={autopf}\Typspeed
DefaultGroupName=Typspeed
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Typspeed-{#AppVersion}-windows-x64-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Typspeed.exe
UninstallDisplayName=Typspeed
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile={#LicenseFile}
CloseApplications=yes
RestartApplications=no
ChangesEnvironment=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#LicenseFile}"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Typspeed"; Filename: "{app}\Typspeed.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Typspeed"; Filename: "{app}\Typspeed.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Run]
Filename: "{app}\Typspeed.exe"; Description: "{cm:LaunchProgram,Typspeed}"; Flags: nowait postinstall skipifsilent
