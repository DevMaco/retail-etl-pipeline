"""Extraction : lecture des exports de caisse, quel que soit leur format.

Le format est détecté à partir de la ligne d'en-tête, pas du nom de fichier :
une caisse mise à jour change de format sans prévenir.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

# Pour chaque format connu : séparateur, et correspondance colonne source -> champ cible
FORMATS = {
    "v1": (";", {"ticket": "ticket", "date_vente": "date", "code_article": "sku",
                 "quantite": "qty", "prix_unitaire": "unit_price"}),
    "v2": (",", {"ticket_id": "ticket", "sale_date": "date", "sku": "sku",
                 "qty": "qty", "unit_price": "unit_price"}),
    "v3": ("|", {"TICKET": "ticket", "DATE": "date", "SKU": "sku",
                 "QTE": "qty", "PRIX": "unit_price"}),
}

FILENAME_RE = re.compile(r"^(?P<store>[A-Z]\d{2})_(?P<day>\d{8})\.csv$")


class UnknownFormatError(ValueError):
    pass


@dataclass(frozen=True)
class RawSale:
    """Une ligne de vente telle que lue dans le fichier, encore en texte."""
    source_file: str
    line_no: int
    store_id: str
    ticket: str
    date: str
    sku: str
    qty: str
    unit_price: str


def detect_format(header_line: str) -> str:
    for name, (delim, mapping) in FORMATS.items():
        cols = [c.strip() for c in header_line.strip().split(delim)]
        if set(cols) == set(mapping):
            return name
    raise UnknownFormatError(f"en-tête non reconnu : {header_line.strip()!r}")


def read_sales_file(path: Path) -> list[RawSale]:
    m = FILENAME_RE.match(path.name)
    if not m:
        raise ValueError(f"nom de fichier inattendu : {path.name}")
    store_id = m["store"]
    with open(path, encoding="utf-8", newline="") as f:
        header = f.readline()
        fmt = detect_format(header)
        delim, mapping = FORMATS[fmt]
        f.seek(0)
        reader = csv.DictReader(f, delimiter=delim)
        out = []
        for i, row in enumerate(reader, start=2):  # ligne 1 = en-tête
            fields = {mapping[k]: (v or "").strip() for k, v in row.items() if k in mapping}
            out.append(RawSale(source_file=path.name, line_no=i, store_id=store_id, **fields))
    return out


def read_reference(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def list_sales_files(raw_dir: Path) -> list[Path]:
    return sorted((raw_dir / "sales").glob("*.csv"))
