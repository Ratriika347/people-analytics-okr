"""
People Analytics & KPI/OKR Dashboard (Plotly Dash)

Membaca hasil tahap sebelumnya:
  data/processed/hr_clean.csv           (src/01_data_quality.py)
  data/okr.db                           (SQLite, dibuat otomatis dari data/processed/okr.csv)
  data/processed/risk_scores.csv        (notebooks/02_model_attrition.ipynb)
  reports/shap_feature_importance.csv   (notebooks/02_model_attrition.ipynb)
  reports/data_quality_report.md        (src/01_data_quality.py)

Login berbasis password (src/auth.py): setiap akun terhubung ke satu karyawan di data HR, dan
data serta menu yang tampil menyesuaikan peran dan cakupan departemennya (src/access.py).
Semua aturan ditegakkan di server.

Jalankan:  python app.py   lalu buka http://127.0.0.1:8050
"""
import os
from datetime import timedelta
from pathlib import Path

import dash_bootstrap_components as dbc
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dash_table, dcc, html, no_update
from dash.exceptions import PreventUpdate

import account_ui
import action_ui
import okr_manage
import retention_ui
from src import access, auth, okr_db
from src.simulation import MODEL_PATH, RetentionSimulator

ROOT = Path(__file__).resolve().parent
DATA, REPORTS = ROOT / "data" / "processed", ROOT / "reports"
MIN_GROUP = 5  # aturan privasi: kelompok < 5 orang tidak ditampilkan

# ---------------------------------------------------------------- data
hr = pd.read_csv(DATA / "hr_clean.csv")
okr_db.init_db()  # buat database OKR bila belum ada
auth.init(hr)     # tabel pengguna + akun demo yang dipilih dari data HR
sim = RetentionSimulator(hr) if MODEL_PATH.exists() else None  # butuh model dari notebook 02
rec, plan = sim.recommendations() if sim else (None, None)       # rekomendasi tindakan per karyawan
risk = pd.read_csv(DATA / "risk_scores.csv")
shap_imp = pd.read_csv(REPORTS / "shap_feature_importance.csv")
dq_path = REPORTS / "data_quality_report.md"
dq_report = dq_path.read_text(encoding="utf-8") if dq_path.exists() else "_Laporan belum dibuat._"

hr["MasaKerja"] = pd.cut(hr["YearsAtCompany"], [-1, 1, 3, 5, 10, 40],
                         labels=["0-1 th", "2-3 th", "4-5 th", "6-10 th", ">10 th"])
LABEL = {  # nama fitur model -> label yang mudah dibaca HR
    "OverTime_Yes": "Sering lembur", "YearsAtCompany": "Masa kerja di perusahaan",
    "YearsWithCurrManager": "Lama dengan atasan sekarang", "YearsInCurrentRole": "Lama di jabatan sekarang",
    "YearsSinceLastPromotion": "Lama sejak promosi terakhir", "EnvironmentSatisfaction": "Kepuasan lingkungan kerja",
    "JobSatisfaction": "Kepuasan kerja", "NumCompaniesWorked": "Jumlah perusahaan sebelumnya",
    "TotalWorkingYears": "Total pengalaman kerja", "JobInvolvement": "Keterlibatan kerja",
    "DistanceFromHome": "Jarak rumah", "BusinessTravel_Travel_Frequently": "Sering dinas luar",
    "BusinessTravel_Travel_Rarely": "Kadang dinas luar", "MonthlyIncome": "Gaji bulanan",
    "RelationshipSatisfaction": "Kepuasan hubungan kerja", "WorkLifeBalance": "Keseimbangan kerja-hidup",
    "StockOptionLevel": "Level opsi saham", "JobLevel": "Level jabatan", "TrainingTimesLastYear": "Jumlah pelatihan",
    "PercentSalaryHike": "Kenaikan gaji terakhir", "Education": "Pendidikan", "PerformanceRating": "Rating kinerja",
}
PRIVATE = ("Gender", "MaritalStatus", "Age")


def label(feat: str) -> str:
    if feat in LABEL:
        return LABEL[feat]
    for prefix, name in [("JobRole_", "Jabatan: "), ("Department_", "Departemen: "), ("EducationField_", "Bidang studi: ")]:
        if feat.startswith(prefix):
            return name + feat[len(prefix):]
    return feat


