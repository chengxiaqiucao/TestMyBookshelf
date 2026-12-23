"""Sprint4 验收测试：移动端响应式、图书排序与分页导航、前序遗留故障修复。"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support as sp

CJK = re.compile(r"[\u4e00-\u9fff]+")


def _titles(page):
    return [t.strip() for t in page.locator("table tbody tr td:first-child a").all_inner_texts()]


def _set_created(book_id, ts):
    sp.execute("UPDATE books SET created_at=? WHERE id=?", (ts, book_id))


def _wait_until(predicate, timeout=5.0, interval=0.15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def _submit_book_form(page):
    with page.expect_navigation(wait_until="load") as nav:
        page.click("#bookForm button")
    return nav.value


def _assert_stacked(boxes, label):
    assert len(boxes) >= 2, f"{label} 数量不足"
    first = boxes[0]
    assert first["x"] >= -1 and first["x"] + first["width"] <= 391, f"{label} 超出窄屏宽度: {first}"
    for i, box in enumerate(boxes):
        assert abs(box["x"] - first["x"]) <= 2, f"{label} 未纵向堆叠（x 不一致）: {box} vs {first}"
        assert box["width"] <= 391, f"{label} 宽度超出视口: {box}"
        if i:
            prev = boxes[i - 1]
            assert box["y"] >= prev["y"] + prev["height"] - 1.5, \
                f"{label} 存在重叠或间距异常: {prev} -> {box}"


# ---------------- 1.1 移动端响应式适配 ----------------

def test_s4_01_mobile_navbar_collapse_toggle(page, base_url):
    """TC-S4-01 视口 <992px 时导航折叠为菜单按钮，点击可展开/收起（含语言切换与登录入口）。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(base_url + "/")
    assert not page.locator(".navbar-toggler").is_visible(), "桌面视口下不应显示导航折叠按钮"
    assert page.locator(".navbar-collapse").is_visible(), "桌面视口下导航应保持展开"

    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base_url + "/")
    toggler = page.locator(".navbar-toggler")
    assert toggler.is_visible(), "窄屏下未显示导航折叠按钮"
    collapse = page.locator(".navbar-collapse")
    assert not collapse.is_visible(), "窄屏下导航初始状态应折叠隐藏"
    toggler.click()
    page.wait_for_timeout(500)
    assert collapse.is_visible(), "点击折叠按钮后导航未展开（折叠目标与导航容器不匹配）"
    assert page.locator("a[data-lang-switch]").is_visible(), "展开后的导航未显示语言切换入口"
    assert page.locator('a[href="/logout"]').is_visible(), "展开后的导航未显示退出/登录入口"
    toggler.click()
    page.wait_for_timeout(500)
    assert not collapse.is_visible(), "再次点击折叠按钮后导航未收起"


def test_s4_02_mobile_360_no_horizontal_overflow(page, base_url):
    """TC-S4-02 360px 视口下首页、图书、计划、借阅、统计页面无整体横向溢出。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("窄屏书"))
    plan = sp.seed_plan(uid, book)
    sp.seed_task(uid, plan, sp.unique("窄屏任务"))
    # 长借用人名用于检验借阅表格在窄屏下是否造成页面横向溢出
    sp.seed_loan(uid, book, borrower="B" * 80)
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 360, "height": 800})

    failures = []
    for path in ["/", "/books/", "/plans/", f"/plans/{plan}", "/loans/", "/statistics/"]:
        page.goto(base_url + path)
        page.wait_for_load_state("load")
        metrics = page.evaluate(
            "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})"
        )
        if metrics["sw"] > metrics["iw"] + 1:
            failures.append(f"{path}: scrollWidth={metrics['sw']} > viewport={metrics['iw']}")
    assert not failures, "窄屏页面存在整体横向溢出: " + "; ".join(failures)


def test_s4_03_tables_in_responsive_containers(page, base_url):
    """TC-S4-03 图书列表、借阅记录、阅读计划的表格均位于可横向滚动的响应式容器内。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("表格容器书"))
    plan = sp.seed_plan(uid, book)
    sp.seed_loan(uid, book, borrower="Bob")
    sp.login(page, base_url, username)

    missing = []
    for path in ["/books/", "/loans/", "/plans/"]:
        page.goto(base_url + path)
        wrapped = page.evaluate(
            """() => Array.from(document.querySelectorAll('table')).every(
                t => t.closest('.table-responsive') !== null)"""
        )
        if not wrapped:
            missing.append(path)
    assert not missing, f"以下页面的数据表格未置于 .table-responsive 容器: {missing}"


