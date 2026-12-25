import io, random, threading
from pathlib import Path
from .config import settings
from .schemas import RecognitionItem, RecognizeOut

# 权重
MODEL_PATH = Path(__file__).resolve().parents[1] / 'best.pt'
_model = None
_model_lock = threading.Lock()
_infer_lock = threading.Lock()

# DEMO_POOL 里的框坐标基于该虚拟画布，返回前按图片实际尺寸缩放
MOCK_CANVAS = (960, 500)

# mock 演示池：(商品名, 条码, 演示框, best.pt 类别索引)
DEMO_POOL = [
    ("农夫山泉饮用天然水", "6901234567890", [40, 60, 300, 420], 168),
    ("伊利纯牛奶", "6901234567891", [340, 90, 600, 430], 2),
    ("旺仔牛奶", "6901234567892", [650, 50, 930, 450], 1),
]

def _resize_box(box, size):
    '''把演示框坐标换算到图片实际像素，统一前后端的坐标基准'''
    w, h = size
    sx, sy = w / MOCK_CANVAS[0], h / MOCK_CANVAS[1]
    return [int(box[0] * sx), int(box[1] * sy), int(box[2] * sx), int(box[3] * sy)]

def _open_image(image_bytes: bytes):
    '''打开图片并按 EXIF 方向转正，保证检测框与浏览器展示方向一致'''
    from PIL import Image, ImageOps
    img = Image.open(io.BytesIO(image_bytes))
    return ImageOps.exif_transpose(img)

def _mock_recognize(image_bytes: bytes) -> RecognizeOut:
    with _open_image(image_bytes) as img:
        size = img.size
    picked = random.sample(DEMO_POOL, k=random.randint(1, 3))
    items = [
        RecognitionItem(name=n, barcode=b, confidence=round(random.uniform(.9, .99), 4),
                        box=_resize_box(box, size), class_id=cls_id)
        for n, b, box, cls_id in picked
    ]
    return RecognizeOut(items=items)

def _get_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from PIL import Image
                from ultralytics import YOLO
                model = YOLO(str(MODEL_PATH))
                # 预热一次（使用默认 640 输入尺寸），避免首帧加载+推理超过前端超时
                model.predict(Image.new("RGB", (640, 640)), verbose=False)
                _model = model
    return _model

def warmup() -> bool:
    '''启动阶段预加载模型并完成一次预热推理；mock 模式跳过'''
    if settings.mock_recognition:
        return False
    _get_model()
    return True

def _real_recognize(image_bytes: bytes) -> RecognizeOut:
    img = _open_image(image_bytes).convert("RGB")
    # YOLO 推理非线程安全，串行执行
    with _infer_lock:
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
            class_id=cls_id,
        ))
    return RecognizeOut(items=items)

def recognize(image_bytes: bytes) -> RecognizeOut:
    return _mock_recognize(image_bytes) if settings.mock_recognition else _real_recognize(image_bytes)
