"""Sprint2 验收测试：用户系统、借阅管理、中英文支持、统计与实时更新、遗留功能补齐。"""
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support as sp

CJK = re.compile(r"[\u4e00-\u9fff]+")


def test_s2_01_register_and_login(page, base_url):
    """TC-S2-01 注册新用户并登录，登录后可访问受保护页面。"""
    username = sp.unique("reg")
    sp.register(page, base_url, username, "Pass1234", email=f"{username}@example.com")
    assert "/login" in page.url, f"注册成功后未跳转到登录页: {page.url}"

    sp.login(page, base_url, username, "Pass1234")
    body = page.inner_text("body")
    assert username in body and "退出" in body, "登录后页面未显示当前用户与退出入口"
    page.goto(base_url + "/books")
    assert page.url.rstrip("/").endswith("/books"), "登录后无法访问图书列表"


def test_s2_02_duplicate_username_rejected(page, base_url):
    """TC-S2-02 用户名唯一：重复注册返回明确中文提示。"""
    username = sp.make_user()
    page.goto(base_url + "/register")
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', "Pass1234")
    with page.expect_response(lambda r: r.url.endswith("/register") and r.request.method == "POST") as info:
        page.click('form button')
    response = info.value
    page.wait_for_load_state("load")
    assert response.status == 400, f"重复用户名注册应返回 400，实际 {response.status}"
    assert "用户名已存在" in page.inner_text("body"), "重复注册未提示“用户名已存在”"


def test_s2_03_password_hashed(page, base_url):
    """TC-S2-03 密码使用 bcrypt 哈希存储，页面不出现明文密码。"""
    username = sp.unique("hash")
    password = "PlainSecret123"
    sp.register(page, base_url, username, password)
    row = sp.one("SELECT password FROM users WHERE username=?", (username,))
    assert row is not None, "注册用户未写入数据库"
    assert row["password"].startswith("$2"), "数据库中的密码不是 bcrypt 哈希"
    assert row["password"] != password and password not in row["password"], "密码疑似明文存储"

    page.goto(base_url + "/login")
    assert password not in page.content(), "登录页面源码中出现明文密码"


def test_s2_04_session_id_regenerated_on_login(page, base_url):
    """TC-S2-04 登录成功后重新生成会话 ID，作废登录前的会话标识。"""
    username = sp.make_user()
    page.context.add_cookies([{"name": "session_id", "value": "fixed-session-id", "url": base_url}])
    sp.login(page, base_url, username)
    cookies = {c["name"]: c["value"] for c in page.context.cookies()}
    assert cookies.get("session_id") and cookies["session_id"] != "fixed-session-id", (
        f"登录后会话 ID 未重新生成，仍为: {cookies.get('session_id')}"
    )


def test_s2_05_protected_page_redirects_to_login(page, base_url):
    """TC-S2-05 未登录访问受保护页面跳转登录页。"""
    page.goto(base_url + "/books")
    assert "/login" in page.url, f"未登录访问受保护页面未跳转登录页，当前地址: {page.url}"
    assert page.locator('form[action="/login"]').count() > 0, "跳转后未展示登录表单"


def test_s2_06_book_data_isolation(page, base_url):
    """TC-S2-06 数据隔离：用户不能通过 URL 访问他人图书。"""
    owner = sp.make_user()
    other = sp.make_user()
    book_id = sp.seed_book(sp.user_id(owner), "OwnerOnlyBook", category="科幻")
    sp.login(page, base_url, other)

    response = page.goto(base_url + f"/books/{book_id}")
    assert response.status in (403, 404), f"访问他人图书应返回 403/404，实际 {response.status}"
    assert "OwnerOnlyBook" not in page.inner_text("body"), "他人图书数据被泄露"
    page.goto(base_url + "/books")
    assert "OwnerOnlyBook" not in page.inner_text("body"), "图书列表中出现了他人图书"


def test_s2_07_loan_data_isolation(page, base_url):
    """TC-S2-07 数据隔离：用户不能通过 URL 访问他人借阅记录。"""
    owner = sp.make_user()
    other = sp.make_user()
    book_id = sp.seed_book(sp.user_id(owner), "LoanOwnerBook")
    loan_id = sp.seed_loan(sp.user_id(owner), book_id, borrower="OwnerBorrower")
    sp.login(page, base_url, other)

    response = page.request.get(base_url + f"/loans/{loan_id}")
    assert response.status in (403, 404), f"访问他人借阅记录应返回 403/404，实际 {response.status}"
    assert "OwnerBorrower" not in response.text(), "他人借阅记录内容被泄露"


