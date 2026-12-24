from fastapi import APIRouter, UploadFile, File, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..recognizer import recognize
from ..models import Product
from ..deps import ok
from ..schemas import RecognizeOut

router = APIRouter(prefix='/api/recognize', tags=['识别'])

def _enrich_with_price(db: Session, result: RecognizeOut):
    '''为识别结果添加价格信息'''
    out = []
    for it in result.items:
        p = None
        if it.barcode:       # 优先匹配条形码
            p = db.query(Product).filter(Product.barcode == it.barcode).first()
        if not p:           # 匹配商品名
            p = db.query(Product).filter(Product.name == it.name).first()
        out.append(
            {
                "name": it.name,
                "barcode": it.barcode,
                "confidence": it.confidence,
                "box": it.box,
                "product_id": p.id if p else None,
                "sale_price": float(p.sale_price) if p else None,
            }
        )
    return out

@router.post("/camera")
def camera(file: UploadFile = File(...), db: Session = Depends(get_db)):
    result = recognize(file.file.read())
    return ok(_enrich_with_price(db, result))

@router.post("/upload")
def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    result = recognize(file.file.read())
    return ok(_enrich_with_price(db, result))



