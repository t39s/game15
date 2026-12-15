"""Smoke test of the Pages files on a fresh narrow mobile viewport."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import re
import sys
from playwright.sync_api import sync_playwright, expect

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root)) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 375, "height": 667}, is_mobile=True, has_touch=True, reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            url = f"http://127.0.0.1:{server.server_port}"
            assert page.goto(url + "/").ok
            expect(page.locator("main footer")).to_have_text(re.compile(r"^Версия \d+\.\d+\.\d+$"))
            expect(page.locator("main footer")).to_be_visible()
            assert page.locator("main footer").bounding_box()["y"] < 667
            assert page.locator("body").evaluate("(body) => body.scrollWidth <= document.documentElement.clientWidth")
            assert page.request.get(url + "/moon.webp").ok
            cells = page.locator("#grid > *")
            expect(cells).to_have_count(16)
            before = cells.all_text_contents()
            page.get_by_role("button", name=re.compile(r"можно передвинуть")).first.tap()
            after = cells.all_text_contents()
            assert before != after, "Legal tap did not change the board"
            page.reload()
            expect(cells).to_have_count(16)
            assert cells.all_text_contents() == after, "Reload did not preserve the game"
            page.get_by_role("button", name="Правила игры").tap()
            with page.expect_navigation():
                page.get_by_role("link", name="Тренажер навыков").tap()
            assert page.url.endswith("/trainer.html")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
print("Mobile smoke passed: version, layout, legal move, reload, trainer")
