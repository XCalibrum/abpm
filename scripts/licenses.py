# SPDX-License-Identifier: LicenseRef-ABPM
"""Licencje zależności dostarczanych z XBPM (bez narzędzi developerskich).

Uruchamiaj interpreterem z zainstalowanym backendem:
    backend/.venv/Scripts/python scripts/licenses.py          # zapisuje THIRD-PARTY-NOTICES.md
    backend/.venv/Scripts/python scripts/licenses.py --check  # kończy się błędem przy niedozwolonej licencji
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {
    "MIT",
    "MIT-0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "0BSD",
    "Apache-2.0",
    "ISC",
    "MPL-2.0",
    "PSF-2.0",
}
#: nazwy z klasyfikatorów i starych metadanych sprowadzone do identyfikatorów SPDX
ALIASES = {
    "MIT License": "MIT",
    "BSD License": "BSD-3-Clause",
    "Apache Software License": "Apache-2.0",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
    "PSFL": "PSF-2.0",
}


def _spdx(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    if expression := meta.get("License-Expression"):
        return str(expression)
    for classifier in meta.get_all("Classifier") or []:
        if classifier.startswith("License ::"):
            name = classifier.split("::")[-1].strip()
            return ALIASES.get(name, name)
    first = (meta.get("License") or "").strip().split("\n")[0]
    return ALIASES.get(first, first) or "nieznana"


def python_packages() -> dict[str, tuple[str, str]]:
    project = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    todo = [Requirement(d) for d in project["project"]["dependencies"]]
    seen: set[tuple[str, tuple[str, ...]]] = set()
    found: dict[str, tuple[str, str]] = {}
    while todo:
        requirement = todo.pop()
        name = re.sub(r"[-_.]+", "-", requirement.name).lower()
        extras = tuple(sorted(requirement.extras))
        if (name, extras) in seen:
            continue
        seen.add((name, extras))
        dist = metadata.distribution(name)
        found[name] = (dist.version, _spdx(dist))
        for raw in dist.requires or []:
            child = Requirement(raw)
            if child.marker is None or any(
                child.marker.evaluate({"extra": extra}) for extra in (extras or ("",))
            ):
                todo.append(child)
    return found


def npm_packages() -> dict[str, tuple[str, str]]:
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    return {
        path.split("node_modules/")[-1]: (info["version"], info.get("license", "nieznana"))
        for path, info in lock["packages"].items()
        if path and not info.get("dev")
    }


def allowed(expression: str) -> bool:
    """``A OR B`` wystarczy, że jedna jest dozwolona. ``A AND B`` wymaga obu."""
    options = re.split(r"\s+OR\s+", expression.strip("() "))
    return any(all(p.strip("() ") in ALLOWED for p in re.split(r"\s+AND\s+", o)) for o in options)


def render(sections: dict[str, dict[str, tuple[str, str]]]) -> str:
    lines = [
        "# Komponenty firm trzecich / Third-party notices",
        "",
        "XBPM korzysta z poniższych bibliotek na ich własnych licencjach. Pełne teksty licencji są częścią",
        "każdej paczki. Plik generuje `scripts/licenses.py`.",
        "",
        "Claude CLI i OpenHands SDK nie są dołączane do XBPM, instaluje się je osobno.",
        "",
        "Dodatek XBPM Voice (osobne repozytorium XCalibrum/xbpm-voice) pobiera model NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0, autor NVIDIA,",
        "eksport ONNX: istupakov) oraz bibliotekę onnx-asr (MIT) z zależnościami (ONNX Runtime, MIT).",
    ]
    for title, packages in sections.items():
        lines += ["", f"## {title}", "", "| Pakiet | Wersja | Licencja |", "|---|---|---|"]
        lines += [f"| {n} | {v} | {lic} |" for n, (v, lic) in sorted(packages.items())]
    return "\n".join(lines) + "\n"


def main() -> int:
    sections = {"Backend (Python)": python_packages(), "Frontend (npm)": npm_packages()}
    bad = [
        f"{name} {version}: {lic}"
        for packages in sections.values()
        for name, (version, lic) in packages.items()
        if not allowed(lic)
    ]
    if bad:
        print("Licencje spoza listy dozwolonych:", *bad, sep="\n  ", file=sys.stderr)
        return 1
    if "--check" not in sys.argv:
        (ROOT / "THIRD-PARTY-NOTICES.md").write_text(render(sections), encoding="utf-8", newline="\n")
    print(", ".join(f"{title}: {len(p)}" for title, p in sections.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