def test_s2_08_borrow_and_return_status_sync(page, base_url):
    """TC-S2-08 借出生成借阅记录并把图书置为借出；归还后恢复在库。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "BorrowFlowBook", storage_status="在库")
    sp.login(page, base_url, owner)

    page.goto(base_url + f"/books/{book_id}")
    page.fill('input[name="borrower"]', "Alice")
    page.click('button:has-text("借出")')
    page.wait_for_load_state("load")
    assert "/loans" in page.url, f"借出后未跳转到借阅历史页: {page.url}"
    assert "BorrowFlowBook" in page.inner_text("body"), "借阅历史未生成借出记录"
    book = sp.one("SELECT storage_status FROM books WHERE id=?", (book_id,))
    assert book["storage_status"] == "借出", f"借出后图书状态应为“借出”，实际“{book['storage_status']}”"
    loan = sp.one("SELECT * FROM loans WHERE book_id=? ORDER BY id DESC LIMIT 1", (book_id,))
    assert loan and loan["borrower"] == "Alice" and loan["due_date"], "借阅记录缺少借用人或应还日期"

    row = page.locator("tr", has_text="BorrowFlowBook").first
    row.locator('button:has-text("归还")').click()
    page.wait_for_load_state("load")
    loan = sp.one("SELECT * FROM loans WHERE id=?", (loan["id"],))
    assert loan["return_date"] and loan["status"] == "已归还", "归还后借阅记录未更新归还日期与状态"
    book = sp.one("SELECT storage_status FROM books WHERE id=?", (book_id,))
    assert book["storage_status"] == "在库", f"归还后图书状态未恢复为“在库”，实际“{book['storage_status']}”"


def test_s2_09_pending_purchase_cannot_be_borrowed(page, base_url):
    """TC-S2-09 待购买图书前端禁用借出且后端二次校验拦截。"""
    owner = sp.make_user()
    book_id = sp.seed_book(sp.user_id(owner), "PendingBook", storage_status="待购买")
    sp.login(page, base_url, owner)

    page.goto(base_url + f"/books/{book_id}")
    disabled_btn = page.locator("button[disabled]").filter(has_text="借出")
    page_has_disabled = disabled_btn.count() > 0

    response = page.request.post(
        base_url + f"/loans/{book_id}/loan", form={"borrower": "Bob"}, max_redirects=0
    )
    backend_blocked = response.status == 400 and "待购买图书不可借出" in response.text()

    problems = []
    if not page_has_disabled:
        problems.append("详情页未对待购买图书禁用借出按钮")
    if not backend_blocked:
        problems.append(f"后端未拦截待购买图书借出（状态 {response.status}）")
    assert not problems, "；".join(problems)


def test_s2_10_overdue_boundary(page, base_url):
    """TC-S2-10 超期判定：应还日期当天不超期，超过后才标记“已超期”。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "OverdueBook", storage_status="在库")
    loan_id = sp.seed_loan(uid, book_id, due_date=date.today().isoformat())
    sp.login(page, base_url, owner)

    page.goto(base_url + "/loans")
    row = page.locator("tr", has_text="OverdueBook").first
    assert "已超期" not in row.inner_text(), "应还日期当天被误判为已超期"

    sp.update_loan_due(loan_id, (date.today() - timedelta(days=1)).isoformat())
    page.reload()
    row = page.locator("tr", has_text="OverdueBook").first
    text = row.inner_text()
    assert "已超期" in text, "超过应还日期后未标记“已超期”"
    assert row.locator(".badge.bg-danger").count() > 0, "“已超期”标签未以红色样式展示"


def test_s2_11_loan_history_filters(page, base_url):
    """TC-S2-11 借阅历史页支持按时间范围与状态筛选。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "FilterLoanBook")
    sp.seed_loan(uid, book_id)
    sp.login(page, base_url, owner)
    page.goto(base_url + "/loans")

    status_filter = page.locator('select[name="status"], input[name="status"]').count()
    date_filters = page.locator('input[type="date"]').count()
    problems = []
    if status_filter == 0:
        problems.append("缺少借阅状态筛选控件")
    if date_filters < 2:
        problems.append("缺少借阅时间范围筛选控件")
    assert not problems, "；".join(problems)


def test_s2_12_home_recent_activity(page, base_url):
    """TC-S2-12 首页最近活动含封面缩略图、操作类型、时间，可点击跳转图书详情。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "RecentBook", cover_image="/static/covers/santi.svg")
    sp.seed_loan(uid, book_id, borrower="Bob")
    sp.login(page, base_url, owner)
    page.goto(base_url + "/")

    item = page.locator("li", has_text="RecentBook").first
    assert item.count() > 0, "首页未展示最近借阅记录"
    text = item.inner_text()
    problems = []
    if "借出" not in text and "归还" not in text:
        problems.append("未展示操作类型")
    if date.today().isoformat() not in text:
        problems.append("未展示操作时间")
    if item.locator(f'a[href="/books/{book_id}"]').count() == 0:
        problems.append("记录不可点击跳转图书详情")
    if item.locator("img").count() == 0:
        problems.append("缺少图书封面缩略图")
    assert not problems, "；".join(problems)


