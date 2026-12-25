-- 已有数据库的约束/索引迁移（新建库直接用 schema.sql 即可，无需执行本文件）
-- 执行前建议先检查是否存在重复明细：
--   SELECT bill_id, product_id, COUNT(*) FROM bill_items GROUP BY bill_id, product_id HAVING COUNT(*) > 1;
--   SELECT bill_id, product_id, COUNT(*) FROM sales_records GROUP BY bill_id, product_id HAVING COUNT(*) > 1;
USE retail_db;

ALTER TABLE bills ADD INDEX idx_bills_status (status);
ALTER TABLE bill_items ADD UNIQUE KEY uk_bill_product (bill_id, product_id);
ALTER TABLE sales_records
  ADD UNIQUE KEY uk_bill_product (bill_id, product_id),
  ADD INDEX idx_sales_created_at (created_at);
