# Panduan Dashboard HR di Power BI

Target: satu file `powerbi/HR_People_Analytics.pbix` berisi 3 halaman (Ringkasan KPI, Risiko Attrition, OKR), dibangun dari model *star schema* dan ukuran (measure) DAX.

Perkiraan waktu: 2–3 hari.

---

## 0. Persiapan

1. Install **Power BI Desktop** (gratis) dari Microsoft Store.
2. Buat data untuk Power BI (dengan venv aktif, dari folder root proyek):
   ```powershell
   python src\04_export_powerbi.py
   ```
   Hasilnya 6 file CSV di `powerbi/data/`.
3. **Penting — pengaturan angka desimal.** File CSV memakai titik sebagai desimal (0.892). Kalau Windows-mu berbahasa Indonesia, Power BI bisa membacanya sebagai 892. Sebelum impor, buka **File → Options and settings → Options → Current File → Regional Settings → Locale for import**, pilih **English (United States)**.

---

## 1. Impor data

**Home → Get data → Text/CSV**, impor keenam file satu per satu. Pada jendela pratinjau klik **Transform Data** (bukan Load) untuk file pertama, lalu tambahkan file lain lewat **New Source** di Power Query.

Di Power Query, periksa tipe data:

| Tabel | Kolom | Tipe |
|---|---|---|
| fact_employee | `SkorRisiko` | Decimal number |
| fact_employee | `Keluar`, `JobLevel`, `YearsAtCompany`, `YearsSinceLastPromotion`, semua `*_key` | Whole number |
| fact_okr | `baseline`, `target`, `actual`, `progress_pct` | Decimal number |
| fact_okr | `kr_id`, `dept_key` | Whole number |
| dim_quarter | `Tahun`, `urutan` | Whole number |

Langkah Power Query yang layak ditunjukkan di portofolio (opsional): di `fact_okr`, tambahkan kolom **Arah** dengan *Conditional Column*: jika `direction = "up"` maka `"Naik"`, selain itu `"Turun"`.

Klik **Close & Apply**.

---

## 2. Relasi (Model view)

Buat relasi berikut (semua *Many-to-one*, arah filter *Single*):

| Dari (many) | Ke (one) |
|---|---|
| `fact_employee[dept_key]` | `dim_department[dept_key]` |
| `fact_employee[role_key]` | `dim_jobrole[role_key]` |
| `fact_employee[tenure_key]` | `dim_tenure[tenure_key]` |
| `fact_okr[dept_key]` | `dim_department[dept_key]` |
| `fact_okr[quarter]` | `dim_quarter[quarter]` |

Dengan begitu, satu slicer `dim_department[Department]` menyaring data karyawan **dan** data OKR sekaligus.

**Urutan tampilan** (Data view → pilih kolom → *Sort by column*):
- `dim_tenure[MasaKerja]` diurutkan berdasarkan `tenure_key`
- `dim_quarter[quarter]` diurutkan berdasarkan `urutan`

Sembunyikan kolom kunci (`*_key`) dari report view (klik kanan → *Hide in report view*) agar panel Fields rapi.

---

## 3. Measure DAX

Buat tabel kosong khusus measure: **Home → Enter data**, beri nama `_Measures`, klik Load. Lalu buat measure berikut di tabel itu (**New measure**). Atur format persen untuk measure yang berakhiran "Rate" atau diawali "%".

### Karyawan

```DAX
Headcount = COUNTROWS ( fact_employee )

Jumlah Keluar = SUM ( fact_employee[Keluar] )

Attrition Rate = DIVIDE ( [Jumlah Keluar], [Headcount] )

Attrition Perusahaan = CALCULATE ( [Attrition Rate], REMOVEFILTERS () )

Selisih vs Perusahaan = [Attrition Rate] - [Attrition Perusahaan]

% Lembur =
DIVIDE ( CALCULATE ( [Headcount], fact_employee[Lembur] = "Ya" ), [Headcount] )

Attrition Lembur = CALCULATE ( [Attrition Rate], fact_employee[Lembur] = "Ya" )

Attrition Tidak Lembur = CALCULATE ( [Attrition Rate], fact_employee[Lembur] = "Tidak" )

Rata-rata Masa Kerja = AVERAGE ( fact_employee[YearsAtCompany] )

% Belum Promosi 5 Th =
DIVIDE (
    CALCULATE ( [Headcount], fact_employee[YearsSinceLastPromotion] >= 5 ),
    [Headcount]
)
```

### Aturan privasi (kelompok minimal 5 orang)

Pakai measure ini, bukan `Attrition Rate`, di grafik yang dipecah per kelompok kecil (misalnya matriks lembur × level jabatan):

```DAX
Attrition Rate (aman) = IF ( [Headcount] >= 5, [Attrition Rate] )
```

Kelompok berisi kurang dari 5 orang akan tampil kosong.

### Risiko attrition

```DAX
Risiko Tinggi = CALCULATE ( [Headcount], fact_employee[TingkatRisiko] = "Tinggi" )

% Karyawan Risiko Tinggi = DIVIDE ( [Risiko Tinggi], [Headcount] )

% Attrition Tertangkap =
DIVIDE (
    CALCULATE ( [Jumlah Keluar], fact_employee[TingkatRisiko] = "Tinggi" ),
    [Jumlah Keluar]
)
```

### OKR

