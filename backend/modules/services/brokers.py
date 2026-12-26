# SPDX-License-Identifier: LicenseRef-ABPM
"""Brokery wiadomości: publikacja do tematu Kafki albo exchange RabbitMQ (usługa zewnętrzna ``kafka``/``rabbitmq``)
oraz wspólne ustawienia połączenia (TLS, SASL, token OAUTHBEARER) używane też przez słuchaczy A19.

Adres serwera, TLS i CA są w usłudze, uwierzytelnienie w poświadczeniu A06 (rozwiązywane w pamięci przy wysyłce):
login i hasło (``basic``: Kafka SASL PLAIN/SCRAM, RabbitMQ login), stały token (``bearer``) albo OAuth2 (token
przez ``TokenCache``: Kafka SASL OAUTHBEARER, RabbitMQ hasło). Wysyłka czeka na potwierdzenie brokera
(Kafka ``acks=all`` z producentem idempotentnym, RabbitMQ publisher confirms), więc wynik to dowód zapisu.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import ssl
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

from app.core import world
from app.core.errors import DomainError
from app.core.outbound import HttpFactory, OutboundDenied, OutboundPolicy
from modules.credentials import CredentialStore
from modules.services.auth import TokenCache

BROKER_FORMATS = ("kafka", "rabbitmq")
#: protokół operacji usługi brokera
BROKER_PROTOCOLS = {"kafka": "kafka", "rabbitmq": "amqp"}
SASL_MECHANISMS = ("PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512")
#: rodzaje poświadczeń przyjmowane przez brokery
BROKER_CREDENTIALS = ("basic", "bearer", "oauth2_client_credentials", "oauth2_jwt")
CONNECT_TIMEOUT = 10.0
MAX_MESSAGE = 1024 * 1024


PLAINTEXT_REFUSED = "Hasło SASL PLAIN albo token poszłyby do brokera otwartym tekstem. Włącz TLS albo wybierz SCRAM."


def local_servers(servers: str) -> bool:
    """Czy wszystkie serwery Kafki leżą na tym samym hoście (tam otwarty tekst nie wychodzi do sieci)."""
    hosts = [
        s.strip().rsplit(":", 1)[0].strip("[]").lower() for s in servers.split(",") if s.strip()
    ]
    return bool(hosts) and all(h in ("localhost", "127.0.0.1", "::1") for h in hosts)


def kafka_security_options(cfg: dict[str, Any]) -> dict[str, Any]:
    """Argumenty klienta aiokafka dla TLS i SASL (puste bez TLS i bez poświadczenia). Dawny zapis z
    ``security_protocol`` działa dalej."""
    legacy = str(cfg.get("security_protocol") or "")
    tls = bool(cfg["tls"]) if cfg.get("tls") is not None else "SSL" in legacy
    auth = cfg.get("auth") or ("login" if legacy.startswith("SASL") else None)
    if not tls and not auth:
        return {}
    plain_secret = auth == "token" or cfg.get("sasl_mechanism", "PLAIN") == "PLAIN"
    if (
        auth
        and not tls
        and plain_secret
        and not local_servers(str(cfg.get("bootstrap_servers", "")))
    ):
        raise DomainError("services.broker_plaintext", PLAINTEXT_REFUSED, status_code=422)
    protocol = ("SASL_" if auth else "") + ("SSL" if tls else "PLAINTEXT")
    options: dict[str, Any] = {"security_protocol": protocol}
    if tls:
        options["ssl_context"] = ssl.create_default_context(cadata=cfg.get("ca_pem") or None)
    if auth == "token":
        options.update(
            sasl_mechanism="OAUTHBEARER", sasl_oauth_token_provider=token_provider(cfg["_token"])
        )
    elif auth == "login":
        options.update(
            sasl_mechanism=cfg.get("sasl_mechanism", "PLAIN"),
            sasl_plain_username=cfg.get("sasl_plain_username", ""),
            sasl_plain_password=cfg.get("sasl_plain_password", ""),
        )
    return options


def token_provider(token: Callable[[], Awaitable[str]]) -> Any:
    """Dostawca tokenu OAUTHBEARER dla aiokafka (token z pamięci podręcznej, odświeżany po wygaśnięciu)."""
    from aiokafka.abc import AbstractTokenProvider  # type: ignore[import-untyped]

    class _Provider(AbstractTokenProvider):  # type: ignore[misc]
        async def token(self) -> str:
            return await token()

    return _Provider()


async def with_credential(
    cfg: dict[str, Any],
    credentials: CredentialStore | None,
    http: HttpFactory,
    tokens: TokenCache,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Dokłada dane z poświadczenia ``cfg["credential_id"]`` (tylko w pamięci, nigdy do bazy): login i hasło wprost,
    token albo OAuth2 jako ``_token`` (funkcja zwracająca ważny token) i ``auth`` = ``token``."""
    if not cfg.get("credential_id") or credentials is None:
        return cfg
    cred = await credentials.resolve(str(cfg["credential_id"]), run_id=run_id)
    if cred.kind == "basic":
        return {
            **cfg,
            "auth": "login",
            "sasl_plain_username": cred.secret.get("username", ""),
            "sasl_plain_password": cred.secret.get("password", ""),
        }
    if cred.kind not in BROKER_CREDENTIALS:
        raise DomainError(
            "services.broker_credential",
            "Wybierz poświadczenie z loginem i hasłem, tokenem albo OAuth2.",
            status_code=422,
        )

    async def token() -> str:
        if cred.kind == "bearer":
            return str(cred.secret.get("token", ""))
        async with http.client(timeout=15) as client:
            return await tokens.token(cred, client)

    fingerprint = hashlib.sha256(
        json.dumps([cred.secret, cred.meta], sort_keys=True, default=str).encode()
    ).hexdigest()
    return {**cfg, "auth": "token", "token_fingerprint": fingerprint, "_token": token}


