# Hasil query SQL

Dibuat otomatis oleh `sql/run_queries.py` pada 2026-12-30 22:11.

## 01_attrition_per_departemen

**Berapa headcount dan tingkat attrition tiap departemen dibanding rata-rata perusahaan?**

```sql
SELECT Department                                          AS departemen,
       COUNT(*)                                            AS headcount,
       SUM(AttritionFlag)                                  AS keluar,
       ROUND(100.0 * AVG(AttritionFlag), 1)                AS attrition_pct,
       ROUND(100.0 * AVG(AttritionFlag)
             - 100.0 * (SELECT AVG(AttritionFlag) FROM employees), 1) AS selisih_vs_perusahaan
FROM employees
GROUP BY Department
ORDER BY attrition_pct DESC;
```

| departemen | headcount | keluar | attrition_pct | selisih_vs_perusahaan |
|---|---|---|---|---|
| Sales | 446 | 92 | 20.6 | 4.5 |
| Human Resources | 63 | 12 | 19.0 | 2.9 |
| Research & Development | 961 | 133 | 13.8 | -2.3 |

## 02_lembur_x_level

**Kombinasi lembur dan level jabatan mana yang paling rawan? (kelompok < 5 orang disembunyikan)**

```sql
SELECT JobLevel                              AS level,
       OverTime                              AS lembur,
       COUNT(*)                              AS jumlah,
       ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct
FROM employees
GROUP BY JobLevel, OverTime
HAVING COUNT(*) >= 5
ORDER BY attrition_pct DESC
LIMIT 6;
```

| level | lembur | jumlah | attrition_pct |
|---|---|---|---|
| 1 | Yes | 156 | 52.6 |
| 3 | Yes | 63 | 20.6 |
| 2 | Yes | 146 | 17.8 |
| 5 | Yes | 18 | 16.7 |
| 1 | No | 387 | 15.8 |
| 3 | No | 155 | 12.3 |

## 03_attrition_per_masa_kerja

**Pada masa kerja berapa karyawan paling sering keluar?**

```sql
SELECT CASE
           WHEN YearsAtCompany <= 1  THEN '1. 0-1 th'
           WHEN YearsAtCompany <= 3  THEN '2. 2-3 th'
           WHEN YearsAtCompany <= 5  THEN '3. 4-5 th'
           WHEN YearsAtCompany <= 10 THEN '4. 6-10 th'
           ELSE                           '5. >10 th'
       END                                   AS masa_kerja,
       COUNT(*)                              AS jumlah,
       ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct
FROM employees
GROUP BY masa_kerja
ORDER BY masa_kerja;
```

| masa_kerja | jumlah | attrition_pct |
|---|---|---|
| 1. 0-1 th | 215 | 34.9 |
| 2. 2-3 th | 255 | 18.4 |
| 3. 4-5 th | 306 | 13.1 |
| 4. 6-10 th | 448 | 12.3 |
| 5. >10 th | 246 | 8.1 |

## 04_kuartil_gaji_dalam_level

**Apakah karyawan bergaji terendah di levelnya lebih sering keluar?**

```sql
WITH kuartil AS (
    SELECT emp_id, JobLevel, AttritionFlag,
           NTILE(4) OVER (PARTITION BY JobLevel ORDER BY MonthlyIncome) AS kuartil_gaji
    FROM employees
)
SELECT kuartil_gaji,
       COUNT(*)                              AS jumlah,
       ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct
FROM kuartil
GROUP BY kuartil_gaji
ORDER BY kuartil_gaji;
```

| kuartil_gaji | jumlah | attrition_pct |
|---|---|---|
| 1 | 370 | 17.6 |
| 2 | 369 | 19.0 |
| 3 | 366 | 16.1 |
| 4 | 365 | 11.8 |

## 05_jabatan_paling_rawan_per_departemen

**Di setiap departemen, 2 jabatan mana dengan attrition tertinggi? (minimal 10 orang)**

