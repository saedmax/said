"""Checks the agent team files: valid frontmatter, skills exist, roster lists every agent.

Run: python -m pytest studio/team -q   (no third-party deps besides pytest)
"""
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AGENTS = os.path.join(REPO, ".claude", "agents")
SKILLS = os.path.join(REPO, ".claude", "skills")
ROSTER = os.path.join(REPO, "studio", "team", "ROSTER.md")
COLORS = {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"}


def frontmatter(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "%s: no frontmatter" % path
    fields, key = {}, None
    for line in m.group(1).splitlines():
        if line.startswith("  - ") and key:
            fields.setdefault(key, []).append(line[4:].strip())
        elif ":" in line and not line.startswith(" "):
            key, _, val = line.partition(":")
            key, val = key.strip(), val.strip()
            fields[key] = val if val else []
    return fields, text[m.end():]


def agent_files():
    return sorted(f for f in os.listdir(AGENTS) if f.endswith(".md"))


def test_agents_have_required_fields():
    for f in agent_files():
        fm, body = frontmatter(os.path.join(AGENTS, f))
        assert fm.get("name") == f[:-3], f
        assert len(fm.get("description", "")) > 40, f
        assert fm.get("color", "cyan") in COLORS, f
        assert body.strip(), f


def test_preloaded_skills_exist():
    for f in agent_files():
        fm, _ = frontmatter(os.path.join(AGENTS, f))
        for skill in fm.get("skills", []) or []:
            assert os.path.isfile(os.path.join(SKILLS, skill, "SKILL.md")), (f, skill)


def test_skills_have_name_and_description():
    for d in sorted(os.listdir(SKILLS)):
        fm, _ = frontmatter(os.path.join(SKILLS, d, "SKILL.md"))
        assert fm.get("name") == d and fm.get("description"), d


def test_mcp_tools_match_servers():
    for f in agent_files():
        fm, _ = frontmatter(os.path.join(AGENTS, f))
        servers = set(fm.get("mcpServers", []) or [])
        for server in re.findall(r"mcp__(\w+?)__\*", fm.get("tools", "")):
            assert server in servers, (f, server)


def test_roster_lists_every_agent():
    roster = open(ROSTER, encoding="utf-8").read()
    for f in agent_files():
        assert "`%s`" % f[:-3] in roster, f


def test_at_least_five_blender_agents():
    assert len([f for f in agent_files() if f.startswith("blender-")]) >= 5


def test_handoffs_name_real_agents():
    names = {f[:-3] for f in agent_files()}
    for f in agent_files():
        _, body = frontmatter(os.path.join(AGENTS, f))
        for ref in re.findall(r"`([a-z]+(?:-[a-z]+)+)`", body):
            if ref.startswith(("blender-", "qa-", "unreal-", "game-", "build-")) and ref not in {"blender-mcp-setup", "blender-headless", "blender-game-asset-pipeline"}:
                assert ref in names, (f, ref)
