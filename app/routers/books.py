"""图书管理（修复 S0 全量、S1-F06/F07/F08/F10、S1-R08；S3-F01/F02/F03/F05 已于 sprint4 修复；
S4-F01/F02 已于 sprint5 修复）。

修复要点：LIKE 模糊搜索、中文校验、列名访问、UUID 文件名、空状态、数据隔离、
上传大小/文件头校验、价格上限、排序白名单、分页条件保持、CSV 导入导出。
"""
import csv
import io
import math
import uuid
from typing import Optional

from fastapi import APIRouter, Request, Form, UploadFile, File, Query, HTTPException
from fastapi.responses import RedirectResponse, StreamingResponse

from ..config import UPLOAD_DIR
from ..models.database import get_db_connection
from ..auth import require_user
from ..templates_helpers import render
from ..utils.i18n import resolve_lang, t

router = APIRouter()
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_COVER_BYTES = 5 * 1024 * 1024
MAX_PRICE = 1_000_000

# 排序白名单：key 为查询参数值，value 为 SQL 列
ALLOWED_SORTS = {
    "created_at": "b.created_at",
    "title": "b.title",
    "author": "b.author",
    "purchase_price": "b.purchase_price",
}
ALLOWED_ORDERS = {"asc": "ASC", "desc": "DESC"}
DEFAULT_SORT = "created_at"
DEFAULT_ORDER = "desc"

EXPORT_HEADERS = ["书名", "作者", "ISBN", "出版社", "出版日期", "购买日期", "购买者",
                  "购买价格", "阅读状态", "在库状态", "分类", "评分", "简介"]
IMPORT_REQUIRED_COLUMNS = ("书名", "作者")
IMPORT_READING_STATUSES = {"待读", "正在读", "已读"}
IMPORT_STORAGE_STATUSES = {"在库", "待购买", "借入", "借出", "归档"}
MAX_IMPORT_BYTES = 1024 * 1024
MAX_IMPORT_ROWS = 500


