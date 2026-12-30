"""
Lapisan data OKR berbasis SQLite.

Tabel:
  objectives   - tujuan per tim per kuartal
  key_results  - hasil terukur milik sebuah objective
  audit_log    - riwayat setiap perubahan (siapa, apa, kapan, nilai lama -> baru)
  access_log   - riwayat akses ke data sensitif (siapa melihat daftar risiko individu, kapan)

Database dibuat otomatis (data/okr.db) dan diisi awal dari data/processed/okr.csv
bila belum ada. Progres dan status selalu dihitung dari baseline/target/realisasi,
tidak disimpan, agar tidak pernah tidak konsisten.
"""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "okr.db"
SEED_CSV = ROOT / "data" / "processed" / "okr.csv"

ON_TRACK, AT_RISK = 70, 40  # batas status (persen progres)

SCHEMA = """
CREATE TABLE IF NOT EXISTS objectives (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    quarter       TEXT NOT NULL,
    department    TEXT NOT NULL,
    team          TEXT NOT NULL,
    title         TEXT NOT NULL,
    owner_emp_id  TEXT,
    created_by    TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS key_results (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    objective_id  INTEGER NOT NULL REFERENCES objectives(id) ON DELETE CASCADE,
    title         TEXT NOT NULL,
    unit          TEXT NOT NULL,
    direction     TEXT NOT NULL CHECK (direction IN ('up', 'down')),
    baseline      REAL NOT NULL,
    target        REAL NOT NULL CHECK (target <> baseline),
    actual        REAL,
    updated_by    TEXT,
    updated_at    TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    changed_at  TEXT NOT NULL,
    changed_by  TEXT NOT NULL,
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_id   INTEGER NOT NULL,
    field       TEXT,
    old_value   TEXT,
    new_value   TEXT
);
CREATE TABLE IF NOT EXISTS access_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    accessed_at TEXT NOT NULL,
    username    TEXT NOT NULL,
    role        TEXT NOT NULL,
    resource    TEXT NOT NULL,
    detail      TEXT,
    granted     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_obj_scope ON objectives (quarter, department, team);
CREATE INDEX IF NOT EXISTS idx_kr_obj ON key_results (objective_id);
"""


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _log(cur, user, action, entity, entity_id, field=None, old=None, new=None):
    cur.execute("INSERT INTO audit_log (changed_at, changed_by, action, entity, entity_id, field, old_value, new_value)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (_now(), user, action, entity, entity_id, field,
                 None if old is None else str(old), None if new is None else str(new)))


