"""Sprint5 自测脚本。

验证范围：
1. 本迭代修复的 6 条遗留故障（S3-F04、S4-F01/F02/F03/F04/F05）
2. 本迭代功能改进（CSV 导出、CSV 导入与校验、借阅续借、即将到期提醒）
用法：服务需运行在 127.0.0.1:8001；测试使用临时图书 S5导入* 与对应借阅记录，结束自动清理。
"""
import sys
import os
import re
import uuid
import sqlite3
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
from datetime import date, timedelta
from pathlib import Path

BASE = "http://127.0.0.1:8001"
ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "bookshelf.db"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SECRET_KEY", "selftest")

results = []


def record(bid, name, status, evidence):
    results.append((bid, name, status, evidence))
    print(f"[{status:6}] {bid:8} {name} :: {evidence}", flush=True)


def make_client():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(cj))
    op.cj = cj
    return op


def _open(op, req):
    try:
        r = op.open(req, timeout=15)
        return r.status, r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), e.geturl()


def get(op, path, headers=None):
    return _open(op, urllib.request.Request(BASE + path, headers=headers or {}))


def post(op, path, data, headers=None):
    body = urllib.parse.urlencode(data).encode()
    return _open(op, urllib.request.Request(BASE + path, data=body, headers=headers or {}))


def get_raw(op, path):
    try:
        r = op.open(urllib.request.Request(BASE + path), timeout=15)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def post_multipart(op, path, fields, files):
    boundary = "----selftest" + uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (fn, content, ctype) in files.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
            f'Content-Type: {ctype}\r\n\r\n'.encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        BASE + path, data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return _open(op, req)


def import_csv(op, filename, content, ctype="text/csv"):
    return post_multipart(op, "/books/import", {}, {"file": (filename, content, ctype)})


def login(op, user="admin", pwd="admin123"):
    return post(op, "/login", {"username": user, "password": pwd})


def db_query(sql, params=()):
    conn = sqlite3.connect(str(DB))
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def cleanup_temp():
    conn = sqlite3.connect(str(DB))
    try:
        ids = [r[0] for r in conn.execute("SELECT id FROM books WHERE title LIKE 'S5导入%'").fetchall()]
        for bid in ids:
            conn.execute("DELETE FROM loans WHERE book_id = ?", (bid,))
            conn.execute("DELETE FROM books WHERE id = ?", (bid,))
        conn.commit()
    finally:
        conn.close()


