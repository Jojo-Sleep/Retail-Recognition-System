import io, random
from pathlib import Path
from .config import settings
from .schemas import RecognitionItem, RecognizeOut

# 权重
MODEL_PATH = Path(__file__).resolve().parents[1] / 'best.pt'
_model = None

# DEMO_POOL 里的框坐标基于该虚拟画布，返回前按图片实际尺寸缩放
MOCK_CANVAS = (960, 500)

# mock 演示池：商品名与 seed.sql 一致（也是 best.pt 的真实类别名）
DEMO_POOL = [
    ("农夫山泉饮用天然水", "6901234567890", [40, 60, 300, 420]),
    ("伊利纯牛奶", "6901234567891", [340, 90, 600, 430]),
    ("旺仔牛奶", "6901234567892", [650, 50, 930, 450]),
]

def _resize_box(box, size):
    '''把演示框坐标换算到图片实际像素，统一前后端的坐标基准'''
    w, h = size
    sx, sy = w / MOCK_CANVAS[0], h / MOCK_CANVAS[1]
    return [int(box[0] * sx), int(box[1] * sy), int(box[2] * sx), int(box[3] * sy)]

def _mock_recognize(image_bytes: bytes) -> RecognizeOut:
    from PIL import Image
    with Image.open(io.BytesIO(image_bytes)) as img:
        size = img.size
    picked = random.sample(DEMO_POOL, k=random.randint(1, 3))
    items = [
        RecognitionItem(name=n, barcode=b, confidence=round(random.uniform(.9, .99), 4),
                        box=_resize_box(box, size))
        for n, b, box in picked
    ]
    return RecognizeOut(items=items)

def _get_model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO(str(MODEL_PATH))
    return _model

def _real_recognize(image_bytes: bytes) -> RecognizeOut:
    from PIL import Image
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    res = _get_model().predict(img, conf=0.25, verbose=False)[0]
    items = []
    for b in res.boxes:
        x1, y1, x2, y2 = [int(v) for v in b.xyxy[0].tolist()]
        cls_id = int(b.cls[0])
        items.append(RecognitionItem(
            name=res.names[cls_id],
            barcode=None,
            confidence=float(b.conf[0]),
            box=[x1, y1, x2, y2],
        ))
    return RecognizeOut(items=items)

def recognize(image_bytes: bytes) -> RecognizeOut:
    return _mock_recognize(image_bytes) if settings.mock_recognition else _real_recognize(image_bytes)