risk["Faktor utama"] = risk["top_factors"].fillna("").apply(
    lambda s: ", ".join(label(f.strip()) for f in s.split(",") if f.strip()))

# ---------------------------------------------------------------- tampilan
COLORS = {"primary": "#2F5D8A", "danger": "#C0392B", "warn": "#E1A23B", "ok": "#2E8B57", "muted": "#6C757D"}
STATUS_COLORS = {"On Track": COLORS["ok"], "At Risk": COLORS["warn"], "Off Track": COLORS["danger"],
                 "Belum diisi": "#B0B7C3"}
RISK_COLORS = {"Tinggi": COLORS["danger"], "Sedang": COLORS["warn"], "Rendah": COLORS["ok"]}
DEPTS = ["Semua departemen"] + sorted(hr["Department"].unique())
QUARTERS = okr_db.quarters()


def fig_style(fig, height=320):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=10, r=10, t=40, b=10),
                      font=dict(family="Inter, Segoe UI, sans-serif", size=12), title_font_size=14,
                      legend_title_text="")
    return fig


def kpi_card(title, value, note="", color=COLORS["primary"]):
    return dbc.Card(dbc.CardBody([
        html.Div(title, className="text-muted small"),
        html.Div(value, style={"fontSize": "1.6rem", "fontWeight": 600, "color": color}),
        html.Div(note, className="text-muted", style={"fontSize": "0.75rem"}),
    ]), className="shadow-sm h-100")


def graph_card(graph_id):
    return dbc.Card(dbc.CardBody(dcc.Graph(id=graph_id, config={"displayModeBar": False})), className="shadow-sm h-100")


def current_user_or_stop():
    """Setiap callback memulai dari sini: tanpa sesi valid, tidak ada data yang dikirim."""
    user = auth.current_user()
    if user is None or user["must_change_password"]:
        raise PreventUpdate
    return user


def filter_dept(df, dept, user):
    """Row-level security dulu (cakupan peran), baru filter dropdown.
    Departemen di luar cakupan menghasilkan tabel kosong walau nilainya diubah dari browser."""
    df = access.scope_df(df, user)
    if dept in (None, DEPTS[0]):
        return df
    return df[df["Department"] == dept] if access.can_access_dept(user, dept) else df.iloc[0:0]


def empty_fig(text, height=320):
    fig = go.Figure()
    fig.add_annotation(text=text, showarrow=False, font=dict(color=COLORS["muted"]))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig_style(fig, height)


def rate_table(df, col):
    g = df.groupby(col, observed=True)["AttritionFlag"].agg(jumlah="size", rate="mean").reset_index()
    g["rate"] *= 100
    return g[g["jumlah"] >= MIN_GROUP]


# ---------------------------------------------------------------- layout
app = Dash(__name__, external_stylesheets=[dbc.themes.FLATLY], title="People Analytics & OKR",
           suppress_callback_exceptions=True)  # tata letak berbeda per peran
server = app.server  # untuk deploy (gunicorn app:server)
server.secret_key = os.environ.get("SECRET_KEY", "ganti-di-produksi")  # untuk menandatangani cookie sesi
server.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                     SESSION_COOKIE_SECURE=os.environ.get("RENDER") is not None,  # cookie hanya lewat HTTPS saat online
                     PERMANENT_SESSION_LIFETIME=timedelta(hours=auth.MAX_SESSION_HOURS))

def header(user):
    depts = access.allowed_depts(user, DEPTS[1:])
    if len(depts) == 1:  # cakupan satu departemen: dropdown dikunci
        dept_ctl = dcc.Dropdown([depts[0]], depts[0], id="dept", clearable=False, disabled=True)
    else:
        dept_ctl = dcc.Dropdown([DEPTS[0]] + depts, DEPTS[0], id="dept", clearable=False)
    return dbc.Row([
        dbc.Col([html.H3("People Analytics & KPI/OKR Dashboard", className="mb-0"),
                 html.Div("Data karyawan fiktif (IBM HR Analytics) + data OKR sintetis · ID karyawan dianonimkan",
                          className="text-muted small")], md=6),
        dbc.Col(dept_ctl, md=3, className="align-self-center"),
        dbc.Col(html.Div([
            html.Div([html.Span(user["nama"], className="fw-semibold me-2"),
                      dbc.Badge(access.role_name(user), color="primary", className="me-2"),
                      dbc.DropdownMenu([dbc.DropdownMenuItem(f"{user['username']} · {user['emp_id']}", header=True),
                                        dbc.DropdownMenuItem(f"{user['jabatan']} · {user['departemen_kerja']}",
                                                             header=True),
                                        dbc.DropdownMenuItem(divider=True),
                                        dbc.DropdownMenuItem("Ganti password", id="pw-open"),
                                        dbc.DropdownMenuItem("Keluar", id="logout")],
                                       label="Akun", size="sm", color="secondary", align_end=True)],
                     className="d-flex align-items-center justify-content-end"),
            html.Div("Cakupan: " + ("semua departemen" if user["depts"] == access.ALL else ", ".join(user["depts"])),
                     className="text-muted small text-end mt-1"),
        ]), md=3, className="align-self-center"),
    ], className="my-3")

