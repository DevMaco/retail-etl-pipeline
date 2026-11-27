"""Chargement en base : SQLite en local et en CI, MySQL en Docker.

Le chargement est idempotent : relancer le pipeline sur les mêmes fichiers
ne crée aucun doublon (clé primaire ticket + article et upsert), et un
fichier déjà traité avec le même contenu est ignoré (empreinte SHA-256).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .transform import Rejection, Sale

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def split_sql(script: str) -> list[str]:
    statements, buf = [], []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";")
            if stmt:
                statements.append(stmt)
            buf = []
    return statements


class Database:
    """Petite couche d'accès commune aux deux moteurs.

    Seules trois choses changent entre SQLite et MySQL ici : le marqueur de
    paramètre, la syntaxe d'upsert et le fichier de schéma.
    """

    dialect: str
    ph: str

    def __init__(self, conn):
        self.conn = conn

    # --- construction -----------------------------------------------------
    @classmethod
    def from_url(cls, url: str) -> Database:
        if url.startswith("sqlite:///"):
            return SQLiteDatabase(url.removeprefix("sqlite:///"))
        if url.startswith("mysql://"):
            return MySQLDatabase(url)
        raise ValueError(f"URL de base non supportée : {url}")

    def init_schema(self) -> None:
        for path in (SQL_DIR / self.dialect / "schema.sql", SQL_DIR / "views.sql"):
            for stmt in split_sql(path.read_text(encoding="utf-8")):
                self.execute(stmt)
        self.conn.commit()

    # --- primitives -------------------------------------------------------
    def execute(self, sql: str, params: tuple = ()):
        cur = self.conn.cursor()
        cur.execute(sql.replace("?", self.ph), params)
        return cur

    def executemany(self, sql: str, rows: Iterable[tuple]) -> None:
        rows = list(rows)
        if rows:
            self.conn.cursor().executemany(sql.replace("?", self.ph), rows)

    def query(self, sql: str, params: tuple = ()) -> list[tuple]:
        return list(self.execute(sql, params).fetchall())

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # --- métier -------------------------------------------------------------
    def upsert_sql(self, table: str, cols: list[str], key: list[str]) -> str:
        raise NotImplementedError

    def load_reference(self, stores: list[dict], products: list[dict]) -> None:
        self.executemany(self.upsert_sql("stores", ["store_id", "name", "city"], ["store_id"]),
                         [(s["store_id"], s["name"], s["city"]) for s in stores])
        self.executemany(
            self.upsert_sql("products", ["sku", "label", "category", "list_price"], ["sku"]),
            [(p["sku"], p["label"], p["category"], p["list_price"]) for p in products])

    def load_sales(self, sales: list[Sale], run_id: str) -> None:
        cols = ["ticket", "sku", "store_id", "sale_date", "qty", "unit_price", "amount", "run_id"]
        self.executemany(self.upsert_sql("sales", cols, ["ticket", "sku"]), [
            (s.ticket, s.sku, s.store_id, s.sale_date.isoformat(), s.qty,
             str(s.unit_price), str(s.amount), run_id) for s in sales])

    def load_rejections(self, rejections: list[Rejection], run_id: str) -> None:
        self.executemany(
            "INSERT INTO rejections (run_id, source_file, line_no, store_id, rule_name, detail, raw_line)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(run_id, r.source_file, r.line_no, r.store_id, r.rule, r.detail, r.raw) for r in rejections])

    def file_already_loaded(self, file_name: str, checksum: str) -> bool:
        rows = self.query("SELECT checksum FROM processed_files WHERE file_name = ?", (file_name,))
        return bool(rows) and rows[0][0] == checksum

    def forget_rejections(self, file_name: str) -> None:
        """Un fichier modifié à la source est retraité : ses anciens rejets ne comptent plus."""
        self.execute("DELETE FROM rejections WHERE source_file = ?", (file_name,))

    def mark_file_loaded(self, file_name: str, checksum: str, run_id: str) -> None:
        self.executemany(self.upsert_sql("processed_files", ["file_name", "checksum", "run_id"],
                                         ["file_name"]), [(file_name, checksum, run_id)])

    def record_run(self, run: dict) -> None:
        cols = list(run)
        self.executemany(self.upsert_sql("etl_runs", cols, ["run_id"]), [tuple(run.values())])


class SQLiteDatabase(Database):
    dialect = "sqlite"
    ph = "?"

    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        super().__init__(sqlite3.connect(path))
        self.conn.execute("PRAGMA foreign_keys = ON")

    def upsert_sql(self, table, cols, key):
        updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in key)
        return (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
                f" ON CONFLICT ({', '.join(key)}) DO UPDATE SET {updates}")


class MySQLDatabase(Database):
    dialect = "mysql"
    ph = "%s"

    def __init__(self, url: str):
        from urllib.parse import urlparse

        import pymysql  # importé ici : inutile en mode SQLite

        u = urlparse(url)
        conn = pymysql.connect(host=u.hostname, port=u.port or 3306, user=u.username,
                               password=u.password or "", database=u.path.lstrip("/"),
                               charset="utf8mb4")
        super().__init__(conn)

    def upsert_sql(self, table, cols, key):
        updates = ", ".join(f"{c} = new.{c}" for c in cols if c not in key)
        return (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
                f" AS new ON DUPLICATE KEY UPDATE {updates}")
