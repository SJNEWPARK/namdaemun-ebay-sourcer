"""판매가·마진 계산과 상품 선정 기준 경고.

기존 ebay_lister 가격 계산 로직을 가져오고, 2026-12-07 제미나이 상담에서
나온 선정 기준(도매가 마지노선, 소재, 사진)을 경고 규칙으로 넣었다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# 기본 비용 가정 (설정에서 바꿀 수 있게 dict로 받는다)
DEFAULTS = {
    "exchange_rate": 1400,
    "ebay_fee_pct": 15.0,          # Jewelry & Watches
    "international_fee_pct": 1.45, # 한국 셀러 → 해외 구매자
    "sales_tax_pct": 7.0,
    "per_order_fee_usd": 0.40,
    "per_order_fee_usd_small": 0.30,
    "payoneer_fee_pct": 2.0,       # 공식 범위 1~4%, 실제 요율 확인 후 수정
    "shipping_krw": 6000,          # 미국행 3PL/K-Packet 가정
    "extra_cost_krw": 0,
    "target_margin_pct": 30.0,
    "min_price_usd": 9.99,
}

GOOD_MATERIALS = ["써지컬", "스테인리스", "925", "실버", "은", "신주", "brass", "silver", "stainless"]
RISKY_MATERIALS = ["합금", "alloy"]


@dataclass
class Margin:
    price_usd: float
    profit_krw: int
    margin_pct: float
    grade: str                     # 좋음 / 보통 / 비추천
    warnings: list[str] = field(default_factory=list)


def _fees(price_usd: float, p: dict) -> float:
    rate = (p["ebay_fee_pct"] + p["international_fee_pct"]) / 100
    order_total = price_usd * (1 + p["sales_tax_pct"] / 100)
    fixed = p["per_order_fee_usd_small"] if order_total <= 10 else p["per_order_fee_usd"]
    return price_usd * (1 + p["sales_tax_pct"] / 100) * rate + fixed


def breakdown(price_usd: float, wholesale_krw: float, p: dict) -> tuple[int, float]:
    fx = p["exchange_rate"]
    after_ebay = price_usd - _fees(price_usd, p)
    payout = after_ebay * (1 - p["payoneer_fee_pct"] / 100) * fx
    profit = payout - wholesale_krw - p["shipping_krw"] - p["extra_cost_krw"]
    margin = profit / (price_usd * fx) * 100 if price_usd > 0 else 0.0
    return round(profit), round(margin, 1)


def suggest_price(wholesale_krw: float, p: dict) -> float:
    """목표 마진율을 맞추는 .99 끝자리 판매가."""
    fx = p["exchange_rate"]
    rate = (p["ebay_fee_pct"] + p["international_fee_pct"]) / 100
    denom = (1 - (1 + p["sales_tax_pct"] / 100) * rate) * (1 - p["payoneer_fee_pct"] / 100) \
        - p["target_margin_pct"] / 100
    if denom <= 0:
        return 0.0
    cost = wholesale_krw + p["shipping_krw"] + p["extra_cost_krw"]
    raw = (cost / fx + p["per_order_fee_usd"] * (1 - p["payoneer_fee_pct"] / 100)) / denom
    price = max(math.ceil(raw) - 0.01, p["min_price_usd"])
    return round(price, 2)


def evaluate(wholesale_krw: float, title_ko: str = "", material: str = "",
             settings: dict | None = None) -> Margin:
    p = {**DEFAULTS, **(settings or {})}
    price = suggest_price(wholesale_krw, p)
    profit, margin = breakdown(price, wholesale_krw, p)
    warnings: list[str] = []

    if wholesale_krw > 7000:
        warnings.append("도매가 7,000원 초과 — 중국 셀러와 가격 경쟁 어려움")
    elif wholesale_krw > 5000:
        warnings.append("도매가 5,000원 초과 — 권장 구간(3,000~5,000원) 밖")
    if price > 25:
        warnings.append("판매가 $25 초과 — 타겟 구간($15~25) 밖")

    text = f"{title_ko} {material}".lower()
    if any(m in text for m in RISKY_MATERIALS) and not any(m in text for m in GOOD_MATERIALS):
        warnings.append("일반 합금 소재 — 금속 알러지·반품 리스크")
    if "모델" in text or "착용샷" in text:
        warnings.append("모델 착용샷 가능 — 초상권 확인 필요")

    if wholesale_krw <= 5000 and margin >= 30 and not warnings:
        grade = "좋음"
    elif margin >= 20 and wholesale_krw <= 7000:
        grade = "보통"
    else:
        grade = "비추천"
    return Margin(price_usd=price, profit_krw=profit, margin_pct=margin,
                  grade=grade, warnings=warnings)
