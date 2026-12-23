-- Sprint5 结构迁移（schema v4）：为 books 表增加 rating 列（自评星级，默认 3）
-- 由 Python 钩子 _migrate_sprint5() / _add_column_if_missing() 幂等执行，
-- 兼容已存在该列的半升级库；本脚本记录迁移内容与版本表结构。

CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 等价 DDL（仅当列缺失时执行）：
-- ALTER TABLE books ADD COLUMN rating INTEGER DEFAULT 3;
