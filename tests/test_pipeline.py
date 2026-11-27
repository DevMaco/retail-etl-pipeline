from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from etl.extract import RawSale, UnknownFormatError, detect_format, read_sales_file
from etl.load import Database
from etl.pipeline import run
from etl.transform import Rejection, Sale, transform, validate

CATALOG = {"CHM-OX-01": Decimal("89.00")}
RUN_DATE = date(2026, 3, 20)


def raw(**kw) -> RawSale:
    base = {"source_file": "B01_20260302.csv", "line_no": 2, "store_id": "B01",
                "ticket": "B01-20260302-0001", "date": "2026-03-02", "sku": "CHM-OX-01",
                "qty": "1", "unit_price": "89.00"}
    base.update(kw)
    return RawSale(**base)


# --- extraction -------------------------------------------------------------

@pytest.mark.parametrize("header,expected", [
    ("ticket;date_vente;code_article;quantite;prix_unitaire", "v1"),
    ("ticket_id,sale_date,sku,qty,unit_price", "v2"),
    ("SKU|TICKET|PRIX|QTE|DATE", "v3"),
])
def test_detect_format(header, expected):
    assert detect_format(header) == expected


def test_unknown_header_is_refused():
    with pytest.raises(UnknownFormatError):
        detect_format("foo,bar")


def test_v1_french_format_is_normalised(tmp_path: Path):
    f = tmp_path / "B01_20260302.csv"
    f.write_text("ticket;date_vente;code_article;quantite;prix_unitaire\n"
                 "B01-1;02/03/2026;CHM-OX-01;2;71,20\n", encoding="utf-8")
    [r] = read_sales_file(f)
    sale = validate(r, CATALOG, RUN_DATE)
    assert isinstance(sale, Sale)
    assert sale.sale_date == date(2026, 3, 2)
    assert sale.unit_price == Decimal("71.20")
    assert sale.amount == Decimal("142.40")


# --- règles qualité -----------------------------------------------------------

@pytest.mark.parametrize("override,rule", [
    ({"date": ""}, "date_manquante"),
    ({"date": "31/02/2026"}, "date_invalide"),
    ({"date": "2026-04-01"}, "date_future"),
    ({"qty": "-1"}, "quantite_negative"),
    ({"qty": "0"}, "quantite_nulle"),
    ({"qty": "1.5"}, "quantite_invalide"),
    ({"sku": "XXX-123"}, "sku_inconnu"),
    ({"unit_price": "8900"}, "prix_aberrant"),
    ({"unit_price": "0.09"}, "prix_aberrant"),
    ({"unit_price": "abc"}, "prix_invalide"),
])
def test_each_rule(override, rule):
    result = validate(raw(**override), CATALOG, RUN_DATE)
    assert isinstance(result, Rejection)
    assert result.rule == rule


def test_a_30_percent_discount_is_accepted():
    assert isinstance(validate(raw(unit_price="62.30"), CATALOG, RUN_DATE), Sale)


def test_exact_duplicate_is_rejected_once():
    sales, rejections = transform([raw(), raw(line_no=3)], CATALOG, RUN_DATE)
    assert len(sales) == 1
    assert [r.rule for r in rejections] == ["doublon"]


# --- bout en bout ---------------------------------------------------------------

@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    (tmp_path / "sales").mkdir()
    (tmp_path / "stores.csv").write_text("store_id,name,city\nB01,Paris Marais,Paris\n", encoding="utf-8")
    (tmp_path / "products.csv").write_text(
        "sku,label,category,list_price\nCHM-OX-01,Chemise Oxford,Chemises,89.0\n", encoding="utf-8")
    (tmp_path / "sales" / "B01_20260302.csv").write_text(
        "ticket_id,sale_date,sku,qty,unit_price\n"
        "B01-1,2026-03-02,CHM-OX-01,1,89.00\n"
        "B01-2,2026-03-02,CHM-OX-01,2,71.20\n"
        "B01-3,2026-03-02,XXX-999,1,10.00\n", encoding="utf-8")
    return tmp_path


def test_end_to_end_and_idempotence(raw_dir: Path):
    db = Database.from_url("sqlite:///:memory:")
    first = run(raw_dir, db, RUN_DATE)
    assert (first["lines_loaded"], first["lines_rejected"]) == (2, 1)

    # deuxième passage : fichier inchangé, rien n'est rechargé
    second = run(raw_dir, db, RUN_DATE)
    assert second["files_loaded"] == 0

    # passage forcé : toujours 2 ventes et 1 rejet en base, pas de doublons
    run(raw_dir, db, RUN_DATE, force=True)
    assert db.query("SELECT COUNT(*) FROM sales") == [(2,)]
    assert db.query("SELECT COUNT(*) FROM rejections") == [(1,)]
    assert db.query("SELECT revenue FROM kpi_daily_store") == [(231.4,)]
    assert db.query("SELECT reject_rate_pct FROM dq_store") == [(33.33,)]


def test_unreadable_file_does_not_stop_the_run(raw_dir: Path):
    (raw_dir / "sales" / "B01_20260303.csv").write_text("colonne,inconnue\n1,2\n", encoding="utf-8")
    db = Database.from_url("sqlite:///:memory:")
    info = run(raw_dir, db, RUN_DATE)
    assert info["status"] == "partial"
    assert info["lines_loaded"] == 2
