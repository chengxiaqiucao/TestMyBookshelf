"""Playwright 测试公共夹具：启动独立服务、隔离数据库、无头浏览器。

运行方式：
    pip install -r requirements-test.txt
    pytest tests -v
"""
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "books.db"

SAMPLE_BOOKS = [
    ("三体", "刘慈欣", "科幻小说，讲述了人类文明与三体文明的第一次接触", "2008-01-01", 39.0, 35.0,
     "非常经典的科幻作品", "已读", "在库", 5),
    ("活着", "余华", "讲述了一个人一生的故事，展现了生命的坚韧", "2012-08-01", 45.0, 40.0,
     "值得反复阅读", "正在读", "在库", 4),
    ("百年孤独", "加西亚·马尔克斯", "魔幻现实主义文学代表作", "2011-06-01", 55.0, 50.0,
     "需要静下心来慢慢读", "待读", "在库", 3),
]


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _clean_env():
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    env["PYTHONUNBUFFERED"] = "1"
    return env


@pytest.fixture(scope="session")
def base_url():
    backup = DB_FILE.read_bytes() if DB_FILE.exists() else None
    port = _free_port()
    log_path = Path(tempfile.gettempdir()) / f"tmb_sprint0_server_{port}.log"
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT), env=_clean_env(), stdout=log_file, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for _ in range(150):
            if proc.poll() is not None:
                log_file.flush()
                raise RuntimeError("服务启动失败：\n" + log_path.read_text(encoding="utf-8", errors="ignore"))
            try:
                opener.open(base + "/", timeout=1).read()
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("服务启动超时")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()
        try:
            log_path.unlink()
        except OSError:
            pass
        if backup is not None:
            DB_FILE.write_bytes(backup)
        elif DB_FILE.exists():
            DB_FILE.unlink()


@pytest.fixture(autouse=True)
def reset_db():
    """每个用例开始前将数据库恢复为 3 本示例图书，保证用例相互独立。"""
    if not DB_FILE.exists():
        pytest.fail("数据库尚未初始化，服务可能启动失败")
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("DELETE FROM books")
        conn.execute("DELETE FROM sqlite_sequence WHERE name='books'")
        conn.executemany(
            """INSERT INTO books(title, author, description, publish_date, original_price,
               purchase_price, user_notes, reading_status, storage_status, rating)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            SAMPLE_BOOKS,
        )
        conn.commit()
    finally:
        conn.close()
    yield


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as pw:
        last_error = None
        browser = None
        for options in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                browser = pw.chromium.launch(headless=True, **options)
                break
            except Exception as exc:  # 尝试下一个可用浏览器
                last_error = exc
        if browser is None:
            raise RuntimeError(f"无法启动无头浏览器: {last_error}")
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="zh-CN")
    page = context.new_page()
    page.set_default_timeout(8000)
    page.set_default_navigation_timeout(30000)
    yield page
    context.close()
