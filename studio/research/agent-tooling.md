# Tools for building AI agents for the studio

Date: 2026-12-11. Quick map of what to use, and why.

## 1. Where agents live (pick by need)

| Tool | Use for | Notes |
|---|---|---|
| **Claude Code subagents** (`.claude/agents/*.md`) | Specialist helpers inside Claude Code (researchers, reviewers) | Frontmatter: `name`, `description`, `tools`, `model`, `memory` (`project` = `.claude/agent-memory/<name>/`), `skills`, `mcpServers`, `effort`, `maxTurns`. [Docs](https://code.claude.com/docs/en/subagents) |
| **Skills** (`.claude/skills/<name>/SKILL.md`) | Repeatable procedures (e.g. "export anim from Blender to UE") | Loaded on demand by description. Can preload into a subagent via `skills:`. [Docs](https://code.claude.com/docs/en/agent-sdk/skills) |
| **Claude Agent SDK** (Python / TS) | Standalone agent apps and scripts (CI bots, batch jobs) | Same engine as Claude Code. Loads the same `.claude/agents` and skills with `setting_sources=["project"]`. [Blog](https://claude.com/blog/building-agents-with-the-claude-agent-sdk) |
| **MCP servers** | Give agents hands: editors, tools, services | Add with `claude mcp add ...` or per-agent `mcpServers:` |
| **Other frameworks** (LangGraph, OpenAI Agents SDK, CrewAI) | Only if needed later | Our earlier repo work used LangGraph. For the studio, Claude Code + SDK covers it. [Comparison](https://www.langchain.com/resources/ai-agent-frameworks) |

## 2. MCP servers that matter for us

| Server | Status (Dec 2026) | Use now? |
|---|---|---|
| **Unreal MCP (Epic, official)** | UE 5.9 Preview, Experimental. HTTP `127.0.0.1:8000/mcp`. Writes `.mcp.json` for Claude Code. [Docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor) | Test in a 5.9 Preview copy only |
| **runreal/unreal-mcp** | MIT, UE 5.4+, uses UE Python remote execution. [Repo](https://github.com/runreal/unreal-mcp) | Yes, on stable UE |
| **unreal-engine-mcp** (PyPI) | 0.10.0, broad tool set, one maintainer. [PyPI](https://pypi.org/project/unreal-engine-mcp/0.10.0/) | Yes, as alternative |
| **mcp-for-blender** (ahujasid) | GPL-3.0, Blender 3.0+, telemetry on by default. [Repo](https://github.com/ahujasid/blender-mcp) | Yes |
| **Blender Lab MCP (official)** | Blender 5.1+, runs LLM code with no guards. [Page](https://www.blender.org/?p=96198) | Watch |

Safety: none of these bridges authenticate and they run arbitrary Python. Keep them on localhost. Save work before agent sessions.

## 3. What this PR adds

- `.claude/agents/gamedev-tech-researcher.md`: researches game-dev tech and tools.
- `.claude/agents/game-studio-researcher.md`: researches how studios work (roles, pipelines, production phases).
- Both: web search + fetch, write a dated report to `studio/research/reports/`, keep project memory in `.claude/agent-memory/<name>/MEMORY.md`.
- Two sample reports from a first run of each agent.

## 4. How to use

In Claude Code, in this repo:

```
> use gamedev-tech-researcher: best way to do foot IK in UE5 for football
> use game-studio-researcher: how do studios run playtests for sports games
```

Or from the Agent SDK (Python):

```python
from claude_agent_sdk import query, ClaudeAgentOptions
opts = ClaudeAgentOptions(cwd="path/to/said", setting_sources=["project"])
async for m in query(prompt="Use the gamedev-tech-researcher agent: <question>", options=opts):
    print(m)
```

## 5. Next ideas

- Skill `ue-blender-mcp-setup`: one-shot Windows setup of the MCP servers above.
- Scheduled weekly run of the tech researcher on "UE / Blender / MCP news".

## 6. Studio team (added)

Ten more agents (designer, Unreal programmer, QA, build/release, six Blender
specialists) and five skills. See `studio/team/ROSTER.md`.
