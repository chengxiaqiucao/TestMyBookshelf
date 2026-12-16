"""统计与分析（修复 S1-F05/R05；S2-F08/F10 已于 sprint3 修复）。

- S2-F08：CSV 导出写入 UTF-8 BOM，Excel 可直接打开。
- S2-F10：category 筛选参数参与查询过滤。
"""
import csv
import io

from fastapi import APIRouter, Request, Query
from fastapi.responses import StreamingResponse

from ..auth import require_user
from ..templates_helpers import render
from ..utils.i18n import resolve_lang
from ..services import statistics as stats_service

router = APIRouter()


@router.get("/")
async def statistics_page(request: Request, category: str = Query(None)):
    user = require_user(request)
    lang = resolve_lang(request.cookies.get("lang"), user.lang)
    # S2-F10 修复：category 传入所有聚合函数，口径一致
    overview = stats_service.get_overview(user.id, category)
    return render(request, "statistics.html", {
        "stats": overview,
        "distribution": stats_service.get_reading_distribution(user.id, category),
        "monthly": stats_service.get_monthly(user.id, category),
        "heatmap": stats_service.get_hourly_heatmap(user.id, category),
        "lang": lang, "current_user": user, "category": category or "",
        "categories": _all_categories(user.id)})


def _all_categories(user_id):
    """当前用户的全部分类，供筛选下拉框使用。"""
    from ..models.database import get_db_connection
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT DISTINCT category FROM books WHERE owner_id=? AND category IS NOT NULL AND category<>'' "
            "ORDER BY category", (user_id,)).fetchall()
        return [r["category"] for r in rows]
    finally:
        conn.close()


@router.get("/export.csv")
async def export_csv(request: Request, category: str = Query(None)):
    user = require_user(request)
    buf = io.StringIO()  # S2-F08 修复：写入 UTF-8 BOM
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(["书名", "作者", "状态", "购买价格"])
    from ..models.database import get_db_connection
    conn = get_db_connection()
    try:
        sql = "SELECT title, author, reading_status, purchase_price FROM books WHERE owner_id=?"
        params = [user.id]
        if category:  # S2-F10：CSV 导出同样按分类过滤
            sql += " AND category = ?"
            params.append(category)
        rows = conn.execute(sql, params).fetchall()
        for r in rows:
            writer.writerow([r["title"], r["author"], r["reading_status"], r["purchase_price"]])
    finally:
        conn.close()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=books.csv"})