```sql
WITH per_jabatan AS (
    SELECT Department, JobRole,
           COUNT(*)                              AS jumlah,
           ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct
    FROM employees
    GROUP BY Department, JobRole
    HAVING COUNT(*) >= 10
),
peringkat AS (
    SELECT *, RANK() OVER (PARTITION BY Department ORDER BY attrition_pct DESC) AS peringkat
    FROM per_jabatan
)
SELECT Department AS departemen, JobRole AS jabatan, jumlah, attrition_pct, peringkat
FROM peringkat
WHERE peringkat <= 2
ORDER BY departemen, peringkat;
```

| departemen | jabatan | jumlah | attrition_pct | peringkat |
|---|---|---|---|---|
| Human Resources | Human Resources | 52 | 23.1 | 1 |
| Human Resources | Manager | 11 | 0.0 | 2 |
| Research & Development | Laboratory Technician | 259 | 23.9 | 1 |
| Research & Development | Research Scientist | 292 | 16.1 | 2 |
| Sales | Sales Representative | 83 | 39.8 | 1 |
| Sales | Sales Executive | 326 | 17.5 | 2 |

## 06_promosi_macet

**Departemen mana yang promosinya paling macet (>= 5 tahun tanpa promosi)?**

```sql
WITH per_dept AS (
    SELECT Department,
           COUNT(*)                                                     AS headcount,
           SUM(CASE WHEN YearsSinceLastPromotion >= 5 THEN 1 ELSE 0 END) AS macet
    FROM employees
    GROUP BY Department
)
SELECT Department                                         AS departemen,
       headcount,
       macet,
       ROUND(100.0 * macet / headcount, 1)                AS macet_pct,
       ROUND(100.0 * SUM(macet) OVER () / SUM(headcount) OVER (), 1) AS rata2_perusahaan_pct
FROM per_dept
ORDER BY macet_pct DESC;
```

| departemen | headcount | macet | macet_pct | rata2_perusahaan_pct |
|---|---|---|---|---|
| Sales | 446 | 92 | 20.6 | 17.7 |
| Research & Development | 961 | 160 | 16.6 | 17.7 |
| Human Resources | 63 | 8 | 12.7 | 17.7 |

## 07_pelatihan_vs_attrition

**Apakah karyawan yang lebih sering dilatih lebih jarang keluar?**

```sql
SELECT CASE
           WHEN TrainingTimesLastYear <= 1 THEN '1. 0-1 kali'
           WHEN TrainingTimesLastYear <= 3 THEN '2. 2-3 kali'
           ELSE                                 '3. 4+ kali'
       END                                   AS pelatihan_tahun_lalu,
       COUNT(*)                              AS jumlah,
       ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct,
       ROUND(AVG(JobSatisfaction), 2)        AS rata2_kepuasan
FROM employees
GROUP BY pelatihan_tahun_lalu
ORDER BY pelatihan_tahun_lalu;
```

| pelatihan_tahun_lalu | jumlah | attrition_pct | rata2_kepuasan |
|---|---|---|---|
| 1. 0-1 kali | 125 | 19.2 | 2.79 |
| 2. 2-3 kali | 1,038 | 16.1 | 2.7 |
| 3. 4+ kali | 307 | 15.0 | 2.79 |

## 08_validasi_model_risiko

**Apakah tingkat risiko dari model sesuai dengan yang benar-benar keluar?**

```sql
SELECT r.risk_level                                   AS tingkat_risiko,
       COUNT(*)                                       AS karyawan,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                         AS porsi_karyawan_pct,
       SUM(e.AttritionFlag)                           AS keluar,
       ROUND(100.0 * AVG(e.AttritionFlag), 1)         AS attrition_aktual_pct,
       ROUND(100.0 * SUM(e.AttritionFlag) / SUM(SUM(e.AttritionFlag)) OVER (), 1) AS porsi_yang_keluar_pct
FROM employees e
JOIN risk_scores r ON r.emp_id = e.emp_id
GROUP BY r.risk_level
ORDER BY attrition_aktual_pct DESC;
```

| tingkat_risiko | karyawan | porsi_karyawan_pct | keluar | attrition_aktual_pct | porsi_yang_keluar_pct |
|---|---|---|---|---|---|
| Tinggi | 246 | 16.7 | 133 | 54.1 | 56.1 |
| Sedang | 425 | 28.9 | 68 | 16.0 | 28.7 |
| Rendah | 799 | 54.4 | 36 | 4.5 | 15.2 |

