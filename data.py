"""Analyse exploratoire (lecture seule) de DataCoSupplyChainDataset.csv avec pandas.

Le CSV n'est jamais modifié : les graphiques sont enregistrés dans ./figures.
"""
from pathlib import Path
import unicodedata

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

BASE = Path(__file__).parent
CSV = BASE / "cleaning" / "DataCoSupplyChainDataset.csv"
FIG = BASE / "figures"
FIG.mkdir(exist_ok=True)

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 60)
pd.set_option("display.max_rows", 120)


def titre(t):
    print(f"\n{'=' * 10} {t} {'=' * 10}")


# Lecture brute : zipcodes en texte pour voir leur format réel
df = pd.read_csv(CSV, encoding="cp1252", encoding_errors="replace",
                 dtype={"Customer Zipcode": "string", "Order Zipcode": "string"})
print(f"Dimensions : {df.shape[0]} lignes x {df.shape[1]} colonnes")

# ---------------------------------------------------------------- colonnes
titre("1. COLONNES")
desc = pd.DataFrame({
    "dtype": df.dtypes.astype(str),
    "non_nuls": df.notna().sum(),
    "nuls": df.isna().sum(),
    "%nuls": (df.isna().mean() * 100).round(2),
    "uniques": df.nunique(dropna=False),
    "exemple": df.iloc[0],
})
print(desc)
print("\nStatistiques numériques :")
print(df.describe().T.round(2))

constantes = desc.index[desc["uniques"] <= 1].tolist()
print("\nColonnes constantes (1 seule valeur) :", constantes)

redondantes = []
cols = df.columns
for i, a in enumerate(cols):
    for b in cols[i + 1:]:
        if df[a].equals(df[b]):
            redondantes.append((a, b))
print("Colonnes strictement identiques :", redondantes)

# ---------------------------------------------------------------- doublons
titre("2. DOUBLONS")
print("Lignes entièrement dupliquées :", df.duplicated().sum())
print("Doublons hors Order Item Id :", df.drop(columns="Order Item Id").duplicated().sum())
print("Order Item Id unique :", df["Order Item Id"].is_unique)
print("Commandes :", df["Order Id"].nunique(), "| articles/commande moyen :",
      round(len(df) / df["Order Id"].nunique(), 2))
dup_prod = df.duplicated(["Order Id", "Product Card Id"], keep=False)
print("Lignes avec même produit répété dans une commande :", dup_prod.sum())

clients = df.drop_duplicates("Customer Id")
dup_cli = clients.groupby(["Customer Fname", "Customer Lname", "Customer Street"])["Customer Id"].nunique()
print("Clients (même nom + rue) avec plusieurs Customer Id :", (dup_cli > 1).sum())
print("Noms les plus fréquents (placeholder ?) :")
print(clients.groupby(["Customer Fname", "Customer Lname"]).size().nlargest(5))
cat_ids = df.groupby("Category Name")["Category Id"].unique()
print("Category Name avec plusieurs Id :", cat_ids[cat_ids.str.len() > 1].to_dict())

# ---------------------------------------------------------------- manquants
titre("3. VALEURS MANQUANTES")
na = df.isna().sum()
print(na[na > 0].sort_values(ascending=False))
print("\nOrder Zipcode renseigné par pays :")
print(df.loc[df["Order Zipcode"].notna(), "Order Country"].value_counts())
print("\nLignes avec Customer Lname / Zipcode manquant :")
print(df.loc[df["Customer Lname"].isna() | df["Customer Zipcode"].isna(),
             ["Customer Id", "Customer Fname", "Customer Lname", "Customer Street",
              "Customer City", "Customer State", "Customer Zipcode"]].drop_duplicates())

plt.figure(figsize=(8, 4))
na[na > 0].sort_values().plot.barh(color="#c0504d")
plt.title("Valeurs manquantes par colonne")
plt.xlabel("Nombre de lignes")
plt.tight_layout()
plt.savefig(FIG / "valeurs_manquantes.png", dpi=120)
plt.close()

# ---------------------------------------------------------------- dates
titre("4. DATES")
date_cols = ["order date (DateOrders)", "shipping date (DateOrders)"]
for c in date_cols:
    motifs = df[c].str.replace(r"\d", "9", regex=True).value_counts()
    print(f"{c} - motifs :\n{motifs}")
    parsed = pd.to_datetime(df[c], format="%m/%d/%Y %H:%M", errors="coerce")
    print(f"  non parsables : {parsed.isna().sum()} | min {parsed.min()} | max {parsed.max()}")
    p = df[c].str.split("/", expand=True)
    print("  ambiguës (jour<=12 et mois<=12) :",
          ((p[0].astype(int) <= 12) & (p[1].astype(int) <= 12)).sum())

