"""Nettoyage de DataCoSupplyChainDataset.csv selon le diagnostic de data.py.

Le fichier source n'est pas modifié ; le résultat est écrit dans
cleaning/export_DataCoSupplyChainDataset.csv (UTF-8 avec BOM, lisible par Excel).
"""
from pathlib import Path
import unicodedata

import pandas as pd

BASE = Path(__file__).parent
SRC = BASE / "cleaning" / "DataCoSupplyChainDataset.csv"
OUT = BASE / "cleaning" / "export_DataCoSupplyChainDataset.csv"

journal = []  # (étape, nb de cellules/lignes/colonnes touchées, détail)


def log(etape, n, detail=""):
    journal.append((etape, n, detail))


df = pd.read_csv(SRC, encoding="cp1252",
                 dtype={"Customer Zipcode": "string", "Order Zipcode": "string"})
n_lignes, n_cols = df.shape

# 1. Espaces parasites (bords + espaces multiples) sur toutes les colonnes texte
txt_cols = df.select_dtypes(include=["object", "string"]).columns
total = 0
for c in txt_cols:
    avant = df[c]
    apres = avant.str.strip().str.replace(r"\s{2,}", " ", regex=True)
    nb = (avant.notna() & (avant != apres)).sum()
    if nb:
        total += nb
        df[c] = apres
log("Espaces parasites supprimés", total, "Order Region, Category/Department/Product Name, Product Image, Customer Street")

# 2. Lignes clients décalées (ville dans Street, état dans City, CP dans State)
decal = df["Customer State"].str.fullmatch(r"\d+")
ids = sorted(df.loc[decal, "Customer Id"].unique().tolist())
df.loc[decal, "Customer Zipcode"] = df.loc[decal, "Customer State"]
df.loc[decal, "Customer State"] = df.loc[decal, "Customer City"]
df.loc[decal, "Customer City"] = df.loc[decal, "Customer Street"]
df.loc[decal, "Customer Street"] = pd.NA
log("Colonnes client décalées réalignées", int(decal.sum()), f"clients {ids} (rue inconnue -> vide)")

# 3. Codes postaux : zéros de tête restaurés (5 chiffres)
for c in ["Customer Zipcode", "Order Zipcode"]:
    s = df[c]
    pad = s.str.zfill(5)
    nb = (s.notna() & (s != pad)).sum()
    df[c] = pad
    log(f"{c} complété à 5 chiffres", int(nb), "ex. 725 -> 00725")

# 4. Caractères corrompus par l'encodage (perdus dans la source : '?')
corrections_lieux = {
    "Bra?ov": "Brașov",
    "Kahramanmara?": "Kahramanmaraş",
    "Gy?r": "Győr",
    "Klaip?da": "Klaipėda",
    "Aew?l-li": "Aewol-li",
    "Cox’s B?z?r": "Cox’s Bāzār",
    "Th? Dô Hà N?i": "Thủ Đô Hà Nội",
    "T?nh C?n Th?": "Tỉnh Cần Thơ",
}
nb = 0
for c in ["Order City", "Order State"]:
    m = df[c].isin(corrections_lieux)
    nb += m.sum()
    df.loc[m, c] = df.loc[m, c].map(corrections_lieux)
log("Noms de lieux corrompus restaurés", int(nb), ", ".join(corrections_lieux.values()))

# 5. Variantes orthographiques d'une même ville dans un même pays
def cle(s):
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return "".join(ch for ch in s.lower() if ch.isalnum())


k = df["Order Country"] + "|" + df["Order City"].map(cle)
forme = df.groupby(k)["Order City"].agg(lambda s: s.value_counts().idxmax())
nouvelle = k.map(forme)
modif = nouvelle != df["Order City"]
paires = sorted(set(zip(df.loc[modif, "Order City"], nouvelle[modif], df.loc[modif, "Order Country"])))
df["Order City"] = nouvelle
log("Variantes de villes unifiées (même pays)", int(modif.sum()),
    "; ".join(f"{a} -> {b} ({p})" for a, b, p in paires))

