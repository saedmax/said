<#
.SYNOPSIS
  Copy the studio package into the Unreal project, backing up what it replaces.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1
  powershell -ExecutionPolicy Bypass -File install.ps1 -Project "D:\AI-Game-Studio-UE\WaterBalloonUE2_Football" -WithPlugin

  Scripts\, Data\ -> <Project>\Scripts\, <Project>\Data\ (always)
  Plugins\  -> <Project>\Plugins\        (only with -WithPlugin; source only, rebuild afterwards)
  Replaced files go to <Project>\Saved\StudioBackup\<timestamp>\ first.
#>
param(
    [string]$Project = "D:\AI-Game-Studio-UE\WaterBalloonUE2_Football",
    [switch]$WithPlugin,
    [switch]$WhatIf
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Test-Path (Join-Path $Project "*.uproject"))) { throw "No .uproject in $Project" }

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backup = Join-Path $Project "Saved\StudioBackup\$stamp"
$parts = @("Scripts", "Data")
if ($WithPlugin) {
    if (Get-Process UnrealEditor -ErrorAction SilentlyContinue) {
        Write-Warning "Unreal Editor is running. Plugin source will be copied, but rebuild only after closing it."
    }
    $parts += "Plugins"
}

$copied = 0
foreach ($part in $parts) {
    $srcRoot = Join-Path $here $part
    if (-not (Test-Path $srcRoot)) { continue }
    Get-ChildItem $srcRoot -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring($here.Length).TrimStart("\")
        $dst = Join-Path $Project $rel
        if ($WhatIf) { Write-Host "would copy $rel"; return }
        if (Test-Path $dst) {
            $bk = Join-Path $backup $rel
            New-Item -ItemType Directory -Force -Path (Split-Path $bk) | Out-Null
            Copy-Item $dst $bk -Force
        }
        New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
        Copy-Item $_.FullName $dst -Force
        $script:copied++
    }
}
Write-Host "Installed $copied files into $Project"
if (Test-Path $backup) { Write-Host "Backup of replaced files: $backup" }
if ($WithPlugin) { Write-Host "Next: close the editor and rebuild the plugin (RunUAT BuildPlugin) before opening it again." }
