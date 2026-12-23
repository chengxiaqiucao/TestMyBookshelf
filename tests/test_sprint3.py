"""Sprint3 验收测试：封面拖拽与预览、计划时间线、看板拖拽、模板清理、i18n 与遗留修复。"""
import base64
import http.client
import json
import re
import sqlite3
import struct
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support as sp

CJK = re.compile(r"[\u4e00-\u9fff]+")


def _make_png(path, w=400, h=600, color=(254, 0, 0)):
    raw = b"".join(b"\x00" + bytes(color) * w for _ in range(h))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw))
           + chunk(b"IEND", b""))
    Path(path).write_bytes(png)
    return Path(path)


def _wait_until(predicate, timeout=6.0, interval=0.15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def _drag_file_to_cover(page, data: bytes, name: str, mime: str = "image/png"):
    """在封面拖拽区派发真实 dragstart/dragover/drop 事件并返回是否出现 dragover 样式。"""
    b64 = base64.b64encode(data).decode()
    return page.evaluate(
        """([b64, name, mime]) => {
            const bin = atob(b64);
            const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            const file = new File([arr], name, {type: mime});
            const dt = new DataTransfer();
            dt.items.add(file);
            const drop = document.getElementById('coverDrop');
            drop.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
            const entered = drop.classList.contains('dragover');
            drop.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
            return entered;
        }""",
        [b64, name, mime],
    )


def _preview_size(page):
    img = page.locator("#coverPreview img").first
    box = img.bounding_box()
    assert box is not None, "封面预览图未渲染"
    return box


def _page_text_with_attrs(page):
    return page.evaluate(
        """() => {
            const chunks = [document.body.innerText];
            document.querySelectorAll('input[placeholder], textarea[placeholder]')
                .forEach(e => chunks.push(e.placeholder || ''));
            document.querySelectorAll('option').forEach(o => chunks.push(o.textContent || ''));
            return chunks.join('\\n');
        }"""
    )


def _submit_book_form(page, method_path=None):
    with page.expect_navigation(wait_until="load") as nav:
        page.click("#bookForm button")
    return nav.value


# ---------------- 1.1 用户故事 1：封面拖拽上传与预览 ----------------

def test_s3_01_cover_drop_zone_on_add_and_edit(page, base_url):
    """TC-S3-01 添加页/编辑页均提供封面拖拽区域，拖入时高亮，点击选择仍可用。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("封面书"), author="某作者")
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/add")
    drop = page.locator("#coverDrop")
    assert drop.is_visible(), "添加页缺少封面拖拽区域 #coverDrop"
    text = drop.inner_text()
    assert "拖入图片或点击选择" in text, "添加页缺少拖拽提示文案"
    assert "支持 PNG/JPG/GIF/WEBP" in text, "添加页缺少文件类型/大小提示"
    accept = page.get_attribute('input[name="cover_image"]', "accept") or ""
    assert "image/png" in accept and "image/webp" in accept, f"文件选择框 accept 约束缺失: {accept}"
    drop.dispatch_event("dragover")
    assert "dragover" in (drop.get_attribute("class") or ""), "拖入封面区域时未出现 dragover 高亮样式"
    drop.dispatch_event("dragleave")
    assert "dragover" not in (drop.get_attribute("class") or ""), "拖离封面区域后 dragover 样式未移除"

    page.goto(base_url + f"/books/{book_id}/edit")
    assert page.locator("#coverDrop").is_visible(), "编辑页缺少封面拖拽区域"
    assert page.locator('input[name="cover_image"]').count() == 1, "编辑页缺少封面文件选择框"


def test_s3_02_drop_cover_shows_preview_with_size_constraint(page, base_url, tmp_path):
    """TC-S3-02 拖入图片后立即显示缩略图预览，且尺寸受 200×300 约束（添加页与编辑页）。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("预览书"), author="某作者")
    sp.login(page, base_url, username)
    png = _make_png(tmp_path / "cover.png", 400, 600).read_bytes()

    page.goto(base_url + "/books/add")
    entered = _drag_file_to_cover(page, png, "cover.png")
    assert entered, "添加页拖入封面时未触发 dragover 高亮"
    page.wait_for_selector("#coverPreview img", timeout=5000)
    page.wait_for_function(
        "() => { const i = document.querySelector('#coverPreview img'); return i && i.complete && i.naturalWidth > 0; }"
    )
    box = _preview_size(page)
    assert box["width"] <= 200.5 and box["height"] <= 300.5, f"预览图尺寸超出 200×300 约束: {box}"
    assert abs(box["width"] / box["height"] - 2 / 3) < 0.06, f"预览图宽高比未保持 2:3: {box}"
    assert page.evaluate("() => document.getElementById('f-cover').files.length") == 1, "拖入文件后未同步到文件输入框"

    page.goto(base_url + f"/books/{book_id}/edit")
    entered = _drag_file_to_cover(page, png, "cover.png")
    assert entered, "编辑页拖入封面时未触发 dragover 高亮"
    page.wait_for_selector("#coverPreview img", timeout=5000)
    box = _preview_size(page)
    assert box["width"] <= 200.5 and box["height"] <= 300.5, f"编辑页预览图尺寸超出 200×300 约束: {box}"


