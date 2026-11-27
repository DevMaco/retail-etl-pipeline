# Pipeline ETL retail — ventes multi-boutiques

![CI](https://github.com/DevMaco/retail-etl-pipeline/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.4-4479A1?logo=mysql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)

Pipeline batch qui consolide les exports de caisse d'un réseau de 10 boutiques,
contrôle la qualité de chaque ligne, charge le résultat dans MySQL et produit
un rapport d'indicateurs et d'anomalies.

Le projet reprend un problème rencontré en alternance dans le retail : les
caisses n'exportent pas toutes au même format, et une partie des lignes est
fausse (quantités négatives, articles inconnus, prix saisis à 100x, doublons
d'export). Si on les charge telles quelles, le reporting du réseau est faux.
Les données sont fictives et générées par un script.

## Ce que fait le pipeline

```mermaid
flowchart LR
    A["Exports caisse<br/>3 formats CSV"] --> B[Extraction<br/>détection du format]
    B --> C{Contrôle qualité<br/>9 règles}
    C -- ligne valide --> D[(MySQL<br/>sales)]
    C -- ligne rejetée --> E[(MySQL<br/>rejections + motif)]
    D --> F[Vues KPI]
    E --> F
    F --> G[Rapport Markdown]
```

| Étape | Détail |
|---|---|
| **Extraction** | Le format (`;` + dates françaises + virgule décimale, `,` + ISO, `\|` + colonnes dans un autre ordre) est détecté par l'en-tête, pas par le nom du fichier. |
| **Contrôle** | Date manquante, illisible ou future · quantité nulle, négative ou non entière · article absent du référentiel · prix hors de 30 %–120 % du prix catalogue · doublon exact. |
| **Rejets tracés** | Aucune ligne n'est jetée en silence : chaque rejet est stocké avec le fichier, le numéro de ligne, la règle et un détail lisible. |
| **Chargement idempotent** | Clé primaire `(ticket, sku)` + upsert. Un fichier déjà traité est ignoré grâce à son empreinte SHA-256, un fichier modifié à la source est retraité. |
| **Robustesse** | Un fichier illisible est signalé (`status = partial`) sans bloquer les autres boutiques. Un commit par fichier. |
| **Indicateurs** | Vues SQL : CA, tickets et panier moyen par boutique et par jour, ventes et remise moyenne par catégorie, taux de rejet par boutique, rejets par règle. |

## Lancer le projet

**En local, sans rien installer d'autre que Python (SQLite) :**

```bash
pip install -r requirements.txt -r requirements-dev.txt
python scripts/generate_data.py            # 140 fichiers, ~7 700 lignes, ~4 % d'anomalies
python -m etl.pipeline --run-date 2026-03-20
cat output/rapport_qualite.md
```

**Avec MySQL dans Docker :**

```bash
docker compose up --build etl
```

**Tests :**

```bash
pytest -q        # 19 tests : formats, chaque règle qualité, bout en bout, idempotence
```

La CI GitHub Actions lance le lint, les tests, puis le pipeline complet deux fois
contre un vrai serveur MySQL 8.4 pour vérifier l'idempotence.

## Extrait du rapport généré

| Boutique | Nom | Lignes chargées | Lignes rejetées | Taux de rejet (%) |
|---|---|---|---|---|
| B06 | Bordeaux Sainte-Catherine | 398 | 20 | 4.78 |
| B08 | Marseille Prado | 639 | 31 | 4.63 |
| B07 | Nantes Graslin | 594 | 28 | 4.5 |

| Règle | Occurrences |
|---|---|
| quantite_nulle | 50 |
| sku_inconnu | 50 |
| doublon | 49 |
| prix_aberrant | 49 |

## Modèle de données

```mermaid
erDiagram
    stores ||--o{ sales : "vend"
    products ||--o{ sales : "concerne"
    stores ||--o{ rejections : "émet"
    etl_runs ||--o{ sales : "charge"
    processed_files }o--|| etl_runs : "traité par"
    sales {
        varchar ticket PK
        varchar sku PK
        varchar store_id FK
        date sale_date
        int qty
        decimal unit_price
        decimal amount
    }
    rejections {
        bigint id PK
        varchar source_file
        int line_no
        varchar rule_name
        varchar detail
    }
```

## Organisation du code

```
etl/
  extract.py    lecture des CSV, détection du format
  transform.py  normalisation et règles qualité
  load.py       accès base (SQLite / MySQL), upserts, suivi des fichiers
  report.py     rapport Markdown
  pipeline.py   orchestration et ligne de commande
sql/
  mysql/schema.sql, sqlite/schema.sql
  views.sql     vues KPI communes aux deux moteurs
scripts/generate_data.py   jeu de données fictif reproductible (graine fixe)
tests/
```

## Choix techniques

- **Python standard + SQL, sans framework** : le but est de montrer les mécanismes
  (détection de format, idempotence, traçabilité des rejets) plutôt que de les cacher
  derrière un outil.
- **`Decimal` pour les montants** : pas d'erreurs d'arrondi de flottants sur du chiffre d'affaires.
- **Deux moteurs** : SQLite pour les tests et la CI rapide, MySQL pour l'exécution
  réelle. Seuls le marqueur de paramètre, la syntaxe d'upsert et le DDL diffèrent.

## Pistes d'évolution

- Orchestration planifiée (cron ou ordonnanceur) et alerte quand le taux de rejet d'une boutique dépasse un seuil
- Chargement des stocks et détection des ruptures
- Tableau de bord branché sur les vues KPI
