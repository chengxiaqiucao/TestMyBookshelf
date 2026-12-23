"""Sprint5 验收测试：CSV 导出/导入、借阅续借与到期提醒、前序遗留故障修复。"""
import csv
import io
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support as sp

EXPORT_HEADERS = ["书名", "作者", "ISBN", "出版社", "出版日期", "购买日期", "购买者",
                  "购买价格", "阅读状态", "在库状态", "分类", "评分", "简介"]


def _set_created(book_id, ts):
    sp.execute("UPDATE books SET created_at=? WHERE id=?", (ts, book_id))


def _csv_bytes(header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def _import_file(page, base_url, filename, content, mime="text/csv"):
    return page.request.post(
        base_url + "/books/import",
        multipart={"file": {"name": filename, "mimeType": mime, "buffer": content}},
    )


def _export_csv(page, base_url, query=""):
    resp = page.request.get(base_url + "/books/export.csv" + query)
    assert resp.status == 200, f"导出接口返回 {resp.status}"
    data = resp.body()
    assert data.startswith(b"\xef\xbb\xbf"), "导出 CSV 缺少 UTF-8 BOM"
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    return rows


def _titles(page):
    return [t.strip() for t in page.locator("table tbody tr td:first-child a").all_inner_texts()]


# ---------------- 1.1 图书数据导出（CSV） ----------------

def test_s5_01_export_entry_bom_and_columns(page, base_url):
    """TC-S5-01 图书列表页提供导出入口，CSV 带 UTF-8 BOM 且 13 列完整。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    title = sp.unique("导出完整书")
    book_id = sp.seed_book(uid, title, author="AuthorX", price=12.5, reading_status="已读",
                           storage_status="在库", category="科幻", purchase_date="2024-05-20",
                           purchaser="BuyerX", description="DescX")
    sp.execute(
        "UPDATE books SET isbn=?, publisher=?, publish_date=?, rating=? WHERE id=?",
        ("978-7-000-00000-0", "测试出版社", "2020-01-02", 4, book_id),
    )
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/")
    link = page.locator('a[href^="/books/export.csv"]')
    assert link.count() == 1, "图书列表页缺少“导出 CSV”入口"
    assert "导出 CSV" in link.inner_text(), "导出入口文案不正确"
    href = link.get_attribute("href") or ""
    rows = _export_csv(page, base_url, href[len("/books/export.csv"):] if href.startswith("/books/export.csv") else "")
    assert rows and rows[0] == EXPORT_HEADERS, f"导出表头不符合 13 列要求: {rows[0] if rows else None}"
    data_rows = [r for r in rows[1:] if any(v.strip() for v in r)]
    assert len(data_rows) == 1, f"导出数据行数异常: {data_rows}"
    row = data_rows[0]
    assert row[0] == title and row[1] == "AuthorX", f"书名/作者列错误: {row}"
    assert row[2] == "978-7-000-00000-0" and row[3] == "测试出版社", f"ISBN/出版社列错误: {row}"
    assert row[4] == "2020-01-02" and row[5] == "2024-05-20" and row[6] == "BuyerX", f"日期/购买者列错误: {row}"
    assert float(row[7]) == 12.5, f"购买价格列错误: {row[7]}"
    assert row[8] == "已读" and row[9] == "在库" and row[10] == "科幻", f"状态/分类列错误: {row}"
    assert row[11] == "4" and row[12] == "DescX", f"评分/简介列错误: {row}"


def test_s5_02_export_only_current_user(page, base_url):
    """TC-S5-02 导出仅包含当前登录用户的图书，不泄露其他用户数据。"""
    owner = sp.make_user()
    owner_id = sp.user_id(owner)
    mine = sp.unique("我的导出书")
    sp.seed_book(owner_id, mine, author="MineAuthor")
    other = sp.make_user()
    other_id = sp.user_id(other)
    theirs = sp.unique("他人的书")
    sp.seed_book(other_id, theirs, author="OtherAuthor")
    sp.login(page, base_url, owner)

    rows = _export_csv(page, base_url)
    titles = [r[0] for r in rows[1:] if r]
    assert mine in titles, "导出未包含当前用户图书"
    assert theirs not in titles, "导出泄露了其他用户图书"
    assert len(titles) == 1, f"导出包含非本人记录: {titles}"


def test_s5_03_export_respects_search(page, base_url):
    """TC-S5-03 导出遵循当前搜索条件，仅导出匹配图书。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    tag = sp.unique("Exp")
    match_title = f"Match{tag}"
    other_title = f"Other{tag}"
    sp.seed_book(uid, match_title, author="Tester")
    sp.seed_book(uid, other_title, author="Tester")
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/?search=" + quote(match_title))
    link = page.locator('a[href^="/books/export.csv"]')
    assert link.count() == 1, "搜索页缺少导出入口"
    href = link.get_attribute("href") or ""
    assert "search=" in href, f"导出入口未携带当前搜索词: {href}"
    query = href[len("/books/export.csv"):] if href.startswith("/books/export.csv") else ""
    rows = _export_csv(page, base_url, query)
    titles = [r[0] for r in rows[1:] if r]
    assert titles == [match_title], f"导出未遵循当前搜索条件，实际导出: {titles}"


def test_s5_04_export_sort_and_invalid_fallback(page, base_url):
    """TC-S5-04 导出遵循排序参数；排序参数非法时回退默认排序且不报错。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    for title, price, ts in [("Alpha", 10.0, "2026-01-01 10:00:00"),
                             ("Beta", 30.0, "2026-03-01 10:00:00"),
                             ("Gamma", 20.0, "2026-02-01 10:00:00")]:
        bid = sp.seed_book(uid, title, price=price)
        _set_created(bid, ts)
    sp.login(page, base_url, username)

    rows = _export_csv(page, base_url, "?sort=title&order=asc")
    assert [r[0] for r in rows[1:] if r] == ["Alpha", "Beta", "Gamma"], "导出未按书名升序排序"
    rows = _export_csv(page, base_url, "?sort=purchase_price&order=desc")
    assert [r[0] for r in rows[1:] if r] == ["Beta", "Gamma", "Alpha"], "导出未按价格降序排序"
    resp = page.request.get(base_url + "/books/export.csv?sort=bad_col&order=bad_dir")
    assert resp.status == 200, f"非法排序参数导致导出返回 {resp.status}"
    rows = list(csv.reader(io.StringIO(resp.body().decode("utf-8-sig"))))
    assert [r[0] for r in rows[1:] if r] == ["Beta", "Gamma", "Alpha"], \
        "非法排序参数未回退默认创建时间降序"


# ---------------- 1.2 图书数据导入（CSV） ----------------

def test_s5_05_import_page_and_entry(page, base_url):
    """TC-S5-05 图书列表提供导入入口，/books/import 提供 CSV 上传页面。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    page.goto(base_url + "/books/")
    link = page.locator('a[href="/books/import"]')
    assert link.count() == 1, "图书列表页缺少导入入口"
    link.first.click()
    page.wait_for_load_state("load")
    assert page.url.rstrip("/").endswith("/books/import"), f"未进入导入页面: {page.url}"
    form = page.locator('form[action="/books/import"]')
    assert form.count() == 1, "导入页面缺少上传表单"
    file_input = page.locator('input[type="file"][name="file"]')
    assert file_input.count() == 1, "导入页面缺少文件选择控件"
    accept = file_input.get_attribute("accept") or ""
    assert ".csv" in accept, f"文件选择控件未限制 .csv: {accept}"
    body = page.inner_text("body")
    assert "UTF-8" in body and "1MB" in body and "500" in body, "导入页面缺少格式/大小/行数提示"


def test_s5_06_import_via_browser_form(page, base_url, tmp_path):
    """TC-S5-06 通过导入页面选择 CSV 提交后展示成功条数、跳过条数与失败原因。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    title = sp.unique("页面导入书")
    csv_file = tmp_path / "ui_import.csv"
    csv_file.write_bytes(_csv_bytes(["书名", "作者"], [[title, "UiAuthor"]]))

    page.goto(base_url + "/books/import")
    page.set_input_files("#importFile", str(csv_file))
    with page.expect_response(
        lambda r: "/books/import" in r.url and r.request.method == "POST"
    ) as info:
        page.click('form[action="/books/import"] button')
    page.wait_for_load_state("load")
    resp = info.value
    alert = page.locator(".alert-danger").inner_text() if page.locator(".alert-danger").count() else ""
    assert resp.status == 200, f"通过导入页面提交 CSV 返回 {resp.status}（页面提示：{alert}）"
    body = page.inner_text("body")
    assert "成功导入 1 条" in body and "跳过 0 条" in body, f"导入结果展示不正确: {body[:200]}"
    row = sp.one("SELECT owner_id FROM books WHERE title=?", (title,))
    assert row and row["owner_id"] == sp.user_id(username), "页面导入的图书未归属当前用户"


def test_s5_07_import_valid_defaults_and_result(page, base_url):
    """TC-S5-07 合法 CSV 批量导入：默认值、空行忽略、失败行跳过并展示结果与明细。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    tag = sp.unique("Imp")
    v1 = f"BookValid1{tag}"
    v2 = f"BookValid2{tag}"
    header = ["书名", "作者", "购买价格", "评分", "阅读状态", "在库状态", "分类", "简介"]
    rows = [
        [v1, "Author1", "12.5", "4", "已读", "在库", "科幻", "Desc1"],
        [v2, "Author,Two", "", "", "", "", "", ""],
        ["", "NoTitle", "10", "3", "待读", "在库", "", ""],
        ["", "", "", "", "", "", "", ""],
    ]
    content = _csv_bytes(header, rows)
    sp.login(page, base_url, username)
    resp = _import_file(page, base_url, "books.csv", content)
    assert resp.status == 200, f"合法 CSV 导入返回 {resp.status}: {resp.text()[:200]}"
    body = resp.text()
    assert "成功导入 2 条" in body and "跳过 1 条" in body, "导入结果统计不正确"
    assert "第 4 行" in body and "书名" in body, "未展示失败行号与失败原因"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE owner_id=?", (uid,))["c"] == 2, \
        "导入后图书数量不符合预期（默认值/空行处理异常）"

    r1 = sp.one("SELECT * FROM books WHERE title=?", (v1,))
    assert r1 and r1["author"] == "Author1" and float(r1["purchase_price"]) == 12.5, "首行字段导入错误"
    assert r1["rating"] == 4 and r1["reading_status"] == "已读" and r1["storage_status"] == "在库", "首行状态字段错误"
    assert r1["category"] == "科幻" and r1["description"] == "Desc1", "首行分类/简介错误"
    r2 = sp.one("SELECT * FROM books WHERE title=?", (v2,))
    assert r2 and r2["author"] == "Author,Two", "含逗号作者或第二行导入错误"
    assert float(r2["purchase_price"]) == 0.0 and r2["rating"] == 3, "购买价格/评分默认值错误"
    assert r2["reading_status"] == "待读" and r2["storage_status"] == "在库", "阅读/在库状态默认值错误"

    page.goto(base_url + "/books/?search=" + quote(v1))
    assert _titles(page) == [v1], "导入后在图书列表无法检索到新增图书"


def test_s5_08_import_row_validation(page, base_url):
    """TC-S5-08 逐行校验：书名/作者长度、价格、评分、状态非法时跳过并记录原因，合法行入库。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    tag = sp.unique("Row")
    valid1 = f"ValidRow{tag}"
    valid2 = f"ValidDefaults{tag}"
    header = ["书名", "作者", "购买价格", "评分", "阅读状态", "在库状态"]
    rows = [
        [valid1, "Author", "10", "3", "待读", "在库"],
        ["", "BadTitle", "10", "3", "待读", "在库"],
        ["A" * 101, "Author", "10", "3", "待读", "在库"],
        ["LongAuthor", "B" * 51, "10", "3", "待读", "在库"],
        ["BadPrice", "Author", "abc", "3", "待读", "在库"],
        ["NegPrice", "Author", "-1", "3", "待读", "在库"],
        ["OverPrice", "Author", "1000001", "3", "待读", "在库"],
        ["BadRating", "Author", "10", "6", "待读", "在库"],
        ["FloatRating", "Author", "10", "3.5", "待读", "在库"],
        ["BadReading", "Author", "10", "3", "未知状态", "在库"],
        ["BadStorage", "Author", "10", "3", "待读", "未知状态"],
        [valid2, "Author2", "", "", "", ""],
    ]
    sp.login(page, base_url, username)
    resp = _import_file(page, base_url, "rows.csv", _csv_bytes(header, rows))
    assert resp.status == 200, f"含失败行的 CSV 导入返回 {resp.status}: {resp.text()[:200]}"
    body = resp.text()
    assert "成功导入 2 条" in body and "跳过 10 条" in body, "逐行校验统计结果不正确"
    assert "跳过明细" in body, "未展示失败行明细"
    for line in range(3, 13):
        assert f"第 {line} 行" in body, f"失败明细缺少第 {line} 行"
    for keyword in ("书名", "作者", "购买价格", "评分", "阅读状态", "在库状态"):
        assert keyword in body, f"失败原因缺少 {keyword} 提示"

    titles = [r["title"] for r in sp.query("SELECT title FROM books WHERE owner_id=?", (uid,))]
    assert sorted(titles) == sorted([valid1, valid2]), f"入库图书不符合预期: {titles}"
    r2 = sp.one("SELECT * FROM books WHERE title=?", (valid2,))
    assert float(r2["purchase_price"]) == 0.0 and r2["rating"] == 3, "空值默认价格/评分错误"
    assert r2["reading_status"] == "待读" and r2["storage_status"] == "在库", "空值默认状态错误"


def test_s5_09_import_file_validation(page, base_url):
    """TC-S5-09 导入文件校验：扩展名、大小、UTF-8 编码不满足时返回 400 并提示。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sp.login(page, base_url, username)
    valid = _csv_bytes(["书名", "作者"], [["X", "Y"]])

    resp = _import_file(page, base_url, "books.txt", valid)
    assert resp.status == 400 and "仅支持 CSV 文件" in resp.text(), \
        f"非 .csv 扩展名未返回 400 提示: {resp.status} {resp.text()[:120]}"
    big = b"\xe4\xb9\xa6\xe5\x90\x8d,\xe4\xbd\x9c\xe8\x80\x85\n" + b"A" * (1024 * 1024 + 16)
    resp = _import_file(page, base_url, "big.csv", big)
    assert resp.status == 400 and "1MB" in resp.text(), \
        f"超过 1MB 文件未返回 400 提示: {resp.status} {resp.text()[:120]}"
    gbk = "书名,作者\n测试,作者\n".encode("gbk")
    resp = _import_file(page, base_url, "gbk.csv", gbk)
    assert resp.status == 400 and "UTF-8" in resp.text(), \
        f"非 UTF-8 编码未返回 400 提示: {resp.status} {resp.text()[:120]}"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE owner_id=?", (uid,))["c"] == 0, \
        "校验失败的文件仍写入了图书"


def test_s5_10_import_header_and_row_limit(page, base_url):
    """TC-S5-10 缺少必需列表头、数据行超过 500 行时返回 400 并提示。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sp.login(page, base_url, username)

    missing_header = _csv_bytes(["书名", "购买价格"], [["X", "1"]])
    resp = _import_file(page, base_url, "header.csv", missing_header)
    assert resp.status == 400 and "缺少必要列" in resp.text(), \
        f"缺少作者列未返回 400 提示: {resp.status} {resp.text()[:120]}"

    rows = [[f"Book{i}", "Author"] for i in range(501)]
    too_many = _csv_bytes(["书名", "作者"], rows)
    resp = _import_file(page, base_url, "many.csv", too_many)
    assert resp.status == 400 and "500" in resp.text(), \
        f"超过 500 行未返回 400 提示: {resp.status} {resp.text()[:120]}"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE owner_id=?", (uid,))["c"] == 0, \
        "校验失败的导入仍写入了图书"


def test_s5_11_import_exported_bom_csv_roundtrip(page, base_url):
    """TC-S5-11 导入由本系统导出的带 BOM CSV 文件，表头应被正确识别并导入成功。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    title = sp.unique("往返导出书")
    sp.seed_book(uid, title, author="RoundAuthor", price=15.0, category="科幻")
    sp.login(page, base_url, username)

    export_resp = page.request.get(base_url + "/books/export.csv")
    content = export_resp.body()
    assert content.startswith(b"\xef\xbb\xbf"), "前置条件失败：导出文件缺少 BOM"
    resp = _import_file(page, base_url, "exported.csv", content)
    alert = ""
    if resp.status != 200:
        match = re.search(r'<div class="alert alert-danger">(.*?)</div>', resp.text(), re.S)
        alert = match.group(1).strip() if match else ""
    assert resp.status == 200, f"导入系统导出的带 BOM CSV 返回 {resp.status}（提示：{alert}）"
    assert "成功导入 1 条" in resp.text(), "导入导出文件结果统计不正确"
    assert sp.one("SELECT COUNT(*) c FROM books WHERE owner_id=? AND title=?", (uid, title))["c"] == 2, \
        "带 BOM 的导出文件未能成功导入为新增图书"


# ---------------- 1.3 借阅续借与到期提醒 ----------------

def test_s5_12_renew_button_and_due_plus_30_days(page, base_url):
    """TC-S5-12 未归还记录显示续借操作，续借后应还日期延后 30 天并返回借阅历史页。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    title = sp.unique("续借书")
    book_id = sp.seed_book(uid, title)
    old_due = date.today() + timedelta(days=10)
    loan_id = sp.seed_loan(uid, book_id, due_date=old_due.isoformat())
    sp.login(page, base_url, username)

    page.goto(base_url + "/loans/")
    row = page.locator("tr", has_text=title)
    form = row.locator(f'form[action="/loans/{loan_id}/renew"]')
    assert form.count() == 1, "未归还借阅记录缺少续借操作"
    assert "续借" in form.inner_text(), "续借按钮文案不正确"
    with page.expect_navigation(wait_until="load"):
        form.locator("button").click()
    assert urlparse(page.url).path.rstrip("/") == "/loans", f"续借后未返回借阅历史页: {page.url}"
    new_due = old_due + timedelta(days=30)
    row_db = sp.one("SELECT due_date, status FROM loans WHERE id=?", (loan_id,))
    assert row_db["due_date"] == new_due.isoformat(), \
        f"续借后应还日期应为 {new_due.isoformat()}，实际 {row_db['due_date']}"
    assert row_db["status"] == "借出", "续借不应改变借阅状态"
    row = page.locator("tr", has_text=title)
    assert new_due.isoformat() in row.inner_text(), "借阅页未显示续借后的应还日期"


def test_s5_13_renew_returned_rejected(page, base_url):
    """TC-S5-13 已归还记录不可续借：页面无续借操作，接口返回 400 并给出业务提示。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    title = sp.unique("已归还书")
    book_id = sp.seed_book(uid, title)
    due = date.today() + timedelta(days=5)
    loan_id = sp.seed_loan(uid, book_id, due_date=due.isoformat(),
                           return_date=date.today().isoformat(), status="已归还")
    sp.login(page, base_url, username)

    page.goto(base_url + "/loans/")
    row = page.locator("tr", has_text=title)
    assert row.locator("form[action$='/renew']").count() == 0, "已归还记录不应显示续借按钮"
    resp = page.request.post(f"{base_url}/loans/{loan_id}/renew", max_redirects=0)
    assert resp.status == 400, f"续借已归还记录应返回 400，实际 {resp.status}"
    assert "已归还" in resp.text() and "续借" in resp.text(), "已归还记录续借未返回业务提示"
    row_db = sp.one("SELECT due_date FROM loans WHERE id=?", (loan_id,))
    assert row_db["due_date"] == due.isoformat(), "已归还记录续借修改了应还日期"


def test_s5_14_renew_owner_isolation(page, base_url):
    """TC-S5-14 仅本人借阅记录可续借：非本人记录续借返回 404 且不修改数据。"""
    owner = sp.make_user()
    owner_id = sp.user_id(owner)
    book_id = sp.seed_book(owner_id, sp.unique("越权续借书"))
    due = date.today() + timedelta(days=10)
    loan_id = sp.seed_loan(owner_id, book_id, due_date=due.isoformat())
    other = sp.make_user()
    sp.login(page, base_url, other)

    resp = page.request.post(f"{base_url}/loans/{loan_id}/renew", max_redirects=0)
    row_db = sp.one("SELECT due_date FROM loans WHERE id=?", (loan_id,))
    assert resp.status == 404, \
        f"非本人记录续借应返回 404，实际返回 {resp.status}，应还日期变为 {row_db['due_date']}"
    assert row_db["due_date"] == due.isoformat(), "越权续借修改了他人借阅记录的应还日期"


def test_s5_15_renew_overdue_rejected(page, base_url):
    """TC-S5-15 已超期记录不可续借：返回 400 业务提示且应还日期不变。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book_id = sp.seed_book(uid, sp.unique("超期续借书"))
    due = date.today() - timedelta(days=1)
    loan_id = sp.seed_loan(uid, book_id, due_date=due.isoformat())
    sp.login(page, base_url, username)

    resp = page.request.post(f"{base_url}/loans/{loan_id}/renew", max_redirects=0)
    row_db = sp.one("SELECT due_date FROM loans WHERE id=?", (loan_id,))
    assert resp.status == 400, \
        f"已超期记录续借应返回 400，实际返回 {resp.status}，应还日期变为 {row_db['due_date']}"
    assert "超期" in resp.text() and "续借" in resp.text(), "已超期续借未返回业务提示"
    assert row_db["due_date"] == due.isoformat(), "已超期记录续借修改了应还日期"


def test_s5_16_due_soon_boundary_includes_three_days(page, base_url):
    """TC-S5-16 到期提醒边界：剩余 0/1/2/3 天显示“即将到期”，剩余 4 天不显示。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    titles = {}
    for delta in (0, 1, 2, 3, 4):
        title = sp.unique(f"到期提醒{delta}天")
        titles[delta] = title
        book_id = sp.seed_book(uid, title)
        sp.seed_loan(uid, book_id, due_date=(date.today() + timedelta(days=delta)).isoformat())
    sp.login(page, base_url, username)
    page.goto(base_url + "/loans/")

    failures = []
    for delta in (0, 1, 2, 3):
        row = page.locator("tr", has_text=titles[delta])
        badge = row.locator(".badge.bg-warning")
        if badge.count() != 1 or "即将到期" not in badge.inner_text():
            failures.append(f"剩余 {delta} 天未显示“即将到期”")
    row4 = page.locator("tr", has_text=titles[4])
    if row4.locator(".badge").count() != 0:
        failures.append("剩余 4 天不应显示到期提醒")
    assert not failures, "到期提醒边界不符合（含当天及剩余 3 天应提醒）: " + "；".join(failures)


def test_s5_17_overdue_and_returned_reminders(page, base_url):
    """TC-S5-17 已超期记录继续显示“已超期”，已归还记录不显示到期提醒。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    overdue_title = sp.unique("超期展示书")
    returned_title = sp.unique("归还提醒书")
    future_title = sp.unique("远期借阅书")
    b1 = sp.seed_book(uid, overdue_title)
    b2 = sp.seed_book(uid, returned_title)
    b3 = sp.seed_book(uid, future_title)
    sp.seed_loan(uid, b1, due_date=(date.today() - timedelta(days=2)).isoformat())
    sp.seed_loan(uid, b2, due_date=(date.today() + timedelta(days=1)).isoformat(),
                 return_date=date.today().isoformat(), status="已归还")
    sp.seed_loan(uid, b3, due_date=(date.today() + timedelta(days=10)).isoformat())
    sp.login(page, base_url, username)
    page.goto(base_url + "/loans/")

    row_over = page.locator("tr", has_text=overdue_title)
    assert "已超期" in row_over.inner_text(), "已超期记录未显示“已超期”"
    assert row_over.locator(".badge.bg-danger").count() == 1, "已超期记录缺少红色徽章"
    assert row_over.locator(".badge.bg-warning").count() == 0, "已超期记录不应显示“即将到期”"

    row_ret = page.locator("tr", has_text=returned_title)
    assert row_ret.locator(".badge").count() == 0, "已归还记录不应显示到期提醒"
    row_future = page.locator("tr", has_text=future_title)
    assert row_future.locator(".badge").count() == 0, "剩余 10 天不应显示到期提醒"


def test_s5_18_plan_progress_floor_rounding(page, base_url):
    """TC-S5-18 S3-F04 计划进度按向下取整：3 个任务完成 2 个显示 66%。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("进度取整书"))
    plan = sp.seed_plan(uid, book, progress=0)
    t_done = sp.seed_task(uid, plan, sp.unique("取整任务1"), status="已完成")
    sp.seed_task(uid, plan, sp.unique("取整任务2"), status="已完成")
    sp.seed_task(uid, plan, sp.unique("取整任务3"), status="未开始")
    sp.login(page, base_url, username)

    resp = page.request.post(
        f"{base_url}/plans/{plan}/task/{t_done}/update",
        form={"status": "已完成"},
        max_redirects=0,
    )
    assert resp.status in (200, 303), f"更新任务状态失败: {resp.status}"
    row = sp.one("SELECT progress, status FROM reading_plans WHERE id=?", (plan,))
    assert row["progress"] == 66, f"2/3 完成任务时进度应为 66%（向下取整），实际 {row['progress']}%"
    assert row["status"] == "进行中", "未全部完成时计划状态应为进行中"
    page.goto(base_url + f"/plans/{plan}")
    assert "66%" in page.inner_text("body"), "计划详情页未显示 66% 进度"


