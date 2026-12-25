import logging
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Bill, BillItem, Product, SalesRecord
from ..deps import ok, fail
from ..schemas import ItemAdd, ItemQtyUpdate, Checkout

router = APIRouter(prefix='/api/bills', tags=['账单'])
logger = logging.getLogger(__name__)

def _recalc_total(db, bill_id):
    '''按明细重算账单总额（Decimal 由数据库聚合，不在调用内 commit）'''
    total = db.query(func.coalesce(func.sum(BillItem.subtotal), 0)).filter(
        BillItem.bill_id == bill_id).scalar()
    bill = db.get(Bill, bill_id)
    if bill:
        bill.total_amount = total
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
    db.add(bill)
    db.commit()
    db.refresh(bill)
    return ok({"id": bill.id, "bill_no": bill.bill_no})

# 获取账单详情
@router.get("/{bill_id}")
def get_bill(bill_id: int, db: Session = Depends(get_db)):
    bill = db.get(Bill, bill_id)
    if not bill:
        return fail(1003, "账单不存在", status=404)
    items = db.query(BillItem).filter(BillItem.bill_id == bill_id).all()
    # 批量取商品，避免逐条明细查询
    pids = {i.product_id for i in items}
    products = {}
    if pids:
        products = {p.id: p for p in db.query(Product).filter(Product.id.in_(pids)).all()}
    return ok({
        "id": bill.id, "bill_no": bill.bill_no,
        "status": bill.status, "payment_method": bill.payment_method,
        "total_amount": float(bill.total_amount),
        "items": [{
            "id": i.id, "product_id": i.product_id,
            "product_name": products[i.product_id].name if i.product_id in products else "",
            "quantity": i.quantity, "unit_price": float(i.unit_price),
            "subtotal": float(i.subtotal),
        } for i in items],
    })

# 添加商品到账单
@router.post("/{bill_id}/items")
def add_item(bill_id: int, body: ItemAdd, db: Session = Depends(get_db)):
    # 锁账单行，避免同一账单并发加同一商品产生重复明细
    bill = db.execute(
        select(Bill).where(Bill.id == bill_id).with_for_update()
    ).scalar_one_or_none()
    if not bill or bill.status != 'open':
        db.rollback()
        return fail(1003, "账单不可编辑")
    p = db.get(Product, body.product_id)
    if not p:
        db.rollback()
        return fail(1001, "商品不存在")
    item = db.query(BillItem).filter(
        BillItem.bill_id == bill_id, BillItem.product_id == body.product_id).first()
    if item:
        item.quantity += body.quantity
        # 按首次加入时的单价快照计算，保证 unit_price * quantity == subtotal
        item.subtotal = item.unit_price * item.quantity
    else:
        item = BillItem(
            bill_id=bill_id,
            product_id=body.product_id,
            quantity=body.quantity,
            unit_price=p.sale_price,
            subtotal=p.sale_price * body.quantity
        )
        db.add(item)
    db.flush()
    _recalc_total(db, bill_id)
    out = _item_out(db, item)
    db.commit()
    return ok(out)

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
    item.subtotal = item.unit_price * item.quantity
    db.flush()
    _recalc_total(db, item.bill_id)
    out = _item_out(db, item)
    db.commit()
    return ok(out)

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
    db.delete(item)
    db.flush()
    _recalc_total(db, bid)
    db.commit()
    return ok(message="删除成功")

# 取消整张未结算账单
@router.delete("/{bill_id}")
def cancel_bill(bill_id: int, db: Session = Depends(get_db)):
    bill = db.execute(
        select(Bill).where(Bill.id == bill_id).with_for_update()
    ).scalar_one_or_none()
    if not bill:
        db.rollback()
        return fail(1003, "账单不存在")
    if bill.status != 'open':
        db.rollback()
        return fail(1003, "账单已结算，无法取消", status=409)
    db.query(BillItem).filter(BillItem.bill_id == bill_id).delete(synchronize_session=False)
    db.delete(bill)
    db.commit()
    return ok(message="账单已取消")

# 结算
@router.post("/{bill_id}/checkout")
def checkout(bill_id: int, body: Checkout, db: Session = Depends(get_db)):
    # 锁账单行：同一账单的并发结算串行化，后到的请求会看到已结算状态
    bill = db.execute(
        select(Bill).where(Bill.id == bill_id).with_for_update()
    ).scalar_one_or_none()
    if not bill or bill.status != 'open':
        db.rollback()
        return fail(1003, "账单不存在或已结算")
    items = db.query(BillItem).filter(BillItem.bill_id == bill_id).all()
    if not items:
        db.rollback()
        return fail(1003, "账单为空")

    # 按商品 id 顺序锁定商品行：既防超卖，也避免多账单并发时死锁
    product_ids = sorted({i.product_id for i in items})
    locked = db.execute(
        select(Product).where(Product.id.in_(product_ids))
        .order_by(Product.id).with_for_update()
    ).scalars().all()
    products = {p.id: p for p in locked}
    for i in items:
        p = products.get(i.product_id)
        if not p:
            db.rollback()
            return fail(1001, "账单中存在已删除的商品")
        if p.stock_in < i.quantity:
            db.rollback()
            return fail(1002, f"{p.name} 库存不足", status=409)

    try:
        for i in items:
            p = products[i.product_id]
            sale_amt = i.unit_price * i.quantity
            cost_amt = p.cost_price * i.quantity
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
        result = {"bill_no": bill.bill_no, "total": float(bill.total_amount)}
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("结算失败 bill_id=%s", bill_id)
        return fail(1005, "结算失败，请稍后重试", status=500)

    return ok(result)
