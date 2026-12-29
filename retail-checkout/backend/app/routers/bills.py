import logging
import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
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

# 历史账单列表（仅已结算账单，支持单号搜索与结算日期筛选）
@router.get("")
def list_bills(
    keyword: str = '',
    start_date: str = '',
    end_date: str = '',
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    conds = [Bill.status == 'paid']
    kw = keyword.strip()
    if kw:
        conds.append(Bill.bill_no.like(f"%{kw}%"))
    # 日期筛选按结算时间，异常数据（paid_at 为空）用创建时间兜底
    t = func.coalesce(Bill.paid_at, Bill.created_at)
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            return fail(1006, "开始日期格式应为 YYYY-MM-DD")
        conds.append(t >= start)
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
        except ValueError:
            return fail(1006, "结束日期格式应为 YYYY-MM-DD")
        conds.append(t < end)

    total = db.query(func.count(Bill.id)).filter(*conds).scalar() or 0
    amount = float(db.query(
        func.coalesce(func.sum(Bill.total_amount), 0)
    ).filter(*conds).scalar() or 0)
    bills = (db.query(Bill).filter(*conds)
             .order_by(t.desc(), Bill.id.desc())
             .offset((page - 1) * page_size).limit(page_size).all())

    counts = {}
    ids = [b.id for b in bills]
    if ids:
        counts = dict(
            db.query(BillItem.bill_id, func.coalesce(func.sum(BillItem.quantity), 0))
            .filter(BillItem.bill_id.in_(ids)).group_by(BillItem.bill_id).all()
        )

    def _fmt(dt):
        return dt.strftime('%Y-%m-%d %H:%M:%S') if dt else None

    return ok({
        "total": int(total),
        "total_amount": round(amount, 2),
        "page": page,
        "page_size": page_size,
        "items": [{
            "id": b.id,
            "bill_no": b.bill_no,
            "status": b.status,
            "payment_method": b.payment_method,
            "total_amount": float(b.total_amount),
            "item_count": int(counts.get(b.id, 0)),
            "created_at": _fmt(b.created_at),
            "paid_at": _fmt(b.paid_at),
        } for b in bills],
    })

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
        "created_at": bill.created_at.strftime('%Y-%m-%d %H:%M:%S') if bill.created_at else None,
        "paid_at": bill.paid_at.strftime('%Y-%m-%d %H:%M:%S') if bill.paid_at else None,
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