def test_s4_04_mobile_cards_charts_kanban_stack(page, base_url):
    """TC-S4-04 窄屏下统计卡片、图表卡片、任务看板纵向堆叠且无重叠。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("堆叠书"))
    plan = sp.seed_plan(uid, book)
    sp.seed_task(uid, plan, sp.unique("堆叠任务"), status="未开始")
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 390, "height": 844})

    page.goto(base_url + "/statistics/")
    page.wait_for_selector("#statusChart canvas", timeout=12000)
    stat_cards = [page.locator(".stat-card").nth(i).bounding_box() for i in range(3)]
    _assert_stacked(stat_cards, "统计卡片")
    chart_cards = [page.locator(".chart-card").nth(i).bounding_box() for i in range(3)]
    _assert_stacked(chart_cards, "图表卡片")

    page.goto(base_url + f"/plans/{plan}")
    kanban_cols = [page.locator(".kanban-col").nth(i).bounding_box() for i in range(3)]
    _assert_stacked(kanban_cols, "任务看板列")


def test_s4_05_charts_resize_with_viewport(page, base_url):
    """TC-S4-05 统计图表随视口尺寸变化自动重绘，画布宽度与容器一致且不溢出。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sp.seed_book(uid, sp.unique("缩放图表书"), category="科幻", reading_status="已读")
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(base_url + "/statistics/")
    page.wait_for_selector("#statusChart canvas", timeout=12000)

    def chart_widths():
        return page.evaluate(
            """() => {
                const out = {};
                ['statusChart', 'monthlyChart', 'heatmapChart'].forEach(id => {
                    const el = document.getElementById(id);
                    const inst = (window.echarts && el) ? echarts.getInstanceByDom(el) : null;
                    out[id] = inst ? {instance: Math.round(inst.getWidth()),
                                     container: el.clientWidth} : null;
                });
                return out;
            }"""
        )

    before = chart_widths()
    assert all(v and v["instance"] > 0 for v in before.values()), f"图表未正常初始化: {before}"

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(900)
    after = chart_widths()
    mismatches = [
        f"{cid}: 实例宽度 {v['instance']}px != 容器宽度 {v['container']}px"
        for cid, v in after.items() if not v or abs(v["instance"] - v["container"]) > 2
    ]
    overflow = page.evaluate(
        "() => document.documentElement.scrollWidth > window.innerWidth + 1"
    )
    assert not mismatches, "视口缩小后图表未自动重绘: " + "; ".join(mismatches)
    assert not overflow, "图表缩放后页面出现横向溢出"


