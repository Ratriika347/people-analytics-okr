"""
Autentikasi berbasis password yang terhubung ke data karyawan.

Identitas
  - Akun disimpan di tabel `users` (database data/okr.db), masing-masing terhubung ke satu emp_id.
  - Password hanya disimpan sebagai hash (scrypt, lewat werkzeug.security). Teks aslinya tidak pernah disimpan.

Terhubung ke data HR
  - Departemen, jabatan, dan level diambil langsung dari data karyawan (hr_clean.csv) lewat emp_id.
    Kalau karyawan pindah departemen di data HR, cakupan akses manajernya ikut berubah.
  - Karyawan yang sudah keluar (AttritionFlag = 1) otomatis tidak bisa masuk.
  - Peran hanya bisa diberikan ke karyawan yang memenuhi syarat (lihat ROLE_RULES).
  - HR Business Partner melayani departemen lain, jadi cakupannya disimpan sebagai penugasan
    (tabel `user_scopes`), bukan dari departemen tempat ia bekerja.

Pengamanan
  - Pesan gagal yang sama untuk username atau password salah (tidak membocorkan username yang ada).
  - Akun terkunci 15 menit setelah 5 kali gagal berturut-turut.
  - Sesi berakhir setelah 30 menit tidak aktif, atau 8 jam sejak masuk.
  - Password sementara (akun baru / reset) wajib diganti saat pertama masuk.
  - Setiap percobaan masuk, berhasil atau gagal, dicatat di log akses.

Di produksi, langkah "cocokkan password" diganti SSO perusahaan; pemetaan akun -> emp_id -> cakupan tetap sama.
"""
import re
import secrets
import string
import time
from contextlib import closing
from datetime import datetime, timedelta

import pandas as pd
from flask import has_request_context, session
from werkzeug.security import check_password_hash, generate_password_hash

from src import access, okr_db

