from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

# 商品 新增商品的入参
class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    barcode: Optional[str] = None
    category: Optional[str] = None
    sale_price: float = Field(0, ge=0)
    cost_price: float = Field(0, ge=0)
    stock_in: int = Field(0, ge=0)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("商品名称不能为空")
        return v

    @field_validator("barcode", "category")
    @classmethod
    def blank_to_none(cls, v: Optional[str]) -> Optional[str]:
        '''空串归一为 None，避免第二个空条码触发唯一索引冲突'''
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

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
    quantity: int = Field(1, ge=1, le=999)

class ItemQtyUpdate(BaseModel):
    quantity: int = Field(..., ge=1, le=999)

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
    class_id: Optional[int] = None   # best.pt 类别索引，用于和商品 model_idx 关联

class RecognizeOut(BaseModel):
    items: List[RecognitionItem]