def test_s4_06_mobile_form_controls_adapt_and_submit(page, base_url):
    """TC-S4-06 窄屏下输入框、下拉框、按钮宽度自适应且可正常填写与提交。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    search_title = sp.unique("移动表单书")
    sp.seed_book(uid, search_title)
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 390, "height": 844})

    page.goto(base_url + "/books/")
    controls = page.locator('form[action="/books"] input[name="search"], '
                            'form[action="/books"] select[name="sort"], '
                            'form[action="/books"] select[name="order"], '
                            'form[action="/books"] button')
    for i in range(controls.count()):
        box = controls.nth(i).bounding_box()
        assert box and box["x"] >= -1 and box["x"] + box["width"] <= 391, \
            f"图书列表控件超出窄屏视口: {box}"
    page.fill('input[name="search"]', search_title)
    with page.expect_navigation(wait_until="load"):
        page.click('form[action="/books"] button')
    assert "search=" in page.url and _titles(page) == [search_title], "窄屏下搜索表单无法正常提交"

    title = sp.unique("移动添加书")
    page.goto(base_url + "/books/add")
    for selector in ('input[name="title"]', 'input[name="author"]', 'select[name="reading_status"]',
                     'select[name="storage_status"]', "#bookForm button"):
        box = page.locator(selector).bounding_box()
        assert box and box["x"] >= -1 and box["x"] + box["width"] <= 391, \
            f"添加表单控件 {selector} 超出窄屏视口: {box}"
    page.fill('input[name="title"]', title)
    page.fill('input[name="author"]', "MobileAuthor")
    page.select_option('select[name="reading_status"]', "已读")
    resp = _submit_book_form(page)
    assert resp.status == 200, f"移动端添加图书提交失败: {resp.status}"
    row = sp.one("SELECT reading_status FROM books WHERE title=?", (title,))
    assert row and row["reading_status"] == "已读", "窄屏下添加图书表单未能正常提交落库"


# ---------------- 1.2 图书列表排序与分页导航 ----------------

def _seed_sort_books(uid):
    ids = {}
    data = [
        ("Alpha", "Amy", 10.0, "2026-01-01 10:00:00"),
        ("Beta", "Zed", 30.0, "2026-03-01 10:00:00"),
        ("Gamma", "Bob", 20.0, "2026-02-01 10:00:00"),
    ]
    for title, author, price, ts in data:
        bid = sp.seed_book(uid, title, author=author, price=price)
        _set_created(bid, ts)
        ids[title] = bid
    return ids


def test_s4_07_sort_controls_and_default_order(page, base_url):
    """TC-S4-07 图书列表提供排序字段/方向选择，默认按创建时间降序。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_sort_books(uid)
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/")
    sort_values = page.locator('select[name="sort"] option').evaluate_all(
        "els => els.map(e => e.value)"
    )
    order_values = page.locator('select[name="order"] option').evaluate_all(
        "els => els.map(e => e.value)"
    )
    assert sort_values == ["created_at", "title", "author", "purchase_price"], \
        f"排序字段选项不完整: {sort_values}"
    assert order_values == ["desc", "asc"], f"排序方向选项不完整: {order_values}"
    assert page.input_value('select[name="sort"]') == "created_at", "默认排序字段应为创建时间"
    assert page.input_value('select[name="order"]') == "desc", "默认排序方向应为降序"
    assert _titles(page) == ["Beta", "Gamma", "Alpha"], "默认未按创建时间降序排列"


def test_s4_08_sort_by_each_field_and_direction(page, base_url):
    """TC-S4-08 按书名/作者/价格/创建时间升降序排序结果正确。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_sort_books(uid)
    sp.login(page, base_url, username)
    cases = [
        ("sort=title&order=asc", ["Alpha", "Beta", "Gamma"]),
        ("sort=title&order=desc", ["Gamma", "Beta", "Alpha"]),
        ("sort=author&order=asc", ["Alpha", "Gamma", "Beta"]),
        ("sort=author&order=desc", ["Beta", "Gamma", "Alpha"]),
        ("sort=purchase_price&order=asc", ["Alpha", "Gamma", "Beta"]),
        ("sort=purchase_price&order=desc", ["Beta", "Gamma", "Alpha"]),
        ("sort=created_at&order=asc", ["Alpha", "Gamma", "Beta"]),
        ("sort=created_at&order=desc", ["Beta", "Gamma", "Alpha"]),
    ]
    failures = []
    for query, expected in cases:
        page.goto(base_url + "/books/?" + query)
        actual = _titles(page)
        if actual != expected:
            failures.append(f"{query}: 实际 {actual}，预期 {expected}")
    assert not failures, "排序结果不符合预期: " + "; ".join(failures)


def test_s4_09_invalid_sort_order_falls_back_without_error(page, base_url):
    """TC-S4-09 非法排序字段/方向回退默认排序，不产生服务端错误。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_sort_books(uid)
    sp.login(page, base_url, username)

    resp_order = page.request.get(f"{base_url}/books/?order=sideways")
    assert resp_order.status == 200, f"非法排序方向返回 {resp_order.status}"
    assert "Internal Server Error" not in resp_order.text(), "非法排序方向触发服务端错误"

    resp_sort = page.request.get(f"{base_url}/books/?sort=not_a_column")
    assert resp_sort.status == 200, f"非法排序字段应回退默认排序，实际返回 {resp_sort.status}"
    assert "Internal Server Error" not in resp_sort.text(), "非法排序字段触发服务端错误"


