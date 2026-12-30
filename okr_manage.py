"""Tab "Kelola OKR": membuat objective & key result, update realisasi, dan riwayat perubahan.

Hak akses (src/access.py) diperiksa ulang di server pada setiap simpan:
pengguna harus punya kemampuan edit_okr dan departemen yang diubah harus dalam cakupannya.
Nama pengguna di audit log diambil dari sesi login, bukan dari isian bebas.
"""
import dash_bootstrap_components as dbc
import pandas as pd
from dash import Input, Output, State, dash_table, dcc, html, no_update
from dash.exceptions import PreventUpdate

from src import access, okr_db

QUARTER_CHOICES = [f"{y}-Q{q}" for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)]
CELL = {"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
        "whiteSpace": "normal", "height": "auto"}
HEADER = {"fontWeight": 600, "backgroundColor": "#F1F4F8"}


def _card(title, body, subtitle=None):
    head = [html.H6(title, className="mb-1")]
    if subtitle:
        head.append(html.Div(subtitle, className="text-muted small mb-2"))
    return dbc.Card(dbc.CardBody(head + body), className="shadow-sm h-100")


def _field(label, component):
    return html.Div([dbc.Label(label, className="small mb-1"), component], className="mb-2")


def layout(departments, user):
    scope = dbc.Card(dbc.CardBody(dbc.Row([
        dbc.Col(_field("Pengguna (dicatat di riwayat)",
                       dbc.Input(value=f"{user['username']} · {access.role_name(user)}", disabled=True)), md=3),
        dbc.Col(_field("Kuartal", dcc.Dropdown(QUARTER_CHOICES, "2027-Q1", id="m-quarter", clearable=False)), md=2),
        dbc.Col(_field("Departemen", dcc.Dropdown(departments, departments[0], id="m-dept", clearable=False)), md=3),
        dbc.Col(_field("Tim", dcc.Dropdown(id="m-team", clearable=False)), md=4),
    ])), className="shadow-sm mb-3")

    add_obj = _card("1. Tambah objective", [
        _field("Judul objective", dbc.Input(id="m-obj-title", placeholder="mis. Meningkatkan retensi karyawan baru")),
        _field("Penanggung jawab (PIC)", dcc.Dropdown(id="m-obj-owner", placeholder="Pilih ID karyawan")),
        dbc.Button("Simpan objective", id="m-obj-save", color="primary", size="sm"),
        html.Div(id="m-obj-msg", className="mt-2"),
    ], "Tujuan kualitatif untuk tim dan kuartal yang dipilih di atas.")

    add_kr = _card("2. Tambah key result", [
        _field("Objective", dcc.Dropdown(id="m-kr-obj", placeholder="Pilih objective")),
        _field("Judul key result", dbc.Input(id="m-kr-title", placeholder="mis. Turnover karyawan < 1 tahun")),
        dbc.Row([
            dbc.Col(_field("Satuan", dbc.Input(id="m-kr-unit", placeholder="%, jam, outlet"))),
            dbc.Col(_field("Arah", dbc.RadioItems(id="m-kr-dir", value="up", inline=True,
                                                  options=[{"label": "Naik", "value": "up"},
                                                           {"label": "Turun", "value": "down"}]))),
        ]),
        dbc.Row([
            dbc.Col(_field("Baseline", dbc.Input(id="m-kr-base", type="number"))),
            dbc.Col(_field("Target", dbc.Input(id="m-kr-target", type="number"))),
        ]),
        dbc.Button("Simpan key result", id="m-kr-save", color="primary", size="sm"),
        html.Div(id="m-kr-msg", className="mt-2"),
    ], "Hasil terukur; arah 'Turun' untuk metrik yang makin kecil makin baik.")

    update = dbc.Card(dbc.CardBody([
        html.H6("3. Update realisasi", className="mb-1"),
        html.Div("Klik sel di kolom Realisasi, ketik angka baru, lalu tekan Simpan. Progres dan status dihitung "
                 "otomatis.", className="text-muted small mb-2"),
        dash_table.DataTable(
            id="m-kr-table", editable=True, page_size=8, style_table={"overflowX": "auto"},
            style_cell=CELL, style_header=HEADER,
            style_data_conditional=[
                {"if": {"column_id": "Realisasi"}, "backgroundColor": "#FFF8E1", "fontWeight": 600},
                {"if": {"filter_query": '{Status} = "Off Track"', "column_id": "Status"}, "color": "#C0392B"},
                {"if": {"filter_query": '{Status} = "At Risk"', "column_id": "Status"}, "color": "#E1A23B"},
                {"if": {"filter_query": '{Status} = "On Track"', "column_id": "Status"}, "color": "#2E8B57"},
            ],
        ),
        dbc.Button("Simpan realisasi", id="m-act-save", color="success", size="sm", className="mt-2"),
        html.Div(id="m-act-msg", className="mt-2"),
    ]), className="shadow-sm mb-3")

    audit_scope = ("Semua pengguna" if access.can(user, "audit")
                   else "Hanya perubahan Anda sendiri; riwayat lengkap dapat dilihat Admin HR")
    audit = dbc.Card(dbc.CardBody([
        html.H6("Riwayat perubahan (audit log)", className="mb-1"),
        html.Div(f"Setiap perubahan tercatat: siapa, kapan, nilai lama, dan nilai baru. {audit_scope}.",
                 className="text-muted small mb-2"),
        dash_table.DataTable(id="m-audit", page_size=8, style_table={"overflowX": "auto"},
                             style_cell=CELL, style_header=HEADER),
    ]), className="shadow-sm mb-3")

    return html.Div([
        dbc.Alert("Prototipe aplikasi pengelolaan OKR. Data tersimpan di database SQLite (data/okr.db).",
                  color="light", className="small border"),
        scope,
        dbc.Row([dbc.Col(add_obj, md=5), dbc.Col(add_kr, md=7)], className="g-3 mb-3"),
        update,
        audit,
    ])


