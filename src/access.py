"""
Kontrol akses berbasis peran (role-based access control) untuk dashboard.

Prinsip:
  1. Least privilege   - setiap peran hanya melihat data yang dibutuhkan pekerjaannya.
  2. Cakupan data      - manajer & HRBP hanya melihat departemennya sendiri (row-level security).
  3. Data individu     - skor risiko per karyawan hanya untuk HR; manajer & direksi melihat agregat.
  4. Ditegakkan server - siapa pengguna dibaca dari sesi server (flask.session), bukan dari nilai
                         dropdown di browser, sehingga tidak bisa dimanipulasi dari sisi klien.
  5. Tercatat          - akses ke data individu dan setiap perubahan OKR masuk log.

Identitas, password, dan cakupan departemen tiap akun diatur di src/auth.py.
"""
ALL = "*"

# kemampuan per peran -------------------------------------------------------
ROLES = {
    "admin_hr": {
        "nama": "Admin HR",
        "risk_individual": True,   # boleh melihat daftar skor risiko per karyawan
        "edit_okr": True,          # boleh membuat/mengubah OKR (dalam cakupan departemennya)
        "audit": True,             # boleh melihat riwayat perubahan & log akses
        "simulation": True,        # boleh menjalankan simulasi retensi (keputusan anggaran)
    },
    "hrbp": {
        "nama": "HR Business Partner",
        "risk_individual": True,
        "edit_okr": False,
        "audit": False,
        "simulation": False,
    },
    "manager": {
        "nama": "Manajer Departemen",
        "risk_individual": False,
        "edit_okr": True,
        "audit": False,
        "simulation": False,
    },
    "executive": {
        "nama": "Direksi",
        "risk_individual": False,
        "edit_okr": False,
        "audit": False,
        "simulation": True,
    },
}

CAPABILITY_LABELS = {
    "risk_individual": "Lihat skor risiko per karyawan",
    "edit_okr": "Buat & ubah OKR",
    "audit": "Lihat audit log, log akses & kelola pengguna",
    "simulation": "Simulasi retensi (anggaran)",
}


def current_user():
    from src import auth  # impor di sini untuk menghindari impor melingkar
    return auth.current_user()


# aturan --------------------------------------------------------------------
def role_name(user) -> str:
    return ROLES[user["role"]]["nama"]


def display_name(user) -> str:
    scope = "semua departemen" if user["depts"] == ALL else ", ".join(user["depts"])
    return f"{user['nama']} · {role_name(user)} ({scope})"


def can(user, capability: str) -> bool:
    return bool(user) and ROLES[user["role"]].get(capability, False)


def allowed_depts(user, all_depts) -> list:
    if not user:
        return []
    return list(all_depts) if user["depts"] == ALL else [d for d in all_depts if d in user["depts"]]


def can_access_dept(user, dept) -> bool:
    return bool(user) and (user["depts"] == ALL or dept in user["depts"])


def scope_df(df, user, dept_col="Department"):
    """Row-level security: buang baris di luar cakupan departemen pengguna."""
    if not user:
        return df.iloc[0:0]
    return df if user["depts"] == ALL else df[df[dept_col].isin(user["depts"])]


SCOPE_RULE = {
    "admin_hr": "Semua departemen",
    "hrbp": "Departemen yang ditugaskan",
    "manager": "Departemen tempat ia bekerja (dari data HR)",
    "executive": "Semua departemen",
}


def access_matrix(demo_accounts=None):
    """Tabel peran x kemampuan. demo_accounts: {role: 'username (nama)', ...} untuk kolom akun demo."""
    rows = []
    for key, r in ROLES.items():
        row = {"Peran": r["nama"], "Cakupan data": SCOPE_RULE[key], "Lihat KPI & OKR agregat": "✓"}
        row.update({lbl: "✓" if r[cap] else "–" for cap, lbl in CAPABILITY_LABELS.items()})
        if demo_accounts is not None:
            row["Akun demo"] = demo_accounts.get(key, "-")
        rows.append(row)
    return rows
