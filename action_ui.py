"""Rekomendasi tindakan per karyawan berisiko (khusus peran HR: Admin HR & HR Business Partner).

Pilih satu baris di tabel "Daftar karyawan berisiko" -> muncul rencana tindakan:
tindakan yang paling menurunkan perkiraan peluang keluar, saran praktisnya, dan efek bila dijalankan bersama.
Setiap pembukaan rencana individu dicatat di log akses.
"""
import dash_bootstrap_components as dbc
import pandas as pd
import plotly.express as px
from dash import Input, Output, dcc, html
from dash.exceptions import PreventUpdate

from src import access, auth, okr_db
from src.simulation import ACTIONS

C = {"primary": "#2F5D8A", "ok": "#2E8B57", "danger": "#C0392B", "warn": "#E1A23B"}
PROFILE = [("Department", "Departemen"), ("JobRole", "Jabatan"), ("JobLevel", "Level"),
           ("YearsAtCompany", "Masa kerja (th)"), ("OverTime", "Lembur"), ("BusinessTravel", "Dinas luar"),
           ("JobSatisfaction", "Kepuasan kerja (1-4)"), ("EnvironmentSatisfaction", "Kepuasan lingkungan (1-4)"),
           ("WorkLifeBalance", "Work-life balance (1-4)"), ("JobInvolvement", "Keterlibatan (1-4)"),
           ("YearsSinceLastPromotion", "Tahun sejak promosi"), ("TrainingTimesLastYear", "Pelatihan tahun lalu")]
VALUE_MAP = {"OverTime": {"Yes": "Ya", "No": "Tidak"},
             "BusinessTravel": {"Travel_Frequently": "Sering", "Travel_Rarely": "Kadang", "Non-Travel": "Tidak"}}


def pct(x):
    return f"{x * 100:.0f}%".replace(".", ",")


def section():
    """Bagian di bawah tabel risiko: ringkasan tindakan prioritas + panel rencana individu."""
    return html.Div([
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody(dcc.Graph(id="act-g-summary", config={"displayModeBar": False})),
                             className="shadow-sm h-100"), md=5),
            dbc.Col(dbc.Card(dbc.CardBody(html.Div(id="act-detail", children=html.Div(
                "Pilih satu karyawan di tabel (lingkaran di kiri baris) untuk melihat rencana tindakannya.",
                className="text-muted small"))), className="shadow-sm h-100"), md=7),
        ], className="g-3 mb-3"),
    ])


def _hr_user(detail=None):
    user = auth.current_user()
    if user is None or user["must_change_password"]:
        raise PreventUpdate
    if not access.can(user, "risk_individual"):
        if detail:
            okr_db.log_access(user["username"], user["role"], "risk_detail", detail, granted=False)
        raise PreventUpdate
    return user


def register(app, hr, risk, rec, plan, filter_dept):
    hr_idx = hr.set_index("emp_id")
    plan_idx = plan.set_index("emp_id")
    risk_idx = risk.set_index("emp_id")

    @app.callback(Output("act-g-summary", "figure"), Input("dept", "value"), Input("risk-level", "value"))
    def summary(dept, levels):
        user = _hr_user()
        d = filter_dept(risk, dept, user)
        d = d[d["risk_level"].isin(levels or [])]
        p = plan_idx.loc[d["emp_id"]]
        counts = p["aksi_utama"].value_counts().rename_axis("Tindakan").reset_index(name="Karyawan")
        fig = px.bar(counts.sort_values("Karyawan"), x="Karyawan", y="Tindakan", orientation="h",
                     text="Karyawan", color_discrete_sequence=[C["primary"]],
                     title="Tindakan utama yang disarankan<br><sup>untuk karyawan di daftar</sup>")
        fig.update_layout(template="plotly_white", height=360, margin=dict(l=10, r=10, t=60, b=10),
                          yaxis_title="", xaxis_title="Jumlah karyawan",
                          font=dict(family="Inter, Segoe UI, sans-serif", size=12))
        return fig

    @app.callback(Output("act-detail", "children"), Input("risk-table", "selected_row_ids"),
                  Input("dept", "value"))
    def detail(selected, dept):
        user = _hr_user(detail=(selected or [None])[0])
        if not selected:
            return html.Div("Pilih satu karyawan di tabel (lingkaran di kiri baris) untuk melihat rencana "
                            "tindakannya.", className="text-muted small")
        emp = selected[0]
        # periksa ulang cakupan: ID dari browser tidak dipercaya begitu saja
        if emp not in hr_idx.index or not access.can_access_dept(user, hr_idx.at[emp, "Department"]):
            okr_db.log_access(user["username"], user["role"], "risk_detail", emp, granted=False)
            return dbc.Alert("Karyawan ini di luar cakupan akses Anda.", color="danger", className="small")
        okr_db.log_access(user["username"], user["role"], "risk_detail", emp)

        e, p = hr_idx.loc[emp], plan_idx.loc[emp]
        r = rec[rec["emp_id"] == emp]
        profile = html.Div([
            html.Span([html.Span(f"{label}: ", className="text-muted"),
                       html.Span(str(VALUE_MAP.get(col, {}).get(e[col], e[col])), className="fw-semibold"),
                       html.Span(" · ", className="text-muted")])
            for col, label in PROFILE], className="small mb-3")

        if r.empty:
            actions = [html.Div("Tidak ada tindakan yang menurunkan perkiraan peluang keluar secara berarti. "
                                "Faktor risikonya kemungkinan bukan hal yang bisa diubah perusahaan.",
                                className="small text-muted")]
        else:
            actions = []
            for i, row in enumerate(r.itertuples(), 1):
                a = ACTIONS[row.aksi]
                actions.append(html.Div([
                    html.Div([html.Span(f"{i}. {a['nama']}", className="fw-semibold"),
                              dbc.Badge(f"−{row.turun * 100:.1f} poin".replace(".", ","), color="success",
                                        className="ms-2")]),
                    html.Div(a["saran"], className="small text-muted"),
                ], className="mb-2"))

        color = C["danger"] if p["peluang"] >= 0.5 else C["warn"] if p["peluang"] >= 0.25 else C["ok"]
        return html.Div([
            html.Div([html.H6(f"Rencana tindakan · {emp}", className="mb-0 me-2"),
                      dbc.Badge(risk_idx.at[emp, "risk_level"], color="danger"
                                if risk_idx.at[emp, "risk_level"] == "Tinggi" else "warning")],
                     className="d-flex align-items-center mb-2"),
            profile,
            html.Div([
                html.Span("Perkiraan peluang keluar: ", className="small"),
                html.Span(pct(p["peluang"]), style={"color": color, "fontWeight": 600, "fontSize": "1.2rem"}),
                html.Span(" → ", className="mx-1"),
                html.Span(pct(p["peluang_rencana"]), style={"color": C["ok"], "fontWeight": 600,
                                                            "fontSize": "1.2rem"}),
                html.Span(" jika semua tindakan di bawah dijalankan", className="small text-muted ms-1"),
            ], className="mb-1"),
            html.Div("Angka per tindakan = efek jika dijalankan sendiri. Efek gabungan bisa lebih besar dari "
                     "jumlahnya, karena pada peluang yang sangat tinggi satu perbaikan saja baru sedikit "
                     "menurunkannya.", className="small text-muted mb-3"),
            *actions,
            dbc.Alert("Gunakan sebagai bahan percakapan HR dengan karyawan dan atasannya. Jangan sampaikan skor ke "
                      "karyawan dan jangan dipakai untuk penilaian kinerja atau keputusan pemberhentian.",
                      color="light", className="small border mt-3 mb-0"),
        ])
