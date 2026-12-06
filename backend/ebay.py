"""eBay 등록: OAuth + Inventory API.

.env 에 EBAY_APP_ID / EBAY_CERT_ID / EBAY_RUNAME 이 있어야 한다.
처음 한 번은 브라우저에서 eBay 로그인·동의 후 refresh token을 저장한다.
키가 없으면 File Exchange CSV 생성으로 대체한다.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
from pathlib import Path

import httpx

TOKEN_FILE = Path(__file__).resolve().parents[1] / ".ebay_token.json"
API = "https://api.ebay.com"
SCOPES = "https://api.ebay.com/oauth/api_scope/sell.inventory"


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def has_keys() -> bool:
    return bool(_env("EBAY_APP_ID") and _env("EBAY_CERT_ID") and _env("EBAY_RUNAME"))


def auth_url() -> str:
    return (
        "https://auth.ebay.com/oauth2/authorize"
        f"?client_id={_env('EBAY_APP_ID')}&redirect_uri={_env('EBAY_RUNAME')}"
        f"&response_type=code&scope={SCOPES}"
    )


async def exchange_code(code: str) -> dict:
    basic = base64.b64encode(f"{_env('EBAY_APP_ID')}:{_env('EBAY_CERT_ID')}".encode()).decode()
    async with httpx.AsyncClient() as client:
        res = await client.post(
            f"{API}/identity/v1/oauth2/token",
            headers={"Authorization": f"Basic {basic}",
                     "Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "authorization_code", "code": code,
                  "redirect_uri": _env("EBAY_RUNAME")},
        )
        res.raise_for_status()
        token = res.json()
    TOKEN_FILE.write_text(json.dumps(token))
    return token


async def _access_token() -> str:
    if not TOKEN_FILE.exists():
        raise RuntimeError("eBay 인증이 필요합니다. /api/ebay/auth-url 로 로그인 후 코드를 입력하세요.")
    token = json.loads(TOKEN_FILE.read_text())
    basic = base64.b64encode(f"{_env('EBAY_APP_ID')}:{_env('EBAY_CERT_ID')}".encode()).decode()
    async with httpx.AsyncClient() as client:
        res = await client.post(
            f"{API}/identity/v1/oauth2/token",
            headers={"Authorization": f"Basic {basic}",
                     "Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "refresh_token",
                  "refresh_token": token["refresh_token"], "scope": SCOPES},
        )
        res.raise_for_status()
        return res.json()["access_token"]


async def list_product(product: dict, quantity: int = 5, handling_days: int = 4) -> dict:
    """상품 1건을 eBay에 등록한다. 무재고라 핸들링 타임 기본 4일."""
    token = await _access_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
               "Content-Language": "en-US"}
    sku = product["sku"]
    async with httpx.AsyncClient(timeout=30) as client:
        # 1) 인벤토리 아이템
        res = await client.put(
            f"{API}/sell/inventory/v1/inventory_item/{sku}", headers=headers,
            json={
                "availability": {"shipToLocationAvailability": {"quantity": quantity}},
                "condition": "NEW",
                "product": {
                    "title": product["title_en"][:80],
                    "description": f"<p>{product['title_en']}</p><p>Ships from Seoul, South Korea with tracking.</p>",
                    "imageUrls": [product["image_url"]] if product.get("image_url") else [],
                    "aspects": {"Brand": ["Unbranded"], "Department": ["Women"]},
                },
            },
        )
        res.raise_for_status()
        # 2) 오퍼
        res = await client.post(
            f"{API}/sell/inventory/v1/offer", headers=headers,
            json={
                "sku": sku, "marketplaceId": "EBAY_US", "format": "FIXED_PRICE",
                "availableQuantity": quantity,
                "categoryId": str(product["ebay_category_id"]),
                "pricingSummary": {"price": {"value": str(product["margin"]["price_usd"]),
                                              "currency": "USD"}},
                "listingPolicies": {
                    "fulfillmentPolicyId": _env("EBAY_FULFILLMENT_POLICY_ID"),
                    "returnPolicyId": _env("EBAY_RETURN_POLICY_ID"),
                    "paymentPolicyId": _env("EBAY_PAYMENT_POLICY_ID"),
                },
                "merchantLocationKey": _env("EBAY_LOCATION_KEY") or "seoul",
            },
        )
        res.raise_for_status()
        offer_id = res.json()["offerId"]
        # 3) 게시
        res = await client.post(
            f"{API}/sell/inventory/v1/offer/{offer_id}/publish", headers=headers)
        res.raise_for_status()
        return {"sku": sku, "offer_id": offer_id, "listing_id": res.json().get("listingId")}


def to_file_exchange_csv(products: list[dict]) -> bytes:
    """키가 없을 때 쓰는 대체 경로: eBay File Exchange 업로드용 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["*Action(SiteID=US|Country=KR|Currency=USD|Version=1193|CC=UTF-8)",
                     "CustomLabel", "*Category", "*Title", "*ConditionID", "*Description",
                     "*PicURL", "*Quantity", "*Format", "*StartPrice", "*Duration",
                     "*Location", "C:Brand"])
    for p in products:
        writer.writerow(["Add", p["sku"], p["ebay_category_id"], p["title_en"][:80], 1000,
                         f"<p>{p['title_en']}</p>", p.get("image_url", ""), 5,
                         "FixedPrice", p["margin"]["price_usd"], "GTC",
                         "Seoul, South Korea", "Unbranded"])
    return buf.getvalue().encode("utf-8-sig")
