import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from .config import settings
from .database import engine
from .recognizer import warmup
from .routers import recognize, bills, products, reports

logger = logging.getLogger("uvicorn.error")

@asynccontextmanager
async def lifespan(app: FastAPI):
    '''应用启动阶段预加载并预热 YOLO 模型，避免首次识别请求等待模型加载'''
    if settings.mock_recognition:
        logger.info("MOCK_RECOGNITION=true，跳过 YOLO 模型预热")
    else:
        try:
            await run_in_threadpool(warmup)
            logger.info("YOLO 模型预热完成，可开始识别")
        except Exception:
            # 预热失败不阻止服务启动，首次识别时会再走懒加载并返回可读提示
            logger.exception("YOLO 模型预热失败，将在首次识别时懒加载")
    yield

app = FastAPI(title="零售商品识别结算系统", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (recognize, bills, products, reports):
    app.include_router(r.router)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    '''把 Pydantic 校验错误包装成统一响应结构'''
    first = exc.errors()[0] if exc.errors() else {}
    field = first.get("loc", [""])[-1]
    message = f"参数校验失败：{field} {first.get('msg', '')}".strip()
    return JSONResponse(status_code=422, content={
        "code": 422, "message": message, "data": None})

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    '''未捕获异常也返回统一结构，避免前端拿到裸 detail'''
    logger.exception("未处理异常 %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={
        "code": 500, "message": "服务器内部错误", "data": None})

@app.get("/api/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("健康检查失败")
        return JSONResponse(status_code=503, content={
            "code": 503, "message": "数据库不可用", "data": None})
    return {"status": "ok"}