# ---------------- 2. 前序遗留故障修复 ----------------

def test_s5_19_sort_whitelist_fallback(page, base_url):
    """TC-S5-19 S4-F01 非法排序字段/方向回退默认排序，不产生 500。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    for title, ts in [("Alpha", "2026-01-01 10:00:00"), ("Beta", "2026-03-01 10:00:00"),
                      ("Gamma", "2026-02-01 10:00:00")]:
        bid = sp.seed_book(uid, title)
        _set_created(bid, ts)
    sp.login(page, base_url, username)

    resp = page.request.get(base_url + "/books/?sort=not_a_column&order=sideways")
    assert resp.status == 200, f"非法排序字段/方向应回退默认排序，实际返回 {resp.status}"
    assert "Internal Server Error" not in resp.text(), "非法排序参数触发服务端错误"
    page.goto(base_url + "/books/?sort=not_a_column&order=sideways")
    assert _titles(page) == ["Beta", "Gamma", "Alpha"], f"未回退默认创建时间降序: {_titles(page)}"


def test_s5_20_pagination_links_preserve_conditions(page, base_url):
    """TC-S5-20 S4-F02 上一页/下一页链接保留搜索词、排序字段与排序方向。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    for idx, price in enumerate([50.0, 10.0, 40.0, 20.0, 30.0], start=1):
        sp.seed_book(uid, f"PagBook{idx}", author="Tester", price=price)
    sp.login(page, base_url, username)

    page.goto(base_url + "/books/?search=PagBook&sort=purchase_price&order=asc&per_page=2&page=2")
    prev_href = page.locator("nav.d-flex a").filter(has_text="上一页").get_attribute("href") or ""
    next_href = page.locator("nav.d-flex a").filter(has_text="下一页").get_attribute("href") or ""
    problems = []
    for label, href, expected_page in (("上一页", prev_href, ["1"]), ("下一页", next_href, ["3"])):
        if not href:
            problems.append(f"{label} 链接缺失")
            continue
        qs = parse_qs(urlparse(href).query)
        if qs.get("search") != ["PagBook"]:
            problems.append(f"{label} 丢失 search: {href}")
        if qs.get("sort") != ["purchase_price"]:
            problems.append(f"{label} 丢失 sort: {href}")
        if qs.get("order") != ["asc"]:
            problems.append(f"{label} 丢失 order: {href}")
        if qs.get("page") != expected_page:
            problems.append(f"{label} 页码错误: {href}")
    assert not problems, "翻页链接未保留查询条件: " + "; ".join(problems)

    with page.expect_navigation(wait_until="load"):
        page.locator("nav.d-flex a").filter(has_text="下一页").click()
    qs = parse_qs(urlparse(page.url).query)
    assert qs.get("page") == ["3"] and qs.get("sort") == ["purchase_price"], \
        f"点击下一页后查询条件丢失: {page.url}"
    assert _titles(page) == ["PagBook1"], f"翻页后数据错误: {_titles(page)}"