od = pd.to_datetime(df[date_cols[0]], format="%m/%d/%Y %H:%M")
sd = pd.to_datetime(df[date_cols[1]], format="%m/%d/%Y %H:%M")
print("Expédition avant commande :", (sd < od).sum())
ecart = (sd - od).dt.days - df["Days for shipping (real)"]
print("Écart (dates) - Days for shipping (real) :\n", ecart.value_counts())
print("Écart en jours calendaires - Days real :\n",
      ((sd.dt.normalize() - od.dt.normalize()).dt.days - df["Days for shipping (real)"]).value_counts())
print("Heure expédition == heure commande :", (sd.dt.time == od.dt.time).sum())

mensuel = od.dt.to_period("M").value_counts().sort_index()
print("Commandes (lignes) par mois - 8 derniers :\n", mensuel.tail(8))
plt.figure(figsize=(10, 4))
mensuel.plot(marker="o")
plt.title("Lignes de commande par mois")
plt.ylabel("Lignes")
plt.tight_layout()
plt.savefig(FIG / "commandes_par_mois.png", dpi=120)
plt.close()

# ---------------------------------------------------------------- lieux
titre("5. VILLES / LIEUX")


def cle(s):
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return "".join(ch for ch in s.lower() if ch.isalnum())


lieux = ["Customer City", "Customer State", "Customer Country", "Order City",
         "Order State", "Order Country", "Order Region", "Market"]
for c in lieux:
    s = df[c].dropna()
    u = pd.Series(s.unique())
    print(f"\n-- {c} : {len(u)} valeurs distinctes")
    var = u.groupby(u.map(cle)).agg(list)
    var = var[var.str.len() > 1]
    if len(var):
        print("  variantes (accents/casse/tirets) :", var.tolist())
    corrompu = u[u.str.contains(r"[?�\x80-\x9f]", regex=True)]
    if len(corrompu):
        print("  caractères corrompus :", corrompu.tolist())
    esp = u[u.str.strip() != u]
    if len(esp) or u.str.contains("  ").any():
        print("  espaces parasites :", u[(u.str.strip() != u) | u.str.contains("  ")].map(repr).tolist())
    chiffres = u[u.str.contains(r"\d")]
    if len(chiffres):
        print("  contiennent des chiffres :", chiffres.tolist())
    print("  non-ASCII :", u.str.contains(r"[^\x00-\x7f]").sum())

print("\nRépartition Customer City à Porto Rico :")
print(df.loc[df["Customer Country"] == "Puerto Rico", "Customer City"].value_counts().head(3))
print("Order City == Order State :", (df["Order City"] == df["Order State"]).sum())
vp = df.groupby("Order City")["Order Country"].nunique()
print("Order City présentes dans plusieurs pays :", (vp > 1).sum())
print("Longueur Customer Zipcode x pays :")
print(pd.crosstab(df["Customer Zipcode"].str.len().fillna(0), df["Customer Country"]))

# ---------------------------------------------------------------- texte
titre("6. ESPACES PARASITES (colonnes texte)")
txt = df.select_dtypes(include=["object", "string"])
esp = txt.apply(lambda s: (s.notna() & (s.str.strip() != s)).sum())
print(esp[esp > 0])

# ---------------------------------------------------------------- métier
titre("7. COHÉRENCES MÉTIER")
tol = 0.05
print("Sales != prix x qté :",
      ((df["Order Item Product Price"] * df["Order Item Quantity"] - df["Sales"]).abs() > tol).sum())
print("Total != Sales - remise :",
      ((df["Sales"] - df["Order Item Discount"] - df["Order Item Total"]).abs() > tol).sum())
print("Remise != Sales x taux :",
      ((df["Sales"] * df["Order Item Discount Rate"] - df["Order Item Discount"]).abs() > tol).sum())
print(pd.crosstab(df["Delivery Status"], df["Late_delivery_risk"]))
retard = df["Days for shipping (real)"] > df["Days for shipment (scheduled)"]
print("Retard réel mais Late_delivery_risk=0 :",
      df.loc[retard & (df["Late_delivery_risk"] == 0), "Delivery Status"].value_counts().to_dict())
print(pd.crosstab(df["Shipping Mode"], df["Days for shipment (scheduled)"]))
print("Profit ratio < -1 :", (df["Order Item Profit Ratio"] < -1).sum(),
      "| bénéfice négatif :", (df["Benefit per order"] < 0).sum())

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.countplot(data=df, y="Delivery Status", hue="Shipping Mode", ax=ax[0])
ax[0].set_title("Statut de livraison par mode d'expédition")
sns.histplot(df["Order Item Profit Ratio"], bins=60, ax=ax[1])
ax[1].set_title("Distribution du Profit Ratio")
plt.tight_layout()
plt.savefig(FIG / "livraison_profit.png", dpi=120)
plt.close()

print(f"\nGraphiques enregistrés dans {FIG}")