# 6. Pays client harmonisé avec Order Country (libellés espagnols)
m = df["Customer Country"] == "EE. UU."
df.loc[m, "Customer Country"] = "Estados Unidos"
log("Customer Country 'EE. UU.' -> 'Estados Unidos'", int(m.sum()))

# 7. Dates : conversion en datetime, export ISO 8601
renommage_dates = {"order date (DateOrders)": "Order Date",
                   "shipping date (DateOrders)": "Shipping Date"}
for ancien, nouveau in renommage_dates.items():
    df[ancien] = pd.to_datetime(df[ancien], format="%m/%d/%Y %H:%M", errors="raise")
df = df.rename(columns=renommage_dates)
log("Dates converties M/D/YYYY H:MM -> YYYY-MM-DD HH:MM:SS", 2 * n_lignes, "colonnes renommées Order Date / Shipping Date")

# 8. Arrondi des montants (artefacts float32 : 314.6400146 -> 314.64)
montants = ["Benefit per order", "Sales per customer", "Order Item Discount", "Order Item Discount Rate",
            "Order Item Product Price", "Order Item Profit Ratio", "Sales", "Order Item Total",
            "Order Profit Per Order", "Product Price"]
nb = int((df[montants].round(2) != df[montants]).sum().sum())
df[montants] = df[montants].round(2)
log("Montants/ratios arrondis à 2 décimales", nb)

# 9. Suppression des colonnes constantes et des doublons de colonnes
a_supprimer = {
    "Customer Email": "constante (XXXXXXXXX)",
    "Customer Password": "constante (XXXXXXXXX)",
    "Product Description": "100 % vide",
    "Product Status": "constante (0)",
    "Order Customer Id": "= Customer Id",
    "Order Item Cardprod Id": "= Product Card Id",
    "Product Category Id": "= Category Id",
    "Order Item Product Price": "= Product Price",
    "Order Profit Per Order": "= Benefit per order",
    "Sales per customer": "= Order Item Total",
}
# sécurité : on vérifie que les doublons sont toujours identiques avant de supprimer
for col, ref in [("Order Customer Id", "Customer Id"), ("Order Item Cardprod Id", "Product Card Id"),
                 ("Product Category Id", "Category Id"), ("Order Item Product Price", "Product Price"),
                 ("Order Profit Per Order", "Benefit per order"), ("Sales per customer", "Order Item Total")]:
    assert df[col].equals(df[ref]), f"{col} diffère de {ref}"
df = df.drop(columns=list(a_supprimer))
log("Colonnes supprimées", len(a_supprimer), ", ".join(f"{c} ({r})" for c, r in a_supprimer.items()))

# Export
df.to_csv(OUT, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M:%S")

# ---------------------------------------------------------------- résumé
print(f"Source : {SRC.name}  {n_lignes} lignes x {n_cols} colonnes (cp1252)")
print(f"Export : {OUT.name}  {df.shape[0]} lignes x {df.shape[1]} colonnes (UTF-8)\n")
print("RÉSUMÉ DES CORRECTIONS")
for etape, n, detail in journal:
    print(f"- {etape} : {n}")
    if detail:
        print(f"    {detail}")

# Vérification par relecture de l'export
chk = pd.read_csv(OUT, encoding="utf-8-sig", dtype={"Customer Zipcode": "string", "Order Zipcode": "string"},
                  parse_dates=["Order Date", "Shipping Date"])
txt = chk.select_dtypes(include=["object", "string"])
print("\nVÉRIFICATIONS SUR L'EXPORT")
print("- lignes conservées :", len(chk) == n_lignes)
print("- espaces parasites restants :", int(txt.apply(lambda s: (s.notna() & (s.str.strip() != s)).sum()).sum()))
print("- '?' restants dans les lieux :", int(chk[["Order City", "Order State"]].apply(lambda s: s.str.contains(r"\?")).sum().sum()))
print("- Customer State non alphabétique :", int((~chk["Customer State"].str.fullmatch(r"[A-Z]{2}")).sum()))
print("- longueurs Customer Zipcode :", chk["Customer Zipcode"].str.len().value_counts().to_dict())
print("- types dates :", chk["Order Date"].dtype, chk["Shipping Date"].dtype)
print("- valeurs manquantes restantes :", chk.isna().sum()[lambda s: s > 0].to_dict())