tab_kpi = html.Div([
    dbc.Row(id="kpi-cards", className="g-3 mb-3"),
    dbc.Row([dbc.Col(graph_card("g-role"), md=7), dbc.Col(graph_card("g-tenure"), md=5)], className="g-3 mb-3"),
    dbc.Row([dbc.Col(graph_card("g-ot"), md=6), dbc.Col(graph_card("g-sat"), md=6)], className="g-3 mb-3"),
])

RISK_TABLE = dash_table.DataTable(
    id="risk-table", page_size=10, sort_action="native", filter_action="native", row_selectable="single",
    style_table={"overflowX": "auto"},
    style_cell={"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
                "whiteSpace": "normal", "height": "auto"},
    style_header={"fontWeight": 600, "backgroundColor": "#F1F4F8"},
    style_data_conditional=[{"if": {"filter_query": '{Tingkat} = "Tinggi"', "column_id": "Tingkat"},
                             "color": COLORS["danger"], "fontWeight": 600}],
)


def tab_risk(user):
    if access.can(user, "risk_individual"):
        detail = dbc.Card(dbc.CardBody([
            dbc.Row([dbc.Col([html.H6("Daftar karyawan berisiko", className="mb-0"),
                              html.Div("Pilih satu baris untuk melihat rencana tindakannya. Akses ke daftar dan "
                                       "rencana individu dicatat di log akses.", className="text-muted small")],
                             md=8),
                     dbc.Col(dcc.Dropdown(["Tinggi", "Sedang", "Rendah"], ["Tinggi"], id="risk-level", multi=True),
                             md=4)], className="mb-2"),
            RISK_TABLE,
            html.Div("Skor risiko = skor model untuk mengurutkan prioritas. Potensi turun = penurunan perkiraan "
                     "peluang keluar (terkalibrasi) bila rencana tindakannya dijalankan.", className="text-muted small mt-1"),
        ]), className="shadow-sm mb-3")
        if rec is not None:
            detail = html.Div([detail, action_ui.section()])
    else:
        detail = dbc.Alert([
            html.Div("🔒 Daftar skor risiko per karyawan tidak tersedia untuk peran Anda.", className="fw-semibold"),
            html.Div("Data individu hanya dapat dibuka HR (Admin HR dan HR Business Partner) agar skor risiko "
                     "tidak dipakai untuk keputusan personalia terhadap orang tertentu. Ringkasan di atas sudah "
                     "cukup untuk merencanakan program retensi di tim Anda.", className="small"),
        ], color="secondary", className="mb-3")
    return html.Div([
        dbc.Alert("Skor risiko adalah alat bantu untuk memprioritaskan percakapan HR, bukan dasar keputusan terhadap "
                  "individu. Data pribadi (gender, status pernikahan, usia) tidak ditampilkan sebagai alasan.",
                  color="info", className="small"),
        dbc.Row(id="risk-cards", className="g-3 mb-3"),
        dbc.Row([dbc.Col(graph_card("g-shap"), md=6), dbc.Col(graph_card("g-risk-valid"), md=6)],
                className="g-3 mb-3"),
        detail,
    ])