def test_s3_03_cover_file_input_preview_and_size_limit(page, base_url, tmp_path):
    """TC-S3-03 点击选择图片可预览；超过 5MB 的文件在前端被拦截并提示。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    big = tmp_path / "too_big.png"
    big.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (5 * 1024 * 1024 + 16))
    small = _make_png(tmp_path / "small.png", 200, 300)

    page.goto(base_url + "/books/add")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.set_input_files('input[name="cover_image"]', str(big))
    page.wait_for_timeout(400)
    assert dialogs, "超过 5MB 的封面文件未被前端拦截提示"
    assert "5MB" in dialogs[0], f"超大文件提示未说明大小限制: {dialogs[0]}"
    assert page.locator("#coverPreview img").count() == 0, "超大文件被拦截后仍生成了预览图"

    page.set_input_files('input[name="cover_image"]', str(small))
    page.wait_for_selector("#coverPreview img", timeout=5000)
    page.wait_for_function(
        "() => { const i = document.querySelector('#coverPreview img'); return i && i.complete && i.naturalWidth > 0; }"
    )
    assert page.locator("#coverPreview img").count() == 1, "点击选择图片后未显示预览图"


def test_s3_04_cover_frontend_rejects_non_image_type(page, base_url, tmp_path):
    """TC-S3-04 前端校验文件类型，非图片文件在选择/拖入时被拒绝并提示（与后端一致）。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    bad = tmp_path / "not_image.txt"
    bad.write_text("this is not an image", encoding="utf-8")

    page.goto(base_url + "/books/add")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.set_input_files('input[name="cover_image"]', str(bad))
    page.wait_for_timeout(400)
    assert dialogs, "前端未拦截非图片类型文件（未给出提示）"
    assert page.locator("#coverPreview img").count() == 0, "非图片文件仍生成了封面预览图"


def test_s3_05_edit_cover_drop_persists_upload(page, base_url, tmp_path):
    """TC-S3-05 编辑页拖拽选择封面并保存后，封面落库并在详情页按 200×300 展示。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("封面落库书"), author="某作者")
    sp.login(page, base_url, username)
    png = _make_png(tmp_path / "new_cover.png", 400, 600).read_bytes()

    page.goto(base_url + f"/books/{book_id}/edit")
    _drag_file_to_cover(page, png, "new_cover.png")
    page.wait_for_selector("#coverPreview img", timeout=5000)
    page.click("#bookForm button")
    page.wait_for_url(f"**/books/{book_id}", timeout=8000)
    row = sp.one("SELECT cover_image FROM books WHERE id=?", (book_id,))
    assert row and row["cover_image"] and row["cover_image"].startswith("/static/uploads/"), \
        f"保存后封面未写入数据库: {row}"
    saved = sp.ROOT / "app" / row["cover_image"].lstrip("/")
    assert saved.exists(), f"上传的封面文件不存在: {saved}"

    page.goto(base_url + f"/books/{book_id}")
    img = page.locator(f'img[src="{row["cover_image"]}"]')
    assert img.count() == 1, "详情页未展示新上传的封面"
    box = img.bounding_box()
    assert box and abs(box["width"] - 200) <= 3 and 280 <= box["height"] <= 305, \
        f"详情页封面展示尺寸不符合 200×300 约束: {box}"
    assert img.get_attribute("width") == "200" and img.get_attribute("height") == "300", \
        "详情页封面图片未设置 200×300 尺寸属性"


# ---------------- 1.1 用户故事 2：计划时间线可视化 ----------------

def test_s3_06_timeline_view_entry(page, base_url):
    """TC-S3-06 提供计划时间线视图入口，按开始日期展示计划及其任务节点。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book1 = sp.seed_book(uid, sp.unique("日程甲书"))
    book2 = sp.seed_book(uid, sp.unique("日程乙书"))
    plan1 = sp.seed_plan(uid, book1, start_date="2026-02-01")
    plan2 = sp.seed_plan(uid, book2, start_date="2026-01-01")
    task_title = sp.unique("日程任务")
    sp.seed_task(uid, plan1, task_title)
    sp.login(page, base_url, username)

    page.goto(base_url + "/plans")
    toggles = page.locator("a, button").filter(has_text=re.compile("时间线|Timeline"))
    assert toggles.count() > 0, "计划列表页未提供“时间线视图”入口/切换控件"
    toggles.first.click()
    page.wait_for_load_state("load")
    body = page.inner_text("body")
    assert "2026-02-01" in body and "2026-01-01" in body, "时间线视图未按开始日期展示各计划"
    assert task_title in body, "时间线视图未展示计划下的任务节点"


def test_s3_07_timeline_switch_and_english(page, base_url):
    """TC-S3-07 时间线与列表视图可互切，英文模式下显示 Timeline / List View 文案。"""
    username = sp.make_user(lang="en")
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("ScheduleBook"), author="Writer", category="SciFi")
    plan = sp.seed_plan(uid, book, planner="Planner", start_date="2026-03-01", description="Plan desc")
    sp.seed_task(uid, plan, "TaskOne", executor="Alice")
    sp.login(page, base_url, username)
    page.goto(base_url + "/lang/en")
    page.wait_for_load_state("load")

    page.goto(base_url + "/plans")
    timeline_btn = page.locator("a, button").filter(has_text=re.compile("Timeline"))
    assert timeline_btn.count() > 0, "英文计划列表页未提供 Timeline 视图切换入口"
    timeline_btn.first.click()
    page.wait_for_load_state("load")
    assert page.locator("a, button").filter(has_text=re.compile("List View")).count() > 0, \
        "时间线视图未提供切换回 List View 的入口"
    body = page.inner_text("body")
    assert "2026-03-01" in body and "TaskOne" in body, "英文时间线视图缺少计划日期或任务节点"


