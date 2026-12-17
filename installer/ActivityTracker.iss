; Activity Tracker — установочный скрипт Inno Setup 6
; Сборка установочного exe (результат — installer\Output\ActivityTracker-Setup.exe):
;   "C:\Users\4iger3\AppData\Local\Programs\Inno Setup 6\ISCC.exe" "C:\Users\4iger3\Documents\VScode\API tracker\activity_tracker\installer\ActivityTracker.iss"

[Setup]
AppName=Activity Tracker
AppVersion=1.0.0
AppPublisher=4iger3
DefaultDirName={userappdata}\Activity Tracker
DefaultGroupName=Activity Tracker
DisableProgramGroupPage=yes
OutputBaseFilename=ActivityTracker-Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: ..\dist\ActivityTracker.exe; DestDir: {app}; Flags: ignoreversion

[Icons]
Name: "{group}\Activity Tracker"; Filename: "{app}\ActivityTracker.exe"; WorkingDir: "{app}"
