# Fabrique l'installateur : PyInstaller (programme autonome) puis Inno Setup (Setup.exe).
# Utilisation, depuis n'importe où :  pwsh -File packaging\build.ps1
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "1/2  PyInstaller..."
& "$root\.venv\Scripts\pyinstaller.exe" "$root\packaging\flowlocal.spec" --noconfirm --distpath "$root\dist" --workpath "$root\build"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }

Write-Host "2/2  Inno Setup..."
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup introuvable (winget install JRSoftware.InnoSetup --scope user)" }
& $iscc "$root\packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué" }

Get-ChildItem "$root\installer\*.exe" | Select-Object Name, @{n = "Go"; e = { [math]::Round($_.Length / 1GB, 2) } }
