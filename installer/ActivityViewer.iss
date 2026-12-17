; Activity Viewer — установочный скрипт Inno Setup 6
[Setup]
AppName=Activity Viewer
AppVersion=1.0.0
AppPublisher=4iger3
DefaultDirName={userappdata}\Activity Viewer
DefaultGroupName=Activity Viewer
DisableProgramGroupPage=yes
OutputBaseFilename=ActivityViewer-Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: ..\activity_viewer\dist\ActivityViewer.exe; DestDir: {app}; Flags: ignoreversion

[Icons]
Name: "{group}\Activity Viewer"; Filename: "{app}\ActivityViewer.exe"; WorkingDir: "{app}"
