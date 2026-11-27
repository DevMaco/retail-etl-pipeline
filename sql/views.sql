-- Vues d'indicateurs, communes à SQLite et MySQL (SQL standard uniquement)

-- Chiffre d'affaires, nombre de tickets et panier moyen par boutique et par jour
DROP VIEW IF EXISTS kpi_daily_store;
CREATE VIEW kpi_daily_store AS
SELECT s.store_id,
       st.name                                        AS store_name,
       s.sale_date,
       COUNT(DISTINCT s.ticket)                       AS tickets,
       SUM(s.qty)                                     AS units,
       ROUND(SUM(s.amount), 2)                        AS revenue,
       ROUND(SUM(s.amount) / COUNT(DISTINCT s.ticket), 2) AS avg_basket
FROM sales s
JOIN stores st ON st.store_id = s.store_id
GROUP BY s.store_id, st.name, s.sale_date;

-- Ventes par catégorie et taux de remise moyen constaté
DROP VIEW IF EXISTS kpi_category;
CREATE VIEW kpi_category AS
SELECT p.category,
       SUM(s.qty)                                                  AS units,
       ROUND(SUM(s.amount), 2)                                     AS revenue,
       ROUND(100 * (1 - SUM(s.amount) / SUM(p.list_price * s.qty)), 1) AS avg_discount_pct
FROM sales s
JOIN products p ON p.sku = s.sku
GROUP BY p.category;

-- Qualité des données par boutique : quelle caisse envoie des lignes fausses ?
DROP VIEW IF EXISTS dq_store;
CREATE VIEW dq_store AS
SELECT st.store_id,
       st.name AS store_name,
       COALESCE(ok.n, 0)  AS lines_loaded,
       COALESCE(ko.n, 0)  AS lines_rejected,
       ROUND(100.0 * COALESCE(ko.n, 0) / (COALESCE(ok.n, 0) + COALESCE(ko.n, 0)), 2) AS reject_rate_pct
FROM stores st
LEFT JOIN (SELECT store_id, COUNT(*) AS n FROM sales GROUP BY store_id) ok ON ok.store_id = st.store_id
LEFT JOIN (SELECT store_id, COUNT(*) AS n FROM rejections GROUP BY store_id) ko ON ko.store_id = st.store_id
WHERE COALESCE(ok.n, 0) + COALESCE(ko.n, 0) > 0;

-- Répartition des rejets par règle
DROP VIEW IF EXISTS dq_rules;
CREATE VIEW dq_rules AS
SELECT rule_name, COUNT(*) AS occurrences
FROM rejections
GROUP BY rule_name;