tab_okr = html.Div([
    dbc.Row([dbc.Col(html.Div("Kuartal", className="small text-muted"), width="auto", className="align-self-center"),
             dbc.Col(dcc.Dropdown(QUARTERS, QUARTERS[-1], id="quarter", clearable=False), md=3)],
            className="mb-3 g-2"),
    dbc.Row(id="okr-cards", className="g-3 mb-3"),
    dbc.Row([dbc.Col(graph_card("g-okr-team"), md=7), dbc.Col(graph_card("g-okr-trend"), md=5)], className="g-3 mb-3"),
    dbc.Card(dbc.CardBody([
        html.H6("Key Result yang perlu perhatian (At Risk / Off Track / belum diisi)", className="mb-2"),
        dash_table.DataTable(
            id="okr-table", page_size=10, sort_action="native",
            style_table={"overflowX": "auto"},
            style_cell={"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
                        "whiteSpace": "normal", "height": "auto"},
            style_header={"fontWeight": 600, "backgroundColor": "#F1F4F8"},
            style_data_conditional=[
                {"if": {"filter_query": '{Status} = "Off Track"', "column_id": "Status"}, "color": COLORS["danger"],
                 "fontWeight": 600},
                {"if": {"filter_query": '{Status} = "At Risk"', "column_id": "Status"}, "color": COLORS["warn"],
                 "fontWeight": 600}],
        ),
    ]), className="shadow-sm mb-3"),
])

TABLE_STYLE = dict(style_table={"overflowX": "auto"},
                   style_cell={"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
                               "whiteSpace": "normal", "height": "auto"},
                   style_header={"fontWeight": 600, "backgroundColor": "#F1F4F8"})


def demo_accounts():
    u = auth.list_users()
    u = u[u["is_demo"] == 1] if not u.empty else u
    out = {}
    for r in u.itertuples():
        out.setdefault(r.role, []).append(f"{r.username} ({r.display_name})")
    return {k: ", ".join(v) for k, v in out.items()}


def access_matrix_table(table_id, with_demo=False):
    rows = access.access_matrix(demo_accounts() if with_demo else None)
    return dash_table.DataTable(id=table_id, data=rows, columns=[{"name": c, "id": c} for c in rows[0]],
                                **TABLE_STYLE)


def tab_gov(user):
    principles = dbc.Card(dbc.CardBody([
        html.H6("Prinsip data governance yang diterapkan"),
        html.Ul([
            html.Li("Login dengan password (hash scrypt), akun terkunci setelah 5 kali gagal, sesi habis setelah "
                    f"{auth.IDLE_MINUTES} menit tidak aktif."),
            html.Li("Setiap akun terhubung ke karyawan di data HR: departemen dibaca dari data HR, karyawan yang "
                    "sudah keluar otomatis tidak bisa masuk, dan peran hanya bisa diberikan ke yang memenuhi syarat."),
            html.Li("Akses berbasis peran: menu dan data menyesuaikan peran pengguna (least privilege)."),
            html.Li("Row-level security: manajer dan HRBP hanya melihat departemennya; ditegakkan di server."),
            html.Li("Skor risiko per karyawan hanya untuk HR; peran lain melihat agregat."),
            html.Li("Setiap pembukaan daftar risiko individu dan setiap perubahan OKR tercatat."),
            html.Li("Anonimisasi: EmployeeNumber diganti ID pseudonim (SHA-256 + salt)."),
            html.Li(f"Agregasi minimum: kelompok berisi kurang dari {MIN_GROUP} orang tidak ditampilkan."),
            html.Li("Data sensitif (gaji, usia, gender, status pernikahan) hanya ditampilkan agregat."),
            html.Li("Validasi kualitas data otomatis: nilai kosong, duplikat, rentang, konsistensi logis."),
            html.Li("Data dictionary terdokumentasi di docs/data_dictionary.md."),
        ], className="small mb-0"),
    ]), className="shadow-sm h-100")

    matrix = dbc.Card(dbc.CardBody([
        html.H6("Matriks hak akses", className="mb-1"),
        html.Div("Peran Anda: " + access.display_name(user), className="text-muted small mb-2"),
        access_matrix_table("gov-matrix"),
    ]), className="shadow-sm mb-3")

    parts = [dbc.Row([dbc.Col(principles, md=5), dbc.Col(matrix, md=7)], className="g-3 mb-3")]
    if access.can(user, "audit"):
        parts.append(account_ui.user_admin_card(DEPTS[1:]))
        parts.append(dbc.Card(dbc.CardBody([
            html.H6("Log akses", className="mb-1"),
            html.Div("Percobaan masuk (berhasil dan gagal) serta pembukaan daftar risiko individu: siapa, kapan, "
                     "dan apakah diizinkan.",
                     className="text-muted small mb-2"),
            dash_table.DataTable(id="gov-access-log", page_size=10, **TABLE_STYLE,
                                 style_data_conditional=[{"if": {"filter_query": '{Status} = "Ditolak"'},
                                                          "color": COLORS["danger"], "fontWeight": 600}]),
        ]), className="shadow-sm mb-3"))
    parts.append(dbc.Card(dbc.CardBody(dcc.Markdown(dq_report, className="small dq-report")),
                          className="shadow-sm mb-3"))
    return html.Div(parts)


