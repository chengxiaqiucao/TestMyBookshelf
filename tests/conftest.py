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
DB_FILE = ROOT / "data" / "bookshelf.db"
UPLOAD_DIR = ROOT / "app" / "static" / "uploads"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _clean_env(port):
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    env["PYTHONUNBUFFERED"] = "1"
    env["SECRET_KEY"] = "test-only-secret-key"
    env["CORS_ORIGINS"] = f"http://127.0.0.1:{port}"
    return env


def _prepare_legacy_db():
    """准备独立的测试数据库：迁移到当前结构并预置示例账号，避免依赖本机数据。"""
    if DB_FILE.exists():
        DB_FILE.unlink()
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.executescript("PRAGMA foreign_keys=OFF;\n" + (ROOT / "migrations" / "sprint1.sql").read_text(encoding="utf-8"))
        conn.execute("DELETE FROM book_tags")
        conn.commit()
    finally:
        conn.close()
    env = _clean_env(1)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", "from app.models.database import init_db; init_db()"],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError("测试数据库初始化失败：\n" + result.stdout + result.stderr)
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    conn = sqlite3.connect(DB_FILE)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(books)").fetchall()}
        if "rating" not in cols:
            conn.execute("ALTER TABLE books ADD COLUMN rating INTEGER DEFAULT 3")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO users(username, password, email, role, lang) VALUES (?,?,?,?,?)",
                ("admin", pwd.hash("admin123"), "admin@example.com", "admin", "zh"),
            )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture(scope="session")
def base_url():
    backup = DB_FILE.read_bytes() if DB_FILE.exists() else None
    existing_uploads = {p.name for p in UPLOAD_DIR.glob("*")} if UPLOAD_DIR.exists() else set()
    _prepare_legacy_db()
    port = _free_port()
    log_path = Path(tempfile.gettempdir()) / f"tmb_sprint4_server_{port}.log"
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT), env=_clean_env(port), stdout=log_file, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for _ in range(150):
            if proc.poll() is not None:
                log_file.flush()
                raise RuntimeError("服务启动失败：\n" + log_path.read_text(encoding="utf-8", errors="ignore"))
            try:
                opener.open(base + "/login", timeout=1).read()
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
        if UPLOAD_DIR.exists():
            for p in UPLOAD_DIR.glob("*"):
                if p.is_file() and p.name not in existing_uploads:
                    try:
                        p.unlink()
                    except OSError:
                        pass
        if backup is not None:
            DB_FILE.write_bytes(backup)
        elif DB_FILE.exists():
            DB_FILE.unlink()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as pw:
        last_error = None
        browser = None
        for options in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                browser = pw.chromium.launch(headless=True, **options)
                break
            except Exception as exc:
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
