# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontener zależności procesu API: baza, ustawienia i porty wstrzykiwane między modułami.

Moduły nie importują się „w górę” — implementacje portów (np. runtime agenta dla silnika,
sprawdzenia użycia poświadczeń przez usługi) są składane tutaj.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app import (
    command_tools,
    cooperation,
    deletes,
    element_refs,
    graphics,
    icon_access,
    mail_tools,
)
from app.core import crypto, db_target, local_dirs
from app.core.config import Settings
from app.core.db import Database
from app.core.outbound import HttpFactory, OutboundPolicy
from app.guest_ports import TRIGGER as GUEST_TRIGGER
from app.guest_ports import (
    GuestMail,
    GuestSourcePort,
    PageGuestsPort,
    TriggerSubjects,
)
from app.knowledge_elements import KnowledgeElements
from app.mail_auth import CredentialMailAuth
from app.mail_auth import credential_usage as mail_credential_usage
from app.mail_content import MailContent
from modules import (
    agents,
    artifacts,
    autonomy,
    builder,
    compiler,
    effects,
    files,
    human,
    immunity,
    knowledge,
    library,
    mail,
    mcp_gateway,
    objects,
    pages,
    traces,
    view_assistant,
)
from modules import guests as guests_module
from modules import runtime as runtime_module
from modules import services as services_module
from modules import sources as sources_module
from modules import triggers as triggers_module
from modules.chat import task_assistant
from modules.credentials import CredentialStore, OAuthLogin, UsageCheck
from modules.engine import Engine, result_keeper
from modules.engine import checkpoints as engine_checkpoints
from modules.engine import excerpts as engine_excerpts
from modules.engine import history as engine_history
from modules.engine import links as engine_links
from modules.engine import scope as engine_scope
from modules.harvester import CALL_KIND as HARVEST_CALL
from modules.harvester import Harvester
from modules.human import TaskListener
from modules.quick_actions import RecordTriggers
from modules.repair import Repair
from modules.runtime import RunContext, RunManager, delegation
from modules.services import ServiceGateway
from modules.sources import KnowledgeTools, SourceIndex
from modules.triggers import Triggers
from modules.twin import RecordLayer, Twins


@dataclass
class Container:
    settings: Settings
    db: Database
    credentials: CredentialStore
    oauth_login: OAuthLogin
    services: ServiceGateway
    runs: RunManager
    engine: Engine
    triggers: Triggers
    repair: Repair
    #: wyzwalacze rekordów (A34): proces po utworzeniu albo zmianie rekordu, start w tle po zapisie
    record_triggers: RecordTriggers
    #: ciche przewidywanie decyzji (A48), bez wpływu na procesy
    autonomy: autonomy.Observer
    compiler: compiler.Compiler
    harvester: Harvester
    #: bliźniak (A43): próby procesów w zamkniętym świecie
    twins: Twins
    #: poczekalnia skutków (A41): co czeka na wysłanie i da się jeszcze zatrzymać
    waiting: effects.WaitingRoom
    #: „Dane z XBPM”: indeks wektorowy rekordów obiektów (odświeżanie w tle na węźle prowadzącym)
    vectors: objects.VectorIndex
    #: indeks źródeł wiedzy (A27) i narzędzia agenta
    sources: SourceIndex
    knowledge_tools: KnowledgeTools
    #: klient wychodzący z polityką SSRF (m.in. logowanie domenowe)
    http: HttpFactory
    #: logowanie do skrzynki Poświadczeniem z sejfu
    mail_auth: mail.MailAuthPort
    #: wiadomości systemowe z wyglądem i tłumaczeniami
    mail_content: MailContent
    #: goście z kodem jednorazowym (A52)
    guests: guests_module.Guests
    page_guests: PageGuestsPort
    #: czym jest element z gośćmi, także elementy dodatków (podpina je ``addons``)
    guest_subjects: TriggerSubjects
    #: kto używa poświadczenia (blokada usunięcia) — moduły dopisują swoje sprawdzenia
    credential_usage: list[UsageCheck] = field(default_factory=list)
    #: właściciel elementu dodatku (teksty w innych językach), ustawia go moduł ``addons``
    addon_field_owner: Callable[[AsyncSession, str, str], Awaitable[str | None]] | None = None
    #: po odpowiedzi człowieka (A16) — np. silnik wznawia proces (A15)
    task_listeners: list[TaskListener] = field(default_factory=list)
    #: wbudowane narzędzia MCP XBPM (np. pamięć — A12), nazwa → narzędzie
    mcp_builtins: dict[str, mcp_gateway.BuiltinTool] = field(default_factory=dict)
    #: aplikacja FastAPI (po jej zbudowaniu): czat „Zarządzanie systemem” woła przez nią własne API
    app_ref: list[object] = field(default_factory=list)
    #: narzędzia MCP zależne od przepustki i bazy (komendy lokalne ``cmd_<id>``)
    mcp_dynamic: list[command_tools.Dynamic] = field(default_factory=list)

    async def close(self) -> None:
        # zdarzenia w tle (zapis do bazy) zatrzymane przed zamknięciem puli połączeń
        await self.triggers.shutdown()
        await self.record_triggers.drain()
        await self.autonomy.drain()
        await self.compiler.drain()
        await self.guests.drain()
        await self.waiting.shutdown()
        await self.services.close()
        await self.db.dispose()


