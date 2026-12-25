from sqlalchemy import Column, Integer, String, DateTime, Numeric, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    barcode = Column(String(64), unique=True)
    category = Column(String(64))
    model_idx = Column(Integer, nullable=True, unique=True)  # best.pt 类别索引，识别匹配的稳定键
    sale_price = Column(Numeric(10, 2), default=0)
    cost_price = Column(Numeric(10, 2), default=0)
    stock_in   = Column(Integer, default=0)
    sold       = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)  

class Bill(Base):
    __tablename__ = "bills"
    id             = Column(Integer, primary_key=True, index=True)
    bill_no        = Column(String(32), unique=True, nullable=False)
    status         = Column(String(16), default="open")
    payment_method = Column(String(16))
    total_amount   = Column(Numeric(10, 2), default=0)
    created_at     = Column(DateTime, default=datetime.now)
    paid_at        = Column(DateTime)
    items          = relationship("BillItem", back_populates="bill")


class BillItem(Base):
    __tablename__ = "bill_items"
    id         = Column(Integer, primary_key=True, index=True)
    bill_id    = Column(Integer, ForeignKey("bills.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity   = Column(Integer, default=1)
    unit_price = Column(Numeric(10, 2), nullable=False)
    subtotal   = Column(Numeric(10, 2), nullable=False)
    bill       = relationship("Bill", back_populates="items")


class SalesRecord(Base):
    __tablename__ = "sales_records"
    id          = Column(Integer, primary_key=True, index=True)
    bill_id     = Column(Integer, ForeignKey("bills.id"), nullable=False)
    product_id  = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity    = Column(Integer, nullable=False)
    sale_amount = Column(Numeric(10, 2), nullable=False)
    cost_amount = Column(Numeric(10, 2), nullable=False)
    profit      = Column(Numeric(10, 2), nullable=False)
    created_at  = Column(DateTime, default=datetime.now)

