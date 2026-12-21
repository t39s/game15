"""Mobile UI smoke for the exact build sent to Preview."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import re
import sys
from playwright.sync_api import sync_playwright, expect

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
one = "1,2,3,4,5,6,7,8,9,10,11,12,13,14,0,15"
unsolvable = "2,1,3,4,5,6,7,8,9,10,11,12,13,14,0,15"
hard = "0,12,14,13,15,11,9,10,3,7,6,2,4,8,5,1"

def board(page, selector):
    return [int(value or "0") for value in page.locator(selector).all_text_contents()]

def check_inputs(browser, url):
    """Test actual focus after a dialog closes, including WebKit's programmatic focus."""
    ctx = browser.new_context(viewport={"width":375,"height":670}, is_mobile=True,
                              has_touch=True, reduced_motion="reduce")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/")

    def ring(selector, visible, wrapper=None):
        target = page.locator(selector)
        expect(target).to_be_focused()
        style = (page.locator(wrapper) if wrapper else target).evaluate(
            "el => getComputedStyle(el).outlineStyle")
        assert (style not in ("none", "hidden")) == visible, (theme, selector, style)

    for theme in ("poster", "study", "tuning", "halo"):
        page.evaluate("theme => localStorage.setItem('game15.theme.v1', theme)", theme)
        page.goto(url + "/")
        for action in (page.tap, page.click):
            action("#new")
            ring("#no", False)
            action("#no")
            ring("#new", False)
            page.keyboard.press("Enter")
            ring("#no", True)
            page.keyboard.press("Enter")
            ring("#new", True)
        if theme in ("poster", "study"):
            assert page.locator("#new").evaluate("el => parseFloat(getComputedStyle(el).outlineOffset) >= 0")
        # A pen changes the modality even while the button keeps focus.
        page.locator("#new").dispatch_event("pointerdown", {"pointerType":"pen"})
        ring("#new", False)
        page.keyboard.press("Tab")
        page.keyboard.press("Shift+Tab")
        ring("#new", True)
        page.tap("#help")
        ring("#show-rules", False)
        page.tap("#show-rules")
        ring("#rules .ok", False)
        page.keyboard.press("Escape")
        ring("#help", True)
        page.keyboard.press("Enter")
        ring("#show-rules", True)
        page.tap("#show-themes")
        ring("#themes .menu-close", False)
        page.keyboard.press("Tab")
        ring("#themes .choice:first-child", True)
        page.keyboard.press("Escape")
        ring("#help", True)

        page.goto(url + "/solver.html#task=" + one)
        page.tap("#solve")
        expect(page.locator("#play")).to_be_visible(timeout=10000)
        ring("#play", False)
        page.keyboard.press("Tab")
        ring("#next", True)
        page.keyboard.press("Enter")
        expect(page.locator("#next")).to_be_disabled()
        ring("#play", True)
        page.click("#replace")
        ring("#paste", False)

        page.goto(url + "/trainer.html")
        page.tap("#reset")
        page.locator("#skill").focus()
        ring("#skill", False, ".picker:has(#skill)")
        page.keyboard.press("Tab")
        ring("#exercise", True, ".picker:has(#exercise)")
        page.keyboard.press("Tab")
        ring("#board .tile:focus", True)
        page.keyboard.press("Enter")
        expect(page.locator("#count")).to_have_text("1")
        ring("#board .tile:focus", True)
        page.tap("#progressDetails summary")
        page.locator("#progressDetails summary").focus()
        ring("#progressDetails summary", False)
        page.keyboard.press("Enter")
        ring("#progressDetails summary", True)
    assert not errors, errors
    ctx.close()

