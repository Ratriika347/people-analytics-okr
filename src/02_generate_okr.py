"""
Tahap 2 - Membuat data OKR sintetis per tim dan per kuartal.

Data OKR asli perusahaan tidak tersedia publik, jadi dibuat data sintetis yang
realistis (seed tetap agar hasilnya bisa diulang). Pemilik OKR diambil dari
emp_id di hr_clean.csv (karyawan JobLevel >= 3 di tim tersebut).

Output: data/processed/okr.csv  (satu baris = satu Key Result per kuartal)

Jalankan setelah 01_data_quality.py:
    python src/02_generate_okr.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
HR = ROOT / "data/processed/hr_clean.csv"
OUT = ROOT / "data/processed/okr.csv"
SEED = 42
QUARTERS = ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]

# Objective dan Key Result per departemen: (KR, satuan, baseline, target, arah)
# arah = "up" (makin besar makin baik) atau "down" (makin kecil makin baik)
OKR_TEMPLATES = {
    "Sales": [
        ("Meningkatkan penjualan wilayah", [
            ("Pertumbuhan penjualan", "%", 0, 12, "up"),
            ("Jumlah outlet aktif baru", "outlet", 0, 40, "up"),
        ]),
        ("Meningkatkan kepuasan pelanggan", [
            ("Skor kepuasan pelanggan", "skor 1-5", 3.8, 4.4, "up"),
            ("Waktu respons keluhan", "jam", 48, 24, "down"),
        ]),
    ],
    "Research & Development": [
        ("Mempercepat pengembangan produk", [
            ("Prototipe selesai", "prototipe", 0, 6, "up"),
            ("Waktu siklus pengembangan", "hari", 120, 90, "down"),
        ]),
        ("Meningkatkan kualitas produk", [
            ("Tingkat cacat produk", "%", 3.5, 2.0, "down"),
            ("Uji kualitas lulus pertama kali", "%", 85, 95, "up"),
        ]),
    ],
    "Human Resources": [
        ("Meningkatkan retensi karyawan", [
            ("Turnover tahunan", "%", 16, 12, "down"),
            ("Skor engagement karyawan", "skor 1-5", 3.5, 4.0, "up"),
        ]),
        ("Memperkuat pengembangan kompetensi", [
            ("Jam pelatihan per karyawan", "jam", 8, 16, "up"),
            ("Posisi kunci dengan suksesor", "%", 40, 70, "up"),
        ]),
    ],
}


def status_from_progress(p: float) -> str:
    if p >= 0.7:
        return "On Track"
    if p >= 0.4:
        return "At Risk"
    return "Off Track"


def main():
    rng = np.random.default_rng(SEED)
    hr = pd.read_csv(HR)
    rows, kr_no = [], 0

    for dept, objectives in OKR_TEMPLATES.items():
        teams = sorted(hr.loc[hr["Department"] == dept, "JobRole"].unique())
        for team in teams:
            leads = hr[(hr["Department"] == dept) & (hr["JobRole"] == team) & (hr["JobLevel"] >= 3)]["emp_id"]
            owner_pool = leads if len(leads) else hr[hr["JobRole"] == team]["emp_id"]
            team_skill = rng.normal(0.62, 0.15)  # kemampuan tim mencapai target (bervariasi antar tim)

            for q_idx, quarter in enumerate(QUARTERS):
                for obj_no, (objective, krs) in enumerate(objectives, start=1):
                    owner = rng.choice(owner_pool.to_numpy())
                    for kr_name, unit, base, target, direction in krs:
                        kr_no += 1
                        trend = 0.015 * q_idx  # tim sedikit membaik dari kuartal ke kuartal
                        progress = float(np.clip(rng.normal(team_skill + trend, 0.2), 0, 1.2))
                        actual = base + progress * (target - base)
                        rows.append({
                            "kr_id": f"KR-{kr_no:05d}",
                            "quarter": quarter,
                            "department": dept,
                            "team": team,
                            "objective_id": f"{dept[:3].upper()}-O{obj_no}",
                            "objective": objective,
                            "key_result": kr_name,
                            "unit": unit,
                            "direction": direction,
                            "baseline": base,
                            "target": target,
                            "actual": round(actual, 2),
                            "progress_pct": round(progress * 100, 1),
                            "status": status_from_progress(progress),
                            "owner_emp_id": owner,
                        })

    okr = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    okr.to_csv(OUT, index=False)
    print(f"Selesai. {len(okr)} key result -> {OUT}")
    print(okr["status"].value_counts(normalize=True).round(3).to_string())


if __name__ == "__main__":
    main()