def clean_address(kind: str, address: str) -> str:
    """Adres brokera: Kafka ``host:port`` (kilka po przecinku, opcjonalnie z ``kafka://``), RabbitMQ ``amqp://`` albo
    ``amqps://`` bez loginu i hasła (te tylko w poświadczeniu)."""
    value = address.strip()
    if kind == "kafka":
        hosts = [h.strip() for h in value.removeprefix("kafka://").split(",") if h.strip()]
        if not hosts or any(
            "/" in h or "@" in h or ":" not in h or not h.rsplit(":", 1)[1].isdigit() for h in hosts
        ):
            raise DomainError(
                "services.broker_address",
                "Podaj serwery jako host:port, kilka po przecinku.",
                status_code=422,
            )
        return "kafka://" + ",".join(hosts)
    if not value.startswith(("amqp://", "amqps://")):
        raise DomainError(
            "services.broker_address",
            "Podaj adres kolejki zaczynający się od amqp:// albo amqps://.",
            status_code=422,
        )
    if "@" in value.split("://", 1)[1].split("/", 1)[0]:
        raise DomainError(
            "services.broker_address",
            "Usuń login i hasło z adresu. Wybierz poświadczenie.",
            status_code=422,
        )
    return value[:500]


def clean_broker_settings(kind: str, raw: Any) -> dict[str, Any]:
    """Ustawienia połączenia usługi brokera: TLS (z opcjonalnym CA w PEM) i mechanizm SASL dla loginu Kafki."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {"kind": kind, "tls": bool(raw.get("tls"))}
    ca_pem = str(raw.get("ca_pem") or "").strip()
    if out["tls"] and ca_pem:
        try:
            ssl.create_default_context(cadata=ca_pem)
        except (ssl.SSLError, ValueError):
            raise DomainError(
                "services.broker_ca", "Certyfikat CA nie jest poprawnym PEM.", status_code=422
            ) from None
        out["ca_pem"] = ca_pem
    mechanism = str(raw.get("sasl_mechanism") or "PLAIN").strip()
    if mechanism not in SASL_MECHANISMS:
        raise DomainError("services.broker_sasl", "Nieznany mechanizm SASL.", status_code=422)
    out["sasl_mechanism"] = mechanism
    return out


def connection_config(
    kind: str, address: str, broker: dict[str, Any], credential_id: str | None
) -> dict[str, Any]:
    """Konfiguracja połączenia z adresu aktywnego środowiska, ustawień TLS i poświadczenia."""
    cfg: dict[str, Any] = {
        "tls": bool(broker.get("tls")),
        "sasl_mechanism": broker.get("sasl_mechanism") or "PLAIN",
    }
    if broker.get("ca_pem"):
        cfg["ca_pem"] = broker["ca_pem"]
    if kind == "kafka":
        cfg["bootstrap_servers"] = address.removeprefix("kafka://")
    else:
        cfg["url"] = address
    if credential_id:
        cfg["credential_id"] = credential_id
    return cfg


def targets(kind: str, cfg: dict[str, Any]) -> list[tuple[str, int]]:
    """Serwery z konfiguracji: lista ``host:port`` Kafki albo adres ``amqp(s)://`` RabbitMQ."""
    if kind == "kafka":
        out: list[tuple[str, int]] = []
        for item in str(cfg.get("bootstrap_servers") or "").split(","):
            host, _sep, port = item.strip().rpartition(":")
            if not _sep:
                host, port = item.strip(), "9092"
            out.append((host, int(port) if port.isdigit() else 9092))
        return [t for t in out if t[0]]
    parts = urlsplit(str(cfg.get("url") or ""))
    secure = parts.scheme == "amqps"
    return [(parts.hostname or "", parts.port or (5671 if secure else 5672))]


