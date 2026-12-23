# Sprint4 自动化测试用例

- **对应需求**：`documents/req-sprint4.md`（移动端响应式适配、图书列表排序与分页导航、前序遗留故障修复）
- **测试类型**：Playwright 无头浏览器端到端验收测试
- **测试脚本**：`tests/test_sprint4.py`（辅助模块 `tests/support.py`、公共夹具 `tests/conftest.py`）
- **运行环境**：独立 uvicorn 服务 + 独立测试数据库（启动时自动迁移并导入示例账号），每个用例使用独立新用户隔离数据

| 编号 | 对应需求 | 前置条件 | 测试步骤 | 预期结果 | 自动化用例 |
|---|---|---|---|---|---|
| TC-S4-01 | 1.1 用户故事1 验收标准1 窄屏导航折叠 | 用户已登录，准备 1280 与 390 视口 | 桌面视口检查导航展开、折叠按钮隐藏；窄屏检查折叠按钮可见、点击展开/收起，确认语言切换与登录/退出入口可见 | 桌面导航展开；窄屏点击折叠按钮可展开导航并显示语言切换与登录/退出入口，再次点击收起 | `test_s4_01_mobile_navbar_collapse_toggle` |
| TC-S4-02 | 1.1 用户故事1 验收标准2 360px 无横向溢出 | 用户拥有图书、计划、任务及长借用人名的借阅记录 | 360px 视口逐页访问首页、图书、计划、计划详情、借阅、统计页，比较 scrollWidth 与 innerWidth | 各页面均无整体横向溢出 | `test_s4_02_mobile_360_no_horizontal_overflow` |
| TC-S4-03 | 1.1 用户故事1 验收标准2 表格响应式容器 | 用户拥有图书、计划、借阅记录 | 分别访问 `/books/`、`/plans/`、`/loans/`，检查每个 table 是否位于 `.table-responsive` 内 | 三个页面的数据表格均置于可横向滚动的响应式容器内 | `test_s4_03_tables_in_responsive_containers` |
| TC-S4-04 | 1.1 用户故事1 验收标准3 窄屏纵向堆叠 | 用户拥有图书、计划、任务；390px 视口 | 统计页检查 3 个统计卡片与 3 个图表卡片位置；计划详情页检查 3 个看板列位置 | 卡片与看板列纵向堆叠、x 对齐、无重叠、宽度不超视口 | `test_s4_04_mobile_cards_charts_kanban_stack` |
| TC-S4-05 | 1.1 用户故事1 验收标准4 图表随视口重绘 | 用户在 1280px 视口打开统计页并等待图表渲染 | 将视口缩小到 390px，比较三个 ECharts 实例宽度与容器宽度，并检查页面是否溢出 | 图表实例宽度与容器一致，标题/画布不裁切且无横向溢出 | `test_s4_05_charts_resize_with_viewport` |
| TC-S4-06 | 1.1 用户故事1 验收标准5 窄屏表单控件 | 用户已登录；390px 视口 | 检查图书列表搜索控件与添加表单控件是否在视口内；提交搜索与添加图书 | 控件宽度自适应不超视口，搜索与添加表单均可正常点击提交并落库 | `test_s4_06_mobile_form_controls_adapt_and_submit` |
| TC-S4-07 | 1.2 用户故事2 验收标准1 排序控件与默认排序 | 用户有 3 本不同创建时间的图书 | 打开 `/books/` 检查排序字段/方向选项与默认选中值，查看行顺序 | 提供创建时间/书名/作者/价格 4 个字段与升降序 2 个方向；默认创建时间降序 | `test_s4_07_sort_controls_and_default_order` |
| TC-S4-08 | 1.2 用户故事2 验收标准1 排序结果 | 用户有 3 本不同书名/作者/价格/创建时间的图书 | 分别以各字段升/降序访问 `/books/`，读取行顺序 | 8 种排序组合结果与预期完全一致 | `test_s4_08_sort_by_each_field_and_direction` |
| TC-S4-09 | 1.2 用户故事2 验收标准2 非法排序白名单 | 用户已登录且拥有图书 | 请求 `?order=sideways` 与 `?sort=not_a_column` | 均返回 200 并回退默认排序，不产生服务端错误 | `test_s4_09_invalid_sort_order_falls_back_without_error` |
| TC-S4-10 | 1.2 用户故事2 验收标准3 搜索与排序保持 | 用户有 3 本匹配图书与 1 本不匹配图书 | 访问 `?search=Find`，选择价格升序后点击搜索提交 | 排序与搜索同时生效，URL 保留 search/sort/order，结果按价格升序且不含不匹配图书 | `test_s4_10_sort_with_search_and_search_submit_preserves_sort` |
| TC-S4-11 | 1.2 用户故事3 验收标准1 上一页/下一页状态 | 用户有 5 本匹配图书 + 1 本不匹配图书 | 分别访问第 1/2/3 页（per_page=2），检查上一页/下一页链接与禁用状态 | 首页上一页禁用、末页下一页禁用，中间页双向可用，页码显示正确，末页数据正确 | `test_s4_11_pagination_prev_next_states` |
| TC-S4-12 | 1.2 用户故事3 验收标准2 翻页保留查询条件 | 用户有 5 本匹配图书 | 打开 `?search=PagBook&sort=purchase_price&order=asc&per_page=2&page=2`，检查上一页/下一页 href | 两个翻页链接均保留 search、sort、order、per_page 与目标页码 | `test_s4_12_pagination_links_preserve_search_sort_order` |
| TC-S4-13 | 1.2 用户故事2 验收标准3 排序+搜索+分页组合 | 用户有 5 本匹配图书与 1 本不匹配图书 | 直接访问带 search/sort/order/per_page 的第 1/2/3 页 | 各页仅包含匹配图书，并按价格升序正确分页 | `test_s4_13_sort_search_pagination_combined_data` |
| TC-S4-14 | 2. S2-F06 语言切换保留表单数据 | 用户已登录并打开添加图书页 | 填写书名/作者/简介并选择阅读状态与在库状态，点击语言切换链接；再切回中文 | 切换语言后返回当前页面，输入框/文本域/下拉框内容全部保留回填，双向切换均保持 | `test_s4_14_language_switch_preserves_form_data` |
| TC-S4-15 | 2. S3-F01 分页大小上限 | 用户已登录 | 请求 `per_page=100`、`per_page=101`、`per_page=0` | 100 返回 200；101 与 0 返回 422 校验错误 | `test_s4_15_per_page_upper_bound` |
| TC-S4-16 | 2. S3-F02 搜索 LIKE 通配符转义 | 用户有包含 `%`、`_`、`\` 及对应干扰项的图书 | 分别以含 `%`、`_`、`\` 的搜索词搜索 | 均按字面匹配，仅返回目标图书，不把通配符当作模糊匹配 | `test_s4_16_search_like_wildcards_escaped` |
| TC-S4-17 | 2. S3-F03 价格上限校验 | 用户已登录 | 添加图书填写价格 1000001 提交；再填写边界值 1000000 提交 | 超限返回 400 且价格字段显示含 1,000,000 的字段级错误且不落库；边界值保存成功 | `test_s4_17_price_upper_bound_validation` |
| TC-S4-18 | 2. S3-F05 封面上传校验 | 用户已登录，准备伪造内容 PNG 与 >5MB PNG | 添加页分别上传伪造图片与超大图片并提交 | 均返回 400，分别提示“图片文件内容无效”与 5MB 限制，图书不落库 | `test_s4_18_cover_upload_content_and_size_validation` |
| TC-S4-19 | 2. S3-F06 热力图缓存按分类区分 | 用户有科幻/文学图书及对应不同小时借阅记录 | 先访问未筛选统计页再筛选“科幻”，解析热力图数据 | 筛选后仅包含科幻分类借阅数据（14 时文学计数为 0） | `test_s4_19_heatmap_cache_key_includes_category` |
