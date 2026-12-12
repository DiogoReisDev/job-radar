; Instalador do Job Radar (Inno Setup 6).
; Gerado por packaging\build.ps1 -Installer, que passa /DAppVersion=X.Y.Z.
; Instala só para o usuário atual (sem administrador) em %LOCALAPPDATA%\Programs\Job Radar.
; Os dados do usuário ficam em %LOCALAPPDATA%\JobRadar e NUNCA são apagados pelo desinstalador.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B0E4C1A-9F3D-4E2B-A7C5-3D1F8E6B2A90}
AppName=Job Radar
AppVersion={#AppVersion}
AppVerName=Job Radar {#AppVersion}
AppPublisher=Uso pessoal
DefaultDirName={localappdata}\Programs\Job Radar
DefaultGroupName=Job Radar
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=JobRadar-Setup-{#AppVersion}
SetupIconFile=jobradar.ico
UninstallDisplayIcon={app}\JobRadar.exe
UninstallDisplayName=Job Radar
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "..\dist\JobRadar\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Job Radar"; Filename: "{app}\JobRadar.exe"
Name: "{group}\Desinstalar o Job Radar"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Job Radar"; Filename: "{app}\JobRadar.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JobRadar.exe"; Description: "Abrir o Job Radar agora"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2Id = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Url = 'https://developer.microsoft.com/microsoft-edge/webview2/';

{ WebView2 Runtime instalado = chave do EdgeUpdate com versão "pv" diferente de vazio/0.0.0.0 }
function HasVersion(Root: Integer; Key: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function WebView2Installed(): Boolean;
begin
  Result :=
    HasVersion(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WebView2Id) or
    HasVersion(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WebView2Id) or
    HasVersion(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\' + WebView2Id);
end;

function InitializeSetup(): Boolean;
var
  Code: Integer;
begin
  Result := True;
  if not WebView2Installed() then
  begin
    if MsgBox('O Job Radar precisa do Microsoft Edge WebView2 Runtime, que não foi encontrado neste computador.' + #13#10#13#10 +
              'Ele é gratuito, da Microsoft, e normalmente já vem no Windows 10/11 atualizado.' + #13#10#13#10 +
              'Abrir a página oficial de download agora? (A instalação do Job Radar continua; ' +
              'o app só abre depois que o WebView2 estiver instalado.)',
              mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', WebView2Url, '', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent() then
    MsgBox('O Job Radar foi removido.' + #13#10#13#10 +
           'Seus dados (perfil, currículos, histórico de vagas e candidaturas) foram mantidos em:' + #13#10 +
           ExpandConstant('{localappdata}\JobRadar') + #13#10#13#10 +
           'Se quiser apagá-los, exclua essa pasta manualmente.',
           mbInformation, MB_OK);
end;