def test_s4_10_sort_with_search_and_search_submit_preserves_sort(page, base_url):
    """TC-S4-10 排序与搜索可同时生效，搜索提交后排序条件保持。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    ids = {}
    for title, price in [("FindBeta", 30.0), ("FindAlpha", 10.0), ("FindGamma", 20.0)]:
        ids[title] = sp.seed_book(uid, title, author="Tester", price=price)
    sp.seed_book(uid, "Unrelated", author="Tester", price=5.0)
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/?search=Find")
    page.select_option('select[name="sort"]', "purchase_price")
    page.select_option('select[name="order"]', "asc")
    with page.expect_navigation(wait_until="load"):
        page.click('form[action="/books"] button')
    parsed = urlparse(page.url)
    qs = parse_qs(parsed.query)
    assert qs.get("search") == ["Find"], f"搜索提交后 search 丢失: {page.url}"
    assert qs.get("sort") == ["purchase_price"], f"搜索提交后 sort 未保持: {page.url}"
    assert qs.get("order") == ["asc"], f"搜索提交后 order 未保持: {page.url}"
    assert _titles(page) == ["FindAlpha", "FindGamma", "FindBeta"], \
        f"搜索+价格升序结果错误: {_titles(page)}"
    assert page.input_value('select[name="sort"]') == "purchase_price"
    assert page.input_value('select[name="order"]') == "asc"


def _seed_paged_books(uid):
    for idx, price in enumerate([50.0, 10.0, 40.0, 20.0, 30.0], start=1):
        sp.seed_book(uid, f"PagBook{idx}", author="Tester", price=price)
    sp.seed_book(uid, "OtherBook", author="Tester", price=1.0)


def test_s4_11_pagination_prev_next_states(page, base_url):
    """TC-S4-11 列表底部展示上一页/下一页，首页上一页禁用、末页下一页禁用。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_paged_books(uid)
    sp.login(page, base_url, username)
    base_query = "/books/?search=PagBook&per_page=2&sort=purchase_price&order=asc"

    page.goto(base_url + base_query + "&page=1")
    assert page.locator('nav.d-flex a').filter(has_text="上一页").count() == 0, "首页上一页应为禁用状态（非链接）"
    assert page.locator('nav.d-flex span.disabled').filter(has_text="上一页").count() == 1, "首页上一页禁用按钮缺失"
    assert page.locator('nav.d-flex a').filter(has_text="下一页").count() == 1, "首页应提供下一页链接"
    assert "1 / 3" in page.locator("nav.d-flex").inner_text(), "首页页码显示应包含 1 / 3"

    page.goto(base_url + base_query + "&page=2")
    assert page.locator('nav.d-flex a').filter(has_text="上一页").count() == 1, "中间页应提供上一页链接"
    assert page.locator('nav.d-flex a').filter(has_text="下一页").count() == 1, "中间页应提供下一页链接"
    assert "2 / 3" in page.locator("nav.d-flex").inner_text(), "中间页页码显示应包含 2 / 3"

    page.goto(base_url + base_query + "&page=3")
    assert page.locator('nav.d-flex a').filter(has_text="下一页").count() == 0, "末页下一页应为禁用状态（非链接）"
    assert page.locator('nav.d-flex span.disabled').filter(has_text="下一页").count() == 1, "末页下一页禁用按钮缺失"
    assert _titles(page) == ["PagBook1"], f"末页数据错误: {_titles(page)}"


def test_s4_12_pagination_links_preserve_search_sort_order(page, base_url):
    """TC-S4-12 翻页链接保留当前搜索词、排序字段与排序方向。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_paged_books(uid)
    sp.login(page, base_url, username)
    query = "/books/?search=PagBook&sort=purchase_price&order=asc&per_page=2&page=2"
    page.goto(base_url + query)

    prev_href = page.locator("nav a").filter(has_text="上一页").get_attribute("href") or ""
    next_href = page.locator("nav a").filter(has_text="下一页").get_attribute("href") or ""
    assert prev_href and next_href, f"中间页缺少上一页/下一页链接: prev={prev_href}, next={next_href}"
    problems = []
    for label, href in (("上一页", prev_href), ("下一页", next_href)):
        qs = parse_qs(urlparse(href).query)
        if qs.get("search") != ["PagBook"]:
            problems.append(f"{label} 链接丢失 search: {href}")
        if qs.get("sort") != ["purchase_price"]:
            problems.append(f"{label} 链接丢失 sort: {href}")
        if qs.get("order") != ["asc"]:
            problems.append(f"{label} 链接丢失 order: {href}")
        if qs.get("per_page") != ["2"]:
            problems.append(f"{label} 链接丢失 per_page: {href}")
    assert not problems, "翻页链接未保留查询条件: " + "; ".join(problems)


def test_s4_13_sort_search_pagination_combined_data(page, base_url):
    """TC-S4-13 排序、搜索、分页直接组合访问时数据与排序结果正确。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    _seed_paged_books(uid)
    sp.login(page, base_url, username)
    base_query = "/books/?search=PagBook&sort=purchase_price&order=asc&per_page=2"

    page.goto(base_url + base_query + "&page=1")
    assert _titles(page) == ["PagBook2", "PagBook4"], f"第1页排序/搜索/分页结果错误: {_titles(page)}"
    page.goto(base_url + base_query + "&page=2")
    assert _titles(page) == ["PagBook5", "PagBook3"], f"第2页排序/搜索/分页结果错误: {_titles(page)}"
    page.goto(base_url + base_query + "&page=3")
    assert _titles(page) == ["PagBook1"], f"第3页排序/搜索/分页结果错误: {_titles(page)}"


