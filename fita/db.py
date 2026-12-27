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
CREATE TABLE IF NOT EXISTS games(
  who TEXT, match_id TEXT, queue INTEGER, ts INTEGER, champ INTEGER, win INTEGER, k INTEGER, d INTEGER, a INTEGER, PRIMARY KEY(who, match_id));
CREATE TABLE IF NOT EXISTS board(
  who TEXT, match_id TEXT, queue INTEGER, mode TEXT, ts INTEGER, duration INTEGER, champ INTEGER, win INTEGER, early INTEGER, k INTEGER, d INTEGER, a INTEGER,
  cs INTEGER, gold INTEGER, dmg INTEGER, level INTEGER, place INTEGER, items TEXT, spells TEXT, cards TEXT, more BLOB, PRIMARY KEY(who, match_id));
CREATE TABLE IF NOT EXISTS plays(who TEXT, match_id TEXT, ts INTEGER, data TEXT, PRIMARY KEY(who, match_id));
CREATE TABLE IF NOT EXISTS notes(champ INTEGER PRIMARY KEY, text TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS guesses(
  at INTEGER PRIMARY KEY, champ INTEGER, role TEXT, foe INTEGER, p REAL, margin REAL, match_id TEXT, win INTEGER, who TEXT);
"""
LATER = {"clips": {"kind": "TEXT", "cuts": "TEXT", "score": "REAL", "who": "TEXT"}, "elo": {"champ": "INTEGER", "win": "INTEGER"}}         # colunas que chegaram depois da tabela
# o que é da conta que está jogando. Quando outra entra, isto vai para uma tabela away_ do mesmo formato, com a dona anotada, e volta quando ela voltar
HERS = ("mine", "parts", "live")
KEPT = ("riot_id", "icon", "rank", "mastery", "skipped", "rows_version", "report_stamp")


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
            for t in HERS:
                self.conn.execute(f"CREATE TABLE IF NOT EXISTS away_{t} AS SELECT '' AS owner, * FROM {t} WHERE 0")
                self.conn.execute(f"CREATE INDEX IF NOT EXISTS ix_away_{t} ON away_{t}(owner)")
                for c in set(self.cols(t)) - set(self.cols(f"away_{t}")):          # a tabela ganhou coluna em versão nova: a das contas guardadas ganha também
                    self.conn.execute(f"ALTER TABLE away_{t} ADD COLUMN {c}")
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

    # --- troca de conta -------------------------------------------------------------
    def cols(self, table):
        return [r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")]

    def change(self, old, new, riot_id=None, more=None):
        """Sai uma conta e entra outra, de uma vez só: ou troca tudo, ou não troca nada. `more` é o que mais guardar da que sai.
        Devolve o que estava guardado da que entra. Se ela já jogou com o app aberto antes de a gente perceber a troca, essa partida fica com ela."""
        marks, pick = ",".join("?" * len(KEPT)), {"mine": ("1", ()), "parts": ("source='mine'", ()), "live": ("riot_id IS NOT ?", (riot_id,))}
        with self.write:
            c = self.conn
            try:
                c.execute("BEGIN IMMEDIATE")
                if old:
                    for t, (which, args) in pick.items():
                        l = ",".join(self.cols(t))
                        c.execute(f"DELETE FROM away_{t} WHERE owner=?", (old,))
                        c.execute(f"INSERT INTO away_{t}(owner,{l}) SELECT ?,{l} FROM {t} WHERE {which}", (old, *args))
                    kv = {r["k"]: json.loads(r["v"]) for r in c.execute(f"SELECT k,v FROM kv WHERE k IN ({marks})", KEPT)}
                    c.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", ("away:" + old, json.dumps(dict(kv, more=more), ensure_ascii=False)))
                c.execute("DELETE FROM mine")
                c.execute("DELETE FROM parts")
                c.execute(f"DELETE FROM live WHERE {pick['live'][0]}", pick["live"][1])
                c.execute(f"DELETE FROM kv WHERE k IN ({marks})", KEPT)
                for t in HERS:
                    l = ",".join(self.cols(t))
                    c.execute(f"INSERT OR IGNORE INTO {t}({l}) SELECT {l} FROM away_{t} WHERE owner=?", (new,))
                    c.execute(f"DELETE FROM away_{t} WHERE owner=?", (new,))
                row = c.execute("SELECT v FROM kv WHERE k=?", ("away:" + new,)).fetchone()
                back = json.loads(row["v"]) if row else {}
                for k in KEPT:
                    if back.get(k) is not None:
                        c.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, json.dumps(back[k], ensure_ascii=False)))
                c.execute("DELETE FROM kv WHERE k=?", ("away:" + new,))
                c.execute("INSERT OR REPLACE INTO kv VALUES('owner',?)", (json.dumps(new),))
                c.commit()
                return back
            except Exception:
                c.rollback()
                raise

    def away(self):
        """As outras contas guardadas: [(Riot ID, quantas partidas)]."""
        n = {r["owner"]: r["n"] for r in self.all("SELECT owner, COUNT(*) n FROM away_mine GROUP BY owner")}
        return [(json.loads(r["v"]).get("riot_id") or "Conta sem nome", n.get(r["k"][5:], 0)) for r in self.all("SELECT k,v FROM kv WHERE k LIKE 'away:%' ORDER BY k")]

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
