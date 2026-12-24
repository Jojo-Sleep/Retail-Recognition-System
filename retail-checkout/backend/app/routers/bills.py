import logging
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Bill, BillItem, Product, SalesRecord
from ..deps import ok, fail
from ..schemas import ItemAdd, ItemQtyUpdate, Checkout

router = APIRouter(prefix='/api/bills', tags=['账单'])
logger = logging.getLogger(__name__)

def _recalc_total(db, bill_id):
    bill = db.get(Bill, bill_id)
    items = db.query(BillItem).filter(BillItem.bill_id == bill_id).all()
    bill.total_amount = sum(float(i.subtotal) for i in items)
    db.commit()
    return bill

def _item_out(db, i):
    p = db.get(Product, i.product_id)
    return {"id": i.id, "product_id": i.product_id,
            "product_name": p.name if p else "",
            "quantity": i.quantity, "unit_price": float(i.unit_price),
            "subtotal": float(i.subtotal)}

@router.post("")
def create_bill(db: Session = Depends(get_db)):
    bill = Bill(bill_no='A' + uuid.uuid4().hex[:6].upper())
    db.add(bill);
    db.commit();
    db.refresh(bill)
    return ok({"id": bill.id, "bill_no": bill.bill_no})

# 获取账单详情
@router.get("/{bill_id}")
def get_bill(bill_id: int, db: Session = Depends(get_db)):
    bill = db.get(Bill, bill_id)
    if not bill:
        return fail(1003, "账单不存在")
    items = db.query(BillItem).filter(BillItem.bill_id == bill_id).all()
    return ok({
        "id": bill.id, "bill_no": bill.bill_no,
        "total_amount": float(bill.total_amount),
        "items": [_item_out(db, i) for i in items],
    })

# 添加商品到账单
@router.post("/{bill_id}/items")
def add_item(bill_id: int, body: ItemAdd, db: Session = Depends(get_db)):
    bill = db.get(Bill, bill_id)
    if not bill or bill.status != 'open':
        return fail(1003, "账单不可编辑")
    p = db.get(Product, body.product_id)
    if not p:
        return fail(1001, "商品不存在")
    item = db.query(BillItem).filter(
        BillItem.bill_id == bill_id, BillItem.product_id == body.product_id).first()
    if item:
        item.quantity += body.quantity
        item.subtotal = float(p.sale_price) * item.quantity
    else:
        item = BillItem(
            bill_id=bill_id,
            product_id=body.product_id,
            quantity=body.quantity,
            unit_price=p.sale_price,
            subtotal=float(p.sale_price) * body.quantity
        )
        db.add(item)
    db.commit()
    _recalc_total(db, bill_id)
    return ok(_item_out(db, item))

# 更新商品数量
@router.patch("/items/{item_id}")
def update_qty(item_id: int, body: ItemQtyUpdate, db: Session = Depends(get_db)):
    item = db.get(BillItem, item_id)
    if not item:
        return fail(1003, "商品明细不存在")
    bill = db.get(Bill, item.bill_id)
    if not bill or bill.status != 'open':
        return fail(1003, "账单不可编辑")
    item.quantity = body.quantity
    item.subtotal = float(item.unit_price) * item.quantity
    db.commit()
    _recalc_total(db, item.bill_id)
    return ok(_item_out(db, item))

# 删除明细
@router.delete("/items/{item_id}")
def remove_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(BillItem, item_id)
    if not item:
        return fail(1003, "明细不存在")
    bill = db.get(Bill, item.bill_id)
    if not bill or bill.status != 'open':
        return fail(1003, "账单不可编辑")
    bid = item.bill_id
    db.delete(item);
    db.commit()
    _recalc_total(db, bid)
    return ok(message="删除成功")

# 结算
@router.post("/{bill_id}/checkout")
def checkout(bill_id: int, body: Checkout, db: Session = Depends(get_db)):
    bill = db.get(Bill, bill_id)
    if not bill or bill.status != 'open':
        return fail(1003, "账单不存在或已结算")
    items = db.query(BillItem).filter(BillItem.bill_id == bill_id).all()
    if not items:
        return fail(1003, "账单为空")

    # 先整体校验库存，避免扣减到一半才发现不足
    products = {}
    for i in items:
        p = db.get(Product, i.product_id)
        if not p:
            return fail(1001, "账单中存在已删除的商品")
        if p.stock_in < i.quantity:
            return fail(1002, f"{p.name} 库存不足", status=409)
        products[i.product_id] = p

    try:
        for i in items:
            p = products[i.product_id]
            sale_amt = float(i.unit_price) * i.quantity
            cost_amt = float(p.cost_price) * i.quantity
            profit = sale_amt - cost_amt
            p.stock_in -= i.quantity
            p.sold += i.quantity
            db.add(SalesRecord(
                bill_id=bill_id,
                product_id=i.product_id,
                quantity=i.quantity,
                sale_amount=sale_amt,
                cost_amount=cost_amt,
                profit=profit
            ))
        bill.status = 'paid'
        bill.payment_method = body.payment_method
        bill.paid_at = datetime.now()
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("结算失败 bill_id=%s", bill_id)
        return fail(1005, "结算失败，请稍后重试", status=500)

    return ok({"bill_no": bill.bill_no, "total": float(bill.total_amount)})