# ---------------- 2. 前序遗留故障修复 ----------------

def test_s4_14_language_switch_preserves_form_data(page, base_url):
    """TC-S4-14 S2-F06 切换语言跳转后保留并回填当前页表单已填内容（输入框/文本域/下拉框）。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', "PreserveTitle")
    page.fill('input[name="author"]', "PreserveAuthor")
    page.fill('textarea[name="description"]', "PreserveDescription")
    page.select_option('select[name="reading_status"]', "已读")
    page.select_option('select[name="storage_status"]', "待购买")

    with page.expect_navigation(wait_until="load"):
        page.click("a[data-lang-switch]")
    assert "/books/add" in page.url, f"切换语言后未返回当前页面: {page.url}"
    assert 'lang="en"' in page.content(), "切换语言后页面未变为英文"
    assert page.input_value('input[name="title"]') == "PreserveTitle", "切换语言后书名输入丢失"
    assert page.input_value('input[name="author"]') == "PreserveAuthor", "切换语言后作者输入丢失"
    assert page.input_value('textarea[name="description"]') == "PreserveDescription", "切换语言后简介文本域丢失"
    assert page.input_value('select[name="reading_status"]') == "已读", "切换语言后阅读状态下拉丢失"
    assert page.input_value('select[name="storage_status"]') == "待购买", "切换语言后在库状态下拉丢失"

    with page.expect_navigation(wait_until="load"):
        page.click("a[data-lang-switch]")
    assert 'lang="zh"' in page.content(), "切回中文失败"
    assert page.input_value('input[name="title"]') == "PreserveTitle", "切回中文后书名输入丢失"
    assert page.input_value('textarea[name="description"]') == "PreserveDescription", "切回中文后简介文本域丢失"
    assert page.input_value('select[name="storage_status"]') == "待购买", "切回中文后在库状态下拉丢失"


def test_s4_15_per_page_upper_bound(page, base_url):
    """TC-S4-15 S3-F01 per_page 存在 100 上限，超出或非法返回校验错误。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    ok = page.request.get(f"{base_url}/books/?per_page=100")
    assert ok.status == 200, f"per_page=100 应允许，实际 {ok.status}"
    over = page.request.get(f"{base_url}/books/?per_page=101")
    assert over.status == 422, f"per_page=101 应返回校验错误 422，实际 {over.status}"
    zero = page.request.get(f"{base_url}/books/?per_page=0")
    assert zero.status == 422, f"per_page=0 应返回校验错误 422，实际 {zero.status}"


