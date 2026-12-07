"""Headless browser UI test for the local trainer board (no visible window)."""

from __future__ import annotations

import chess
import pytest

from chess_ai.browser.browser_process import ChromeLocator
from chess_ai.core.config import Settings
from chess_ai.trainer.engine import BotMove
from chess_ai.trainer.server import TrainerServer

pytestmark = [pytest.mark.integration, pytest.mark.browser]

_GEOMETRY = """() => Array.from(document.querySelectorAll('#board .square'))
    .map(el => { const r = el.getBoundingClientRect();
                return [r.width, r.height]; })"""


class FakeBot:
    label = "FakeBot"
    available = True

    def choose_move(self, fen: str) -> BotMove:
        board = chess.Board(fen)
        move = next(iter(board.legal_moves))
        return BotMove(
            uci=move.uci(),
            san=board.san(move),
            evaluation="+0.10",
            depth=10,
            elapsed_seconds=0.01,
        )

    def close(self) -> None:
        return None


async def test_trainer_ui_layout_coordinates_and_bot_highlight() -> None:
    pytest.importorskip("playwright")
    try:
        executable = str(ChromeLocator().discover().path)
    except Exception:
        pytest.skip("BLOCKED: Chrome is not installed")
    server = TrainerServer(
        Settings(),
        port=0,
        bot=FakeBot(),  # type: ignore[arg-type]
    ).start()
    browser = None
    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=True,
                executable_path=executable,
            )
            page = await browser.new_page(viewport={"width": 1440, "height": 900})

            async def assert_square_board_and_no_page_scroll() -> None:
                geometry = await page.evaluate(_GEOMETRY)
                assert len(geometry) == 64
                for width, height in geometry:
                    assert abs(width - height) <= 1.0, (width, height)
                overflow = await page.evaluate(
                    "() => getComputedStyle(document.documentElement).overflow"
                )
                assert overflow == "hidden"
                scroll_y = await page.evaluate(
                    "() => { window.scrollTo(0, 99999); return window.scrollY; }"
                )
                assert scroll_y == 0

            await page.goto(server.base_url + "/", wait_until="domcontentloaded")
            await page.click("#play-white")
            await page.wait_for_function(
                "() => document.querySelectorAll('#board .square').length === 64"
            )

            for width, height in ((1440, 900), (1280, 720), (1024, 768)):
                await page.set_viewport_size({"width": width, "height": height})
                await page.wait_for_timeout(100)
                await assert_square_board_and_no_page_scroll()

            top_files = await page.evaluate(
                "() => Array.from(document.querySelectorAll('#files-top span'))"
                ".map(el => el.textContent).join('')"
            )
            left_ranks = await page.evaluate(
                "() => Array.from(document.querySelectorAll('#ranks-left span'))"
                ".map(el => el.textContent).join('')"
            )
            assert top_files == "hgfedcba"
            assert left_ranks == "12345678"
            coord_color = await page.evaluate(
                "() => getComputedStyle(document.querySelector('#files-top span')).color"
            )
            assert coord_color == "rgb(253, 224, 71)"

            await page.click('[data-square="e2"]')
            await page.click('[data-square="e4"]')
            # The player move must appear before the bot replies.
            await page.wait_for_function(
                "() => document.querySelector('#player-history')"
                ".textContent.includes('e4')"
            )
            assert "Belum" in await page.inner_text("#bot-history")
            assert await page.inner_text("#turn-label") in {
                "Langkah Anda...",
                "Giliran bot",
            }

            await page.wait_for_function(
                "() => document.querySelectorAll('.bot-from').length === 1",
                timeout=10000,
            )
            assert "e4" in await page.inner_text("#player-history")
            assert "Belum" not in await page.inner_text("#bot-history")
            await assert_square_board_and_no_page_scroll()

            shadow = await page.evaluate(
                """() => {
                    const el = document.querySelector('.bot-from');
                    return el ? getComputedStyle(el).boxShadow : '';
                }"""
            )
            assert "34, 197, 94" in shadow or "22, 197, 94" in shadow
    finally:
        if browser is not None:
            await browser.close()
        server.stop()
