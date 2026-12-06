param(
    [string]$InstallDir = "$env:LOCALAPPDATA\Programs\NexusChessAI",
    [switch]$RemoveData
)

$ErrorActionPreference = "Stop"
$current = [Environment]::GetEnvironmentVariable("Path", "User")
if ($current -like "*$InstallDir*") {
    $updated = ($current -split ';' | Where-Object { $_ -and $_ -ne $InstallDir }) -join ';'
    [Environment]::SetEnvironmentVariable("Path", $updated, "User")
}

if (Test-Path $InstallDir) {
    Remove-Item -Recurse -Force $InstallDir
    Write-Host "Removed application files from $InstallDir"
}

if ($RemoveData) {
    $Data = Join-Path $env:LOCALAPPDATA "NexusChessAI"
    if (Test-Path $Data) {
        Remove-Item -Recurse -Force $Data
        Write-Host "Removed user data at $Data (explicit -RemoveData)."
    }
} else {
    Write-Host "User data was preserved at $env:LOCALAPPDATA\NexusChessAI."
}
