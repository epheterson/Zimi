# Unpack and install the finished Windows downloads as a person does, and open
# each: the home view must render from the zip (marked as downloaded) and from
# the installed app. smoke_windows.ps1 does the opening.
#   pwsh .github/ci/check_windows.ps1 <Zimi.zip> <Setup.exe>
param([Parameter(Mandatory)][string]$Zip, [Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = "Stop"
$smoke = Join-Path $PSScriptRoot "smoke_windows.ps1"

$unzipped = Join-Path $env:RUNNER_TEMP "ZimiUnzipped"
Expand-Archive -Path $Zip -DestinationPath $unzipped -Force
pwsh $smoke -Exe (Join-Path $unzipped "Zimi\Zimi.exe")
if ($LASTEXITCODE -ne 0) { throw "the app in the zip did not pass" }

$dir = Join-Path $env:RUNNER_TEMP "ZimiInstalled"
# WaitForExit, not -Wait: -Wait also waits for every process the
# installer starts, and it relaunches Zimi, which never exits.
$p = Start-Process -FilePath $Setup -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/CURRENTUSER","/DIR=`"$dir`"","/LOG=installer.log" -PassThru
if (-not $p.WaitForExit(300000)) { $p.Kill(); Get-Content installer.log -ErrorAction SilentlyContinue | Out-Host; throw "the installer did not finish in 5 minutes" }
if ($p.ExitCode -ne 0) { Get-Content installer.log | Out-Host; throw "the installer exited $($p.ExitCode)" }
if (-not (Test-Path (Join-Path $dir "Zimi.exe"))) { Get-Content installer.log | Out-Host; throw "the installer left no Zimi.exe in $dir" }
# The installer relaunches Zimi even when silent: that is how an
# auto-update brings the app back (zimi.iss [Run]). It must have,
# and that copy is stopped so the smoke run below is the only one.
$relaunched = $null
for ($i = 0; $i -lt 30 -and -not $relaunched; $i++) { Start-Sleep -Seconds 1; $relaunched = Get-Process -Name Zimi -ErrorAction SilentlyContinue }
if (-not $relaunched) { throw "the installer did not relaunch Zimi, so an auto-update would leave it closed" }
$relaunched | Stop-Process -Force
Start-Sleep -Seconds 3
pwsh $smoke -Exe (Join-Path $dir "Zimi.exe") -Installed
if ($LASTEXITCODE -ne 0) { throw "the installed app did not pass" }