# ---------------- 1.1 用户故事 3：任务看板拖拽管理 ----------------

def test_s3_08_kanban_columns_and_cards(page, base_url):
    """TC-S3-08 计划详情页按未开始/进行中/已完成三列展示任务卡片。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("看板书"))
    plan = sp.seed_plan(uid, book)
    t1 = sp.seed_task(uid, plan, sp.unique("未开始任务"), status="未开始")
    t2 = sp.seed_task(uid, plan, sp.unique("进行中任务"), status="进行中")
    t3 = sp.seed_task(uid, plan, sp.unique("已完成任务"), status="已完成")
    sp.login(page, base_url, username)

    page.goto(base_url + f"/plans/{plan}")
    cols = page.locator(".kanban-col")
    assert cols.count() == 3, f"看板应包含 3 个状态列，实际 {cols.count()}"
    statuses = [cols.nth(i).get_attribute("data-status") for i in range(3)]
    assert statuses == ["未开始", "进行中", "已完成"], f"看板列状态顺序不符合预期: {statuses}"
    for tid, expected in [(t1, "未开始"), (t2, "进行中"), (t3, "已完成")]:
        col = page.locator(f'.kanban-col[data-status="{expected}"]')
        assert col.locator(f'.kanban-card[data-task-id="{tid}"]').count() == 1, \
            f"任务 {tid} 未出现在“{expected}”列"


def test_s3_09_kanban_drag_persists_and_syncs_progress(page, base_url):
    """TC-S3-09 拖拽任务卡片到“进行中”列后状态持久化，并联动计划进度与状态。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("拖拽书"))
    plan = sp.seed_plan(uid, book, progress=0)
    move_id = sp.seed_task(uid, plan, sp.unique("拖动任务"), status="未开始")
    sp.seed_task(uid, plan, sp.unique("已完成任务A"), status="已完成")
    sp.seed_task(uid, plan, sp.unique("已完成任务B"), status="已完成")
    sp.login(page, base_url, username)

    page.goto(base_url + f"/plans/{plan}")
    card = page.locator(f'.kanban-card[data-task-id="{move_id}"]')
    target = page.locator('.kanban-col[data-status="进行中"] .kanban-drop')
    with page.expect_response(
        lambda r: f"/plans/{plan}/task/{move_id}/update" in r.url and r.request.method == "POST"
    ) as info:
        card.drag_to(target)
    assert info.value.status in (200, 303), f"拖拽更新请求失败: {info.value.status}"
    assert _wait_until(
        lambda: (sp.one("SELECT status FROM tasks WHERE id=?", (move_id,)) or {}).get("status") == "进行中"
    ), "拖拽后任务状态未持久化为“进行中”"
    row = sp.one("SELECT progress, status FROM reading_plans WHERE id=?", (plan,))
    assert row["progress"] == 67, f"2/3 完成任务时进度应为 67%，实际 {row['progress']}%"
    assert row["status"] == "进行中", f"未全部完成任务时计划状态应为进行中，实际 {row['status']}"

    page.wait_for_selector(
        f'.kanban-col[data-status="进行中"] .kanban-card[data-task-id="{move_id}"]', timeout=8000
    )