def login_page():
    demo = [{"Username": r.username, "Peran": access.ROLES[r.role]["nama"],
             "Cakupan": "Semua" if r.depts == access.ALL else ", ".join(r.depts),
             "Terhubung ke karyawan": f"{r.emp_id} ({r.JobRole}, L{r.JobLevel})"}
            for r in auth.list_users().query("is_demo == 1").itertuples()]
    return dbc.Container([
        dbc.Row(dbc.Col(dbc.Card(dbc.CardBody([
            html.H4("People Analytics & KPI/OKR Dashboard", className="mb-1"),
            html.Div("Masuk untuk melihat data sesuai peran Anda.", className="text-muted mb-3"),
            dbc.Label("Username", className="small mb-1"),
            dbc.Input(id="login-user", placeholder="mis. andi.mgr", className="mb-2", autoComplete="username",
                      debounce=True),
            dbc.Label("Password", className="small mb-1"),
            dbc.Input(id="login-pass", type="password", className="mb-3", autoComplete="current-password",
                      n_submit=0),
            dbc.Button("Masuk", id="login-btn", color="primary", className="w-100"),
            html.Div(id="login-msg", className="mt-2"),
        ]), className="shadow-sm"), md=6, lg=4), justify="center", className="mt-5 mb-4"),
        dbc.Row(dbc.Col(dbc.Card(dbc.CardBody([
            html.H6("Akun demo untuk mencoba", className="mb-1"),
            html.Div(["Semua akun demo memakai password ", html.Code(auth.DEMO_PASSWORD),
                      ". Coba masuk sebagai beberapa peran untuk melihat perbedaan data yang tampil."],
                     className="small text-muted mb-2"),
            dash_table.DataTable(data=demo, columns=[{"name": c, "id": c} for c in (demo[0] if demo else [])],
                                 **TABLE_STYLE),
            html.H6("Apa yang dilihat tiap peran", className="mt-3 mb-2"),
            access_matrix_table("login-matrix"),
            html.Div("Ini akun demo untuk portofolio. Di perusahaan, pencocokan password diganti SSO; pemetaan "
                     "akun ke karyawan dan cakupan aksesnya tetap sama.", className="text-muted small mt-2"),
        ]), className="shadow-sm"), lg=10), justify="center", className="mb-4"),
        dcc.Location(id="url", refresh=True),
    ], fluid=True, style={"backgroundColor": "#FAFBFC", "minHeight": "100vh"})


def dashboard(user):
    tabs = [dbc.Tab(tab_kpi, label="KPI SDM"),
            dbc.Tab(tab_risk(user), label="Risiko Attrition")]
    if sim is not None and access.can(user, "simulation"):
        tabs.append(dbc.Tab(retention_ui.layout(), label="Simulasi Retensi"))
    tabs.append(dbc.Tab(tab_okr, label="OKR Tracker"))
    if access.can(user, "edit_okr"):
        tabs.append(dbc.Tab(okr_manage.layout(access.allowed_depts(user, DEPTS[1:]), user), label="Kelola OKR"))
    tabs.append(dbc.Tab(tab_gov(user), label="Data & Governance"))
    return dbc.Container([
        header(user),
        dbc.Tabs(tabs, className="mb-3"),
        dcc.Store(id="okr-version", data=0),
        account_ui.change_password_modal(),
        dcc.Interval(id="session-check", interval=60_000),  # cek sesi tiap menit tanpa memperpanjangnya
        dcc.Location(id="url", refresh=True),
    ], fluid=True, style={"maxWidth": "1400px", "backgroundColor": "#FAFBFC"})


def serve_layout():
    """Dipanggil setiap halaman dimuat: tata letak dibangun dari sesi server, bukan dari browser."""
    user = auth.current_user()
    if user is None:
        return login_page()
    if user["must_change_password"]:
        return account_ui.force_change_page(user)
    return dashboard(user)