def test_s5_21_mobile_navbar_toggle(page, base_url):
    """TC-S5-21 S4-F03 移动端导航折叠按钮目标正确，窄屏下可展开/收起。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base_url + "/")
    toggler = page.locator(".navbar-toggler")
    collapse = page.locator(".navbar-collapse")
    assert toggler.is_visible(), "窄屏下未显示导航折叠按钮"
    assert not collapse.is_visible(), "窄屏下导航初始应折叠"
    toggler.click()
    page.wait_for_timeout(500)
    assert collapse.is_visible(), "点击折叠按钮后导航未展开"
    assert page.locator("a[data-lang-switch]").is_visible(), "展开后未显示语言切换入口"
    assert page.locator('a[href="/logout"]').is_visible(), "展开后未显示退出入口"
    toggler.click()
    page.wait_for_timeout(500)
    assert not collapse.is_visible(), "再次点击后导航未收起"


def test_s5_22_loans_table_responsive(page, base_url):
    """TC-S5-22 S4-F04 借阅历史表格包裹 .table-responsive，360px 下无页面横向溢出。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    book = sp.seed_book(uid, sp.unique("借阅表格书"))
    sp.seed_loan(uid, book, borrower="B" * 80)
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(base_url + "/loans/")
    wrapped = page.evaluate(
        "() => Array.from(document.querySelectorAll('table')).every(t => t.closest('.table-responsive'))"
    )
    assert wrapped, "借阅历史表格未包裹 .table-responsive 容器"
    metrics = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
    assert metrics["sw"] <= metrics["iw"] + 1, \
        f"借阅页在 360px 下仍横向溢出: scrollWidth={metrics['sw']} > {metrics['iw']}"


