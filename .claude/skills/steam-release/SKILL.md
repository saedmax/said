---
name: steam-release
description: Package the Unreal game for Windows and upload a build to Steam with SteamPipe (steamcmd, app/depot build VDFs, beta branch), plus the release checklist. Use for any game build, Steam upload or release prep. Uploading or setting a build live needs explicit human approval.
---

# Steam release

## 1. Package (on the PC)
```bat
"D:\Epic\UE_5.9\Engine\Build\BatchFiles\RunUAT.bat" BuildCookRun ^
  -project="D:\AI-Game-Studio-UE\WaterBalloonUE2_Football\<Project>.uproject" ^
  -platform=Win64 -clientconfig=Shipping -build -cook -stage -pak -prereqs ^
  -archive -archivedirectory="D:\Builds\<version>" -nop4 -utf8output
```
Smoke test the archived build (qa-tester) before any upload.

## 2. SteamPipe layout (keep outside git)
```
D:\SteamBuild\
  scripts\app_build_<APPID>.vdf
  scripts\depot_build_<DEPOTID>.vdf
  content\   <- copy of D:\Builds\<version>\Windows
  output\
```
`app_build_<APPID>.vdf`:
```
"AppBuild"
{
  "AppID" "<APPID>"
  "Desc" "v<version> <git sha>"
  "ContentRoot" "..\content\"
  "BuildOutput" "..\output\"
  "SetLive" "beta"
  "Depots" { "<DEPOTID>" "depot_build_<DEPOTID>.vdf" }
}
```
`depot_build_<DEPOTID>.vdf`:
```
"DepotBuild"
{
  "DepotID" "<DEPOTID>"
  "FileMapping" { "LocalPath" "*" "DepotPath" "." "Recursive" "1" }
  "FileExclusion" "*.pdb"
}
```

## 3. Upload (human approval first)
```bat
steamcmd +login <builder_account> +run_app_build D:\SteamBuild\scripts\app_build_<APPID>.vdf +quit
```
- Builder account with Steam Guard; login cached on the PC only.
- `SetLive` only to a beta branch. Moving a build to `default` is done by the
  human in Steamworks.

## 4. Release checklist
- [ ] `studio.py check` green (Blender suite not skipped in CI)
- [ ] No open blocker/major in `studio/qa/bugs/`
- [ ] Smoke test passed on this exact build
- [ ] Version + git tag `vX.Y.Z` prepared (push only after approval)
- [ ] Patch notes written
- [ ] Human approved upload, then approved live

## Never
Commit `config.vdf`, `ssfn*`, passwords, or Steamworks keys. Never set live on
`default` from a script.
