<#
.SYNOPSIS
  Unreal -> Blender foot lock -> Unreal, in one command, with no editor window.

  1. UnrealEditor-Cmd runs Scripts\ue_fbx_roundtrip.py export  -> Saved\FBAnimFBX\in\*.fbx
  2. Blender (headless) runs Scripts\blender\foot_lock.py       -> Saved\FBAnimFBX\out\*.fbx + report
  3. UnrealEditor-Cmd runs Scripts\ue_fbx_roundtrip.py import  -> /Game/WaterBalloon/Football/AnimsBlender/*_BL

  The editor must be CLOSED (the commandlet opens the same project and saves assets).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File foot_lock_pipeline.ps1
  powershell -ExecutionPolicy Bypass -File foot_lock_pipeline.ps1 -Step blender -Only A_FB_Receive_R
#>
param(
    [string]$Project = "D:\AI-Game-Studio-UE\WaterBalloonUE2_Football",
    [string]$Engine = "D:\Epic\UE_5.9",
    [string]$Blender = "",
    [ValidateSet("all", "export", "blender", "import")]
    [string]$Step = "all",
    [string]$Rig = "ue5",
    [string[]]$Only = @()
)
$ErrorActionPreference = "Stop"

$uproject = Get-ChildItem (Join-Path $Project "*.uproject") | Select-Object -First 1
if (-not $uproject) { throw "No .uproject in $Project" }
$ueCmd = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$roundtrip = Join-Path $Project "Scripts\ue_fbx_roundtrip.py"
$footLock = Join-Path $Project "Scripts\blender\foot_lock.py"
$work = Join-Path $Project "Saved\FBAnimFBX"

function Find-Blender {
    if ($Blender -and (Test-Path $Blender)) { return $Blender }
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $hit = Get-ChildItem "C:\Program Files\Blender Foundation\*\blender.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($hit) { return $hit.FullName }
    throw "Blender not found. Pass -Blender 'C:\...\blender.exe'"
}

function Invoke-UEPython([string]$mode) {
    if (Get-Process UnrealEditor -ErrorAction SilentlyContinue) { throw "Close Unreal Editor first." }
    if (-not (Test-Path $ueCmd)) { throw "UnrealEditor-Cmd.exe not found under $Engine" }
    Write-Host "== Unreal $mode"
    & $ueCmd $uproject.FullName -run=pythonscript "-script=`"$roundtrip`" $mode" -unattended -nop4 -nosplash -stdout |
        Select-String "\[FBX\]|Error" | ForEach-Object { $_.Line }
    if ($LASTEXITCODE -ne 0) { throw "Unreal $mode failed ($LASTEXITCODE)" }
}

function Invoke-FootLock {
    $bl = Find-Blender
    Write-Host "== Blender foot lock ($bl)"
    $blArgs = @("-b", "--factory-startup", "-P", $footLock, "--", (Join-Path $work "in"), (Join-Path $work "out"), "--rig", $Rig)
    if ($Only.Count) { $blArgs += "--only"; $blArgs += $Only }
    & $bl @blArgs
    if ($LASTEXITCODE -ne 0) { Write-Warning "Some clips failed, see report." }
    Get-Content (Join-Path $work "out\foot_lock_report.txt")
}

if ($Step -in "all", "export") { Invoke-UEPython "export" }
if ($Step -in "all", "blender") { Invoke-FootLock }
if ($Step -in "all", "import") { Invoke-UEPython "import" }
Write-Host "Done."
