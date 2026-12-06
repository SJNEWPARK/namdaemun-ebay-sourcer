"""백엔드 서버: 검색 · 마진 · eBay 등록 API + 프론트엔드 제공.

실행: python -m backend.app  →  http://127.0.0.1:8765
"""
from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import ebay
from .margin import evaluate
from .sources import heydome, ndmarket

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="남대문 액세서리 소싱 → eBay")
FRONTEND = Path(__file__).resolve().parents[1] / "frontend" / "index.html"
SOURCES = {"heydome": heydome.search, "ndmarket": ndmarket.search}
MODULES = {"heydome": heydome, "ndmarket": ndmarket}


@app.get("/api/session/{source}")
async def session(source: str):
    """사업자 회원 로그인 상태 확인."""
    if source not in MODULES:
        raise HTTPException(400, "source는 heydome 또는 ndmarket")
    return {"source": source, "logged_in": await MODULES[source].logged_in()}


@app.post("/api/login/{source}")
async def login(source: str):
    """로그인 창을 띄운다. 사업자등록 후 최초 1회만 하면 세션이 저장된다."""
    if source not in MODULES:
        raise HTTPException(400, "source는 heydome 또는 ndmarket")
    ok = await MODULES[source].login()
    return {"source": source, "logged_in": ok}


@app.get("/")
def index():
    return FileResponse(FRONTEND)


@app.get("/api/trend")
async def trend(limit: int = 120):
    """사업자 없이 쓰는 게스트 트렌드 수집 (사진·상품명만, 가격 없음)."""
    products = await heydome.guest_trends(limit)
    return {"count": len(products),
            "keywords": heydome.trend_summary(products),
            "products": [p.to_dict() for p in products]}


@app.get("/api/search")
async def search(source: str, keyword: str, limit: int = 60):
    if source not in SOURCES:
        raise HTTPException(400, "source는 heydome 또는 ndmarket")
    try:
        products = await SOURCES[source](keyword, limit)
    except RuntimeError as exc:
        raise HTTPException(401, str(exc))
    # 마진 좋은 순 정렬
    products.sort(key=lambda p: (p.margin.profit_krw if p.margin else 0), reverse=True)
    return {"count": len(products), "products": [p.to_dict() for p in products]}


class MarginRequest(BaseModel):
    wholesale_krw: int
    title_ko: str = ""
    material: str = ""


@app.post("/api/margin")
def margin(req: MarginRequest):
    return evaluate(req.wholesale_krw, req.title_ko, req.material).__dict__


class ListRequest(BaseModel):
    products: list[dict]
    quantity: int = 5


@app.post("/api/list")
async def list_products(req: ListRequest):
    """선택 상품을 eBay에 등록. 키가 없으면 CSV를 돌려준다."""
    if not ebay.has_keys():
        return Response(
            ebay.to_file_exchange_csv(req.products), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=ebay_upload.csv"})
    results = []
    for product in req.products:
        try:
            results.append(await ebay.list_product(product, req.quantity))
        except Exception as exc:  # 상품별로 실패를 모아 보고
            results.append({"sku": product.get("sku"), "error": str(exc)})
    return {"results": results}


@app.get("/api/ebay/auth-url")
def ebay_auth_url():
    if not ebay.has_keys():
        raise HTTPException(400, ".env에 EBAY_APP_ID/CERT_ID/RUNAME을 먼저 넣으세요.")
    return {"url": ebay.auth_url()}


class CodeRequest(BaseModel):
    code: str


@app.post("/api/ebay/exchange-code")
async def ebay_exchange(req: CodeRequest):
    await ebay.exchange_code(req.code)
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
