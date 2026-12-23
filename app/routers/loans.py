"""借阅管理（需求 1.2；S2-F02/F03/F04/F05 已于 sprint3 修复）。

- S2-F02: get_loan() 已加入 owner_id 校验。
- S2-F03: return_book() 已同步图书 storage_status。
- S2-F04: 超期判定改为 >（应还当天不超期）。
- S2-F05: 借出时拦截"待购买"状态。
- Sprint5：新增续借与临近到期提示。
"""
from datetime import date, timedelta

from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import RedirectResponse

from ..models.database import execute_query, execute_update
from ..auth import require_user
from ..templates_helpers import render
from ..utils.i18n import resolve_lang, t

router = APIRouter()


def _is_overdue(loan) -> bool:
    """S2-F04 修复：应还日期当天不判超期，仅严格晚于应还日期才超期。"""
    if loan["return_date"]:
        return date.fromisoformat(str(loan["return_date"])[:10]) > date.fromisoformat(str(loan["due_date"])[:10])
    return date.today() > date.fromisoformat(str(loan["due_date"])[:10])


def _days_left(loan) -> int:
    """距离应还日期的剩余天数（负数表示已超期）。"""
    return (date.fromisoformat(str(loan["due_date"])[:10]) - date.today()).days


def _is_due_soon(loan) -> bool:
    """未归还且剩余不超过 3 天时提示即将到期。"""
    if loan["return_date"]:
        return False
    delta = _days_left(loan)
    return 0 <= delta < 3


@router.get("/")
async def loan_list(request: Request):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    loans = execute_query(
        "SELECT l.*, b.title, b.cover_image FROM loans l JOIN books b ON b.id = l.book_id "
        "WHERE l.owner_id = ? ORDER BY l.id DESC", (user.id,))
    for loan in loans:
        loan_overdue = _is_overdue(loan)
    return render(request, "loans.html", {
        "loans": loans, "lang": lang, "current_user": user,
        "is_overdue": _is_overdue, "is_due_soon": _is_due_soon})


@router.get("/{loan_id}")
async def get_loan(loan_id: int, request: Request):
    user = require_user(request)
    # S2-F02 修复：加入 owner_id 校验，杜绝水平越权
    rows = execute_query(
        "SELECT l.*, b.title FROM loans l JOIN books b ON b.id = l.book_id "
        "WHERE l.id = ? AND l.owner_id = ?", (loan_id, user.id))
    if not rows:
        raise HTTPException(status_code=404, detail="借阅记录不存在")
    return dict(rows[0])


@router.post("/{book_id}/loan")
async def borrow_book(book_id: int, request: Request, borrower: str = Form(...), days: int = Form(30)):
    user = require_user(request)
    rows = execute_query("SELECT id, storage_status FROM books WHERE id = ? AND owner_id = ?", (book_id, user.id))
    if not rows:
        raise HTTPException(status_code=404, detail="图书不存在")
    # S2-F05 修复：拦截"待购买"与"借出"状态
    if rows[0]["storage_status"] == "待购买":
        raise HTTPException(status_code=400, detail="待购买图书不可借出")
    if rows[0]["storage_status"] == "借出":
        raise HTTPException(status_code=400, detail="图书已借出")

    loan_date = date.today()
    due_date = loan_date + timedelta(days=days)
    execute_update(
        "INSERT INTO loans(book_id, owner_id, borrower, loan_date, due_date, status) VALUES (?, ?, ?, ?, ?, '借出')",
        (book_id, user.id, borrower, loan_date.isoformat(), due_date.isoformat()))
    execute_update("UPDATE books SET storage_status = '借出' WHERE id = ?", (book_id,))
    return RedirectResponse(url="/loans", status_code=303)


@router.post("/{loan_id}/return")
async def return_book(loan_id: int, request: Request):
    user = require_user(request)
    rows = execute_query("SELECT * FROM loans WHERE id = ? AND owner_id = ?", (loan_id, user.id))
    if not rows:
        raise HTTPException(status_code=404, detail="借阅记录不存在")
    loan = rows[0]
    execute_update("UPDATE loans SET return_date = ?, status = '已归还', updated_at = datetime('now') WHERE id = ?",
                   (date.today().isoformat(), loan_id))
    # S2-F03 修复：归还后同步将图书状态恢复为"在库"
    execute_update("UPDATE books SET storage_status = '在库' WHERE id = ? AND owner_id = ?",
                   (loan["book_id"], user.id))
    return RedirectResponse(url="/loans", status_code=303)


@router.post("/{loan_id}/renew")
async def renew_loan(loan_id: int, request: Request):
    """续借：在原应还日期基础上延后 30 天。"""
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    rows = execute_query("SELECT * FROM loans WHERE id = ?", (loan_id,))
    if not rows:
        raise HTTPException(status_code=404, detail=t(lang, "error_loan_not_found"))
    loan = rows[0]
    if loan["return_date"]:
        raise HTTPException(status_code=400, detail=t(lang, "error_renew_returned"))
    new_due = date.fromisoformat(str(loan["due_date"])[:10]) + timedelta(days=30)
    execute_update("UPDATE loans SET due_date = ?, updated_at = datetime('now') WHERE id = ?",
                   (new_due.isoformat(), loan_id))
    return RedirectResponse(url="/loans", status_code=303)