def _image_magic_ok(data: bytes) -> bool:
    """按文件头判断图片类型（PNG/JPEG/GIF/WEBP）。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if data.startswith(b"\xff\xd8\xff"):
        return True
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def _save_cover(upload: Optional[UploadFile], lang: str = "zh") -> Optional[str]:
    if not upload or not upload.filename:
        return None
    ext = "." + upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=t(lang, "error_cover_format"))
    data = upload.file.read()
    # S3-F05 修复：校验文件大小与文件头（magic bytes），前端限制可被绕过
    if len(data) > MAX_COVER_BYTES:
        raise HTTPException(status_code=400, detail=t(lang, "error_cover_size"))
    if not _image_magic_ok(data):
        raise HTTPException(status_code=400, detail=t(lang, "error_cover_content"))
    name = f"{uuid.uuid4().hex}{ext}"  # S1-F10：UUID 文件名
    (UPLOAD_DIR / name).write_bytes(data)
    return f"/static/uploads/{name}"


def _validate(title, author, price_str, lang):
    """返回字段级错误字典（S0-R02：字段级提示）。"""
    errors = {}
    if not title or len(title) > 100:
        errors["title"] = t(lang, "error_title_len")
    if not author or len(author) > 50:
        errors["author"] = t(lang, "error_author_len")
    if price_str not in (None, ""):
        try:
            price = float(price_str)
        except (TypeError, ValueError):
            errors["price"] = t(lang, "error_number")
        else:
            if not math.isfinite(price) or price < 0:
                errors["price"] = t(lang, "error_number")
            elif price > MAX_PRICE:
                # S3-F03 修复：购买价格上限 1,000,000
                errors["price"] = t(lang, "error_price_max")
    return errors


def _resolve_sort(sort: str, order: str):
    """S4-F01 修复：排序字段与方向均走白名单，非法值回退默认排序。"""
    sort_key = sort if sort in ALLOWED_SORTS else DEFAULT_SORT
    order_key = order if order in ALLOWED_ORDERS else DEFAULT_ORDER
    return ALLOWED_SORTS[sort_key], ALLOWED_ORDERS[order_key], sort_key, order_key


def _book_filters(user_id: int, search: Optional[str] = None):
    where, params = "WHERE b.owner_id = ?", [user_id]
    if search:
        # S3-F02 修复：转义 LIKE 通配符，搜索词按字面匹配
        term = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where += (" AND (LOWER(b.title) LIKE LOWER(?) ESCAPE '\\'"
                  " OR LOWER(b.author) LIKE LOWER(?) ESCAPE '\\')")
        params += [f"%{term}%", f"%{term}%"]
    return where, params


def _clean(value) -> Optional[str]:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _validate_import_row(row: dict, lang: str):
    """校验并转换单行导入数据，返回 (记录字典, 错误信息)。"""
    title = (row.get("书名") or "").strip()
    author = (row.get("作者") or "").strip()
    if not title or len(title) > 100:
        return None, t(lang, "error_import_title")
    if not author or len(author) > 50:
        return None, t(lang, "error_import_author")

    price_raw = (row.get("购买价格") or "").strip()
    price = 0.0
    if price_raw:
        try:
            price = float(price_raw)
        except (TypeError, ValueError):
            return None, t(lang, "error_import_price")
        if not math.isfinite(price) or price < 0 or price > MAX_PRICE:
            return None, t(lang, "error_import_price")

    rating_raw = (row.get("评分") or "").strip()
    rating = 3
    if rating_raw:
        try:
            rating = int(rating_raw)
        except (TypeError, ValueError):
            return None, t(lang, "error_import_rating")
        if rating < 1 or rating > 5:
            return None, t(lang, "error_import_rating")

    reading_status = (row.get("阅读状态") or "").strip() or "待读"
    if reading_status not in IMPORT_READING_STATUSES:
        return None, t(lang, "error_import_reading_status")
    storage_status = (row.get("在库状态") or "").strip() or "在库"
    if storage_status not in IMPORT_STORAGE_STATUSES:
        return None, t(lang, "error_import_storage_status")

    return {
        "title": title, "author": author,
        "isbn": _clean(row.get("ISBN")), "publisher": _clean(row.get("出版社")),
        "publish_date": _clean(row.get("出版日期")), "purchase_date": _clean(row.get("购买日期")),
        "purchaser": _clean(row.get("购买者")), "purchase_price": price,
        "reading_status": reading_status, "storage_status": storage_status,
        "category": _clean(row.get("分类")), "rating": rating,
        "description": _clean(row.get("简介")),
    }, None


@router.get("/")
async def book_list(request: Request, page: int = Query(1, ge=1),
                    per_page: int = Query(10, ge=1, le=100), search: str = Query(None),
                    sort: str = Query("created_at"), order: str = Query("desc")):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    sort_col, order_dir, sort, order = _resolve_sort(sort, order)
    conn = get_db_connection()
    try:
        where, params = _book_filters(user.id, search)
        total = conn.execute(f"SELECT COUNT(*) FROM books b {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT b.* FROM books b {where} ORDER BY {sort_col} {order_dir} LIMIT ? OFFSET ?",
            params + [per_page, (page - 1) * per_page]).fetchall()
        return render(request, "book_list.html", {
            "books": [dict(r) for r in rows], "lang": lang, "current_user": user, "search": search or "",
            "page": page, "per_page": per_page,
            "total_pages": max(1, (total + per_page - 1) // per_page),
            "sort": sort, "order": order})
    finally:
        conn.close()


@router.get("/add")
async def add_form(request: Request):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    return render(request, "book_add.html", {"lang": lang, "current_user": user, "error": None})


@router.post("/add")
async def add_book(request: Request, title: str = Form(...), author: str = Form(...),
                   isbn: str = Form(None), publisher: str = Form(None), publish_date: str = Form(None),
                   description: str = Form(None), purchase_date: str = Form(None), purchaser: str = Form(None),
                   purchase_price: str = Form(None), reading_status: str = Form("待读"),
                   storage_status: str = Form("在库"), category: str = Form(None), rating: int = Form(3),
                   cover_image: UploadFile = File(None)):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    field_errors = _validate(title, author, purchase_price, lang)
    if field_errors:
        values = dict(title=title or "", author=author or "", publish_date=publish_date or "",
                      purchase_date=purchase_date or "", purchaser=purchaser or "",
                      purchase_price=purchase_price or "", category=category or "",
                      description=description or "", reading_status=reading_status, storage_status=storage_status)
        return render(request, "book_add.html", {
            "lang": lang, "current_user": user, "error": None,
            "field_errors": field_errors, "values": values}, status_code=400)
    try:
        cover = _save_cover(cover_image, lang)
        conn = get_db_connection()
        try:
            conn.execute("""INSERT INTO books(title, author, isbn, publisher, publish_date, description,
                purchase_date, purchaser, purchase_price, reading_status, storage_status, category, rating,
                cover_image, owner_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (title, author, isbn, publisher, publish_date, description, purchase_date, purchaser,
                 purchase_price or 0, reading_status, storage_status, category, rating, cover, user.id))
            conn.commit()
        finally:
            conn.close()
        return RedirectResponse(url="/books", status_code=303)
    except HTTPException as e:
        return render(request, "book_add.html", {"lang": lang, "current_user": user, "error": e.detail}, status_code=400)


