"""Tampilan akun: ganti password (modal & wajib ganti saat pertama masuk) dan kelola pengguna (Admin HR)."""
import dash_bootstrap_components as dbc
from dash import Input, Output, State, dash_table, dcc, html, no_update
from dash.exceptions import PreventUpdate

from src import access, auth

TABLE_STYLE = dict(style_table={"overflowX": "auto"},
                   style_cell={"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
                               "whiteSpace": "normal", "height": "auto"},
                   style_header={"fontWeight": 600, "backgroundColor": "#F1F4F8"})
ROLE_OPTIONS = [{"label": r["nama"], "value": k} for k, r in access.ROLES.items()]


def _alert(ok, children):
    return dbc.Alert(children, color="success" if ok else "danger", className="py-1 px-2 small mb-0")


def _password_fields():
    return [
        dbc.Label("Password lama", className="small mb-1"),
        dbc.Input(id="pw-old", type="password", className="mb-2", autoComplete="current-password"),
        dbc.Label("Password baru", className="small mb-1"),
        dbc.Input(id="pw-new", type="password", className="mb-2", autoComplete="new-password"),
        dbc.Label("Ulangi password baru", className="small mb-1"),
        dbc.Input(id="pw-confirm", type="password", className="mb-2", autoComplete="new-password"),
        html.Div(f"Minimal {auth.MIN_PASSWORD} karakter, berisi huruf dan angka, tidak memuat username.",
                 className="text-muted small mb-2"),
        dbc.Button("Simpan password", id="pw-save", color="primary", size="sm"),
        html.Div(id="pw-msg", className="mt-2"),
    ]


def change_password_modal():
    return dbc.Modal([dbc.ModalHeader(dbc.ModalTitle("Ganti password")), dbc.ModalBody(_password_fields())],
                     id="pw-modal", is_open=False)


def force_change_page(user):
    return dbc.Container([
        dbc.Row(dbc.Col(dbc.Card(dbc.CardBody([
            html.H5("Ganti password sementara", className="mb-1"),
            html.Div(f"Halo {user['nama']}. Akun Anda memakai password sementara dari Admin HR. "
                     "Ganti dulu sebelum melanjutkan.", className="text-muted small mb-3"),
            *_password_fields(),
            html.Hr(),
            dbc.Button("Keluar", id="logout", size="sm", color="secondary", outline=True),
        ]), className="shadow-sm"), md=6, lg=4), justify="center", className="mt-5"),
        dcc.Location(id="url", refresh=True),
    ], fluid=True, style={"backgroundColor": "#FAFBFC", "minHeight": "100vh"})


def user_admin_card(departments):
    create = dbc.Card(dbc.CardBody([
        html.H6("Tambah pengguna", className="mb-1"),
        html.Div("Akun harus terhubung ke karyawan aktif yang memenuhi syarat peran. Password sementara "
                 "ditampilkan sekali dan wajib diganti saat pertama masuk.", className="text-muted small mb-2"),
        dbc.Row([
            dbc.Col([dbc.Label("Peran", className="small mb-1"),
                     dcc.Dropdown(ROLE_OPTIONS, "manager", id="u-role", clearable=False)], md=6),
            dbc.Col([dbc.Label("Karyawan (dari data HR)", className="small mb-1"),
                     dcc.Dropdown(id="u-emp", placeholder="Pilih karyawan")], md=6),
        ], className="mb-2"),
        html.Div(id="u-rule", className="text-muted small mb-2"),
        dbc.Row([
            dbc.Col([dbc.Label("Username", className="small mb-1"),
                     dbc.Input(id="u-username", placeholder="mis. budi.mgr")], md=6),
            dbc.Col([dbc.Label("Nama tampilan", className="small mb-1"),
                     dbc.Input(id="u-name", placeholder="mis. Budi")], md=6),
        ], className="mb-2"),
        dbc.Label("Departemen yang dilayani (khusus HR Business Partner)", className="small mb-1"),
        dcc.Dropdown(departments, [], id="u-scope", multi=True, className="mb-2"),
        dbc.Button("Buat akun", id="u-create", color="primary", size="sm"),
        html.Div(id="u-create-msg", className="mt-2"),
    ]), className="shadow-sm h-100")

    users = dbc.Card(dbc.CardBody([
        html.H6("Daftar pengguna", className="mb-1"),
        html.Div("Departemen dan jabatan dibaca langsung dari data HR. Akun demo dikunci agar tetap bisa dipakai "
                 "pengunjung.", className="text-muted small mb-2"),
        dash_table.DataTable(id="u-table", row_selectable="single", page_size=8, **TABLE_STYLE,
                             style_data_conditional=[
                                 {"if": {"filter_query": '{Status} != "Aktif"', "column_id": "Status"},
                                  "color": "#C0392B", "fontWeight": 600}]),
        html.Div([
            dbc.Button("Reset password", id="u-reset", size="sm", color="warning", className="me-2"),
            dbc.Button("Aktifkan / nonaktifkan", id="u-toggle", size="sm", color="secondary", outline=True),
        ], className="mt-2"),
        html.Div(id="u-action-msg", className="mt-2"),
    ]), className="shadow-sm h-100")

    return html.Div([
        dbc.Row([dbc.Col(users, md=7), dbc.Col(create, md=5)], className="g-3 mb-3"),
        dcc.Store(id="u-version", data=0),
    ])