app.layout = serve_layout


# ---------------------------------------------------------------- callbacks: masuk / keluar
@app.callback(Output("url", "href"), Output("login-msg", "children"), Output("login-pass", "value"),
              Input("login-btn", "n_clicks"), Input("login-pass", "n_submit"),
              State("login-user", "value"), State("login-pass", "value"), prevent_initial_call=True)
def do_login(_, __, username, password):
    if not username or not password:
        return no_update, dbc.Alert("Isi username dan password.", color="danger", className="py-1 small mb-0"), \
            no_update
    user, error = auth.authenticate(username, password)
    if error:
        return no_update, dbc.Alert(error, color="danger", className="py-1 small mb-0"), ""
    return "/", no_update, ""


@app.callback(Output("url", "href", allow_duplicate=True), Input("logout", "n_clicks"), prevent_initial_call=True)
def do_logout(_):
    auth.logout()
    return "/"


@app.callback(Output("url", "href", allow_duplicate=True), Input("session-check", "n_intervals"),
              prevent_initial_call=True)
def check_session(_):
    """Sesi habis (tidak aktif 30 menit / akun dinonaktifkan) -> kembali ke halaman masuk."""
    if auth.current_user(touch=False) is None:
        return "/"
    raise PreventUpdate



@app.callback(Output("kpi-cards", "children"), Output("g-role", "figure"), Output("g-tenure", "figure"),
              Output("g-ot", "figure"), Output("g-sat", "figure"), Input("dept", "value"))
def update_kpi(dept):
    user = current_user_or_stop()
    d = filter_dept(hr, dept, user)
    if d.empty:
        return [], *(empty_fig("Tidak ada data dalam cakupan akses Anda") for _ in range(4))
    overall = hr["AttritionFlag"].mean() * 100
    rate = d["AttritionFlag"].mean() * 100
    cards = [dbc.Col(c, md=2, sm=4, xs=6) for c in [
        kpi_card("Jumlah karyawan", f"{len(d):,}".replace(",", ".")),
        kpi_card("Attrition rate", f"{rate:.1f}%", f"perusahaan {overall:.1f}%",
                 COLORS["danger"] if rate > overall else COLORS["primary"]),
        kpi_card("Karyawan lembur", f"{(d['OverTime'] == 'Yes').mean() * 100:.1f}%"),
        kpi_card("Rata-rata masa kerja", f"{d['YearsAtCompany'].mean():.1f} th"),
        kpi_card("Kepuasan kerja rendah", f"{(d['JobSatisfaction'] <= 2).mean() * 100:.1f}%", "skor 1-2"),
        kpi_card("Belum promosi ≥ 5 th", f"{(d['YearsSinceLastPromotion'] >= 5).mean() * 100:.1f}%"),
    ]]

    r = rate_table(d, "JobRole").sort_values("rate")
    f_role = px.bar(r, x="rate", y="JobRole", orientation="h", text=r["rate"].map("{:.1f}%".format),
                    hover_data={"jumlah": True}, title="Attrition per jabatan (garis putus-putus = rata-rata perusahaan)",
                    color_discrete_sequence=[COLORS["primary"]])
    f_role.add_vline(overall, line_dash="dash", line_color="grey")
    f_role.update_layout(xaxis_title="Attrition (%)", yaxis_title="")

    t = rate_table(d, "MasaKerja")
    f_ten = px.bar(t, x="MasaKerja", y="rate", text=t["rate"].map("{:.1f}%".format), hover_data={"jumlah": True},
                   title="Attrition per masa kerja", color_discrete_sequence=[COLORS["primary"]])
    f_ten.update_layout(xaxis_title="", yaxis_title="Attrition (%)")

    g = d.groupby(["OverTime", "JobLevel"])["AttritionFlag"].agg(jumlah="size", rate="mean").reset_index()
    g["rate"] = np.where(g["jumlah"] >= MIN_GROUP, g["rate"] * 100, np.nan)
    piv = g.pivot(index="OverTime", columns="JobLevel", values="rate")
    f_ot = go.Figure(go.Heatmap(z=piv.values, x=[f"Level {c}" for c in piv.columns], y=["Tidak lembur", "Lembur"]
                                if list(piv.index) == ["No", "Yes"] else piv.index, colorscale="Reds",
                                text=np.where(np.isnan(piv.values), "", np.round(piv.values, 1).astype(str)),
                                texttemplate="%{text}%", colorbar=dict(title="%")))
    f_ot.update_layout(title="Attrition: lembur × level jabatan")

    sat_cols = {"JobSatisfaction": "Kepuasan kerja", "EnvironmentSatisfaction": "Lingkungan kerja",
                "JobInvolvement": "Keterlibatan", "WorkLifeBalance": "Work-life balance"}
    s = pd.concat([rate_table(d, c).assign(Indikator=n).rename(columns={c: "Skor"}) for c, n in sat_cols.items()])
    f_sat = px.line(s, x="Skor", y="rate", color="Indikator", markers=True, title="Attrition menurut skor (1 = rendah)")
    f_sat.update_layout(xaxis=dict(dtick=1), yaxis_title="Attrition (%)")

    return cards, *(fig_style(f) for f in [f_role, f_ten, f_ot, f_sat])