def test_s5_23_charts_resize_on_viewport_change(page, base_url):
    """TC-S5-23 S4-F05 统计页图表监听窗口尺寸变化并自动重绘。"""
    username = sp.make_user()
    uid = sp.user_id(username)
    sp.seed_book(uid, sp.unique("图表缩放书"), category="科幻", reading_status="已读")
    sp.login(page, base_url, username)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(base_url + "/statistics/")
    page.wait_for_selector("#statusChart canvas", timeout=12000)

    def widths():
        return page.evaluate(
            """() => {
                const out = {};
                ['statusChart', 'monthlyChart', 'heatmapChart'].forEach(id => {
                    const el = document.getElementById(id);
                    const inst = (window.echarts && el) ? echarts.getInstanceByDom(el) : null;
                    out[id] = inst ? {instance: Math.round(inst.getWidth()), container: el.clientWidth} : null;
                });
                return out;
            }"""
        )

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(900)
    after = widths()
    mismatches = [
        f"{cid}: 实例 {v['instance']}px != 容器 {v['container']}px"
        for cid, v in after.items() if not v or abs(v["instance"] - v["container"]) > 2
    ]
    assert not mismatches, "视口变化后图表未重绘: " + "; ".join(mismatches)


def test_s5_24_renew_nonexistent_404(page, base_url):
    """TC-S5-24 续借不存在的借阅记录返回 404。"""
    username = sp.make_user()
    sp.login(page, base_url, username)
    resp = page.request.post(f"{base_url}/loans/99999999/renew", max_redirects=0)
    assert resp.status == 404, f"续借不存在记录应返回 404，实际 {resp.status}"
    assert "借阅记录不存在" in resp.text() or "not found" in resp.text().lower(), \
        "续借不存在记录未返回明确提示"
