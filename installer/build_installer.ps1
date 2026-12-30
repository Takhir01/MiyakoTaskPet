$ErrorActionPreference = "Stop"
$root = "F:\antigravity\MiyakoTaskPet"

Write-Host "=== 1/2 Building PyInstaller onedir ==="
python -m PyInstaller --noconfirm --clean `
  --distpath "$root\dist" `
  --workpath "$root\build" `
  "$root\installer\MiyakoTaskPet.spec"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit $LASTEXITCODE" }

Write-Host "=== 2/2 Compiling Inno Setup Installer ==="
$isccCandidates = @(
  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
  "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
  $cmd = Get-Command iscc -ErrorAction SilentlyContinue
  if ($cmd) { $iscc = $cmd.Source }
}
if (-not $iscc) { throw "ISCC.exe not found" }

& $iscc "$root\installer\MiyakoTaskPet.iss"
if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit $LASTEXITCODE" }

Get-Item "$root\dist_installer\MiyakoTaskPet_Setup.exe" | Select-Object FullName, @{N="SizeMB";E={[math]::Round($_.Length/1MB,2)}}
