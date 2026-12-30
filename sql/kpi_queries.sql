-- =====================================================================
-- Analisis HR dengan SQL (SQLite) · People Analytics & KPI/OKR
-- Database: data/okr.db  (siapkan dulu: python src/05_load_sql.py)
-- Jalankan semua & simpan hasilnya: python sql/run_queries.py
--
-- Setiap query diawali baris "-- name:" dan "-- pertanyaan:".
-- Teknik yang dipakai: agregasi, CASE, HAVING, CTE, JOIN,
-- window function (NTILE, RANK, AVG OVER, LAG), dan view.
-- =====================================================================


-- name: 01_attrition_per_departemen
-- pertanyaan: Berapa headcount dan tingkat attrition tiap departemen dibanding rata-rata perusahaan?
SELECT Department                                          AS departemen,
       COUNT(*)                                            AS headcount,
       SUM(AttritionFlag)                                  AS keluar,
       ROUND(100.0 * AVG(AttritionFlag), 1)                AS attrition_pct,
       ROUND(100.0 * AVG(AttritionFlag)
             - 100.0 * (SELECT AVG(AttritionFlag) FROM employees), 1) AS selisih_vs_perusahaan
FROM employees
GROUP BY Department
ORDER BY attrition_pct DESC;


-- name: 02_lembur_x_level
-- pertanyaan: Kombinasi lembur dan level jabatan mana yang paling rawan? (kelompok < 5 orang disembunyikan)
SELECT JobLevel                              AS level,
       OverTime                              AS lembur,
       COUNT(*)                              AS jumlah,
       ROUND(100.0 * AVG(AttritionFlag), 1)  AS attrition_pct
FROM employees
GROUP BY JobLevel, OverTime
HAVING COUNT(*) >= 5
ORDER BY attrition_pct DESC
LIMIT 6;


-- name: 03_attrition_per_masa_kerja
-- pertanyaan: Pada masa kerja berapa karyawan paling sering keluar?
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


-- name: 04_kuartil_gaji_dalam_level
-- pertanyaan: Apakah karyawan bergaji terendah di levelnya lebih sering keluar?
-- (NTILE dipartisi per level, supaya gaji dibandingkan dengan rekan selevel)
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


-- name: 05_jabatan_paling_rawan_per_departemen
-- pertanyaan: Di setiap departemen, 2 jabatan mana dengan attrition tertinggi? (minimal 10 orang)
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


-- name: 06_promosi_macet
-- pertanyaan: Departemen mana yang promosinya paling macet (>= 5 tahun tanpa promosi)?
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


-- name: 07_pelatihan_vs_attrition
-- pertanyaan: Apakah karyawan yang lebih sering dilatih lebih jarang keluar?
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


-- name: 08_validasi_model_risiko
-- pertanyaan: Apakah tingkat risiko dari model sesuai dengan yang benar-benar keluar?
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


-- name: 09_tren_okr_per_departemen
-- pertanyaan: Bagaimana rata-rata progres OKR tiap departemen per kuartal, dan berapa perubahannya?
-- (LAG dihitung dulu di CTE, baru difilter, supaya kuartal pertama yang tampil tetap punya pembanding)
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


-- name: 10_kr_perlu_perhatian
-- pertanyaan: Key result mana yang Off Track di kuartal terakhir, dan sudah berapa kuartal timnya tertinggal?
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


-- name: 11_audit_perubahan_okr
-- pertanyaan: Siapa yang paling banyak mengubah data OKR, dan kapan terakhir?
SELECT changed_by                    AS pengguna,
       COUNT(*)                      AS jumlah_perubahan,
       SUM(action = 'CREATE')        AS dibuat,
       SUM(action = 'UPDATE')        AS diubah,
       MAX(changed_at)               AS terakhir
FROM audit_log
GROUP BY changed_by
ORDER BY jumlah_perubahan DESC;


-- name: 12_akses_ditolak
-- pertanyaan: Siapa saja yang mencoba membuka data sensitif atau masuk tanpa hak (untuk tinjauan keamanan)?
SELECT username   AS pengguna,
       role       AS peran,
       resource   AS data,
       COUNT(*)   AS percobaan_ditolak,
       MAX(accessed_at) AS terakhir
FROM access_log
WHERE granted = 0
GROUP BY username, role, resource
ORDER BY percobaan_ditolak DESC;