def test_s3_10_kanban_drag_all_done_completes_plan(page, base_url):
    """TC-S3-10 将任务拖拽到“已完成”列且全部完成时，计划进度 100% 且状态变为已完成。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("完成书"))
    plan = sp.seed_plan(uid, book, progress=0)
    task_id = sp.seed_task(uid, plan, sp.unique("收尾任务"), status="未开始")
    sp.login(page, base_url, username)

    page.goto(base_url + f"/plans/{plan}")
    card = page.locator(f'.kanban-card[data-task-id="{task_id}"]')
    target = page.locator('.kanban-col[data-status="已完成"] .kanban-drop')
    with page.expect_response(
        lambda r: f"/plans/{plan}/task/{task_id}/update" in r.url and r.request.method == "POST"
    ) as info:
        card.drag_to(target)
    assert info.value.status in (200, 303), f"拖拽更新请求失败: {info.value.status}"
    assert _wait_until(
        lambda: (sp.one("SELECT status FROM tasks WHERE id=?", (task_id,)) or {}).get("status") == "已完成"
    ), "拖拽后任务状态未持久化为“已完成”"
    row = sp.one("SELECT progress, status FROM reading_plans WHERE id=?", (plan,))
    assert row["progress"] == 100 and row["status"] == "已完成", f"全部完成后计划未置为已完成: {row}"


def test_s3_11_kanban_isolated_between_users(page, base_url):
    """TC-S3-11 看板操作受用户隔离：他人计划不可见，也无法更新他人任务状态。"""
    owner = sp.make_user()
    owner_id = sp.user_id(owner)
    book = sp.seed_book(owner_id, sp.unique("隔离看板书"))
    plan = sp.seed_plan(owner_id, book)
    task_id = sp.seed_task(owner_id, plan, sp.unique("隔离任务"), status="未开始")
    other = sp.make_user()
    sp.login(page, base_url, other)

    resp = page.request.get(f"{base_url}/plans/{plan}")
    assert resp.status == 404, f"访问他人计划详情应返回 404，实际 {resp.status}"
    update = page.request.post(
        f"{base_url}/plans/{plan}/task/{task_id}/update",
        form={"status": "已完成"},
        max_redirects=0,
    )
    row = sp.one("SELECT status FROM tasks WHERE id=?", (task_id,))
    assert row["status"] == "未开始", f"越权请求修改了他人任务状态（HTTP {update.status}）"


# ---------------- 1.2 模板清理 ----------------

def test_s3_12_old_templates_removed_and_pages_ok(page, base_url):
    """TC-S3-12 清理未引用旧模板后所有在用页面仍返回 200，无模板缺失。"""
    templates = sp.ROOT / "app" / "templates"
    for rel in ("add.html", "edit.html", "plan_list.html", "plan_calendar.html", "reading_plans"):
        assert not (templates / rel).exists(), f"旧模板/目录未删除: {rel}"
    readme = (sp.ROOT / "README.md").read_text(encoding="utf-8")
    assert "sprint3.sql" in readme, "README 项目结构未同步 Sprint3 迁移脚本"
    assert "plan_calendar" not in readme, "README 仍引用已删除的旧模板"

    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("模板检查书"))
    plan = sp.seed_plan(uid, book)
    sp.seed_task(uid, plan, sp.unique("模板检查任务"))
    sp.login(page, base_url, username)
    paths = ["/", "/books", "/books/add", f"/books/{book}", f"/books/{book}/edit",
             "/plans", "/plans/add", f"/plans/{plan}", "/loans", "/statistics",
             "/login", "/register"]
    for path in paths:
        resp = page.request.get(base_url + path)
        body = resp.text()
        assert resp.status == 200, f"页面 {path} 返回 {resp.status}"
        assert "TemplateNotFound" not in body and "Internal Server Error" not in body, \
            f"页面 {path} 出现模板缺失或服务异常"


# ---------------- 1.3 国际化补齐 ----------------

def test_s3_13_english_pages_no_chinese_residue(page, base_url):
    """TC-S3-13 英文模式下首页、图书、计划、借阅、统计、登录注册均无硬编码中文残留。"""
    username = sp.make_user(lang="en")
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("EnglishBook"), author="EnglishAuthor",
                        category="SciFi", reading_status="待读")
    plan = sp.seed_plan(uid, book, planner="Planner", description="English plan")
    sp.seed_task(uid, plan, "EnglishTask", status="未开始", executor="Alice")
    sp.seed_loan(uid, sp.seed_book(uid, sp.unique("LoanedBook"), category="SciFi"), borrower="Bob")
    sp.login(page, base_url, username)
    page.goto(base_url + "/lang/en")
    page.wait_for_load_state("load")

    paths = ["/", "/books", f"/books/{book}", "/books/add", f"/books/{book}/edit",
             "/plans", "/plans/add", f"/plans/{plan}", "/loans", "/statistics",
             "/login", "/register"]
    failures = []
    for path in paths:
        page.goto(base_url + path)
        page.wait_for_load_state("load")
        text = _page_text_with_attrs(page).replace("中文", "")
        found = sorted(set(CJK.findall(text)))
        if found:
            failures.append(f"{path}: {found[:8]}")
    assert not failures, "英文模式下仍有中文残留: " + "; ".join(failures)


def test_s3_14_english_charts_translated(page, base_url):
    """TC-S3-14 英文模式下统计图表系列名、图例、状态枚举均切换为英文。"""
    username = sp.make_user(lang="en")
    uid = sp.user_id(username)
    sp.seed_book(uid, sp.unique("ChartSciFi"), category="SciFi", reading_status="已读")
    sp.seed_book(uid, sp.unique("ChartLit"), category="Novel", reading_status="待读")
    sp.login(page, base_url, username)
    page.goto(base_url + "/lang/en")
    page.wait_for_load_state("load")
    page.goto(base_url + "/statistics")
    page.wait_for_selector("#statusChart canvas", timeout=12000)

    charts = page.evaluate(
        """() => {
            const out = {};
            ['statusChart', 'monthlyChart', 'heatmapChart'].forEach(id => {
                const el = document.getElementById(id);
                const inst = (window.echarts && el) ? echarts.getInstanceByDom(el) : null;
                if (!inst) { out[id] = null; return; }
                const opt = inst.getOption();
                out[id] = {
                    seriesNames: (opt.series || []).map(s => s.name || ''),
                    statusData: id === 'statusChart' && opt.series && opt.series[0]
                        ? (opt.series[0].data || []).map(d => d.name) : []
                };
            });
            return out;
        }"""
    )
    assert charts["statusChart"] and charts["monthlyChart"] and charts["heatmapChart"], \
        f"统计图表未正常渲染: {charts}"
    assert charts["monthlyChart"]["seriesNames"] == ["Plans"], \
        f"月度趋势系列名未切换英文: {charts['monthlyChart']}"
    assert charts["heatmapChart"]["seriesNames"] == ["Loans"], \
        f"热力图系列名未切换英文: {charts['heatmapChart']}"
    names = charts["statusChart"]["statusData"]
    assert names, "阅读状态饼图数据为空"
    assert all(not CJK.search(str(n)) for n in names), \
        f"英文模式下阅读状态饼图图例仍为中文: {names}"
    assert set(names) <= {"To Read", "Reading", "Read"}, f"阅读状态枚举未映射为英文: {names}"


# ---------------- 2.1 Sprint2 遗留故障修复 ----------------

def test_s3_15_session_id_regenerated_on_login(page, base_url):
    """TC-S3-15 登录成功后生成全新 session_id，且旧会话标识立即失效。"""
    username = sp.make_user()
    password = "Test1234"
    sp.login(page, base_url, username)
    cookies = {c["name"]: c["value"] for c in page.context.cookies()}
    sid1 = cookies.get("session_id")
    assert sid1, "登录后未下发 session_id"

    parsed = urlparse(base_url)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
    body = urlencode({"username": username, "password": password})
    conn.request("POST", "/login", body, {
        "Content-Type": "application/x-www-form-urlencoded",
        "Cookie": f"session_id={sid1}",
    })
    resp = conn.getresponse()
    resp.read()
    set_cookie = resp.getheader("Set-Cookie") or ""
    conn.close()
    assert resp.status == 303, f"再次登录应 303 跳转，实际 {resp.status}"
    match = re.search(r"session_id=([^;]+)", set_cookie)
    assert match, f"登录响应未下发新的 session_id cookie: {set_cookie}"
    sid2 = match.group(1)
    assert sid2 != sid1, "登录前后 session_id 未刷新"

    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
    conn.request("GET", "/books/", headers={"Cookie": f"session_id={sid1}"})
    old_resp = conn.getresponse()
    old_resp.read()
    conn.close()
    assert old_resp.status == 401, f"旧 session_id 登录后仍可用，状态码 {old_resp.status}"

    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
    conn.request("GET", "/books/", headers={"Cookie": f"session_id={sid2}"})
    new_resp = conn.getresponse()
    new_resp.read()
    conn.close()
    assert new_resp.status == 200, f"新 session_id 无法访问受保护页面，状态码 {new_resp.status}"


def test_s3_16_loan_detail_owner_isolation(page, base_url):
    """TC-S3-16 借阅记录详情与归还操作按 owner_id 隔离，他人访问返回 404/403。"""
    owner = sp.make_user()
    owner_id = sp.user_id(owner)
    book = sp.seed_book(owner_id, sp.unique("越权借阅书"))
    loan_id = sp.seed_loan(owner_id, book, borrower="OwnerBorrower")
    other = sp.make_user()
    sp.login(page, base_url, other)

    resp = page.request.get(f"{base_url}/loans/{loan_id}")
    assert resp.status in (403, 404), f"访问他人借阅记录应返回 403/404，实际 {resp.status}"
    assert "OwnerBorrower" not in resp.text(), "越权响应泄露了他人借阅信息"
    ret = page.request.post(f"{base_url}/loans/{loan_id}/return", max_redirects=0)
    assert ret.status in (403, 404), f"越权归还他人借阅应被拒绝，实际 {ret.status}"
    row = sp.one("SELECT status, return_date FROM loans WHERE id=?", (loan_id,))
    assert row["status"] == "借出" and not row["return_date"], "越权请求修改了他人借阅记录"


def test_s3_17_return_book_syncs_storage_status(page, base_url):
    """TC-S3-17 归还图书后同步将图书 storage_status 恢复为“在库”。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("归还同步书"))
    loan_id = sp.seed_loan(uid, book_id, borrower="Returner")
    assert sp.one("SELECT storage_status FROM books WHERE id=?", (book_id,))["storage_status"] == "借出"
    sp.login(page, base_url, username)

    page.goto(base_url + "/loans")
    with page.expect_response(
        lambda r: f"/loans/{loan_id}/return" in r.url and r.request.method == "POST"
    ):
        page.click(f'form[action="/loans/{loan_id}/return"] button')
    page.wait_for_load_state("load")
    assert _wait_until(
        lambda: (sp.one("SELECT status FROM loans WHERE id=?", (loan_id,)) or {}).get("status") == "已归还"
    ), "归还操作未将借阅记录置为已归还"
    loan = sp.one("SELECT return_date FROM loans WHERE id=?", (loan_id,))
    assert loan["return_date"], "归还后未记录归还日期"
    book = sp.one("SELECT storage_status FROM books WHERE id=?", (book_id,))
    assert book["storage_status"] == "在库", f"归还后图书状态未恢复为在库，实际 {book['storage_status']}"


