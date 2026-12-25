SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS retail_db DEFAULT CHARACTER SET utf8mb4;
USE retail_db;

-- 1.商品表
CREATE TABLE IF NOT EXISTS products(
   id           INT PRIMARY KEY AUTO_INCREMENT,
   name         VARCHAR(200) NOT NULL COMMENT '商品名称',
   barcode      VARCHAR(64) UNIQUE COMMENT '条形码（唯一）',
   category     VARCHAR(64) COMMENT '分类：饮料/食品/零食',
   model_idx    INT NULL UNIQUE COMMENT 'best.pt 类别索引（0-199），识别按此关联商品',
   sale_price   DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '销售单价',
   cost_price   DECIMAL(10,2) NOT NULL DEFAULT 0 COMMENT '进货价',
   stock_in     INT NOT NULL DEFAULT 0 COMMENT '入库数量',
   sold         INT NOT NULL DEFAULT 0 COMMENT '已售数量',
   created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2.账单主表
CREATE TABLE IF NOT EXISTS bills(
   id           INT PRIMARY KEY AUTO_INCREMENT,
   bill_no      VARCHAR(32) UNIQUE NOT NULL COMMENT '账单号',
   status       VARCHAR(16) NOT NULL DEFAULT 'open' COMMENT '账单状态，open：进行中（可编辑，改数量）,paid：已结算（不可编辑）',
   payment_method VARCHAR(16) COMMENT 'wechat / alipay / cash',
   total_amount DECIMAL(10,2) NOT NULL DEFAULT 0,
   created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
   paid_at      DATETIME COMMENT '结算完成时间',
   KEY idx_bills_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3.账单明细表
CREATE TABLE IF NOT EXISTS bill_items(
   id           INT PRIMARY KEY AUTO_INCREMENT,
   bill_id      INT NOT NULL,
   product_id  INT NOT NULL,
   quantity     INT NOT NULL DEFAULT 1 COMMENT '该商品在这张账单里的数量',
   unit_price   DECIMAL(10,2) NOT NULL COMMENT '加入账单时的单价快照',
   subtotal     DECIMAL(10,2) NOT NULL COMMENT '单个商品小计=单价*数量',
   UNIQUE KEY uk_bill_product (bill_id, product_id),
   FOREIGN KEY (bill_id) REFERENCES bills(id),
   FOREIGN KEY (product_id) REFERENCES products(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4.销售流水表
CREATE TABLE IF NOT EXISTS sales_records(
   id           INT PRIMARY KEY AUTO_INCREMENT,
   bill_id      INT NOT NULL,
   product_id   INT NOT NULL,
   quantity     INT NOT NULL,
   sale_amount  DECIMAL(10,2) NOT NULL COMMENT '这笔销售的销售额 = 单价 × 数量',
   cost_amount  DECIMAL(10,2) NOT NULL COMMENT '这笔销售的成本 = 进货价 × 数量',
   profit       DECIMAL(10,2) NOT NULL COMMENT '利润：sale_amount - cost_amount',
   created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
   UNIQUE KEY uk_bill_product (bill_id, product_id),
   KEY idx_sales_created_at (created_at),
   FOREIGN KEY (bill_id) REFERENCES bills(id),
   FOREIGN KEY (product_id) REFERENCES products(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;