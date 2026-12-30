"""
Tahap 4 - Ekspor data ke model star schema untuk Power BI.

Output (folder powerbi/data/):
  fact_employee.csv   satu baris per karyawan (tanpa gaji/usia mentah; hanya kelompok)
  fact_okr.csv        satu baris per key result (dibaca dari database OKR)
  dim_department.csv  daftar departemen
  dim_jobrole.csv     daftar jabatan
  dim_tenure.csv      kelompok masa kerja + urutan tampilan
  dim_quarter.csv     daftar kuartal + tahun + urutan
  user_access.csv     pemetaan email -> departemen untuk Row-Level Security (dari src/access.py)

Jalankan setelah notebook 02 (butuh risk_scores.csv):
    python src/04_export_powerbi.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import access, auth, okr_db  # noqa: E402

DATA = ROOT / "data" / "processed"
OUT = ROOT / "powerbi" / "data"

TENURE_BINS = [-1, 1, 3, 5, 10, 40]
TENURE_LABELS = ["0-1 th", "2-3 th", "4-5 th", "6-10 th", ">10 th"]
AGE_BINS = [17, 25, 30, 40, 50, 60]
AGE_LABELS = ["18-25", "26-30", "31-40", "41-50", "51-60"]
SCORE = {1: "1 Rendah", 2: "2 Sedang", 3: "3 Tinggi", 4: "4 Sangat tinggi"}
WLB = {1: "1 Buruk", 2: "2 Cukup", 3: "3 Baik", 4: "4 Sangat baik"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    hr = pd.read_csv(DATA / "hr_clean.csv")
    risk = pd.read_csv(DATA / "risk_scores.csv")[["emp_id", "risk_score", "risk_level"]]

    dim_dept = pd.DataFrame({"Department": sorted(hr["Department"].unique())})
    dim_dept.insert(0, "dept_key", range(1, len(dim_dept) + 1))
    dim_role = hr[["JobRole"]].drop_duplicates().sort_values("JobRole").reset_index(drop=True)
    dim_role.insert(0, "role_key", range(1, len(dim_role) + 1))
    dim_tenure = pd.DataFrame({"tenure_key": range(1, 6), "MasaKerja": TENURE_LABELS})

    f = hr.merge(risk, on="emp_id", how="left")
    f = f.merge(dim_dept, on="Department").merge(dim_role, on="JobRole")
    f["tenure_key"] = pd.cut(f["YearsAtCompany"], TENURE_BINS, labels=range(1, 6)).astype(int)
    fact = pd.DataFrame({
        "emp_id": f["emp_id"],
        "dept_key": f["dept_key"],
        "role_key": f["role_key"],
        "tenure_key": f["tenure_key"],
        "JobLevel": f["JobLevel"],
        "KelompokUsia": pd.cut(f["Age"], AGE_BINS, labels=AGE_LABELS).astype(str),
        "KuartilGaji": pd.qcut(f["MonthlyIncome"], 4, labels=["Q1 terendah", "Q2", "Q3", "Q4 tertinggi"]).astype(str),
        "Lembur": f["OverTime"].map({"Yes": "Ya", "No": "Tidak"}),
        "PerjalananDinas": f["BusinessTravel"].map({"Non-Travel": "Tidak pernah", "Travel_Rarely": "Kadang",
                                                    "Travel_Frequently": "Sering"}),
        "KepuasanKerja": f["JobSatisfaction"].map(SCORE),
        "KepuasanLingkungan": f["EnvironmentSatisfaction"].map(SCORE),
        "KeterlibatanKerja": f["JobInvolvement"].map(SCORE),
        "WorkLifeBalance": f["WorkLifeBalance"].map(WLB),
        "RatingKinerja": f["PerformanceRating"].map({3: "Excellent", 4: "Outstanding"}),
        "YearsAtCompany": f["YearsAtCompany"],
        "YearsSinceLastPromotion": f["YearsSinceLastPromotion"],
        "Keluar": f["AttritionFlag"],
        "SkorRisiko": f["risk_score"],
        "TingkatRisiko": f["risk_level"],
    })

    okr_db.init_db()
    k = okr_db.key_results()
    quarters = sorted(k["quarter"].unique())
    dim_q = pd.DataFrame({"quarter": quarters})
    dim_q["Tahun"] = dim_q["quarter"].str[:4].astype(int)
    dim_q["Q"] = dim_q["quarter"].str[-2:]
    dim_q["urutan"] = range(1, len(dim_q) + 1)
    fact_okr = k.merge(dim_dept, left_on="department", right_on="Department")[
        ["kr_id", "quarter", "dept_key", "team", "objective", "key_result", "unit", "direction",
         "baseline", "target", "actual", "progress_pct", "status", "owner_emp_id"]]

    # satu baris per (pengguna aktif, departemen yang boleh dilihat); diambil dari tabel pengguna aplikasi,
    # jadi cakupan Power BI selalu sama dengan aplikasi. Peran "semua departemen" diuraikan ke tiap departemen.
    auth.init(hr)
    users = auth.list_users()
    users = users[(users["is_active"] == 1) & users["karyawan_aktif"]]
    ua = [{"email": f"{u.username}@contoh.co.id", "nama": u.display_name, "emp_id": u.emp_id,
           "peran": access.ROLES[u.role]["nama"], "Department": d,
           "akses_individu": "Ya" if access.ROLES[u.role]["risk_individual"] else "Tidak"}
          for u in users.itertuples()
          for d in access.allowed_depts({"depts": u.depts}, dim_dept["Department"])]
    user_access = pd.DataFrame(ua)

    for name, df in {"fact_employee": fact, "fact_okr": fact_okr, "dim_department": dim_dept,
                     "dim_jobrole": dim_role, "dim_tenure": dim_tenure, "dim_quarter": dim_q,
                     "user_access": user_access}.items():
        df.to_csv(OUT / f"{name}.csv", index=False)
        print(f"{name:15s} {len(df):5d} baris -> {OUT / (name + '.csv')}")

    print(f"\nCek angka: headcount {len(fact)}, attrition {fact['Keluar'].mean():.1%}, "
          f"risiko Tinggi {(fact['TingkatRisiko'] == 'Tinggi').sum()}")


if __name__ == "__main__":
    main()