def test_s3_18_overdue_boundary_today_not_overdue(page, base_url):
    """TC-S3-18 应还日期当天不算超期，严格晚于应还日期才显示已超期。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    today_title = sp.unique("今日到期书")
    overdue_title = sp.unique("昨日超期书")
    due_today = date.today().isoformat()
    due_yesterday = (date.today() - timedelta(days=1)).isoformat()
    b1 = sp.seed_book(uid, today_title)
    b2 = sp.seed_book(uid, overdue_title)
    sp.seed_loan(uid, b1, due_date=due_today)
    sp.seed_loan(uid, b2, due_date=due_yesterday)
    sp.login(page, base_url, username)

    page.goto(base_url + "/loans")
    row_today = page.locator("tr", has_text=today_title)
    assert row_today.count() == 1, "未找到应还日期为今天的借阅行"
    assert "已超期" not in row_today.inner_text(), "应还日期当天被误判为已超期"
    row_over = page.locator("tr", has_text=overdue_title)
    assert row_over.count() == 1, "未找到已超期借阅行"
    assert "已超期" in row_over.inner_text(), "应还日期早于今天未标记已超期"
    assert row_over.locator(".badge.bg-danger").count() == 1, "已超期徽章样式缺失"


def test_s3_19_pending_purchase_cannot_be_borrowed(page, base_url):
    """TC-S3-19 待购买图书前端禁用借出按钮，后端直接调用借出接口也被拒绝。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("待购买书"), storage_status="待购买")
    sp.login(page, base_url, username)

    page.goto(base_url + f"/books/{book_id}")
    disabled = page.locator("button[disabled]").filter(has_text="借出")
    assert disabled.count() == 1, "待购买图书详情页未禁用借出按钮"
    resp = page.request.post(
        f"{base_url}/loans/{book_id}/loan",
        form={"borrower": "Bob"},
        max_redirects=0,
    )
    assert resp.status == 400, f"待购买图书借出应返回 400，实际 {resp.status}"
    assert "待购买" in resp.text(), "待购买图书借出未返回业务提示"
    assert sp.one("SELECT COUNT(*) c FROM loans WHERE book_id=?", (book_id,))["c"] == 0, \
        "待购买图书被成功借出并写入借阅记录"
    assert sp.one("SELECT storage_status FROM books WHERE id=?", (book_id,))["storage_status"] == "待购买"


