"""
Tahap 1 - Data quality check & anonimisasi data HR (IBM HR Analytics Attrition).

Input : data/raw/WA_Fn-UseC_-HR-Employee-Attrition.csv
Output: data/processed/hr_clean.csv
        reports/data_quality_report.md

Jalankan dari folder root proyek:
    python src/01_data_quality.py
"""
import hashlib
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/WA_Fn-UseC_-HR-Employee-Attrition.csv"
OUT = ROOT / "data/processed/hr_clean.csv"
REPORT = ROOT / "reports/data_quality_report.md"

# Rentang nilai yang valid menurut data dictionary (docs/data_dictionary.md)
VALID_RANGES = {
    "Age": (18, 65),
    "Education": (1, 5),
    "EnvironmentSatisfaction": (1, 4),
    "JobInvolvement": (1, 4),
    "JobLevel": (1, 5),
    "JobSatisfaction": (1, 4),
    "PerformanceRating": (1, 4),
    "RelationshipSatisfaction": (1, 4),
    "WorkLifeBalance": (1, 4),
    "StockOptionLevel": (0, 3),
}
VALID_CATEGORIES = {
    "Attrition": {"Yes", "No"},
    "OverTime": {"Yes", "No"},
    "Gender": {"Male", "Female"},
    "BusinessTravel": {"Non-Travel", "Travel_Rarely", "Travel_Frequently"},
    "MaritalStatus": {"Single", "Married", "Divorced"},
}
# Kolom yang terlalu spesifik/sensitif untuk dashboard umum (bisa dipakai model, tidak ditampilkan per individu)
SENSITIVE_COLS = ["MonthlyIncome", "MaritalStatus", "Gender", "Age"]


def anonymize_id(x: int, salt: str = "porto-hr-okr") -> str:
    """Ganti EmployeeNumber dengan ID pseudonim (SHA-256, 10 karakter)."""
    return "EMP-" + hashlib.sha256(f"{salt}{x}".encode()).hexdigest()[:10].upper()


def main():
    df = pd.read_csv(RAW)
    lines = [f"# Data Quality Report\n", f"Tanggal: {date.today()}  \nSumber: `{RAW.name}`\n"]
    lines.append(f"## 1. Ringkasan\n- Jumlah baris: **{len(df)}**\n- Jumlah kolom: **{df.shape[1]}**\n")

    # 2. Missing values
    miss = df.isna().sum()
    miss = miss[miss > 0]
    lines.append("## 2. Missing values")
    lines.append("- Tidak ada nilai kosong.\n" if miss.empty else
                 "\n".join(f"- {c}: {n} ({n/len(df):.1%})" for c, n in miss.items()) + "\n")

    # 3. Duplikat
    dup_rows = df.duplicated().sum()
    dup_ids = df["EmployeeNumber"].duplicated().sum()
    lines.append(f"## 3. Duplikat\n- Baris duplikat: **{dup_rows}**\n- EmployeeNumber duplikat: **{dup_ids}**\n")

    # 4. Kolom konstan (tidak informatif)
    const_cols = [c for c in df.columns if df[c].nunique() <= 1]
    lines.append("## 4. Kolom konstan (dihapus)")
    lines.append("\n".join(f"- {c} = `{df[c].iloc[0]}`" for c in const_cols) + "\n" if const_cols else "- Tidak ada.\n")

    # 5. Validasi rentang & kategori
    lines.append("## 5. Validasi rentang dan kategori")
    issues = 0
    for c, (lo, hi) in VALID_RANGES.items():
        bad = (~df[c].between(lo, hi)).sum()
        issues += bad
        lines.append(f"- {c} ∈ [{lo}, {hi}]: {'OK' if bad == 0 else f'**{bad} tidak valid**'}")
    for c, allowed in VALID_CATEGORIES.items():
        bad = (~df[c].isin(allowed)).sum()
        issues += bad
        lines.append(f"- {c} ∈ {sorted(allowed)}: {'OK' if bad == 0 else f'**{bad} tidak valid**'}")
    lines.append("")

    # 6. Konsistensi logis antar kolom
    checks = {
        "YearsAtCompany <= TotalWorkingYears": (df["YearsAtCompany"] > df["TotalWorkingYears"]).sum(),
        "YearsInCurrentRole <= YearsAtCompany": (df["YearsInCurrentRole"] > df["YearsAtCompany"]).sum(),
        "YearsWithCurrManager <= YearsAtCompany": (df["YearsWithCurrManager"] > df["YearsAtCompany"]).sum(),
        "TotalWorkingYears < Age - 14": (df["TotalWorkingYears"] >= df["Age"] - 14).sum(),
    }
    lines.append("## 6. Konsistensi logis")
    lines += [f"- {k}: {'OK' if v == 0 else f'**{v} pelanggaran**'}" for k, v in checks.items()]
    lines.append("")

    # 7. Outlier (IQR) - hanya dilaporkan, tidak dihapus
    lines.append("## 7. Outlier (metode IQR, hanya dilaporkan)")
    for c in ["MonthlyIncome", "TotalWorkingYears", "YearsAtCompany", "YearsSinceLastPromotion"]:
        q1, q3 = df[c].quantile([0.25, 0.75])
        iqr = q3 - q1
        n = ((df[c] < q1 - 1.5 * iqr) | (df[c] > q3 + 1.5 * iqr)).sum()
        lines.append(f"- {c}: {n} outlier ({n/len(df):.1%})")
    lines.append("\nOutlier dipertahankan karena nilainya masuk akal secara bisnis "
                 "(misalnya gaji tinggi untuk JobLevel 4–5).\n")

    # 8. Pembersihan & anonimisasi
    clean = df.drop_duplicates().drop(columns=const_cols)
    clean.insert(0, "emp_id", clean["EmployeeNumber"].apply(anonymize_id))
    clean = clean.drop(columns=["EmployeeNumber"])
    clean["AttritionFlag"] = (clean["Attrition"] == "Yes").astype(int)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    clean.to_csv(OUT, index=False)

    lines.append("## 8. Tindakan pembersihan & governance")
    lines.append(f"- Hapus {dup_rows} baris duplikat dan {len(const_cols)} kolom konstan.")
    lines.append("- `EmployeeNumber` diganti `emp_id` pseudonim (SHA-256 + salt); ID asli tidak disimpan.")
    lines.append("- Tambah kolom `AttritionFlag` (1 = keluar, 0 = bertahan).")
    lines.append(f"- Kolom sensitif ({', '.join(SENSITIVE_COLS)}) hanya ditampilkan agregat "
                 "(minimal 5 orang per kelompok), tidak per individu.")
    lines.append(f"- Total masalah validasi: **{issues}**.")
    lines.append(f"\nOutput: `{OUT.relative_to(ROOT)}` ({len(clean)} baris, {clean.shape[1]} kolom)")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Selesai. Data bersih: {OUT}\nLaporan: {REPORT}")


if __name__ == "__main__":
    main()
