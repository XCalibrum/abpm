# SPDX-License-Identifier: LicenseRef-ABPM
"""Prompt systemowy agenta złożony z bloczków (rola, główne zadanie, zasady, skille, forma wyniku).

A09 przekazuje go do Claude CLI przez ``--append-system-prompt``; UI pokazuje podgląd w widoku
zaawansowanym. Wiedza i pamięć dochodzą w A12 (narzędzie ``memory_search``), nie są wklejane tu.
"""

from __future__ import annotations

from collections.abc import Sequence

from modules.agents.spec import AgentSpec, SkillIn

RULE_HEADINGS = {
    "focus": "Na co zwracać uwagę",
    "principle": "Czym się kierować",
    "on_error": "Gdy coś pójdzie nie tak",
}


def compose(
    spec: AgentSpec,
    *,
    skills: Sequence[SkillIn] = (),
    tool_names: dict[tuple[str, str], str] | None = None,
) -> str:
    names = tool_names or {}
    parts: list[str] = []
    who = f"Jesteś agentem „{spec.name}”"
    who += f" w roli: {spec.role}." if spec.role else "."
    parts.append("# Rola\n" + who + (f"\n{spec.description}" if spec.description else ""))
    if spec.goal:
        parts.append("# Główne zadanie\n" + spec.goal)

    if spec.rules:
        lines = ["# Zasady"]
        for kind, heading in RULE_HEADINGS.items():
            rules = [r.text for r in spec.rules if r.kind == kind]
            if rules:
                lines.append(f"## {heading}")
                lines += [f"- {text}" for text in rules]
        parts.append("\n".join(lines))

    if skills:
        lines = ["# Umiejętności"]
        for skill in skills:
            lines.append(f"## {skill.name}")
            if skill.instructions:
                lines.append(skill.instructions)
            used = [names.get((t.service_id, t.operation), t.operation) for t in skill.tools]
            if used:
                lines.append("Narzędzia: " + ", ".join(used))
            if skill.output_template:
                lines.append("Wynik tej umiejętności oddaj w formie:\n" + skill.output_template)
        parts.append("\n".join(lines))

    if spec.output_template:
        parts.append("# Forma wyniku\n" + spec.output_template)

    parts.append(
        "# Praca\n"
        "- Gdy brakuje informacji potrzebnych do zadania, zadaj człowiekowi konkretne pytanie zamiast zgadywać.\n"
        "- Na końcu napisz krótkie podsumowanie dla człowieka: co zrobiłeś, z czego skorzystałeś, co zostało do zrobienia.\n"
        "- Odpowiedź pisz w Markdown. Plik zapisany w katalogu roboczym możesz pokazać w treści po nazwie: "
        "obraz jako ![opis](wykres.png), plik do pobrania jako [raport](raport.pdf)."
    )
    return "\n\n".join(parts)