def test_s2_13_language_switch_persists(page, base_url):
    """TC-S2-13 语言切换后刷新与跳转保持英文。"""
    owner = sp.make_user()
    sp.login(page, base_url, owner)
    page.goto(base_url + "/books")
    page.click('a[href="/lang/en"]')
    page.wait_for_load_state("load")

    cookies = {c["name"]: c["value"] for c in page.context.cookies()}
    assert cookies.get("lang") == "en", "语言选择未持久化到 Cookie"
    assert "Books" in page.inner_text("body"), "切换英文后图书页未显示英文导航"
    page.reload()
    assert "Books" in page.inner_text("body"), "刷新后语言未保持英文"
    page.goto(base_url + "/books")
    assert "Books" in page.inner_text("body"), "页面跳转后语言未保持英文"


def test_s2_14_english_no_chinese_and_locale_formats(page, base_url):
    """TC-S2-14 英文模式无中文遗漏，日期与价格格式随语言切换。"""
    owner = sp.make_user(lang="en")
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "SciFi Book", author="Alice Writer", price=12.5,
                           category="SciFi", purchase_date="2024-05-20",
                           description="An English description", storage_status="在库")
    plan_id = sp.seed_plan(uid, book_id, planner="Tester", description="Reading plan")
    sp.seed_task(uid, plan_id, "Task One")
    sp.seed_loan(uid, book_id, borrower="Bob")
    sp.login(page, base_url, owner)
    page.goto(base_url + "/lang/en")
    page.wait_for_load_state("load")

    pages = ["/", "/books", f"/books/{book_id}", "/books/add", "/plans", f"/plans/{plan_id}",
             "/loans", "/statistics", "/login", "/register", "/books/add"]
    residue = {}
    books_text = ""
    detail_text = ""
    for path in pages:
        page.goto(base_url + path)
        page.wait_for_load_state("load")
        text = page.inner_text("body").replace("中文", "")
        if path == "/books":
            books_text = text
        if path == f"/books/{book_id}":
            detail_text = text
        hits = CJK.findall(text)
        if hits:
            residue[path] = hits[:6]

    problems = []
    if residue:
        problems.append(f"英文模式页面仍含中文文案: {residue}")
    if "$12.50" not in books_text:
        problems.append("英文模式下价格未切换为 $ 符号与格式")
    if "05/20/2024" not in detail_text:
        problems.append("英文模式下日期未切换为 MM/DD/YYYY 格式")
    assert not problems, "；".join(problems)


def test_s2_15_statistics_echarts_rendered(page, base_url):
    """TC-S2-15 统计页三类图表使用 ECharts 并成功渲染。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "ChartBook", category="科幻")
    sp.seed_plan(uid, book_id)
    sp.seed_loan(uid, book_id)
    sp.login(page, base_url, owner)

    page.goto(base_url + "/statistics")
    page.wait_for_selector("#statusChart canvas", timeout=15000)
    assert page.evaluate("() => typeof echarts") == "object", "ECharts 未加载"
    for chart_id in ("statusChart", "monthlyChart", "heatmapChart"):
        assert page.locator(f"#{chart_id} canvas").count() > 0, f"图表 {chart_id} 未渲染"


def test_s2_16_statistics_category_filter(page, base_url):
    """TC-S2-16 统计页分类筛选对统计指标与 CSV 导出均生效。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    sp.seed_book(uid, "SciFiOne", category="科幻", price=10)
    sp.seed_book(uid, "LiteratureOne", category="文学", price=20)
    sp.login(page, base_url, owner)

    page.goto(base_url + "/statistics")
    total_all = page.locator(".stat-card-books .stat-value").inner_text().strip()
    page.goto(base_url + "/statistics?category=" + quote("科幻"))
    total_filtered = page.locator(".stat-card-books .stat-value").inner_text().strip()
    csv_resp = page.request.get(base_url + "/statistics/export.csv?category=" + quote("科幻"))
    csv_text = csv_resp.body().decode("utf-8-sig")

    problems = []
    if total_all != "2":
        problems.append(f"未筛选时图书总数应为 2，实际 {total_all}")
    if total_filtered != "1":
        problems.append(f"按分类筛选后图书总数应为 1，实际 {total_filtered}")
    if "SciFiOne" not in csv_text or "LiteratureOne" in csv_text:
        problems.append("CSV 导出未按分类过滤")
    assert not problems, "；".join(problems)