def test_s3_20_csv_bom_and_category_filter(page, base_url):
    """TC-S3-20 CSV 导出写 UTF-8 BOM；统计页与 CSV 的 category 筛选同时生效。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sci = sp.unique("SciFiTitle")
    lit = sp.unique("LitTitle")
    sp.seed_book(uid, sci, category="科幻", price=11.0)
    sp.seed_book(uid, lit, category="文学", price=22.0)
    sp.login(page, base_url, username)

    raw = page.request.get(f"{base_url}/statistics/export.csv")
    assert raw.status == 200, f"CSV 导出返回 {raw.status}"
    data = raw.body()
    assert data.startswith(b"\xef\xbb\xbf"), "CSV 导出缺少 UTF-8 BOM"
    text = data.decode("utf-8-sig")
    assert "书名" in text and "作者" in text and "状态" in text and "购买价格" in text, \
        f"CSV 表头不符合预期: {text[:120]}"
    assert sci in text and lit in text, "CSV 导出未包含本人全部图书"

    filtered = page.request.get(f"{base_url}/statistics/export.csv", params={"category": "科幻"})
    ftext = filtered.body().decode("utf-8-sig")
    assert sci in ftext and lit not in ftext, "按分类导出 CSV 未按 category 过滤"

    page.goto(base_url + "/statistics")
    assert page.locator(".stat-card-books .stat-value").inner_text().strip() == "2", \
        "未筛选时图书总数统计应为 2"
    page.goto(base_url + "/statistics?category=" + quote("科幻"))
    assert page.locator(".stat-card-books .stat-value").inner_text().strip() == "1", \
        "按分类筛选后统计页图书总数未按 category 过滤"


def test_s3_21_category_filter_heatmap_uses_filtered_data(page, base_url):
    """TC-S3-21 统计页分类筛选对全部图表生效：热力图数据应随 category 变化，不受旧缓存影响。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    b_sci = sp.seed_book(uid, sp.unique("热力科幻"), category="科幻")
    b_lit = sp.seed_book(uid, sp.unique("热力文学"), category="文学")
    sp.seed_loan(uid, b_sci, loan_date="2026-01-01 09:00:00", due_date="2026-02-01")
    sp.seed_loan(uid, b_lit, loan_date="2026-01-01 14:00:00", due_date="2026-02-01")
    sp.login(page, base_url, username)

    page.goto(base_url + "/statistics")
    page.wait_for_load_state("load")
    page.goto(base_url + "/statistics?category=" + quote("科幻"))
    page.wait_for_load_state("load")
    html = page.content()
    match = re.search(r"var hd = (\{.*?\});", html)
    assert match, "统计页未输出热力图数据"
    hd = json.loads(match.group(1))
    assert hd.get("9") == 1, f"筛选科幻后 09 时借阅数应为 1，实际 {hd.get('9')}"
    assert hd.get("14") == 0, f"筛选科幻后热力图仍包含文学分类 14 时数据（缓存未按分类区分）: {hd.get('14')}"