def _admin():
    user = auth.current_user()
    if user is None or not access.can(user, "audit"):
        raise PreventUpdate
    return user


def _status(r):
    if not r["karyawan_aktif"]:
        return "Karyawan keluar"
    if not r["is_active"]:
        return "Nonaktif"
    if r["terkunci"]:
        return "Terkunci"
    if r["must_change_password"]:
        return "Menunggu ganti password"
    return "Aktif"


def register(app):
    # ---------------------------------------------------------- ganti password
    @app.callback(Output("pw-modal", "is_open"), Input("pw-open", "n_clicks"), prevent_initial_call=True)
    def open_modal(_):
        return True

    @app.callback(Output("pw-msg", "children"), Output("url", "href", allow_duplicate=True),
                  Output("pw-old", "value"), Output("pw-new", "value"), Output("pw-confirm", "value"),
                  Input("pw-save", "n_clicks"),
                  State("pw-old", "value"), State("pw-new", "value"), State("pw-confirm", "value"),
                  prevent_initial_call=True)
    def save_password(_, old, new, confirm):
        user = auth.current_user()
        if user is None:
            return no_update, "/", "", "", ""
        try:
            auth.change_password(user["username"], old, new, confirm)
        except ValueError as e:
            return _alert(False, str(e)), no_update, no_update, no_update, no_update
        if user["must_change_password"]:
            return no_update, "/", "", "", ""  # lanjut ke dashboard
        return _alert(True, "Password berhasil diganti."), no_update, "", "", ""

    # ---------------------------------------------------------- kelola pengguna (Admin HR)
    @app.callback(Output("u-emp", "options"), Output("u-emp", "value"), Output("u-rule", "children"),
                  Output("u-scope", "disabled"),
                  Input("u-role", "value"), Input("u-version", "data"))
    def employee_options(role, _):
        _admin()
        e = auth.eligible_employees(role)
        opts = [{"label": f"{r.emp_id} · {r.JobRole} · {r.Department} · L{r.JobLevel}", "value": r.emp_id}
                for r in e.itertuples()]
        rule = f"Syarat peran: {auth.ROLE_RULES[role][0]}. {len(opts)} karyawan memenuhi syarat dan belum punya akun."
        return opts, None, rule, role != "hrbp"

    @app.callback(Output("u-table", "data"), Output("u-table", "columns"), Output("u-table", "selected_rows"),
                  Input("u-version", "data"), Input("okr-version", "data"))
    def users_table(*_):
        _admin()
        u = auth.list_users()
        rows = [{"Username": r["username"], "Nama": r["display_name"], "ID karyawan": r["emp_id"],
                 "Jabatan (HR)": f"{r['JobRole']} · L{r['JobLevel']}" if r["JobRole"] else "-",
                 "Departemen (HR)": r["Department"] or "-",
                 "Peran": access.ROLES[r["role"]]["nama"],
                 "Cakupan": "Semua" if r["depts"] == access.ALL else ", ".join(r["depts"]) or "-",
                 "Status": _status(r), "Demo": "Ya" if r["is_demo"] else "",
                 "Login terakhir": r["last_login_at"] or "-"} for r in u.to_dict("records")]
        cols = [{"name": c, "id": c} for c in (rows[0] if rows else ["Username"])]
        return rows, cols, []

    @app.callback(Output("u-create-msg", "children"), Output("u-version", "data", allow_duplicate=True),
                  Input("u-create", "n_clicks"),
                  State("u-username", "value"), State("u-name", "value"), State("u-emp", "value"),
                  State("u-role", "value"), State("u-scope", "value"), State("u-version", "data"),
                  prevent_initial_call=True)
    def create_user(_, username, name, emp_id, role, scope, version):
        admin = _admin()
        try:
            temp = auth.create_user(admin, username, name, emp_id, role, scope)
        except ValueError as e:
            return _alert(False, str(e)), no_update
        return _alert(True, [f"Akun {username.strip().lower()} dibuat. Password sementara: ",
                             html.Code(temp, className="fs-6"),
                             html.Div("Berikan ke pengguna lewat saluran aman. Password ini tidak ditampilkan lagi.",
                                      className="small")]), (version or 0) + 1

    @app.callback(Output("u-action-msg", "children"), Output("u-version", "data", allow_duplicate=True),
                  Input("u-reset", "n_clicks"), Input("u-toggle", "n_clicks"),
                  State("u-table", "data"), State("u-table", "selected_rows"), State("u-version", "data"),
                  prevent_initial_call=True)
    def user_action(n_reset, n_toggle, rows, selected, version):
        from dash import ctx
        admin = _admin()
        if not selected:
            return _alert(False, "Pilih satu pengguna di tabel terlebih dahulu."), no_update
        username = rows[selected[0]]["Username"]
        try:
            if ctx.triggered_id == "u-reset":
                temp = auth.reset_password(admin, username)
                msg = [f"Password {username} direset. Password sementara: ", html.Code(temp, className="fs-6")]
            else:
                active = rows[selected[0]]["Status"] == "Nonaktif"
                auth.set_active(admin, username, active)
                msg = f"Akun {username} {'diaktifkan' if active else 'dinonaktifkan'}."
        except ValueError as e:
            return _alert(False, str(e)), no_update
        return _alert(True, msg), (version or 0) + 1
