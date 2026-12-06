"""헤이도매 게스트 트렌드 수집.

사업자등록이 없으면 도매 가격을 볼 수 없다(2026-12-07 확인).
게스트 페이지(main/guest.php)에서 신상 사진·상품명만 수집해
트렌드(소재·스타일 키워드 빈도)를 파악하는 용도다.
가격은 화면에서 수동 입력하면 마진을 계산한다.
사업자 인증 후에는 search()로 실제 가격까지 가져온다.
"""
from __future__ import annotations

import re
from collections import Counter
from urllib.parse import quote

from playwright.async_api import async_playwright

from ..models import Product
from .base import check_login, do_login, open_page, wait_for_login

BASE = "https://www.heydome.co.kr"
LOGIN_URL = f"{BASE}/member/login.php"
GUEST_URL = f"{BASE}/main/guest.php"
SEARCH_URL = BASE + "/goods/goods_search.php?keyword={keyword}"

TREND_WORDS = ["925", "실버", "써지컬", "골드", "로즈골드", "진주", "큐빅", "하트",
               "리본", "꽃", "플라워", "체인", "링", "후프", "드롭", "스터드",
               "미니멀", "심플", "볼드", "통통", "물결", "옥", "크리스탈", "지르코니아"]


def trend_summary(products: list[Product]) -> list[dict]:
    counter: Counter = Counter()
    for p in products:
        for word in TREND_WORDS:
            if word.lower() in p.title_ko.lower():
                counter[word] += 1
    return [{"keyword": k, "count": v} for k, v in counter.most_common(15)]


async def guest_trends(limit: int = 120) -> list[Product]:
    """게스트 페이지에서 신상 사진·상품명을 수집한다 (가격 없음)."""
    async with async_playwright() as pw:
        context, page = await open_page(pw, headless=True)
        await page.goto(GUEST_URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(2500)
        # 스크롤해서 더 불러오기
        for _ in range(5):
            await page.mouse.wheel(0, 3000)
            await page.wait_for_timeout(800)

        products: list[Product] = []
        seen: set[str] = set()
        images = await page.query_selector_all("img")
        for img in images:
            src = await img.get_attribute("src") or ""
            alt = (await img.get_attribute("alt") or "").strip()
            if not src or "logo" in src.lower() or "banner" in src.lower():
                continue
            title = alt
            if not title:
                parent_text = await img.evaluate(
                    "el => el.closest('li,div,a')?.innerText || ''")
                title = (parent_text or "").strip().split("\n")[0]
            if len(title) < 4 or title in seen:
                continue
            seen.add(title)
            products.append(Product(
                source="heydome-guest", title_ko=title[:80], wholesale_krw=0,
                image_url=src if src.startswith("http") else BASE + src,
                detail_url=GUEST_URL,
            ))
            if len(products) >= limit:
                break
        await context.close()
        return products


def _price(text: str) -> int:
    digits = re.sub(r"[^0-9]", "", text or "")
    return int(digits) if digits else 0


async def search(keyword: str, limit: int = 60) -> list[Product]:
    """사업자 인증 회원 전용: 가격 포함 검색."""
    async with async_playwright() as pw:
        context, page = await open_page(pw)
        await page.goto(SEARCH_URL.format(keyword=quote(keyword)), wait_until="domcontentloaded")
        if "login" in page.url:
            await page.goto(LOGIN_URL)
            if not await wait_for_login(page, "login"):
                await context.close()
                raise RuntimeError("헤이도매 사업자 회원 로그인이 필요합니다.")
            await page.goto(SEARCH_URL.format(keyword=quote(keyword)), wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)

        products: list[Product] = []
        cards = await page.query_selector_all(".goods_list li, .item_list li, [class*='goods'] li")
        for card in cards[:limit]:
            text = (await card.inner_text()).strip()
            price = _price(text)
            title = text.split("\n")[0][:80]
            img = await card.query_selector("img")
            image_url = await img.get_attribute("src") if img else ""
            link = await card.query_selector("a")
            href = await link.get_attribute("href") if link else ""
            if title and price:
                products.append(Product(
                    source="heydome", title_ko=title, wholesale_krw=price,
                    image_url=image_url or "",
                    detail_url=href if href and href.startswith("http") else BASE + (href or ""),
                ))
        await context.close()
        return products


async def login() -> bool:
    """사업자등록 후 최초 1회: 로그인 창을 띄워 세션을 저장한다."""
    return await do_login(LOGIN_URL)


async def logged_in() -> bool:
    return await check_login(BASE + '/')
