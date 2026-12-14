# SPDX-License-Identifier: LicenseRef-ABPM
"""Granice modułów (AGENT-COMMON §2): import innego modułu tylko przez jego ``__init__``.

Wyjątek: ``modules.<x>.deps`` (zależności FastAPI) oraz routery w ``app/main.py``.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ALLOWED_SUBMODULES = {"deps"}


def _imports(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "modules" and node.level == 0:
            out += [(node.lineno, f"modules.{a.name}") for a in node.names]  # from modules import x
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.append((node.lineno, node.module))
        elif isinstance(node, ast.Import):
            out += [(node.lineno, a.name) for a in node.names]
    return out


def test_modules_use_only_public_api_of_other_modules():
    violations = []
    for path in sorted((BACKEND / "modules").rglob("*.py")):
        rel = path.relative_to(BACKEND / "modules")
        if "tests" in rel.parts:
            continue
        own = rel.parts[0]
        for line, mod in _imports(path):
            parts = mod.split(".")
            if parts[0] != "modules" or len(parts) < 3 or parts[1] == own:
                continue
            if parts[2] not in ALLOWED_SUBMODULES:
                violations.append(f"modules/{rel.as_posix()}:{line} → {mod}")
    assert violations == [], "Import prywatnych plików innego modułu:\n" + "\n".join(violations)


def test_app_imports_only_public_api_and_routers():
    violations = []
    for path in sorted((BACKEND / "app").rglob("*.py")):
        for line, mod in _imports(path):
            parts = mod.split(".")
            if parts[0] == "modules" and len(parts) >= 3 and parts[2] not in {"router", "deps"}:
                violations.append(
                    f"app/{path.relative_to(BACKEND / 'app').as_posix()}:{line} → {mod}"
                )
    assert violations == [], "\n".join(violations)


def _manifests() -> dict[str, dict[str, object]]:
    out = {}
    for path in (BACKEND / "modules").glob("*/manifest.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[str(data["id"])] = data
    return out


def _declared(data: dict[str, object], field: str, id_to_name: dict[str, str]) -> set[str]:
    out = set()
    for entry in data.get(field, []) or []:  # type: ignore[union-attr]
        for token in str(entry).replace("(", " ").replace(",", " ").split():
            if token in id_to_name:
                out.add(id_to_name[token])
    return out


def test_manifests_declare_every_real_dependency():
    """Rzeczywiste importy (AST) muszą być zadeklarowane: logika w ``requires``,
    warstwa API (router/deps) w ``requires`` albo ``api_requires``."""
    manifests = {
        p.parent.name: json.loads(p.read_text(encoding="utf-8"))
        for p in (BACKEND / "modules").glob("*/manifest.json")
    }
    id_to_name = {str(d["id"]): name for name, d in manifests.items()}
    problems = []
    for name, data in manifests.items():
        logic: set[str] = set()
        api: set[str] = set()
        for path in (BACKEND / "modules" / name).rglob("*.py"):
            if "tests" in path.relative_to(BACKEND / "modules").parts:
                continue
            target = api if path.stem in {"router", "deps"} else logic
            for _, mod in _imports(path):
                parts = mod.split(".")
                if parts[0] == "modules" and len(parts) >= 2 and parts[1] != name:
                    target.add(parts[1])
        requires = _declared(data, "requires", id_to_name)
        api_requires = _declared(data, "api_requires", id_to_name)
        for dep in sorted(logic - requires):
            problems.append(f"{name}: logika używa {dep}, brak w requires")
        for dep in sorted(api - requires - api_requires):
            problems.append(f"{name}: API używa {dep}, brak w requires/api_requires")
    assert problems == [], "\n".join(problems)


def test_declared_dependencies_are_acyclic():
    manifests = _manifests()
    graph = {
        mid: {str(r).split()[0] for r in data.get("requires", []) if str(r).split()[0] in manifests}  # type: ignore[union-attr]
        for mid, data in manifests.items()
    }
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str, trail: list[str]) -> None:
        if node in done:
            return
        assert node not in visiting, "Cykl zależności: " + " → ".join([*trail, node])
        visiting.add(node)
        for dep in graph[node]:
            visit(dep, [*trail, node])
        visiting.discard(node)
        done.add(node)

    for node in graph:
        visit(node, [])


#: elementy konfiguracji, które muszą mieć twórcę i ostatniego edytującego (plan todo/wersjonowanie.md)
AUDITED_TABLES = {
    "agents",
    "library_skills",
    "library_knowledge",
    "processes",
    "services",
    "mcp_servers",
    "credentials",
    "object_defs",
    "pages",
    "form_templates",
    "trigger_services",
    "folders",
}


def test_config_elements_carry_creator_and_last_editor():
    import app.models  # noqa: F401 — rejestruje tabele w metadanych
    from app.core.db import Base

    for name in AUDITED_TABLES:
        columns = set(Base.metadata.tables[name].columns.keys())
        missing = {"created_by", "updated_by", "created_at", "updated_at"} - columns
        assert not missing, f"Tabela {name} nie ma pól {sorted(missing)} (domieszka Audited)"
