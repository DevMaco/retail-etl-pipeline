-- Schéma SQLite (exécution locale et tests)
CREATE TABLE IF NOT EXISTS stores (
    store_id   TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    city       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    sku        TEXT PRIMARY KEY,
    label      TEXT NOT NULL,
    category   TEXT NOT NULL,
    list_price NUMERIC NOT NULL
);

CREATE TABLE IF NOT EXISTS sales (
    ticket     TEXT NOT NULL,
    sku        TEXT NOT NULL REFERENCES products (sku),
    store_id   TEXT NOT NULL REFERENCES stores (store_id),
    sale_date  TEXT NOT NULL,
    qty        INTEGER NOT NULL CHECK (qty > 0),
    unit_price NUMERIC NOT NULL,
    amount     NUMERIC NOT NULL,
    run_id     TEXT NOT NULL,
    PRIMARY KEY (ticket, sku)
);
CREATE INDEX IF NOT EXISTS idx_sales_store_date ON sales (store_id, sale_date);

CREATE TABLE IF NOT EXISTS rejections (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    source_file TEXT NOT NULL,
    line_no     INTEGER NOT NULL,
    store_id    TEXT NOT NULL,
    rule_name   TEXT NOT NULL,
    detail      TEXT NOT NULL,
    raw_line    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processed_files (
    file_name  TEXT PRIMARY KEY,
    checksum   TEXT NOT NULL,
    run_id     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_runs (
    run_id         TEXT PRIMARY KEY,
    started_at     TEXT NOT NULL,
    finished_at    TEXT NOT NULL,
    files_seen     INTEGER NOT NULL,
    files_loaded   INTEGER NOT NULL,
    lines_read     INTEGER NOT NULL,
    lines_loaded   INTEGER NOT NULL,
    lines_rejected INTEGER NOT NULL,
    status         TEXT NOT NULL
);
