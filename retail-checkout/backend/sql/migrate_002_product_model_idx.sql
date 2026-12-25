-- 已有数据库迁移：给 products 增加 model_idx（best.pt 类别索引），用于识别与商品解耦
USE retail_db;

ALTER TABLE products
  ADD COLUMN model_idx INT NULL COMMENT 'best.pt 类别索引（0-199），识别按此关联商品' AFTER category,
  ADD UNIQUE KEY uk_products_model_idx (model_idx);

-- 回填：按主商品条码对应 xlsx 的 YOLO类别索引（需按实际库执行回填脚本/手工更新）
-- 例：
-- UPDATE products SET model_idx = 168 WHERE barcode = '6921168509256';
-- 全量映射见 200类商品品牌品名识别.xlsx 的「主商品条码」与「YOLO类别索引」两列。