def test_s3_22_websocket_completion_rate_matches_round(page, base_url):
    """TC-S3-22 WebSocket 推送的完成率与统一统计口径一致（四舍五入而非截断）。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("WS书"))
    plan = sp.seed_plan(uid, book)
    for status in ("已完成", "已完成", "未开始"):
        sp.seed_task(uid, plan, sp.unique("WS任务"), status=status)

    for _ in range(20):
        total = sp.one("SELECT COUNT(*) c FROM tasks")["c"]
        done = sp.one("SELECT COUNT(*) c FROM tasks WHERE status='已完成'")["c"]
        expected = round(done / total * 100)
        truncated = int(done / total * 100)
        if expected != truncated:
            break
        for status in ("已完成", "已完成", "未开始"):
            sp.seed_task(uid, plan, sp.unique("WS补充任务"), status=status)
    else:
        raise AssertionError("未能构造四舍五入与截断不同的完成率场景")
    page.goto(base_url + "/login")
    message = page.evaluate(
        """() => new Promise((resolve, reject) => {
            const ws = new WebSocket('ws://' + location.host + '/ws/stats');
            const timer = setTimeout(() => { ws.close(); reject(new Error('WebSocket 超时')); }, 8000);
            ws.onmessage = (e) => { clearTimeout(timer); ws.close(); resolve(JSON.parse(e.data)); };
            ws.onerror = () => { clearTimeout(timer); reject(new Error('WebSocket 连接失败')); };
        })"""
    )
    assert message.get("type") == "stats", f"WebSocket 首条消息类型异常: {message}"
    assert message.get("completion_rate") == expected, \
        f"WebSocket 完成率 {message.get('completion_rate')} 与统一口径 round={expected}（截断值 {truncated}）不一致"


# ---------------- 2.2 自测增强项 ----------------

def test_s3_23_input_maxlength_constraints(page, base_url):
    """TC-S3-23 书名/作者输入框设置 maxlength=100/50（添加页与编辑页）。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("长度约束书"))
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/add")
    assert page.get_attribute('input[name="title"]', "maxlength") == "100", "添加页书名缺少 maxlength=100"
    assert page.get_attribute('input[name="author"]', "maxlength") == "50", "添加页作者缺少 maxlength=50"
    page.goto(base_url + f"/books/{book}/edit")
    assert page.get_attribute('input[name="title"]', "maxlength") == "100", "编辑页书名缺少 maxlength=100"
    assert page.get_attribute('input[name="author"]', "maxlength") == "50", "编辑页作者缺少 maxlength=50"


def test_s3_24_field_level_validation_errors(page, base_url):
    """TC-S3-24 添加/编辑表单校验失败时在对应字段下方显示 invalid-feedback，而非顶部集中 alert。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("字段校验书"))
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/add")
    # 绕过前端 maxlength（如直接调用接口/篡改 DOM）时，后端仍应返回字段级错误
    page.evaluate("() => document.querySelector('input[name=\"author\"]').removeAttribute('maxlength')")
    page.fill('input[name="title"]', "Valid Title")
    page.fill('input[name="author"]', "A" * 51)
    page.fill('input[name="purchase_price"]', "abc")
    resp = _submit_book_form(page, "/books/add")
    assert resp.status == 400, f"作者超长/非法价格应返回 400，实际 {resp.status}: {resp.text()[:160]}"
    assert "is-invalid" in (page.get_attribute('input[name="author"]', "class") or ""), \
        "超长作者未标记 is-invalid"
    assert "is-invalid" in (page.get_attribute('input[name="purchase_price"]', "class") or ""), \
        "非法价格未标记 is-invalid"
    assert "is-invalid" not in (page.get_attribute('input[name="title"]', "class") or ""), \
        "合法书名被错误标记 is-invalid"
    author_fb = page.locator("#e-author")
    assert author_fb.is_visible() and "50" in author_fb.inner_text(), "作者字段缺少长度上限提示"
    price_fb = page.locator("#e-price")
    assert price_fb.is_visible() and "有效数字" in price_fb.inner_text(), "价格字段缺少“请输入有效数字”提示"
    assert page.locator(".alert-danger").count() == 0, "字段级校验仍使用顶部集中式 alert"

    page.goto(base_url + f"/books/{book}/edit")
    page.evaluate("() => document.querySelector('input[name=\"author\"]').removeAttribute('maxlength')")
    page.fill('input[name="author"]', "A" * 51)
    page.fill('input[name="purchase_price"]', "abc")
    edit_resp = _submit_book_form(page)
    assert edit_resp.status == 400, f"编辑页非法提交应返回 400，实际 {edit_resp.status}"
    assert "is-invalid" in (page.get_attribute('input[name="author"]', "class") or ""), \
        "编辑页超长作者未标记 is-invalid"
    assert "is-invalid" in (page.get_attribute('input[name="purchase_price"]', "class") or ""), \
        "编辑页非法价格未标记 is-invalid"
    assert page.locator('input[name="author"] + .invalid-feedback').is_visible(), \
        "编辑页作者下方缺少可见 invalid-feedback"
    assert page.locator('input[name="purchase_price"] + .invalid-feedback').is_visible(), \
        "编辑页价格下方缺少可见 invalid-feedback"
    assert page.locator(".alert-danger").count() == 0, "编辑页字段级校验仍使用顶部集中式 alert"


def test_s3_25_empty_required_fields_inline_feedback(page, base_url):
    """TC-S3-25 必填项为空提交时，同样应在对应字段下方显示字段级错误提示。"""
    username = sp.make_user()
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/add")
    resp = _submit_book_form(page, "/books/add")
    assert resp.status == 400, f"空表单提交应返回带字段级错误的 400，实际 {resp.status}: {resp.text()[:200]}"
    for name in ("title", "author"):
        cls = page.get_attribute(f'input[name="{name}"]', "class") or ""
        assert "is-invalid" in cls, f"字段 {name} 为空提交后未标记 is-invalid"
        feedback = page.locator(f"#e-{name}")
        assert feedback.is_visible() and feedback.inner_text().strip(), f"字段 {name} 缺少可见错误提示"
    assert page.locator(".alert-danger").count() == 0, "字段级校验仍使用顶部集中式 alert"


def test_s3_26_storage_status_check_constraint(page, base_url):
    """TC-S3-26 数据库层为 books.storage_status 设置 CHECK 约束，非法值被拒绝。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    conn = sqlite3.connect(sp.DB_FILE, timeout=10)
    try:
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='books'"
        ).fetchone()[0] or ""
        upper = ddl.upper()
        assert "CHECK" in upper and "STORAGE_STATUS" in upper, \
            f"books 表 DDL 缺少 storage_status CHECK 约束: {ddl}"
        title = sp.unique("非法状态书")
        try:
            conn.execute(
                "INSERT INTO books(title, author, storage_status, owner_id) VALUES (?,?,?,?)",
                (title, "Tester", "非法状态", uid),
            )
            conn.commit()
            raise AssertionError("storage_status 非法值被数据库接受，CHECK 约束未生效")
        except sqlite3.IntegrityError:
            conn.rollback()
        conn.execute(
            "INSERT INTO books(title, author, storage_status, owner_id) VALUES (?,?,?,?)",
            (title, "Tester", "待购买", uid),
        )
        conn.commit()
        row = conn.execute("SELECT id FROM books WHERE title=?", (title,)).fetchone()
        assert row, "合法在库状态插入失败"
        try:
            conn.execute("UPDATE books SET storage_status='未知状态' WHERE id=?", (row[0],))
            conn.commit()
            raise AssertionError("UPDATE 为非法 storage_status 未被 CHECK 约束拦截")
        except sqlite3.IntegrityError:
            conn.rollback()
        conn.execute("DELETE FROM books WHERE id=?", (row[0],))
        conn.commit()
    finally:
        conn.close()


