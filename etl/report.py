"""Rapport Markdown de fin de run, lisible par une équipe métier."""

from __future__ import annotations

from pathlib import Path

from .load import Database


def _table(headers: list[str], rows: list[tuple]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)


def write_report(db: Database, run: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stores = db.query("SELECT store_id, store_name, lines_loaded, lines_rejected, reject_rate_pct"
                      " FROM dq_store ORDER BY reject_rate_pct DESC")
    rules = db.query("SELECT rule_name, occurrences FROM dq_rules ORDER BY occurrences DESC")
    revenue = db.query("SELECT store_name, SUM(tickets), ROUND(SUM(revenue), 2),"
                       " ROUND(SUM(revenue) / SUM(tickets), 2)"
                       " FROM kpi_daily_store GROUP BY store_name ORDER BY 3 DESC")
    categories = db.query("SELECT category, units, revenue, avg_discount_pct"
                          " FROM kpi_category ORDER BY revenue DESC")
    examples = db.query("SELECT source_file, line_no, rule_name, detail FROM rejections"
                        " ORDER BY source_file, line_no LIMIT 10")

    md = f"""# Rapport du run {run['run_id']}

Statut : **{run['status']}** · {run['files_loaded']} fichiers chargés sur {run['files_seen']} vus
· {run['lines_loaded']} lignes chargées · {run['lines_rejected']} lignes rejetées

## Qualité des données par boutique

{_table(["Boutique", "Nom", "Lignes chargées", "Lignes rejetées", "Taux de rejet (%)"], stores)}

## Rejets par règle

{_table(["Règle", "Occurrences"], rules)}

## Exemples de rejets

{_table(["Fichier", "Ligne", "Règle", "Détail"], examples)}

## Chiffre d'affaires par boutique

{_table(["Boutique", "Tickets", "CA (€)", "Panier moyen (€)"], revenue)}

## Ventes par catégorie

{_table(["Catégorie", "Unités", "CA (€)", "Remise moyenne (%)"], categories)}
"""
    path.write_text(md, encoding="utf-8")
