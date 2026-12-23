"""Sprint1 验收测试：扩展图书信息、待购买状态、阅读计划与任务、首页概览、阅读统计。"""
import sqlite3
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "data" / "bookshelf.db"


def _make_png(width, height):
    """生成指定尺寸的纯色 PNG，用于封面上传。"""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x60\x80\xc0" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def _columns(table):
    conn = sqlite3.connect(DB_FILE)
    try:
        return [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    finally:
        conn.close()


def _seed_book(title, author, **fields):
    cols = ["title", "author"] + list(fields.keys())
    values = [title, author] + list(fields.values())
    conn = sqlite3.connect(DB_FILE)
    try:
        cur = conn.execute(
            f"INSERT INTO books({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", values
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _seed_plan(book_id, planner="S1计划人", description="S1计划描述"):
    conn = sqlite3.connect(DB_FILE)
    try:
        cur = conn.execute(
            """INSERT INTO reading_plans(book_id, planner, description, start_date, end_date, status, priority, progress)
               VALUES (?,?,?,?,?,?,?,?)""",
            (book_id, planner, description, "2024-06-01", "2024-06-30", "进行中", "中", 0),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _seed_task(plan_id, title, status="未开始"):
    conn = sqlite3.connect(DB_FILE)
    try:
        cur = conn.execute(
            "INSERT INTO tasks(plan_id, title, description, status) VALUES (?,?,?,?)",
            (plan_id, title, title, status),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _plan_progress(plan_id):
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT progress, status FROM reading_plans WHERE id=?", (plan_id,)).fetchone()
        return row
    finally:
        conn.close()


def test_s1_01_extended_fields_and_cover_preview(page, base_url, tmp_path):
    """TC-S1-01 图书详情展示购买日期、购买者与 200×300 封面缩略图。"""
    cover = tmp_path / "cover.png"
    cover.write_bytes(_make_png(400, 600))

    page.goto(base_url + "/books/add")
    page.fill('input[name="title"]', "S1封面图书")
    page.fill('input[name="author"]', "S1作者")
    page.fill('input[name="purchase_date"]', "2024-05-20")
    page.fill('input[name="purchaser"]', "张三")
    page.set_input_files('input[name="cover_image"]', str(cover))
    page.click('button[type="submit"]')
    page.wait_for_load_state("load")

    assert "/books" in page.url, f"新增图书后未进入列表页: {page.url}"
    page.goto(base_url + "/books")
    card = page.locator(".card", has_text="S1封面图书").first
    assert card.count() > 0, "新增图书未出现在图书列表"
    card.locator('a[href^="/books/"]').first.click()
    page.wait_for_load_state("load")

    body = page.inner_text("body")
    assert "2024-05-20" in body, "详情页未展示购买日期"
    assert "张三" in body, "详情页未展示购买者"
    img = page.locator('img[src*="/static/uploads/"]').first
    assert img.count() > 0, "详情页未展示封面上传后的预览图"
    box = img.bounding_box()
    assert box is not None, "封面图片未渲染"
    assert abs(box["width"] - 200) <= 2 and abs(box["height"] - 300) <= 2, (
        f"封面缩略图尺寸应为 200×300px，实际 {box['width']:.0f}×{box['height']:.0f}"
    )


def test_s1_02_pending_purchase_option_and_filter(page, base_url):
    """TC-S1-02 在库状态提供“待购买”选项，列表可按待购买筛选。"""
    page.goto(base_url + "/books/add")
    options = page.locator('select[name="storage_status"] option').all_inner_texts()
    assert "待购买" in options, f"添加图书页在库状态缺少“待购买”选项，当前选项: {options}"

    assert "storage_status" in _columns("books"), "books 表缺少 storage_status 字段，无法保存待购买状态"
    pending_id = _seed_book("S1待购买书", "S1作者", storage_status="待购买")
    _seed_book("S1在库书", "S1作者", storage_status="在库")

    page.goto(base_url + "/books?storage_status=" + "待购买")
    text = page.inner_text("body")
    assert "S1待购买书" in text, "按待购买筛选后未显示待购买图书"
    assert "S1在库书" not in text, "按待购买筛选后仍显示在库图书"


def test_s1_03_pending_purchase_cannot_be_borrowed(page, base_url):
    """TC-S1-03 待购买图书尝试借出时提示“待购买图书不可借出”。"""
    cols = _columns("books")
    assert "storage_status" in cols, "books 表缺少 storage_status 字段，无法设置待购买状态"
    book_id = _seed_book("S1待购买借阅", "S1作者", storage_status="待购买")

    page.goto(base_url + f"/books/{book_id}")
    borrow = page.locator("button, a").filter(has_text="借出")
    assert borrow.count() > 0, "图书详情页缺少借出入口，无法验证待购买借出限制"
    borrow.first.click()
    page.wait_for_timeout(400)
    body = page.inner_text("body")
    assert "待购买图书不可借出" in body, "待购买图书借出未给出“待购买图书不可借出”提示"


def test_s1_04_create_plan(page, base_url):
    """TC-S1-04 创建读书计划：填写必填字段提交后显示在计划列表。"""
    page.goto(base_url + "/plans")
    page.get_by_role("button", name="添加计划").click()
    modal = page.locator("#addPlanModal")
    modal.wait_for(state="visible")
    modal.locator('select[name="book_id"]').select_option(label="三体")
    modal.locator('input[name="planner"]').fill("S1计划人")
    modal.locator('textarea[name="description"]').fill("S1计划描述内容")
    modal.locator('input[name="start_date"]').fill("2024-07-01")
    modal.locator('input[name="progress"]').fill("0")
    modal.locator('select[name="priority"]').select_option("高")
    with page.expect_response(lambda r: "/plans/add" in r.url and r.request.method == "POST"):
        modal.get_by_role("button", name="保存").click()
    page.wait_for_load_state("load")
    page.wait_for_timeout(500)

    body = page.inner_text("body")
    assert "S1计划描述内容" in body, "新建阅读计划未显示在计划列表中"
    assert "S1计划人" in body, "新建阅读计划缺少计划人信息"


def test_s1_05_add_task(page, base_url):
    """TC-S1-05 添加任务并设置执行人，任务显示在计划详情页任务列表。"""
    plan_id = _seed_plan(1)
    page.goto(base_url + f"/plans/{plan_id}")
    page.get_by_role("button", name="添加任务").click()
    modal = page.locator("#addTaskModal")
    modal.wait_for(state="visible")
    modal.locator('input[name="description"]').fill("S1新任务")
    modal.locator('input[name="executor"]').fill("李四")
    conn = sqlite3.connect(DB_FILE)
    try:
        before = conn.execute("SELECT COUNT(*) FROM tasks WHERE plan_id=?", (plan_id,)).fetchone()[0]
    finally:
        conn.close()
    with page.expect_response(lambda r: "/task/add" in r.url and r.request.method == "POST") as info:
        modal.get_by_role("button", name="添加").click()
    page.wait_for_load_state("load")

    conn = sqlite3.connect(DB_FILE)
    try:
        rows = conn.execute("SELECT title FROM tasks WHERE plan_id=?", (plan_id,)).fetchall()
        after = len(rows)
    finally:
        conn.close()
    assert after == before + 1, f"任务未成功写入（提交响应状态: {info.value.status}）"
    page.goto(base_url + f"/plans/{plan_id}")
    body = page.inner_text("body")
    assert "S1新任务" in body, "计划详情页未显示新增任务"
    assert "李四" in body, "计划详情页未显示任务执行人"


def test_s1_06_progress_auto_calculation(page, base_url):
    """TC-S1-06 计划含 3 个任务，完成 2 个后进度自动更新为 66%。"""
    plan_id = _seed_plan(1)
    for title in ("任务A", "任务B", "任务C"):
        _seed_task(plan_id, title)

    page.goto(base_url + f"/plans/{plan_id}")
    assert "任务A" in page.inner_text("body"), "计划详情页未展示任务列表"
    for title in ("任务A", "任务B"):
        item = page.locator(".task-item", has_text=title).first
        item.locator('select[name="status"]').select_option("已完成")
        page.wait_for_load_state("load")

    progress, _ = _plan_progress(plan_id)
    assert progress == 66, f"完成任务 2/3 后计划进度应为 66%，实际 {progress}%"
    assert "66%" in page.inner_text("body"), "计划详情页未展示更新后的 66% 进度"


def test_s1_07_all_tasks_done_plan_completed(page, base_url):
    """TC-S1-07 所有任务标记为已完成时，计划状态自动更新为“已完成”。"""
    plan_id = _seed_plan(1)
    for title in ("任务X", "任务Y"):
        _seed_task(plan_id, title)

    page.goto(base_url + f"/plans/{plan_id}")
    assert "任务X" in page.inner_text("body"), "计划详情页未展示任务列表"
    for title in ("任务X", "任务Y"):
        item = page.locator(".task-item", has_text=title).first
        item.locator('select[name="status"]').select_option("已完成")
        page.wait_for_load_state("load")

    progress, status = _plan_progress(plan_id)
    assert progress == 100, f"全部任务完成后计划进度应为 100%，实际 {progress}%"
    assert status == "已完成", f"全部任务完成后计划状态应为“已完成”，实际“{status}”"


def test_s1_08_index_overview(page, base_url):
    """TC-S1-08 首页展示图书/在库/借出统计、计划概览、完成率环状图与最近活动。"""
    page.goto(base_url + "/")
    body = page.inner_text("body")
    for label in ("在库数", "借出数", "已完成计划", "完成率"):
        assert label in body, f"首页缺少“{label}”概览信息"
    assert page.locator("canvas").count() > 0, "首页缺少完成率环状图"
    assert "最近" in body and "活动" in body, "首页缺少最近活动记录区域"


def test_s1_09_statistics_page(page, base_url):
    """TC-S1-09 统计页使用 ECharts、提供 24 小时热力图并支持 CSV 导出。"""
    page.goto(base_url + "/statistics")
    html = page.content()
    body = page.inner_text("body")
    assert 'echarts' in html.lower(), "统计页未使用 ECharts 图表库"
    assert "热力" in body, "统计页缺少 24 小时阅读热力图"
    assert page.locator('a[href*="export"]').count() > 0, "统计页缺少 CSV 导出入口"
