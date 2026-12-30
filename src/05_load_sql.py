"""
Muat data karyawan dan skor risiko ke database SQLite (data/okr.db), di samping tabel OKR,
supaya analisis HR bisa dikerjakan dengan SQL (lihat sql/kpi_queries.sql).

Tabel yang dibuat ulang setiap kali dijalankan:
  employees     data karyawan bersih (data/processed/hr_clean.csv), kunci: emp_id
  risk_scores   skor risiko attrition per karyawan (data/processed/risk_scores.csv)
  v_kr_progress view: progres & status tiap key result (rumus sama dengan aplikasi)

Jalankan:  python src/05_load_sql.py
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import okr_db  # noqa: E402

VIEW = """
DROP VIEW IF EXISTS v_kr_progress;
CREATE VIEW v_kr_progress AS
SELECT kr.id AS kr_id, o.quarter, o.department, o.team, o.title AS objective, kr.title AS key_result,
       kr.baseline, kr.target, kr.actual,
       ROUND(MIN(MAX((kr.actual - kr.baseline) * 1.0 / (kr.target - kr.baseline), 0), 1.2) * 100, 1) AS progress_pct,
       CASE
           WHEN kr.actual IS NULL THEN 'Belum diisi'
           WHEN (kr.actual - kr.baseline) * 1.0 / (kr.target - kr.baseline) >= 0.70 THEN 'On Track'
           WHEN (kr.actual - kr.baseline) * 1.0 / (kr.target - kr.baseline) >= 0.40 THEN 'At Risk'
           ELSE 'Off Track'
       END AS status
FROM key_results kr
JOIN objectives o ON o.id = kr.objective_id;
"""


def main():
    okr_db.init_db()
    hr = pd.read_csv(ROOT / "data" / "processed" / "hr_clean.csv")
    risk = pd.read_csv(ROOT / "data" / "processed" / "risk_scores.csv")[["emp_id", "risk_score", "risk_level"]]
    with sqlite3.connect(okr_db.DB_PATH) as conn:
        hr.to_sql("employees", conn, if_exists="replace", index=False)
        risk.to_sql("risk_scores", conn, if_exists="replace", index=False)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_emp ON employees(emp_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_risk ON risk_scores(emp_id)")
        conn.executescript(VIEW)
    print(f"employees: {len(hr)} baris · risk_scores: {len(risk)} baris · view v_kr_progress dibuat")
    print(f"database: {okr_db.DB_PATH}")


if __name__ == "__main__":
    main()
