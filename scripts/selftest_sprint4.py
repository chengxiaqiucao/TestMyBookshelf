"""Sprint4 自测脚本。

验证范围：
1. 本迭代修复的 6 条遗留故障（S2-F06、S3-F01/F02/F03/F05/F06）
2. 本迭代功能改进（移动端响应式静态结构、图书列表排序、分页导航）
用法：服务需运行在 127.0.0.1:8001；只读 + 内存会话写入，不改业务数据。
"""
import sys
import os
import re
import json
import uuid
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
import sqlite3
from pathlib import Path

BASE = "http://127.0.0.1:8001"
ROOT = Path(__file__).resolve().parent.parent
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


def login(op, user="admin", pwd="admin123"):
    return post(op, "/login", {"username": user, "password": pwd})


def main():
    print("=" * 60)
    print("Sprint4 自测（修复验证 + 功能改进验证）")
    print("=" * 60)

    admin = make_client()
    login(admin)

    # ---- 遗留故障修复验证 ----
    # S2-F06 语言切换保留表单内容（静态：base.html 含暂存/回填脚本与标记）
    code, body, _ = get(admin, "/books/add")
    ok = code == 200 and "lang_form_preserve" in body and "data-lang-switch" in body and "sessionStorage" in body
    record("S2-F06", "语言切换保留表单", "通过" if ok else "不通过",
           "base.html 含 data-lang-switch 与 sessionStorage 暂存/回填脚本")

    # S3-F01 per_page 上界：per_page=99999 返回 422，per_page=100 正常
    code_big, _, _ = get(admin, "/books/?per_page=99999")
    code_ok, _, _ = get(admin, "/books/?per_page=100")
    ok = code_big == 422 and code_ok == 200
    record("S3-F01", "分页大小上界", "通过" if ok else "不通过",
           f"per_page=99999 -> {code_big}；per_page=100 -> {code_ok}")

    # S3-F02 LIKE 通配符转义：search=% 不命中任何书
    code, body, _ = get(admin, "/books/?search=" + urllib.parse.quote("%", safe=""))
    ok = code == 200 and "三体" not in body and ("暂无图书" in body or "No books" in body)
    record("S3-F02", "LIKE 通配符转义", "通过" if ok else "不通过",
           f"search=% 返回空结果={ok}")

    # S3-F03 价格上限：1,000,001 被拒
    code, body, _ = post(admin, "/books/add", {
        "title": "S4价格上限测试", "author": "tester", "purchase_price": "1000001"})
    ok = code == 400 and "1,000,000" in body
    record("S3-F03", "价格上限校验", "通过" if ok else "不通过",
           f"purchase_price=1000001 -> {code}，含上限提示={'1,000,000' in body}")

    # S3-F05 上传校验：伪装图片内容 + 超大文件均被拒
    code_fake, body_fake, _ = post_multipart(
        admin, "/books/add",
        {"title": "S4上传测试", "author": "tester"},
        {"cover_image": ("fake.png", b"this is not a real image", "image/png")})
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024)
    code_big, body_big, _ = post_multipart(
        admin, "/books/add",
        {"title": "S4上传测试", "author": "tester"},
        {"cover_image": ("big.png", big, "image/png")})
    ok = (code_fake == 400 and "图片文件内容无效" in body_fake
          and code_big == 400 and "5MB" in body_big)
    record("S3-F05", "上传大小与文件头校验", "通过" if ok else "不通过",
           f"伪装内容 -> {code_fake}；超 5MB -> {code_big}")

    # S3-F06 热力图缓存键含分类：同一用户不同分类产生两个缓存键
    from app.services import statistics as st
    st._HEATMAP_CACHE.clear()
    st.get_hourly_heatmap(1, None)
    st.get_hourly_heatmap(1, "科幻")
    keys = list(st._HEATMAP_CACHE.keys())
    ok = (1, None) in keys and (1, "科幻") in keys and len(keys) == 2
    record("S3-F06", "热力图缓存键含分类", "通过" if ok else "不通过",
           f"缓存键={keys}")
    st._HEATMAP_CACHE.clear()

    # ---- 功能改进验证 ----
    # 移动端响应式静态结构：viewport、媒体查询、响应式表格容器
    code, index_body, _ = get(admin, "/")
    code_css, css, _ = get(admin, "/static/style.css")
    code_books, books_body, _ = get(admin, "/books/")
    code_plans, plans_body, _ = get(admin, "/plans/")
    ok = (code == 200 and 'name="viewport"' in index_body
          and code_css == 200 and "@media" in css and "767.98px" in css
          and 'class="table-responsive"' in books_body
          and 'class="table-responsive"' in plans_body)
    record("F-MOBILE", "移动端响应式结构", "通过" if ok else "不通过",
           "viewport + @media 媒体查询 + 图书/计划表格响应式容器")

    # 列表排序：书名升序
    code, body, _ = get(admin, "/books/?sort=title&order=asc&per_page=100")
    titles = re.findall(r'<a href="/books/\d+">([^<]+)</a>', body)
    ok = code == 200 and len(titles) >= 5 and titles == sorted(titles)
    record("F-SORT1", "列表排序-书名升序", "通过" if ok else "不通过",
           f"顺序={titles}")

    # 列表排序：价格降序
    code, body, _ = get(admin, "/books/?sort=purchase_price&order=desc&per_page=100")
    prices = [float(x.replace(",", "")) for x in re.findall(r"<td>[¥$]([0-9.,]+)</td>", body)]
    ok = code == 200 and len(prices) >= 5 and prices == sorted(prices, reverse=True)
    record("F-SORT2", "列表排序-价格降序", "通过" if ok else "不通过",
           f"价格序列={prices}")

    # 分页导航：上一页/下一页链接与边界禁用
    code1, body1, _ = get(admin, "/books/?per_page=2&page=1")
    code2, body2, _ = get(admin, "/books/?per_page=2&page=2")
    ok = (code1 == 200 and 'href="/books/?page=2&per_page=2"' in body1
          and "disabled" in body1
          and code2 == 200 and 'href="/books/?page=1&per_page=2"' in body2)
    record("F-PAGE", "分页上下页导航", "通过" if ok else "不通过",
           f"第1页含下一页链接={('page=2' in body1)}，第2页含上一页链接={('page=1' in body2)}")

    # 汇总
    passed = sum(1 for r in results if r[2] == "通过")
    partial = sum(1 for r in results if r[2] == "部分通过")
    failed = sum(1 for r in results if r[2] == "不通过")
    print("=" * 60)
    print(f"总计 {len(results)} 项：通过 {passed} / 部分通过 {partial} / 不通过 {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
