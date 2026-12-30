"""
Simulasi what-if retensi: "kalau HR menjalankan program X, berapa karyawan yang bisa dipertahankan,
dan apakah sepadan dengan biayanya?"

Cara kerja
  1. Model attrition (models/attrition_model.joblib) menghitung peluang keluar tiap karyawan.
  2. Data peserta program diubah sesuai skenario (mis. Lembur Ya -> Tidak), lalu peluangnya dihitung ulang.
  3. Perkiraan jumlah keluar = jumlah peluang. Selisih sebelum-sesudah = karyawan yang dipertahankan.
  4. Nilai rupiah = dipertahankan x biaya mengganti satu karyawan, dikurangi biaya program.

Kalibrasi
  Model dilatih dengan class_weight="balanced" agar lebih peka menangkap karyawan yang keluar. Akibatnya
  peluangnya terlalu tinggi (totalnya 541 orang, padahal yang benar-benar keluar 237). Sebelum dijumlahkan,
  peluang digeser di skala log-odds sehingga total prediksi sama dengan attrition historis. Urutan risiko
  tidak berubah, hanya skalanya.

Cakupan pelaksanaan
  Cakupan 60% artinya program menjangkau 60% calon peserta. Dihitung sebagai nilai harapan:
  peluang_baru = 40% x peluang_lama + 60% x peluang_setelah_program.

Batasan
  Model belajar dari korelasi, bukan sebab-akibat. Hasil simulasi adalah perkiraan untuk memilih program
  yang layak diuji coba (pilot), bukan jaminan hasil.
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "attrition_model.joblib"

# program: siapa pesertanya, apa yang berubah, biaya default per peserta (Rp juta per tahun)
PROGRAMS = {
    "lembur": {
        "nama": "Kurangi lembur",
        "uraian": "Peserta: karyawan yang sering lembur. Perubahan: tidak lagi lembur rutin "
                  "(tambah tenaga atau atur ulang jadwal).",
        "biaya": 6.0,
    },
    "kepuasan": {
        "nama": "Tingkatkan kepuasan kerja",
        "uraian": "Peserta: kepuasan kerja skor 1-2. Perubahan: skor naik satu tingkat "
                  "(coaching atasan, pengakuan, perbaikan beban kerja).",
        "biaya": 2.0,
    },
    "promosi": {
        "nama": "Percepat promosi / rotasi",
        "uraian": "Peserta: tidak dipromosikan 5 tahun atau lebih. Perubahan: mendapat promosi atau rotasi "
                  "peran (lama sejak promosi dan lama di jabatan kembali ke 0).",
        "biaya": 12.0,
    },
    "dinas": {
        "nama": "Kurangi dinas luar",
        "uraian": "Peserta: karyawan yang sering dinas luar. Perubahan: dinas luar menjadi kadang-kadang "
                  "(rapat daring, rotasi penugasan).",
        "biaya": 3.0,
    },
}

LEVEL_OPTIONS = {"all": "Semua level", "1": "Level 1 saja", "1-2": "Level 1-2"}
HIGH_RISK = 0.25  # peluang keluar (setelah kalibrasi) di atas ini dianggap risiko tinggi
TARGET_OPTIONS = {"all": "Semua calon peserta", "high": f"Hanya yang berisiko tinggi (peluang keluar > {HIGH_RISK:.0%})"}


class RetentionSimulator:
    def __init__(self, hr: pd.DataFrame):
        bundle = joblib.load(MODEL_PATH)
        self.model, self.features = bundle["model"], bundle["features"]
        self.hr = hr.reset_index(drop=True)
        raw = self._raw_proba(self.hr)
        # kalibrasi: cari pergeseran log-odds b agar total prediksi = jumlah keluar historis
        target = self.hr["AttritionFlag"].mean()
        logit = np.log(raw / (1 - raw))
        self.shift = brentq(lambda b: (1 / (1 + np.exp(-(logit + b)))).mean() - target, -10, 10)
        self.base = self._proba(self.hr)

    # ---------------------------------------------------------- peluang
    def _raw_proba(self, df):
        return np.clip(self.model.predict_proba(df[self.features])[:, 1], 1e-6, 1 - 1e-6)

    def _proba(self, df):
        raw = self._raw_proba(df)
        return 1 / (1 + np.exp(-(np.log(raw / (1 - raw)) + self.shift)))

    # ---------------------------------------------------------- skenario
    @staticmethod
    def participants(df, key, level="all"):
        if key == "lembur":
            m = df["OverTime"] == "Yes"
            if level == "1":
                m &= df["JobLevel"] == 1
            elif level == "1-2":
                m &= df["JobLevel"] <= 2
        elif key == "kepuasan":
            m = df["JobSatisfaction"] <= 2
        elif key == "promosi":
            m = df["YearsSinceLastPromotion"] >= 5
        elif key == "dinas":
            m = df["BusinessTravel"] == "Travel_Frequently"
        else:
            raise ValueError(key)
        return m.to_numpy().copy()

    @staticmethod
    def apply(df, key):
        d = df.copy()
        if key == "lembur":
            d["OverTime"] = "No"
        elif key == "kepuasan":
            d["JobSatisfaction"] = (d["JobSatisfaction"] + 1).clip(upper=4)
        elif key == "promosi":
            d["YearsSinceLastPromotion"] = 0
            d["YearsInCurrentRole"] = 0
        elif key == "dinas":
            d["BusinessTravel"] = "Travel_Rarely"
        return d

    def run(self, programs, coverage=0.5, level="all", replace_cost=30.0, costs=None, depts=None, target="all"):
        """
        programs     : daftar kunci PROGRAMS yang dijalankan bersamaan
        coverage     : 0-1, porsi calon peserta yang benar-benar dijangkau
        replace_cost : biaya mengganti satu karyawan yang keluar (Rp juta)
        costs        : {program: biaya per peserta (Rp juta)}
        depts        : batasi populasi ke departemen ini (None = semua)
        target       : "all" = semua calon peserta, "high" = hanya yang peluang keluarnya tinggi
        """
        costs = {k: PROGRAMS[k]["biaya"] for k in PROGRAMS} | (costs or {})
        mask_pop = np.ones(len(self.hr), bool) if not depts else self.hr["Department"].isin(depts).to_numpy()
        df, base = self.hr[mask_pop].reset_index(drop=True), self.base[mask_pop]

        def scenario(keys):
            d, touched = df.copy(), np.zeros(len(df), bool)
            per_prog = {}
            for k in keys:
                m = self.participants(df, k, level)
                if target == "high":
                    m = m & (base > HIGH_RISK)
                per_prog[k] = int(m.sum())
                d.loc[m] = self.apply(d.loc[m], k)
                touched |= m
            p_after = base.copy()
            if touched.any():
                p_new = self._proba(d.loc[touched])
                p_after[touched] = (1 - coverage) * base[touched] + coverage * p_new
            return p_after, per_prog, touched

        p_all, per_prog, touched = scenario(programs)
        rows = []
        for k in programs:  # kontribusi tiap program jika dijalankan sendiri
            p_k, n_k, _ = scenario([k])
            peserta = n_k[k] * coverage
            saved = float(base.sum() - p_k.sum())
            biaya = peserta * costs[k]
            rows.append({"program": k, "Program": PROGRAMS[k]["nama"], "calon_peserta": n_k[k],
                         "peserta": peserta, "dipertahankan": saved, "biaya": biaya,
                         "penghematan": saved * replace_cost, "bersih": saved * replace_cost - biaya,
                         "biaya_per_orang": biaya / saved if saved > 0 else np.nan})
        per_program = pd.DataFrame(rows)

        saved_total = float(base.sum() - p_all.sum())
        cost_total = float(per_program["biaya"].sum()) if len(per_program) else 0.0
        by_dept = (pd.DataFrame({"Department": df["Department"], "sebelum": base, "sesudah": p_all})
                   .groupby("Department")[["sebelum", "sesudah"]].sum().reset_index())
        risk_band = pd.cut(base, [0, 0.10, 0.25, 1], labels=["Rendah (<10%)", "Sedang (10-25%)", "Tinggi (>25%)"])
        by_risk = (pd.DataFrame({"Kelompok risiko": risk_band, "dipertahankan": base - p_all})
                   .groupby("Kelompok risiko", observed=False)["dipertahankan"].sum().reset_index())
        return {
            "headcount": len(df),
            "keluar_sebelum": float(base.sum()),
            "keluar_sesudah": float(p_all.sum()),
            "dipertahankan": saved_total,
            "peserta_unik": float(touched.sum() * coverage),
            "biaya": cost_total,
            "penghematan": saved_total * replace_cost,
            "bersih": saved_total * replace_cost - cost_total,
            "per_program": per_program,
            "by_dept": by_dept,
            "by_risk": by_risk,
        }


# ====================================================================== rekomendasi per karyawan
# Hanya faktor yang bisa diubah perusahaan. Usia, gender, status pernikahan, jarak rumah, dan riwayat kerja
# sebelumnya sengaja tidak dipakai: tidak bisa (dan tidak boleh) diintervensi.
def _income_q1(df):
    q1 = df.groupby("JobLevel")["MonthlyIncome"].transform(lambda s: s.quantile(0.25))
    return df["MonthlyIncome"] <= q1


ACTIONS = {
    "lembur": dict(
        nama="Kurangi lembur rutin",
        saran="Tinjau beban kerja bersama atasan; bagi tugas atau tambah tenaga pada periode sibuk.",
        syarat=lambda d: d["OverTime"] == "Yes",
        ubah=lambda d: d.assign(OverTime="No")),
    "kepuasan": dict(
        nama="Percakapan kepuasan kerja (stay interview)",
        saran="Tanyakan apa yang membuat bertahan dan apa yang mengganggu; tindak lanjuti 1-2 hal konkret.",
        syarat=lambda d: d["JobSatisfaction"] <= 2,
        ubah=lambda d: d.assign(JobSatisfaction=(d["JobSatisfaction"] + 1).clip(upper=4))),
    "lingkungan": dict(
        nama="Perbaiki lingkungan kerja",
        saran="Cek fasilitas, dinamika tim, dan ruang kerja; libatkan karyawan dalam perbaikannya.",
        syarat=lambda d: d["EnvironmentSatisfaction"] <= 2,
        ubah=lambda d: d.assign(EnvironmentSatisfaction=(d["EnvironmentSatisfaction"] + 1).clip(upper=4))),
    "wlb": dict(
        nama="Fleksibilitas kerja",
        saran="Tawarkan jam kerja fleksibel atau hari kerja hybrid bila perannya memungkinkan.",
        syarat=lambda d: d["WorkLifeBalance"] <= 2,
        ubah=lambda d: d.assign(WorkLifeBalance=(d["WorkLifeBalance"] + 1).clip(upper=4))),
    "keterlibatan": dict(
        nama="Tingkatkan keterlibatan",
        saran="Berikan tanggung jawab proyek yang bermakna dan jelaskan kaitannya dengan tujuan tim.",
        syarat=lambda d: d["JobInvolvement"] <= 2,
        ubah=lambda d: d.assign(JobInvolvement=(d["JobInvolvement"] + 1).clip(upper=4))),
    "promosi": dict(
        nama="Diskusi jenjang karier",
        saran="Susun rencana pengembangan: target promosi, rotasi, atau peran baru dalam 6-12 bulan.",
        syarat=lambda d: d["YearsSinceLastPromotion"] >= 5,
        ubah=lambda d: d.assign(YearsSinceLastPromotion=0, YearsInCurrentRole=0)),
    "pelatihan": dict(
        nama="Program pelatihan",
        saran="Daftarkan ke pelatihan yang relevan dengan target kariernya (minimal 2 kali setahun).",
        syarat=lambda d: d["TrainingTimesLastYear"] <= 1,
        ubah=lambda d: d.assign(TrainingTimesLastYear=d["TrainingTimesLastYear"] + 2)),
    "dinas": dict(
        nama="Kurangi dinas luar",
        saran="Ganti sebagian perjalanan dengan rapat daring atau gilir penugasan dengan rekan.",
        syarat=lambda d: d["BusinessTravel"] == "Travel_Frequently",
        ubah=lambda d: d.assign(BusinessTravel="Travel_Rarely")),
    "saham": dict(
        nama="Insentif jangka panjang",
        saran="Pertimbangkan program kepemilikan saham atau bonus retensi bertahap.",
        syarat=lambda d: d["StockOptionLevel"] == 0,
        ubah=lambda d: d.assign(StockOptionLevel=1)),
    "gaji": dict(
        nama="Tinjau kompensasi",
        saran="Gaji berada di kuartil terbawah untuk levelnya; bandingkan dengan pasar dan rekan selevel.",
        syarat=_income_q1,
        ubah=lambda d: d.assign(MonthlyIncome=(d["MonthlyIncome"] * 1.10).round())),
}
MIN_DROP = 0.005  # tindakan yang menurunkan peluang < 0,5 poin persen tidak disarankan


def _recommendations(self, top_n=3):
    """Untuk setiap karyawan: tindakan yang berlaku, peluang keluar sebelum/sesudah, dan rencana gabungan."""
    df, base = self.hr, self.base
    rows = []
    for key, a in ACTIONS.items():
        m = a["syarat"](df).to_numpy()
        if not m.any():
            continue
        after = self._proba(a["ubah"](df[m]))
        rows.append(pd.DataFrame({"emp_id": df.loc[m, "emp_id"].to_numpy(), "aksi": key,
                                  "sebelum": base[m], "sesudah": after}))
    rec = pd.concat(rows, ignore_index=True)
    rec["turun"] = rec["sebelum"] - rec["sesudah"]
    rec = rec[rec["turun"] >= MIN_DROP].sort_values(["emp_id", "turun"], ascending=[True, False])
    rec["urutan"] = rec.groupby("emp_id").cumcount() + 1
    rec = rec[rec["urutan"] <= top_n].reset_index(drop=True)

    # rencana gabungan: tindakan teratas tiap karyawan diterapkan bersamaan (satu kali prediksi)
    d = df.copy()
    for key, g in rec.groupby("aksi"):
        m = d["emp_id"].isin(g["emp_id"])
        d.loc[m] = ACTIONS[key]["ubah"](d.loc[m])
    touched = d["emp_id"].isin(rec["emp_id"]).to_numpy()
    combined = dict(zip(d.loc[touched, "emp_id"], self._proba(d[touched])))
    plan = pd.DataFrame({"emp_id": df["emp_id"], "peluang": base})
    plan["peluang_rencana"] = plan["emp_id"].map(combined).fillna(plan["peluang"])
    top = rec[rec["urutan"] == 1].set_index("emp_id")
    plan["aksi_utama"] = plan["emp_id"].map(top["aksi"]).map(lambda k: ACTIONS[k]["nama"] if isinstance(k, str)
                                                            else "Tidak ada tindakan prioritas")
    return rec, plan


RetentionSimulator.recommendations = _recommendations
