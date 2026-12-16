; Inno Setup script for Multi-Platform Publisher (Windows).
; Built in CI (.github/workflows/release.yml) with:
;   iscc /DAppVersion=<version> packaging\windows\installer.iss
; Expects the Flutter release build at
;   app\build\windows\x64\runner\Release\
; The installer is unsigned; Windows SmartScreen may warn on first run.
;
; Uninstall behaviour:
; - Program files, shortcuts, the uninstall registry entry, caches and
;   filler snapshots are always removed.
; - A "Keep user data" checkbox (checked by default) is shown before
;   uninstalling. Only if the user unchecks it are the user-data
;   directories deleted:
;     %USERPROFILE%\.multi-platform-publisher\          (config, browser
;       profile with platform sign-in state, snapshots)
;     %USERPROFILE%\.multi-platform-publisher-flutter\  (app settings)
;     %USERPROFILE%\.onefish\ and %USERPROFILE%\.onefish-flutter\
;       (pre-rename legacy locations)
; - Episode/content folders are never touched: history.json and
;   links.json inside the user's episodes root stay where they are.
; - Silent uninstall keeps user data unless /DELETEUSERDATA is passed.
; - Files locked by a running process are scheduled for deletion on
;   the next reboot (RestartReplace) instead of failing the uninstall.

#ifndef AppVersion
  #define AppVersion "0.1.3"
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
; Ask Restart Manager to close the app if it is still running, both on
; install/upgrade and on uninstall, so files are not locked.
CloseApplications=yes
CloseApplicationsFilter={#AppExe}
RestartApplications=no
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}

; Only Default.isl is referenced: ChineseSimplified.isl is an unofficial
; translation not bundled with Inno Setup, so referencing it would break
; the CI build. The uninstall option below is bilingual instead.
[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
english.KeepUserDataCaption=Uninstall options / 卸载选项
english.KeepUserDataText=Keep user data (settings, sign-in state and configuration in your user folder). Uncheck to delete it as well. Your episode folders are never touched either way.%n%n保留用户数据（用户目录中的设置、登录状态和配置）。取消勾选将一并删除。无论哪种选择，你的素材文件夹都不会被触碰。
english.KeepUserDataCheck=Keep user data / 保留用户数据

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#ReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Leftovers inside the install directory (logs or files created at
; runtime) go with the program. User data lives outside {app} and is
; handled in [Code] below.
[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  DeleteUserData: Boolean;

{ Recursively schedule every file under Dir for deletion on reboot,
  then the directories themselves. Used when DelTree fails because a
  file is locked by a still-running process. }
procedure ScheduleTreeDeleteOnReboot(const Dir: String);
var
  FindRec: TFindRec;
begin
  if FindFirst(Dir + '\*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
        begin
          if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
            ScheduleTreeDeleteOnReboot(Dir + '\' + FindRec.Name)
          else
            RestartReplace(Dir + '\' + FindRec.Name, '');
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
  RestartReplace(Dir, '');
end;

{ Delete a directory tree; on failure (locked files) fall back to
  reboot deletion so uninstall still completes cleanly. }
procedure DeleteTree(const Dir: String);
begin
  if DirExists(Dir) then
  begin
    if not DelTree(Dir, True, True, True) then
      ScheduleTreeDeleteOnReboot(Dir);
  end;
end;

function HasDeleteUserDataParam(): Boolean;
var
  I: Integer;
  Arg: String;
begin
  Result := ExpandConstant('{param:DELETEUSERDATA|0}') = '1';
  if Result then
    Exit;
  for I := 1 to ParamCount do
  begin
    Arg := UpperCase(ParamStr(I));
    if (Arg = '/DELETEUSERDATA') or (Arg = '/DELETEUSERDATA=1') or (Arg = '/DELETEUSERDATA=TRUE') then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function InitializeUninstall(): Boolean;
var
  Form: TSetupForm;
  LabelText: TNewStaticText;
  CheckBox: TNewCheckBox;
  OKButton, CancelButton: TNewButton;
begin
  Result := True;
  { Default: keep user data. Only an explicit user action deletes it. }
  DeleteUserData := HasDeleteUserDataParam();
  if UninstallSilent then
    Exit;

  Form := CreateCustomForm(ScaleX(420), ScaleY(196), True, True);
  try
    Form.Caption := CustomMessage('KeepUserDataCaption');
    Form.Position := poScreenCenter;

    LabelText := TNewStaticText.Create(Form);
    LabelText.Parent := Form;
    LabelText.Left := ScaleX(16);
    LabelText.Top := ScaleY(16);
    LabelText.Width := Form.ClientWidth - ScaleX(32);
    LabelText.AutoSize := False;
    LabelText.Height := ScaleY(100);
    LabelText.WordWrap := True;
    LabelText.Caption := CustomMessage('KeepUserDataText');

    CheckBox := TNewCheckBox.Create(Form);
    CheckBox.Parent := Form;
    CheckBox.Left := ScaleX(16);
    CheckBox.Top := ScaleY(128);
    CheckBox.Width := Form.ClientWidth - ScaleX(32);
    CheckBox.Caption := CustomMessage('KeepUserDataCheck');
    CheckBox.Checked := not DeleteUserData;

    OKButton := TNewButton.Create(Form);
    OKButton.Parent := Form;
    OKButton.Caption := SetupMessage(msgButtonOK);
    OKButton.ModalResult := mrOk;
    OKButton.Default := True;
    OKButton.Left := Form.ClientWidth - ScaleX(176);
    OKButton.Top := Form.ClientHeight - ScaleY(36);
    OKButton.Width := ScaleX(80);

    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Caption := SetupMessage(msgButtonCancel);
    CancelButton.ModalResult := mrCancel;
    CancelButton.Cancel := True;
    CancelButton.Left := Form.ClientWidth - ScaleX(88);
    CancelButton.Top := Form.ClientHeight - ScaleY(36);
    CancelButton.Width := ScaleX(80);

    if Form.ShowModal <> mrOk then
    begin
      Result := False;
      Exit;
    end;
    DeleteUserData := not CheckBox.Checked;
  finally
    Form.Free;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Home: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;

  Home := ExpandConstant('{%USERPROFILE}');

  { Always removed: caches and filler snapshots (page captures from
    failed fill steps), wherever the app may have put them. }
  DeleteTree(Home + '\.multi-platform-publisher\snapshots');
  DeleteTree(ExpandConstant('{localappdata}\Multi-Platform Publisher'));
  DeleteTree(ExpandConstant('{userappdata}\Multi-Platform Publisher'));
  DeleteTree(ExpandConstant('{localappdata}\takumixyz\Multi-Platform Publisher'));

  { Registry leftovers, if any version wrote them. The uninstall key
    itself is removed by Inno Setup. }
  RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Multi-Platform Publisher');
  RegDeleteKeyIncludingSubkeys(HKCU, 'Software\takumixyz\Multi-Platform Publisher');

  { User data: only when the user unchecked "Keep user data"
    (or passed /DELETEUSERDATA=1 to a silent uninstall). }
  if DeleteUserData then
  begin
    DeleteTree(Home + '\.multi-platform-publisher');
    DeleteTree(Home + '\.multi-platform-publisher-flutter');
    DeleteTree(Home + '\.onefish');
    DeleteTree(Home + '\.onefish-flutter');
  end;
end;