## 09_tren_okr_per_departemen

**Bagaimana rata-rata progres OKR tiap departemen per kuartal, dan berapa perubahannya?**

```sql
WITH per_kuartal AS (
    SELECT department, quarter, ROUND(AVG(progress_pct), 1) AS rata2_progres
    FROM v_kr_progress
    WHERE actual IS NOT NULL
    GROUP BY department, quarter
),
dengan_lag AS (
    SELECT department, quarter, rata2_progres,
           ROUND(rata2_progres - LAG(rata2_progres) OVER (PARTITION BY department ORDER BY quarter), 1)
               AS perubahan_vs_kuartal_lalu
    FROM per_kuartal
)
SELECT department AS departemen, quarter AS kuartal, rata2_progres, perubahan_vs_kuartal_lalu
FROM dengan_lag
WHERE quarter >= '2026-Q1'
ORDER BY departemen, kuartal;
```

| departemen | kuartal | rata2_progres | perubahan_vs_kuartal_lalu |
|---|---|---|---|
| Human Resources | 2026-Q1 | 73.8 | -6.9 |
| Human Resources | 2026-Q2 | 67.2 | -6.6 |
| Human Resources | 2026-Q3 | 62.5 | -4.7 |
| Human Resources | 2026-Q4 | 78.2 | 15.7 |
| Research & Development | 2026-Q1 | 78.0 | 9.1 |
| Research & Development | 2026-Q2 | 72.4 | -5.6 |
| Research & Development | 2026-Q3 | 76.4 | 4.0 |
| Research & Development | 2026-Q4 | 81.2 | 4.8 |
| Sales | 2026-Q1 | 69.7 | 5.0 |
| Sales | 2026-Q2 | 71.8 | 2.1 |
| Sales | 2026-Q3 | 75.3 | 3.5 |
| Sales | 2026-Q4 | 73.2 | -2.1 |

## 10_kr_perlu_perhatian

**Key result mana yang Off Track di kuartal terakhir, dan sudah berapa kuartal timnya tertinggal?**

```sql
WITH terakhir AS (
    SELECT MAX(quarter) AS q FROM v_kr_progress WHERE actual IS NOT NULL
),
tim_off AS (
    SELECT team, COUNT(DISTINCT quarter) AS kuartal_off_track
    FROM v_kr_progress
    WHERE status = 'Off Track'
    GROUP BY team
)
SELECT v.department AS departemen, v.team AS tim, v.key_result, v.progress_pct,
       COALESCE(t.kuartal_off_track, 0) AS kuartal_off_track_total
FROM v_kr_progress v
JOIN terakhir ON v.quarter = terakhir.q
LEFT JOIN tim_off t ON t.team = v.team
WHERE v.status = 'Off Track'
ORDER BY v.progress_pct
LIMIT 10;
```

| departemen | tim | key_result | progress_pct | kuartal_off_track_total |
|---|---|---|---|---|
| Research & Development | Manufacturing Director | Tingkat cacat produk | 11.3 | 7 |

## 11_audit_perubahan_okr

**Siapa yang paling banyak mengubah data OKR, dan kapan terakhir?**

```sql
SELECT changed_by                    AS pengguna,
       COUNT(*)                      AS jumlah_perubahan,
       SUM(action = 'CREATE')        AS dibuat,
       SUM(action = 'UPDATE')        AS diubah,
       MAX(changed_at)               AS terakhir
FROM audit_log
GROUP BY changed_by
ORDER BY jumlah_perubahan DESC;
```

| pengguna | jumlah_perubahan | dibuat | diubah | terakhir |
|---|---|---|---|---|
| Ratri | 12 | 7 | 5 | 2026-12-30 06:50:08 |

## 12_akses_ditolak

**Siapa saja yang mencoba membuka data sensitif atau masuk tanpa hak (untuk tinjauan keamanan)?**

```sql
SELECT username   AS pengguna,
       role       AS peran,
       resource   AS data,
       COUNT(*)   AS percobaan_ditolak,
       MAX(accessed_at) AS terakhir
FROM access_log
WHERE granted = 0
GROUP BY username, role, resource
ORDER BY percobaan_ditolak DESC;
```

_Tidak ada baris._
