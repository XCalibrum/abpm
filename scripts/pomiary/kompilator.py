# SPDX-License-Identifier: LicenseRef-ABPM
"""Plan 06, etap 1: czy kroki agentów powtarzają się na tyle, żeby opłacało się je kompilować.

Bez AI, tylko biblioteka standardowa, baza SQLite otwierana do odczytu. Raport zawiera liczby, nazwy narzędzi
i identyfikatory, nigdy danych z przebiegów.

    python -X utf8 scripts/pomiary/kompilator.py [ścieżka do abpm.db]
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HOT = 20  # tyle podobnych śladów tworzy grupę wartą programu
THRESHOLD = 0.10  # poniżej tego udziału kroków z gorącą grupą plan porzucamy

DEFAULT_DB = Path(__file__).resolve().parents[2] / "backend" / "var" / "abpm.db"


def shape(value: Any) -> str:
    """Kształt argumentów: klucze i typy, bez wartości."""
    if isinstance(value, dict):
        return "{" + ",".join(f"{k}:{shape(v)}" for k, v in sorted(value.items())) + "}"
    if isinstance(value, list):
        return "[" + ",".join(sorted({shape(v) for v in value})) + "]"
    return type(value).__name__


def scriptable(spec: dict[str, Any], step_id: str) -> bool:
    """Jak ``repair.doctor.scriptable``, a do tego bramka prowadzona przez agenta zostaje przy agencie."""
    step = next((x for x in spec.get("steps", []) if x.get("id") == step_id), None)
    return (
        step is not None
        and step.get("kind", "task") == "task"
        and not (step.get("approval") or step.get("ask_human"))
        and not any(
            e.get("source") == step_id and e.get("kind") == "rework"
            for e in spec.get("edges", [])
        )
    )


def collect(db: sqlite3.Connection) -> list[dict[str, Any]]:
    """Kroki (proces, wersja, krok) z ich udanymi śladami."""
    calls: dict[str, list[tuple[str, str]]] = {}
    for run_id, data in db.execute(
        "select run_id, data from run_events where kind = 'tool_use' order by run_id, seq"
    ):
        event = json.loads(data)
        calls.setdefault(run_id, []).append(
            (str(event.get("name", "")), shape(event.get("input")))
        )

    steps: dict[tuple[str, int, str], dict[str, Any]] = {}
    rows = db.execute(
        "select p.process_id, p.process_version, s.step_id, s.agent_run_id, p.spec, a.tokens"
        " from process_step_runs s"
        " join process_runs p on p.id = s.run_id"
        " join agent_runs a on a.id = s.agent_run_id"
        " where s.kind = 'task' and s.status = 'done' and s.voided = 0 and p.world_id is null"
    )
    for process_id, version, step_id, agent_run_id, spec, tokens in rows:
        step = steps.setdefault(
            (process_id or "", version, step_id),
            {
                "process": process_id or "",
                "version": version,
                "step": step_id,
                "eligible": scriptable(json.loads(spec), step_id),
                "traces": [],
            },
        )
        step["traces"].append((tuple(calls.get(agent_run_id, [])), int(tokens or 0)))
    return list(steps.values())


def analyse(steps: list[dict[str, Any]], hot: int = HOT) -> dict[str, Any]:
    """Grupa ścisła: te same narzędzia w tej samej kolejności i o tym samym kształcie argumentów.
    Grupa luźna: ten sam zbiór narzędzi (górna granica tego, co dałoby się uogólnić)."""
    out = []
    for step in steps:
        strict = Counter(trace for trace, _ in step["traces"])
        loose = Counter(frozenset(n for n, _ in trace) for trace, _ in step["traces"])
        hot_strict = {k for k, n in strict.items() if n >= hot}
        hot_loose = {k for k, n in loose.items() if n >= hot}
        tokens = [(trace, n) for trace, n in step["traces"]]
        out.append(
            {
                **{k: step[k] for k in ("process", "version", "step", "eligible")},
                "traces": len(step["traces"]),
                "strict": max(strict.values()),
                "loose": max(loose.values()),
                "tools": sorted({n for n, _ in strict.most_common(1)[0][0]}),
                "tokens": sum(n for _, n in tokens),
                "tokens_strict": sum(n for t, n in tokens if t in hot_strict)
                if step["eligible"]
                else 0,
                "tokens_loose": sum(
                    n for t, n in tokens if frozenset(x for x, _ in t) in hot_loose
                )
                if step["eligible"]
                else 0,
            }
        )
    total = len(out)
    tokens_all = sum(s["tokens"] for s in out)

    def part(key: str) -> dict[str, Any]:
        found = [s for s in out if s["eligible"] and s[key] >= hot]
        return {
            "steps": len(found),
            "share": len(found) / total if total else 0.0,
            "token_share": sum(s[f"tokens_{key}"] for s in found) / tokens_all
            if tokens_all
            else 0.0,
            "without_tools": sum(not s["tools"] for s in found),
        }

    return {
        "steps": out,
        "total": total,
        "eligible": sum(s["eligible"] for s in out),
        "traces": sum(s["traces"] for s in out),
        "most_traces": max((s["traces"] for s in out), default=0),
        "strict": part("strict"),
        "loose": part("loose"),
    }


def report(result: dict[str, Any]) -> str:
    lines = [
        f"Kroki agentów (proces, wersja, krok): {result['total']}, w tym kwalifikujące się: {result['eligible']}",
        f"Udane ślady: {result['traces']}, najwięcej na jednym kroku: {result['most_traces']}",
    ]
    for key, name in (("strict", "ścisłe"), ("loose", "luźne")):
        p = result[key]
        lines.append(
            f"Grupy {name} od {HOT} śladów: {p['steps']} kroków ({p['share']:.0%}), "
            f"{p['token_share']:.0%} tokenów tych kroków, bez narzędzi: {p['without_tools']}"
        )
    lines.append("")
    lines.append(
        "Ślady | ścisła | luźna | kwalif. | narzędzia najczęstszej drogi | proces wersja krok"
    )
    for s in sorted(result["steps"], key=lambda s: -s["traces"])[:20]:
        lines.append(
            f"{s['traces']:5} | {s['strict']:6} | {s['loose']:5} | {'tak' if s['eligible'] else 'nie':7} | "
            f"{', '.join(s['tools']) or '(brak)'} | {s['process'][:8]} {s['version']} {s['step']}"
        )
    lines.append("")
    if result["most_traces"] < HOT:
        lines.append(
            f"Za mało danych: żaden krok nie ma {HOT} udanych przebiegów, progu nie da się ocenić."
        )
    elif result["loose"]["share"] < THRESHOLD:
        lines.append(
            "Wniosek: poniżej progu nawet przy grupach luźnych. Według planu porzucić."
        )
    elif result["strict"]["share"] < THRESHOLD:
        lines.append(
            "Wniosek: próg spełniony tylko przy grupach luźnych. Obejrzeć ślady przed etapem 2."
        )
    else:
        lines.append("Wniosek: próg spełniony. Etap 2 ma sens.")
    return "\n".join(lines)


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB
    if not path.is_file():
        raise SystemExit(f"Brak bazy: {path}")
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        print(report(analyse(collect(db))))
    finally:
        db.close()


if __name__ == "__main__":
    main()
