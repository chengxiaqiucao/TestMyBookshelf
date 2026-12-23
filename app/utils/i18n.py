"""中英文支持（需求 1.3）。语言持久化到 Cookie；翻译覆盖所有页面文案。"""
from ..config import DEFAULT_LANG, SUPPORTED_LANGS

MESSAGES = {
    "zh": {
        "app_name": "我的书架", "nav_home": "首页", "nav_books": "图书", "nav_plans": "阅读计划",
        "nav_stats": "统计", "nav_loans": "借阅", "nav_login": "登录", "nav_register": "注册",
        "nav_logout": "退出", "lang_switch": "English", "nav_toggle": "切换导航",
        "book_title": "书名", "book_author": "作者", "book_isbn": "ISBN", "book_publisher": "出版社",
        "book_publish_date": "出版日期", "book_purchase_date": "购买时间", "book_purchaser": "购买者",
        "book_price": "发行价格", "book_purchase_price": "购买价格", "book_status": "阅读状态",
        "book_storage": "在库状态", "book_rating": "评分", "book_category": "分类", "book_desc": "简介",
        "book_cover": "封面", "book_notes": "备注", "action_add": "添加", "action_edit": "编辑",
        "action_delete": "删除", "action_save": "保存", "action_cancel": "取消", "action_search": "搜索",
        "action_detail": "详情", "action_return": "归还", "action_loan": "借出", "action_back": "返回",
        "action_export_csv": "导出 CSV", "action_import": "导入 CSV", "action_timeline": "时间线视图", "action_list": "列表视图",
        "status_todo": "待读", "status_reading": "正在读", "status_read": "已读",
        "storage_in": "在库", "storage_borrowed": "借出", "storage_todo": "待购买",
        "storage_borrowed_in": "借入", "storage_archived": "归档",
        "loan_date": "借出日期", "loan_due": "应还日期", "loan_return": "归还日期",
        "loan_overdue": "已超期", "loan_borrower": "借用人", "loan_history": "借阅历史",
        "loan_none": "暂无借阅记录", "loan_due_soon": "即将到期", "action_renew": "续借",
        "stats_total_books": "图书总数", "stats_in_stock": "在库数", "stats_borrowed": "借出数",
        "stats_total_plans": "计划总数", "stats_completed_plans": "已完成计划", "stats_completion": "完成率",
        "stats_recent": "最近活动", "stats_no_activity": "暂无活动",
        "stats_status_dist": "阅读状态分布", "stats_monthly": "月度趋势", "stats_heatmap": "24小时阅读热力图",
        "stats_plan_count": "计划数", "stats_loan_count": "借阅数", "stats_all_categories": "全部分类",
        "plan_planner": "计划人", "plan_start": "开始日期", "plan_end": "结束日期",
        "plan_desc": "描述", "plan_priority": "优先级", "plan_status": "状态", "plan_progress": "进度",
        "plan_tasks": "任务", "plan_no_tasks": "暂无任务", "plan_no_plans": "暂无计划",
        "plan_task_title": "任务标题", "plan_executor": "执行人", "plan_complete": "完成",
        "priority_high": "高", "priority_mid": "中", "priority_low": "低",
        "task_status_todo": "未开始", "task_status_doing": "进行中", "task_status_done": "已完成",
        "task_no_desc": "暂无描述", "task_detail": "任务详情", "task_close": "关闭",
        "no_cover": "无封面", "confirm_delete": "确认删除？", "page_of": "第",
        "sort_created": "创建时间", "sort_title": "书名", "sort_author": "作者", "sort_price": "价格",
        "order_desc": "降序", "order_asc": "升序", "page_prev": "上一页", "page_next": "下一页",
        "error_required": "此项为必填", "error_number": "请输入有效数字",
        "error_price_max": "价格不能超过 1,000,000",
        "error_cover_format": "不支持的图片格式",
        "error_cover_size": "图片大小不能超过 5MB",
        "error_cover_content": "图片文件内容无效",
        "error_forbidden": "无权访问此资源", "error_login": "用户名或密码错误",
        "field_username": "用户名", "field_password": "密码", "field_email": "邮箱",
        "field_user_notes": "用户备注", "field_original_price": "发行价格",
        "error_field_required": "此项为必填", "error_title_len": "书名不超过100字符",
        "error_author_len": "作者不超过50字符",
        "empty_books": "暂无图书，点击添加",
        "placeholder_drop_cover": "拖入图片或点击选择", "tip_drop_cover": "支持 PNG/JPG/GIF/WEBP，≤5MB",
        "import_title": "导入图书", "import_file": "选择 CSV 文件",
        "import_hint": "仅支持 UTF-8 编码的 CSV 文件，大小不超过 1MB，最多 500 条记录；必需列：书名、作者",
        "import_result": "导入结果", "import_imported": "成功导入 {n} 条", "import_skipped": "跳过 {n} 条",
        "import_error_rows": "跳过明细", "import_row": "第 {row} 行", "import_back": "返回图书列表",
        "error_loan_not_found": "借阅记录不存在",
        "error_renew_returned": "已归还的借阅不可续借", "error_renew_overdue": "已超期的借阅不可续借",
        "error_import_empty": "请选择要导入的 CSV 文件", "error_import_format": "仅支持 CSV 文件",
        "error_import_size": "文件大小不能超过 1MB", "error_import_encoding": "文件编码必须为 UTF-8",
        "error_import_header": "CSV 缺少必要列：书名、作者", "error_import_too_many": "单次最多导入 500 条记录",
        "error_import_title": "书名不能为空且不超过 100 字符", "error_import_author": "作者不能为空且不超过 50 字符",
        "error_import_price": "购买价格无效", "error_import_rating": "评分需为 1–5 的整数",
        "error_import_reading_status": "阅读状态无效", "error_import_storage_status": "在库状态无效",
    },
    "en": {
        "app_name": "My Bookshelf", "nav_home": "Home", "nav_books": "Books", "nav_plans": "Plans",
        "nav_stats": "Statistics", "nav_loans": "Loans", "nav_login": "Login", "nav_register": "Register",
        "nav_logout": "Logout", "lang_switch": "中文", "nav_toggle": "Toggle navigation",
        "book_title": "Title", "book_author": "Author", "book_isbn": "ISBN", "book_publisher": "Publisher",
        "book_publish_date": "Publish Date", "book_purchase_date": "Purchase Date", "book_purchaser": "Purchaser",
        "book_price": "Price", "book_purchase_price": "Purchase Price", "book_status": "Reading Status",
        "book_storage": "Storage Status", "book_rating": "Rating", "book_category": "Category", "book_desc": "Description",
        "book_cover": "Cover", "book_notes": "Notes", "action_add": "Add", "action_edit": "Edit",
        "action_delete": "Delete", "action_save": "Save", "action_cancel": "Cancel", "action_search": "Search",
        "action_detail": "Detail", "action_return": "Return", "action_loan": "Borrow", "action_back": "Back",
        "action_export_csv": "Export CSV", "action_import": "Import CSV", "action_timeline": "Timeline", "action_list": "List View",
        "status_todo": "To Read", "status_reading": "Reading", "status_read": "Read",
        "storage_in": "In Stock", "storage_borrowed": "Borrowed", "storage_todo": "To Purchase",
        "storage_borrowed_in": "Borrowed In", "storage_archived": "Archived",
        "loan_date": "Loan Date", "loan_due": "Due Date", "loan_return": "Return Date",
        "loan_overdue": "Overdue", "loan_borrower": "Borrower", "loan_history": "Loan History",
        "loan_none": "No loan records", "loan_due_soon": "Due Soon", "action_renew": "Renew",
        "stats_total_books": "Total Books", "stats_in_stock": "In Stock", "stats_borrowed": "Borrowed",
        "stats_total_plans": "Total Plans", "stats_completed_plans": "Completed Plans", "stats_completion": "Completion",
        "stats_recent": "Recent Activity", "stats_no_activity": "No recent activity",
        "stats_status_dist": "Reading Status", "stats_monthly": "Monthly Trend", "stats_heatmap": "24h Reading Heatmap",
        "stats_plan_count": "Plans", "stats_loan_count": "Loans", "stats_all_categories": "All Categories",
        "plan_planner": "Planner", "plan_start": "Start Date", "plan_end": "End Date",
        "plan_desc": "Description", "plan_priority": "Priority", "plan_status": "Status", "plan_progress": "Progress",
        "plan_tasks": "Tasks", "plan_no_tasks": "No tasks yet", "plan_no_plans": "No plans yet",
        "plan_task_title": "Task title", "plan_executor": "Executor", "plan_complete": "Done",
        "priority_high": "High", "priority_mid": "Medium", "priority_low": "Low",
        "task_status_todo": "Not Started", "task_status_doing": "In Progress", "task_status_done": "Completed",
        "task_no_desc": "No description", "task_detail": "Task Detail", "task_close": "Close",
        "no_cover": "No Cover", "confirm_delete": "Delete this item?", "page_of": "Page",
        "sort_created": "Created", "sort_title": "Title", "sort_author": "Author", "sort_price": "Price",
        "order_desc": "Descending", "order_asc": "Ascending", "page_prev": "Previous", "page_next": "Next",
        "error_required": "This field is required", "error_number": "Please enter a valid number",
        "error_price_max": "Price must not exceed 1,000,000",
        "error_cover_format": "Unsupported image format",
        "error_cover_size": "Image size must not exceed 5MB",
        "error_cover_content": "Invalid image file content",
        "error_forbidden": "You have no permission to access this resource", "error_login": "Invalid username or password",
        "field_username": "Username", "field_password": "Password", "field_email": "Email",
        "field_user_notes": "Notes", "field_original_price": "Original Price",
        "error_field_required": "This field is required", "error_title_len": "Title max 100 chars",
        "error_author_len": "Author max 50 chars",
        "empty_books": "No books yet, add one now",
        "placeholder_drop_cover": "Drop image or click to select", "tip_drop_cover": "PNG/JPG/GIF/WEBP, ≤5MB",
        "import_title": "Import Books", "import_file": "Choose CSV file",
        "import_hint": "UTF-8 CSV only, up to 1MB and 500 rows; required columns: 书名, 作者",
        "import_result": "Import Result", "import_imported": "{n} imported", "import_skipped": "{n} skipped",
        "import_error_rows": "Skipped rows", "import_row": "Row {row}", "import_back": "Back to books",
        "error_loan_not_found": "Loan record not found",
        "error_renew_returned": "Returned loans cannot be renewed", "error_renew_overdue": "Overdue loans cannot be renewed",
        "error_import_empty": "Please choose a CSV file", "error_import_format": "Only CSV files are supported",
        "error_import_size": "File size must not exceed 1MB", "error_import_encoding": "File encoding must be UTF-8",
        "error_import_header": "CSV is missing required columns: 书名, 作者", "error_import_too_many": "A single import supports at most 500 rows",
        "error_import_title": "Title is required and must be at most 100 chars", "error_import_author": "Author is required and must be at most 50 chars",
        "error_import_price": "Invalid purchase price", "error_import_rating": "Rating must be an integer from 1 to 5",
        "error_import_reading_status": "Invalid reading status", "error_import_storage_status": "Invalid storage status",
    },
}

