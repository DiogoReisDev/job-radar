# Gera dist\JobRadar\JobRadar.exe (pasta "onedir").
# Uso (na raiz do repositório):  powershell -ExecutionPolicy Bypass -File packaging\build.ps1 [-SmokeTest] [-Installer]
# -Installer gera também dist\JobRadar-Setup-X.Y.Z.exe (precisa do Inno Setup 6 instalado).
param([switch]$SmokeTest, [switch]$Installer)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "1/3 Compilando a interface..."
Push-Location ui
npm run build
if ($LASTEXITCODE -ne 0) { throw "Falha no build da interface." }
Pop-Location

Write-Host "2/3 Empacotando com PyInstaller..."
$py = Join-Path $root "engine\.venv\Scripts\python.exe"
# Versão vem de engine\src\job_radar\__init__.py (__version__ = "X.Y.Z")
$init = Get-Content "engine\src\job_radar\__init__.py" -Raw
if ($init -notmatch '__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"') { throw "Versão não encontrada em __init__.py." }
$ver = "$($Matches[1]).$($Matches[2]).$($Matches[3])"
$tuple = "$($Matches[1]), $($Matches[2]), $($Matches[3]), 0"
New-Item -ItemType Directory -Force build | Out-Null
$versionFile = Join-Path $root "build\version_info.txt"
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('ProductName', 'Job Radar'),
      StringStruct('FileDescription', 'Job Radar - radar de vagas'),
      StringStruct('FileVersion', '$ver'),
      StringStruct('ProductVersion', '$ver'),
      StringStruct('InternalName', 'JobRadar'),
      StringStruct('OriginalFilename', 'JobRadar.exe'),
      StringStruct('LegalCopyright', 'Uso pessoal')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"@ | Set-Content -Encoding utf8 $versionFile
& $py -m PyInstaller --noconfirm --clean --windowed --onedir --name JobRadar `
    --distpath dist --workpath build `
    --paths engine\src `
    --add-data "ui\dist;ui_dist" `
    --add-data "engine\src\job_radar\db\migrations;job_radar\db\migrations" `
    --collect-submodules job_radar `
    --icon packaging\jobradar.ico `
    --version-file $versionFile `
    packaging\launcher.py
if ($LASTEXITCODE -ne 0) { throw "Falha no PyInstaller." }

if ($SmokeTest) {
    Write-Host "3/3 Teste de fumaça (pasta de dados temporária)..."
    $env:JOBRADAR_DATA_DIR = Join-Path $env:TEMP "JobRadarSmoke"
    $p = Start-Process -FilePath "dist\JobRadar\JobRadar.exe" -ArgumentList "--smoke-test" -Wait -PassThru
    Remove-Item Env:JOBRADAR_DATA_DIR
    if ($p.ExitCode -ne 0) { throw "Teste de fumaça falhou (código $($p.ExitCode)). Veja $env:TEMP\JobRadarSmoke\logs." }
    Write-Host "Teste de fumaça OK."
} else {
    Write-Host "3/3 Pulado (use -SmokeTest)."
}
Write-Host "Pronto: dist\JobRadar\JobRadar.exe (versão $ver)"

if ($Installer) {
    Write-Host "Instalador: compilando packaging\JobRadar.iss..."
    $iscc = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup 6 não encontrado (ISCC.exe). Instale-o ou rode sem -Installer." }
    & $iscc "/DAppVersion=$ver" "/Q" "packaging\JobRadar.iss"
    if ($LASTEXITCODE -ne 0) { throw "Falha ao compilar o instalador." }
    Write-Host "Pronto: dist\JobRadar-Setup-$ver.exe"
}