```DAX
Jumlah KR = COUNTROWS ( fact_okr )

Rata-rata Progres = DIVIDE ( AVERAGE ( fact_okr[progress_pct] ), 100 )

KR Terisi = CALCULATE ( [Jumlah KR], fact_okr[status] <> "Belum diisi" )

% On Track = DIVIDE ( CALCULATE ( [Jumlah KR], fact_okr[status] = "On Track" ), [KR Terisi] )

% At Risk = DIVIDE ( CALCULATE ( [Jumlah KR], fact_okr[status] = "At Risk" ), [KR Terisi] )

% Off Track = DIVIDE ( CALCULATE ( [Jumlah KR], fact_okr[status] = "Off Track" ), [KR Terisi] )

Progres Kuartal Lalu =
VAR q = MAX ( dim_quarter[urutan] )
RETURN
    CALCULATE ( [Rata-rata Progres], REMOVEFILTERS ( dim_quarter ), dim_quarter[urutan] = q - 1 )

Perubahan Progres = [Rata-rata Progres] - [Progres Kuartal Lalu]
```

---

## 4. Halaman laporan

Ukuran kanvas default 16:9. Pasang slicer `dim_department[Department]` (gaya *Dropdown*) di pojok kanan atas setiap halaman, lalu sinkronkan lewat **View → Sync slicers**.

### Halaman 1 — Ringkasan KPI
| Visual | Isi |
|---|---|
| 5 Card | `Headcount`, `Attrition Rate`, `% Lembur`, `Rata-rata Masa Kerja`, `% Belum Promosi 5 Th` |
| Clustered bar | Y: `dim_jobrole[JobRole]`, X: `Attrition Rate`, urutkan menurun. Tambahkan *constant line* di panel Analytics dengan nilai `fx` → `Attrition Perusahaan` |
| Clustered column | X: `dim_tenure[MasaKerja]`, Y: `Attrition Rate` |
| Matrix | Baris: `Lembur`, Kolom: `JobLevel`, Nilai: `Attrition Rate (aman)`; *Conditional formatting → Background color* (putih → merah) |
| Line chart | X: `KepuasanKerja`, Y: `Attrition Rate` (bisa diganti `KeterlibatanKerja`, `WorkLifeBalance`) |

### Halaman 2 — Risiko Attrition
| Visual | Isi |
|---|---|
| 3 Card | `Risiko Tinggi`, `% Karyawan Risiko Tinggi`, `% Attrition Tertangkap` |
| Clustered column | X: `TingkatRisiko`, Y: `Attrition Rate` (validasi model: Tinggi ≈ 54%) |
| Table | `emp_id`, `Department`, `JobRole`, `JobLevel`, `SkorRisiko`, `TingkatRisiko`; filter visual `TingkatRisiko = Tinggi`, urutkan `SkorRisiko` menurun |
| Slicer | `TingkatRisiko` (gaya tombol) |

Tambahkan kotak teks kecil: *"Skor risiko untuk memprioritaskan percakapan HR, bukan dasar keputusan terhadap individu."*

### Halaman 3 — OKR Tracker
| Visual | Isi |
|---|---|
| Slicer | `dim_quarter[quarter]` (*Single select*, default kuartal terakhir) |
| 4 Card | `Rata-rata Progres`, `% On Track`, `% At Risk`, `% Off Track` |
| Card / KPI | `Perubahan Progres` (dibanding kuartal sebelumnya) |
| Stacked bar | Y: `fact_okr[team]`, X: `Jumlah KR`, Legend: `status` |
| Line chart | X: `dim_quarter[quarter]`, Y: `Rata-rata Progres`, Legend: `dim_department[Department]`; constant line 0,7 |
| Table | `team`, `objective`, `key_result`, `target`, `actual`, `progress_pct`, `status`; filter `status` bukan *On Track* |

Warna status agar konsisten dengan dashboard Dash: On Track `#2E8B57`, At Risk `#E1A23B`, Off Track `#C0392B`.

Atur interaksi: pilih slicer kuartal → **Format → Edit interactions**, matikan pengaruhnya ke grafik tren (agar tren tetap menampilkan semua kuartal).

---

## 5. Cek angka sebelum dipublikasikan

Tanpa filter apa pun, angka di laporan harus sama dengan analisis Python:

| Measure | Nilai seharusnya |
|---|---|
| Headcount | 1.470 |
| Attrition Rate | 16,1% |
| Attrition Lembur / Tidak Lembur | 30,5% / 10,4% |
| Risiko Tinggi | 246 |
| % Attrition Tertangkap | 56,1% |

Kalau berbeda, biasanya penyebabnya tipe data atau locale desimal (lihat langkah 0.3).

---

## 6. Simpan dan tampilkan

1. Simpan sebagai `powerbi/HR_People_Analytics.pbix`.
2. **File → Export → Export to PDF** → simpan `powerbi/HR_People_Analytics.pdf`, supaya bisa dilihat tanpa Power BI.
3. Ambil screenshot tiap halaman ke `reports/figures/powerbi_*.png` untuk README dan portofolio.
4. *Publish to web* membutuhkan akun kerja/sekolah Microsoft. Akun kampus mungkin bisa dipakai, tetapi tidak wajib; PDF dan screenshot sudah cukup untuk portofolio.

**Untuk CV:** tambahkan *Power BI (DAX, Power Query, data modeling)* ke bagian skill, dan sebut di proyek ini: "dibangun dalam dua versi: Plotly Dash (aplikasi web) dan Power BI (star schema + DAX)".
