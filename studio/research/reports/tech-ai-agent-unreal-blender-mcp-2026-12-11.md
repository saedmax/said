# How should Claude Code drive UE5 and Blender for the football pipeline: official Unreal MCP vs community UE MCP vs Remote Control API, and which Blender MCP?
Date: 2026-12-11  |  Confidence: medium (official docs checked; UE 5.9 is still Preview)

## Answer
- **Unreal:** Epic's own **Unreal MCP** is the best long-term option. It runs inside the editor, serves typed toolsets over local HTTP, and can write a `.mcp.json` for Claude Code itself. But it ships with **UE 5.9, which is only in Preview** (first build 2026-11-09, full release planned for 2027), and the plugin is marked **Experimental**. Stable is **UE 5.8**.
- **For now:** keep production on 5.8 and drive it with a community server that uses UE's built-in Python remote execution: **runreal/unreal-mcp** (light) or **unreal-engine-mcp** (162 tools). Test official Unreal MCP in a throwaway 5.9 Preview copy of the project.
- **Remote Control API:** use it only as a transport (port 30010). Don't build our own agent on top of it.
- **Blender:** use **mcp-for-blender** (ahujasid, formerly blender-mcp) with Claude Code today. Its Claude Code setup is documented. The official **Blender Lab MCP** (needs Blender 5.1+) is worth watching, but its Claude Code setup is unverified.

## Options compared
| Option | What | Status / version | Cost | Fit for us |
|---|---|---|---|---|
| Official Unreal MCP | Editor plugin, Streamable HTTP/SSE at `127.0.0.1:8000/mcp`, no stdio | UE 5.9 **Preview**, Experimental | Free (engine) | Best later. Too early for the main project |
| runreal/unreal-mcp | npx server over UE Python remote exec, no UE plugin | MIT, 121 stars, verified on UE 5.4+, no releases, last commit date unverified | Free | Good now: small and simple |
| unreal-engine-mcp (FFZackFair92) | Python server over pyremote or Remote Control; covers build, packaging, import, Blueprints | 0.10.0 (2026-07-31), MIT, UE 5.0+ (tested on 5.8), one maintainer, no release since July | Free | Good now: broadest tool set; bus-factor risk |
| Remote Control API | Epic HTTP API: `PUT /remote/object/call` and `/property` on :30010 | Beta plugin | Free | Transport only |
| Blender Lab MCP (official) | Add-on plus server, Python API and docs access | "Released" on Lab; Blender 5.1+; listed in Claude directory since Apr 2026 | Free | Watch it. Claude Code setup unverified. Runs LLM code "without any guards" |
| mcp-for-blender (ahujasid) | Socket add-on (:9876) plus uvx server | 37.1k stars; GPL-3.0 since 2.4.0; Blender 3.0+; version number unverified | Free | **Use now.** Telemetry is on by default |

## Recommended next step for the studio
1. **Blender (Windows):** run `winget install --id=astral-sh.uv -e`, then open a new terminal. Run `uvx mcp-for-blender install-addon` and enable the add-on in Blender. Then run `setx DISABLE_TELEMETRY true` and `claude mcp add blender uvx mcp-for-blender`. Leave the socket on localhost, and save the .blend before each agent session.
2. **UE 5.8 (Windows):** in Edit > Plugins, enable **Python Editor Script Plugin**. In Project Settings > Python, tick **Enable Remote Execution**, then restart. Next run `claude mcp add unreal -- npx -y @runreal/unreal-mcp` (needs Node), or `uvx unreal-engine-mcp` (needs uv). Keep the bind address at 127.0.0.1.
3. **UE 5.9 Preview sandbox:** in Edit > Plugins, confirm **Unreal MCP** is on and enable **All Toolsets**, then restart. Go to Editor Preferences > Agentic Workflows > Model Context Protocol and click **Generate Client Config**. That writes `.mcp.json` to the project root for installed builds. Then `cd /d "<project>"` and run `claude`. Don't send it overlapping tool calls: they run one at a time on the game thread.

## Risks / unknowns
- **No authentication:** none of the UE or Blender bridges authenticate, and they run arbitrary Python. Keep all of them on localhost.
- **Moving target:** official Unreal MCP is Experimental on a Preview engine, so its APIs may change before the 2027 release. Don't move the main project to 5.9.
- **Unverified points:** whether 5.8 has any form of official MCP (I didn't check); runreal's last commit date; the Blender Lab add-on's Claude Code setup and license.
- **mcp-for-blender licence:** it changed to GPL-3.0. That's fine as a tool, but don't vendor its code into `studio/`. A secondary blog still calls it MIT; the repo says GPL-3.0.
- **Bus factor:** unreal-engine-mcp has one maintainer, and its whole release history spans 2026-07-29 to 07-31.

## Sources (seen 2026-12-11)
- [Unreal MCP in Unreal Editor (UE 5.9 docs)](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor)
- [UE 5.9 release notes](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-9-release-notes)
- [Maverickframe: UE latest version (5.8 stable, 5.9 Preview)](https://maverickframe.com/blog/unreal-engine-latest-version/)
- [Digital Production: UE 5.9 Preview](https://digitalproduction.com/2026/11/16/unreal-engine-5-9-preview-agents-canvas-and-a-browser-sized-ambition/)
- [Remote Control quick start](https://dev.epicgames.com/documentation/en-us/unreal-engine/remote-control-quick-start-for-unreal-engine)
- [runreal/unreal-mcp](https://github.com/runreal/unreal-mcp)
- [unreal-engine-mcp 0.10.0 on PyPI](https://pypi.org/project/unreal-engine-mcp/0.10.0/) and [0.6.0](https://pypi.org/project/unreal-engine-mcp/0.6.0/)
- [Blender MCP server (blender.org)](https://www.blender.org/?p=96198), [Blender Lab](https://blender.org/lab)
- [Claude connector: Blender](https://claude.com/connectors/blender)
- [ahujasid/blender-mcp (mcp-for-blender)](https://github.com/ahujasid/blender-mcp)
- [mcpservers.org Blender MCP](https://mcpservers.org/servers/blender-mcp): this listing is the official Blender Lab server, not ahujasid's
- [MCP Playground: Blender Lab vs MCP for Blender](https://mcpplaygroundonline.com/blog/blender-mcp-server.md) (secondary)
