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
