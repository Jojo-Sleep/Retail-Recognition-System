from pydantic import BaseModel, Field
from typing import Optional, List

# 商品 新增商品的入参
class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    barcode: Optional[str] = None
    category: Optional[str] = None
    sale_price: float = Field(0, ge=0)
    cost_price: float = Field(0, ge=0)
    stock_in: int = Field(0, ge=0)

# 返回给前端的商品
class ProductOut(BaseModel):
    id: int
    name: str
    barcode: Optional[str]
    category: Optional[str]
    sale_price: float
    cost_price: float
    stock_in: int
    sold: int
    model_config = {"from_attributes": True}

# 账单
class ItemAdd(BaseModel):
    product_id: int
    quantity: int = Field(1, ge=1)

class ItemQtyUpdate(BaseModel):
    quantity: int = Field(..., ge=1)

# 把账单明细返回给前端
class ItemOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    subtotal: float

class Checkout(BaseModel):
    payment_method: str = Field(..., pattern="^(wechat|alipay|cash)$")

# 识别结果
class RecognitionItem(BaseModel):
    name: str
    barcode: Optional[str] = None
    confidence: float
    box: List[int] = []

class RecognizeOut(BaseModel):
    items: List[RecognitionItem]