def test_s4_16_search_like_wildcards_escaped(page, base_url):
    """TC-S4-16 S3-F02 搜索 %、_、\\ 时按字面匹配，不作为 LIKE 通配符。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    base = sp.unique("Esc")
    b_pct = sp.seed_book(uid, f"{base}%Alpha", author="Tester")
    sp.seed_book(uid, f"{base}XAlpha", author="Tester")
    b_under = sp.seed_book(uid, f"{base}_Beta", author="Tester")
    sp.seed_book(uid, f"{base}XBeta", author="Tester")
    b_slash = sp.seed_book(uid, f"{base}\\Gamma", author="Tester")
    sp.seed_book(uid, f"{base}XGamma", author="Tester")
    sp.login(page, base_url, username)

    cases = [
        (f"{base}%Alpha", f"{base}%Alpha"),
        (f"{base}_Beta", f"{base}_Beta"),
        (f"{base}\\Gamma", f"{base}\\Gamma"),
    ]
    failures = []
    for term, expected_title in cases:
        page.goto(base_url + "/books/?search=" + quote(term))
        rows = _titles(page)
        if rows != [expected_title]:
            failures.append(f"搜索 {term!r} 实际 {rows}，应仅匹配 {expected_title!r}")
    assert not failures, "LIKE 通配符未按字面转义: " + "; ".join(failures)


def test_s4_17_price_upper_bound_validation(page, base_url):
    """TC-S4-17 S3-F03 购买价格上限 1,000,000，超限返回价格字段级错误，边界值可保存。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', sp.unique("超价书"))
    page.fill('input[name="author"]', "Tester")
    page.fill('input[name="purchase_price"]', "1000001")
    resp = _submit_book_form(page)
    assert resp.status == 400, f"价格超限应返回 400，实际 {resp.status}"
    cls = page.get_attribute('input[name="purchase_price"]', "class") or ""
    assert "is-invalid" in cls, "价格超限未标记 is-invalid"
    fb = page.locator("#e-price")
    assert fb.is_visible() and "1,000,000" in fb.inner_text(), \
        f"价格超限未显示字段级提示: {fb.inner_text() if fb.count() else '无'}"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE owner_id=?", (sp.user_id(username),))["c"] == 0, \
        "价格超限的图书被保存"

    title = sp.unique("边界价书")
    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', title)
    page.fill('input[name="author"]', "Tester")
    page.fill('input[name="purchase_price"]', "1000000")
    resp = _submit_book_form(page)
    assert resp.status == 200, f"边界价格 1,000,000 应保存成功，实际 {resp.status}"
    row = sp.one("SELECT purchase_price FROM books WHERE title=?", (title,))
    assert row and float(row["purchase_price"]) == 1000000.0, "边界价格保存值错误"


def test_s4_18_cover_upload_content_and_size_validation(page, base_url, tmp_path):
    """TC-S4-18 S3-F05 封面校验文件头与大小：伪造图片与超过 5MB 文件返回 400 且不落库。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sp.login(page, base_url, username)

    fake = tmp_path / "fake.png"
    fake.write_text("this is not an image", encoding="utf-8")
    fake_title = sp.unique("伪造封面书")
    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', fake_title)
    page.fill('input[name="author"]', "Tester")
    page.set_input_files('input[name="cover_image"]', str(fake))
    resp_fake = _submit_book_form(page)
    assert resp_fake.status == 400, f"伪造图片文件头应返回 400，实际 {resp_fake.status}"
    body = page.inner_text("body")
    assert "图片文件内容无效" in body, f"伪造图片未提示文件内容无效: {body[:200]}"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE title=?", (fake_title,))["c"] == 0, \
        "伪造封面的图书被保存"

    big = tmp_path / "too_big.png"
    big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (5 * 1024 * 1024 + 64))
    big_title = sp.unique("超大封面书")
    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', big_title)
    page.fill('input[name="author"]', "Tester")
    page.set_input_files('input[name="cover_image"]', str(big))
    resp_big = _submit_book_form(page)
    assert resp_big.status == 400, f"超过 5MB 封面应返回 400，实际 {resp_big.status}"
    body = page.inner_text("body")
    assert "5MB" in body, f"超大封面未提示 5MB 限制: {body[:200]}"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE title=?", (big_title,))["c"] == 0, \
        "超大封面的图书被保存"


def test_s4_19_heatmap_cache_key_includes_category(page, base_url):
    """TC-S4-19 S3-F06 热力图缓存按 (user_id, category) 区分，切换分类不返回陈旧数据。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    b_sci = sp.seed_book(uid, sp.unique("缓存科幻"), category="科幻")
    b_lit = sp.seed_book(uid, sp.unique("缓存文学"), category="文学")
    sp.seed_loan(uid, b_sci, loan_date="2026-01-01 09:00:00", due_date="2026-02-01")
    sp.seed_loan(uid, b_lit, loan_date="2026-01-01 14:00:00", due_date="2026-02-01")
    sp.login(page, base_url, username)

    page.goto(base_url + "/statistics/")
    page.wait_for_load_state("load")
    page.goto(base_url + "/statistics/?category=" + quote("科幻"))
    page.wait_for_load_state("load")
    html = page.content()
    match = re.search(r"var hd = (\{.*?\});", html)
    assert match, "统计页未输出热力图数据"
    hd = json.loads(match.group(1))
    assert hd.get("9") == 1, f"筛选科幻后 09 时应为 1，实际 {hd.get('9')}"
    assert hd.get("14") == 0, f"筛选科幻后仍返回文学分类 14 时缓存数据: {hd.get('14')}"
