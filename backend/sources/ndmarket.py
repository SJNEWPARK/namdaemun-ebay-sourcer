"""남도마켓(ndmarket.co.kr) 상품 검색.

로그인(ceo.ndmarket.co.kr) 후 검색 결과에서 제목·가격·이미지·링크를 뽑는다.
사이트 구조가 바뀌면 SELECTORS만 고치면 된다.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from playwright.async_api import async_playwright

from ..models import Product
from .base import check_login, do_login, open_page, wait_for_login

BASE = "https://www.ndmarket.co.kr"
LOGIN_URL = "https://ceo.ndmarket.co.kr/retail/login"
SEARCH_URL = "https://ceo.ndmarket.co.kr/retail/search?keyword={keyword}"

CARD_SELECTORS = ["[class*='product']", "[class*='goods']", "[class*='item-card']", "li"]
TITLE_SELECTORS = ["[class*='title']", "[class*='name']", "a"]
PRICE_SELECTORS = ["[class*='price']"]


def _price(text: str) -> int:
    m = re.search(r"([0-9][0-9,]*)\s*원", text or "")
    return int(m.group(1).replace(",", "")) if m else 0


async def search(keyword: str, limit: int = 60) -> list[Product]:
    async with async_playwright() as pw:
        context, page = await open_page(pw)
        await page.goto(SEARCH_URL.format(keyword=quote(keyword)), wait_until="domcontentloaded")
        if "login" in page.url:
            await page.goto(LOGIN_URL)
            if not await wait_for_login(page, "login"):
                await context.close()
                raise RuntimeError("남도마켓 로그인이 필요합니다. 열린 브라우저에서 로그인 후 다시 검색하세요.")
            await page.goto(SEARCH_URL.format(keyword=quote(keyword)), wait_until="domcontentloaded")
        await page.wait_for_timeout(2500)

        products: list[Product] = []
        seen: set[str] = set()
        for sel in CARD_SELECTORS:
            cards = await page.query_selector_all(sel)
            for card in cards[: limit * 2]:
                text = (await card.inner_text()).strip()
                price = _price(text)
                if not price:
                    continue
                title = ""
                for tsel in TITLE_SELECTORS:
                    el = await card.query_selector(tsel)
                    if el:
                        title = (await el.inner_text()).strip().split("\n")[0]
                        if len(title) >= 4:
                            break
                if not title or title in seen:
                    continue
                seen.add(title)
                img = await card.query_selector("img")
                image_url = await img.get_attribute("src") if img else ""
                link = await card.query_selector("a")
                href = await link.get_attribute("href") if link else ""
                products.append(Product(
                    source="ndmarket", title_ko=title[:80], wholesale_krw=price,
                    image_url=image_url or "",
                    detail_url=href if href and href.startswith("http") else BASE + (href or ""),
                ))
                if len(products) >= limit:
                    break
            if products:
                break
        await context.close()
        return products


async def login() -> bool:
    """사업자등록 후 최초 1회: 로그인 창을 띄워 세션을 저장한다."""
    return await do_login(LOGIN_URL)


async def logged_in() -> bool:
    return await check_login(SEARCH_URL.format(keyword='귀걸이'))