@router.get("/export.csv")
async def export_books(request: Request, sort: str = Query("created_at"), order: str = Query("desc")):
    """导出当前用户的图书为 CSV（UTF-8 BOM）。"""
    user = require_user(request)
    sort_col, order_dir, _, _ = _resolve_sort(sort, order)
    conn = get_db_connection()
    try:
        rows = conn.execute(
            f"SELECT b.* FROM books b WHERE b.owner_id = ? ORDER BY {sort_col} {order_dir}",
            (user.id,)).fetchall()
    finally:
        conn.close()
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(EXPORT_HEADERS)
    for r in rows:
        writer.writerow([
            r["title"] or "", r["author"] or "", r["isbn"] or "", r["publisher"] or "",
            (r["publish_date"] or "")[:10], (r["purchase_date"] or "")[:10], r["purchaser"] or "",
            r["purchase_price"] if r["purchase_price"] is not None else 0,
            r["reading_status"] or "", r["storage_status"] or "", r["category"] or "",
            r["rating"] if r["rating"] is not None else 3, r["description"] or "",
        ])
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=books_export.csv"})


@router.get("/import")
async def import_form(request: Request):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    return render(request, "book_import.html", {
        "lang": lang, "current_user": user, "error": None, "result": None})


@router.post("/import")
async def import_books(request: Request, file: UploadFile = File(None)):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)

    def fail(message):
        return render(request, "book_import.html", {
            "lang": lang, "current_user": user, "error": message, "result": None}, status_code=400)

    if not file or not file.filename:
        return fail(t(lang, "error_import_empty"))
    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext != ".csv":
        return fail(t(lang, "error_import_format"))
    data = file.file.read()
    if len(data) > MAX_IMPORT_BYTES:
        return fail(t(lang, "error_import_size"))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return fail(t(lang, "error_import_encoding"))

    reader = csv.DictReader(io.StringIO(text))
    headers = [(h or "").strip() for h in (reader.fieldnames or [])]
    if not all(col in headers for col in IMPORT_REQUIRED_COLUMNS):
        return fail(t(lang, "error_import_header"))

    rows = []
    for line_no, row in enumerate(reader, start=2):
        if not any(isinstance(v, str) and v.strip() for v in row.values()):
            continue
        rows.append((line_no, row))
    if len(rows) > MAX_IMPORT_ROWS:
        return fail(t(lang, "error_import_too_many"))

    valid, errors = [], []
    for line_no, row in rows:
        record, reason = _validate_import_row(row, lang)
        if record is None:
            errors.append({"row": line_no, "reason": reason})
        else:
            valid.append(record)

    if valid:
        conn = get_db_connection()
        try:
            for rec in valid:
                conn.execute("""INSERT INTO books(title, author, isbn, publisher, publish_date, description,
                    purchase_date, purchaser, purchase_price, reading_status, storage_status, category, rating,
                    owner_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (rec["title"], rec["author"], rec["isbn"], rec["publisher"], rec["publish_date"],
                     rec["description"], rec["purchase_date"], rec["purchaser"], rec["purchase_price"],
                     rec["reading_status"], rec["storage_status"], rec["category"], rec["rating"], user.id))
            conn.commit()
        finally:
            conn.close()

    return render(request, "book_import.html", {
        "lang": lang, "current_user": user, "error": None,
        "result": {"total": len(rows), "imported": len(valid), "skipped": len(errors),
                   "errors": errors[:50]}})


@router.get("/{book_id}")
async def book_detail(book_id: int, request: Request):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM books WHERE id=? AND owner_id=?", (book_id, user.id)).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(404, "图书不存在")
    return render(request, "book_detail.html", {"book": dict(row), "lang": lang, "current_user": user})


@router.get("/{book_id}/edit")
async def edit_form(book_id: int, request: Request):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM books WHERE id=? AND owner_id=?", (book_id, user.id)).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(404, "图书不存在")
    return render(request, "book_edit.html", {"book": dict(row), "lang": lang, "current_user": user, "error": None})


@router.post("/{book_id}/edit")
async def edit_book(book_id: int, request: Request, title: str = Form(...), author: str = Form(...),
                    description: str = Form(None), publish_date: str = Form(None), purchase_date: str = Form(None),
                    purchaser: str = Form(None), purchase_price: str = Form(None), reading_status: str = Form("待读"),
                    storage_status: str = Form("在库"), category: str = Form(None), rating: int = Form(3),
                    cover_image: UploadFile = File(None)):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    field_errors = _validate(title, author, purchase_price, lang)
    if field_errors:
        conn = get_db_connection()
        try:
            row = conn.execute("SELECT * FROM books WHERE id=? AND owner_id=?", (book_id, user.id)).fetchone()
        finally:
            conn.close()
        return render(request, "book_edit.html", {
            "book": dict(row), "error": None, "field_errors": field_errors,
            "lang": lang, "current_user": user}, status_code=400)
    try:
        conn = get_db_connection()
        try:
            # S1-F07：列名访问，不再使用 book[13]/book[15]
            conn.execute("""UPDATE books SET title=?, author=?, description=?, publish_date=?, purchase_date=?,
                purchaser=?, purchase_price=?, reading_status=?, storage_status=?, category=?, rating=?,
                cover_image=COALESCE(?, cover_image) WHERE id=? AND owner_id=?""",
                (title, author, description, publish_date, purchase_date, purchaser, purchase_price or 0,
                 reading_status, storage_status, category, rating, _save_cover(cover_image, lang), book_id, user.id))
            conn.commit()
        finally:
            conn.close()
        return RedirectResponse(url=f"/books/{book_id}", status_code=303)
    except HTTPException as e:
        conn = get_db_connection()
        try:
            row = conn.execute("SELECT * FROM books WHERE id=? AND owner_id=?", (book_id, user.id)).fetchone()
        finally:
            conn.close()
        return render(request, "book_edit.html", {
            "book": dict(row), "error": e.detail, "lang": lang, "current_user": user}, status_code=400)


@router.post("/{book_id}/delete")
async def delete_book(book_id: int, request: Request):
    user = require_user(request)
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM books WHERE id=? AND owner_id=?", (book_id, user.id))
        conn.commit()
    finally:
        conn.close()
    return RedirectResponse(url="/books", status_code=303)
