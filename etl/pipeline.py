"""Point d'entrée : extraction -> contrôle -> chargement -> rapport.

    python -m etl.pipeline --db sqlite:///output/retail.db
    python -m etl.pipeline --db mysql://etl:etl@localhost:3306/retail
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .extract import UnknownFormatError, list_sales_files, read_reference, read_sales_file
from .load import Database
from .report import write_report
from .transform import transform

log = logging.getLogger("etl")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(raw_dir: Path, db: Database, run_date: date, force: bool = False) -> dict:
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    started = datetime.now().isoformat(timespec="seconds")
    db.init_schema()

    stores = read_reference(raw_dir / "stores.csv")
    products = read_reference(raw_dir / "products.csv")
    db.load_reference(stores, products)
    catalog = {p["sku"]: Decimal(p["list_price"]).quantize(Decimal("0.01")) for p in products}

    stats = {"files_seen": 0, "files_loaded": 0, "lines_read": 0, "lines_loaded": 0, "lines_rejected": 0}
    status = "success"
    for path in list_sales_files(raw_dir):
        stats["files_seen"] += 1
        checksum = sha256(path)
        if not force and db.file_already_loaded(path.name, checksum):
            log.debug("%s déjà chargé, ignoré", path.name)
            continue
        try:
            raws = read_sales_file(path)
        except (UnknownFormatError, ValueError) as exc:
            # un fichier illisible ne doit pas bloquer les 9 autres boutiques
            log.error("%s : %s", path.name, exc)
            status = "partial"
            continue
        sales, rejections = transform(raws, catalog, run_date)
        db.forget_rejections(path.name)
        db.load_sales(sales, run_id)
        db.load_rejections(rejections, run_id)
        db.mark_file_loaded(path.name, checksum, run_id)
        db.commit()  # un commit par fichier : une erreur plus loin ne défait pas le travail fait
        stats["files_loaded"] += 1
        stats["lines_read"] += len(raws)
        stats["lines_loaded"] += len(sales)
        stats["lines_rejected"] += len(rejections)
        if rejections:
            log.info("%s : %d lignes, %d rejetées", path.name, len(raws), len(rejections))

    run_info = dict(run_id=run_id, started_at=started,
                    finished_at=datetime.now().isoformat(timespec="seconds"), **stats, status=status)
    db.record_run(run_info)
    db.commit()
    return run_info


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    p = argparse.ArgumentParser(description="Pipeline ETL des ventes boutiques")
    p.add_argument("--raw", type=Path, default=root / "data" / "raw")
    p.add_argument("--db", default=os.environ.get("ETL_DB_URL", "sqlite:///output/retail.db"))
    p.add_argument("--run-date", type=date.fromisoformat, default=date.today())
    p.add_argument("--report", type=Path, default=root / "output" / "rapport_qualite.md")
    p.add_argument("--force", action="store_true", help="retraiter même les fichiers déjà chargés")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    db = Database.from_url(args.db)
    try:
        info = run(args.raw, db, args.run_date, args.force)
        write_report(db, info, args.report)
    finally:
        db.close()
    log.info("run %s : %d fichiers chargés sur %d, %d lignes chargées, %d rejetées (%s)",
             info["run_id"], info["files_loaded"], info["files_seen"], info["lines_loaded"],
             info["lines_rejected"], info["status"])
    log.info("rapport : %s", args.report)
    return 0 if info["status"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
