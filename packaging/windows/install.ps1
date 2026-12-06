param(
    [string]$InstallDir = "$env:LOCALAPPDATA\Programs\NexusChessAI",
    [switch]$AddToPath
)

$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe = Join-Path $Source "chess-ai.exe"
if (-not (Test-Path $Exe)) { throw "chess-ai.exe not found next to install.ps1" }

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Copy-Item -Force $Exe (Join-Path $InstallDir "chess-ai.exe")
foreach ($name in @("LICENSE", "THIRD_PARTY_NOTICES.md", "README.md", "INSTALLATION.md", "USER_GUIDE.md", "CLI_REFERENCE.md", "TROUBLESHOOTING.md")) {
    $candidate = Join-Path $Source $name
    if (Test-Path $candidate) { Copy-Item -Force $candidate (Join-Path $InstallDir $name) }
}

if ($AddToPath) {
    $current = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($current -notlike "*$InstallDir*") {
        [Environment]::SetEnvironmentVariable("Path", "$current;$InstallDir", "User")
    }
}

Write-Host "Installed NEXUS CHESS AI to $InstallDir"
Write-Host "Run: & '$InstallDir\chess-ai.exe' --version"
Write-Host "Data is kept under $env:LOCALAPPDATA\NexusChessAI."
