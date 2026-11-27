"""Transformation et contrôle qualité.

Chaque ligne brute ressort soit en vente propre (`Sale`), soit en rejet
(`Rejection`) avec un motif lisible par un humain. Rien n'est jeté en
silence : un rejet est stocké et compté, pour qu'on puisse le corriger à la
source plutôt que le découvrir dans un reporting faux.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .extract import RawSale

# Un prix payé hors de cette fourchette autour du prix catalogue est suspect
MIN_PRICE_RATIO = Decimal("0.30")   # remise de plus de 70 % : improbable
MAX_PRICE_RATIO = Decimal("1.20")   # au-dessus du prix catalogue : erreur de saisie


@dataclass(frozen=True)
class Sale:
    store_id: str
    ticket: str
    sale_date: date
    sku: str
    qty: int
    unit_price: Decimal

    @property
    def amount(self) -> Decimal:
        return (self.unit_price * self.qty).quantize(Decimal("0.01"))

    @property
    def key(self) -> tuple:
        return (self.store_id, self.ticket, self.sale_date, self.sku, self.qty, self.unit_price)


@dataclass(frozen=True)
class Rejection:
    source_file: str
    line_no: int
    store_id: str
    rule: str
    detail: str
    raw: str


def parse_date(text: str) -> date:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(text)


def parse_decimal(text: str) -> Decimal:
    try:
        return Decimal(text.replace(",", ".").replace(" ", ""))
    except InvalidOperation as exc:
        raise ValueError(text) from exc


def _reject(r: RawSale, rule: str, detail: str) -> Rejection:
    raw = f"{r.ticket};{r.date};{r.sku};{r.qty};{r.unit_price}"
    return Rejection(r.source_file, r.line_no, r.store_id, rule, detail, raw)


def validate(r: RawSale, catalog: dict[str, Decimal], run_date: date) -> Sale | Rejection:
    """Applique les règles une par une ; la première qui échoue donne le motif."""
    if not r.date:
        return _reject(r, "date_manquante", "date de vente vide")
    try:
        d = parse_date(r.date)
    except ValueError:
        return _reject(r, "date_invalide", f"date illisible : {r.date!r}")
    if d > run_date:
        return _reject(r, "date_future", f"{d} est après la date d'exécution {run_date}")

    try:
        qty = int(r.qty)
    except ValueError:
        return _reject(r, "quantite_invalide", f"quantité non entière : {r.qty!r}")
    if qty < 0:
        return _reject(r, "quantite_negative", f"quantité {qty} (retour saisi comme vente ?)")
    if qty == 0:
        return _reject(r, "quantite_nulle", "quantité à 0")

    if r.sku not in catalog:
        return _reject(r, "sku_inconnu", f"{r.sku} absent du référentiel produits")

    try:
        price = parse_decimal(r.unit_price)
    except ValueError:
        return _reject(r, "prix_invalide", f"prix illisible : {r.unit_price!r}")
    ratio = price / catalog[r.sku]
    if not (MIN_PRICE_RATIO <= ratio <= MAX_PRICE_RATIO):
        return _reject(r, "prix_aberrant",
                       f"{price} € pour un prix catalogue de {catalog[r.sku]} € (x{ratio:.2f})")

    return Sale(r.store_id, r.ticket, d, r.sku, qty, price.quantize(Decimal("0.01")))


def transform(raws: list[RawSale], catalog: dict[str, Decimal], run_date: date
              ) -> tuple[list[Sale], list[Rejection]]:
    sales: list[Sale] = []
    rejections: list[Rejection] = []
    seen: set[tuple] = set()
    for r in raws:
        result = validate(r, catalog, run_date)
        if isinstance(result, Rejection):
            rejections.append(result)
            continue
        if result.key in seen:
            rejections.append(_reject(r, "doublon", "ligne identique déjà lue dans l'export"))
            continue
        seen.add(result.key)
        sales.append(result)
    return sales, rejections