def test_s2_17_csv_export_bom_and_scope(page, base_url):
    """TC-S2-17 统计 CSV 导出带 UTF-8 BOM、表头完整且仅含本人图书。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    sp.seed_book(uid, "ExportOwnA", author="AuthorA", price=11)
    sp.seed_book(uid, "ExportOwnB", author="AuthorB", price=22)
    other = sp.make_user()
    sp.seed_book(sp.user_id(other), "ExportOther", author="OtherAuthor", price=33)
    sp.login(page, base_url, owner)

    response = page.request.get(base_url + "/statistics/export.csv")
    body = response.body()
    problems = []
    if response.status != 200:
        problems.append(f"导出返回状态 {response.status}")
    if body[:3] != b"\xef\xbb\xbf":
        problems.append("CSV 未带 UTF-8 BOM")
    text = body.decode("utf-8-sig")
    header = text.splitlines()[0] if text else ""
    for col in ("书名", "作者", "状态", "购买价格"):
        if col not in header:
            problems.append(f"表头缺少列: {col}")
    if "ExportOwnA" not in text or "ExportOwnB" not in text:
        problems.append("未包含本人全部图书")
    if "ExportOther" in text:
        problems.append("导出了其他用户图书")
    assert not problems, "；".join(problems)


def test_s2_18_stats_consistent_between_pages(page, base_url):
    """TC-S2-18 首页与统计页同名指标口径一致。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "ConsistentBook", category="科幻")
    plan_id = sp.seed_plan(uid, book_id)
    sp.seed_task(uid, plan_id, "DoneTask", status="已完成")
    sp.seed_task(uid, plan_id, "TodoTask", status="未开始")
    sp.login(page, base_url, owner)

    page.goto(base_url + "/")
    home_cards = page.locator(".row.g-3 h3").all_inner_texts()
    home_books = home_cards[0].strip()
    home_rate = home_cards[3].strip()

    page.goto(base_url + "/statistics")
    stats_books = page.locator(".stat-card-books .stat-value").inner_text().strip()
    stats_rate = page.locator(".stat-card-rate .stat-value").inner_text().strip()
    stats_rate = re.sub(r"%", "", stats_rate).strip()

    assert home_books == stats_books == "1", f"图书总数口径不一致: 首页={home_books}, 统计页={stats_books}"
    assert home_rate == f"{stats_rate}%" and stats_rate == "50", (
        f"完成率口径不一致: 首页={home_rate}, 统计页={stats_rate}%"
    )


def test_s2_19_websocket_realtime_update(page, base_url):
    """TC-S2-19 首页通过 WebSocket 实时更新完成率，无需手动刷新。"""
    owner = sp.make_user()
    uid = sp.user_id(owner)
    book_id = sp.seed_book(uid, "WsBook")
    plan_id = sp.seed_plan(uid, book_id)
    task_id = sp.seed_task(uid, plan_id, "WsTask", status="未开始")

    other = sp.make_user()
    other_uid = sp.user_id(other)
    other_book = sp.seed_book(other_uid, "WsOtherBook")
    other_plan = sp.seed_plan(other_uid, other_book)
    sp.seed_task(other_uid, other_plan, "WsOtherTask", status="已完成")

    sp.login(page, base_url, owner)
    page.goto(base_url + "/")
    page.wait_for_timeout(1500)
    card = page.locator(".row.g-3 h3").nth(3)
    before = card.inner_text().strip()

    response = page.request.post(
        base_url + f"/plans/{plan_id}/task/{task_id}/update",
        form={"status": "已完成"}, max_redirects=0,
    )
    assert response.status in (200, 303), f"完成任务请求失败: {response.status}"

    try:
        page.wait_for_function(
            """(before) => {
                const els = document.querySelectorAll('.row.g-3 h3');
                return els.length > 3 && els[3].textContent.trim() !== before;
            }""",
            arg=before,
            timeout=9000,
        )
    except Exception:
        raise AssertionError(f"任务状态变化后，首页完成率未通过 WebSocket 自动更新（仍为 {before}）")
