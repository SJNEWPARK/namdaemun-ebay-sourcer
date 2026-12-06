"""Playwright 로그인 세션 공통.

헤이도매·남도마켓은 로그인해야 상품과 도매가가 보인다.
사용자가 한 번 직접 로그인하면 세션을 browser_profile/ 에 저장해 재사용한다.
비밀번호는 프로그램이 다루지 않는다.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

PROFILE_DIR = Path(__file__).resolve().parents[2] / "browser_profile"


async def open_page(playwright, headless: bool = False):
    """저장된 로그인 세션으로 브라우저 페이지를 연다."""
    PROFILE_DIR.mkdir(exist_ok=True)
    context = await playwright.chromium.launch_persistent_context(
        str(PROFILE_DIR), headless=headless, locale="ko-KR",
        viewport={"width": 1400, "height": 900},
    )
    page = context.pages[0] if context.pages else await context.new_page()
    return context, page


async def wait_for_login(page, login_url_part: str, timeout_sec: int = 300) -> bool:
    """로그인 페이지에 있으면 사용자가 로그인할 때까지 기다린다."""
    if login_url_part not in page.url:
        return True
    print(f"브라우저에서 로그인해 주세요: {page.url}")
    for _ in range(timeout_sec):
        await asyncio.sleep(1)
        if login_url_part not in page.url:
            return True
    return False


async def check_login(url: str, login_part: str = "login") -> bool:
    """저장된 세션으로 로그인 상태인지 확인한다 (창 안 띄움)."""
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        context, page = await open_page(pw, headless=True)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            await page.wait_for_timeout(1500)
            return login_part not in page.url
        except Exception:
            return False
        finally:
            await context.close()


async def do_login(login_url: str, login_part: str = "login") -> bool:
    """로그인 창을 띄우고 사용자가 로그인할 때까지 기다린다. 세션은 자동 저장."""
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        context, page = await open_page(pw, headless=False)
        await page.goto(login_url, wait_until="domcontentloaded")
        ok = await wait_for_login(page, login_part, timeout_sec=600)
        await context.close()
        return ok
