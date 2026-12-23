"""Sprint0 验收测试：图书增删改查、列表、空状态、搜索（基于 req-sprint0）。"""
import re
import sqlite3
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "books.db"


def _field_error(page, name):
    """判断字段下方/旁边是否存在可见的错误提示。"""
    return page.evaluate(
        """(name) => {
            const el = document.querySelector(`[name="${name}"]`);
            if (!el) return false;
            if (el.classList.contains('is-invalid')) return true;
            const box = el.closest('.mb-3') || el.parentElement;
            const candidates = box ? box.querySelectorAll('.invalid-feedback, .text-danger, .error, .error-message') : [];
            for (const c of candidates) {
                if (c.innerText && c.innerText.trim()) return true;
            }
            let next = el.nextElementSibling;
            for (let i = 0; i < 3 && next; i++, next = next.nextElementSibling) {
                if (/error|invalid|danger/i.test(next.className) && next.innerText.trim()) return true;
            }
            return false;
        }""",
        name,
    )


def test_s0_01_add_book_success_with_message(page, base_url):
    """TC-S0-01 添加图书：必填书名与作者，保存后给出成功提示并回到列表。"""
    page.goto(base_url + "/add")
    page.fill('input[name="title"]', "S0验收新书")
    page.fill('input[name="author"]', "S0作者")
    page.click('button[type="submit"]')
    page.wait_for_load_state("load")

    assert page.url.rstrip("/") == base_url, f"提交后未跳转至图书列表页，当前地址: {page.url}"
    body = page.inner_text("body")
    assert "S0验收新书" in body, "新增的图书未出现在列表中"
    assert "添加成功" in body, "保存成功后未显示“添加成功”提示"


def test_s0_02_required_field_errors(page, base_url):
    """TC-S0-02 添加校验：书名、作者缺失时阻止提交并在对应字段下方显示红色错误提示。"""
    page.goto(base_url + "/add")
    page.click('button[type="submit"]')
    page.wait_for_timeout(300)

    assert page.url.endswith("/add"), "必填字段为空时页面不应提交成功"
    assert _field_error(page, "title"), "书名字段下方未显示错误提示"
    assert _field_error(page, "author"), "作者字段下方未显示错误提示"


def test_s0_03_book_list_basic(page, base_url):
    """TC-S0-03 图书列表：首页以表格展示书名、作者、阅读状态。"""
    page.goto(base_url + "/")
    headers = page.locator("table thead th").all_inner_texts()
    assert "书名" in headers and "作者" in headers and "阅读状态" in headers, f"表头缺少必要列: {headers}"
    rows = page.locator("table tbody tr").all_inner_texts()
    assert len(rows) >= 3, "示例图书未完整展示"
    for name in ("三体", "活着", "百年孤独"):
        assert any(name in r for r in rows), f"列表中缺少图书: {name}"


def test_s0_04_empty_state(page, base_url):
    """TC-S0-04 空状态：无图书时显示“暂无图书，点击添加”提示和添加入口。"""
    conn = sqlite3.connect(DB_FILE)
    conn.execute("DELETE FROM books")
    conn.commit()
    conn.close()

    page.goto(base_url + "/")
    body = page.inner_text("body")
    assert "暂无图书，点击添加" in body, "空列表缺少“暂无图书，点击添加”提示"
    assert page.locator('a[href="/add"]').count() > 0, "空状态缺少添加图书入口"


def test_s0_05_edit_book_status(page, base_url):
    """TC-S0-05 编辑图书：修改阅读状态为“已读”并提交，列表展示更新后的数据。"""
    page.goto(base_url + "/")
    row = page.locator("table tbody tr", has_text="三体").first
    row.locator('a[href^="/edit/"]').click()
    page.wait_for_load_state("load")
    assert "/edit/" in page.url, "未进入编辑页面"

    page.select_option('select[name="reading_status"]', "已读")
    page.fill('textarea[name="user_notes"]', "S0 验收读后感")
    page.click('button[type="submit"]')
    page.wait_for_load_state("load")

    assert page.url.rstrip("/") == base_url, "编辑提交后未返回列表页"
    updated = page.locator("table tbody tr", has_text="三体").first.inner_text()
    assert "已读" in updated, "编辑后的阅读状态未在列表中更新"


def test_s0_06_invalid_price_rejected(page, base_url):
    """TC-S0-06 非法数据拦截：价格字段输入字母时阻止提交并提示“请输入有效数字”。"""
    page.goto(base_url + "/add")
    page.fill('input[name="title"]', "S0非法价格")
    page.fill('input[name="author"]', "S0作者")
    page.evaluate(
        """() => {
            const el = document.querySelector('input[name="purchase_price"]');
            el.removeAttribute('type');
            el.value = 'abc';
        }"""
    )
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/add")) as info:
        page.click('button[type="submit"]')
    response = info.value
    assert response.status == 400, f"价格输入字母应返回 400 业务提示，实际 {response.status}"
    assert "请输入有效数字" in response.text(), "未提示“请输入有效数字”"


def test_s0_07_delete_book(page, base_url):
    """TC-S0-07 删除图书：点击删除后图书从列表移除。"""
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(base_url + "/")
    before = page.locator("table tbody tr").count()
    row = page.locator("table tbody tr", has_text="活着").first
    row.locator('form[action^="/delete/"] button').click()
    page.wait_for_load_state("load")

    assert page.url.rstrip("/") == base_url, "删除后未刷新列表"
    assert page.locator("table tbody tr").count() == before - 1, "删除后行数未减少"
    assert "活着" not in page.locator("table tbody").inner_text(), "已删除的图书仍在列表中"


def test_s0_08_search_fuzzy_and_case_insensitive(page, base_url):
    """TC-S0-08 搜索：按名称或作者模糊匹配，英文不区分大小写。"""
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        """INSERT INTO books(title, author, reading_status, storage_status, rating)
           VALUES (?, ?, '待读', '在库', 3)""",
        ("Animal Farm", "George Orwell"),
    )
    conn.commit()
    conn.close()

    page.goto(base_url + "/")
    page.fill('input[name="search"]', "刘慈")
    page.click('button[type="submit"]')
    page.wait_for_load_state("load")
    body = page.inner_text("table tbody")
    assert "三体" in body, "按作者部分关键词“刘慈”未匹配到《三体》"

    page.fill('input[name="search"]', "george")
    page.click('button[type="submit"]')
    page.wait_for_load_state("load")
    body = page.inner_text("table tbody")
    assert "Animal Farm" in body, "英文作者搜索未忽略大小写"
