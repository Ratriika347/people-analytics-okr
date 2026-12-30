# People Analytics & KPI/OKR Dashboard

Aplikasi analitik SDM untuk tim HR: memantau KPI karyawan, memprediksi dan menjelaskan risiko karyawan keluar (*attrition*), mensimulasikan program retensi dalam rupiah, dan mengelola OKR tim, dengan login dan hak akses yang terhubung ke data HR.

**Demo online:** [https://people-analytics-okr-f6fc3.containers.snapdeploy.app](https://people-analytics-okr-f6fc3.containers.snapdeploy.app) (gratis, tidur bila tidak dipakai; buka pertama bisa butuh ±1 menit) · Akun demo: `dewi.hr` (Admin HR), `bayu.hrbp`, `andi.mgr`, `rina.dir` · password `PeopleDemo2026`

**Laporan Power BI (PDF):** [`powerbi/HR_People_Analytics.pdf`](powerbi/HR_People_Analytics.pdf) · **Studi kasus 1 halaman:** [`docs/studi_kasus.pdf`](docs/studi_kasus.pdf)

![Ringkasan KPI SDM](docs/images/02_kpi.jpg)

## Hasil utama
- **Lembur adalah pendorong terbesar.** Karyawan yang sering lembur keluar 30.5% vs 10.4% yang tidak; di level 1 yang lembur angkanya **52.6%**.
- **Tahun pertama paling rawan.** Attrition masa kerja 0–1 tahun 34.9%, turun ke 8.1% setelah 10 tahun.
- **Model bisa memprioritaskan.** Karyawan yang ditandai risiko tinggi hanya 16.7% dari total, tetapi mencakup **56.1%** dari yang benar-benar keluar (regresi logistik, ROC-AUC 0.82, dijelaskan dengan SHAP).
- **Program tepat sasaran lebih hemat.** Simulasi program kurangi lembur: menyasar hanya karyawan berisiko tinggi memberi hasil bersih ±Rp 890 jt vs ±Rp 421 jt bila menyasar semua yang lembur (asumsi biaya bisa diubah di dashboard).

## Fitur
| Tab / modul | Isi | Siapa yang bisa melihat |
|---|---|---|
| KPI SDM | headcount, attrition, lembur, masa kerja, kepuasan, heatmap lembur × level | semua peran (sesuai cakupan departemen) |
| Risiko Attrition | faktor SHAP, validasi model, daftar karyawan berisiko, **rencana tindakan per karyawan** | daftar & rencana individu khusus HR |
| Simulasi Retensi | what-if 4 program retensi → karyawan dipertahankan, biaya, penghematan, ROI | Admin HR, Direksi |
| OKR Tracker | progres OKR per tim dan kuartal, KR yang perlu perhatian | semua peran |
| Kelola OKR | buat objective & key result, update realisasi, audit log | Admin HR, Manajer (departemennya) |
| Data & Governance | prinsip governance, matriks hak akses, log akses, kelola pengguna, laporan kualitas data | semua; log & pengguna khusus Admin HR |
| Power BI | laporan 3 halaman, star schema, DAX, RLS dinamis | lihat [`powerbi/`](powerbi/) |
| SQL | 12 query analisis HR (CTE, window function) | lihat [`sql/`](sql/) |

<table>
<tr><td><img src="docs/images/03_risiko.jpg" alt="Risiko dan rencana tindakan"><br><sub>Risiko attrition & rencana tindakan (login HRBP)</sub></td>
<td><img src="docs/images/04_simulasi.jpg" alt="Simulasi retensi"><br><sub>Simulasi retensi what-if</sub></td></tr>
<tr><td><img src="docs/images/05_okr.jpg" alt="OKR tracker"><br><sub>OKR tracker</sub></td>
<td><img src="docs/images/07_manajer_risiko.jpg" alt="Tampilan manajer"><br><sub>Login manajer: hanya agregat, data individu terkunci</sub></td></tr>
</table>

## Tech stack
Python 3.12 (pandas, scikit-learn, SHAP, SciPy) · Plotly Dash + Bootstrap · SQLite + SQL · Flask session + Werkzeug (hash scrypt) · Power BI (DAX, Power Query, RLS) · Jupyter

## Cara menjalankan
**Windows (PowerShell)**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src\01_data_quality.py      # 1. cek kualitas data + anonimisasi
python src\02_generate_okr.py      # 2. data OKR sintetis
# 3. jalankan notebooks\01_eda_attrition.ipynb lalu notebooks\02_model_attrition.ipynb (EDA, model, SHAP)
python src\04_export_powerbi.py    # 4. data star schema untuk Power BI
python src\05_load_sql.py          # 5. muat data ke SQLite untuk analisis SQL
python sql\run_queries.py          #    jalankan 12 query, hasil di sql\hasil_query.md
python app.py                      # buka http://127.0.0.1:8050
```
**Linux / macOS:** sama, dengan `python3 -m venv .venv && source .venv/bin/activate` dan garis miring `/`.

Langkah 3 ada di notebook (bukan script), karena itulah penomoran script melompat dari `02` ke `04`.
`python src/okr_db.py` mengembalikan database OKR ke data awal (akun buatan sendiri ikut terhapus; akun demo dibuat ulang).

## Detail fitur

### Simulasi retensi (what-if)
Tab khusus Admin HR dan Direksi. Pengguna memilih program, sasaran, cakupan, dan asumsi biaya, lalu
dashboard menghitung perkiraan karyawan yang dipertahankan serta hasil bersih dalam rupiah.

| Program | Peserta | Perubahan pada data |
|---|---|---|
| Kurangi lembur | sering lembur (bisa dibatasi level 1 / 1-2) | Lembur: Ya → Tidak |
| Tingkatkan kepuasan kerja | kepuasan kerja skor 1-2 | skor naik satu tingkat |
| Percepat promosi / rotasi | ≥ 5 tahun tanpa promosi | lama sejak promosi & lama di jabatan → 0 |
| Kurangi dinas luar | sering dinas luar | menjadi kadang-kadang |

- **Metode:** data peserta diubah sesuai skenario, lalu model attrition menghitung ulang peluang keluarnya. Selisih total peluang = karyawan yang dipertahankan.
- **Kalibrasi:** model dilatih dengan `class_weight="balanced"`, sehingga peluang mentahnya terlalu tinggi (total 541 vs aktual 237). Peluang digeser di skala log-odds agar totalnya sama dengan data, tanpa mengubah urutan risiko.
- **Efek gabungan** beberapa program dihitung bersamaan, bukan dijumlahkan, karena satu orang bisa ikut lebih dari satu program.
- **Temuan contoh** (cakupan 80%, biaya ganti Rp 40 jt): program kurangi lembur untuk semua yang lembur menghasilkan bersih ±Rp 421 jt. Jika hanya menyasar yang berisiko tinggi, hasilnya naik menjadi ±Rp 890 jt dengan peserta lebih sedikit. Percepat promosi justru rugi karena biayanya besar dan efeknya kecil.
- **Batasan:** model membaca korelasi, bukan sebab-akibat. Hasil simulasi dipakai untuk memilih program yang layak di-pilot, lalu efek nyatanya diukur.

### Rekomendasi tindakan per karyawan
Khusus HR (Admin HR & HRBP). Di tab Risiko Attrition, pilih satu karyawan di daftar berisiko untuk melihat
rencana tindakannya:
- Hanya **faktor yang bisa diubah perusahaan** yang dipertimbangkan: lembur, kepuasan kerja dan lingkungan, work-life balance, keterlibatan, jenjang karier, pelatihan, dinas luar, insentif jangka panjang, dan kompensasi di bawah kuartil levelnya. Usia, gender, status pernikahan, dan jarak rumah sengaja tidak dipakai.
- Tiap tindakan diuji ke model: data karyawan diubah sesuai tindakan, lalu peluang keluarnya dihitung ulang. Tiga tindakan dengan penurunan terbesar disarankan, beserta efeknya jika dijalankan bersama.
- Grafik ringkasan menunjukkan tindakan utama yang paling sering muncul di daftar. Untuk risiko tinggi, yang dominan adalah **kurangi lembur**.
- Setiap pembukaan rencana individu dicatat di log akses, dan cakupan departemen dicek ulang di server.
- Rencana ini adalah bahan percakapan (stay interview), bukan dasar penilaian kinerja.

### Analisis dengan SQL
Data karyawan dan skor risiko dimuat ke database SQLite yang sama dengan data OKR, lalu dianalisis dengan
12 query di [`sql/kpi_queries.sql`](sql/kpi_queries.sql). Hasilnya tersimpan di [`sql/hasil_query.md`](sql/hasil_query.md).

```bash
python src/05_load_sql.py    # muat employees + risk_scores, buat view v_kr_progress
python sql/run_queries.py    # jalankan semua query, simpan hasil
```

| # | Pertanyaan | Teknik |
|---|---|---|
| 01 | Attrition per departemen vs rata-rata perusahaan | agregasi, subquery |
| 02 | Kombinasi lembur × level paling rawan | GROUP BY, HAVING (kelompok < 5 disembunyikan) |
| 03 | Attrition per masa kerja | CASE |
| 04 | Kuartil gaji dibanding rekan selevel | CTE, `NTILE() OVER (PARTITION BY)` |
| 05 | 2 jabatan paling rawan per departemen | CTE, `RANK() OVER` |
| 06 | Promosi macet per departemen vs rata-rata | `SUM() OVER ()` |
| 07 | Pelatihan vs attrition | CASE, agregasi |
| 08 | Validasi model risiko | JOIN, rasio dengan window |
| 09 | Tren progres OKR dan perubahan per kuartal | view, `LAG() OVER` |
| 10 | KR Off Track dan riwayat tertinggal timnya | beberapa CTE, LEFT JOIN |
| 11 | Siapa yang paling banyak mengubah OKR | audit log |
| 12 | Percobaan akses yang ditolak | log akses (tinjauan keamanan) |

Angka dari SQL sama dengan hasil Python (misalnya lembur di level 1 52.6%, dan risiko Tinggi 16.7% karyawan tapi 56.1% yang keluar), jadi kedua jalur analisis saling memvalidasi. Query 11–12 baru berisi setelah aplikasi dipakai.

### Login & kontrol akses
Coba aplikasinya dengan akun demo berikut. Semua memakai password **`PeopleDemo2026`**.

| Akun | Peran | Cakupan data | Skor risiko per karyawan | Kelola OKR | Kelola pengguna & log |
|---|---|---|---|---|---|
| `dewi.hr` | Admin HR | Semua departemen | ✓ | ✓ | ✓ |
| `bayu.hrbp` | HR Business Partner | Departemen yang ditugaskan (Sales) | ✓ | – | – |
| `andi.mgr` / `sinta.mgr` | Manajer | Departemen tempat ia bekerja | – (agregat saja) | ✓ | perubahan sendiri |
| `rina.dir` | Direksi | Semua departemen | – (agregat saja) | – | – |

**Autentikasi**
- Password disimpan sebagai hash (scrypt), tidak pernah dalam bentuk asli.
- Pesan gagal yang sama untuk username atau password salah. Akun terkunci 15 menit setelah 5 kali gagal.
- Sesi berakhir setelah 30 menit tidak aktif (maksimal 8 jam). Cookie sesi bersifat HttpOnly, dan hanya dikirim lewat HTTPS saat online.
- Akun baru dan reset password memakai password sementara yang wajib diganti saat pertama masuk, dengan aturan minimal 10 karakter, huruf + angka, dan tidak memuat username.

**Terhubung ke data HR**
- Setiap akun terhubung ke satu `emp_id`. Departemen dan jabatan dibaca langsung dari data HR, sehingga manajer yang pindah departemen otomatis pindah cakupan.
- Karyawan yang sudah keluar (Attrition = Yes) otomatis tidak bisa masuk.
- Peran hanya bisa diberikan ke karyawan yang memenuhi syarat (misalnya Manajer minimal level 3, Admin HR dari departemen HR level 3+).
- HR Business Partner punya cakupan berdasarkan penugasan, bukan departemen tempat ia bekerja.

**Otorisasi**
- Row-level security: data disaring di server berdasarkan cakupan, walau nilai filter diubah dari browser.
- Skor risiko per karyawan hanya untuk HR, karena skor dipakai untuk memprioritaskan program retensi, bukan menilai orang tertentu.
- Setiap simpan OKR dicek ulang hak aksesnya di server.
- Log akses mencatat setiap percobaan masuk dan setiap pembukaan daftar risiko individu. Audit log mencatat setiap perubahan OKR dan akun.
- Versi Power BI memakai RLS dinamis dari tabel pengguna yang sama, lihat [`powerbi/PANDUAN_RLS.md`](powerbi/PANDUAN_RLS.md).

Akun demo dikunci (tidak bisa diganti password atau dinonaktifkan) agar tetap bisa dipakai pengunjung.
Di perusahaan, langkah pencocokan password diganti SSO; pemetaan akun → karyawan → cakupan tetap sama.

## Data
- **HR:** [IBM HR Analytics Employee Attrition & Performance](https://www.kaggle.com/datasets/pavansubhasht/ibm-hr-analytics-attrition-dataset) (data fiktif, 1.470 karyawan). File mentah tidak di-commit; unduh lalu simpan sebagai `data/raw/WA_Fn-UseC_-HR-Employee-Attrition.csv`.
- **OKR:** data sintetis buatan sendiri (`src/02_generate_okr.py`) karena data OKR perusahaan tidak tersedia publik.
- ID karyawan dipseudonimkan (SHA-256 + salt). Detail kolom: [`docs/data_dictionary.md`](docs/data_dictionary.md). Laporan kualitas data: [`reports/data_quality_report.md`](reports/data_quality_report.md).

## Batasan
- Data karyawan fiktif dan data OKR sintetis; pola dan angka tidak mewakili perusahaan tertentu.
- Model membaca korelasi, bukan sebab-akibat. Simulasi dan rencana tindakan dipakai untuk memilih program yang layak diuji coba (pilot), bukan jaminan hasil.
- Skor risiko adalah alat bantu memprioritaskan percakapan HR, bukan dasar penilaian kinerja atau pemberhentian.
- Akun demo tanpa SSO; di perusahaan, pencocokan password diganti SSO dengan pemetaan akun → karyawan → cakupan yang sama.

## Struktur folder
```
app.py               dashboard Plotly Dash (tata letak per peran)
okr_manage.py        tab Kelola OKR
retention_ui.py      tab Simulasi Retensi
action_ui.py         rencana tindakan per karyawan (tab Risiko Attrition)
account_ui.py        ganti password & kelola pengguna
assets/              CSS dashboard
src/
  01_data_quality.py   cek kualitas data, anonimisasi
  02_generate_okr.py   data OKR sintetis
  04_export_powerbi.py ekspor star schema + tabel akses untuk Power BI
  05_load_sql.py       muat data karyawan ke SQLite
  okr_db.py            database OKR: skema, validasi, audit log, log akses
  auth.py              akun, password (hash), kunci akun, sesi, keterkaitan dengan data HR
  access.py            peran, kemampuan, row-level security
  simulation.py        simulasi what-if & rekomendasi tindakan
notebooks/           EDA dan model attrition
sql/                 12 query + penjalan + hasil
powerbi/             file .pbix, PDF, data star schema, panduan (Power BI & RLS)
models/              model attrition (joblib)
reports/             laporan kualitas data, hasil model, grafik
docs/                data dictionary, studi kasus, screenshot
data/raw/            data mentah (tidak di-commit)
data/processed/      data bersih, data OKR, skor risiko
```

## Lisensi
Kode dirilis dengan lisensi MIT, lihat [`LICENSE`](LICENSE). Dataset IBM mengikuti ketentuan sumbernya.

Dibuat oleh **Ratri Ika Sulfiani** · [LinkedIn](https://linkedin.com/in/ratriika)
