#define AppName "MuluhYouTubeDownloader"
#define AppVersion ReadIni(SourcePath + "..\app\version.ini", "app", "version", "")
#define AppExe "MuluhYouTubeDownloader.exe"
#define AppURL "https://github.com/FronterGit/MuluhYouTubeDownloader"
#ifndef AppBinary
  #define AppBinary "..\dist\MuluhYouTubeDownloader.exe"
#endif
#ifndef InstallId
  #define InstallId "FronterGit.MuluhYouTubeDownloader"
#endif
#ifndef ShortcutName
  #define ShortcutName AppName
#endif

[Setup]
AppId={#InstallId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=FronterGit
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
MinVersion=10.0
SetupArchitecture=x64
ArchitecturesInstallIn64BitMode=x64compatible
SetupMutex={#InstallId}.Setup
RestartApplications=no
OutputDir=..\dist\installer
OutputBaseFilename=MuluhYouTubeDownloader-Setup
Compression=lzma2
SolidCompression=yes
SetupIconFile=..\app\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
VersionInfoVersion={#AppVersion}.0
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
WizardStyle=modern light hidebevels
WizardBackColor=white
WizardImageBackColor=white
WizardImageFile=art\welcome.png
WizardSmallImageBackColor=white
WizardSmallImageFile=art\small.png

[Messages]
WelcomeLabel1=Install [name]
WelcomeLabel2=Choose where to install the app, where to save downloads, and which shortcuts to add.%n%nYou can change your download folder later in the app.
WizardSelectTasks=Shortcuts
SelectTasksDesc=Choose where to add a shortcut.
SelectTasksLabel2=You can select either option or both.

[Tasks]
Name: "startmenu"; Description: "Add a Start menu shortcut"
Name: "desktop"; Description: "Add a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#AppBinary}"; DestDir: "{app}"; DestName: "{#AppExe}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#ShortcutName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: startmenu
Name: "{userdesktop}\{#ShortcutName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktop

[Run]
Filename: "{app}\{#AppExe}"; Description: "Run {#AppName}"; Flags: postinstall nowait skipifsilent unchecked
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent; Check: IsAutomaticUpdate

[Code]
var
  DownloadPage: TInputDirWizardPage;

function MoveFileEx(const ExistingFile, NewFile: String; Flags: Cardinal): Boolean;
  external 'MoveFileExW@kernel32.dll stdcall';
function OpenProcess(Access: Cardinal; Inherit: Boolean; ProcessId: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Process: THandle; Milliseconds: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function IsAutomaticUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:AUTOUPDATE|0}') = '1');
end;

function WaitForAppExit(ProcessId: Integer): Boolean;
var
  Process: THandle;
begin
  Result := True;
  if ProcessId <= 0 then
    exit;
  Process := OpenProcess($00100000, False, ProcessId);
  if Process = 0 then
    exit;
  Result := WaitForSingleObject(Process, 15000) = 0;
  CloseHandle(Process);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if IsAutomaticUpdate then
  begin
    if not WaitForAppExit(StrToIntDef(ExpandConstant('{param:WAITFORPID|0}'), 0)) or
      not WaitForAppExit(StrToIntDef(ExpandConstant('{param:WAITFORPARENT|0}'), 0)) then
      Result := 'Close MuluhYouTubeDownloader before installing the update.';
  end;
end;

function HasAbsolutePath(const Path: String): Boolean;
begin
  Result := (Copy(Path, 2, 2) = ':\') or (Copy(Path, 1, 2) = '\\');
end;

function SettingsFileName: String;
var
  RuntimeDir: String;
begin
  RuntimeDir := GetEnv('REELDROP_RUNTIME');
  if RuntimeDir = '' then
  begin
    RuntimeDir := ExpandConstant('{localappdata}\ReelDrop');
    if not FileExists(AddBackslash(RuntimeDir) + 'yt-dlp.exe') then
      RuntimeDir := ExpandConstant('{localappdata}\{#AppName}');
  end;
  Result := AddBackslash(RuntimeDir) + 'save-folder.txt';
end;

function DefaultDownloadFolder: String;
var
  SavedFolder: TArrayOfString;
  Downloads: String;
begin
  if LoadStringsFromFile(SettingsFileName, SavedFolder) then
  begin
    if GetArrayLength(SavedFolder) > 0 then
    begin
      Result := Trim(SavedFolder[0]);
      if HasAbsolutePath(Result) then
        exit;
    end;
  end;
  if not RegQueryStringValue(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders',
    '{374DE290-123F-4565-9164-39C4925E467B}', Downloads) then
    Downloads := AddBackslash(GetShellFolderByCSIDL($28, False)) + 'Downloads';
  Result := AddBackslash(Downloads) + '{#AppName}';
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateInputDirPage(wpSelectDir, 'Download folder',
    'Choose where downloaded files will be saved.',
    'You can change this folder later in the app using Browse.', False, 'New folder');
  DownloadPage.Add('Save downloads to');
  DownloadPage.Values[0] := ExpandConstant('{param:DOWNLOADDIR|}');
  if DownloadPage.Values[0] = '' then
    DownloadPage.Values[0] := DefaultDownloadFolder;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Path: String;
begin
  Result := True;
  if CurPageID <> DownloadPage.ID then
    exit;
  Path := Trim(DownloadPage.Values[0]);
  StringChangeEx(Path, '/', '\', True);
  if not HasAbsolutePath(Path) or FileExists(Path) then
  begin
    SuppressibleMsgBox('Choose a folder for downloads or enter a full folder path.',
      mbError, MB_OK, IDOK);
    Result := False;
  end
  else
    DownloadPage.Values[0] := Path;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := 'Install location' + NewLine + Space + WizardDirValue + NewLine + NewLine +
    'Download folder' + NewLine + Space + DownloadPage.Values[0];
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  FileName, Temporary: String;
  Values: TArrayOfString;
begin
  if CurStep <> ssPostInstall then
    exit;
  FileName := SettingsFileName;
  Temporary := FileName + '.setup-new';
  SetArrayLength(Values, 1);
  Values[0] := DownloadPage.Values[0];
  if ForceDirectories(ExtractFileDir(FileName)) and
    SaveStringsToUTF8FileWithoutBOM(Temporary, Values, False) and
    MoveFileEx(Temporary, FileName, 1) then
    exit;
  DeleteFile(Temporary);
  Log('Could not write the download folder preference.');
  SuppressibleMsgBox('Setup could not save the download folder. Choose it in the app using Browse.',
    mbInformation, MB_OK, IDOK);
end;
