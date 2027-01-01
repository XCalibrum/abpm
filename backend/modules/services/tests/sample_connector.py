# SPDX-License-Identifier: LicenseRef-ABPM
# ruff: noqa: S608
"""Łącznik próbny na prawdziwej bazie SQLite w pamięci: wspólny dla testów usług, obiektów zewnętrznych i stron."""

from __future__ import annotations

import re
import sqlite3
from typing import Any, ClassVar

from modules.services import connectors

WRITES = ("insert", "update", "delete")


class SqliteConnector:
    """Łącznik próbny na prawdziwej bazie SQLite w pamięci."""

    label: ClassVar = {"pl": "Próbna baza", "en": "Sample database"}
    language = "sql"
    example = "SELECT 1"
    fields: ClassVar = [
        {"key": "host", "label": {"pl": "Serwer", "en": "Host"}, "type": "text", "required": True},
        {"key": "port", "label": {"pl": "Port", "en": "Port"}, "type": "number", "default": 5432},
        {"key": "tls", "label": {"pl": "TLS", "en": "TLS"}, "type": "boolean", "default": True},
    ]
    credentials: ClassVar = ["basic"]

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(
            "CREATE TABLE orders (id INTEGER PRIMARY KEY, city TEXT, total REAL);"
            "INSERT INTO orders VALUES (1, 'Kraków', 10.5), (2, 'Gdynia', 20), (3, 'Kraków', 7);"
        )
        self.seen: list[connectors.Connection] = []
        self.fail: Exception | None = None
        self.selects = 0

    def clean(self, options: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if " " in options["host"]:
            raise ValueError("Adres serwera nie ma spacji.")
        return options, f"sample://{options['host']}:{options['port']}"

    def targets(self, options: dict[str, Any]) -> list[tuple[str, int]]:
        return [(options["host"], options["port"])]

    def check(self, text: str) -> dict[str, Any]:
        word = text.split()[0].lower()
        if word not in ("select", *WRITES):
            return {"problems": [{"message": "Nieznane polecenie.", "line": 1, "column": 1}]}
        return {
            "read_only": word == "select",
            "params": re.findall(r":([a-z_]+)", text),
            "formatted": text.strip(),
        }

    async def test(self, conn: connectors.Connection) -> str:
        self.seen.append(conn)
        return "Próbna 1.0"

    async def run(self, conn, text, values, *, max_rows, read_only):
        self.seen.append(conn)
        if self.fail:
            raise self.fail
        cur = self.db.execute(text, values)
        if cur.description is None:
            return {"rows": [], "affected": cur.rowcount}
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r, strict=True)) for r in cur.fetchmany(max_rows + 1)]
        return {"columns": [{"name": n, "type": "text"} for n in names], "rows": rows}

    TABLES = "SELECT name FROM sqlite_master WHERE type = 'table'"
    catalog: ClassVar = [
        {
            "key": "tables",
            "label": {"pl": "Lista tabel", "en": "List of tables"},
            "language": "sql",
            "default": TABLES,
        }
    ]

    def check_catalog(self, key: str, text: str) -> str | None:
        return None if text.lower().startswith("select") else "Polecenie ma tylko czytać."

    def commands(self, values: dict[str, str]) -> dict[str, list[str]]:
        return {"resources": [values.get("tables") or self.TABLES], "describe": []}

    async def resources(self, conn, q, limit, offset):
        self.seen.append(conn)
        return {"items": [{"name": "orders", "kind": "table", "description": ""}], "total": 1}

    async def describe(self, conn, name):
        return {
            "columns": [{"name": "id", "type": "integer"}, {"name": "x", "type": "blob"}],
            "key": ["id"],
        }

    # ------------------------------------------------ wiersze (obiekty zewnętrzne)

    def _where(self, node: dict[str, Any] | None, values: list[Any]) -> str:
        if node is None:
            return "1=1"
        if "items" in node:
            parts = [self._where(i, values) for i in node["items"]]
            return "(" + f" {node['op']} ".join(parts) + ")" if parts else "1=1"
        op = node["op"]
        if op == "never":
            return "1=0"
        column = f'"{node["column"]}"'
        if op in ("null", "not_null"):
            return f"{column} IS {'NOT ' if op == 'not_null' else ''}NULL"
        value = node["value"]
        if op == "contains":
            values.append(f"%{value}%")
            return f"{column} LIKE ?"
        values.append(value.isoformat() if hasattr(value, "isoformat") else value)
        sign = {"eq": "=", "ne": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[op]
        found = f"{column} {sign} ?"
        return f"({found} OR {column} IS NULL)" if op == "ne" else found

    def _from(self, source: dict[str, Any]) -> str:
        return f"({source['query']})" if "query" in source else f'"{source["resource"]}"'

    def _rows(self, sql: str, values: list[Any]) -> list[dict[str, Any]]:
        cur = self.db.execute(sql, values)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]

    async def select(self, conn, source, *, columns, where, order, limit, offset):
        self.selects += 1
        values: list[Any] = []
        cond = self._where(where, values)
        base = f"FROM {self._from(source)} WHERE {cond}"
        names = ", ".join(f'"{c}"' for c in columns)
        by = ", ".join(f'"{c}" {"DESC" if d else "ASC"}' for c, d in order)
        rows = self._rows(
            f"SELECT {names} {base} ORDER BY {by} LIMIT {limit} OFFSET {offset}", values
        )
        return {"rows": rows, "total": self._rows(f"SELECT count(*) AS n {base}", values)[0]["n"]}

    async def aggregate(self, conn, source, *, groups, column, where, limit):
        values: list[Any] = []
        cond = self._where(where, values)
        by = [f'date("{g["column"]}")' if g["by_day"] else f'"{g["column"]}"' for g in groups]
        picked = [f"{g} AS g{i}" for i, g in enumerate(by)] + ["count(*) AS n"]
        if column:
            picked += [f'{f}("{column}") AS {f}_' for f in ("count", "sum", "min", "max")]
        sql = f"SELECT {', '.join(picked)} FROM {self._from(source)} WHERE {cond}"
        if by:
            sql += f" GROUP BY {', '.join(by)} ORDER BY {', '.join(by)} LIMIT {limit}"
        return [
            {
                "groups": [r[f"g{i}"] for i in range(len(groups))],
                "rows": r["n"],
                **{f: r.get(f"{f}_") for f in ("count", "sum", "min", "max")},
            }
            for r in self._rows(sql, values)
        ]

    @staticmethod
    def _plain(values: dict[str, Any]) -> list[Any]:
        return [v.isoformat() if hasattr(v, "isoformat") else v for v in values.values()]

    async def insert(self, conn, resource, *, key, values):
        names = ", ".join(f'"{c}"' for c in values)
        marks = ", ".join("?" for _ in values)
        sql = f'INSERT INTO "{resource}" ({names}) VALUES ({marks}) RETURNING ' + ", ".join(key)
        found = self.db.execute(sql, self._plain(values)).fetchone()
        return dict(zip(key, found, strict=True))

    async def update(self, conn, resource, *, key, values):
        sets = ", ".join(f'"{c}" = ?' for c in values)
        cond = " AND ".join(f'"{k}" = ?' for k in key)
        sql = f'UPDATE "{resource}" SET {sets} WHERE {cond}'
        return self.db.execute(sql, [*self._plain(values), *key.values()]).rowcount

    async def delete(self, conn, resource, *, key):
        cond = " AND ".join(f'"{k}" = ?' for k in key)
        return self.db.execute(
            f'DELETE FROM "{resource}" WHERE {cond}', list(key.values())
        ).rowcount