MAX_FAILED = 5
LOCK_MINUTES = 15
IDLE_MINUTES = 30
MAX_SESSION_HOURS = 8
MIN_PASSWORD = 10
DEMO_PASSWORD = "PeopleDemo2026"
_DUMMY_HASH = generate_password_hash("dummy-password-untuk-menyamakan-waktu")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    username             TEXT NOT NULL UNIQUE,
    display_name         TEXT NOT NULL,
    password_hash        TEXT NOT NULL,
    role                 TEXT NOT NULL,
    emp_id               TEXT NOT NULL UNIQUE,
    is_active            INTEGER NOT NULL DEFAULT 1,
    is_demo              INTEGER NOT NULL DEFAULT 0,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts      INTEGER NOT NULL DEFAULT 0,
    locked_until         TEXT,
    password_changed_at  TEXT,
    last_login_at        TEXT,
    created_at           TEXT NOT NULL,
    created_by           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_scopes (
    username    TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    department  TEXT NOT NULL,
    PRIMARY KEY (username, department)
);
"""

# syarat peran berdasarkan data HR ------------------------------------------
ROLE_RULES = {
    "admin_hr": ("karyawan departemen Human Resources, level 3 ke atas",
                 lambda e: e["Department"] == "Human Resources" and e["JobLevel"] >= 3),
    "hrbp": ("karyawan departemen Human Resources, level 2 ke atas",
             lambda e: e["Department"] == "Human Resources" and e["JobLevel"] >= 2),
    "manager": ("karyawan level 3 ke atas (memimpin tim)", lambda e: e["JobLevel"] >= 3),
    "executive": ("karyawan level 5", lambda e: e["JobLevel"] == 5),
}

# akun demo: dipilih otomatis dari data HR sesuai aturan, bukan ID yang ditulis manual
DEMO_ACCOUNTS = [
    ("dewi.hr", "Dewi", "admin_hr", dict(Department="Human Resources", JobRole="Manager"), None),
    ("bayu.hrbp", "Bayu", "hrbp", dict(Department="Human Resources", JobRole="Human Resources"), ["Sales"]),
    ("andi.mgr", "Andi", "manager", dict(Department="Sales", JobRole="Manager"), None),
    ("sinta.mgr", "Sinta", "manager", dict(Department="Research & Development", JobRole="Manager"), None),
    ("rina.dir", "Rina", "executive", dict(JobRole="Research Director", JobLevel=5), None),
]

_EMP = pd.DataFrame()   # data karyawan, diisi oleh init()
_DEPTS: list = []


def _now():
    return datetime.now()


def _fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S") if s else None


# ------------------------------------------------------------------ data karyawan
def employee(emp_id):
    if emp_id not in _EMP.index:
        return None
    return _EMP.loc[emp_id].to_dict() | {"emp_id": emp_id}


def is_active_employee(emp_id) -> bool:
    e = employee(emp_id)
    return e is not None and e["AttritionFlag"] == 0


def eligible_employees(role=None) -> pd.DataFrame:
    """Karyawan aktif yang memenuhi syarat peran dan belum punya akun."""
    with closing(okr_db.connect()) as conn:
        taken = {r[0] for r in conn.execute("SELECT emp_id FROM users")}
    e = _EMP[(_EMP["AttritionFlag"] == 0) & (~_EMP.index.isin(taken))].reset_index()
    if role in ROLE_RULES:
        e = e[e.apply(ROLE_RULES[role][1], axis=1)]
    return e.sort_values(["Department", "JobLevel", "emp_id"], ascending=[True, False, True])


# ------------------------------------------------------------------ inisialisasi
def init(hr: pd.DataFrame):
    """Siapkan tabel pengguna dan buat akun demo bila belum ada."""
    global _EMP, _DEPTS
    _EMP = hr.set_index("emp_id")[["Department", "JobRole", "JobLevel", "AttritionFlag"]]
    _DEPTS = sorted(hr["Department"].unique())
    with closing(okr_db.connect()) as conn, conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            return
        used = set()
        for username, name, role, where, scopes in DEMO_ACCOUNTS:
            cand = _EMP[(_EMP["AttritionFlag"] == 0) & (~_EMP.index.isin(used))]
            for col, val in where.items():
                cand = cand[cand[col] == val]
            cand = cand[cand.apply(ROLE_RULES[role][1], axis=1)].sort_values("JobLevel", ascending=False)
            if cand.empty:
                continue
            emp_id = cand.index[0]
            used.add(emp_id)
            conn.execute("INSERT INTO users (username, display_name, password_hash, role, emp_id, is_demo,"
                         " password_changed_at, created_at, created_by) VALUES (?, ?, ?, ?, ?, 1, ?, ?, 'seed')",
                         (username, name, generate_password_hash(DEMO_PASSWORD), role, emp_id,
                          _fmt(_now()), _fmt(_now())))
            for d in scopes or []:
                conn.execute("INSERT INTO user_scopes (username, department) VALUES (?, ?)", (username, d))


# ------------------------------------------------------------------ membaca pengguna
def _row(username):
    with closing(okr_db.connect()) as conn:
        conn.row_factory = lambda c, r: {d[0]: v for d, v in zip(c.description, r)}
        u = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if u:
            u["assigned"] = [r["department"] for r in
                             conn.execute("SELECT department FROM user_scopes WHERE username = ? ORDER BY 1",
                                          (username,))]
    return u


def _scope(u, emp):
    """Cakupan departemen: dihitung dari peran + data HR, bukan disimpan di akun."""
    if u["role"] in ("admin_hr", "executive"):
        return access.ALL
    if u["role"] == "hrbp":
        return u["assigned"]
    return [emp["Department"]] if emp else []


def build_user(u):
    emp = employee(u["emp_id"])
    return {"username": u["username"], "nama": u["display_name"], "role": u["role"], "emp_id": u["emp_id"],
            "depts": _scope(u, emp), "jabatan": None if emp is None else emp["JobRole"],
            "departemen_kerja": None if emp is None else emp["Department"],
            "is_demo": bool(u["is_demo"]), "must_change_password": bool(u["must_change_password"])}


def list_users() -> pd.DataFrame:
    with closing(okr_db.connect()) as conn:
        users = pd.read_sql_query("SELECT * FROM users ORDER BY id", conn)
        scopes = pd.read_sql_query("SELECT * FROM user_scopes", conn)
    if users.empty:
        return users
    users["assigned"] = users["username"].map(scopes.groupby("username")["department"].apply(list)).apply(
        lambda v: v if isinstance(v, list) else [])
    emp = users["emp_id"].map(employee)
    users["Department"] = emp.map(lambda e: e and e["Department"])
    users["JobRole"] = emp.map(lambda e: e and e["JobRole"])
    users["JobLevel"] = emp.map(lambda e: e and e["JobLevel"])
    users["karyawan_aktif"] = users["emp_id"].map(is_active_employee)
    users["depts"] = [_scope(r, e) for r, e in zip(users.to_dict("records"), emp)]
    now = _now()
    users["terkunci"] = users["locked_until"].map(lambda s: bool(s) and _parse(s) > now)
    return users


# ------------------------------------------------------------------ sesi
def current_user(touch: bool = True):
    """Pengguna dari sesi server. Data akun dibaca ulang dari database setiap kali, sehingga
    penonaktifan akun atau perubahan data HR langsung berlaku."""
    if not has_request_context() or "user" not in session:
        return None
    now = time.time()
    if (now - session.get("last_seen", 0) > IDLE_MINUTES * 60
            or now - session.get("login_at", 0) > MAX_SESSION_HOURS * 3600):
        session.clear()
        return None
    u = _row(session["user"])
    if u is None or not u["is_active"] or not is_active_employee(u["emp_id"]):
        session.clear()
        return None
    if touch:
        session["last_seen"] = now
    return build_user(u)


def logout():
    user = current_user(touch=False)
    if user:
        okr_db.log_access(user["username"], user["role"], "logout", "")
    session.clear()


def authenticate(username, password):
    """Kembalikan (user, None) bila berhasil, atau (None, pesan) bila gagal."""
    generic = "Username atau password salah."
    username = (username or "").strip().lower()
    u = _row(username) if username else None
    if u is None:
        check_password_hash(_DUMMY_HASH, password or "")  # samakan waktu proses agar username tidak bisa ditebak
        okr_db.log_access(username or "-", "-", "login", "username tidak dikenal", granted=False)
        return None, generic

    now = _now()
    locked = _parse(u["locked_until"])
    if locked and locked > now:
        mins = int((locked - now).total_seconds() // 60) + 1
        okr_db.log_access(username, u["role"], "login", "akun terkunci", granted=False)
        return None, f"Akun terkunci sementara karena terlalu banyak percobaan gagal. Coba lagi dalam {mins} menit."

    if not check_password_hash(u["password_hash"], password or ""):
        fails = u["failed_attempts"] + 1
        lock = _fmt(now + timedelta(minutes=LOCK_MINUTES)) if fails >= MAX_FAILED else None
        with closing(okr_db.connect()) as conn, conn:
            conn.execute("UPDATE users SET failed_attempts = ?, locked_until = ? WHERE username = ?",
                         (0 if lock else fails, lock, username))
        okr_db.log_access(username, u["role"], "login", f"password salah (ke-{fails})", granted=False)
        if lock:
            return None, f"Akun terkunci {LOCK_MINUTES} menit karena {MAX_FAILED} kali gagal."
        return None, generic

    if not u["is_active"]:
        okr_db.log_access(username, u["role"], "login", "akun nonaktif", granted=False)
        return None, "Akun ini sudah dinonaktifkan. Hubungi Admin HR."
    if not is_active_employee(u["emp_id"]):
        okr_db.log_access(username, u["role"], "login", "karyawan sudah tidak aktif di data HR", granted=False)
        return None, "Akun ini tidak lagi terhubung ke karyawan aktif. Hubungi Admin HR."

    with closing(okr_db.connect()) as conn, conn:
        conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ?"
                     " WHERE username = ?", (_fmt(now), username))
    session.clear()
    session.permanent = True
    session["user"], session["login_at"], session["last_seen"] = username, time.time(), time.time()
    okr_db.log_access(username, u["role"], "login", "berhasil")
    return build_user(u), None


# ------------------------------------------------------------------ password
def check_policy(password, username) -> str | None:
    if not password or len(password) < MIN_PASSWORD:
        return f"Password minimal {MIN_PASSWORD} karakter."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password harus berisi huruf dan angka."
    if username.split(".")[0] in password.lower():
        return "Password tidak boleh memuat username."
    return None


def change_password(username, old, new, confirm):
    u = _row(username)
    if u is None:
        raise ValueError("Sesi tidak valid.")
    if u["is_demo"]:
        raise ValueError("Password akun demo tidak bisa diganti agar tetap bisa dipakai pengunjung lain.")
    if not check_password_hash(u["password_hash"], old or ""):
        raise ValueError("Password lama salah.")
    if new != confirm:
        raise ValueError("Konfirmasi password tidak sama.")
    if check_password_hash(u["password_hash"], new or ""):
        raise ValueError("Password baru harus berbeda dari password lama.")
    msg = check_policy(new, username)
    if msg:
        raise ValueError(msg)
    with closing(okr_db.connect()) as conn, conn:
        conn.execute("UPDATE users SET password_hash = ?, must_change_password = 0, password_changed_at = ?"
                     " WHERE username = ?", (generate_password_hash(new), _fmt(_now()), username))
        okr_db._log(conn.cursor(), username, "UPDATE", "user", u["id"], "password", None, "(diganti)")


def _temp_password():
    alphabet = string.ascii_letters + string.digits
    while True:
        p = "".join(secrets.choice(alphabet) for _ in range(12))
        if re.search(r"[A-Za-z]", p) and re.search(r"\d", p):
            return p


# ------------------------------------------------------------------ administrasi (khusus Admin HR)
def create_user(admin, username, display_name, emp_id, role, assigned=None) -> str:
    """Buat akun baru dengan password sementara (dikembalikan sekali, tidak disimpan)."""
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9._]{2,29}", username):
        raise ValueError("Username 3-30 karakter: huruf kecil, angka, titik, atau garis bawah, diawali huruf.")
    if not (display_name or "").strip():
        raise ValueError("Nama tampilan wajib diisi.")
    if role not in ROLE_RULES:
        raise ValueError("Pilih peran.")
    emp = employee(emp_id)
    if emp is None or emp["AttritionFlag"] != 0:
        raise ValueError("Karyawan tidak ditemukan atau sudah tidak aktif di data HR.")
    rule_text, rule = ROLE_RULES[role]
    if not rule(emp):
        raise ValueError(f"Peran {access.ROLES[role]['nama']} hanya untuk {rule_text}. "
                         f"Karyawan ini: {emp['JobRole']}, {emp['Department']}, level {emp['JobLevel']}.")
    assigned = [d for d in (assigned or []) if d in _DEPTS]
    if role == "hrbp" and not assigned:
        raise ValueError("HR Business Partner harus ditugaskan ke minimal satu departemen.")
    temp = _temp_password()
    with closing(okr_db.connect()) as conn, conn:
        if conn.execute("SELECT 1 FROM users WHERE username = ? OR emp_id = ?", (username, emp_id)).fetchone():
            raise ValueError("Username sudah dipakai atau karyawan ini sudah punya akun.")
        cur = conn.cursor()
        cur.execute("INSERT INTO users (username, display_name, password_hash, role, emp_id, must_change_password,"
                    " created_at, created_by) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                    (username, display_name.strip(), generate_password_hash(temp), role, emp_id,
                     _fmt(_now()), admin["username"]))
        uid = cur.lastrowid
        if role == "hrbp":
            cur.executemany("INSERT INTO user_scopes (username, department) VALUES (?, ?)",
                            [(username, d) for d in assigned])
        okr_db._log(cur, admin["username"], "CREATE", "user", uid, "role",
                    None, f"{username}: {role} ({emp_id})")
    return temp


def _admin_target(username):
    u = _row(username)
    if u is None:
        raise ValueError("Pengguna tidak ditemukan.")
    if u["is_demo"]:
        raise ValueError("Akun demo tidak bisa diubah agar tetap bisa dipakai pengunjung lain.")
    return u


def reset_password(admin, username) -> str:
    u = _admin_target(username)
    temp = _temp_password()
    with closing(okr_db.connect()) as conn, conn:
        conn.execute("UPDATE users SET password_hash = ?, must_change_password = 1, failed_attempts = 0,"
                     " locked_until = NULL WHERE username = ?", (generate_password_hash(temp), username))
        okr_db._log(conn.cursor(), admin["username"], "UPDATE", "user", u["id"], "password", None, "(direset)")
    return temp


def set_active(admin, username, active: bool):
    u = _admin_target(username)
    if username == admin["username"]:
        raise ValueError("Anda tidak bisa menonaktifkan akun sendiri.")
    with closing(okr_db.connect()) as conn, conn:
        conn.execute("UPDATE users SET is_active = ? WHERE username = ?", (int(active), username))
        okr_db._log(conn.cursor(), admin["username"], "UPDATE", "user", u["id"], "is_active",
                    u["is_active"], int(active))