@app.callback(Output("risk-cards", "children"), Output("g-shap", "figure"), Output("g-risk-valid", "figure"),
              Input("dept", "value"))
def update_risk(dept):
    user = current_user_or_stop()
    d = filter_dept(risk, dept, user)
    if d.empty:
        return [], empty_fig("Tidak ada data", 360), empty_fig("Tidak ada data", 360)
    counts = d["risk_level"].value_counts()
    cards = [dbc.Col(kpi_card(f"Risiko {lv}", f"{counts.get(lv, 0)}",
                              f"{counts.get(lv, 0) / len(d) * 100:.0f}% karyawan", RISK_COLORS[lv]), md=4)
             for lv in ["Tinggi", "Sedang", "Rendah"]]

    imp = shap_imp[~shap_imp["fitur"].str.startswith(PRIVATE)].head(10).copy()
    imp["Faktor"] = imp["fitur"].map(label)
    f_shap = px.bar(imp.sort_values("mean_abs_shap"), x="mean_abs_shap", y="Faktor", orientation="h",
                    title="Faktor paling berpengaruh pada risiko (SHAP)", color_discrete_sequence=[COLORS["primary"]])
    f_shap.update_layout(xaxis_title="Rata-rata |SHAP|", yaxis_title="")

    v = (d.assign(keluar=d["actual_attrition"].eq("Yes"))
          .groupby("risk_level")["keluar"].agg(jumlah="size", rate="mean").reindex(["Tinggi", "Sedang", "Rendah"])
          .reset_index())
    v["rate"] *= 100
    f_val = px.bar(v, x="risk_level", y="rate", color="risk_level", color_discrete_map=RISK_COLORS,
                   text=v["rate"].map("{:.1f}%".format), hover_data={"jumlah": True},
                   title="Validasi: attrition aktual per tingkat risiko")
    f_val.update_layout(showlegend=False, xaxis_title="Tingkat risiko", yaxis_title="Attrition aktual (%)")

    return cards, fig_style(f_shap, 360), fig_style(f_val, 360)


@app.callback(Output("risk-table", "data"), Output("risk-table", "columns"),
              Input("dept", "value"), Input("risk-level", "value"))
def update_risk_table(dept, levels):
    """Data individu: diperiksa hak aksesnya di server dan setiap pembukaan dicatat."""
    user = current_user_or_stop()
    detail = f"departemen={dept}; tingkat={','.join(levels or []) or '-'}"
    if not access.can(user, "risk_individual"):
        okr_db.log_access(user["username"], user["role"], "risk_individual", detail, granted=False)
        raise PreventUpdate
    d = filter_dept(risk, dept, user)
    t = d[d["risk_level"].isin(levels or [])].sort_values("risk_score", ascending=False)
    okr_db.log_access(user["username"], user["role"], "risk_individual", f"{detail}; {len(t)} baris")
    t = pd.DataFrame({"id": t["emp_id"], "ID": t["emp_id"], "Departemen": t["Department"], "Jabatan": t["JobRole"],
                      "Level": t["JobLevel"], "Skor risiko": (t["risk_score"] * 100).round(1),
                      "Tingkat": t["risk_level"], "Faktor utama": t["Faktor utama"]})
    if plan is not None:
        p = plan.set_index("emp_id").loc[t["id"]]
        t["Tindakan utama"] = p["aksi_utama"].to_numpy()
        t["Potensi turun (poin)"] = ((p["peluang"] - p["peluang_rencana"]) * 100).round(1).to_numpy()
    return t.to_dict("records"), [{"name": c, "id": c} for c in t.columns if c != "id"]


