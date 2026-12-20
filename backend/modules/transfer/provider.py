# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport agenta w formacie dostawcy (Claude Code, GitHub Copilot, Cursor, AGENTS.md) jako archiwum ZIP.

Archiwum rozpakowuje się w katalogu projektu: agent i jego skille lądują tam, gdzie szuka ich narzędzie
dostawcy. Do pliku trafiają tylko treści (rola, zadanie, zasady, instrukcje skilli). Narzędzia, serwery MCP,
wiedza i poświadczenia z XBPM zostają poza nim, ich lista jest w ``README.md``.
"""

from __future__ import annotations

import io
import json
import re
import unicodedata
import zipfile

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from modules import agents
from modules.agents import prompt
from modules.agents.spec import AgentSpec, SkillIn
from modules.identity import Principal, access

#: dostawca → (nazwa do pokazania, katalog agentów, przyrostek pliku agenta, katalog skilli)
PROVIDERS: dict[str, dict[str, str]] = {
    "claude-cli": {
        "label": "Claude Code",
        "agents": ".claude/agents",
        "suffix": ".md",
        "skills": ".claude/skills",
    },
    "copilot-cli": {
        "label": "GitHub Copilot",
        "agents": ".github/agents",
        "suffix": ".agent.md",
        "skills": ".github/skills",
    },
    "cursor-cli": {
        "label": "Cursor",
        "agents": ".cursor/agents",
        "suffix": ".md",
        "skills": ".cursor/skills",
    },
    "openai-compatible": {
        "label": "AGENTS.md",
        "agents": "",
        "suffix": "",
        "skills": ".agents/skills",
    },
}
_LETTERS = str.maketrans({"ł": "l", "Ł": "L"})


def slug(name: str, taken: set[str], fallback: str) -> str:
    """Nazwa katalogu lub pliku: małe litery ASCII i myślniki, unikalna w obrębie archiwum."""
    plain = (
        unicodedata.normalize("NFKD", name.translate(_LETTERS)).encode("ascii", "ignore").decode()
    )
    base = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60] or fallback
    out, n = base, 2
    while out in taken:
        out, n = f"{base}-{n}", n + 1
    taken.add(out)
    return out


def _quote(text: str) -> str:
    """Wartość frontmatter w jednej linii (JSON jest poprawnym napisem YAML)."""
    return json.dumps(" ".join(text.split()), ensure_ascii=False)


def _front(fields: dict[str, str | None]) -> str:
    lines = [f"{k}: {v}" for k, v in fields.items() if v]
    return "---\n" + "\n".join(lines) + "\n---\n\n"


def skill_md(skill: SkillIn, name: str) -> str:
    first = next((ln.strip() for ln in skill.instructions.splitlines() if ln.strip()), "")
    description = first[:200] or f"Umiejętność {skill.name}"
    body = skill.instructions.strip()
    if skill.output_template:
        body += "\n\n## Forma wyniku\n" + skill.output_template.strip()
    return (
        _front({"name": name, "description": _quote(description)}) + f"# {skill.name}\n\n{body}\n"
    )


def agent_md(spec: AgentSpec, provider: str, skill_slugs: list[str]) -> str:
    body = prompt.compose(spec)
    if provider == "openai-compatible":
        text = body
        if skill_slugs:
            text += "\n\n# Umiejętności\n" + "\n".join(
                f"- `{PROVIDERS[provider]['skills']}/{s}/SKILL.md`" for s in skill_slugs
            )
        return text + "\n"
    description = spec.description or spec.role or f"Agent {spec.name}"
    fields: dict[str, str | None] = {"name": _quote(spec.name), "description": _quote(description)}
    if provider == "claude-cli":
        if spec.model:
            fields["model"] = spec.model
        if skill_slugs:
            fields["skills"] = "[" + ", ".join(skill_slugs) + "]"
    elif provider == "copilot-cli" and spec.model:
        fields["model"] = _quote(spec.model)
    elif provider == "cursor-cli" and spec.model:
        fields["model"] = spec.model
    return _front(fields) + body + "\n"


def _readme(spec: AgentSpec, provider: str, skills: list[SkillIn], omitted: int) -> str:
    label = PROVIDERS[provider]["label"]
    lines = [
        f"# {spec.name}",
        "",
        f"Agent z XBPM w formacie {label}. Rozpakuj archiwum w katalogu projektu.",
        "",
        "Poza archiwum zostają elementy XBPM, których ten format nie przenosi: narzędzia usług, serwery MCP,",
        "źródła wiedzy, poświadczenia, sub-agenci i pamięć agenta. Podłącz je po stronie dostawcy.",
    ]
    extras = [s.name for s in skills if s.tools or s.mcp_servers or s.knowledge or s.builtin_tools]
    if extras:
        lines += ["", "Skille korzystające z takich elementów:", *[f"- {n}" for n in extras]]
    if omitted:
        lines += ["", f"Pominięte skille, do których nie masz dostępu: {omitted}."]
    return "\n".join(lines) + "\n"


async def export_agent(
    s: AsyncSession, actor: Principal, agent_id: str, provider: str | None = None
) -> tuple[str, bytes]:
    """Zwraca nazwę pliku i bajty archiwum ZIP. ``provider`` domyślnie bierze się z wykonawcy agenta."""
    agent = await agents.get(s, agent_id)
    access.ensure_view(actor, agent, "agenta")
    spec = AgentSpec.model_validate(agent.spec)
    chosen = provider or spec.runtime
    if chosen not in PROVIDERS:
        raise NotFound("dostawca", chosen)
    cfg = PROVIDERS[chosen]
    taken: set[str] = set()
    skills: list[SkillIn] = []
    omitted = 0
    slugs: list[str] = []
    files: dict[str, str] = {}
    for skill_id in spec.skills:
        row = await agents.get_skill(s, skill_id)
        try:
            access.ensure_view(actor, row, "skilla")
        except Exception:  # cudzy prywatny skill: bez niego, z adnotacją w README
            omitted += 1
            continue
        skill = agents.as_skill_in(row)
        name = slug(skill.name, taken, "skill")
        skills.append(skill)
        slugs.append(name)
        files[f"{cfg['skills']}/{name}/SKILL.md"] = skill_md(skill, name)
    agent_slug = slug(spec.name, set(), "agent")
    if cfg["agents"]:
        files[f"{cfg['agents']}/{agent_slug}{cfg['suffix']}"] = agent_md(spec, chosen, slugs)
    else:
        files["AGENTS.md"] = agent_md(spec, chosen, slugs)
    files["README.md"] = _readme(spec, chosen, skills, omitted)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, text in files.items():
            z.writestr(path, text.encode("utf-8"))
    return f"{agent_slug}-{chosen}.zip", buf.getvalue()
