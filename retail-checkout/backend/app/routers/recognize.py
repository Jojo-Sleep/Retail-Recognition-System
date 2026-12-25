import logging
from fastapi import APIRouter, UploadFile, File, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..recognizer import recognize
from ..models import Product
from ..deps import ok, fail
from ..schemas import RecognizeOut

router = APIRouter(prefix='/api/recognize', tags=['识别'])
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024 # 单张图片上限 10MB

def _enrich_with_price(db: Session, result: RecognizeOut):
    '''为识别结果批量补充价格信息：优先按模型类别索引关联商品，命中后按商品名称输出'''
    class_ids = {it.class_id for it in result.items if it.class_id is not None}
    barcodes = {it.barcode for it in result.items if it.barcode}
    names = {it.name for it in result.items if it.name}
    by_class = {}
    by_barcode = {}
    by_name = {}
    if class_ids:
        for p in db.query(Product).filter(Product.model_idx.in_(class_ids)).all():
            by_class[p.model_idx] = p
    if barcodes:
        for p in db.query(Product).filter(Product.barcode.in_(barcodes)).all():
            by_barcode[p.barcode] = p
    if names:
        for p in db.query(Product).filter(Product.name.in_(names)).all():
            by_name[p.name] = p
    out = []
    for it in result.items:
        # 1) 类别索引关联（商品改名后仍可稳定命中）
        p = by_class.get(it.class_id) if it.class_id is not None else None
        if not p and it.barcode:        # 2) 兜底：条码
            p = by_barcode.get(it.barcode)
        if not p:                       # 3) 兜底：商品名完全一致
            p = by_name.get(it.name)
        out.append(
            {
                # 命中商品后以商品名称为准展示，未命中保留模型原始标签
                "name": p.name if p else it.name,
                "barcode": it.barcode,
                "confidence": it.confidence,
                "box": it.box,
                "class_id": it.class_id,
                "product_id": p.id if p else None,
                "sale_price": float(p.sale_price) if p else None,
            }
        )
    return out

def _read_image(file: UploadFile):
    '''校验上传文件，返回 (图片字节, 错误响应)'''
    if file.content_type and not file.content_type.startswith("image/"):
        return None, fail(1006, "仅支持 JPG / PNG 等图片文件")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        return None, fail(1006, "文件为空")
    if len(data) > MAX_UPLOAD_BYTES:
        return None, fail(1006, "图片不能超过 10MB")
    return data, None

def _recognize(data: bytes):
    '''识别失败时返回可读提示，避免直接抛 500'''
    try:
        return recognize(data), None
    except Exception:
        logger.exception("识别失败")
        return None, fail(1006, "识别失败，请确认图片可正常打开", status=400)

@router.post("/camera")
def camera(file: UploadFile = File(...), db: Session = Depends(get_db)):
    data, err = _read_image(file)
    if err:
        return err
    result, err = _recognize(data)
    if err:
        return err
    return ok(_enrich_with_price(db, result))

@router.post("/upload")
def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    data, err = _read_image(file)
    if err:
        return err
    result, err = _recognize(data)
    if err:
        return err
    return ok(_enrich_with_price(db, result))
