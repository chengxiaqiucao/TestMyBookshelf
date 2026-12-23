# 个人图书管理系统 - Sprint5

按 Scrum 迭代演进的个人图书管理项目，每个迭代对应一个分支，持续进行功能改进与缺陷修复。

## 当前版本（Sprint5）

- 用户系统：注册/登录、bcrypt 密码哈希、会话管理（登录刷新会话 ID）、数据隔离
- 图书管理：CRUD、分页（上一页/下一页导航，翻页保留搜索与排序条件）、模糊搜索（通配符转义）、排序（书名/作者/价格/创建时间，白名单校验）、封面拖拽上传（UUID 文件名、大小与文件头校验）、字段级校验提示
- 图书数据导入导出：CSV 导出（UTF-8 BOM，全字段）；CSV 导入（扩展名/大小/编码/表头/逐行校验，逐行失败原因反馈）
- 借阅管理：借出/归还/续借（原应还日期延后 30 天）、超期标记、即将到期提醒、借阅历史、待购买拦截、库存状态联动
- 阅读计划：计划与任务管理、进度自动联动（向下取整）、任务看板拖拽
- 统计：ECharts 图表、CSV 导出（UTF-8 BOM）、24 小时热力图、分类筛选、WebSocket 实时推送
- 中英文支持：全模板双语（零硬编码中文）、日期与货币本地化、语言切换保留表单已填内容
- 首页：完成率环状图、最近活动、WebSocket 实时刷新
- 移动端适配：响应式导航折叠、表格横向滚动、统计卡片/图表/看板纵向堆叠、图表随窗口尺寸重绘

## 环境与启动

Python 3.10+，依赖见 `requirements.txt`。

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows
pip install -r requirements.txt

# 必须设置 SECRET_KEY（缺失时应用拒绝启动）
export SECRET_KEY=your-secret        # Linux/macOS
set SECRET_KEY=your-secret           # Windows CMD

python run.py
```

访问 `http://127.0.0.1:8001`，默认账号 `admin / admin123`（首次启动自动初始化）。

可选环境变量：`CORS_ORIGINS`（逗号分隔白名单）、`DEBUG`、`ACCESS_TOKEN_EXPIRE_MINUTES`。

## 项目结构

```
app/
  main.py            应用入口
  auth.py            认证与授权
  config.py          配置（环境变量）
  models/database.py 版本化迁移与数据访问
  services/          统一统计服务
  routers/           图书/计划/借阅/统计路由
  utils/i18n.py      中英文与格式化
  templates_helpers.py 模板渲染
  ws.py              WebSocket 推送
  templates/         Jinja2 模板
migrations/          sprint1.sql / sprint2.sql / sprint3.sql / sprint5.sql（幂等迁移）
scripts/             初始化脚本与各迭代自测脚本
documents/           各迭代需求文档与自测报告
BUG_LIST.md          本地 Bug 清单（不推送远端）
```

## 注意事项

- 已发现待处理的问题记录在本地 `BUG_LIST.md`，按迭代分支维护。
- 数据库位于 `data/bookshelf.db`，启动时幂等初始化，不清空已有数据。
- Bug 清单仅存本地迭代分支，不得推送远端。
