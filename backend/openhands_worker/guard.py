# SPDX-License-Identifier: LicenseRef-ABPM
"""Straż ścieżek dla narzędzi plikowych OpenHands (``file_editor``, ``glob``, ``grep``).

``LocalWorkspace`` SDK nie ogranicza dostępu do dysku, więc narzędzia plikowe są zastąpione
podklasami o tych samych nazwach (model widzi ``file_editor``, ``glob``, ``grep``), których
wykonawca najpierw sprawdza ścieżkę:
- odczyt (``view``, ``glob``, ``grep``): katalog roboczy i katalogi wiedzy,
- zapis (``create``, ``str_replace``, ``insert``, ``undo_edit``): tylko katalog roboczy i tylko,
  gdy agent ma grupę „zapis plików”.
Odmowa wraca do modelu jako wynik narzędzia z błędem (widoczny w zdarzeniach przebiegu).
Polecenia powłoki (``terminal``) startują w katalogu roboczym, bez gwarancji izolacji.
Korzenie idą w ``params`` narzędzia, więc zapisują się w stanie rozmowy i działają po wznowieniu.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from openhands.sdk.tool import ToolExecutor, register_tool
from openhands.tools.file_editor import FileEditorTool
from openhands.tools.file_editor.definition import FileEditorObservation
from openhands.tools.glob import GlobTool
from openhands.tools.glob.definition import GlobObservation
from openhands.tools.grep import GrepTool
from openhands.tools.grep.definition import GrepObservation

READ_COMMANDS = {"view"}
#: nazwa w rejestrze SDK → nazwa widoczna dla modelu
REGISTERED = {"abpm_file_editor": "file_editor", "abpm_glob": "glob", "abpm_grep": "grep"}


class Roots:
    def __init__(
        self,
        workdir: str,
        read_dirs: Sequence[str] = (),
        writable: bool = False,
        write_dirs: Sequence[str] = (),
    ) -> None:
        self.workdir = Path(workdir).resolve()
        self.write = [self.workdir, *(Path(d).resolve() for d in write_dirs)]
        self.read = [*self.write, *(Path(d).resolve() for d in read_dirs)]
        self.writable = writable

    def _resolve(self, raw: str | None) -> Path:
        path = Path(raw) if raw else self.workdir
        return (path if path.is_absolute() else self.workdir / path).resolve()

    def denial(self, path: str | None, *, write: bool) -> str | None:
        """Powód odmowy po polsku albo ``None``, gdy ścieżka jest dozwolona."""
        target = self._resolve(path)
        if write:
            if not self.writable:
                return "Agent nie ma uprawnienia do zapisu plików."
            if any(target == root or root in target.parents for root in self.write):
                return None
            return f"Zapis poza katalogiem roboczym i katalogiem agenta jest zabroniony: {target}"
        if any(target == root or root in target.parents for root in self.read):
            return None
        return f"Odczyt poza katalogiem roboczym i katalogami wiedzy jest zabroniony: {target}"


def action_denial(tool: str, action: Any, roots: Roots) -> str | None:
    if tool == "file_editor":
        command = str(getattr(action, "command", ""))
        return roots.denial(getattr(action, "path", None), write=command not in READ_COMMANDS)
    return roots.denial(getattr(action, "path", None), write=False)


def denied_observation(tool: str, action: Any, reason: str) -> Any:
    if tool == "file_editor":
        return FileEditorObservation.from_text(
            reason, is_error=True, command=action.command, path=action.path
        )
    cls = GlobObservation if tool == "glob" else GrepObservation
    extra = {"files": []} if tool == "glob" else {"matches": []}
    return cls.from_text(
        reason, is_error=True, pattern=action.pattern, search_path=str(action.path or ""), **extra
    )


class Guard(ToolExecutor):  # type: ignore[type-arg]
    def __init__(self, tool: str, inner: Any, roots: Roots) -> None:
        self.tool = tool
        self.inner = inner
        self.roots = roots

    def __call__(self, action: Any, conversation: Any = None) -> Any:
        reason = action_denial(self.tool, action, self.roots)
        if reason is not None:
            return denied_observation(self.tool, action, reason)
        return self.inner(action, conversation)

    def close(self) -> None:
        self.inner.close()


def _guard(tools: Sequence[Any], tool: str, params: dict[str, Any]) -> list[Any]:
    roots = Roots(
        params.get("workdir") or "",
        params.get("read_dirs") or (),
        bool(params.get("writable")),
        params.get("write_dirs") or (),
    )
    return [t.model_copy(update={"executor": Guard(tool, t.executor, roots)}) for t in tools]


class AbpmFileEditorTool(FileEditorTool):
    name = "file_editor"

    @classmethod
    def create(cls, conv_state: Any, **params: Any) -> Sequence[Any]:  # type: ignore[override]
        return _guard(FileEditorTool.create(conv_state), "file_editor", params)


class AbpmGlobTool(GlobTool):
    name = "glob"

    @classmethod
    def create(cls, conv_state: Any, **params: Any) -> Sequence[Any]:  # type: ignore[override]
        return _guard(GlobTool.create(conv_state), "glob", params)


class AbpmGrepTool(GrepTool):
    name = "grep"

    @classmethod
    def create(cls, conv_state: Any, **params: Any) -> Sequence[Any]:  # type: ignore[override]
        return _guard(GrepTool.create(conv_state), "grep", params)


register_tool("abpm_file_editor", AbpmFileEditorTool)
register_tool("abpm_glob", AbpmGlobTool)
register_tool("abpm_grep", AbpmGrepTool)
