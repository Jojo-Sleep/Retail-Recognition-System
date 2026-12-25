from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, case
from ..database import get_db
from ..models import SalesRecord, Product
from ..deps import ok

router = APIRouter(prefix='/api/reports', tags=['报表'])

Period = Literal['today', 'week', 'month', 'year']

def _range(period: Period):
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

def _prev_range(period: Period, start: datetime):
    '''上一周期区间 [prev_start, prev_end)，用于环比'''
    if period == 'today':
        return start - timedelta(days=1), start
    if period == 'week':
        return start - timedelta(days=7), start
    if period == 'month':
        prev_start = (start - timedelta(days=1)).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0)
        return prev_start, start
    return start.replace(year=start.year - 1), start

def _totals(db: Session, start: datetime, end: datetime):
    sale, cost, profit = db.query(
        func.coalesce(func.sum(SalesRecord.sale_amount), 0),
        func.coalesce(func.sum(SalesRecord.cost_amount), 0),
        func.coalesce(func.sum(SalesRecord.profit), 0),
    ).filter(
        SalesRecord.created_at >= start, SalesRecord.created_at < end
    ).one()
    sale, cost, profit = float(sale), float(cost), float(profit)
    return {
        "sales": sale,
        "cost": cost,
        "profit": profit,
        "margin": round(profit / sale * 100, 2) if sale else 0,
    }

def _growth(cur: float, prev: float):
    return round((cur - prev) / prev * 100, 2) if prev else None

# 汇总（销售额/成本/利润/毛利率 + 环比）
@router.get("/summary")
def summary(period: Period = 'today', db: Session = Depends(get_db)):
    start, end = _range(period)
    cur = _totals(db, start, end)
    p_start, p_end = _prev_range(period, start)
    prev = _totals(db, p_start, p_end)
    return ok({
        **cur,
        "prev": prev,
        "growth": {
            "sales": _growth(cur["sales"], prev["sales"]),
            "cost": _growth(cur["cost"], prev["cost"]),
            "profit": _growth(cur["profit"], prev["profit"]),
        },
        "margin_change": round(cur["margin"] - prev["margin"], 2),
    })

def _bucket_keys(period: Period, start: datetime):
    '''为趋势图补齐完整时间桶，避免无数据区间缺柱'''
    if period == 'today':
        return [f"{h:02d}:00" for h in range(24)]
    if period == 'week':
        return [(start + timedelta(days=i)).strftime("%m-%d") for i in range(7)]
    if period == 'month':
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        days = (next_month - start).days
        return [(start + timedelta(days=i)).strftime("%m-%d") for i in range(days)]
    return [f"{m:02d}月" for m in range(1, 13)]

# 销售趋势（按时间分桶）
@router.get("/trend")
def trend(period: Period = 'today', db: Session = Depends(get_db)):
    start, end = _range(period)
    fmt = '%H:00' if period == 'today' else ('%m' if period == 'year' else '%m-%d')
    rows = (db.query(
                func.date_format(SalesRecord.created_at, fmt).label("k"),
                func.sum(SalesRecord.sale_amount).label("sales"))
            .filter(SalesRecord.created_at >= start, SalesRecord.created_at < end)
            .group_by("k").all())
    got = {}
    for r in rows:
        key = f"{r.k}月" if period == 'year' else r.k
        got[key] = float(r.sales or 0)
    return ok([{"label": k, "sales": round(got.get(k, 0.0), 2)}
               for k in _bucket_keys(period, start)])

#  四档利润统计（今日/近一周/近一月/本年）
@router.get("/profit")
def profit(db: Session = Depends(get_db)):
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = now - timedelta(days=7)
    month_start = now - timedelta(days=30)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    earliest = min(today_start, week_start, month_start, year_start)

    # 单条 SQL 条件聚合，避免四次全表扫描
    row = db.query(
        func.coalesce(func.sum(case((SalesRecord.created_at >= today_start, SalesRecord.profit), else_=0)), 0),
        func.coalesce(func.sum(case((SalesRecord.created_at >= week_start, SalesRecord.profit), else_=0)), 0),
        func.coalesce(func.sum(case((SalesRecord.created_at >= month_start, SalesRecord.profit), else_=0)), 0),
        func.coalesce(func.sum(case((SalesRecord.created_at >= year_start, SalesRecord.profit), else_=0)), 0),
    ).filter(SalesRecord.created_at >= earliest, SalesRecord.created_at <= now).one()

    return ok({"today": round(float(row[0] or 0), 2),
               "week": round(float(row[1] or 0), 2),
               "month": round(float(row[2] or 0), 2),
               "year": round(float(row[3] or 0), 2)})

# 商品销售排行
@router.get("/ranking")
def ranking(period: Period = 'today', limit: int = Query(20, ge=1, le=100),
            db: Session = Depends(get_db)):
    start, end = _range(period)
    rows = (db.query(Product.name,
                    func.sum(SalesRecord.quantity).label("qty"),
                    func.sum(SalesRecord.sale_amount).label("sale"),
                    func.sum(SalesRecord.profit).label("profit"))
                .join(SalesRecord, SalesRecord.product_id == Product.id)
                .filter(SalesRecord.created_at >= start, SalesRecord.created_at < end)
                .group_by(Product.id).order_by(func.sum(SalesRecord.profit).desc())
                .limit(limit).all())
    return ok([{"name": r.name, "qty": int(r.qty),
                "sale": float(r.sale), "profit": float(r.profit)} for r in rows])