def check_game_task(browser, url):
    ctx = browser.new_context(viewport={"width":375,"height":667}, is_mobile=True,
                              has_touch=True, reduced_motion="reduce")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/")
    key = "game15.lunar.v1"
    initial = list(map(int, one.split(",")))
    solved = [*range(1,16),0]
    for theme in ("poster", "study", "tuning", "halo"):
        page.evaluate("theme => localStorage.setItem('game15.theme.v1', theme)", theme)
        page.once("dialog", lambda dialog: dialog.accept())
        page.goto(url + "/?test=" + theme + "#task=" + one)
        assert board(page, "#grid > *") == initial
        assert page.evaluate("key => JSON.parse(localStorage.getItem(key)).openingDistance", key) == 1
        assert page.evaluate("location.hash") == ""
        assert page.evaluate("phase") == 0
        expect(page.locator("#moon")).to_be_visible()
        page.tap("#grid .n15")
        expect(page.locator("h1")).to_have_text("Готово!")
        assert page.evaluate("phase") == 1
        page.reload()
        assert board(page, "#grid > *") == solved
    saved = page.evaluate("key => localStorage.getItem(key)", key)
    for task in (unsolvable, one.replace("14,0","13,0"), "1,2", "", one + "&task=" + one):
        page.goto(url + "/?invalid=1#task=" + task)
        expect(page.locator("#notice")).to_contain_text("Некорректная")
        assert board(page, "#grid > *") == solved
        assert page.evaluate("key => localStorage.getItem(key)", key) == saved
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.goto(url + "/?cancel=1#task=" + one)
    assert board(page, "#grid > *") == solved
    assert page.evaluate("key => localStorage.getItem(key)", key) == saved
    page.once("dialog", lambda dialog: dialog.accept())
    page.evaluate("task => location.hash = 'task=' + task", one)
    expect(page.locator("#grid .hole")).to_have_count(1)
    page.wait_for_function("() => location.hash === ''")
    assert board(page, "#grid > *") == initial
    assert not errors, errors
    ctx.close()


def check_upgrade(browser, url):
    # Captured from 0.2.2 after a game move, a completed exercise and a
    # second attempt with a demonstration, undo history and an open hint.
    game = {"version":1, "board":[7,12,0,5,11,15,9,2,6,13,8,3,1,14,4,10], "openingDistance":43}
    skills = {
        "version":1,
        "records":{
            "blank-left":{"attempts":1,"completed":1,"best":4,"bestIndependent":None,"rank":1},
            "blank-edge":{"attempts":1,"completed":0,"best":None,"bestIndependent":None,"rank":0},
        },
        "active":{
            "id":"blank-edge", "b":[4,2,1,3,0,5,6,7,8,9,10,11,12,13,14,15],
            "h":[[0,2,1,3,4,5,6,7,8,9,10,11,12,13,14,15]],
            "hints":1,"demo":2,"show":True,"moves":3,"recorded":False,
        },
    }
    ctx = browser.new_context()
    page = ctx.new_page()
    page.goto(url + "/")
    saved = {"game15.lunar.v1":game, "game15.skills.v1":skills}
    page.evaluate("""saved => {
        for (const [k,v] of Object.entries(saved)) localStorage.setItem(k, JSON.stringify(v));
    }""", saved)
    page.reload()
    assert board(page, "#grid > *") == game["board"]
    page.goto(url + "/trainer.html")
    for _ in range(2):
        expect(page.locator("#progress")).to_have_text("1 / 17")
        expect(page.locator("#count")).to_have_text("3")
        expect(page.locator("#board .hint")).to_have_count(1)
        assert board(page, "#board .tile > span:first-child") == skills["active"]["b"]
        for key, value in saved.items():
            assert page.evaluate("key => JSON.parse(localStorage.getItem(key))", key) == value
        page.reload()
    page.click("#undo")
    assert board(page, "#board .tile > span:first-child") == skills["active"]["h"][0]
    ctx.close()


