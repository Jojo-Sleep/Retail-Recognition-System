from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..database import get_db
from ..models import SalesRecord, Product
from ..deps import ok

router = APIRouter(prefix='/api/reports', tags=['报表'])

def _range(period: str):
    now = datetime.now()
    if period == 'today':
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == 'week':
        start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0)  # 本周一零点
    elif period == 'month':
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else: # year
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, now

# 汇总（销售额/成本/利润/毛利率）
@router.get("/summary")
def summary(period: str = 'today', db: Session = Depends(get_db)):
    start, end = _range(period)
    rows = db.query(SalesRecord).filter(SalesRecord.created_at.between(start, end)).all()
    sale = sum(float(r.sale_amount) for r in rows)
    cost = sum(float(r.cost_amount) for r in rows)
    profit = sale - cost
    return ok({
        "sales": sale,
        "cost": cost,
        "profit": profit,
        "margin": round(profit / sale * 100, 2) if sale else 0
    })
    
# 销售趋势（按时间分桶）
@router.get("/trend")
def trend(period: str = 'today', db: Session = Depends(get_db)):
    start, end = _range(period)
    rows = db.query(SalesRecord).filter(SalesRecord.created_at.between(start, end)).all()
    buckets = {}
    for r in rows:
        key = r.created_at.strftime("%H:00") if period == 'today' else r.created_at.strftime("%m-%d")
        buckets[key] = buckets.get(key, 0) + float(r.sale_amount)
    return ok([{"label": k, "sales": round(v, 2)} for k, v in sorted(buckets.items())]) 

#  四档利润统计（今日/近一周/近一月/本年）
@router.get("/profit")
def profit(db: Session = Depends(get_db)):
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = now - timedelta(days=7)
    month_start = now - timedelta(days=30)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    def _sum(start):
        rows = db.query(SalesRecord).filter(SalesRecord.created_at >= start).all()
        return round(sum(float(r.profit) for r in rows), 2)


    return ok({"today": _sum(today_start), "week": _sum(week_start),
               "month": _sum(month_start), "year": _sum(year_start)})

# 商品销售排行
@router.get("/ranking")
def ranking(period: str = 'today', db: Session = Depends(get_db)):
    start, end = _range(period)
    rows = (db.query(Product.name,
                    func.sum(SalesRecord.quantity).label("qty"),
                    func.sum(SalesRecord.sale_amount).label("sale"),
                    func.sum(SalesRecord.profit).label("profit"))
                .join(SalesRecord, SalesRecord.product_id == Product.id)
                .filter(SalesRecord.created_at.between(start, end))
                .group_by(Product.id).order_by(func.sum(SalesRecord.profit).desc()).all())
    return ok([{"name": r.name, "qty": int(r.qty),
                "sale": float(r.sale), "profit": float(r.profit)} for r in rows])