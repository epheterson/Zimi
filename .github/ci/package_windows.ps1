# Pack dist/Zimi into what Windows users download: the portable zip and the
# installer. The same for a release and for a pull request.
#   pwsh .github/ci/package_windows.ps1 <out.zip>
# Writes the zip and dist/Zimi-windows-x64-Setup.exe.
param([Parameter(Mandatory)][string]$Zip)
$ErrorActionPreference = "Stop"

# One folder, no installer: it extracts to a self-contained Zimi\.
Compress-Archive -Path dist/Zimi -DestinationPath $Zip -Force

# WinSparkle downloads and runs an installer to apply updates (a portable zip
# cannot install itself), so a per-user Inno Setup installer is the update.
# ISCC ships on the windows runner image; install via Chocolatey if not.
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup -y --no-progress }
$ver = (Select-String -Path pyproject.toml -Pattern '^version\s*=\s*"(.*)"').Matches[0].Groups[1].Value
& $iscc "/DMyAppVersion=$ver" packaging\windows\zimi.iss
if ($LASTEXITCODE -ne 0) { throw "ISCC exited $LASTEXITCODE" }
Write-Host "Built $Zip and dist/Zimi-windows-x64-Setup.exe"