# 展示值 -> i18n key 的映射（状态枚举以中文入库，展示时走字典）
STATUS_KEYS = {
    "待读": "status_todo", "正在读": "status_reading", "已读": "status_read",
    "在库": "storage_in", "借出": "storage_borrowed", "待购买": "storage_todo",
    "借入": "storage_borrowed_in", "归档": "storage_archived",
    "高": "priority_high", "中": "priority_mid", "低": "priority_low",
    "未开始": "task_status_todo", "进行中": "task_status_doing", "已完成": "task_status_done",
}


def resolve_lang(cookie_lang=None, user_lang=None, query_lang=None) -> str:
    for candidate in (query_lang, cookie_lang, user_lang, DEFAULT_LANG):
        if candidate in SUPPORTED_LANGS:
            return candidate
    return DEFAULT_LANG


def t(lang: str, key: str, **kwargs) -> str:
    text = MESSAGES.get(lang, MESSAGES[DEFAULT_LANG]).get(key, MESSAGES[DEFAULT_LANG].get(key, key))
    return text.format(**kwargs) if kwargs else text


def display(lang: str, value):
    """将入库的中文状态值转换为当前语言的展示值。"""
    if not value:
        return ""
    key = STATUS_KEYS.get(str(value))
    return t(lang, key) if key else str(value)


def format_date(value, lang: str) -> str:
    """日期格式随语言切换（需求 1.3）。"""
    if not value:
        return ""
    v = str(value)[:10]
    parts = v.split("-")
    if len(parts) != 3:
        return v
    y, m, d = parts
    return f"{m}/{d}/{y}" if lang == "en" else f"{y}-{m}-{d}"


def currency(value, lang: str) -> str:
    try:
        num = float(value or 0)
    except (TypeError, ValueError):
        num = 0.0
    return f"${num:.2f}" if lang == "en" else f"¥{num:.2f}"
