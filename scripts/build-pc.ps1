param(
  [string]$VenvRoot = (Join-Path (Split-Path $PSScriptRoot -Parent) '.venv')
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $VenvRoot 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  throw "Virtual environment not found at $VenvRoot. Create it with: python -m venv .venv"
}
Push-Location $projectRoot
try {
  & $python -m pip install -r requirements.txt --disable-pip-version-check
  if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
  & $python -m PyInstaller --noconfirm VERONIKA.spec
  if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
  $exe = Join-Path $projectRoot 'dist\VERONIKA\VERONIKA.exe'
  if (-not (Test-Path -LiteralPath $exe)) { throw 'Build finished but VERONIKA.exe is missing.' }
  Write-Output "Built PC app: $exe"
} finally {
  Pop-Location
}
