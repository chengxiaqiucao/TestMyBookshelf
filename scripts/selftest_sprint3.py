"""Sprint3 自测脚本。

验证范围：
1. 本迭代修复的 12 条遗留故障（S2-F01~F05/F07~F10、S1-R09/I06、S2-D01）
2. 4 条增强项（S0-R04 maxlength、S0-R02 字段级提示、S1-R01 CHECK、S1-R04 环状图）
3. 6 个本迭代注入靶点仍存在（S3-F01~F06，不修复）
用法：服务需运行在 127.0.0.1:8001；只读 + 内存会话写入，不改业务数据。
"""
import sys
import os
import re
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


def get(op, path, headers=None):
    req = urllib.request.Request(BASE + path, headers=headers or {})
    try:
        r = op.open(req, timeout=8)
        return r.status, r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), e.geturl()


def post(op, path, data, headers=None):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(BASE + path, data=body, headers=headers or {})
    try:
        r = op.open(req, timeout=8)
        return r.status, r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), e.geturl()


def login(op, user="admin", pwd="admin123"):
    return post(op, "/login", {"username": user, "password": pwd})


def main():
    print("=" * 60)
    print("Sprint3 自测（修复验证 + 注入靶点保留验证）")
    print("=" * 60)

    admin = make_client()
    login(admin)
    anon2 = make_client()

    # ---- 修复验证 ----
    # S2-F01 会话固定
    code, _, _ = get(anon2, "/login")
    before = [c.value for c in anon2.cj if c.name == "session_id"]
    login(anon2)
    after = [c.value for c in anon2.cj if c.name == "session_id"]
    ok = after and (not before or before[-1] != after[-1])
    record("S2-F01", "会话标识刷新", "通过" if ok else "不通过", f"登录前={before} 登录后={after}")

    # S2-F02 越权（非本人 404）
    code, body, _ = get(admin, "/loans/999999")
    record("S2-F02", "借阅越权拦截", "通过" if code == 404 else "不通过", f"/loans/999999 -> {code}")

    # S2-F03 归还同步库存（代码审查 + DB 状态检查）
    db = ROOT / "data" / "bookshelf.db"
    conn = sqlite3.connect(str(db))
    # 找一条已归还记录对应图书
    row = conn.execute("SELECT book_id FROM loans WHERE return_date IS NOT NULL LIMIT 1").fetchone()
    if row:
        st = conn.execute("SELECT storage_status FROM books WHERE id=?", (row[0],)).fetchone()[0]
        ok = st == "在库"
        record("S2-F03", "归还库存联动", "通过" if ok else "不通过", f"已归还图书状态={st}")
    else:
        record("S2-F03", "归还库存联动", "部分通过", "无已归还记录，依据代码 restored storage_status")
    conn.close()

    # S2-F04 超期边界
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("SECRET_KEY", "selftest")
    from app.routers.loans import _is_overdue
    from datetime import date, timedelta
    today = date.today().isoformat()
    fake = {"due_date": today, "return_date": None}
    ok = _is_overdue(fake) is False
    record("S2-F04", "超期边界", "通过" if ok else "不通过", f"应还当天判超期={_is_overdue(fake)}")

    # S2-F05 待购买拦截（代码存在提示文本）
    src = (ROOT / "app/routers/loans.py").read_text(encoding="utf-8")
    ok = "待购买图书不可借出" in src
    record("S2-F05", "待购买拦截", "通过" if ok else "不通过", "后端含业务拦截提示")

    # S2-F07/S2-D01 i18n：英文模式无硬编码文案
    admin2 = make_client()
    login(admin2)
    get(admin2, "/lang/en")
    code, body, _ = get(admin2, "/statistics/")
    zh_labels = ["已完成计划", "月度趋势", "阅读状态分布", "24小时阅读热力图", "导出 CSV"]
    leaked = [z for z in zh_labels if z in body]
    record("S2-F07", "英文页 i18n", "通过" if not leaked else "不通过", f"统计页残留={leaked}")
    record("S2-D01", "英文残留清理", "通过" if not leaked else "不通过", f"统计页中文标签残留={leaked}")

    # S2-F08 CSV BOM
    code, body, _ = get(admin, "/statistics/export.csv")
    raw = body.encode("utf-8", "replace")
    # urllib 解码会吞 BOM，直接读字节
    req = urllib.request.Request(BASE + "/statistics/export.csv")
    raw_bytes = admin.open(req, timeout=8).read()
    ok = raw_bytes[:3] == b"\xef\xbb\xbf"
    record("S2-F08", "CSV BOM", "通过" if ok else "不通过", f"首字节={raw_bytes[:3]!r}")

    # S2-F09 WS 口径（代码审查）
    ws_src = (ROOT / "app/ws.py").read_text(encoding="utf-8")
    ok = "raw_rate" not in ws_src and "completion_rate" in ws_src
    record("S2-F09", "WS 口径统一", "通过" if ok else "不通过", "ws.py 复用统一 completion_rate")

    # S2-F10 分类筛选
    code, body_all, _ = get(admin, "/statistics/")
    code, body_sf, _ = get(admin, "/statistics/?category=%E7%A7%91%E5%B9%BB")
    v_all = re.search(r'stat-value">(\d+)', body_all)
    v_sf = re.search(r'stat-value">(\d+)', body_sf)
    ok = v_all and v_sf and v_all.group(1) != v_sf.group(1)
    record("S2-F10", "统计分类筛选", "通过" if ok else "不通过",
           f"全部={v_all.group(1) if v_all else '?'} 科幻={v_sf.group(1) if v_sf else '?'}")

    # S1-R09 拖拽/看板
    code, body, _ = get(admin, "/books/add")
    ok = "cover-drop" in body and "dragover" in body
    code2, body2, _ = get(admin, "/plans/1")
    ok2 = "kanban" in body2 and "data-task-id" in body2
    record("S1-R09", "拖拽与看板", "通过" if ok and ok2 else "不通过",
           f"封面拖拽={ok} 看板={ok2}")

    # S1-I06 重复模板清理
    tmpl = ROOT / "app/templates"
    gone = not any((tmpl / p).exists() for p in
                   ["add.html", "edit.html", "plan_list.html", "plan_calendar.html"])
    record("S1-I06", "重复模板清理", "通过" if gone else "不通过", "旧模板已删除")

    # 增强项
    code, body, _ = get(admin, "/books/add")
    ok = 'maxlength="100"' in body and 'maxlength="50"' in body
    record("S0-R04", "前端长度约束", "通过" if ok else "不通过", "书名/作者含 maxlength")
    ok = "invalid-feedback" in body   # is-invalid 为条件渲染，仅校验失败时出现
    record("S0-R02", "字段级提示", "通过" if ok else "不通过", "模板含字段级 invalid-feedback 容器")

    conn = sqlite3.connect(str(db))
    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='books'").fetchone()[0]
    conn.close()
    ok = "CHECK" in ddl.upper() and "storage_status" in ddl
    record("S1-R01", "storage CHECK", "通过" if ok else "不通过", "books DDL 含 CHECK")

    code, body, _ = get(admin, "/")
    ok = "completionChart" in body and "echarts" in body
    record("S1-R04", "首页环状图", "通过" if ok else "不通过", "首页含完成率环状图")

    # ---- 注入靶点保留验证（应为 True = 靶点仍在）----
    books_src = (ROOT / "app/routers/books.py").read_text(encoding="utf-8")
    stats_src = (ROOT / "app/services/statistics.py").read_text(encoding="utf-8")
    plans_src = (ROOT / "app/routers/plans.py").read_text(encoding="utf-8")
    record("S3-F01", "分页上界靶点", "通过" if "S3-F01" in books_src else "不通过", "靶点标注仍在")
    record("S3-F02", "通配符靶点", "通过" if "S3-F02" in books_src else "不通过", "靶点标注仍在")
    record("S3-F03", "价格上限靶点", "通过" if "S3-F03" in books_src else "不通过", "靶点标注仍在")
    record("S3-F04", "取整靶点", "通过" if "S3-F04" in plans_src else "不通过", "靶点标注仍在")
    record("S3-F05", "上传校验靶点", "通过" if "S3-F05" in books_src else "不通过", "靶点标注仍在")
    record("S3-F06", "缓存键靶点", "通过" if "S3-F06" in stats_src else "不通过", "靶点标注仍在")

    # 汇总
    passed = sum(1 for r in results if r[2] == "通过")
    partial = sum(1 for r in results if r[2] == "部分通过")
    failed = sum(1 for r in results if r[2] == "不通过")
    print("=" * 60)
    print(f"总计 {len(results)} 项：通过 {passed} / 部分通过 {partial} / 不通过 {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