def _msg(ok, text):
    return dbc.Alert(text, color="success" if ok else "danger", className="py-1 px-2 small mb-0",
                     duration=6000 if ok else None)


def _editor(dept=None):
    """Pengguna yang sedang login, hanya bila boleh mengubah OKR (dan departemen dalam cakupannya)."""
    user = access.current_user()
    if user is None or not access.can(user, "edit_okr"):
        raise PreventUpdate
    if dept is not None and not access.can_access_dept(user, dept):
        raise PermissionError(f"Anda tidak berhak mengubah OKR departemen {dept}.")
    return user


def register(app, hr: pd.DataFrame):
    @app.callback(Output("m-team", "options"), Output("m-team", "value"), Input("m-dept", "value"))
    def team_options(dept):
        try:
            _editor(dept)
        except PermissionError:
            return [], None
        teams = sorted(hr.loc[hr["Department"] == dept, "JobRole"].unique())
        return teams, teams[0] if teams else None

    @app.callback(Output("m-obj-owner", "options"), Input("m-dept", "value"), Input("m-team", "value"))
    def owner_options(dept, team):
        try:
            _editor(dept)
        except PermissionError:
            return []
        d = hr[(hr["Department"] == dept) & (hr["JobRole"] == team)]
        d = d[d["JobLevel"] >= 2] if (d["JobLevel"] >= 2).any() else d
        return [{"label": f"{r.emp_id} (level {r.JobLevel})", "value": r.emp_id}
                for r in d.sort_values("JobLevel", ascending=False).itertuples()]

    @app.callback(Output("m-kr-obj", "options"),
                  Input("m-quarter", "value"), Input("m-dept", "value"), Input("m-team", "value"),
                  Input("okr-version", "data"))
    def objective_options(q, dept, team, _):
        try:
            _editor(dept)
        except PermissionError:
            return []
        o = okr_db.objectives(q, dept, team)
        return [{"label": r.title, "value": r.id} for r in o.itertuples()]

    @app.callback(Output("m-obj-msg", "children"), Output("okr-version", "data", allow_duplicate=True),
                  Output("m-obj-title", "value"),
                  Input("m-obj-save", "n_clicks"),
                  State("m-quarter", "value"), State("m-dept", "value"), State("m-team", "value"),
                  State("m-obj-title", "value"), State("m-obj-owner", "value"),
                  State("okr-version", "data"), prevent_initial_call=True)
    def save_objective(_, q, dept, team, title, owner, version):
        try:
            user = _editor(dept)
            if team not in set(hr.loc[hr["Department"] == dept, "JobRole"]):
                raise ValueError("Tim tidak termasuk departemen yang dipilih.")
            okr_db.add_objective(q, dept, team, title, owner, user["username"])
        except (ValueError, PermissionError) as e:
            return _msg(False, str(e)), no_update, no_update
        return _msg(True, f"Objective disimpan untuk {team} ({q})."), (version or 0) + 1, ""

    @app.callback(Output("m-kr-msg", "children"), Output("okr-version", "data", allow_duplicate=True),
                  Output("m-kr-title", "value"),
                  Input("m-kr-save", "n_clicks"),
                  State("m-kr-obj", "value"), State("m-kr-title", "value"), State("m-kr-unit", "value"),
                  State("m-kr-dir", "value"), State("m-kr-base", "value"), State("m-kr-target", "value"),
                  State("okr-version", "data"), prevent_initial_call=True)
    def save_kr(_, obj, title, unit, direction, base, target, version):
        try:
            dept = okr_db.objective_department(obj) if obj else None
            user = _editor(dept)
            okr_db.add_key_result(obj, title, unit, direction, base, target, user["username"])
        except (ValueError, PermissionError) as e:
            return _msg(False, str(e)), no_update, no_update
        return _msg(True, "Key result disimpan."), (version or 0) + 1, ""

    @app.callback(Output("m-kr-table", "data"), Output("m-kr-table", "columns"),
                  Input("m-quarter", "value"), Input("m-dept", "value"), Input("m-team", "value"),
                  Input("okr-version", "data"))
    def kr_table(q, dept, team, _):
        try:
            _editor(dept)
        except PermissionError:
            return [], []
        k = okr_db.key_results(q, dept, team)
        t = pd.DataFrame({"ID": k["kr_id"], "Objective": k["objective"], "Key Result": k["key_result"],
                          "Arah": k["direction"].map({"up": "Naik", "down": "Turun"}),
                          "Baseline": k["baseline"], "Target": k["target"], "Satuan": k["unit"],
                          "Realisasi": k["actual"], "Progres (%)": k["progress_pct"], "Status": k["status"]})
        cols = [{"name": c, "id": c, "editable": c == "Realisasi",
                 **({"type": "numeric"} if c in ("Baseline", "Target", "Realisasi", "Progres (%)") else {})}
                for c in t.columns]
        return t.to_dict("records"), cols

    @app.callback(Output("m-act-msg", "children"), Output("okr-version", "data", allow_duplicate=True),
                  Input("m-act-save", "n_clicks"),
                  State("m-kr-table", "data"), State("okr-version", "data"),
                  prevent_initial_call=True)
    def save_actuals(_, rows, version):
        changes = {int(r["ID"]): r["Realisasi"] for r in (rows or [])}
        try:
            user = _editor()
            for kr_id, dept in okr_db.kr_departments(changes).items():
                if not access.can_access_dept(user, dept):
                    raise PermissionError(f"KR #{kr_id} milik departemen {dept}, di luar cakupan Anda.")
            n = okr_db.update_actuals(changes, user["username"])
        except (ValueError, PermissionError) as e:
            return _msg(False, str(e)), no_update
        if n == 0:
            return _msg(False, "Tidak ada realisasi yang berubah."), no_update
        return _msg(True, f"{n} realisasi diperbarui."), (version or 0) + 1

    @app.callback(Output("m-audit", "data"), Output("m-audit", "columns"), Input("okr-version", "data"))
    def audit_table(_):
        user = _editor()
        a = okr_db.audit_log()
        if not access.can(user, "audit"):
            a = a[a["changed_by"] == user["username"]]
        t = pd.DataFrame({"Waktu": a["changed_at"], "Pengguna": a["changed_by"], "Aksi": a["action"],
                          "Entitas": a["entity"] + " #" + a["entity_id"].astype(str), "Kolom": a["field"],
                          "Nilai lama": a["old_value"], "Nilai baru": a["new_value"]})
        return t.to_dict("records"), [{"name": c, "id": c} for c in t.columns]
