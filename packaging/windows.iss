[Setup]
AppId=ShortsKitStudio
AppName=ShortsKit Studio
AppVersion=0.2.0
AppPublisher=ShortsKit contributors
AppPublisherURL=https://github.com/kadenlipin13-cmyk/shortskit
DefaultDirName={localappdata}\Programs\ShortsKit Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
UninstallDisplayIcon={app}\ShortsKit Studio.exe
OutputDir=..\artifacts
OutputBaseFilename=ShortsKit-Studio-0.2.0-Windows-x64
InfoBeforeFile=windows.txt

[Files]
Source: "..\dist\ShortsKit Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ShortsKit Studio"; Filename: "{app}\ShortsKit Studio.exe"

[Run]
Filename: "{app}\ShortsKit Studio.exe"; Description: "Start ShortsKit Studio"; Flags: nowait postinstall skipifsilent
