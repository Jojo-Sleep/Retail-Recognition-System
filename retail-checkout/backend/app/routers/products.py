from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from ..database import get_db
from ..models import Product
from ..schemas import ProductCreate
from ..deps import ok, fail

router = APIRouter(prefix='/api/products', tags=['商品'])

# 商品对象转字典
def row_to_dict(p):
    return {
        "id": p.id,
        "name": p.name,
        "barcode": p.barcode,
        "category": p.category,
        "sale_price": float(p.sale_price),
        "cost_price": float(p.cost_price),
        "stock_in": p.stock_in,
        "sold": p.sold
    }

#  列表（搜索 + 筛选 + 分页）
@router.get("")
def list_products(keyword: str = "", category: str = "", page: int = 1,
                  page_size: int = 10, db: Session = Depends(get_db)):
    q = db.query(Product)
    if keyword:
        q = q.filter(Product.name.like(f"%{keyword}%") | Product.barcode.like(f"%{keyword}%"))
    if category and category != "全部分类":
        q = q.filter(Product.category == category)
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return ok(
        {
            "total": total,
            "items": [row_to_dict(p) for p in rows]
        }
    )

# 新增商品
@router.post("")
def create_product(body: ProductCreate, db: Session = Depends(get_db)):
    p = Product(**body.model_dump())
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return fail(1004, "条码已存在")
    db.refresh(p)
    return ok(row_to_dict(p))

# 编辑商品
@router.put("/{pid}")
def update_product(pid: int, body: ProductCreate, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        return fail(1001, "商品不存在")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return fail(1004, "条码已存在")
    db.refresh(p)
    return ok(row_to_dict(p))