param(
    [Parameter(Mandatory = $true)]
    [string]$Version,
    [string]$Notes = "Обновление Мияко"
)

$ErrorActionPreference = "Stop"
$root = "F:\antigravity\MiyakoTaskPet"
Set-Location $root

$verClean = $Version.TrimStart("v", "V")
$tag = "v$verClean"

Write-Host "=== 1/5 Updating version to $verClean ==="
$verFile = Join-Path $root "version.py"
$verTxt = [System.IO.File]::ReadAllText($verFile, [System.Text.Encoding]::UTF8)
$verTxt = $verTxt -replace 'APP_VERSION\s*=\s*"[^"]+"', "APP_VERSION = `"$verClean`""
[System.IO.File]::WriteAllText($verFile, $verTxt, [System.Text.UTF8Encoding]::new($false))

$issFile = Join-Path $root "installer\MiyakoTaskPet.iss"
$issTxt = [System.IO.File]::ReadAllText($issFile, [System.Text.Encoding]::UTF8)
$issTxt = $issTxt -replace '#define MyAppVersion "[^"]+"', "#define MyAppVersion `"$verClean`""
[System.IO.File]::WriteAllText($issFile, $issTxt, [System.Text.UTF8Encoding]::new($true))

Write-Host "=== 2/5 Running verify_app.py ==="
python "$root\tools\verify_app.py"
if ($LASTEXITCODE -ne 0) { throw "verify_app.py failed!" }

Write-Host "=== 3/5 Building installer ==="
powershell -ExecutionPolicy Bypass -File "$root\installer\build_installer.ps1"
if ($LASTEXITCODE -ne 0) { throw "build_installer.ps1 failed!" }

$setupExe = Join-Path $root "dist_installer\MiyakoTaskPet_Setup.exe"
$sumsFile = Join-Path $root "dist_installer\SHA256SUMS.txt"
$hash = (Get-FileHash -Path $setupExe -Algorithm SHA256).Hash.ToLower()
[System.IO.File]::WriteAllText($sumsFile, "$hash  MiyakoTaskPet_Setup.exe`n", [System.Text.UTF8Encoding]::new($false))
Write-Host "SHA256: $hash"

Write-Host "=== 4/5 Committing and pushing tag $tag ==="
git add -A
git commit -m "Release $tag"
git tag -f $tag
git push origin main
git push origin $tag --force

Write-Host "=== 5/5 Publishing GitHub Release $tag ==="
$ghCmd = "C:\Users\Game PC\.gemini\config\plugins\github\skills\github\scripts\gh.cmd"
if (-not (Test-Path $ghCmd)) { $ghCmd = "gh" }
& $ghCmd release create $tag $setupExe $sumsFile `
    --repo "Takhir01/MiyakoTaskPet" `
    --title "Мияко $tag" `
    --notes $Notes
if ($LASTEXITCODE -ne 0) { throw "gh release create failed!" }

Write-Host "=== DONE: https://github.com/Takhir01/MiyakoTaskPet/releases/tag/$tag ==="
