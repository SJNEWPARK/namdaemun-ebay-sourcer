"""상품 데이터 구조."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field

from .margin import Margin, evaluate

CATEGORIES = {
    "earring": {"name_ko": "귀걸이", "ebay_id": 50647, "noun": "Earrings"},
    "necklace": {"name_ko": "목걸이", "ebay_id": 155101, "noun": "Necklace"},
    "ring": {"name_ko": "반지", "ebay_id": 102511, "noun": "Ring"},
    "bracelet": {"name_ko": "팔찌", "ebay_id": 102568, "noun": "Bracelet"},
}
KEYWORDS = {
    "earring": ["귀걸이", "이어링", "귀찌", "피어싱", "이어커프"],
    "necklace": ["목걸이", "네크리스", "펜던트", "초커"],
    "ring": ["반지", "링"],
    "bracelet": ["팔찌", "뱅글"],
}


def guess_category(title_ko: str) -> str:
    for key, words in KEYWORDS.items():
        if any(w in title_ko for w in words):
            return key
    return "earring"


@dataclass
class Product:
    source: str                 # heydome | ndmarket
    title_ko: str
    wholesale_krw: int
    image_url: str = ""
    detail_url: str = ""
    shop: str = ""
    material: str = ""
    moq: str = ""               # 최소주문수량 표기
    category: str = ""
    title_en: str = ""          # 사람이 검수·수정하는 영문 Title
    margin: Margin | None = None

    def __post_init__(self):
        if not self.category:
            self.category = guess_category(self.title_ko)
        if self.margin is None and self.wholesale_krw > 0:
            self.margin = evaluate(self.wholesale_krw, self.title_ko, self.material)
        if not self.title_en:
            noun = CATEGORIES[self.category]["noun"]
            self.title_en = f"Korean Fashion {noun} for Women Dainty Jewelry Gift"

    @property
    def sku(self) -> str:
        raw = f"{self.source}|{self.detail_url}|{self.title_ko}"
        return "NDM-" + hashlib.md5(raw.encode()).hexdigest()[:10].upper()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["sku"] = self.sku
        data["ebay_category_id"] = CATEGORIES[self.category]["ebay_id"]
        return data
