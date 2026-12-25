from fastapi.responses import JSONResponse
from typing import Any

# 错误码约定：0 成功；1001 商品不存在；1002 库存不足；1003 账单状态错误；
# 1004 条码重复；1005 结算失败；1006 图片不合法或识别失败；1007 商品被账单/销售记录引用无法删除
def ok(data: Any = None, message: str = "success"):
    return {"code": 0, "message": message, "data": data}

def fail(code: int, message: str, status: int = 400):
    return JSONResponse(
        status_code = status,
        content={"code": code, "message": message, 'data': None},
        )
