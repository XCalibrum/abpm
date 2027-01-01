# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „processes”: usługi wyzwalające (A19) dla Budowniczego: lista, tworzenie, przykładowe żądanie."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway, settings, triggers
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

TRIGGER_TOOLS = (
    "builder_list_triggers",
    "builder_create_trigger",
    "builder_set_trigger_sample",
    "builder_set_trigger_running",
    "builder_set_trigger_external",
    "builder_list_guest_groups",
    "builder_set_guest_source",
    "builder_list_trigger_events",
    "builder_replay_trigger_events",
)
PERMISSION = identity.Permission.TRIGGER_MANAGE
#: ustawia dostęp gości do usługi (A52), wpinane w ``app/wiring.py``
GuestSource = Callable[
    [AsyncSession, identity.Principal, str, dict[str, Any]], Awaitable[dict[str, Any]]
]
GUEST_SOURCE: list[GuestSource] = []
#: ``(sesja, szukana nazwa)`` -> strona grup gości, bez danych osób
GUEST_GROUPS: list[Callable[[AsyncSession, str], Awaitable[dict[str, Any]]]] = []
#: najwyżej tyle usług w jednej odpowiedzi listy (reszta przez ``offset``)
LIST_LIMIT = 50

_SAMPLE = {
    "type": ["object", "null"],
    "description": (
        'Przykładowe żądanie: {"kind": "json", "json": {...}}, {"kind": "file", "file": {"name", "content_type", '
        '"size"}} albo {"kind": "files", "files": [...]}. Pliki trafiają do procesu jako file albo files '
        '({"$file": {...}}). Z przykładu wybór źródła buduje drzewo pól startu procesu. null usuwa przykład.'
    ),
}


def _summary(svc: Any, shown: dict[str, Any] | None = None) -> dict[str, Any]:
    out = shown or triggers.to_dict(svc)
    return {
        "id": out["id"],
        "name": out["name"],
        "kind": out["kind"],
        "event_name": out["event_name"],
        "enabled": out["enabled"],
        **({"external": True} if out["config"].get("external") else {}),
        "listener": out["listener"],
        **({"page": out["page"]["name"]} if out.get("page") else {}),
        **({"cron": out["config"].get("cron")} if out["kind"] == "schedule" else {}),
        **(
            {
                "object_id": out.get("object_id"),
                "field": out["config"].get("field"),
                "interval_minutes": out["config"].get("interval_minutes"),
            }
            if out["kind"] == triggers.RECORD
            else {}
        ),
        "has_sample": bool(out["config"].get("sample")),
        "link": link_for("trigger", out["id"]),
    }


async def _owned(s: AsyncSession, actor: identity.Principal, service_id: str) -> None:
    """Zmiany i dziennik zdarzeń (odebrane dane) tylko dla właściciela usługi albo administratora."""
    svc = await triggers.get(s, service_id)
    identity.access.ensure_edit(actor, svc, "usługa wyzwalająca")


async def _need_bridge(s: AsyncSession) -> None:
    if not await settings.get_value(s, settings.BRIDGE_ENABLED):
        raise DomainError(
            "builder.bridge_off",
            "Most (bridge) jest wyłączony. Poproś człowieka o włączenie go w Ustawieniach, zakładka System.",
        )


