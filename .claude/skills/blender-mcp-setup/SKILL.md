---
name: blender-mcp-setup
description: Set up, check and safely use the blender MCP server (mcp-for-blender by ahujasid) so Claude Code agents can drive a live Blender on the Windows PC. Use when a Blender agent needs live Blender or the blender MCP tools are missing.
---

# Blender MCP (mcp-for-blender)

Source: studio research report `studio/research/reports/tech-ai-agent-unreal-blender-mcp-2026-12-11.md`.

## One-time setup (Windows PC)
```powershell
winget install --id=astral-sh.uv -e          # then open a new terminal
uvx mcp-for-blender install-addon             # then enable the add-on in Blender
setx DISABLE_TELEMETRY true                   # telemetry is on by default
claude mcp add blender uvx mcp-for-blender    # server name must be "blender"
```
In Blender: N panel -> BlenderMCP -> Connect (socket `localhost:9876`).

Agents reference it as `mcpServers: [blender]` and tools `mcp__blender__*`.

## Check it works
1. `claude mcp list` shows `blender` connected.
2. Ask for scene info; it should list objects in the open .blend.

## Safe use
- It runs arbitrary Python with no auth: localhost only, never expose the port.
- Save the .blend before every session; work on a copy for risky changes.
- One agent drives Blender at a time.
- GPL-3.0: use as a tool; never copy its code into `studio/`.
- Live MCP is for exploring. Anything that must repeat becomes a headless
  script (see `blender-headless`).

## Later
Official Blender Lab MCP needs Blender 5.1+ (PC has 4.4); its Claude Code
setup is unverified. Re-check with `gamedev-tech-researcher` before switching.