@app.callback(Output("gov-access-log", "data"), Output("gov-access-log", "columns"),
              Input("okr-version", "data"), Input("dept", "value"))
def access_log_table(*_):
    user = current_user_or_stop()
    if not access.can(user, "audit"):
        raise PreventUpdate
    a = okr_db.access_log(200)
    t = pd.DataFrame({"Waktu": a["accessed_at"], "Pengguna": a["username"],
                      "Peran": a["role"].map(lambda r: access.ROLES.get(r, {}).get("nama", r)),
                      "Data": a["resource"].replace({"risk_individual": "Daftar risiko individu", "risk_detail": "Rencana tindakan individu",
                                                 "login": "Masuk",
                                                 "logout": "Keluar"}),
                      "Filter": a["detail"], "Status": a["granted"].map({1: "Diizinkan", 0: "Ditolak"})})
    return t.to_dict("records"), [{"name": c, "id": c} for c in t.columns]


@app.callback(Output("quarter", "options"), Input("okr-version", "data"))
def quarter_options(_):
    return okr_db.quarters()


@app.callback(Output("okr-cards", "children"), Output("g-okr-team", "figure"), Output("g-okr-trend", "figure"),
              Output("okr-table", "data"), Output("okr-table", "columns"),
              Input("dept", "value"), Input("quarter", "value"), Input("okr-version", "data"))
def update_okr(dept, quarter, _):
    user = current_user_or_stop()
    d_all = filter_dept(okr_db.key_results().rename(columns={"department": "Department"}), dept, user)
    d = d_all[d_all["quarter"] == quarter]
    share = d["status"].value_counts(normalize=True) * 100
    cards = [dbc.Col(kpi_card("Rata-rata progres",
                              f"{d['progress_pct'].mean():.0f}%" if d["progress_pct"].notna().any() else "-",
                              f"{len(d)} key result"), md=3)]
    cards += [dbc.Col(kpi_card(s, f"{share.get(s, 0):.0f}%", "dari key result", STATUS_COLORS[s]), md=3)
              for s in ["On Track", "At Risk", "Off Track"]]

    team = d.assign(Tim=d["team"] + " (" + d["Department"].str.replace("Research & Development", "R&D") + ")")
    team = team.groupby(["Tim", "status"]).size().reset_index(name="jumlah")
    f_team = px.bar(team, x="jumlah", y="Tim", color="status", orientation="h", color_discrete_map=STATUS_COLORS,
                    category_orders={"status": ["On Track", "At Risk", "Off Track", "Belum diisi"]},
                    title=f"Status key result per tim — {quarter}")
    f_team.update_layout(xaxis_title="Jumlah key result", yaxis_title="", legend=dict(orientation="h", y=-0.15))

    trend = d_all.groupby(["quarter", "Department"])["progress_pct"].mean().reset_index()
    f_trend = px.line(trend, x="quarter", y="progress_pct", color="Department", markers=True,
                      title="Tren rata-rata progres OKR")
    f_trend.add_hline(70, line_dash="dash", line_color="grey", annotation_text="batas On Track")
    f_trend.update_layout(xaxis_title="", yaxis_title="Progres (%)", legend=dict(orientation="h", y=-0.2))

    t = d[d["status"] != "On Track"].sort_values("progress_pct")
    t = pd.DataFrame({"Departemen": t["Department"], "Tim": t["team"], "Objective": t["objective"],
                      "Key Result": t["key_result"], "Target": t["target"].map("{:g}".format) + " " + t["unit"],
                      "Realisasi": t["actual"].map(lambda v: "-" if pd.isna(v) else f"{v:g}") + " " + t["unit"],
                      "Progres (%)": t["progress_pct"],
                      "Status": t["status"], "PIC": t["owner_emp_id"]})
    return cards, fig_style(f_team, 420), fig_style(f_trend, 420), t.to_dict("records"), \
        [{"name": c, "id": c} for c in t.columns]


okr_manage.register(app, hr)
account_ui.register(app)
if sim is not None:
    retention_ui.register(app, sim, DEPTS[1:])
    action_ui.register(app, hr, risk, rec, plan, filter_dept)

if __name__ == "__main__":
    app.run(debug=True)