def init_db(force: bool = False):
    """Buat skema; isi data awal dari okr.csv bila database masih kosong."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if force and DB_PATH.exists():
        DB_PATH.unlink()
    with closing(connect()) as conn, conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM objectives").fetchone()[0] or not SEED_CSV.exists():
            return
        seed = pd.read_csv(SEED_CSV)
        cur, ts = conn.cursor(), "2026-12-01 00:00:00"
        for (q, dept, team, _, title), g in seed.groupby(
                ["quarter", "department", "team", "objective_id", "objective"], sort=False):
            cur.execute("INSERT INTO objectives (quarter, department, team, title, owner_emp_id, created_by, created_at)"
                        " VALUES (?, ?, ?, ?, ?, 'seed', ?)", (q, dept, team, title, g["owner_emp_id"].iloc[0], ts))
            oid = cur.lastrowid
            cur.executemany(
                "INSERT INTO key_results (objective_id, title, unit, direction, baseline, target, actual, updated_by,"
                " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'seed', ?)",
                [(oid, r.key_result, r.unit, r.direction, r.baseline, r.target, r.actual, ts)
                 for r in g.itertuples()])


# ------------------------------------------------------------------ baca
def add_progress(df: pd.DataFrame) -> pd.DataFrame:
    span = df["target"] - df["baseline"]
    prog = ((df["actual"] - df["baseline"]) / span).clip(0, 1.2) * 100
    df["progress_pct"] = prog.round(1)
    df["status"] = np.select([prog >= ON_TRACK, prog >= AT_RISK, prog.notna()],
                             ["On Track", "At Risk", "Off Track"], "Belum diisi")
    return df


def key_results(quarter=None, department=None, team=None) -> pd.DataFrame:
    sql = """SELECT kr.id AS kr_id, o.id AS objective_id, o.quarter, o.department, o.team,
                    o.title AS objective, kr.title AS key_result, kr.unit, kr.direction,
                    kr.baseline, kr.target, kr.actual, o.owner_emp_id, kr.updated_by, kr.updated_at
             FROM key_results kr JOIN objectives o ON o.id = kr.objective_id WHERE 1=1"""
    params = []
    for col, val in [("o.quarter", quarter), ("o.department", department), ("o.team", team)]:
        if val:
            sql += f" AND {col} = ?"
            params.append(val)
    with closing(connect()) as conn:
        df = pd.read_sql_query(sql + " ORDER BY o.quarter, o.department, o.team, o.id, kr.id", conn, params=params)
    return add_progress(df)


def objectives(quarter, department, team) -> pd.DataFrame:
    with closing(connect()) as conn:
        return pd.read_sql_query("SELECT id, title, owner_emp_id FROM objectives WHERE quarter=? AND department=?"
                                 " AND team=? ORDER BY id", conn, params=[quarter, department, team])


def quarters() -> list:
    with closing(connect()) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT quarter FROM objectives ORDER BY quarter")]


def audit_log(limit: int = 100) -> pd.DataFrame:
    with closing(connect()) as conn:
        return pd.read_sql_query("SELECT * FROM audit_log WHERE changed_by <> 'seed' ORDER BY id DESC LIMIT ?",
                                 conn, params=[limit])


def access_log(limit: int = 100) -> pd.DataFrame:
    with closing(connect()) as conn:
        return pd.read_sql_query("SELECT * FROM access_log ORDER BY id DESC LIMIT ?", conn, params=[limit])


def log_access(username, role, resource, detail="", granted=True):
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO access_log (accessed_at, username, role, resource, detail, granted)"
                     " VALUES (?, ?, ?, ?, ?, ?)", (_now(), username, role, resource, detail, int(granted)))


def objective_department(objective_id):
    with closing(connect()) as conn:
        r = conn.execute("SELECT department FROM objectives WHERE id = ?", (objective_id,)).fetchone()
    return None if r is None else r[0]


def kr_departments(kr_ids) -> dict:
    """{kr_id: departemen} untuk memeriksa hak ubah sebelum menyimpan."""
    ids = [int(i) for i in kr_ids]
    if not ids:
        return {}
    with closing(connect()) as conn:
        rows = conn.execute(f"SELECT kr.id, o.department FROM key_results kr JOIN objectives o"
                            f" ON o.id = kr.objective_id WHERE kr.id IN ({','.join('?' * len(ids))})", ids)
        return dict(rows.fetchall())


# ------------------------------------------------------------------ tulis (dengan validasi + audit)
def _require(value, name):
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"{name} wajib diisi.")
    return value.strip() if isinstance(value, str) else value


def add_objective(quarter, department, team, title, owner_emp_id, user) -> int:
    quarter, department, team = _require(quarter, "Kuartal"), _require(department, "Departemen"), _require(team, "Tim")
    title, user = _require(title, "Judul objective"), _require(user, "Nama pengguna")
    if len(title) < 10:
        raise ValueError("Judul objective terlalu pendek (minimal 10 karakter).")
    with closing(connect()) as conn, conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO objectives (quarter, department, team, title, owner_emp_id, created_by, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)", (quarter, department, team, title, owner_emp_id, user, _now()))
        oid = cur.lastrowid
        _log(cur, user, "CREATE", "objective", oid, "title", None, title)
    return oid


def add_key_result(objective_id, title, unit, direction, baseline, target, user) -> int:
    objective_id, title = _require(objective_id, "Objective"), _require(title, "Judul key result")
    unit, user = _require(unit, "Satuan"), _require(user, "Nama pengguna")
    if direction not in ("up", "down"):
        raise ValueError("Arah harus 'naik' atau 'turun'.")
    try:
        baseline, target = float(baseline), float(target)
    except (TypeError, ValueError):
        raise ValueError("Baseline dan target harus berupa angka.")
    if baseline == target:
        raise ValueError("Target tidak boleh sama dengan baseline.")
    if (direction == "up") != (target > baseline):
        raise ValueError("Arah tidak sesuai: untuk 'naik' target harus lebih besar dari baseline, "
                         "untuk 'turun' target harus lebih kecil.")
    with closing(connect()) as conn, conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO key_results (objective_id, title, unit, direction, baseline, target, actual,"
                    " updated_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                    (objective_id, title, unit, direction, baseline, target, user, _now()))
        kid = cur.lastrowid
        _log(cur, user, "CREATE", "key_result", kid, "target", None, f"{baseline} -> {target} {unit}")
    return kid


def update_actuals(changes: dict, user) -> int:
    """changes: {kr_id: realisasi_baru}. Hanya nilai yang benar-benar berubah yang disimpan dan dicatat."""
    user = _require(user, "Nama pengguna")
    n = 0
    with closing(connect()) as conn, conn:
        cur = conn.cursor()
        for kr_id, new in changes.items():
            try:
                new = None if new in (None, "") else float(new)
            except (TypeError, ValueError):
                raise ValueError(f"Realisasi untuk KR {kr_id} harus berupa angka.")
            if new is not None and new < 0:
                raise ValueError(f"Realisasi untuk KR {kr_id} tidak boleh negatif.")
            old = cur.execute("SELECT actual FROM key_results WHERE id = ?", (kr_id,)).fetchone()
            if old is None or old[0] == new:
                continue
            cur.execute("UPDATE key_results SET actual = ?, updated_by = ?, updated_at = ? WHERE id = ?",
                        (new, user, _now(), kr_id))
            _log(cur, user, "UPDATE", "key_result", kr_id, "actual", old[0], new)
            n += 1
    return n


if __name__ == "__main__":
    init_db(force=True)
    print(f"Database dibuat ulang: {DB_PATH} ({len(key_results())} key result)")
