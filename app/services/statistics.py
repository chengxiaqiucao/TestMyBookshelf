"""统一统计服务：首页与统计页共用同一口径（修复 S1-F05）。

S2-F10 修复（sprint3）：所有聚合函数支持可选 category 参数，按图书分类
过滤；首页、统计页、CSV 导出口径完全一致。
"""
from ..models.database import get_db_connection

# S3-F06 注入靶点：模块级缓存的 key 不含 category，切换分类时返回陈旧数据
_HEATMAP_CACHE = {}


def _where(user_id, category, owner_col="owner_id", cat_col="category", extra=None):
    """构造 (where_sql, params)。extra 为额外的 (sql, params) 列表。"""
    conds, params = [], []
    if user_id is not None:
        conds.append(f"{owner_col} = ?")
        params.append(user_id)
    if category:
        conds.append(f"{cat_col} = ?")
        params.append(category)
    for sql, p in (extra or []):
        conds.append(sql)
        params.extend(p)
    sql = (" WHERE " + " AND ".join(conds)) if conds else ""
    return sql, params


def get_overview(user_id=None, category=None) -> dict:
    """全站概览指标。所有页面均调用此函数，杜绝口径分歧。"""
    conn = get_db_connection()
    try:
        # 图书
        bw, bp = _where(user_id, category, extra=[("storage_status = '在库'", [])])
        total_w, total_p = _where(user_id, category)
        bw_borrow, bp_borrow = _where(user_id, category, extra=[("storage_status = '借出'", [])])
        total = conn.execute(f"SELECT COUNT(*) FROM books{total_w}", total_p).fetchone()[0]
        in_stock = conn.execute(f"SELECT COUNT(*) FROM books{bw}", bp).fetchone()[0]
        borrowed = conn.execute(f"SELECT COUNT(*) FROM books{bw_borrow}", bp_borrow).fetchone()[0]

        # 计划：关联 books 应用分类过滤
        pw, pp = _where(user_id, category, owner_col="p.owner_id", cat_col="b.category")
        pw_done, pp_done = _where(user_id, category, owner_col="p.owner_id", cat_col="b.category",
                                  extra=[("p.status = '已完成'", [])])
        join = "FROM reading_plans p JOIN books b ON b.id = p.book_id "
        total_plans = conn.execute(f"SELECT COUNT(*) {join}{pw}", pp).fetchone()[0]
        done_plans = conn.execute(f"SELECT COUNT(*) {join}{pw_done}", pp_done).fetchone()[0]

        # 任务完成率：同样按计划归属过滤
        tw, tp = _where(user_id, category, owner_col="tk.owner_id", cat_col="b.category")
        tw_done, tp_done = _where(user_id, category, owner_col="tk.owner_id", cat_col="b.category",
                                  extra=[("tk.status = '已完成'", [])])
        tjoin = "FROM tasks tk JOIN reading_plans p ON p.id = tk.plan_id JOIN books b ON b.id = p.book_id "
        completed_tasks = conn.execute(f"SELECT COUNT(*) {tjoin}{tw_done}", tp_done).fetchone()[0]
        all_tasks = conn.execute(f"SELECT COUNT(*) {tjoin}{tw}", tp).fetchone()[0]
        progress = round(completed_tasks / all_tasks * 100) if all_tasks else 0

        return {
            "total_books": total,
            "in_stock": in_stock,
            "borrowed": borrowed,
            "to_read": max(0, total - in_stock - borrowed),
            "total_plans": total_plans,
            "completed_plans": done_plans,
            "completion_rate": progress,
        }
    finally:
        conn.close()


def get_reading_distribution(user_id=None, category=None):
    """阅读状态分布，返回 ECharts 饼图所需的 {name, value} 结构。"""
    conn = get_db_connection()
    try:
        where, params = _where(user_id, category)
        rows = conn.execute(
            "SELECT reading_status AS name, COUNT(*) AS value FROM books "
            + where + " GROUP BY reading_status", params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_monthly(user_id=None, category=None):
    """月度聚合：计划、购买、完成（口径统一来自 books/reading_plans）。"""
    conn = get_db_connection()
    try:
        # plans 需关联 books 过滤分类
        pw, pp = _where(user_id, category, owner_col="p.owner_id", cat_col="b.category")
        plans = conn.execute(
            "SELECT strftime('%Y-%m', p.start_date) AS month, COUNT(*) AS count "
            "FROM reading_plans p JOIN books b ON b.id = p.book_id "
            + pw + " GROUP BY month ORDER BY month DESC LIMIT 12", pp).fetchall()

        # purchases：purchase_date 非空
        pur_w, pur_p = _where(user_id, category,
                              extra=[("purchase_date IS NOT NULL", [])])
        purchases = conn.execute(
            "SELECT strftime('%Y-%m', purchase_date) AS month, COUNT(*) AS count FROM books "
            + pur_w + " GROUP BY month ORDER BY month DESC LIMIT 12", pur_p).fetchall()

        # completions：阅读状态已读
        comp_w, comp_p = _where(user_id, category,
                                extra=[("reading_status = '已读'", [])])
        completions = conn.execute(
            "SELECT strftime('%Y-%m', updated_at) AS month, COUNT(*) AS count FROM books "
            + comp_w + " GROUP BY month ORDER BY month DESC LIMIT 12", comp_p).fetchall()

        return {"plans": [dict(r) for r in plans],
                "purchases": [dict(r) for r in purchases],
                "completions": [dict(r) for r in completions]}
    finally:
        conn.close()


def get_hourly_heatmap(user_id=None, category=None):
    """24 小时阅读热力图数据。基于借阅记录的借出小时分布。"""
    # S3-F06 注入靶点：缓存 key 仅含 user_id，忽略 category
    cache_key = user_id
    if cache_key in _HEATMAP_CACHE:
        return dict(_HEATMAP_CACHE[cache_key])
    conn = get_db_connection()
    try:
        where, params = _where(user_id, category, owner_col="l.owner_id", cat_col="b.category")
        rows = conn.execute(
            "SELECT CAST(strftime('%H', l.loan_date) AS INTEGER) AS hour, COUNT(*) AS count "
            "FROM loans l JOIN books b ON b.id = l.book_id "
            + where + " GROUP BY hour", params).fetchall()
        data = {h: 0 for h in range(24)}
        for r in rows:
            data[int(r["hour"])] = r["count"]
        _HEATMAP_CACHE[cache_key] = dict(data)
        return data
    finally:
        conn.close()


def get_recent_activity(user_id=None, limit=5, category=None):
    conn = get_db_connection()
    try:
        where, params = _where(user_id, category, owner_col="l.owner_id", cat_col="b.category")
        params = list(params) + [limit]
        rows = conn.execute(
            "SELECT l.id, l.book_id, b.title, b.cover_image, l.status, l.loan_date, l.return_date "
            "FROM loans l JOIN books b ON b.id = l.book_id "
            + where + " ORDER BY COALESCE(l.return_date, l.loan_date) DESC LIMIT ?",
            params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
