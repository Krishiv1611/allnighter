; Turns the folder that build.py prepared into one setup file. It installs for the current person only, so it needs no admin rights.
; build.py calls it with /DVersion, /DSource and /DOutput.

[Setup]
AppId={{B2B0C9B4-3B0E-4E0C-9A52-5D6A1E0F7A21}
AppName=Allnighter
AppVersion={#Version}
AppPublisher=The Allnighter team
AppPublisherURL=https://github.com/Krishiv1611/allnighter
DefaultDirName={localappdata}\Programs\Allnighter
PrivilegesRequired=lowest
; Always the same folder, because an update replaces {app}\python completely.
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
ChangesEnvironment=yes
; desktop.py holds this name while it runs. Setup can't close it by itself, and its agents may be working.
AppMutex=Allnighter
WizardStyle=modern
SetupIconFile=allnighter.ico
UninstallDisplayIcon={app}\allnighter.ico
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
OutputDir={#Output}
OutputBaseFilename=Allnighter-Setup-{#Version}

[Tasks]
Name: desktopicon; Description: "Put Allnighter on the desktop"

[Registry]
; Allnighter registers its name when it shows its first reminder. Only the uninstaller touches it here.
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\Allnighter"; Flags: dontcreatekey uninsdeletekey

[InstallDelete]
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "allnighter.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Allnighter"; Filename: "{app}\python\pythonw.exe"; Parameters: "-P -m allnighter.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\allnighter.ico"; Comment: "From a hackathon's web page to a finished project"
Name: "{autodesktop}\Allnighter"; Filename: "{app}\python\pythonw.exe"; Parameters: "-P -m allnighter.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\allnighter.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-P -m allnighter.desktop"; WorkingDir: "{app}"; Description: "Open Allnighter now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Agents must not call a program that is gone.
Filename: "{app}\python\python.exe"; Parameters: "-P -m allnighter.desktop --remove"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; RunOnceId: "disconnect"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"

[Code]
// Agents and terminals must find the command "allnighter". Only its own folder is added, because the one
// with our Python would replace the person's own Python.
procedure ChangePath(Add: Boolean);
var
  Path, Ours: String;
  Place: Integer;
begin
  Ours := ExpandConstant('{app}\bin');
  Path := '';
  if RegValueExists(HKCU, 'Environment', 'Path') and not RegQueryStringValue(HKCU, 'Environment', 'Path', Path) then
    exit; // we can't read it, so we don't write it
  Place := Pos(';' + Lowercase(Ours) + ';', ';' + Lowercase(Path) + ';');
  if Add and (Place = 0) then
  begin
    if (Path <> '') and (Path[Length(Path)] <> ';') then
      Path := Path + ';';
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Path + Ours);
  end;
  if (not Add) and (Place > 0) then
  begin
    Path := ';' + Path + ';';
    Delete(Path, Place, Length(Ours) + 1);
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Copy(Path, 2, Length(Path) - 2));
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    ChangePath(True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    ChangePath(False);
end;
