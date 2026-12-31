; Instalador do Windows (Inno Setup 6). Antes, rode montar.py: ele cria build\windows\Kuroko e versao.iss.
#include "..\..\build\windows\versao.iss"

[Setup]
AppId={{6E1D7B2C-3C0B-4C55-9C0B-6B7C1D0E5A41}
AppName=Kuroko
AppVersion={#Versao}
AppPublisher=Gbmarqss
AppPublisherURL=https://github.com/Gbmarqss/Kuroko
AppSupportURL=https://github.com/Gbmarqss/Kuroko/issues
LicenseFile=..\..\LICENSE
; só para quem instala: não pede senha de administrador, e o leitor de japonês pode ser acrescentado depois
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Kuroko
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\..\kuroko\web\icone.ico
UninstallDisplayIcon={app}\kuroko.ico
OutputDir=..\..\build\windows
OutputBaseFilename=Kuroko-{#Versao}-instalador
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
CloseApplications=force

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "area"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; atualização: tira os pacotes da versão anterior para não misturar
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "..\..\build\windows\Kuroko\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Kuroko"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m kuroko.janela"; WorkingDir: "{app}"; IconFilename: "{app}\kuroko.ico"; AppUserModelID: "Gbmarqss.Kuroko"
Name: "{autodesktop}\Kuroko"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m kuroko.janela"; WorkingDir: "{app}"; IconFilename: "{app}\kuroko.ico"; AppUserModelID: "Gbmarqss.Kuroko"; Tasks: area

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-m kuroko.janela"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,Kuroko}"; Flags: nowait postinstall skipifsilent
; atualização pedida dentro do Kuroko: abre de novo no fim
Filename: "{app}\python\pythonw.exe"; Parameters: "-m kuroko.janela"; WorkingDir: "{app}"; Flags: nowait; Check: AbrirDepois

[Code]
function OpenProcess(Acesso: DWORD; Herda: BOOL; Pid: DWORD): THandle; external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(H: THandle; Ms: DWORD): DWORD; external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(H: THandle): BOOL; external 'CloseHandle@kernel32.dll stdcall';

function AbrirDepois: Boolean;
begin
  Result := ExpandConstant('{param:ABRIR|0}') = '1';
end;

{ quem pede a atualização é o próprio Kuroko: espera ele fechar antes de trocar os arquivos }
function InitializeSetup: Boolean;
var
  Pid: Integer;
  H: THandle;
begin
  Result := True;
  Pid := StrToIntDef(ExpandConstant('{param:ESPERAR|0}'), 0);
  if Pid > 0 then begin
    H := OpenProcess($00100000, False, Pid);
    if H <> 0 then begin
      WaitForSingleObject(H, 60000);
      CloseHandle(H);
    end;
  end;
end;

[UninstallDelete]
; o que foi criado depois de instalar (leitor de japonês, cache do Python). As obras, em ~\Kuroko, ficam
Type: filesandordirs; Name: "{app}\python"
