# SPDX-License-Identifier: LicenseRef-ABPM
"""A33 — komendy lokalne uruchamiane przez agentów. Publiczne API modułu."""

from modules.local_commands.models import LocalCommand
from modules.local_commands.runner import Result, build_argv, run
from modules.local_commands.service import (
    delete,
    describe_tool,
    existing_ids,
    export_spec,
    get,
    is_skill_ref,
    list_commands,
    parse,
    save,
)
from modules.local_commands.spec import (
    SKILL_PREFIX,
    TOOL_PREFIX,
    CommandSpec,
    Param,
    skill_ref,
    tool_name,
)

__all__ = [
    "SKILL_PREFIX",
    "TOOL_PREFIX",
    "CommandSpec",
    "LocalCommand",
    "Param",
    "Result",
    "build_argv",
    "delete",
    "describe_tool",
    "existing_ids",
    "export_spec",
    "get",
    "is_skill_ref",
    "list_commands",
    "parse",
    "run",
    "save",
    "skill_ref",
    "tool_name",
]
