# Data Dictionary

## 1. `hr_clean.csv` — data karyawan (IBM HR Analytics Employee Attrition, data fiktif)

Sumber: Kaggle, *IBM HR Analytics Employee Attrition & Performance*. Satu baris = satu karyawan.
Kolom sensitif hanya ditampilkan sebagai agregat (minimal 5 orang per kelompok).

| Kolom | Tipe | Keterangan | Nilai / Kode | Sensitif |
|---|---|---|---|---|
| emp_id | teks | ID karyawan pseudonim (hash dari EmployeeNumber) | `EMP-XXXXXXXXXX` | – |
| Age | angka | Usia karyawan | 18–60 | Ya |
| Attrition | kategori | Karyawan keluar atau tidak | Yes / No | – |
| AttritionFlag | angka | Versi numerik Attrition (target model) | 1 = keluar, 0 = bertahan | – |
| BusinessTravel | kategori | Frekuensi perjalanan dinas | Non-Travel, Travel_Rarely, Travel_Frequently | – |
| DailyRate | angka | Tarif harian (satuan tidak dijelaskan sumber) | – | – |
| Department | kategori | Departemen | Sales, Research & Development, Human Resources | – |
| DistanceFromHome | angka | Jarak rumah ke kantor | satuan jarak (dataset tidak menyebutkan) | – |
| Education | ordinal | Tingkat pendidikan | 1 Below College, 2 College, 3 Bachelor, 4 Master, 5 Doctor | – |
| EducationField | kategori | Bidang pendidikan | Life Sciences, Medical, Marketing, Technical Degree, Human Resources, Other | – |
| EnvironmentSatisfaction | ordinal | Kepuasan terhadap lingkungan kerja | 1 Low, 2 Medium, 3 High, 4 Very High | – |
| Gender | kategori | Jenis kelamin | Male / Female | Ya |
| HourlyRate | angka | Tarif per jam | – | – |
| JobInvolvement | ordinal | Keterlibatan dalam pekerjaan | 1 Low, 2 Medium, 3 High, 4 Very High | – |
| JobLevel | ordinal | Level jabatan | 1 (terendah) – 5 (tertinggi) | – |
| JobRole | kategori | Jabatan (dipakai sebagai "tim" di data OKR) | 9 jabatan | – |
| JobSatisfaction | ordinal | Kepuasan kerja | 1 Low, 2 Medium, 3 High, 4 Very High | – |
| MaritalStatus | kategori | Status pernikahan | Single, Married, Divorced | Ya |
| MonthlyIncome | angka | Gaji bulanan | – | Ya |
| MonthlyRate | angka | Tarif bulanan | – | – |
| NumCompaniesWorked | angka | Jumlah perusahaan sebelumnya | 0–9 | – |
| OverTime | kategori | Sering lembur | Yes / No | – |
| PercentSalaryHike | angka | Kenaikan gaji terakhir | % | – |
| PerformanceRating | ordinal | Penilaian kinerja | 1 Low, 2 Good, 3 Excellent, 4 Outstanding | – |
| RelationshipSatisfaction | ordinal | Kepuasan hubungan kerja | 1 Low, 2 Medium, 3 High, 4 Very High | – |
| StockOptionLevel | ordinal | Level opsi saham | 0–3 | – |
| TotalWorkingYears | angka | Total pengalaman kerja | tahun | – |
| TrainingTimesLastYear | angka | Jumlah pelatihan tahun lalu | kali | – |
| WorkLifeBalance | ordinal | Keseimbangan kerja–hidup | 1 Bad, 2 Good, 3 Better, 4 Best | – |
| YearsAtCompany | angka | Lama bekerja di perusahaan | tahun | – |
| YearsInCurrentRole | angka | Lama di jabatan sekarang | tahun | – |
| YearsSinceLastPromotion | angka | Tahun sejak promosi terakhir | tahun | – |
| YearsWithCurrManager | angka | Lama dengan atasan sekarang | tahun | – |

Kolom yang dihapus karena nilainya sama untuk semua baris: `EmployeeCount`, `Over18`, `StandardHours`.
`EmployeeNumber` dihapus dan diganti `emp_id`.

## 2. `okr.csv` — data OKR sintetis

Dibuat oleh `src/02_generate_okr.py` (seed 42). Satu baris = satu Key Result pada satu kuartal.

| Kolom | Tipe | Keterangan |
|---|---|---|
| kr_id | teks | ID unik Key Result |
| quarter | kategori | Kuartal (2025-Q1 s.d. 2026-Q4) |
| department | kategori | Departemen pemilik OKR |
| team | kategori | Tim (= JobRole di data HR) |
| objective_id | teks | Kode objective per departemen |
| objective | teks | Tujuan kualitatif |
| key_result | teks | Hasil terukur |
| unit | teks | Satuan Key Result |
| direction | kategori | `up` = makin besar makin baik, `down` = makin kecil makin baik |
| baseline | angka | Nilai awal kuartal |
| target | angka | Nilai target |
| actual | angka | Realisasi akhir kuartal |
| progress_pct | angka | (actual − baseline) / (target − baseline) × 100, dibatasi 0–120 |
| status | kategori | On Track (≥ 70%), At Risk (40–69%), Off Track (< 40%) |
| owner_emp_id | teks | Penanggung jawab (emp_id, JobLevel ≥ 3 bila ada) |
