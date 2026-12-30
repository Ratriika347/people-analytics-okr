"""Tab "Simulasi Retensi": what-if program retensi -> karyawan dipertahankan dan nilai rupiahnya.
Khusus Admin HR dan Direksi (kemampuan "simulation"), karena menyangkut keputusan anggaran."""
import dash_bootstrap_components as dbc
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, dash_table, dcc, html
from dash.exceptions import PreventUpdate

from src import access, auth
from src.simulation import HIGH_RISK, LEVEL_OPTIONS, PROGRAMS, TARGET_OPTIONS

C = {"primary": "#2F5D8A", "light": "#A9C1D9", "ok": "#2E8B57", "danger": "#C0392B", "muted": "#6C757D"}
CELL = {"fontFamily": "Inter, Segoe UI, sans-serif", "fontSize": 13, "textAlign": "left",
        "whiteSpace": "normal", "height": "auto"}


def rp(x):
    """Rupiah dalam juta -> teks singkat: Rp 890 jt / Rp 1,25 M."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "-"
    sign = "−" if x < 0 else ""
    x = abs(x)
    text = f"Rp {x / 1000:,.2f} M" if x >= 1000 else f"Rp {x:,.0f} jt"
    return sign + text.replace(",", "_").replace(".", ",").replace("_", ".")


def num(x, d=0):
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _card(title, value, note="", color=C["primary"]):
    return dbc.Card(dbc.CardBody([
        html.Div(title, className="text-muted small"),
        html.Div(value, style={"fontSize": "1.45rem", "fontWeight": 600, "color": color}),
        html.Div(note, className="text-muted", style={"fontSize": "0.75rem"}),
    ]), className="shadow-sm h-100")


def layout():
    program_inputs = []
    for key, p in PROGRAMS.items():
        program_inputs.append(html.Div([
            dbc.Checkbox(id=f"sim-on-{key}", label=p["nama"], value=key == "lembur", className="fw-semibold"),
            html.Div(p["uraian"], className="text-muted small ms-4 mb-1"),
            dbc.InputGroup([dbc.InputGroupText("Biaya/peserta/tahun", className="small"),
                            dbc.Input(id=f"sim-cost-{key}", type="number", min=0, step=0.5, value=p["biaya"]),
                            dbc.InputGroupText("Rp jt", className="small")], size="sm", className="ms-4 mb-3",
                           style={"maxWidth": "330px"}),
        ]))

    controls = dbc.Card(dbc.CardBody([
        html.H6("1. Pilih program", className="mb-2"),
        *program_inputs,
        html.Div([dbc.Label("Level peserta program lembur", className="small mb-1"),
                  dcc.Dropdown([{"label": v, "value": k} for k, v in LEVEL_OPTIONS.items()], "all",
                               id="sim-level", clearable=False)], className="mb-3"),
        html.H6("2. Sasaran & cakupan", className="mb-2"),
        dbc.RadioItems(id="sim-target", value="all", className="small mb-2",
                       options=[{"label": v, "value": k} for k, v in TARGET_OPTIONS.items()]),
        dbc.Label("Cakupan pelaksanaan (porsi calon peserta yang benar-benar dijangkau)", className="small mb-1"),
        dcc.Slider(id="sim-coverage", min=10, max=100, step=10, value=80,
                   marks={v: f"{v}%" for v in (10, 30, 50, 70, 100)}),
        html.H6("3. Asumsi biaya", className="mt-3 mb-2"),
        dbc.InputGroup([dbc.InputGroupText("Biaya mengganti 1 karyawan keluar", className="small"),
                        dbc.Input(id="sim-replace", type="number", min=0, step=5, value=40),
                        dbc.InputGroupText("Rp jt", className="small")], size="sm"),
        html.Div("Rekrutmen, orientasi, pelatihan, dan produktivitas yang hilang selama posisi kosong. "
                 "Sesuaikan dengan data perusahaan.", className="text-muted small mt-1"),
    ]), className="shadow-sm")

    results = html.Div([
        dbc.Row(id="sim-cards", className="g-2 mb-3"),
        dbc.Alert(id="sim-summary", color="light", className="border small mb-3"),
        dbc.Card(dbc.CardBody(dcc.Graph(id="sim-g-program", config={"displayModeBar": False})),
                 className="shadow-sm mb-3"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody(dcc.Graph(id="sim-g-dept", config={"displayModeBar": False})),
                             className="shadow-sm h-100"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody(dcc.Graph(id="sim-g-risk", config={"displayModeBar": False})),
                             className="shadow-sm h-100"), md=6),
        ], className="g-3 mb-3"),
        dbc.Card(dbc.CardBody([
            html.H6("Rincian per program (jika dijalankan sendiri-sendiri)", className="mb-2"),
            dash_table.DataTable(id="sim-table", style_table={"overflowX": "auto"}, style_cell=CELL,
                                 style_header={"fontWeight": 600, "backgroundColor": "#F1F4F8"},
                                 style_data_conditional=[
                                     {"if": {"filter_query": "{_bersih} < 0", "column_id": "Hasil bersih"},
                                      "color": C["danger"], "fontWeight": 600},
                                     {"if": {"filter_query": "{_bersih} >= 0", "column_id": "Hasil bersih"},
                                      "color": C["ok"], "fontWeight": 600}]),
        ]), className="shadow-sm"),
    ])

    method = dbc.Card(dbc.CardBody([
        html.H6("Cara membaca & batasan", className="mb-2"),
        html.Ul([
            html.Li("Model attrition menghitung peluang keluar tiap karyawan. Data peserta diubah sesuai program, "
                    "lalu peluangnya dihitung ulang. Selisihnya = perkiraan karyawan yang dipertahankan."),
            html.Li("Peluang model sudah dikalibrasi sehingga total prediksi sama dengan jumlah karyawan yang "
                    "benar-benar keluar di data (237 orang dari 1.470)."),
            html.Li("Jika beberapa program dipilih, efek gabungan dihitung bersamaan (tidak sekadar dijumlah), "
                    "karena satu karyawan bisa ikut lebih dari satu program."),
            html.Li("Model belajar dari pola (korelasi), bukan sebab-akibat. Gunakan hasil ini untuk memilih program "
                    "yang layak diuji coba di satu departemen, lalu ukur hasil nyatanya sebelum diperluas."),
        ], className="small mb-0"),
    ]), className="shadow-sm mt-3")

    return html.Div([
        dbc.Alert("Uji program retensi sebelum dijalankan: berapa karyawan yang bisa dipertahankan, dan apakah "
                  "penghematannya sepadan dengan biaya. Angka per periode data (populasi 1.470 karyawan).",
                  color="info", className="small"),
        dbc.Row([dbc.Col([controls, method], lg=4), dbc.Col(results, lg=8)], className="g-3 mb-3"),
    ])


def _style(fig, height=320):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=10, r=10, t=45, b=10),
                      font=dict(family="Inter, Segoe UI, sans-serif", size=12), title_font_size=14,
                      legend_title_text="")
    return fig


def register(app, sim, all_depts):
    keys = list(PROGRAMS)

    @app.callback(Output("sim-cards", "children"), Output("sim-summary", "children"),
                  Output("sim-g-program", "figure"), Output("sim-g-dept", "figure"), Output("sim-g-risk", "figure"),
                  Output("sim-table", "data"), Output("sim-table", "columns"),
                  Input("dept", "value"), Input("sim-level", "value"), Input("sim-target", "value"),
                  Input("sim-coverage", "value"), Input("sim-replace", "value"),
                  *[Input(f"sim-on-{k}", "value") for k in keys],
                  *[Input(f"sim-cost-{k}", "value") for k in keys])
    def update(dept, level, target, coverage, replace_cost, *rest):
        user = auth.current_user()
        if user is None or not access.can(user, "simulation"):
            raise PreventUpdate
        on, cost_vals = rest[:len(keys)], rest[len(keys):]
        programs = [k for k, v in zip(keys, on) if v]
        costs = {k: float(c or 0) for k, c in zip(keys, cost_vals)}
        replace_cost = float(replace_cost or 0)
        depts = access.allowed_depts(user, all_depts)
        if dept in depts:
            depts = [dept]

        if not programs:
            empty = _style(go.Figure().add_annotation(text="Pilih minimal satu program", showarrow=False))
            return [], "Pilih minimal satu program di panel kiri.", empty, empty, empty, [], []

        r = sim.run(programs, coverage=(coverage or 0) / 100, level=level, replace_cost=replace_cost,
                    costs=costs, depts=depts, target=target)
        net_color = C["ok"] if r["bersih"] >= 0 else C["danger"]
        roi = r["bersih"] / r["biaya"] * 100 if r["biaya"] else np.nan
        cards = [dbc.Col(c, md=4, lg=True) for c in [
            _card("Perkiraan karyawan keluar", f"{num(r['keluar_sebelum'])} → {num(r['keluar_sesudah'])}",
                  f"dari {num(r['headcount'])} karyawan"),
            _card("Karyawan dipertahankan", num(r["dipertahankan"], 1),
                  f"{num(r['peserta_unik'])} peserta program", C["ok"]),
            _card("Biaya program / tahun", rp(r["biaya"])),
            _card("Penghematan biaya ganti", rp(r["penghematan"]), f"@ {rp(replace_cost)} per orang"),
            _card("Hasil bersih", rp(r["bersih"]), "ROI " + ("-" if np.isnan(roi) else f"{num(roi)}%"), net_color),
        ]]

        pp = r["per_program"].copy()
        best = pp.dropna(subset=["biaya_per_orang"]).sort_values("biaya_per_orang")
        lines = []
        if len(best):
            b = best.iloc[0]
            lines.append(html.Div([html.B(f"Paling efisien: {b['Program']}"),
                                   f", sekitar {rp(b['biaya_per_orang'])} per karyawan yang dipertahankan "
                                   f"(biaya mengganti: {rp(replace_cost)})."]))
        verdict = ("Penghematan lebih besar dari biaya, jadi skenario ini layak diuji coba."
                   if r["bersih"] >= 0 else
                   "Biaya lebih besar dari penghematan. Coba persempit sasaran (mis. hanya yang berisiko tinggi) "
                   "atau pilih program yang lebih murah per orang.")
        lines.append(html.Div(verdict))
        if target == "all":
            lines.append(html.Div(f"Tip: bandingkan dengan sasaran \"hanya yang berisiko tinggi\" (peluang keluar "
                                  f"> {HIGH_RISK:.0%}). Program yang tepat sasaran biasanya jauh lebih hemat.",
                                  className="text-muted"))

        # grafik 1: nilai bersih per program
        pp = pp.sort_values("bersih")
        f_prog = go.Figure(go.Bar(
            x=pp["bersih"], y=pp["Program"], orientation="h",
            marker_color=[C["ok"] if v >= 0 else C["danger"] for v in pp["bersih"]],
            text=[f"{rp(v)} · {num(s, 1)} org" for v, s in zip(pp["bersih"], pp["dipertahankan"])],
            textposition="auto", hovertemplate="%{y}<br>Hasil bersih: %{text}<extra></extra>"))
        f_prog.add_vline(0, line_color="grey")
        f_prog.update_layout(title="Hasil bersih per program (penghematan − biaya)", xaxis_title="Rp juta",
                             yaxis_title="")

        # grafik 2: sebelum vs sesudah per departemen
        d = r["by_dept"].melt(id_vars="Department", var_name="Kondisi", value_name="keluar")
        d["Kondisi"] = d["Kondisi"].map({"sebelum": "Tanpa program", "sesudah": "Dengan program"})
        d["Department"] = d["Department"].replace({"Research & Development": "R&D", "Human Resources": "HR"})
        f_dept = px.bar(d, x="Department", y="keluar", color="Kondisi", barmode="group",
                        text=d["keluar"].map(lambda v: num(v)),
                        color_discrete_map={"Tanpa program": C["light"], "Dengan program": C["primary"]},
                        title="Perkiraan karyawan keluar per departemen")
        f_dept.update_layout(xaxis_title="", yaxis_title="Orang", legend=dict(orientation="h", y=-0.2))

        # grafik 3: dari kelompok risiko mana karyawan yang dipertahankan
        k = r["by_risk"]
        f_risk = px.bar(k, x="Kelompok risiko", y="dipertahankan", text=k["dipertahankan"].map(lambda v: num(v, 1)),
                        color="Kelompok risiko", title="Karyawan dipertahankan menurut kelompok risiko",
                        color_discrete_sequence=["#2E8B57", "#E1A23B", "#C0392B"])
        f_risk.update_layout(showlegend=False, xaxis_title="", yaxis_title="Orang")

        t = r["per_program"]
        table = pd.DataFrame({
            "Program": t["Program"], "Calon peserta": t["calon_peserta"].map(num),
            "Peserta": t["peserta"].map(num), "Dipertahankan": t["dipertahankan"].map(lambda v: num(v, 1)),
            "Biaya": t["biaya"].map(rp), "Penghematan": t["penghematan"].map(rp),
            "Hasil bersih": t["bersih"].map(rp), "Biaya per orang dipertahankan": t["biaya_per_orang"].map(rp),
            "_bersih": t["bersih"]})
        cols = [{"name": c, "id": c} for c in table.columns if c != "_bersih"]
        return (cards, lines, _style(f_prog, 300), _style(f_dept, 340), _style(f_risk, 340),
                table.to_dict("records"), cols)
