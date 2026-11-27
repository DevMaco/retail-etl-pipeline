"""Génère des exports de caisse fictifs pour un réseau de boutiques.

Chaque boutique exporte ses ventes dans l'un des trois formats rencontrés
sur un parc de caisses hétérogène :

- format "v1" : séparateur ";", dates JJ/MM/AAAA, décimales avec virgule
- format "v2" : séparateur ",", dates ISO, décimales avec point
- format "v3" : séparateur "|", colonnes dans un autre ordre, noms en majuscules

Environ 3 % des lignes sont volontairement corrompues (quantité négative,
SKU inconnu, prix aberrant, doublon, date manquante...) pour que le
pipeline ait quelque chose à détecter.

Usage :
    python scripts/generate_data.py --days 14 --seed 42
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

STORES = [
    ("B01", "Paris Marais", "Paris"),
    ("B02", "Paris Saint-Germain", "Paris"),
    ("B03", "Paris Opéra", "Paris"),
    ("B04", "Lyon Presqu'île", "Lyon"),
    ("B05", "Lille Centre", "Lille"),
    ("B06", "Bordeaux Sainte-Catherine", "Bordeaux"),
    ("B07", "Nantes Graslin", "Nantes"),
    ("B08", "Marseille Prado", "Marseille"),
    ("B09", "Toulouse Capitole", "Toulouse"),
    ("B10", "Strasbourg Kléber", "Strasbourg"),
]

PRODUCTS = [
    ("CHM-OX-01", "Chemise Oxford blanche", "Chemises", 89.0),
    ("CHM-LIN-02", "Chemise lin bleu ciel", "Chemises", 99.0),
    ("PUL-MER-01", "Pull mérinos marine", "Mailles", 119.0),
    ("PUL-CAC-02", "Pull col roulé cachemire", "Mailles", 229.0),
    ("PAN-CHI-01", "Chino beige", "Pantalons", 109.0),
    ("PAN-LAI-02", "Pantalon laine gris", "Pantalons", 149.0),
    ("VES-BLZ-01", "Blazer laine bleu nuit", "Vestes", 349.0),
    ("VES-SUR-02", "Surchemise velours", "Vestes", 179.0),
    ("ACC-CEI-01", "Ceinture cuir marron", "Accessoires", 69.0),
    ("ACC-ECH-02", "Écharpe laine", "Accessoires", 59.0),
    ("TSH-COT-01", "T-shirt coton bio", "T-shirts", 39.0),
    ("TSH-POL-02", "Polo piqué", "T-shirts", 69.0),
]

FORMAT_BY_STORE = {code: ("v1", "v2", "v3")[i % 3] for i, (code, _, _) in enumerate(STORES)}


def write_reference_files() -> None:
    with open(RAW / "stores.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["store_id", "name", "city"])
        w.writerows(STORES)
    with open(RAW / "products.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sku", "label", "category", "list_price"])
        w.writerows(PRODUCTS)


def corrupt(row: dict, rng: random.Random) -> dict:
    """Applique une anomalie réaliste à une ligne de vente."""
    kind = rng.choice(["neg_qty", "unknown_sku", "price", "no_date", "zero_qty"])
    row = dict(row)
    if kind == "neg_qty":
        row["qty"] = -abs(row["qty"])
    elif kind == "unknown_sku":
        row["sku"] = "XXX-" + str(rng.randint(100, 999))
    elif kind == "price":
        row["unit_price"] = row["unit_price"] * rng.choice([100, 0.001])
    elif kind == "no_date":
        row["date"] = None
    elif kind == "zero_qty":
        row["qty"] = 0
    return row


def fmt_row(row: dict, fmt: str) -> list[str]:
    d = row["date"]
    price = round(row["unit_price"], 2)
    if fmt == "v1":
        return [
            row["ticket"],
            d.strftime("%d/%m/%Y") if d else "",
            row["sku"],
            str(row["qty"]),
            f"{price:.2f}".replace(".", ","),
        ]
    if fmt == "v2":
        return [row["ticket"], d.isoformat() if d else "", row["sku"], str(row["qty"]), f"{price:.2f}"]
    # v3 : autre ordre de colonnes
    return [row["sku"], row["ticket"], f"{price:.2f}", str(row["qty"]), d.isoformat() if d else ""]


HEADERS = {
    "v1": ["ticket", "date_vente", "code_article", "quantite", "prix_unitaire"],
    "v2": ["ticket_id", "sale_date", "sku", "qty", "unit_price"],
    "v3": ["SKU", "TICKET", "PRIX", "QTE", "DATE"],
}
DELIMS = {"v1": ";", "v2": ",", "v3": "|"}


def generate(days: int, seed: int, start: date) -> int:
    rng = random.Random(seed)
    RAW.mkdir(parents=True, exist_ok=True)
    write_reference_files()
    total = 0
    for code, _, _ in STORES:
        fmt = FORMAT_BY_STORE[code]
        traffic = rng.uniform(0.6, 1.6)
        for offset in range(days):
            day = start + timedelta(days=offset)
            n_tickets = int(rng.randint(15, 40) * traffic * (1.4 if day.weekday() == 5 else 1.0))
            rows = []
            for t in range(n_tickets):
                ticket = f"{code}-{day:%Y%m%d}-{t:04d}"
                # un article apparaît au plus une fois par ticket (la quantité porte le reste)
                for sku, _, _, price in rng.sample(PRODUCTS, rng.choice([1, 1, 1, 2, 2, 3])):
                    discount = rng.choice([1.0, 1.0, 1.0, 0.8, 0.7])
                    row = {"ticket": ticket, "date": day, "sku": sku,
                           "qty": rng.choice([1, 1, 1, 2]), "unit_price": price * discount}
                    if rng.random() < 0.03:
                        row = corrupt(row, rng)
                    rows.append(row)
            if rows and rng.random() < 0.3:  # doublon d'export
                rows.append(dict(rows[rng.randrange(len(rows))]))
            path = RAW / "sales" / f"{code}_{day:%Y%m%d}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, delimiter=DELIMS[fmt])
                w.writerow(HEADERS[fmt])
                for r in rows:
                    w.writerow(fmt_row(r, fmt))
            total += len(rows)
    return total


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--start", type=date.fromisoformat, default=date(2026, 3, 2))
    args = p.parse_args()
    n = generate(args.days, args.seed, args.start)
    print(f"{n} lignes de vente générées dans {RAW / 'sales'}")


if __name__ == "__main__":
    main()
