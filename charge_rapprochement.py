import re
import unicodedata
import warnings

import duckdb
import pandas as pd

warnings.filterwarnings("ignore", message="Data Validation extension")

XLSX = r"C:\Users\PC\Downloads\Rapprochement balance Aweni Distribution, septembre 2026.xlsx"
DB = "rapprochement_sept_2026.duckdb"

# feuille -> (nom de table, la 1re ligne est-elle un en-tête ?)
FEUILLES = {
    "Synthèse": ("synthese", False),
    "Écarts par compte": ("ecarts_par_compte", True),
    "Points à signaler": ("points_a_signaler", True),
    "Détail Sage": ("detail_sage", True),
    "Dropdown options": ("dropdown_options", False),
}


def slug(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


con = duckdb.connect(DB)
for feuille, (table, entete) in FEUILLES.items():
    df = pd.read_excel(XLSX, sheet_name=feuille, header=0 if entete else None)
    if entete:
        df.columns = [slug(c) for c in df.columns]
    else:
        df.columns = [f"col{i + 1}" for i in range(df.shape[1])]
    con.register("tmp", df)
    con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM tmp")
    con.unregister("tmp")
    print(f"{feuille!r:22} -> {table:20} {len(df)} lignes")
con.close()
