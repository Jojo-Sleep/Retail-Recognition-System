from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from ..database import get_db
from ..models import Product, BillItem, SalesRecord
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

# 分类列表（供前端筛选下拉动态渲染）
@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    rows = (db.query(Product.category)
              .filter(Product.category.isnot(None), Product.category != "")
              .distinct().order_by(Product.category).all())
    return ok([r[0] for r in rows])

#  列表（搜索 + 筛选 + 分页）
@router.get("")
def list_products(keyword: str = "", category: str = "",
                  page: int = Query(1, ge=1),
                  page_size: int = Query(10, ge=1, le=100),
                  db: Session = Depends(get_db)):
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

# 删除商品
@router.delete("/{pid}")
def delete_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        return fail(1001, "商品不存在")
    # 保护历史数据：已被账单明细或销售流水引用的商品不允许删除
    if db.query(BillItem.id).filter(BillItem.product_id == pid).first():
        return fail(1007, "该商品存在账单记录，无法删除", status=409)
    if db.query(SalesRecord.id).filter(SalesRecord.product_id == pid).first():
        return fail(1007, "该商品存在销售记录，无法删除", status=409)
    try:
        db.delete(p)
        db.commit()
    except IntegrityError:
        db.rollback()
        return fail(1007, "该商品已被账单或销售记录引用，无法删除", status=409)
    return ok(message="删除成功")