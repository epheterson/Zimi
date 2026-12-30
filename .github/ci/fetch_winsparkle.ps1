# Fetch the pinned WinSparkle.dll into the repo root, where the spec bundles it.
# WinSparkle's EdDSA verification is wire-compatible with Sparkle's
# sign_update tool, so the Windows update is signed with the same key.
#   pwsh .github/ci/fetch_winsparkle.ps1
$ErrorActionPreference = "Stop"
$ver = '0.9.4'
# Upstream re-uploaded the 0.9.4 zip on 2026-07-23 (distrib.makefile
# fix adding the missing x86 build — vslavik/winsparkle commit
# "Really fix distrib.makefile", issue "0.9.4 doesn't contain x86
# build"). Hash re-verified from an independent download of the
# re-packaged asset; the x64 DLL layout is unchanged.
$expected = '6037df37fc263bd1650a1c4949681a9d40ffe991d01f35892a406cb5d103c976'
$url = "https://github.com/vslavik/winsparkle/releases/download/v$ver/WinSparkle-$ver.zip"
Invoke-WebRequest -Uri $url -OutFile winsparkle.zip -MaximumRetryCount 5 -RetryIntervalSec 5
$actual = (Get-FileHash winsparkle.zip -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $expected) { throw "WinSparkle sha256 mismatch: expected $expected, got $actual" }
Expand-Archive -Path winsparkle.zip -DestinationPath winsparkle -Force
Copy-Item "winsparkle/WinSparkle-$ver/x64/Release/WinSparkle.dll" -Destination WinSparkle.dll -Force
Write-Host "WinSparkle.dll ready ($((Get-Item WinSparkle.dll).Length) bytes)"
