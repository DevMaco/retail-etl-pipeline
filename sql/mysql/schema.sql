-- Schéma MySQL 8 (exécution Docker)
CREATE TABLE IF NOT EXISTS stores (
    store_id   VARCHAR(8)   PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    city       VARCHAR(60)  NOT NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS products (
    sku        VARCHAR(20)   PRIMARY KEY,
    label      VARCHAR(120)  NOT NULL,
    category   VARCHAR(40)   NOT NULL,
    list_price DECIMAL(10,2) NOT NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS sales (
    ticket     VARCHAR(32)   NOT NULL,
    sku        VARCHAR(20)   NOT NULL,
    store_id   VARCHAR(8)    NOT NULL,
    sale_date  DATE          NOT NULL,
    qty        INT           NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    amount     DECIMAL(12,2) NOT NULL,
    run_id     VARCHAR(32)   NOT NULL,
    PRIMARY KEY (ticket, sku),
    KEY idx_sales_store_date (store_id, sale_date),
    CONSTRAINT fk_sales_product FOREIGN KEY (sku) REFERENCES products (sku),
    CONSTRAINT fk_sales_store FOREIGN KEY (store_id) REFERENCES stores (store_id),
    CONSTRAINT chk_qty CHECK (qty > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS rejections (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    run_id      VARCHAR(32)  NOT NULL,
    source_file VARCHAR(64)  NOT NULL,
    line_no     INT          NOT NULL,
    store_id    VARCHAR(8)   NOT NULL,
    rule_name   VARCHAR(40)  NOT NULL,
    detail      VARCHAR(255) NOT NULL,
    raw_line    VARCHAR(255) NOT NULL,
    KEY idx_rej_file (source_file)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS processed_files (
    file_name  VARCHAR(64) PRIMARY KEY,
    checksum   CHAR(64)    NOT NULL,
    run_id     VARCHAR(32) NOT NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS etl_runs (
    run_id         VARCHAR(32) PRIMARY KEY,
    started_at     VARCHAR(32) NOT NULL,
    finished_at    VARCHAR(32) NOT NULL,
    files_seen     INT NOT NULL,
    files_loaded   INT NOT NULL,
    lines_read     INT NOT NULL,
    lines_loaded   INT NOT NULL,
    lines_rejected INT NOT NULL,
    status         VARCHAR(16) NOT NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;