def main():
    print("=" * 60)
    print("Sprint5 自测（修复验证 + 功能改进验证）")
    print("=" * 60)

    cleanup_temp()
    admin = make_client()
    login(admin)
    get(admin, "/lang/zh")  # 固定中文界面便于断言

    # ============ 遗留故障修复验证 ============
    # S3-F04 计划进度向下取整：3 个任务完成 2 个 -> 66%
    from app.routers.plans import _sync_progress
    mem = sqlite3.connect(":memory:")
    mem.row_factory = sqlite3.Row
    mem.executescript(
        "CREATE TABLE reading_plans (id INTEGER PRIMARY KEY, progress INTEGER, status TEXT, updated_at TEXT);"
        "CREATE TABLE tasks (id INTEGER PRIMARY KEY, plan_id INTEGER, status TEXT);")
    mem.execute("INSERT INTO reading_plans(id, progress, status) VALUES (1, 0, '进行中')")
    for st in ("已完成", "已完成", "未开始"):
        mem.execute("INSERT INTO tasks(plan_id, status) VALUES (1, ?)", (st,))
    _sync_progress(mem, 1)
    row = mem.execute("SELECT progress, status FROM reading_plans WHERE id=1").fetchone()
    ok = row["progress"] == 66 and row["status"] == "进行中"
    record("S3-F04", "计划进度向下取整", "通过" if ok else "不通过",
           f"2/3 任务 -> progress={row['progress']}%, status={row['status']}")

    # S4-F01 排序白名单：非法排序参数回退默认排序且不报错
    code_bad, body_bad, _ = get(admin, "/books/?sort=foo&order=zzz")
    code_title, body_title, _ = get(admin, "/books/?sort=title&order=asc&per_page=100")
    titles = re.findall(r'<a href="/books/\d+">([^<]+)</a>', body_title)
    ok = code_bad == 200 and code_title == 200 and len(titles) >= 5 and titles == sorted(titles)
    record("S4-F01", "排序字段白名单回退", "通过" if ok else "不通过",
           f"sort=foo -> {code_bad}；合法排序仍生效={titles == sorted(titles)}")

    # S4-F03 导航折叠按钮目标与容器 id 一致
    code, body, _ = get(admin, "/books/")
    ok = (code == 200 and 'data-bs-target="#mainNav"' in body
          and 'id="mainNav"' in body and "#navMenu" not in body)
    record("S4-F03", "移动端导航折叠目标", "通过" if ok else "不通过",
           "data-bs-target=\"#mainNav\" 与折叠容器 id 一致")

    # S4-F04 借阅列表响应式容器
    code, body, _ = get(admin, "/loans/")
    ok = code == 200 and 'class="table-responsive"' in body and "<table" in body
    record("S4-F04", "借阅表格响应式容器", "通过" if ok else "不通过",
           "loans.html 表格包裹 table-responsive")

    # S4-F05 统计页图表 resize 监听
    code, body, _ = get(admin, "/statistics/")
    ok = (code == 200 and "addEventListener('resize'" in body
          and "chart.resize()" in body and "charts.push(chart)" in body)
    record("S4-F05", "统计图表窗口重绘", "通过" if ok else "不通过",
           "统计页注册 resize 监听并重绘全部图表")

    # ============ 功能改进验证 ============
    # F-EXPORT CSV 导出：BOM、表头、内容、非法排序回退
    code_raw, raw = get_raw(admin, "/books/export.csv")
    text = raw.decode("utf-8-sig", "replace")
    header = text.splitlines()[0] if text else ""
    required_cols = ["书名", "作者", "ISBN", "出版社", "出版日期", "购买日期", "购买者",
                     "购买价格", "阅读状态", "在库状态", "分类", "评分", "简介"]
    code_bad, _ = get_raw(admin, "/books/export.csv?sort=foo&order=zzz")
    bom_ok = raw[:3] == b"\xef\xbb\xbf"
    ok = (code_raw == 200 and bom_ok and code_bad == 200
          and all(c in header for c in required_cols))
    record("F-EXPORT", "CSV 导出", "通过" if ok else "不通过",
           f"BOM={bom_ok}，表头字段数={len(header.split(','))}，非法排序->{code_bad}")

    # F-IMPORT CSV 导入：合法导入 + 逐行跳过 + 默认值
    csv_text = (
        "书名,作者,ISBN,出版社,出版日期,购买日期,购买者,购买价格,阅读状态,在库状态,分类,评分,简介\r\n"
        "S5导入甲,测试员,,,,,,12.5,已读,在库,测试,4,导入测试\r\n"
        ",测试员,,,,,,1,待读,在库,,3,\r\n"
        "S5导入乙,测试员,,,,,,,,,,\r\n"
        "S5导入丙,测试员,,,,,,abc,待读,在库,,3,\r\n"
        "S5导入丁,测试员,,,,,,20,待读,在库,,6,\r\n"
    ).encode("utf-8")
    code, body, _ = import_csv(admin, "books.csv", csv_text)
    row_b = db_query("SELECT purchase_price, rating, reading_status, storage_status, owner_id "
                     "FROM books WHERE title = ?", ("S5导入乙",))
    default_ok = bool(row_b) and float(row_b[0][0]) == 0.0 and row_b[0][1] == 3 \
        and row_b[0][2] == "待读" and row_b[0][3] == "在库"
    code_list, list_body, _ = get(admin, "/books/?search=" + urllib.parse.quote("S5导入"))
    ok = (code == 200 and "成功导入 2 条" in body and "跳过 3 条" in body
          and "第 3 行" in body and "第 5 行" in body and "第 6 行" in body
          and default_ok and code_list == 200
          and "S5导入甲" in list_body and "S5导入乙" in list_body
          and "S5导入丙" not in list_body and "S5导入丁" not in list_body)
    record("F-IMPORT", "CSV 导入与逐行校验", "通过" if ok else "不通过",
           f"状态={code}，成功=2/跳过=3={'成功导入 2 条' in body and '跳过 3 条' in body}，"
           f"默认值正确={default_ok}，列表可见={('S5导入甲' in list_body and 'S5导入乙' in list_body)}")

    # F-IMPORT-ERR 导入文件级校验
    c1, b1, _ = import_csv(admin, "bad.txt", b"title,author\r\nA,B\r\n")
    c2, b2, _ = import_csv(admin, "big.csv", b"x" * (1024 * 1024 + 10))
    c3, b3, _ = import_csv(admin, "enc.csv", b"\xff\xfe\x00\x00")
    c4, b4, _ = import_csv(admin, "noh.csv", "作者,价格\r\n张三,1\r\n".encode("utf-8"))
    many = ("书名,作者\r\n" + "书,作者\r\n" * 501).encode("utf-8")
    c5, b5, _ = import_csv(admin, "many.csv", many)
    ok = (c1 == 400 and "仅支持 CSV" in b1
          and c2 == 400 and "1MB" in b2
          and c3 == 400 and "UTF-8" in b3
          and c4 == 400 and "缺少必要列" in b4
          and c5 == 400 and "500" in b5)
    record("F-IMPORT-ERR", "导入文件级校验", "通过" if ok else "不通过",
           f"扩展名->{c1}，大小->{c2}，编码->{c3}，表头->{c4}，行数->{c5}")

    # S4-F02 翻页链接保留搜索与排序条件（依赖导入的 2 条临时图书）
    url = ("/books/?search=" + urllib.parse.quote("S5导入")
           + "&sort=title&order=asc&per_page=1&page=1")
    code, body, _ = get(admin, url)
    hrefs = re.findall(r'href="([^"]*page=2[^"]*)"', body)
    joined = " ".join(hrefs)
    ok = (code == 200 and bool(hrefs)
          and "search=S5%E5%AF%BC%E5%85%A5" in joined
          and "sort=title" in joined and "order=asc" in joined and "per_page=1" in joined)
    record("S4-F02", "翻页保留搜索与排序", "通过" if ok else "不通过",
           f"下一页链接={hrefs[0] if hrefs else '无'}")

    # F-RENEW 续借：在原应还日期上延后 30 天；已归还不可续借
    book_a = db_query("SELECT id FROM books WHERE title = ? ORDER BY id DESC LIMIT 1", ("S5导入甲",))
    book_a = book_a[0][0]
    post(admin, f"/loans/{book_a}/loan", {"borrower": "测试员", "days": "30"})
    loan_a = db_query("SELECT id, due_date FROM loans WHERE book_id = ? AND return_date IS NULL "
                      "ORDER BY id DESC LIMIT 1", (book_a,))
    old_due = loan_a[0][1]
    loan_id = loan_a[0][0]
    code_renew, _, _ = post(admin, f"/loans/{loan_id}/renew", {})
    new_due = db_query("SELECT due_date FROM loans WHERE id = ?", (loan_id,))[0][0]
    expect_due = (date.fromisoformat(str(old_due)[:10]) + timedelta(days=30)).isoformat()
    post(admin, f"/loans/{loan_id}/return", {})
    code_again, body_again, _ = post(admin, f"/loans/{loan_id}/renew", {})
    ok = (code_renew == 200 and new_due == expect_due
          and code_again == 400 and "已归还" in body_again)
    record("F-RENEW", "续借与已归还拦截", "通过" if ok else "不通过",
           f"{old_due} -> {new_due}（期望 {expect_due}），已归还续借->{code_again}")

    # F-DUE-SOON 即将到期提示：剩余 2 天显示，剩余 10 天不显示，归还后不显示
    book_b = db_query("SELECT id FROM books WHERE title = ? ORDER BY id DESC LIMIT 1", ("S5导入乙",))
    book_b = book_b[0][0]
    post(admin, f"/loans/{book_b}/loan", {"borrower": "测试员", "days": "2"})
    loan_b = db_query("SELECT id FROM loans WHERE book_id = ? AND return_date IS NULL "
                      "ORDER BY id DESC LIMIT 1", (book_b,))[0][0]
    code_soon, body_soon, _ = get(admin, "/loans/")
    post(admin, f"/loans/{loan_b}/return", {})
    code_after, body_after, _ = get(admin, "/loans/")
    post(admin, f"/loans/{book_b}/loan", {"borrower": "测试员", "days": "10"})
    loan_b2 = db_query("SELECT id FROM loans WHERE book_id = ? AND return_date IS NULL "
                       "ORDER BY id DESC LIMIT 1", (book_b,))[0][0]
    code_far, body_far, _ = get(admin, "/loans/")
    post(admin, f"/loans/{loan_b2}/return", {})
    ok = (code_soon == 200 and "即将到期" in body_soon
          and "即将到期" not in body_after and "即将到期" not in body_far)
    record("F-DUE-SOON", "即将到期提醒", "通过" if ok else "不通过",
           f"剩余2天显示={'即将到期' in body_soon}，归还后隐藏={'即将到期' not in body_after}，"
           f"剩余10天不显示={'即将到期' not in body_far}")

    cleanup_temp()
    get(admin, "/lang/zh")

    passed = sum(1 for r in results if r[2] == "通过")
    partial = sum(1 for r in results if r[2] == "部分通过")
    failed = sum(1 for r in results if r[2] == "不通过")
    print("=" * 60)
    print(f"总计 {len(results)} 项：通过 {passed} / 部分通过 {partial} / 不通过 {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