async def check_targets(policy: OutboundPolicy, kind: str, cfg: dict[str, Any]) -> None:
    """Zasady połączeń wychodzących (SSRF) dla brokera. Kafka łączy się potem także z adresami, które poda
    sam broker (advertised listeners): tych nie da się tu sprawdzić."""
    found = targets(kind, cfg)
    if not found:
        raise DomainError("services.broker_address", "Podaj adres brokera.", status_code=422)
    for host, port in found:
        try:
            await policy.acheck_host(host, port)
        except OutboundDenied as exc:
            raise DomainError("services.broker_denied", exc.message, status_code=422) from None


def _signature(kind: str, cfg: dict[str, Any]) -> str:
    """Klucz pamięci producentów: zmiana adresu, TLS albo poświadczenia daje nowe połączenie."""
    visible = {k: v for k, v in cfg.items() if not k.startswith("_")}
    if "sasl_plain_password" in visible:
        visible["sasl_plain_password"] = hashlib.sha256(
            str(visible["sasl_plain_password"]).encode()
        ).hexdigest()
    return kind + json.dumps(visible, sort_keys=True, default=str)


class _KafkaClient:
    """Producent aiokafka (``acks=all``, idempotentny) i sprawdzanie tematów (konsument bez grupy)."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.producer: Any = None

    async def start(self) -> None:
        from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]

        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.cfg["bootstrap_servers"],
            acks="all",
            enable_idempotence=True,
            request_timeout_ms=int(CONNECT_TIMEOUT * 1000),
            **kafka_security_options(self.cfg),
        )
        await self.producer.start()

    async def send(
        self, topic: str, value: bytes, key: bytes | None, headers: list[tuple[str, bytes]]
    ) -> dict[str, Any]:
        meta = await self.producer.send_and_wait(topic, value=value, key=key, headers=headers)
        return {"partition": meta.partition, "offset": meta.offset}

    async def topics(self) -> set[str]:
        from aiokafka import AIOKafkaConsumer

        consumer = AIOKafkaConsumer(
            bootstrap_servers=self.cfg["bootstrap_servers"],
            request_timeout_ms=int(CONNECT_TIMEOUT * 1000),
            **kafka_security_options(self.cfg),
        )
        await consumer.start()
        try:
            return set(await consumer.topics())
        finally:
            await consumer.stop()

    async def stop(self) -> None:
        if self.producer is not None:
            await self.producer.stop()
            self.producer = None


class _RabbitClient:
    """Publikacja przez aio-pika z potwierdzeniem brokera. Exchange musi istnieć (deklaracja pasywna)."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.connection: Any = None
        self.channel: Any = None

    async def start(self) -> None:
        import aio_pika

        login = self.cfg.get("sasl_plain_username") or "guest"
        password = self.cfg.get("sasl_plain_password") or "guest"
        if self.cfg.get("_token"):  # wtyczka OAuth 2 w RabbitMQ: token jako hasło
            login, password = "abpm", await self.cfg["_token"]()
        self.connection = await aio_pika.connect(
            self.cfg["url"], login=login, password=password, timeout=CONNECT_TIMEOUT
        )
        self.channel = await self.connection.channel(publisher_confirms=True)

    async def _exchange(self, name: str) -> Any:
        import aio_pika

        if not name:
            return self.channel.default_exchange
        try:
            return await self.channel.get_exchange(name, ensure=True)
        except aio_pika.exceptions.ChannelNotFoundEntity:
            # kanał po błędzie jest zamknięty: następna wysyłka otworzy nowy
            await self.stop()
            raise DomainError(
                "services.broker_exchange",
                f"Exchange „{name}” nie istnieje na serwerze.",
                status_code=422,
            ) from None

    async def send(
        self,
        exchange: str,
        routing_key: str,
        value: bytes,
        message_id: str | None,
        headers: dict[str, str],
    ) -> dict[str, Any]:
        import aio_pika

        target = await self._exchange(exchange)
        await target.publish(
            aio_pika.Message(
                body=value,
                content_type="application/json",
                message_id=message_id,
                headers=dict(headers) or None,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=routing_key,
            mandatory=bool(exchange),
        )
        return {"exchange": exchange, "routing_key": routing_key}

    async def check(self, exchanges: list[str]) -> None:
        for name in exchanges:
            await self._exchange(name)

    async def stop(self) -> None:
        if self.connection is not None:
            with contextlib.suppress(Exception):
                await self.connection.close()
        self.connection = self.channel = None


ClientFactory = Callable[[str, dict[str, Any]], Any]


def _default_factory(kind: str, cfg: dict[str, Any]) -> Any:
    return _KafkaClient(cfg) if kind == "kafka" else _RabbitClient(cfg)


class BrokerPublisher:
    """Połączenia z brokerami trzymane między wysyłkami (osobno na adres, TLS i poświadczenie). Błąd połączenia
    zamyka je, a następna wysyłka łączy się od nowa."""

    def __init__(
        self, factory: ClientFactory | None = None, policy: OutboundPolicy | None = None
    ) -> None:
        self.factory = factory or _default_factory
        self.policy = policy or OutboundPolicy()
        self._clients: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    async def _client(self, kind: str, cfg: dict[str, Any]) -> Any:
        sig = _signature(kind, cfg)
        async with self._lock:
            client = self._clients.get(sig)
            if client is None or (kind == "rabbitmq" and client.connection is None):
                await check_targets(self.policy, kind, cfg)
                client = self.factory(kind, cfg)
                try:
                    await asyncio.wait_for(client.start(), timeout=CONNECT_TIMEOUT + 5)
                except TimeoutError:
                    with contextlib.suppress(Exception):
                        await client.stop()
                    raise DomainError(
                        "services.broker_unreachable",
                        "Broker nie odpowiada. Sprawdź adres i dostęp z serwera XBPM.",
                        status_code=502,
                    ) from None
                self._clients[sig] = client
            return client

    async def _drop(self, kind: str, cfg: dict[str, Any]) -> None:
        client = self._clients.pop(_signature(kind, cfg), None)
        if client is not None:
            with contextlib.suppress(Exception):
                await client.stop()

    async def publish(
        self,
        kind: str,
        cfg: dict[str, Any],
        destination: dict[str, str],
        message: Any,
        key: str | None,
        headers: dict[str, str],
    ) -> dict[str, Any]:
        """Wysyła JSON i czeka na potwierdzenie brokera. Wynik: gdzie trafiła wiadomość (temat, partycja, offset
        albo exchange i routing key)."""
        # połączenie bywa już otwarte, więc hak audytu gniazd by tego nie zatrzymał
        world.forbid("brokers.publish", "Bliźniak nie wysyła wiadomości do brokera.")
        value = json.dumps(message, ensure_ascii=False).encode()
        if len(value) > MAX_MESSAGE:
            raise DomainError(
                "services.broker_too_large", "Wiadomość jest większa niż 1 MB.", status_code=413
            )
        client = await self._client(kind, cfg)
        try:
            if kind == "kafka":
                placed = await client.send(
                    destination["topic"],
                    value,
                    key.encode() if key else None,
                    [(k, v.encode()) for k, v in headers.items()],
                )
                return {"topic": destination["topic"], **placed, "key": key}
            placed = await client.send(
                destination.get("exchange", ""),
                destination.get("routing_key", ""),
                value,
                key,
                headers,
            )
            return {**placed, "message_id": key}
        except DomainError:
            raise
        except Exception as exc:
            await self._drop(kind, cfg)
            raise DomainError(
                "services.broker_publish",
                f"Broker nie przyjął wiadomości: {str(exc)[:300] or exc.__class__.__name__}",
                status_code=502,
            ) from None

    async def check(
        self, kind: str, cfg: dict[str, Any], destinations: list[dict[str, str]]
    ) -> None:
        """Test połączenia: łączy się i sprawdza, czy tematy albo exchange operacji istnieją (bez wysyłki)."""
        world.forbid("brokers.check", "Bliźniak nie łączy się z brokerem.")
        client = self.factory(kind, cfg)
        try:
            await asyncio.wait_for(client.start(), timeout=CONNECT_TIMEOUT + 5)
            if kind == "kafka":
                known = await asyncio.wait_for(client.topics(), timeout=CONNECT_TIMEOUT + 5)
                missing = sorted({d["topic"] for d in destinations} - known)
                if missing:
                    raise DomainError(
                        "services.broker_topic",
                        f"Temat „{missing[0]}” nie istnieje na serwerze.",
                        status_code=422,
                    )
            else:
                await client.check(sorted({d.get("exchange", "") for d in destinations} - {""}))
        except TimeoutError:
            raise DomainError(
                "services.broker_unreachable",
                "Broker nie odpowiada w 10 s. Sprawdź adres i dostęp z serwera XBPM.",
                status_code=502,
            ) from None
        finally:
            with contextlib.suppress(Exception):
                await client.stop()

    async def close(self) -> None:
        clients, self._clients = list(self._clients.values()), {}
        for client in clients:
            with contextlib.suppress(Exception):
                await client.stop()
