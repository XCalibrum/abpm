# SPDX-License-Identifier: LicenseRef-ABPM
"""Migracje Alembic tworzą dokładnie schemat z modeli (jedna ścieżka schematu, ADR-001)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.core.db import Base
from modules.engine import search
from modules.knowledge.store import include_object

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def migrated_url(tmp_path: Path) -> str:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'mig.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "head")
    return url.replace("+aiosqlite", "")


def test_migrations_match_models(migrated_url: str):
    engine = create_engine(migrated_url)
    with engine.connect() as conn:
        diff = compare_metadata(
            MigrationContext.configure(conn, opts={"include_object": include_object}), Base.metadata
        )
    engine.dispose()
    assert diff == [], f"Migracje rozjechały się z modelami: {diff}"


def test_step_search_index_survives_all_migrations(migrated_url: str):
    """Migracja przebudowująca tabelę przebiegów albo kroków gubi wyzwalacze indeksu szukania (0123)."""
    engine = create_engine(migrated_url)
    with engine.connect() as conn:
        names = set(conn.exec_driver_sql("SELECT name FROM sqlite_master").scalars())
    engine.dispose()
    for ix in search.INDEXES:
        assert {ix.fts, f"{ix.fts}_insert", f"{ix.fts}_delete", f"{ix.fts}_update"} <= names


def test_0009_moves_embedded_skills_and_knowledge_to_library(tmp_path: Path):
    """Skille i wiedza zapisane w agencie (i jego wersjach) trafiają do biblioteki jako odwołania."""
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0008")
    skill = {
        "id": "ab12",
        "name": "Analiza",
        "instructions": "x",
        "tools": [],
        "output_template": "",
    }
    old = {
        "name": "Analityk",
        "skills": [skill],
        "knowledge": [{"kind": "dir", "title": "", "value": "C:/repo"}],
    }
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at)"
                " VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO agents (id, name, spec, version, created_at, updated_at, owner_id)"
                " VALUES ('a1', 'Analityk', :spec, 1, '2026-01-01', '2026-01-01', 'u1')"
            ),
            {"spec": json.dumps(old)},
        )
        conn.execute(
            text(
                "INSERT INTO agent_versions (id, agent_id, version, spec, created_at)"
                " VALUES ('v1', 'a1', 1, :spec, '2026-01-01')"
            ),
            {"spec": json.dumps(old)},
        )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        skills = conn.execute(text("SELECT id, name FROM library_skills")).fetchall()
        sources = conn.execute(text("SELECT id, title, value FROM library_knowledge")).fetchall()
        spec = json.loads(conn.execute(text("SELECT spec FROM agents")).scalar_one())
        ver = json.loads(conn.execute(text("SELECT spec FROM agent_versions")).scalar_one())
    assert [s.name for s in skills] == ["Analiza", "Analityk: narzędzia"]
    assert [(k.title, k.value) for k in sources] == [("C:/repo", "C:/repo")]
    # na końcu (0037) wiedza agenta należy do wygenerowanego skilla, a agent ma tylko skille
    assert spec["skills"] == ver["skills"] == [s.id for s in skills]
    assert "knowledge" not in spec and "knowledge" not in ver
    with engine.connect() as conn:
        generated = conn.execute(
            text("SELECT knowledge FROM library_skills WHERE id = :i"), {"i": skills[1].id}
        ).scalar_one()
    assert json.loads(generated) == [sources[0].id]


def test_0016_adds_service_settings_for_existing_services(tmp_path: Path):
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'existing-service.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0015")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at)"
                " VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO services "
                "(id, name, base_url, format, operations, timeout_seconds, created_at, updated_at, owner_id)"
                " VALUES ('s1', 'Zadania', 'https://example.com', 'manual', '{}', 30,"
                " '2026-01-01', '2026-01-01', 'u1')"
            )
        )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        settings = conn.execute(text("SELECT settings FROM services WHERE id = 's1'")).scalar_one()
    engine.dispose()
    assert json.loads(settings) == {}


def test_0037_moves_agent_tools_mcp_and_knowledge_into_generated_skills(tmp_path: Path):
    """Agent ma tylko skille: bezpośrednie narzędzia, MCP (z zawężeniem) i wiedza przechodzą do skilla agenta, child dziedziczy."""
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0036")
    parent = {
        "name": "Rodzic",
        "skills": ["s-stary"],
        "tools": [{"service_id": "svc", "operation": "get"}],
        "mcp_servers": [{"server_id": "m1", "tools": ["a"]}, {"server_id": "m2", "tools": None}],
        "knowledge": ["k1"],
        "builtin_tools": ["files_read"],
    }
    child = {**parent, "name": "Dziecko", "knowledge": ["k2"]}
    plain = {"name": "Prosty", "skills": []}
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at) VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO library_skills (id, name, instructions, tools, output_template, created_at, updated_at, owner_id, mcp_servers) VALUES ('s-stary', 'Stary', '', '[]', '', '2026-01-01', '2026-01-01', 'u1', '[]')"
            )
        )
        for aid, name, spec, parent_id, overrides in (
            ("a1", "Rodzic", parent, None, {}),
            ("a2", "Dziecko", child, "a1", {"knowledge": ["k2"]}),
            ("a3", "Prosty", plain, None, {}),
        ):
            conn.execute(
                text(
                    "INSERT INTO agents (id, name, spec, version, created_at, updated_at, owner_id, parent_id, overrides) VALUES (:i, :n, :s, 1, '2026-01-01', '2026-01-01', 'u1', :p, :o)"
                ),
                {
                    "i": aid,
                    "n": name,
                    "s": json.dumps(spec),
                    "p": parent_id,
                    "o": json.dumps(overrides),
                },
            )
            conn.execute(
                text(
                    "INSERT INTO agent_versions (id, agent_id, version, spec, created_at) VALUES (:v, :i, 1, :s, '2026-01-01')"
                ),
                {"v": f"v-{aid}", "i": aid, "s": json.dumps(spec)},
            )
    command.upgrade(cfg, "0037")
    with engine.connect() as conn:
        skills = {r.name: r for r in conn.execute(text("SELECT * FROM library_skills")).fetchall()}
        agents = {r.name: r for r in conn.execute(text("SELECT * FROM agents")).fetchall()}
        versions = {
            r.agent_id: json.loads(r.spec)
            for r in conn.execute(text("SELECT * FROM agent_versions")).fetchall()
        }
    engine.dispose()
    assert set(skills) == {"Stary", "Rodzic: narzędzia", "Dziecko: narzędzia"}
    gen = skills["Rodzic: narzędzia"]
    assert json.loads(gen.tools) == [{"service_id": "svc", "operation": "get"}]
    assert json.loads(gen.mcp_servers) == ["m1", "m2"]
    assert json.loads(gen.mcp_tool_filter) == {"m1": ["a"]}  # zawężenie przeszło na skill
    assert json.loads(gen.knowledge) == ["k1"]
    rodzic = json.loads(agents["Rodzic"].spec)
    assert rodzic["skills"] == ["s-stary", gen.id] and not {
        "tools",
        "mcp_servers",
        "knowledge",
    } & set(rodzic)
    assert rodzic["builtin_tools"] == ["files_read"]  # uprawnienia zostają na agencie
    # child nadpisał tylko wiedzę: własny skill z wiedzą, a narzędzia i MCP dziedziczy po parencie przez jego skill
    own = skills["Dziecko: narzędzia"]
    assert json.loads(own.knowledge) == ["k2"] and json.loads(own.tools) == []
    dziecko = json.loads(agents["Dziecko"].spec)
    assert dziecko["skills"] == ["s-stary", gen.id, own.id]
    assert json.loads(agents["Dziecko"].overrides) == {"skills": dziecko["skills"]}
    assert json.loads(agents["Prosty"].spec) == {"name": "Prosty", "skills": []}
    assert versions["a1"]["skills"] == rodzic["skills"] and "tools" not in versions["a1"]


def test_0052_moves_builtin_tools_and_builder_into_generated_skills(tmp_path: Path):
    """Narzędzia wbudowane i zakresy budowania przechodzą z agenta do skilla, child dziedziczy przez skille."""
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0051")
    parent = {
        "name": "Rodzic",
        "skills": ["s1"],
        "builtin_tools": ["files_read"],
        "builder": ["agents"],
    }
    child = {**parent, "name": "Dziecko", "builtin_tools": ["shell"]}
    plain = {"name": "Prosty", "skills": [], "builtin_tools": [], "builder": []}
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at) VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO library_skills (id, name, instructions, tools, output_template, created_at, updated_at, owner_id, mcp_servers) VALUES ('s1', 'Stary', '', '[]', '', '2026-01-01', '2026-01-01', 'u1', '[]')"
            )
        )
        for aid, name, spec, parent_id, overrides in (
            ("a1", "Rodzic", parent, None, {}),
            ("a2", "Dziecko", child, "a1", {"builtin_tools": ["shell"]}),
            ("a3", "Prosty", plain, None, {}),
        ):
            conn.execute(
                text(
                    "INSERT INTO agents (id, name, spec, version, created_at, updated_at, owner_id, parent_id, overrides) VALUES (:i, :n, :s, 1, '2026-01-01', '2026-01-01', 'u1', :p, :o)"
                ),
                {
                    "i": aid,
                    "n": name,
                    "s": json.dumps(spec),
                    "p": parent_id,
                    "o": json.dumps(overrides),
                },
            )
            conn.execute(
                text(
                    "INSERT INTO agent_versions (id, agent_id, version, spec, created_at) VALUES (:v, :i, 1, :s, '2026-01-01')"
                ),
                {"v": f"v-{aid}", "i": aid, "s": json.dumps(spec)},
            )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        skills = {r.name: r for r in conn.execute(text("SELECT * FROM library_skills")).fetchall()}
        agents = {r.name: r for r in conn.execute(text("SELECT * FROM agents")).fetchall()}
        versions = {
            r.agent_id: json.loads(r.spec)
            for r in conn.execute(text("SELECT * FROM agent_versions")).fetchall()
        }
    engine.dispose()
    assert set(skills) == {
        "Stary",
        "Rodzic: narzędzia wbudowane i budowanie",
        "Dziecko: narzędzia wbudowane",
    }
    gen = skills["Rodzic: narzędzia wbudowane i budowanie"]
    assert json.loads(gen.builtin_tools) == ["files_read"] and json.loads(gen.builder) == ["agents"]
    rodzic = json.loads(agents["Rodzic"].spec)
    assert rodzic["skills"] == ["s1", gen.id] and not {"builtin_tools", "builder"} & set(rodzic)
    own = skills["Dziecko: narzędzia wbudowane"]
    assert json.loads(own.builtin_tools) == ["shell"] and json.loads(own.builder) == []
    dziecko = json.loads(agents["Dziecko"].spec)
    assert dziecko["skills"] == ["s1", gen.id, own.id]
    assert json.loads(agents["Dziecko"].overrides) == {"skills": dziecko["skills"]}
    assert json.loads(agents["Prosty"].spec) == {"name": "Prosty", "skills": []}
    assert versions["a1"]["skills"] == rodzic["skills"] and "builder" not in versions["a1"]


def test_0038_sets_creator_and_editor_to_owner_and_fills_updated_at(tmp_path: Path):
    """Istniejące elementy dostają twórcę i edytującego = właściciela, a tabele bez ``updated_at`` dostają go z ``created_at``."""
    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0037")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at) VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO folders (id, owner_id, name, scope, created_at) VALUES ('f1', 'u1', 'Folder', 'agents', '2026-02-03')"
            )
        )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT * FROM folders WHERE id = 'f1'")).one()
    engine.dispose()
    assert (row.created_by, row.updated_by) == ("u1", "u1")
    assert str(row.updated_at).startswith("2026-02-03")


def test_0040_publishes_existing_objects_and_pages(tmp_path: Path):
    """Istniejące obiekty i strony są po migracji opublikowane w swojej aktualnej wersji."""
    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0039")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at) VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO object_defs (id, key, name, description, fields, version, created_at, updated_at, owner_id)"
                " VALUES ('o1', 'k', 'K', '', '[{\"key\": \"a\"}]', 3, '2026-01-01', '2026-01-01', 'u1')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO pages (id, name, description, components, version, created_at, updated_at, owner_id)"
                " VALUES ('p1', 'P', '', '[{\"id\": \"x\"}]', 2, '2026-01-01', '2026-01-01', 'u1')"
            )
        )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        obj = conn.execute(
            text("SELECT published_version, published_fields FROM object_defs")
        ).one()
        page = conn.execute(text("SELECT published_version, published_components FROM pages")).one()
    engine.dispose()
    assert obj.published_version == 3 and '"a"' in obj.published_fields
    assert page.published_version == 2 and '"x"' in page.published_components


def test_0054_moves_process_schedule_into_schedule_trigger_service(tmp_path: Path):
    """Proces ze startem „Harmonogram” dostaje usługę „Harmonogram” z tym samym cronem i parametrami,
    a jego bloczek startowy (szkic i wersja opublikowana) staje się startem ręcznym."""
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0053")
    spec = json.dumps(
        {
            "name": "Raport",
            "trigger": {
                "kind": "schedule",
                "schedule": "0  8 * * 1-5",
                "params": {"klient": "ACME"},
            },
        }
    )
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at)"
                " VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO processes (id, name, spec, version, created_at, updated_at, owner_id, visibility,"
                " tags, created_by, updated_by, published_version) VALUES ('p1', 'Raport', :s, 1, '2026-01-01',"
                " '2026-01-01', 'u1', 'private', '[]', 'u1', 'u1', 1)"
            ),
            {"s": spec},
        )
        conn.execute(
            text(
                "INSERT INTO process_versions (id, process_id, version, spec, created_at, note)"
                " VALUES ('v1', 'p1', 1, :s, '2026-01-01', '')"
            ),
            {"s": spec},
        )
    command.upgrade(cfg, "0062")  # sprzed 0063: lista procesów jeszcze w konfiguracji usługi
    with engine.connect() as conn:
        svc = conn.execute(
            text("SELECT name, kind, event_name, enabled, config, owner_id FROM trigger_services")
        ).one()
        draft = conn.execute(text("SELECT spec FROM processes")).scalar_one()
        published = conn.execute(text("SELECT spec FROM process_versions")).scalar_one()
    engine.dispose()
    assert (svc.name, svc.kind, svc.event_name, bool(svc.enabled), svc.owner_id) == (
        "Harmonogram: Raport",
        "schedule",
        "",
        True,
        "u1",
    )
    assert json.loads(svc.config) == {
        "cron": "0 8 * * 1-5",
        "processes": [{"process_id": "p1", "params": {"klient": "ACME"}}],
    }
    assert (
        json.loads(draft)["trigger"]
        == {"kind": "manual", "params": {}}
        == json.loads(published)["trigger"]
    )
    assert draft == published


def test_0063_moves_schedule_binding_from_service_config_into_process_spec(tmp_path: Path):
    """Migracja 0063 przenosi listę procesów z ``trigger_services.config`` do bloczków startowych procesów
    (``kind=schedule`` + ``service_id``); w konfiguracji usługi zostaje samo cron."""
    import json

    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0062")
    spec = json.dumps({"name": "Raport", "trigger": {"kind": "manual", "event": "", "params": {}}})
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at)"
                " VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO processes (id, name, spec, version, created_at, updated_at, owner_id, visibility,"
                " tags, created_by, updated_by, published_version) VALUES ('p1', 'Raport', :s, 1, '2026-01-01',"
                " '2026-01-01', 'u1', 'private', '[]', 'u1', 'u1', 1)"
            ),
            {"s": spec},
        )
        conn.execute(
            text(
                "INSERT INTO process_versions (id, process_id, version, spec, created_at, note)"
                " VALUES ('v1', 'p1', 1, :s, '2026-01-01', '')"
            ),
            {"s": spec},
        )
        conn.execute(
            text(
                "INSERT INTO trigger_services (id, name, kind, event_name, enabled, config, created_at, owner_id)"
                " VALUES ('s1', 'Co rano', 'schedule', '', 1, :c, '2026-01-01', 'u1')"
            ),
            {
                "c": json.dumps(
                    {
                        "cron": "0 8 * * 1-5",
                        "processes": [{"process_id": "p1", "params": {"klient": "ACME"}}],
                    }
                )
            },
        )
    command.upgrade(cfg, "0063")
    with engine.connect() as conn:
        config = conn.execute(text("SELECT config FROM trigger_services")).scalar_one()
        draft = conn.execute(text("SELECT spec FROM processes")).scalar_one()
        published = conn.execute(text("SELECT spec FROM process_versions")).scalar_one()
    engine.dispose()
    assert json.loads(config) == {"cron": "0 8 * * 1-5"}  # lista procesów zniknęła z konfiguracji
    expected = {
        "kind": "schedule",
        "event": "",
        "service_id": "s1",
        "params": {"klient": "ACME"},
    }
    assert json.loads(draft)["trigger"] == expected == json.loads(published)["trigger"]
    # 0064: harmonogram to zwykłe zdarzenie, proces czeka na nie po nazwie
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        event = conn.execute(text("SELECT event_name FROM trigger_services")).scalar_one()
        draft = conn.execute(text("SELECT spec FROM processes")).scalar_one()
        published = conn.execute(text("SELECT spec FROM process_versions")).scalar_one()
    engine.dispose()
    assert event == "Co rano"
    expected = {"kind": "event", "event": "Co rano", "params": {"klient": "ACME"}}
    assert json.loads(draft)["trigger"] == expected == json.loads(published)["trigger"]


def test_0137_gives_existing_links_and_devices_a_page_service(tmp_path: Path):
    """Link i tablety włączone w edytorze strony dostają usługę „Strona”, a ich tokeny zostają bez zmian."""
    from sqlalchemy import text

    url = f"sqlite+aiosqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0136")
    engine = create_engine(url.replace("+aiosqlite", ""))
    now = "2026-12-29 10:00:00"
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_technical, is_active, created_at) "
                "VALUES ('u1', 'ola', 'Ola', 0, 1, :now)"
            ),
            {"now": now},
        )
        for page_id, name in (("p1", "Oferta"), ("p2", "Salka"), ("p3", "Bez linku")):
            db.execute(
                text(
                    "INSERT INTO pages (id, name, description, components, version, in_menu, owner_id, created_at, updated_at) "
                    "VALUES (:id, :name, '', '[]', 0, 1, 'u1', :now, :now)"
                ),
                {"id": page_id, "name": name, "now": now},
            )
        db.execute(
            text(
                "INSERT INTO page_publications (page_id, enabled, login_required, external, origins, token_hash, "
                "token_sealed, grants, updated_by, updated_at) VALUES ('p1', 1, 0, 0, '[]', 'h1', 's1', '{}', 'u1', :now)"
            ),
            {"now": now},
        )
        db.execute(
            text(
                "INSERT INTO page_devices (id, page_id, name, idle_seconds, refresh_seconds, token_hash, created_by, "
                "created_at) VALUES ('d1', 'p2', 'Recepcja', 60, 60, 'h2', 'u1', :now)"
            ),
            {"now": now},
        )
    command.upgrade(cfg, "head")
    with engine.connect() as db:
        rows = db.execute(
            text("SELECT name, page_id, kind, owner_id FROM trigger_services ORDER BY name")
        ).all()
        assert [tuple(r) for r in rows] == [
            ("Oferta", "p1", "page", "u1"),
            ("Salka", "p2", "page", "u1"),
        ]
        assert db.execute(text("SELECT token_hash FROM page_publications")).scalar() == "h1"
        assert db.execute(text("SELECT token_hash FROM page_devices")).scalar() == "h2"
