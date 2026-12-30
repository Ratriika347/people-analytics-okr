"""
Jalankan semua query di sql/kpi_queries.sql dan simpan hasilnya ke sql/hasil_query.md.

    python src/05_load_sql.py     # sekali, untuk memuat data karyawan ke database
    python sql/run_queries.py     # semua query
    python sql/run_queries.py 04  # hanya query yang namanya diawali 04
"""
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "okr.db"
SQL = ROOT / "sql" / "kpi_queries.sql"
OUT = ROOT / "sql" / "hasil_query.md"


def parse(text):
    """Pisahkan file menjadi (nama, pertanyaan, sql) berdasarkan baris '-- name:'."""
    blocks = re.split(r"^-- name:\s*", text, flags=re.M)[1:]
    for b in blocks:
        name, body = b.split("\n", 1)
        q = re.search(r"^-- pertanyaan:\s*(.+)$", body, flags=re.M)
        sql = "\n".join(l for l in body.splitlines() if not l.strip().startswith("--")).strip()
        yield name.strip(), q.group(1).strip() if q else "", sql


def md_table(cols, rows):
    fmt = lambda v: "" if v is None else (f"{v:,}" if isinstance(v, int) else str(v))
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)


def main():
    if not DB.exists():
        sys.exit("Database belum ada. Jalankan dulu: python src/05_load_sql.py")
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    out = [f"# Hasil query SQL\n\nDibuat otomatis oleh `sql/run_queries.py` pada {datetime.now():%Y-%m-%d %H:%M}.\n"]
    with sqlite3.connect(DB) as conn:
        for name, question, sql in parse(SQL.read_text(encoding="utf-8")):
            if not name.startswith(only):
                continue
            cur = conn.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
            print(f"{name}: {len(rows)} baris")
            out.append(f"## {name}\n\n**{question}**\n\n```sql\n{sql}\n```\n")
            out.append(md_table(cols, rows) if rows else "_Tidak ada baris._")
            out.append("")
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"tersimpan: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
