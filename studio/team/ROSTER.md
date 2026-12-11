# Studio team roster

The studio is one human plus Claude Code subagents. Each agent is a file in
`.claude/agents/`; shared procedures are skills in `.claude/skills/`.
Use one in Claude Code with: `> use blender-animator: remove foot slide from A_FB_Shoot_R`.

## Who does what

| Agent | Role | Owns | Live tools (MCP) | Skills |
|---|---|---|---|---|
| `game-designer` | Design specs, rules, numbers, acceptance tests | `studio/design/` | none | |
| `unreal-programmer` | C++, Blueprints, AnimBP, DataTables, editor Python | `studio/football-physics/`, UE scripts in `studio/football-anim/` | `unreal` | studio-tooling |
| `qa-tester` | Runs tests, checks specs, files bugs | `studio/qa/bugs/` | `unreal`, `blender` | studio-tooling |
| `build-release-manager` | PC package, game packaging, versions, Steam | `dist/`, release tags, patch notes | none | studio-tooling, steam-release |
| `blender-animator` | Clip cleanup, foot lock, timing, contacts | clip quality, `football_poses.py` timing changes | `blender` | blender-headless, blender-mcp-setup |
| `blender-rigger` | Skeletons, rig presets, retargeting | `studio/blender/rigs.py`, retarget scripts | `blender` | blender-headless, fbx-to-unreal |
| `blender-modeler` | Props and environment meshes, LODs, collision | `studio/blender/assets/` meshes | `blender` | blender-headless, blender-mcp-setup, fbx-to-unreal |
| `blender-texture-artist` | UVs, bakes, PBR materials and textures | texture sets, bake scripts | `blender` | blender-headless, fbx-to-unreal |
| `blender-export-pipeline` | Blender <-> Unreal FBX, import, round trip | `ue_fbx_roundtrip.py`, `pc/foot_lock_pipeline.ps1` | `blender`, `unreal` | fbx-to-unreal, blender-headless, studio-tooling |
| `blender-technical-artist` | bpy tools, headless CLI, CI, MCP setup | `studio/blender/` code and tests | `blender` | blender-headless, blender-mcp-setup, studio-tooling |
| `gamedev-tech-researcher` | Tech and tool research | `studio/research/reports/tech-*` | none | |
| `game-studio-researcher` | How studios work | `studio/research/reports/studio-*` | none | |

Human: final say on taste (art, feel), anything public (Steam, store, tags),
anything that cannot be undone, and money.

## How work flows

```
idea -> game-designer (spec + acceptance tests)
     -> unreal-programmer (code/BP/data)       -> qa-tester -> bug? back to owner
     -> blender-modeler -> blender-texture-artist -> blender-export-pipeline -> qa-tester
     -> blender-animator (+ blender-rigger) ----> blender-export-pipeline -> qa-tester
qa green -> build-release-manager -> human approves -> Steam beta -> human sets live
new tool or broken script -> blender-technical-artist / unreal-programmer
unknown "how do we..." -> gamedev-tech-researcher / game-studio-researcher
```

## Setup on the PC (once)

1. Blender MCP: see `.claude/skills/blender-mcp-setup/SKILL.md` (server name `blender`).
2. Unreal MCP on stable UE: enable Python Editor Script Plugin and Remote
   Execution, then `claude mcp add unreal -- npx -y @runreal/unreal-mcp`
   (server name `unreal`). Details in
   `studio/research/reports/tech-ai-agent-unreal-blender-mcp-2026-12-11.md`.
3. Agents that list an MCP server still work without it, but only headless.

## Rules every agent follows
- Read `studio/README.md` and its own memory (`.claude/agent-memory/<name>/`) first.
- Work on copies; never overwrite source assets; save .blend / UE assets first.
- Numbers over opinions: every report has measurable results.
- MCP bridges run arbitrary code with no auth: localhost only, one driver at a time.
- No secrets in git (Steam logins, keys).
- Hand off by name using the "Handoffs" section of each agent file.

Depends on PR 7 for the `studio/` scripts (foot lock, round trip, `studio.py`)
and PR 8 for the research agents and reports.
