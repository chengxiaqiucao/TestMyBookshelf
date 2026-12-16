-- Sprint3 结构迁移：支持从 sprint2 库幂等升级
-- S1-R01：为 books.storage_status 增加 CHECK 约束（在库/待购买/借入/借出/归档）
-- SQLite 不支持 ALTER TABLE ADD CONSTRAINT，需重建表；由 Python 钩子
-- _ensure_storage_status_check() 幂等执行（含外键关闭/索引重建）。

-- 本脚本仅记录应用入口；实际 DDL 在 database.py 迁移钩子中完成以处理
-- 半升级库与非法值规范化。此处仅维护版本表结构存在性。
CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