def merge_builtins(
    *parts: dict[str, mcp_gateway.BuiltinTool],
) -> dict[str, mcp_gateway.BuiltinTool]:
    """Łączy rejestry narzędzi wbudowanych MCP; kolizja nazw = błąd przy starcie."""
    out: dict[str, mcp_gateway.BuiltinTool] = {}
    for part in parts:
        if clash := sorted(set(out) & set(part)):
            raise RuntimeError(f"Kolizja nazw narzędzi wbudowanych MCP: {', '.join(clash)}")
        out.update(part)
    return out


def build_container(settings: Settings) -> Container:
    crypto.configure(settings.resolved_secret_key(), settings.previous_secret_keys())
    local_dirs.configure(settings.data_dir, settings.knowledge_dirs)
    db = Database(db_target.effective_url(settings))
    policy = OutboundPolicy(
        allow_private=settings.outbound_allow_private,
        allow_loopback=settings.outbound_allow_loopback,
        deny_cidrs=tuple(settings.outbound_deny_cidrs),
        allow_hosts=tuple(settings.outbound_allow_hosts),
    )
    http = HttpFactory(policy)
    oauth_login = OAuthLogin(http)
    credentials = CredentialStore(db.sessionmaker, refresher=oauth_login.refresh)
    gateway = ServiceGateway(db.sessionmaker, http, credentials)
    objects.external.GATEWAY = gateway  # A22: rekordy obiektów zewnętrznych
    journal = effects.Journal(db.sessionmaker)
    waiting = effects.WaitingRoom(db.sessionmaker)
    gateway.effects = journal  # A41: co przebiegi zrobiły na zewnątrz
    gateway.waiting = waiting  # A41: skutki, które czekają i dają się zatrzymać
    gateway.traces = traces.Traces(db.sessionmaker)  # A44: wspólne odczyty usług
    gateway.watch = immunity.Watch(db.sessionmaker)  # A46: skąd pochodzą argumenty sterujące
    runs = RunManager(db.sessionmaker, settings, gateway)
    runs.post_run.append(artifacts.collector(db.sessionmaker))  # A17: pliki i linki z wyniku
    # A37: własna kopia plików w bibliotece (po A17, korzysta z jego wpisów)
    runs.post_run.append(library.collector(db.sessionmaker, Path(settings.data_dir), runs.runs_dir))

    async def source_agent(prompt: str, system: str) -> str:
        return await runs.complete_tracked(
            prompt, None, "Pobieranie wiedzy", system=system, kind="source_agent"
        )

    sources = SourceIndex(
        db.sessionmaker,
        http,
        gateway.credential_headers,
        runs.embed,
        runs.embedding_model,
        mcp=sources_module.gateway_ports(db.sessionmaker, gateway),
        complete=source_agent,
    )

    async def run_lineage(run_id: str) -> list[str]:
        return await runtime_module.lineage(db.sessionmaker, run_id)

    sources.lineage = run_lineage
    knowledge_tools = KnowledgeTools(db.sessionmaker, sources)
    remember = knowledge.collector(db.sessionmaker)

    async def remember_open(ctx: RunContext) -> None:
        # pamięć agenta jest wspólna: treść o zawężonych odbiorcach do niej nie trafia
        # kopia z ``fork_self`` zna rozmowę rodzica (także zawężone źródła), więc pamięć zapisuje tylko on
        if ctx.run_id in knowledge_tools.restricted_runs or ctx.fork:
            return
        if not await sources.knows_restricted(ctx.run_id):
            await remember(ctx)

    runs.post_run.append(remember_open)  # A12: pamięć po zadaniu
    runs.builtin_providers.append(
        sources_module.tools_for
    )  # A27: knowledge_search / knowledge_read
    runs.prompt_providers.append(sources_module.prompt_for)
    runs.builtin_providers.append(knowledge.tools_for)  # A12: memory_search / memory_save
    runs.builtin_providers.append(builder.tools_for)  # A21: Budowniczy XBPM (opt-in agenta)
    runs.prompt_providers.append(builder.guide_prompt_for)  # A21: tryb przewodnika
    runs.run_tool_providers.append(builder.page_helper_tools)  # A21: pomocnik w edytorze strony
    runs.scope_providers.append(engine_scope.scope_for_run)  # zawężenie narzędzi kroku procesu
    runs.restriction_providers.append(engine_checkpoints.restriction_for_run)  # punkt kontrolny
    runs.run_tool_providers.append(task_assistant.tools_for_run)  # A16: asystent zadania
    runs.run_tool_providers.append(engine_excerpts.tools_for_run)  # A15: step_read
    runs.run_tool_providers.append(element_refs.tools_for_run)  # wskazane elementy XBPM kroku
    runs.prompt_providers.append(element_refs.prompt_for)
    runs.prompt_providers.append(task_assistant.prompt_for)
    runs.run_tool_providers.append(view_assistant.tools_for_run)  # A51: czat na ekranie
    runs.prompt_providers.append(view_assistant.prompt_for)
    runs.builtin_providers.append(delegation.tools_for)  # A09: delegacja do sub-agentów
    runs.run_tool_providers.append(delegation.fork_tools_for_run)  # A09: fork_self
    runs.prompt_providers.append(delegation.fork_hint)
    runs.prompt_providers.append(graphics.prompt_for)  # grupa graphics: wspólny styl grafik
    runs.builtin_providers.append(mail_tools.tools_for)  # A28: send_email (grupa mail)
    runs.builtin_providers.append(library.tools_for)  # A37: Biblioteka (grupa library)
    runs.builtin_providers.append(command_tools.tools_for)  # A33: komendy lokalne cmd_<id>
    runs.builtin_providers.append(objects.abpm_data.tools_for)  # A22: Dane z XBPM
    runs.prompt_providers.append(objects.abpm_data.prompt_for)
    vectors = objects.VectorIndex(db.sessionmaker, runs.embed, runs.embedding_model)
    runs.builtin_providers.append(
        engine_history.tools_for
    )  # A15: wyniki pracy agenta w przebiegach
    runs.builtin_providers.append(engine_links.tools_for)  # A15: procesy uruchomione z rekordem
    mail_auth = CredentialMailAuth(credentials, http)
    mail_content = MailContent(settings.schedule_timezone)
    engine = Engine(db.sessionmaker, runs, gateway)
    engine.holds = waiting  # A41: krok procesu czeka na skutek z poczekalni
    waiting.wake = engine.wake_effect
    waiting.senders = {
        "service": effects.ServiceSender(gateway),
        "mail": mail_tools.MailSender(waiting, http, mail_auth, mail_content),
    }
    # A52: goście usług z formularzem i stroną, usunięta usługa zabiera swoich gości
    guest_subjects = TriggerSubjects(settings.bridge_public_url or "")
    guests = guests_module.Guests(
        db.sessionmaker,
        guest_subjects,
        GuestMail(http, mail_auth, mail_content),
    )
    builder.GUEST_SOURCE[:] = [GuestSourcePort(guests)]
    builder.GUEST_GROUPS[:] = [lambda s, q: guests_module.list_groups(s, q, 100, 0)]
    triggers_module.DELETE_HOOKS[:] = [
        lambda s, service_id: guests_module.forget(s, GUEST_TRIGGER, service_id)
    ]
    twins = Twins(db.sessionmaker, engine)  # A43: przebiegi próbne w zamkniętym świecie
    engine.worlds = twins
    objects.overlay.PROVIDER = RecordLayer()  # A43: zmiany rekordów z próby zostają w próbie
    triggers = Triggers(
        db.sessionmaker, engine, settings.schedule_timezone, http=http, credential_store=credentials
    )
    repair = Repair(db.sessionmaker, engine, runs)
    record_triggers = RecordTriggers(db.sessionmaker, engine)
    objects.records.CHANGE_HOOKS[:] = [record_triggers.note_change]  # A34: wyzwalacze rekordów
    pages.DELETE_HOOKS[:] = [triggers_module.on_page_deleted]  # A19: usługa „Strona”
    objects.EXTERNAL_HOOKS[:] = [
        triggers_module.sync_record_service
    ]  # A19: usługa „Rekord zewnętrzny”
    engine.failure_hooks.append(repair.on_run_failed)  # A26: błąd w kroku → sprawa naprawy
    triggers.start_failure_hooks.append(repair.on_start_failure)  # A26: start ze zdarzenia

    sources_module.relations.ELEMENTS[:] = [
        KnowledgeElements()
    ]  # A27: elementy XBPM w powiązaniach

    async def ask_relations(prompt: str, system: str, choice: tuple[str, str | None] | None) -> str:
        return await runs.complete(prompt, system, timeout=180.0, kind=HARVEST_CALL, choice=choice)

    async def ask_compiler(prompt: str, owner_id: str) -> str:
        return await runs.complete_tracked(prompt, owner_id, "Kompilator")

    shadow = compiler.Compiler(db.sessionmaker, ask_compiler)
    engine.step_program = shadow.solve
    engine.task_hooks.append(shadow.note)  # A49: ślady kroków agenta i programy
    repair.event_done = triggers.repair_done
    human.VALIDATORS["repair_process"] = repair.validate_process_task
    human.RUN_NAMES[:] = [engine.run_names]  # A16: nazwa procesu na liście zadań
    human.RUN_LOOP_STEPS[:] = [engine.run_loop_steps]  # A16: prowadzenie przez pętlę
    human.RUN_ACCESS[:] = [engine.run_access]  # A16: kto widzi zadania procesu
    human.RUN_NAME_COLUMN[:] = [engine.run_name_column]
    observer = autonomy.Observer(db.sessionmaker)
    human.CREATED[:] = [observer.note]  # A48: przewidywanie zapisane przed decyzją
    mcp_gateway.RESULT_KEEPERS[:] = [result_keeper(db.sessionmaker)]  # A15: pełne odpowiedzi usług
    # plik z formularza zadania pobiera ten, kto widzi zadanie
    files.READERS[:] = [human.file_reader]
    files.icons.GUARDS[:] = [icon_access.guard]  # ikonę zmienia ten, kto edytuje element
    listeners: list[TaskListener] = [engine.on_task_done, repair.on_task_done]
    cooperation.wire(runs.live)  # A45: kto widzi i edytuje element oraz zdarzenia o zmianach
    app_ref: list[object] = []
    builtins = merge_builtins(
        knowledge.builtins(db.sessionmaker),
        builder.builtins(db.sessionmaker, gateway, lambda: listeners, sources, engine),
        delegation.builtins(runs),
        engine_history.builtins(db.sessionmaker),
        engine_links.builtins(db.sessionmaker),
        objects.abpm_data.builtins(db.sessionmaker, vectors),
        mail_tools.builtins(db.sessionmaker, http, mail_auth, journal, waiting, mail_content),
        library.builtins(db.sessionmaker, Path(settings.data_dir), runs.runs_dir),
        knowledge_tools.builtins(),
        task_assistant.builtins(db.sessionmaker),
        engine_excerpts.builtins(db.sessionmaker),
        element_refs.builtins(db.sessionmaker),
        view_assistant.builtins(db.sessionmaker, app_ref),
    )
    mcp_dynamic = [command_tools.dynamic_tools(db.sessionmaker)]
    # A46: usunięcia zatwierdzone przez człowieka (lista ``mcp_dynamic`` rośnie o narzędzia dodatków przy starcie)
    deletes.register(db.sessionmaker, gateway, builtins, mcp_dynamic)
    return Container(
        settings=settings,
        db=db,
        credentials=credentials,
        oauth_login=oauth_login,
        services=gateway,
        runs=runs,
        engine=engine,
        triggers=triggers,
        repair=repair,
        record_triggers=record_triggers,
        autonomy=observer,
        compiler=shadow,
        harvester=Harvester(db.sessionmaker, ask_relations),
        twins=twins,
        waiting=waiting,
        vectors=vectors,
        sources=sources,
        knowledge_tools=knowledge_tools,
        http=http,
        mail_auth=mail_auth,
        mail_content=mail_content,
        guests=guests,
        page_guests=PageGuestsPort(guests),
        guest_subjects=guest_subjects,
        credential_usage=[
            services_module.credential_usage,
            mcp_gateway.credential_usage,
            agents.credential_usage,
            triggers_module.credential_usage,
            mail_credential_usage,
        ],
        task_listeners=listeners,
        mcp_dynamic=mcp_dynamic,
        mcp_builtins=builtins,
        app_ref=app_ref,
    )
