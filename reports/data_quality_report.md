# Data Quality Report

Tanggal: 2026-12-30  
Sumber: `WA_Fn-UseC_-HR-Employee-Attrition.csv`

## 1. Ringkasan
- Jumlah baris: **1470**
- Jumlah kolom: **35**

## 2. Missing values
- Tidak ada nilai kosong.

## 3. Duplikat
- Baris duplikat: **0**
- EmployeeNumber duplikat: **0**

## 4. Kolom konstan (dihapus)
- EmployeeCount = `1`
- Over18 = `Y`
- StandardHours = `80`

## 5. Validasi rentang dan kategori
- Age ∈ [18, 65]: OK
- Education ∈ [1, 5]: OK
- EnvironmentSatisfaction ∈ [1, 4]: OK
- JobInvolvement ∈ [1, 4]: OK
- JobLevel ∈ [1, 5]: OK
- JobSatisfaction ∈ [1, 4]: OK
- PerformanceRating ∈ [1, 4]: OK
- RelationshipSatisfaction ∈ [1, 4]: OK
- WorkLifeBalance ∈ [1, 4]: OK
- StockOptionLevel ∈ [0, 3]: OK
- Attrition ∈ ['No', 'Yes']: OK
- OverTime ∈ ['No', 'Yes']: OK
- Gender ∈ ['Female', 'Male']: OK
- BusinessTravel ∈ ['Non-Travel', 'Travel_Frequently', 'Travel_Rarely']: OK
- MaritalStatus ∈ ['Divorced', 'Married', 'Single']: OK

## 6. Konsistensi logis
- YearsAtCompany <= TotalWorkingYears: OK
- YearsInCurrentRole <= YearsAtCompany: OK
- YearsWithCurrManager <= YearsAtCompany: OK
- TotalWorkingYears < Age - 14: OK

## 7. Outlier (metode IQR, hanya dilaporkan)
- MonthlyIncome: 114 outlier (7.8%)
- TotalWorkingYears: 63 outlier (4.3%)
- YearsAtCompany: 104 outlier (7.1%)
- YearsSinceLastPromotion: 107 outlier (7.3%)

Outlier dipertahankan karena nilainya masuk akal secara bisnis (misalnya gaji tinggi untuk JobLevel 4–5).

## 8. Tindakan pembersihan & governance
- Hapus 0 baris duplikat dan 3 kolom konstan.
- `EmployeeNumber` diganti `emp_id` pseudonim (SHA-256 + salt); ID asli tidak disimpan.
- Tambah kolom `AttritionFlag` (1 = keluar, 0 = bertahan).
- Kolom sensitif (MonthlyIncome, MaritalStatus, Gender, Age) hanya ditampilkan agregat (minimal 5 orang per kelompok), tidak per individu.
- Total masalah validasi: **0**.

Output: `data\processed\hr_clean.csv` (1470 baris, 33 kolom)