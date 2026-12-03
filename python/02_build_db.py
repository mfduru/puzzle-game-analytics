"""
02 · Run sql/01_build.sql into data/processed/puzzle.duckdb and export the tables R needs.
"""
import os
import re

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
DB = os.path.join("data", "processed", "puzzle.duckdb")
os.makedirs(os.path.dirname(DB), exist_ok=True)

sql = open(os.path.join("sql", "01_build.sql"), encoding="utf-8").read()
statements = [s for s in re.split(r";\s*\n", sql) if "CREATE" in s]

con = duckdb.connect(DB)
for stmt in statements:
    needs_reviews = "appstore/" in stmt
    src = re.search(r"'(data/raw/[^']+)'", stmt)
    if needs_reviews and src and not os.path.exists(src.group(1)):
        print(f"skip (missing {src.group(1)})")
        continue
    con.execute(stmt)

for t in ["candy", "candy_players", "cookie", "charts", "app_lookup", "reviews"]:
    try:
        n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        print(f"{t:>14}: {n:,} rows")
    except duckdb.CatalogException:
        print(f"{t:>14}: (not built)")

# flat files for R (R reads CSV with data.table::fread; no DuckDB driver needed there)
con.execute("COPY (SELECT * FROM candy) TO 'data/processed/candy.csv' (HEADER)")
con.execute("COPY (SELECT * FROM cookie) TO 'data/processed/cookie.csv' (HEADER)")
con.close()