with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root)) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            ctx = browser.new_context(viewport={"width":375,"height":667}, is_mobile=True, has_touch=True, reduced_motion="reduce")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            url = f"http://127.0.0.1:{server.server_port}"
            assert page.goto(url + "/").ok
            release = "Версия 0.3.1-rc.1"
            expect(page.locator("main footer")).to_have_text(release)
            expect(page.locator("main footer")).to_be_visible()
            assert page.locator("main footer").bounding_box()["y"] < 667
            def check_layout():
                boxes = [page.locator(sel).bounding_box() for sel in
                         ("#grid", "#new", "main .game-version small", "#help")]
                field, restart, version, help_button = boxes
                width, height = (page.viewport_size[k] for k in ("width", "height"))
                assert all(0 <= b['x'] <= width - b['width'] + 1 and
                           0 <= b['y'] <= height - b['height'] + 1 for b in boxes), boxes
                assert field['y'] + field['height'] <= restart['y'], boxes
                assert restart['y'] + restart['height'] <= version['y'], boxes
                assert min(restart["height"], help_button["width"], help_button["height"]) >= 44
                expect(page.locator("#help svg")).to_be_visible()

            check_layout()
            expect(page.locator("main")).to_have_class("face k2")
            assert page.locator("body").evaluate("(body) => body.scrollWidth <= document.documentElement.clientWidth")
            assert page.request.get(url + "/moon.webp").ok
            cells = page.locator("#grid > *")
            expect(cells).to_have_count(16)
            before = board(page, "#grid > *")
            page.get_by_role("button", name=re.compile(r"можно передвинуть")).first.tap()
            current = board(page, "#grid > *")
            assert before != current
            page.reload()
            expect(cells).to_have_count(16)
            assert board(page, "#grid > *") == current

            def menu():
                page.get_by_role("button", name="Меню", exact=True).tap()
                return page.get_by_role("dialog", name="Меню")

            def check_dialog(dialog):
                expect(dialog).to_be_visible()
                assert dialog.evaluate("""dialog => {
                    const title = dialog.querySelector('header > :first-child').getBoundingClientRect();
                    const close = dialog.querySelector('.menu-close').getBoundingClientRect();
                    return title.right <= close.left && dialog.scrollWidth <= dialog.clientWidth &&
                        dialog.scrollHeight <= dialog.clientHeight + 1 &&
                        [...dialog.querySelectorAll('button, a')].every(el => {
                            const r = el.getBoundingClientRect();
                            return Math.min(r.width, r.height) >= 44 && r.left >= 0 && r.top >= 0 &&
                                r.bottom <= innerHeight && r.right <= innerWidth;
                        });
                }""")

            m = menu()
            close = m.locator(".menu-close").bounding_box()
            assert min(close["width"], close["height"]) >= 44
            assert m.locator("nav").locator("button, a").all_text_contents() == [
                "Правила игры", "Тренажёр навыков", "Решатель задач", "Оформление"]
            m.get_by_role("button", name="Правила игры").tap()
            rules = page.get_by_role("dialog", name="Правила игры")
            expect(rules).to_be_visible()
            expect(rules.locator("#moon-created")).to_have_text("Создано ChatGPT 6.3 Astra. 12, 15 и 16 декабря 2026.", use_inner_text=True)
            expect(rules.get_by_role("link", name="Тренажёр навыков")).to_have_count(0)
            rules.get_by_role("button", name="OK").tap()
            # A theme change must not restart the game or reset lunar progress.
            page.set_viewport_size({"width":375,"height":575})
            saved = page.evaluate("localStorage.getItem('game15.lunar.v1')")
            active = "poster"
            for name, css in [("study","k4"), ("tuning","k1"), ("halo","k5"), ("poster","k2")]:
                m = menu()
                check_dialog(m)
                if active == "tuning":
                    page.set_viewport_size({"width":390,"height":664})
                    expect(m).to_have_css("height", "664px")
                    check_dialog(m)
                    page.set_viewport_size({"width":375,"height":575})
                    expect(m).to_have_css("height", "575px")
                m.get_by_role("button", name="Оформление").tap()
                check_dialog(page.locator("#themes"))
                choices = page.locator("#themes .choice")
                expect(choices).to_have_count(4)
                expect(page.locator(".choice[aria-pressed=true]")).to_have_attribute("data-theme", active)
                for choice in choices.all():
                    assert choice.locator(".board > *").all_text_contents() == [str(n or "") for n in current]
                    assert choice.bounding_box()["y"] + choice.bounding_box()["height"] <= 575
                    expect(choice.locator("canvas")).to_be_visible()
                page.locator(f'.choice[data-theme="{name}"]').tap()
                expect(page.locator("main")).to_have_class("face " + css)
                expect(page.locator("dialog[open]")).to_have_count(0)
                check_layout()
                menu().get_by_role("button", name="Правила игры").tap()
                expect(rules.locator(".rule-art")).to_be_visible()
                expect(rules.locator(".text p")).to_have_count(3)
                expect(rules.get_by_role("link")).to_have_count(2)
                assert rules.evaluate("e => e.scrollTop === 0 && e.scrollWidth <= e.clientWidth")
                rules.get_by_role("button", name="OK").tap()
                expect(rules).to_be_hidden()
                page.tap("#new")
                check_dialog(page.locator("#ask"))
                assert page.locator("#no").bounding_box()["y"] == page.locator("#yes").bounding_box()["y"]
                page.tap("#no")
                assert page.evaluate("localStorage.getItem('game15.lunar.v1')") == saved
                page.reload()
                expect(page.locator("main")).to_have_class("face " + css)
                assert board(page, "#grid > *") == current
                # The solver reads the same theme without touching the game.
                family = page.locator("main").evaluate("el => getComputedStyle(el).fontFamily.split(',')[0]")
                with page.expect_navigation():
                    menu().get_by_role("link", name="Решатель задач").tap()
                expect(page.locator("html")).to_have_attribute("data-theme", name)
                assert page.locator("h1").evaluate("el => getComputedStyle(el).fontFamily.split(',')[0]") == family
                heading_style = """el => {
                    const style = getComputedStyle(el);
                    return [style.fontSize, style.fontWeight, style.letterSpacing, style.lineHeight];
                }"""
                solver_heading = page.locator("h1").evaluate(heading_style)
                assert board(page, "#board .cell") == current
                page.goto(url + "/solver.html#task=" + one)
                page.tap("#solve")
                expect(page.locator("#count")).to_have_text("Ход 0 из 1", timeout=10000)
                expect(page.locator("#cue, #board .lit")).to_have_count(0)
                field = page.locator("#board").bounding_box()
                meter = page.locator("#meter").bounding_box()
                if name == "poster":
                    assert meter["y"] + meter["height"] <= field["y"]
                else:
                    assert field["y"] + field["height"] <= meter["y"]
                assert page.locator("footer").evaluate("el => el.getBoundingClientRect().bottom <= innerHeight")
                assert page.locator("nav button").evaluate_all(
                    "buttons => buttons.length === 5 && buttons.every(b => Math.min(b.offsetHeight,b.offsetWidth)>=44)")
                if name in ("poster", "halo"):
                    page.set_viewport_size({"width":430,"height":591})
                    assert page.locator("#replace").evaluate("e => e.getBoundingClientRect().bottom <= innerHeight")
                    page.set_viewport_size({"width":375,"height":575})
                    if name == "halo":
                        play = page.locator("#play").bounding_box()
                        assert abs(play["height"] - play["width"]) < 1
                page.tap("#last")
                expect(page.locator("#cue, #board .lit")).to_have_count(0)
                assert board(page, "#board .cell") == [*range(1,16),0]
                with page.expect_navigation():
                    page.get_by_role("link", name="К игре").tap()
                assert board(page, "#grid > *") == current
                # The trainer uses the same theme and keeps the selected drill on reload.
                with page.expect_navigation():
                    menu().get_by_role("link", name="Тренажёр навыков").tap()
                expect(page.locator("html")).to_have_attribute("data-theme", name)
                assert page.locator("h1").evaluate("el => getComputedStyle(el).fontFamily.split(',')[0]") == family
                assert page.locator("h1").evaluate(heading_style) == solver_heading
                expect(page.locator("#board .legal")).to_have_count(0)
                expect(page.locator("#board .lock")).to_have_count(1)
                expect(page.locator("#board .destination")).to_have_count(1)
                expect(page.locator("#board .hint")).to_have_count(0)
                assert page.locator("#step").evaluate("el => el.getBoundingClientRect().bottom <= innerHeight")
                assert page.locator(".controls button, .tile, select").evaluate_all(
                    "items => items.every(e => Math.min(e.offsetHeight,e.offsetWidth) >= 44)")
                page.tap("#hint")
                expect(page.locator(".tile.hint")).to_have_accessible_name("Плитка 3, подсказка вниз")
                expect(page.locator("#hintLabel")).to_have_text("Плитка 3")
                page.reload()
                expect(page.locator(".tile.hint .direction")).to_have_count(1)
                page.tap(".tile.hint")
                expect(page.locator("#remaining")).to_have_text("3")
                page.tap("#reset")
                with page.expect_navigation():
                    page.get_by_role("link", name="К игре").tap()
                assert page.evaluate("localStorage.getItem('game15.lunar.v1')") == saved
                active = name
            page.set_viewport_size({"width":375,"height":667})
            with page.expect_navigation():
                menu().get_by_role("link", name="Тренажёр навыков").tap()
            assert page.url.endswith("/trainer.html")
            expect(page.locator("main footer")).to_have_text(release)
            expect(page.get_by_role("heading", name="Тренажёр навыков", level=1)).to_be_visible()
            expect(page.locator("#board .tile")).to_have_count(16)
            assert page.locator("body").evaluate("(body) => body.scrollWidth <= document.documentElement.clientWidth")
            assert page.locator("#hint").bounding_box()["y"] + page.locator("#hint").bounding_box()["height"] <= 667
            assert page.locator("#hint").bounding_box()["height"] >= 44
            assert page.locator("#step").bounding_box()["height"] >= 44
            expect(page.locator("#explain")).not_to_have_attribute("open", "")
            page.locator("#explain summary").tap()
            expect(page.locator("#tip")).to_be_visible()
            expect(page.locator("#progress")).to_have_text("0 / 17")
            expect(page.locator("#independentCount")).to_have_text("0 / 17")
            expect(page.locator("#optimalCount")).to_have_text("0 / 17")
            expect(page.locator("#record")).to_be_hidden()
            page.locator("#progressDetails summary").tap()
            expect(page.locator("#record")).to_have_text("Не пройдено")
            expect(page.locator("#bestIndependent")).to_have_text("—")
            expect(page.locator("#attempts")).to_be_visible()
            old_exercise = page.locator("#exercise").input_value()
            old_remaining = int(page.locator("#remaining").inner_text())
            page.get_by_role("button", name="Подсказка", exact=True).tap()
            expect(page.locator("#hintText")).to_contain_text("Оптимальный ход")
            expect(page.locator("#board .hint")).to_have_count(1)
            page.get_by_role("button", name="Показать ход", exact=True).tap()
            expect(page.locator("#count")).to_have_text("1")
            expect(page.locator("#remaining")).to_have_text(str(old_remaining - 1))
            page.reload()
            assert page.locator("#exercise").input_value() == old_exercise
            expect(page.locator("#count")).to_have_text("1")
            page.get_by_role("button", name="Отмена", exact=True).tap()
            expect(page.locator("#count")).to_have_text("2")
            expect(page.locator("#remaining")).to_have_text(str(old_remaining))
            page.get_by_role("button", name="Заново", exact=True).tap()
            expect(page.locator("#count")).to_have_text("0")
            page.get_by_role("button", name="Следующее упражнение", exact=True).tap()
            assert page.locator("#exercise").input_value() != old_exercise
            assert page.evaluate("window.scrollY === 0")
            page.set_viewport_size({"width":320,"height":568})
            page.select_option("#skill", "4")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.set_viewport_size({"width":375,"height":667})
            # Check completion, persisted rank, and the next exercise action.
            page.select_option("#skill", "3")
            expect(page.locator("#board .lock")).to_have_count(12)
            expect(page.locator("#board .goal")).to_have_count(3)
            expect(page.locator("#board .empty.correct")).to_have_count(1)
            for _ in range(3):
                page.tap("#step")
            y = page.locator("#board").bounding_box()["y"]
            step = page.locator("#step").bounding_box()
            page.tap("#step")
            assert abs(page.locator("#board").bounding_box()["y"] - y) < 1
            page.touchscreen.tap(step["x"] + step["width"]/2, step["y"] + step["height"]/2)
            expect(page.locator("#exercise")).to_have_value("0")
            expect(page.locator("#status")).to_contain_text("с помощью")
            expect(page.locator("#progress")).to_have_text("1 / 17")
            page.reload()
            expect(page.locator("#progress")).to_have_text("1 / 17")
            expect(page.locator("#remaining")).to_have_text("0")
            expect(page.locator("#independentCount")).to_have_text("0 / 17")
            expect(page.locator("#optimalCount")).to_have_text("0 / 17")
            if not page.locator("#progressDetails").evaluate("(details) => details.open"):
                page.locator("#progressDetails summary").tap()
            expect(page.locator("#record")).to_have_text("С помощью")
            expect(page.locator("#bestMoves")).to_have_text("4")
            expect(page.locator("#bestIndependent")).to_have_text("—")
            expect(page.locator("#exerciseMinimum")).to_have_text("4")
            expect(page.locator("#demoCount")).to_have_text("4")
            expect(page.locator("#clearProgress")).to_be_visible()
            page.once("dialog", lambda dialog: dialog.dismiss())
            page.locator("#clearProgress").tap()
            expect(page.locator("#progress")).to_have_text("1 / 17")
            expect(page.locator(".controls #next")).to_be_visible()
            page.tap("#next")
            assert page.evaluate("window.scrollY === 0")
            expect(page.locator("#exercise")).to_have_value("1")
            expect(page.locator("#step")).to_be_enabled()
            for tile in (12, 15, 11, 12):
                page.locator("#board").get_by_role("button", name=re.compile(rf"^Плитка {tile}(?:,|$)")).tap()
            expect(page.locator("#progress")).to_have_text("2 / 17")
            expect(page.locator("#independentCount")).to_have_text("1 / 17")
            expect(page.locator("#optimalCount")).to_have_text("1 / 17")
            page.reload()
            expect(page.locator("#independentCount")).to_have_text("1 / 17")
            if not page.locator("#progressDetails").evaluate("(details) => details.open"):
                page.locator("#progressDetails summary").tap()
            expect(page.locator("#record")).to_have_text("Самостоятельно и оптимально")
            expect(page.locator("#bestIndependent")).to_have_text("4")
            page.go_back()
            with page.expect_navigation():
                menu().get_by_role("link", name="Решатель задач").tap()
            assert page.url.endswith("/solver.html#task=" + ",".join(map(str,current)))
            expect(page.get_by_role("button", name="Найти решение")).to_be_visible()
            expect(page.get_by_role("button", name="Отменить")).to_have_count(0)
            assert board(page, "#board .cell") == current
            with page.expect_navigation():
                page.get_by_role("link", name="К игре").tap()
            assert board(page, "#grid > *") == current

            page.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
            assert page.goto(url + "/solver.html").ok
            expect(page.get_by_role("group", name="Полная Луна")).to_be_visible()
            assert page.locator("body").evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgb(250, 249, 244)"
            expect(page.get_by_role("button", name="Заменить задачу")).to_be_hidden()
            expect(page.locator("#task-input")).to_be_hidden()
            page.get_by_role("button", name="Вставить задачу").tap()
            expect(page.locator("#task-input")).to_be_visible()
            expect(page.get_by_text("Нажми и удерживай поле", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Найти решение")).to_be_hidden()
            assert page.locator("body").evaluate("(body) => body.scrollWidth <= document.documentElement.clientWidth")
            # Exercise the standard browser paste event, without granting clipboard access.
            page.locator("#task-input").evaluate("""(el) => {
              const data = new DataTransfer();
              data.setData('text/plain', '1 2 3 4\\n5 6 7 8\\n9 10 11 12\\n13 14 0 15');
              el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:data}));
            }""")
            expect(page.get_by_role("group", name="Поле 4 на 4")).to_be_visible()
            assert board(page, "#board .cell") == list(map(int,one.split(",")))
            assert page.url.endswith("#task=" + one)
            page.get_by_role("button", name="Найти решение").tap()
            expect(page.get_by_text("Ход 0 из 1")).to_be_visible(timeout=10000)
            assert page.locator("#count").bounding_box()["y"] < page.locator("#play").bounding_box()["y"]
            assert page.locator("#replace").bounding_box()["y"] > page.locator("#play").bounding_box()["y"]
            assert page.locator("#replace").bounding_box()["y"] + page.locator("#replace").bounding_box()["height"] <= 667
            assert page.locator("body").evaluate("(body) => body.scrollWidth <= document.documentElement.clientWidth")
            expect(page.locator("#board .lit")).to_have_count(0)
            expect(page.locator("footer")).to_have_text(release)
            normal = page.locator("#board .cell").first
            highlighted = page.locator("#board .lit")
            hole = page.locator("#board .empty")
            def solver_shadow_pixel():
                return page.locator("#moon").evaluate("(el) => Array.from(el.getContext('2d').getImageData(180, 180, 1, 1).data)")
            page.wait_for_function("""() => document.querySelector('#moon').getContext('2d').getImageData(180,180,1,1).data[3] === 255""")
            shade = solver_shadow_pixel()
            def check_shadow(actual, lit):
                gray = [71, 89, 107]
                assert actual[3] == lit[3] == 255
                assert all(abs(actual[i] - (gray[i] * 0.9 + lit[i] * 0.1)) <= 2 for i in range(3)), (actual, lit)
                assert actual[:3] != gray and actual[:3] != lit[:3]
            assert normal.evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgba(255, 254, 250, 0.72)"
            assert hole.evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgba(0, 0, 0, 0)"
            assert hole.evaluate("(el) => getComputedStyle(el).boxShadow") == "none"
            assert normal.evaluate("(e) => getComputedStyle(e).opacity") == "1"
            page.clock.install()
            page.clock.pause_at(page.evaluate("new Date(Date.now()+2000).toISOString()"))
            page.locator("#next").evaluate("(el) => el.click()")
            assert highlighted.inner_text() == "15"
            assert highlighted.evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgb(220, 48, 19)"
            assert highlighted.evaluate("(e) => getComputedStyle(e).opacity") == "1"
            page.clock.run_for(499)
            assert page.locator("#count").inner_text() == "Ход 0 из 1"
            assert highlighted.inner_text() == "15"
            page.clock.run_for(1)
            assert page.locator("#count").inner_text() == "Решено · 1 ход"
            assert highlighted.count() == 0
            page.clock.resume()
            page.wait_for_function("""() => document.querySelector('#moon').getContext('2d').getImageData(180,180,1,1).data[3] === 255""")
            lit_center = solver_shadow_pixel()
            check_shadow(shade, lit_center)
            original_center = page.evaluate("""async () => {
                const photo = new Image();
                photo.src = 'moon.webp';
                await photo.decode();
                const normal = document.createElement('canvas');
                normal.width = normal.height = 360;
                const ink = normal.getContext('2d');
                ink.drawImage(photo,0,0,360,360);
                return [...ink.getImageData(180,180,1,1).data];
            }""")
            assert sum(lit_center[:3]) > sum(original_center[:3]) * 1.15
            assert board(page, "#board .cell") == [*range(1,16),0]
            page.clock.pause_at(page.evaluate("new Date(Date.now()+2000).toISOString()"))
            page.locator("#prev").evaluate("(el) => el.click()")
            assert highlighted.evaluate("el => getComputedStyle(el, '::after').content") == "none"
            assert highlighted.inner_text() == "15"
            page.clock.run_for(499)
            assert page.locator("#count").inner_text() == "Решено · 1 ход"
            page.clock.run_for(1)
            assert page.locator("#count").inner_text() == "Ход 0 из 1"
            assert highlighted.count() == 0
            page.clock.resume()
            assert solver_shadow_pixel() == shade
            assert board(page, "#board .cell") == list(map(int,one.split(",")))
            page.get_by_role("button", name="Воспроизвести").tap()
            expect(page.locator("#board .lit")).to_have_text("15", timeout=2500)
            expect(page.get_by_text("Решено · 1 ход", exact=True)).to_be_visible(timeout=3500)
            expect(page.locator("#board .empty")).to_be_visible()

            page.get_by_role("button", name="Повторить сначала").tap()
            page.get_by_role("button", name="Заменить задачу").tap()
            expect(page.get_by_role("group", name="Полная Луна")).to_be_visible()
            expect(page.locator("#paste")).to_be_focused()
            expect(page.locator("#replay")).to_be_hidden()
            assert page.url.endswith("/solver.html")
            page.reload()
            expect(page.locator("#empty-title")).to_be_visible()
            page.wait_for_function("""() => document.querySelector('#moon').getContext('2d').getImageData(180,180,1,1).data[3] === 255""")
            assert solver_shadow_pixel() == lit_center

            page.goto(url + "/solver.html#task=1,2,3,4,5,6,7,8,9,10,0,12,13,14,11,15")
            page.get_by_role("button", name="Найти решение").tap()
            expect(page.get_by_text("Ход 0 из 2", exact=True)).to_be_visible(timeout=10000)
            expect(page.locator("#cue, #board .lit")).to_have_count(0)
            page.get_by_role("button", name="Следующий ход").tap()
            expect(page.get_by_text("Ход 1 из 2", exact=True)).to_be_visible()
            expect(page.locator("#cue, #board .lit")).to_have_count(0)
            split = page.locator("#moon").evaluate("""el => {
                const paint = el.getContext('2d');
                return [90,176,180,184,270].map(x => Array.from(paint.getImageData(x,180,1,1).data));
            }""")
            page.get_by_role("button", name="Следующий ход").tap()
            expect(page.get_by_text("Решено · 2 хода", exact=True)).to_be_visible()
            full = page.locator("#moon").evaluate("""el => {
                const paint = el.getContext('2d');
                return [90,176,180,184,270].map(x => Array.from(paint.getImageData(x,180,1,1).data));
            }""")
            check_shadow(split[0], full[0])
            assert split[-1] == full[-1], (split, full)
            def shadow_weight(observed, bright):
                gray = [71, 89, 107]
                i = max(range(3), key=lambda k: abs(bright[k] - gray[k]))
                return (bright[i] - observed[i]) / (bright[i] - gray[i])
            weights = [shadow_weight(s, f) for s, f in zip(split[1:-1], full[1:-1])]
            assert 0.58 < weights[0] < 0.8 and .35 < weights[1] < .51 and .08 < weights[2] < .28, weights

            page.goto(url + "/solver.html#task=" + one.replace("14,0","13,0"))
            expect(page.get_by_text("Числа не должны повторяться.", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Найти решение")).to_be_hidden()
            page.goto(url + "/solver.html#task=" + unsolvable)
            expect(page.get_by_text("Эту задачу нельзя собрать.")).to_be_visible()
            expect(page.get_by_role("group", name="Поле 4 на 4")).to_be_visible()
            expect(page.get_by_role("button", name="Найти решение")).to_be_hidden()
            page.goto(url + "/solver.html#task=1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,0")
            expect(page.get_by_text("Задача уже решена.")).to_be_visible()
            page.goto(url + "/solver.html#task=" + hard)
            page.get_by_role("button", name="Найти решение").tap()
            page.get_by_role("button", name="Отменить").tap()
            expect(page.get_by_text("Поиск отменён.")).to_be_visible()
            page.get_by_role("button", name="Найти решение").tap()
            page.get_by_role("button", name="Заменить задачу").tap()
            expect(page.locator("#search-box")).to_be_hidden()
            expect(page.locator("#empty-title")).to_be_visible()
            page.goto(url + "/solver.html#task=" + hard)
            page.get_by_role("button", name="Найти решение").tap()
            expect(page.get_by_text(re.compile(r"Ход 0 из \d+"))).to_be_visible(timeout=45000)
            count = int(page.locator("#count").inner_text().rsplit(" ",1)[-1])
            assert 80 <= count <= 115
            page.get_by_role("button", name="В конец").tap()
            assert board(page, "#board .cell") == [*range(1,16),0]
            print(f"Hard board: verified solution in {count} moves")
            # A seeded one-move board with start distance 4 is at 75% progress.
            # At the equator x=170 is in shadow for the linear boundary, but
            # would be illuminated by the previous cosine boundary.
            moon_ctx = browser.new_context(viewport={"width":375,"height":667}, is_mobile=True, has_touch=True, reduced_motion="reduce")
            moon_page = moon_ctx.new_page()
            moon_page.add_init_script("""localStorage.setItem('game15.lunar.v1', JSON.stringify({
                version: 1, board: [1,2,3,4,5,6,7,8,9,10,11,12,13,14,0,15], openingDistance:4
            }));""")
            assert moon_page.goto(url + "/").ok
            expect(moon_page.locator("main footer")).to_have_text(release)
            moon_page.wait_for_function("""() => document.querySelector('#moon').getContext('2d').getImageData(238,425,1,1).data[3] === 255""")
            shadows = moon_page.evaluate("""async () => {
                const shown = document.querySelector('#moon');
                const photo = new Image();
                photo.src = 'moon.webp';
                await photo.decode();
                const target = document.createElement('canvas');
                target.width = target.height = shown.width;
                target.getContext('2d').drawImage(photo,0,0,shown.width,shown.height);
                const brightness = (canvas,x) => [...canvas.getContext('2d').getImageData(x,425,1,1).data].slice(0,3).reduce((a,b)=>a+b,0);
                return [170,238].map(x => brightness(shown,x) / Math.max(1,brightness(target,x)));
            }""")
            assert shadows[0] < 0.55 and shadows[1] > 0.9, shadows
            moon_page.tap("#grid .n15")
            expect(moon_page.locator("h1")).to_have_text("Готово!")
            moon_page.tap("#new")
            expect(moon_page.locator("h1")).to_have_text("Пятнадцать")
            restarted = board(moon_page, "#grid > *")
            moon_page.tap("#new")
            moon_page.tap("#yes")
            assert board(moon_page, "#grid > *") != restarted
            moon_ctx.close()
            check_inputs(browser, url)
            check_upgrade(browser, url)
            check_game_task(browser, url)
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
print("Mobile smoke passed: game and solver themes, no unsolicited hints, layout, restart, menu, rules, trainer, transfer, persistence, paste, validation, cancel and replay")
