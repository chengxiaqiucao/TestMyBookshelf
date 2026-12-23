"""测试辅助：数据库直连造数、登录/注册、数据查询。"""
import sqlite3
import uuid
from pathlib import Path

from passlib.context import CryptContext

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "data" / "bookshelf.db"
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_column_cache = {}


def unique(prefix="u"):
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def db():
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def columns(table):
    if table not in _column_cache:
        conn = db()
        try:
            _column_cache[table] = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        finally:
            conn.close()
    return _column_cache[table]


def query(sql, params=()):
    conn = db()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    conn = db()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def make_user(username=None, password="Test1234", lang="zh", role="user"):
    username = username or unique("user")
    conn = db()
    try:
        conn.execute(
            "INSERT INTO users(username, password, email, role, lang) VALUES (?,?,?,?,?)",
            (username, pwd_context.hash(password), f"{username}@example.com", role, lang),
        )
        conn.commit()
    finally:
        conn.close()
    return username


def user_id(username):
    row = one("SELECT id FROM users WHERE username=?", (username,))
    assert row, f"用户不存在: {username}"
    return row["id"]


def seed_book(owner_id, title, author="Tester", price=20.0, reading_status="待读",
              storage_status="在库", category="测试", purchase_date=None, purchaser=None,
              cover_image=None, description=None):
    cols = columns("books")
    data = {
        "owner_id": owner_id, "title": title, "author": author, "purchase_price": price,
        "reading_status": reading_status, "storage_status": storage_status,
        "category": category, "purchase_date": purchase_date, "purchaser": purchaser,
        "cover_image": cover_image, "description": description,
    }
    data = {k: v for k, v in data.items() if k in cols and (v is not None or k in ("purchase_date", "purchaser", "cover_image", "description"))}
    conn = db()
    try:
        cur = conn.execute(
            f"INSERT INTO books({','.join(data)}) VALUES ({','.join('?' * len(data))})",
            list(data.values()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def seed_plan(owner_id, book_id, planner="Tester", status="进行中", progress=0,
              start_date="2026-01-01", description="Plan"):
    cols = columns("reading_plans")
    data = {"owner_id": owner_id, "book_id": book_id, "planner": planner, "status": status,
            "progress": progress, "start_date": start_date, "description": description}
    data = {k: v for k, v in data.items() if k in cols}
    conn = db()
    try:
        cur = conn.execute(
            f"INSERT INTO reading_plans({','.join(data)}) VALUES ({','.join('?' * len(data))})",
            list(data.values()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def seed_task(owner_id, plan_id, title, status="未开始", executor="Tester"):
    cols = columns("tasks")
    data = {"owner_id": owner_id, "plan_id": plan_id, "title": title, "description": title,
            "status": status, "executor": executor}
    data = {k: v for k, v in data.items() if k in cols}
    conn = db()
    try:
        cur = conn.execute(
            f"INSERT INTO tasks({','.join(data)}) VALUES ({','.join('?' * len(data))})",
            list(data.values()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def seed_loan(owner_id, book_id, borrower="Bob", loan_date=None, due_date=None,
              return_date=None, status="借出"):
    from datetime import date, timedelta
    today = date.today()
    loan_date = loan_date or today.isoformat()
    due_date = due_date or (today + timedelta(days=30)).isoformat()
    conn = db()
    try:
        cur = conn.execute(
            """INSERT INTO loans(book_id, owner_id, borrower, loan_date, due_date, return_date, status)
               VALUES (?,?,?,?,?,?,?)""",
            (book_id, owner_id, borrower, loan_date, due_date, return_date, status),
        )
        if return_date is None:
            conn.execute("UPDATE books SET storage_status='借出' WHERE id=?", (book_id,))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_loan_due(loan_id, due_date):
    execute("UPDATE loans SET due_date=? WHERE id=?", (due_date, loan_id))


def login(page, base, username, password="Test1234"):
    page.goto(base + "/login")
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', password)
    page.click('form button')
    page.wait_for_load_state("load")
    assert "/login" not in page.url, f"登录失败: {page.inner_text('body')[:200]}"


def register(page, base, username, password="Test1234", email=None):
    page.goto(base + "/register")
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', password)
    if email:
        page.fill('input[name="email"]', email)
    page.click('form button')
    page.wait_for_load_state("load")
