# Sprint3 自动化测试用例

- **对应需求**：`documents/req-sprint3.md`（前端交互改进、模板清理、i18n 全量覆盖、前序遗留故障修复、自测增强项）
- **测试类型**：Playwright 无头浏览器端到端验收测试
- **测试脚本**：`tests/test_sprint3.py`（辅助模块 `tests/support.py`、公共夹具 `tests/conftest.py`）
- **运行环境**：独立 uvicorn 服务 + 独立测试数据库（启动时自动迁移并导入示例账号），每个用例使用独立新用户隔离数据

| 编号 | 对应需求 | 前置条件 | 测试步骤 | 预期结果 | 自动化用例 |
|---|---|---|---|---|---|
| TC-S3-01 | 1.1 用户故事1 验收标准1 封面拖拽区域 | 用户已登录，拥有图书 | 打开添加页与编辑页，检查封面拖拽区、提示文案与文件输入框；派发 dragover/dragleave | 添加页和编辑页均有拖拽区域及提示，拖入高亮、拖离取消高亮，文件选择框 accept 含图片类型 | `test_s3_01_cover_drop_zone_on_add_and_edit` |
| TC-S3-02 | 1.1 用户故事1 验收标准2 预览与尺寸约束 | 用户已登录，拥有图书 | 在添加页/编辑页向封面区域拖入 400×600 PNG，检查预览图与尺寸 | 立即显示预览图，尺寸不超过 200×300 且保持 2:3，文件同步到文件输入框 | `test_s3_02_drop_cover_shows_preview_with_size_constraint` |
| TC-S3-03 | 1.1 用户故事1 验收标准3 大小前端校验 | 用户已登录，准备 >5MB 图片与正常图片 | 通过文件输入框选择超限文件并观察提示；再选择正常图片 | 超限文件被前端拦截并提示 5MB 限制且不生成预览；正常图片显示预览 | `test_s3_03_cover_file_input_preview_and_size_limit` |
| TC-S3-04 | 1.1 用户故事1 验收标准3 类型前端校验 | 用户已登录，准备非图片 .txt 文件 | 通过文件输入框选择 .txt 文件 | 前端拒绝非图片类型并提示，不生成预览 | `test_s3_04_cover_frontend_rejects_non_image_type` |
| TC-S3-05 | 1.1 用户故事1 验收标准1/2 拖拽封面上传落库 | 用户已登录，拥有图书 | 在编辑页拖入 PNG 预览后保存，检查数据库、上传文件与详情页展示 | 封面写入数据库并落盘，详情页按 200×300 展示 | `test_s3_05_edit_cover_drop_persists_upload` |
| TC-S3-06 | 1.1 用户故事2 验收标准1/2 时间线视图 | 用户拥有 2 个不同开始日期的计划及任务 | 打开 `/plans` 查找时间线视图入口并进入，检查计划日期与任务节点 | 提供时间线视图入口，按开始日期展示计划及任务节点 | `test_s3_06_timeline_view_entry` |
| TC-S3-07 | 1.1 用户故事2 验收标准2/3 视图互切与英文 | 英文用户拥有计划与任务 | 切换英文后打开 `/plans`，查找 Timeline 切换入口并进入，检查 List View 返回入口与双语内容 | 英文下提供 Timeline / List View 互相切换，时间线显示计划日期与任务 | `test_s3_07_timeline_switch_and_english` |
| TC-S3-08 | 1.1 用户故事3 验收标准1 看板分列 | 用户拥有 3 个不同状态的任务 | 打开计划详情页检查看板列与卡片归属 | 按未开始/进行中/已完成三列展示，任务卡片位于对应状态列 | `test_s3_08_kanban_columns_and_cards` |
| TC-S3-09 | 1.1 用户故事3 验收标准2 拖拽状态联动 | 用户拥有 1 个未开始任务与 2 个已完成任务 | 将未开始任务卡片拖到“进行中”列，检查任务、计划进度与刷新后展示 | 任务状态持久化为“进行中”，计划进度联动为 67% 且状态为进行中 | `test_s3_09_kanban_drag_persists_and_syncs_progress` |
| TC-S3-10 | 1.1 用户故事3 验收标准2 全部完成联动 | 用户拥有 1 个未开始任务的计划 | 将任务卡片拖到“已完成”列 | 任务变为已完成，计划进度 100%、状态变为已完成 | `test_s3_10_kanban_drag_all_done_completes_plan` |
| TC-S3-11 | 1.1 用户故事3 验收标准3 看板用户隔离 | 用户 A 拥有计划与任务，用户 B 登录 | B 访问 A 的计划详情；B 直接请求更新 A 的任务状态 | 计划详情返回 404，越权更新未修改 A 的任务状态 | `test_s3_11_kanban_isolated_between_users` |
| TC-S3-12 | 1.2 模板清理 验收标准1/2/3 旧模板删除与页面可用 | 用户已登录并拥有图书、计划、任务 | 检查旧模板与目录是否删除；检查 README；逐页访问 12 个页面 | 旧模板已删除，README 结构同步，全部页面返回 200 无模板缺失 | `test_s3_12_old_templates_removed_and_pages_ok` |
| TC-S3-13 | 1.3 用户故事5 验收标准1/2/4 英文页面无中文 | 英文用户仅含英文数据 | 切换英文后逐页访问首页、图书、计划、借阅、统计、登录注册共 12 页，检查正文、占位符与下拉选项 | 全部页面无硬编码中文残留，状态枚举以英文展示 | `test_s3_13_english_pages_no_chinese_residue` |
| TC-S3-14 | 1.3 用户故事5 验收标准3 图表双语 | 英文用户拥有“已读”“待读”图书 | 切换英文打开统计页，读取 ECharts 实例的系列名与图例数据 | 图表系列名与图例随语言切换为英文，无中文状态词 | `test_s3_14_english_charts_translated` |
| TC-S3-15 | 2.1 S2-F01 会话标识登录后刷新 | 用户已注册 | 登录后读取 session_id，再次用旧 cookie 登录获取新 cookie，再用旧/新 cookie 访问受保护页 | 新旧 session_id 不同，旧 ID 返回 401，新 ID 可正常访问 | `test_s3_15_session_id_regenerated_on_login` |
| TC-S3-16 | 2.1 S2-F02 借阅数据水平越权 | 用户 A 拥有借阅记录，用户 B 登录 | B 访问 A 的借阅详情并提交归还请求 | 均返回 403/404，不泄露借阅信息且不修改记录 | `test_s3_16_loan_detail_owner_isolation` |
| TC-S3-17 | 2.1 S2-F03 归还同步库存 | 用户拥有已借出图书及借阅记录 | 在借阅历史点击归还 | 借阅记录变为已归还并记录日期，图书 storage_status 恢复“在库” | `test_s3_17_return_book_syncs_storage_status` |
| TC-S3-18 | 2.1 S2-F04 超期边界 | 用户有应还日期为今天和昨天的借阅 | 打开借阅历史检查两行状态与徽章 | 当天不显示已超期；昨天显示红色“已超期”标签 | `test_s3_18_overdue_boundary_today_not_overdue` |
| TC-S3-19 | 2.1 S2-F05 待购买不可借出 | 用户拥有“待购买”图书 | 打开详情页检查借出按钮；直接 POST 借出接口 | 前端借出按钮禁用；后端返回 400 业务提示，不生成借阅记录 | `test_s3_19_pending_purchase_cannot_be_borrowed` |
| TC-S3-20 | 2.1 S2-F08/S2-F10 CSV BOM 与分类筛选 | 用户拥有“科幻”“文学”图书各一本 | 导出 CSV 检查 BOM 与内容；按“科幻”导出并筛选统计页 | CSV 带 UTF-8 BOM 且含完整表头；CSV 与统计卡片均按分类过滤 | `test_s3_20_csv_bom_and_category_filter` |
| TC-S3-21 | 2.1 S2-F10 分类筛选覆盖全部图表 | 用户拥有两个分类的图书及不同小时借阅记录 | 先访问未筛选统计页，再筛选“科幻”，解析热力图数据 | 热力图仅包含“科幻”分类借阅数据，不受未筛选结果影响 | `test_s3_21_category_filter_heatmap_uses_filtered_data` |
| TC-S3-22 | 2.1 S2-F09 WebSocket 完成率口径 | 构造全局任务完成率非整数场景 | 连接 `/ws/stats` 读取首条消息，与数据库统一 round 口径比较 | WebSocket 推送完成率等于四舍五入口径 | `test_s3_22_websocket_completion_rate_matches_round` |
| TC-S3-23 | 2.2 S0-R04 前端长度约束 | 用户已登录并拥有图书 | 检查添加页与编辑页书名/作者输入框 maxlength | 书名 `maxlength=100`，作者 `maxlength=50` | `test_s3_23_input_maxlength_constraints` |
| TC-S3-24 | 2.2 S0-R02 字段级错误提示（非法值） | 用户已登录并拥有图书 | 绕过前端长度限制提交 51 字符作者与非法价格，检查添加页/编辑页字段状态与提示 | 返回 400，对应字段标记 is-invalid 并显示 invalid-feedback，合法字段不误标，无顶部 alert | `test_s3_24_field_level_validation_errors` |
| TC-S3-25 | 2.2 S0-R02 字段级错误提示（必填为空） | 用户已登录 | 在添加页不填写任何内容直接提交 | 返回 400 并在书名/作者下方显示字段级错误提示 | `test_s3_25_empty_required_fields_inline_feedback` |
| TC-S3-26 | 2.2 S1-R01 storage_status CHECK 约束 | 测试数据库已迁移到 v3 | 检查 books 表 DDL；直接插入非法状态、合法“待购买”，并尝试 UPDATE 为非法状态 | DDL 含 CHECK 约束；非法 INSERT/UPDATE 被拒绝，合法值可写入 | `test_s3_26_storage_status_check_constraint` |
| TC-S3-27 | 2.2 S1-R04 首页完成率环状图 | 用户有 3 个任务其中 2 个已完成 | 打开首页读取环状图数值，再访问统计页对比完成率 | 首页环状图数值为 67，与统计页完成率 67% 一致 | `test_s3_27_index_completion_donut_consistent_with_stats` |
| TC-S3-28 | 2.2 S1-R04 / 2.1 S2-F09 实时更新后口径一致 | 当前用户完成率 67%，其他用户存在大量已完成任务 | 打开首页等待 WebSocket 首条推送后检查完成率卡片 | 首页完成率卡片保持当前用户 67%，不被全局完成率覆盖 | `test_s3_28_home_completion_consistent_after_ws_push` |
