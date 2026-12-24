from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import recognize, bills, products, reports

app = FastAPI(title="零售商品识别结算系统")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (recognize, bills, products, reports):
    app.include_router(r.router)

@app.get("/api/health")
def health():
    return {"status": "ok"}
