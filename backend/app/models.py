# SPDX-License-Identifier: LicenseRef-ABPM
"""Rejestracja tabel wszystkich modułów w ``Base.metadata`` (Alembic, testy).

Każdy moduł z encjami eksportuje je w swoim ``__init__``; import pakietu rejestruje tabele.
"""

from __future__ import annotations

import modules.agents
import modules.artifacts
import modules.audit
import modules.autonomy
import modules.builder
import modules.chat
import modules.comments
import modules.compiler
import modules.credentials
import modules.effects
import modules.engine
import modules.external_api
import modules.files
import modules.form_library
import modules.forms
import modules.guests
import modules.guides
import modules.harvester
import modules.human
import modules.identity
import modules.immunity
import modules.knowledge
import modules.library
import modules.local_commands
import modules.mail
import modules.mcp_gateway
import modules.objects
import modules.pages
import modules.presence
import modules.processes
import modules.quick_actions
import modules.repair
import modules.runtime
import modules.services
import modules.settings
import modules.sharing
import modules.sources
import modules.traces
import modules.transfer
import modules.translations
import modules.triggers
import modules.twin
import modules.view_assistant

REGISTERED = (
    modules.identity,
    modules.audit,
    modules.settings,
    modules.credentials,
    modules.services,
    modules.mcp_gateway,
    modules.agents,
    modules.runtime,
    modules.chat,
    modules.artifacts,
    modules.processes,
    modules.human,
    modules.engine,
    modules.knowledge,
    modules.files,
    modules.objects,
    modules.quick_actions,
    modules.pages,
    modules.triggers,
    modules.builder,
    modules.repair,
    modules.sources,
    modules.mail,
    modules.form_library,
    modules.library,
    modules.guides,
    modules.transfer,
    modules.sharing,
    modules.comments,
    modules.translations,
    modules.effects,
    modules.traces,
    modules.immunity,
    modules.autonomy,
    modules.compiler,
    modules.harvester,
    modules.presence,
    modules.twin,
    modules.view_assistant,
    modules.guests,
)