def trigger_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_triggers(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q = str(args.get("q") or "").strip()
        limit = max(1, min(int(args.get("limit") or LIST_LIMIT), LIST_LIMIT))
        offset = max(0, int(args.get("offset") or 0))
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            found = (await triggers.page_services(s, actor, q=q, limit=limit, offset=offset)).listed
            shown = await triggers.describe_pages(s, [triggers.to_dict(v) for v in found.items])
            return {
                "items": [_summary(v, d) for v, d in zip(found.items, shown, strict=True)],
                "total": found.total,
                "offset": offset,
            }

    async def create_trigger(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        name, kind, event = (str(args.get(k) or "").strip() for k in ("name", "kind", "event_name"))
        if not name or (not event and kind != "form") or kind not in triggers.KINDS:
            raise DomainError(
                "builder.bad_args",
                f"Podaj name, kind ({', '.join(triggers.KINDS)}) i event_name (formularz go nie wymaga).",
            )
        config = args.get("config") or {}
        if not isinstance(config, dict):
            raise DomainError("builder.bad_args", "config musi być obiektem.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                if config.get("external"):
                    await _need_bridge(s)
                await triggers.check_credentials(s, actor, config)
                svc, _token = await triggers.create(
                    s, actor, name=name, kind=kind, event_name=event, config=config, enabled=True
                )
                if args.get("sample"):
                    await triggers.set_sample(s, svc.id, args["sample"])
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.create", "trigger_service", svc.id)
            await s.commit()
            # token webhooka zna tylko człowiek: adres pokazuje ekran usługi
            return _summary(svc)

    async def set_sample(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id = args.get("id")
        if not isinstance(service_id, str) or not service_id:
            raise DomainError("builder.bad_args", "Podaj id usługi wyzwalającej.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                await _owned(s, actor, service_id)
                svc = await triggers.set_sample(s, service_id, args.get("sample"))
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.sample", "trigger_service", svc.id)
            await s.commit()
            return _summary(svc)

    async def set_running(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id, running = args.get("id"), args.get("running")
        if not isinstance(service_id, str) or not service_id or not isinstance(running, bool):
            raise DomainError("builder.bad_args", "Podaj id usługi i running (true albo false).")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                await _owned(s, actor, service_id)
                svc = await triggers.set_enabled(s, service_id, running)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.running", "trigger_service", svc.id)
            await s.commit()
            return _summary(svc)

    async def set_interval(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id, minutes = args.get("id"), args.get("interval_minutes")
        if not isinstance(service_id, str) or not service_id or not isinstance(minutes, int):
            raise DomainError(
                "builder.bad_args", "Podaj id usługi i interval_minutes (liczba minut)."
            )
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                await _owned(s, actor, service_id)
                svc = await triggers.get(s, service_id)
                if svc.kind != triggers.RECORD:
                    raise DomainError(
                        "builder.not_record",
                        "Odstęp odpytywania ma tylko usługa „Rekord zewnętrzny”.",
                        status_code=422,
                    )
                svc = await triggers.update_service(
                    s,
                    svc.id,
                    name=svc.name,
                    event_name=svc.event_name,
                    config={"interval_minutes": minutes},
                    enabled=svc.enabled,
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.interval", "trigger_service", svc.id)
            await s.commit()
            return _summary(svc)

    async def set_external(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id, external = args.get("id"), args.get("external")
        if not isinstance(service_id, str) or not service_id or not isinstance(external, bool):
            raise DomainError("builder.bad_args", "Podaj id usługi i external (true albo false).")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                await _owned(s, actor, service_id)
                if external:
                    await _need_bridge(s)
                svc = await triggers.set_external(s, service_id, external)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.external", "trigger_service", svc.id)
            await s.commit()
            return _summary(svc)

    async def list_events(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id = args.get("id")
        if not isinstance(service_id, str) or not service_id:
            raise DomainError("builder.bad_args", "Podaj id usługi wyzwalającej.")
        status = args.get("status")
        statuses = [str(x) for x in status] if isinstance(status, list) else None
        limit = min(max(int(args.get("limit") or 20), 1), 100)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                await _owned(s, actor, service_id)
            except DomainError as exc:
                raise explain(exc) from None
            items, total = await triggers.list_events(s, service_id, statuses, limit)
            return {"total": total, "items": items}

    async def replay_events(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id, ids = args.get("id"), args.get("event_ids")
        if not isinstance(service_id, str) or not service_id:
            raise DomainError("builder.bad_args", "Podaj id usługi wyzwalającej.")
        if ids is not None and not (isinstance(ids, list) and all(isinstance(x, str) for x in ids)):
            raise DomainError("builder.bad_args", "event_ids to lista identyfikatorów zdarzeń.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                await _owned(s, actor, service_id)
            except DomainError as exc:
                raise explain(exc) from None
            count = await triggers.queue_replay(s, service_id, ids or None)
            audit_write(s, grant, "builder.trigger.replay", "trigger_service", service_id)
            await s.commit()
            return {"queued": count}

    async def list_guest_groups(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            return await GUEST_GROUPS[0](s, str(args.get("q") or "")[:200])

    async def set_guest_source(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        service_id = args.get("id")
        if not isinstance(service_id, str) or not service_id:
            raise DomainError("builder.bad_args", "Podaj id usługi.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                await _owned(s, actor, service_id)
                changes = {k: v for k, v in args.items() if k != "id"}
                saved = await GUEST_SOURCE[0](s, actor, service_id, changes)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.trigger.guest_source", "trigger_service", service_id)
            await s.commit()
            return {**saved, "link": link_for("trigger", service_id)}

    return {
        "builder_list_guest_groups": mcp_gateway.BuiltinTool(
            name="builder_list_guest_groups",
            description=(
                "Grupy gości z Konfiguracji (id, name, description, count: liczba osób). Bez adresów i nazwisk. "
                "q zawęża po nazwie."
            ),
            input_schema={"type": "object", "properties": {"q": {"type": "string"}}},
            handler=list_guest_groups,
        ),
        "builder_set_guest_source": mcp_gateway.BuiltinTool(
            name="builder_set_guest_source",
            description=(
                "Dostęp gości z kodem do usługi (formularz albo strona). Goście i grupy gości są wspólne dla XBPM "
                "(Konfiguracja, Goście). Ustawiaj tylko na wyraźną prośbę człowieka, bo daje to dostęp wielu osobom. "
                "group_ids zastępuje grupy wskazane przy usłudze istniejącymi grupami z builder_list_guest_groups. "
                "prefill {klucz pola formularza: name, email albo language} wypełnia formularz danymi gościa. "
                "Podane pola zastępują dotychczasowe. Osób, kodów i wysyłki zaproszeń narzędzia nie mają."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "prefill": {"type": "object"},
                    "group_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id"],
            },
            handler=set_guest_source,
        ),
        "builder_list_trigger_events": mcp_gateway.BuiltinTool(
            name="builder_list_trigger_events",
            description=(
                "Dziennik zdarzeń usługi wyzwalającej od najnowszych: każda odebrana wiadomość ze statusem "
                "(done, failed, unmatched gdy żaden opublikowany proces nie czeka na zdarzenie, rejected gdy "
                "wiadomości nie przyjęto, pending), powodem w error, pochodzeniem w source (np. temat:partycja:offset), "
                "uruchomionymi przebiegami w started i treścią w payload. Filtr status to lista statusów."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "status": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "pending",
                                "done",
                                "failed",
                                "unmatched",
                                "rejected",
                                "verified",
                            ],
                        },
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "required": ["id"],
            },
            handler=list_events,
            read_only=True,
        ),
        "builder_replay_trigger_events": mcp_gateway.BuiltinTool(
            name="builder_replay_trigger_events",
            description=(
                "Przetwarza ponownie zdarzenia failed i unmatched usługi (np. po poprawieniu mapowania parametrów "
                "procesu albo jego publikacji). Bez event_ids wszystkie takie zdarzenia. Procesy, które już "
                "wystartowały z danego zdarzenia, nie startują drugi raz. Wynik sprawdzisz po kilkunastu sekundach "
                "w builder_list_trigger_events."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "event_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id"],
            },
            handler=replay_events,
        ),
        "builder_list_triggers": mcp_gateway.BuiltinTool(
            name="builder_list_triggers",
            description=(
                "Usługi wyzwalające (webhook, soap, kafka, rabbitmq) z nazwą publikowanego zdarzenia oraz harmonogramy "
                "(schedule, z cron w config). Procesy czekają na zdarzenie w bloczku startowym. "
                "Rodzaj addon to zdarzenia z dodatku, np. z urządzenia w UDM (źródło zakłada i zmienia administrator w "
                "dodatku). Kafka, rabbitmq i addon mają listener.state: connected, connecting, "
                "stopped albo error (z listener.error). Rodzaj page (Strona) to link publiczny i tablety strony (page = nazwa strony, enabled = link działa): zakłada, włącza i usuwa go tylko człowiek. Odpowiedź ma total: dalsze pozycje przez offset, szukanie po nazwie przez q."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "q": {"type": "string", "description": "Fragment nazwy"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": LIST_LIMIT},
                    "offset": {"type": "integer", "minimum": 0},
                },
            },
            handler=list_triggers,
            read_only=True,
        ),
        "builder_create_trigger": mcp_gateway.BuiltinTool(
            name="builder_create_trigger",
            description=(
                "Tworzy usługę wyzwalającą, która publikuje zdarzenie event_name (proces z bloczkiem startowym "
                "„Zdarzenie” o tej nazwie startuje po każdym żądaniu). kind: webhook (config {}, adres z tokenem "
                "pokazuje ekran usługi. Opcje dla dostawców zdarzeń, wszystkie nieobowiązkowe: verify "
                "{challenge_param, token_param, token} potwierdza adres żądaniem GET, signature {header, prefix, "
                "algorithm sha256, sha1 albo sha512, encoding hex albo base64, credential_id z kluczem API lub "
                "tokenem, timestamp_header z czasem podpisu i timestamp_format dot albo slack chroni przed "
                "powtórzeniem żądania starszego niż 5 minut} sprawdza podpis HMAC treści, response_status 200, 202 albo 204, split to ścieżka listy, "
                "której każdy element jest osobnym zdarzeniem, dedupe to pole elementu chroniące przed duplikatem. "
                "Facebook Lead Ads: verify hub.challenge i hub.verify_token, signature X-Hub-Signature-256 z "
                "przedrostkiem sha256= i App Secret, response_status 200, split entry.changes, dedupe "
                "value.leadgen_id), soap (adres /api/soap/{token} z ekranu usługi przyjmuje kopertę "
                "SOAP 1.1 albo 1.2, zawartość operacji z Body staje się ładunkiem JSON. config {} przyjmuje dowolną "
                "kopertę. config.contract ustala kontrakt i wystawia WSDL pod adresem z ?wsdl: albo {operations: "
                "[{name, fields: [{name, type string, integer, number, boolean, date, datetime albo object, required, "
                "many, fields (dla object)}]}], namespace} i WSDL powstaje sam, albo {wsdl: treść pliku WSDL, xsd: "
                "[{name, text}] gdy WSDL importuje osobne schematy} i operacje powstają z plików. Z kontraktem nieznana operacja, brak wymaganego pola i zły typ dają SOAP "
                "Fault, a pola trafiają do procesu pod swoimi nazwami (przy kilku operacjach nazwa operacji jest w "
                "polu soap_operation)), kafka (config: bootstrap_servers, topic, group_id, "
                "opcjonalnie tls, ca_pem, credential_id i sasl_mechanism PLAIN, SCRAM-SHA-256 albo SCRAM-SHA-512) "
                "albo rabbitmq (config: url amqp:// albo amqps://, queue, opcjonalnie exchange, routing_key, "
                "prefetch, credential_id). credential_id to poświadczenie z loginem i hasłem (basic), tokenem "
                "(bearer) albo OAuth2 (token OAUTHBEARER w Kafce, hasło w RabbitMQ). Opcjonalnie sample, jak w builder_set_trigger_sample. "
                "kind schedule publikuje zdarzenie event_name według harmonogramu: config {cron (5 pól, np. "
                "0 8 * * 1-5, strefa serwera)}. Proces czeka na nie jak na każde zdarzenie (trigger.kind = event, "
                "trigger.event = event_name). Uruchamiane są tylko procesy opublikowane, a każde uruchomienie widać "
                "w builder_list_trigger_events. "
                "kind form wystawia formularz pod adresem /public/form/{token} z ekranu usługi, bez logowania albo z "
                "logowaniem, a po zatwierdzeniu uruchamia wskazany opublikowany proces (event_name niepotrzebne): "
                "config {form: {sections: [{title, fields: [{label, type text, textarea, number, date, boolean, "
                "choice, multi, spacer, info albo image (zob. schemat form), required, options}]}]}, process_id, mapping {klucz_parametru_procesu: "
                "klucz_pola} (bez mapowania pole o tym samym kluczu co parametr trafia do niego samo), "
                "access open (bez logowania, domyślnie), login (tylko użytkownicy XBPM) albo guest (gość z kodem jednorazowym: "
                "adres e-mail i kod, bez konta. Listę gości i wysyłkę kodów prowadzi właściciel na ekranie usługi, agent "
                "nie dodaje gości ani nie zna kodów. Goście i grupy gości są wspólne dla XBPM (Konfiguracja, Goście), usługa je tylko wskazuje. Grupy i pola formularza z danych gościa ustawia builder_set_guest_source. Procesowi można podać w mapping _guest.email, _guest.name i _guest.id), intro, done_message, theme ocean (domyślny: tło logowania w stylu graficznym z ui.look, nagłówek z logo XBPM i "
                "maskotka w rogu) albo plain (zwykła strona), channels form (tylko strona), api (tylko REST) albo both (oba, "
                "zwykle najlepszy wybór dla nowej usługi), auth jak w webhooku dla API (token albo OAuth, przy logowaniu na "
                "stronie i channels both wymagany OAuth), origins: lista stron (https://portal.firma.pl, bez ścieżki), "
                "których skrypty w przeglądarce mogą wołać API (CORS), np. gdy istniejący portal ma wysyłać swój "
                "formularz do XBPM}. API: POST /api/form-api/{token} z obiektem JSON {klucz_pola: "
                "wartość}, opis OpenAPI pod /api/form-api/{token}/openapi.json. config.json_keys {klucz_pola: nazwa} nadaje "
                "polu inną nazwę w JSON (np. customerName), proces nadal widzi klucz pola. Z external true to samo działa przez "
                "most pod jego adresem publicznym. Rozmowa (chatbot) w formularzu ze stroną: config.conversation "
                "{enabled true, max_turns 0 do 50 (0 bez limitu, domyślnie 10), followup_field (klucz pola text albo "
                "textarea, które jako jedyne wypełnia się w kolejnych pytaniach, reszta zostaje z pierwszego), "
                "history_param (parametr tekstowy procesu na treść dotychczasowej rozmowy, bez niego rozmowa "
                "trafia do agentów w treści zadania), manual_message (komunikat, gdy proces czeka na człowieka)}. "
                "Po odpowiedzi procesu (ostatni tekst wyniku, pliki i linki z jego kroków) osoba zadaje kolejne "
                "pytanie, a serwer uruchamia ten sam proces z całą rozmową, którą sam zbudował z poprzednich "
                "wyników (przeglądarka nie podstawi własnej historii). Gdy proces stoi w zadaniu człowieka, osoba "
                "widzi manual_message. Działa też przez most (external true). Zabezpieczenie danych buduje się "
                "w samym procesie: kroki object_read z filtrami z danych formularza (np. e-mail i numer zamówienia), "
                "bramka gate z warunkiem na krawędzi na data:<id kroku odczytu>.liczba i krok manual dla osoby, gdy nie ma pewności. "
                "Odczyty rekordów zostają w historii dostępu (builder_record_access)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": list(triggers.KINDS)},
                    "event_name": {"type": "string"},
                    "config": {"type": "object"},
                    "sample": _SAMPLE,
                },
                "required": ["name", "kind"],
            },
            handler=create_trigger,
        ),
        "builder_set_trigger_sample": mcp_gateway.BuiltinTool(
            name="builder_set_trigger_sample",
            description="Ustawia przykładowe żądanie usługi wyzwalającej (treść JSON, plik albo lista plików).",
            input_schema={
                "type": "object",
                "properties": {"id": {"type": "string"}, "sample": _SAMPLE},
                "required": ["id", "sample"],
            },
            handler=set_sample,
        ),
        "builder_set_trigger_running": mcp_gateway.BuiltinTool(
            name="builder_set_trigger_running",
            description=(
                "Start (running true) albo stop (false) usługi wyzwalającej. Słuchacz Kafki lub RabbitMQ łączy się "
                "w ciągu kilku sekund, stan sprawdzisz w builder_list_triggers."
            ),
            input_schema={
                "type": "object",
                "properties": {"id": {"type": "string"}, "running": {"type": "boolean"}},
                "required": ["id", "running"],
            },
            handler=set_running,
        ),
        "builder_set_record_interval": mcp_gateway.BuiltinTool(
            name="builder_set_record_interval",
            description=(
                "Co ile minut (1 do 1440) usługa „Rekord zewnętrzny” (kind record) odpytuje swój obiekt zewnętrzny o "
                "zmienione rekordy. Taką usługę zakłada i usuwa pole daty zmiany obiektu (changed_field w "
                "builder_set_object_source), każdy zmieniony rekord publikuje jedno zdarzenie event_name z polami "
                "rekordu, rekord_id, obiekt i zmieniono."
            ),
            input_schema={
                "type": "object",
                "properties": {"id": {"type": "string"}, "interval_minutes": {"type": "integer"}},
                "required": ["id", "interval_minutes"],
            },
            handler=set_interval,
        ),
        "builder_set_trigger_external": mcp_gateway.BuiltinTool(
            name="builder_set_trigger_external",
            description=(
                "Dostępność webhooka, odbiornika SOAP albo formularza (strona i API) z zewnątrz, czyli z internetu przez most XBPM "
                "(external true albo false). Włączaj tylko na wyraźną prośbę człowieka, np. gdy zdarzenia wysyła "
                "usługa w chmurze."
            ),
            input_schema={
                "type": "object",
                "properties": {"id": {"type": "string"}, "external": {"type": "boolean"}},
                "required": ["id", "external"],
            },
            handler=set_external,
        ),
    }