def test_s3_27_index_completion_donut_consistent_with_stats(page, base_url):
    """TC-S3-27 首页增加完成率环状图，口径与统计页一致（统一统计服务）。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("环状图书"))
    plan = sp.seed_plan(uid, book)
    for status in ("已完成", "已完成", "未开始"):
        sp.seed_task(uid, plan, sp.unique("环状任务"), status=status)
    sp.login(page, base_url, username)

    page.goto(base_url + "/")
    page.wait_for_selector("#completionChart canvas", timeout=12000)
    donut_value = page.evaluate(
        """() => {
            const el = document.getElementById('completionChart');
            const inst = (window.echarts && el) ? echarts.getInstanceByDom(el) : null;
            if (!inst) return null;
            const data = inst.getOption().series[0].data || [];
            return data.length ? data[0].value : null;
        }"""
    )
    assert donut_value == 67, f"首页完成率环状图数据应为 67，实际 {donut_value}"

    page.goto(base_url + "/statistics")
    stat_rate = page.locator(".stat-card-rate .stat-value").inner_text().strip()
    assert stat_rate.startswith("67"), f"统计页完成率与首页不一致: {stat_rate}"


def test_s3_28_home_completion_consistent_after_ws_push(page, base_url):
    """TC-S3-28 首页实时更新后仍展示当前用户完成率，与统计页口径一致（不被全局数据覆盖）。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("实时口径书"))
    plan = sp.seed_plan(uid, book)
    for status in ("已完成", "已完成", "未开始"):
        sp.seed_task(uid, plan, sp.unique("实时口径任务"), status=status)

    # 制造其他用户的已完成任务，使全局完成率与当前用户（67%）明显不同
    other = sp.make_user()
    other_id = sp.user_id(other)
    other_book = sp.seed_book(other_id, sp.unique("他人口径书"))
    other_plan = sp.seed_plan(other_id, other_book)
    conn = sp.db()
    try:
        for i in range(120):
            conn.execute(
                "INSERT INTO tasks(plan_id, title, description, status, owner_id) VALUES (?,?,?,?,?)",
                (other_plan, f"bulk-{i}", f"bulk-{i}", "已完成", other_id),
            )
        conn.commit()
    finally:
        conn.close()
    sp.login(page, base_url, username)

    page.goto(base_url + "/")
    page.wait_for_selector("#completionChart canvas", timeout=12000)
    page.wait_for_timeout(1500)  # 等待 WebSocket 首条推送应用
    h3_values = page.locator(".row.g-3 h3").all_inner_texts()
    assert h3_values and h3_values[3].strip() == "67%", \
        f"WebSocket 推送覆盖了当前用户完成率：首页卡片显示 {h3_values[3] if len(h3_values) > 3 else h3_values}，应为 67%"
