"""SQLite. Uma conexão por thread, WAL ligado."""
import gzip
import json
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY, ts INTEGER, v TEXT);
CREATE TABLE IF NOT EXISTS parts(
  match_id TEXT, pid INTEGER, source TEXT, patch TEXT, ts INTEGER,
  champ INTEGER, role TEXT, win INTEGER, opp INTEGER, me INTEGER DEFAULT 0,
  data TEXT, PRIMARY KEY(match_id, pid, source));
CREATE INDEX IF NOT EXISTS ix_parts ON parts(source, role, champ);
CREATE TABLE IF NOT EXISTS mine(
  match_id TEXT PRIMARY KEY, ts INTEGER, pid INTEGER, champ INTEGER, role TEXT,
  win INTEGER, queue INTEGER, duration INTEGER, raw BLOB, tl BLOB,
  report TEXT, coach TEXT);
CREATE TABLE IF NOT EXISTS live(
  id INTEGER PRIMARY KEY, started INTEGER, riot_id TEXT, champ_key TEXT,
  match_id TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS clips(
  id INTEGER PRIMARY KEY, match_id TEXT, a REAL, b REAL, file TEXT, title TEXT, made INTEGER, kind TEXT, cuts TEXT, score REAL);
CREATE TABLE IF NOT EXISTS elo(
  who TEXT, queue TEXT, ts INTEGER, src TEXT, tier TEXT, div TEXT, lp INTEGER, wins INTEGER, losses INTEGER, PRIMARY KEY(who, queue, ts));
"""
LATER = {"clips": {"kind": "TEXT", "cuts": "TEXT", "score": "REAL"}}         # colunas que chegaram depois da tabela


def pack(obj):
    return gzip.compress(json.dumps(obj, separators=(",", ":")).encode())


def unpack(blob):
    return json.loads(gzip.decompress(blob)) if blob else None


class DB:
    def __init__(self, path):
        self.path = str(path)
        self.local = threading.local()
        self.write = threading.RLock()
        with self.write:
            self.conn.executescript(SCHEMA)
            for table, cols in LATER.items():
                have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
                for name, kind in cols.items():
                    if name not in have:
                        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            self.conn.commit()

    @property
    def conn(self):
        c = getattr(self.local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            self.local.c = c
        return c

    def close(self):
        """Fecha a conexão desta thread."""
        c = getattr(self.local, "c", None)
        if c is not None:
            c.close()
            self.local.c = None

    def all(self, sql, *args):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.conn.execute(sql, args).fetchone()

    def run(self, sql, *args):
        with self.write:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def get(self, key, default=None):
        row = self.one("SELECT v FROM kv WHERE k=?", key)
        return json.loads(row["v"]) if row else default

    def set(self, key, value):
        self.run("INSERT OR REPLACE INTO kv VALUES(?,?)", key, json.dumps(value, ensure_ascii=False))

    def add_parts(self, rows, source, my_pid=None):
        with self.write:
            self.conn.executemany(
                "INSERT OR REPLACE INTO parts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                [(r["match_id"], r["pid"], source, r["patch"], r["ts"], r["champ"], r["role"],
                  r["win"], r["opp"], int(r["pid"] == my_pid),
                  json.dumps(r["data"], separators=(",", ":"))) for r in rows])
            self.conn.commit()
