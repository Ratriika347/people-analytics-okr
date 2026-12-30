# Panduan Row-Level Security (RLS) di Power BI

Tujuannya sama dengan aplikasi Dash: setiap orang hanya melihat departemennya, dan skor risiko per
karyawan hanya untuk HR. Bedanya, di Power BI aturan ini disimpan di dalam model, jadi tetap berlaku
saat laporan dipublikasikan ke Power BI Service.

| Peran | Departemen yang terlihat | Daftar risiko individu |
|---|---|---|
| Admin HR (dewi.hr) | Semua | Ya |
| HR Business Partner (bayu.hrbp) | Sales | Ya |
| Manajer (andi.mgr / sinta.mgr) | Sales / R&D | Tidak, hanya agregat |
| Direksi (rina.dir) | Semua | Tidak, hanya agregat |

Kerjakan di salinan **HR_People_Analytics_v2.pbix**.

---

## Langkah 1. Buat ulang data ekspor

Di PowerShell, dari folder project (dengan `.venv` aktif):

```powershell
python src/04_export_powerbi.py
```

Selain file lama, sekarang ada **`powerbi/data/user_access.csv`**: satu baris per pasangan
pengguna dan departemen yang boleh dilihatnya. Admin HR dan Direksi punya 3 baris (semua departemen).

Isinya diambil dari **tabel pengguna aplikasi Dash** (`data/okr.db`), jadi akses di Power BI selalu sama
dengan di aplikasi. Akun yang dinonaktifkan atau karyawan yang sudah keluar tidak ikut diekspor. Kalau
Admin HR menambah pengguna di aplikasi, cukup jalankan ulang skrip ini lalu Refresh di Power BI.

## Langkah 2. Masukkan tabel `user_access`

1. **Home → Get data → Text/CSV** → pilih `powerbi/data/user_access.csv` → **Transform Data**.
2. Pastikan semua kolom bertipe **Text**. Ubah nama query menjadi `user_access`.
3. **Close & Apply**.
4. Di **Model view**: **jangan** buat relasi dari `user_access` ke tabel lain. Tabel ini hanya dibaca
   oleh aturan keamanan. Klik kanan tabel → **Hide in report view** agar tidak muncul di daftar field.
5. Sekalian klik **Refresh** supaya data lain ikut diperbarui.

## Langkah 3. Buat dua peran keamanan

Pengguna hanya boleh masuk **satu** peran, karena Power BI tidak mengizinkan gabungan peran yang
salah satunya punya aturan sembunyi kolom.

**Modeling → Manage roles → New** (bila muncul editor tabel, klik **Switch to DAX editor**).

### Peran A: `HR - akses individu`

Untuk Admin HR dan HRBP.

Tabel **dim_department**:

```DAX
[Department] IN
    SELECTCOLUMNS (
        FILTER ( user_access, user_access[email] = USERPRINCIPALNAME () ),
        "dept", user_access[Department]
    )
```

Tabel **user_access** (agar orang hanya melihat baris hak aksesnya sendiri):

```DAX
[email] = USERPRINCIPALNAME ()
```

### Peran B: `Non-HR - agregat`

Untuk Manajer dan Direksi. Isi **dua aturan yang sama persis** seperti peran A
(untuk `dim_department` dan `user_access`). Klik **Save**.

Filter di `dim_department` otomatis mengalir ke `fact_employee` dan `fact_okr` lewat relasi
`dept_key`, jadi kartu, grafik, dan tabel OKR semuanya ikut tersaring.

## Langkah 4. Sembunyikan kolom individu untuk peran B (Object-Level Security)

RLS menyaring **baris**. Untuk menyembunyikan **kolom** (ID karyawan dan skor risiko), pakai
Object-Level Security. Fitur ini tidak ada di jendela Manage roles, tapi bisa lewat **TMDL view**
(ikon `TMDL` di sisi kiri, yang dulu kita pakai untuk measure).

1. Buka **TMDL view** → klik **+** (tab script baru).
2. Tempel script berikut, lalu klik **Apply**:

```tmdl
createOrReplace

	role 'Non-HR - agregat'
		modelPermission: read

		tablePermission dim_department = [Department] IN SELECTCOLUMNS ( FILTER ( user_access, user_access[email] = USERPRINCIPALNAME () ), "dept", user_access[Department] )

		tablePermission user_access = [email] = USERPRINCIPALNAME ()

		tablePermission fact_employee

			columnPermission emp_id = none

			columnPermission SkorRisiko = none
```

> Script ini menimpa peran B dari langkah 3, sehingga aturannya sama ditambah dua kolom yang disembunyikan.
> Bila Apply gagal (misalnya karena perbedaan versi Power BI), peran B tetap berfungsi untuk
> menyaring departemen. Kolomnya bisa disembunyikan lewat aplikasi gratis **Tabular Editor 2**
> (External Tools → Roles → Object Level Security → `None`).

Akibatnya untuk Manajer/Direksi: tabel **Daftar karyawan berisiko** di halaman 2 menampilkan pesan
bahwa visual tidak bisa ditampilkan. Ini memang yang diinginkan. Kartu jumlah risiko dan grafik
validasi tetap tampil karena memakai `TingkatRisiko` (agregat), bukan ID atau skor individu.

Agar tampilannya rapi, tambahkan **text box** kecil di atas tabel tersebut:
*"Daftar individu hanya untuk HR (Admin HR & HRBP)."*

## Langkah 5. Uji dengan "View as"

**Modeling → View as** → centang **Other user** dan satu peran → **OK**.

| Uji | Other user | Peran | Yang seharusnya terlihat |
|---|---|---|---|
| 1 | `andi.mgr@contoh.co.id` | Non-HR - agregat | Headcount **446**, slicer Department hanya **Sales**, tabel risiko individu tidak tampil |
| 2 | `bayu.hrbp@contoh.co.id` | HR - akses individu | Headcount 446, tabel risiko berisi karyawan **Sales** saja |
| 3 | `rina.dir@contoh.co.id` | Non-HR - agregat | Headcount **1,470**, semua departemen, tabel risiko individu tidak tampil |
| 4 | `orang.lain@contoh.co.id` | HR - akses individu | **Kosong.** Email yang tidak terdaftar tidak melihat apa pun |

Uji 4 membuktikan aturannya bersifat *deny by default*. Keluar dari mode uji dengan
**Stop viewing** di bar kuning atas.

Ambil screenshot uji 1 dan 3 untuk README atau studi kasus. Ini bukti governance yang paling mudah
dipahami perekrut.

## Langkah 6 (saat publish ke Power BI Service, opsional)

Di workspace → dataset → **Security**: masukkan email asli ke peran yang sesuai. Isi `user_access`
juga harus memakai email asli tersebut. Di Service, `USERPRINCIPALNAME()` otomatis berisi email orang
yang sedang login.

---

### Cara menjelaskannya saat interview

> "Aksesnya saya pisah dua lapis. RLS dinamis lewat tabel pemetaan email ke departemen, jadi
> menambah manajer baru cukup menambah baris, tanpa mengubah model. OLS menyembunyikan ID dan skor
> risiko dari peran non-HR, karena skor itu untuk memprioritaskan program retensi, bukan untuk menilai
> individu. Pengguna yang tidak terdaftar tidak melihat data apa pun."
