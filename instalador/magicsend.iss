; Instalador de Magicsend. Se arma con Inno Setup 6:
;   python armar.py paquete
;   ISCC /DPaquete=paquete magicsend.iss
#define Version Trim(FileRead(FileOpen(SourcePath + "..\app\version.txt")))
#ifndef Paquete
  #define Paquete "paquete"
#endif

[Setup]
AppId={{6B0E2C5A-3F0B-4C55-9D0E-5C1B7E0A9A41}
AppName=Magicsend
AppVersion={#Version}
AppPublisher=agentekether
AppPublisherURL=https://github.com/agentekether/Magicsend
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Magicsend
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
AllowNoIcons=yes
DefaultGroupName=Magicsend
ArchitecturesAllowed=x64compatible
MinVersion=10.0
SetupIconFile={#Paquete}\app\icono.ico
UninstallDisplayIcon={app}\app\icono.ico
OutputBaseFilename=Magicsend-Instalador
OutputDir=salida
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
es.Escritorio=Poner el ícono en el escritorio
es.Prender=Prenderlo solo con Windows (recomendado)
es.Red=Permitir que el iPhone se conecte. Windows te va a pedir un permiso
es.Abrir=Abrir Magicsend
en.Escritorio=Put the icon on the desktop
en.Prender=Start with Windows (recommended)
en.Red=Allow the iPhone to connect. Windows will ask for permission
en.Abrir=Open Magicsend

[Tasks]
Name: "red"; Description: "{cm:Red}"
Name: "escritorio"; Description: "{cm:Escritorio}"
Name: "prender"; Description: "{cm:Prender}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\motor"

[Files]
Source: "{#Paquete}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Magicsend"; Filename: "{app}\motor\pythonw.exe"; Parameters: """{app}\app\abrir.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icono.ico"; Check: not WizardNoIcons
Name: "{autodesktop}\Magicsend"; Filename: "{app}\motor\pythonw.exe"; Parameters: """{app}\app\abrir.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icono.ico"; Tasks: escritorio
Name: "{userstartup}\Magicsend"; Filename: "{app}\motor\pythonw.exe"; Parameters: """{app}\app\abrir.py"" --silencio"; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icono.ico"; Tasks: prender

[Run]
; La regla solo deja entrar a aparatos de la misma red, y solo a este programa y este puerto.
; Si antes se dijo «No», Windows guardó un bloqueo que le gana al permiso: primero se quita.
Filename: "{sys}\cmd.exe"; Parameters: "/c ""{sys}\netsh.exe advfirewall firewall delete rule name=all program=""{app}\motor\pythonw.exe"" & {sys}\netsh.exe advfirewall firewall add rule name=""Magicsend"" dir=in action=allow protocol=TCP localport=8765 remoteip=localsubnet profile=any program=""{app}\motor\pythonw.exe"""""; WorkingDir: "{sys}"; Verb: runas; Flags: shellexec waituntilterminated runhidden; Tasks: red
Filename: "{app}\motor\pythonw.exe"; Parameters: """{app}\app\abrir.py"""; WorkingDir: "{app}\app"; Description: "{cm:Abrir}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\motor\pythonw.exe"; Parameters: """{app}\app\abrir.py"" --cerrar"; RunOnceId: "cerrar"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Magicsend"""; Verb: runas; Flags: shellexec waituntilterminated runhidden; RunOnceId: "red"; Tasks: red

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\motor"

[Code]
{ Si ya estaba instalado y abierto, lo cierra antes de actualizar. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  R: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\app\abrir.py')) then
    Exec(ExpandConstant('{app}\motor\pythonw.exe'), '"' + ExpandConstant('{app}\app\abrir.py') + '" --cerrar', '', SW_HIDE, ewWaitUntilTerminated, R);
end;
