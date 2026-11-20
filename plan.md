# 箱守（XiangShou）— 家庭智能药箱管理系统开发规划（PLAN.md）

## 1. 项目概述
- **项目名称**：箱守（XiangShou）— 家庭智能药箱管理系统
- **代码仓库**：`https://github.com/MCxiaojie4869/xiangshou`
- **项目定位**：纯软件毕业设计项目，聚焦家庭用药场景中**“批号级库存管理、多维分类检索、分级临期预警、AI 辅助防错入库”**四大闭环。
- **开发原则**：严格遵循 **MVP 优先、契约先行、分阶段增量交付**。每个 Phase 必须独立可运行并通过验收，再进入下一阶段，严禁一次性生成大量未联调代码。

---

## 2. 视觉与 UI 规范
- **整体风格**：极简医疗健康风，高对比度、低视觉噪音，配色克制（主辅色不超过 3 种）。
- **色彩规范**：
  - 页面底色：`#F6F8F7`（冷调浅灰白），卡片底色：`#FFFFFF`
  - 主品牌色：`#0D7A6F`（医疗青绿），深青文字/强调：`#0A4D46`
  - 正文主色：`#111816`，次级说明文字：`#3C4D47`，分割线：`#D2DDD8`
  - 状态语义色：安全 `#0D7A6F` / 临期关注 & 待核对高亮 `#B45309`（琥珀黄）/ 紧急预警 & 已过期 `#A61B1B`（警示红）

---

## 3. 技术栈与目录结构

### 3.1 技术选型
- **跨端前端（`/frontend`）**：`uni-app`（Vue 3 + TypeScript + Pinia），一套代码同时支持 **H5（本地调试与答辩演示首选）** 与 **微信小程序**。
- **后端服务（`/backend`）**：`Python 3.11+`、`FastAPI`、`SQLAlchemy 2.0`、`Pydantic v2`、`JWT (PyJWT / python-jose)`、`APScheduler`。
- **数据库**：开发期默认使用 `SQLite`（单文件零配置，拉取仓库即跑），通过 SQLAlchemy 保持与 `MySQL 8.0 / PostgreSQL` 兼容。
- **AI 接入协议**：统一使用 `openai`（`AsyncOpenAI`）标准兼容客户端，通过环境变量无缝切换单模型、双模型流水线与 Mock 模式。

### 3.2 推荐 Monorepo 目录结构
```text
xiangshou/
├── PLAN.md
├── README.md
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI 入口、CORS、生命周期与定时任务注册
│   │   ├── config.py            # 环境变量配置管理
│   │   ├── database.py          # SQLAlchemy 连接与 Session 依赖
│   │   ├── models/              # ORM 数据表模型（6 张表）
│   │   ├── schemas/             # Pydantic 请求/响应模型
│   │   ├── routers/             # 路由模块（auth, family, medicines, batches, logs, catalog, recognize）
│   │   ├── services/            # 核心业务逻辑（expiry_engine, fefo_service, ai_recognize, catalog_matcher）
│   │   └── scripts/             # 种子数据脚本（seed_demo.py, seed_catalog.py）
│   └── tests/                   # 核心算法与接口单元测试
└── frontend/
    ├── src/
    │   ├── api/                 # 请求封装、Token 拦截器与业务 API
    │   ├── stores/              # Pinia 状态管理（user, medicine）
    │   ├── pages/               # 核心页面（login, home, medicine-detail, medicine-form, recognize-confirm, restock, logs, family）
    │   └── components/          # 公共组件（状态徽章、批次卡片、候选词条选择器）
    └── package.json
```

---

## 4. 数据库设计（6 张核心表）

> Phase 1 先建前 5 张业务主表，Phase 3 追加第 6 张标准药品参考库表 `drug_catalog`。

| 表名 | 字段定义 | 职责说明 |
| :--- | :--- | :--- |
| **`users`** | `id` (PK), `username` (UNIQUE), `password_hash`, `nickname`, `family_id` (FK → families), `role` (`admin`/`member`), `created_at` | 用户注册登录、权限区分与所属家庭绑定 |
| **`families`** | `id` (PK), `name`, `invite_code` (6位唯一码), `created_at` | 家庭药箱空间，支持家人凭邀请码加入共享库存 |
| **`medicines`** | `id` (PK), `family_id` (FK), `name`, `barcode` (69码, nullable), `approval_number` (国药准字, nullable), `category` (症状分类), `location` (药箱存放分区), `target_group` (`成人通用`/`儿童专用`/`老人慢病`), `min_stock` (低库存阈值, int, 默认 1), `created_at` | 药品主档案（与具体批号解耦，支持一药多批号） |
| **`batches`** | `id` (PK), `med_id` (FK → medicines), `qty` (float/int), `unit` (盒/粒/片/瓶/袋), `expire_date` (包装效期, date), `opened_at` (首次开封日期, date, nullable), `open_shelf_days` (开封后有效天数, int, nullable), `status` (`SAFE`/`WARNING`/`URGENT`/`EXPIRED`), `created_at` | 批号级库存表，承担效期折算与 FEFO 扣减 |
| **`usage_logs`** | `id` (PK), `family_id` (FK), `batch_id` (FK), `user_id` (FK), `action_type` (`IN`/`OUT_FEFO`/`OPEN`/`DISCARD`), `delta` (变动数量), `note` (备注), `created_at` | 完整库存流水与过期清理台账 |
| **`drug_catalog`** | `id` (PK), `barcode` (UNIQUE, nullable), `approval_number` (nullable), `name` (标准通用名), `aliases` (常见商品名/别名 JSON), `category`, `target_group`, `default_unit`, `default_open_shelf_days` (nullable), `source` (`SEED`/`API_CACHE`/`USER`) | 本地免费家庭常备药标准库，用于识别纠偏与 69 码缓存沉淀 |

---

## 5. 核心业务规则与算法（必须严格实现）

### 5.1 开封后效期折算状态机
- **有效截止日计算**：
  - 未开封（`opened_at` 或 `open_shelf_days` 为空）：`effective_expire_date = expire_date`
  - 已开封：`effective_expire_date = min(expire_date, opened_at + timedelta(days=open_shelf_days))`
- **剩余天数与状态分级**（`remaining_days = (effective_expire_date - today).days`）：
  - `remaining_days <= 0` → `EXPIRED`（已过期：**系统锁定，禁止普通取用，仅允许执行过期清理 `DISCARD`**）
  - `1 <= remaining_days <= 30` → `URGENT`（紧急预警）
  - `31 <= remaining_days <= 90` → `WARNING`（临期关注）
  - `remaining_days > 90` → `SAFE`（安全）
- **刷新时机**：写入/修改/开封批次时实时计算；查询列表时做轻量日期校验；同时由 `APScheduler` 每日凌晨 `00:05` 全量扫描刷新。

### 5.2 FEFO（先到期先出）自动扣减算法
- 触发接口：`POST /api/medicines/{med_id}/take`，入参 `{ amount: number, note?: string }`。
- 执行逻辑（数据库事务内完成）：
  1. 查询该药品下所有 `status != 'EXPIRED'` 且 `qty > 0` 的批次。
  2. 按 `effective_expire_date ASC, id ASC` 升序排列。
  3. 校验总可用余量是否 `>= amount`，不足则抛出 `400` 业务错误（提示可用余量不足）。
  4. 从最快过期批次开始依次扣减，直至扣足 `amount`，并为每个被扣减的批次写入 `usage_logs`（`action_type = 'OUT_FEFO'`）。
  5. 返回扣减明细（从哪些批次各扣了多少、剩余多少）。

### 5.3 家庭补货清单规则
- 当某药品下所有**未过期**批次的 `SUM(qty) <= min_stock` 时，自动进入补货清单接口 `GET /api/medicines/restock`。

---

## 6. 智能入库与防错确认闭环（Human-in-the-Loop）

为解决视觉模型因清晰度、反光、钢印模糊导致的识别误差，采用**“静态属性查标准库纠偏 + 动态效期强人工核对”**机制：

### 6.1 AI 识别模式与双阶段流水线（OpenAI 兼容协议）
通过 `.env` 中的 `AI_RECOGNIZE_MODE` 切换 3 种模式：
1. **`mock`**：无外网或无 Key 时返回内置模拟识别数据（开发测试用）。
2. **`single`**：直接调用多模态模型（如 DeepSeek V4.1 Flash）一步提取药盒信息并输出结构化 JSON（快速跑通验证用）。
3. **`pipeline`（推荐答辩模式）**：
   - **Stage 1（视觉文字提取）**：调用阿里云百炼 `qwen-vl-ocr`（或指定视觉模型）专职提取药盒表面原始文字块（药名、国药准字、69 码、有效期、规格）。
   - **Stage 2（本地标准库检索）**：优先按 `barcode` / `approval_number` 精确检索 `drug_catalog`；未命中则使用 `rapidfuzz`（或标准库 `difflib`）对 `name` 和 `aliases` 做模糊匹配，取相似度 Top-3 候选词条。
   - **Stage 3（语义清洗与结构化）**：将 Stage 1 原始文字 + Stage 2 的 Top-3 标准候选喂给 DeepSeek V4.1 Flash，输出统一 JSON 及每个字段的置信度（`high` / `medium` / `low`）。

### 6.2 防幻觉硬性约束
- **严禁编造有效期**：Prompt 与后端校验强制要求 `expire_date` 必须严格源自视觉识别结果；若模糊、缺失或无法解析为合法 `YYYY-MM-DD`，必须返回 `null` 并标记 `confidence = "low"`。
- **图片预处理**：前端上传前先压缩图片（长边 ≤ 1280px，JPEG 质量 0.8），请求期间展示分步进度文案（`正在识别药盒文字…` → `正在核对标准药品库…`）。

### 6.3 69 码查重与缓存沉淀（`GET /api/catalog/barcode/{code}`）
1. 优先检索当前家庭 `medicines` 表：若命中，直接回填家庭历史分类、存放位置与阈值，只需填写新批号效期。
2. 其次检索本地 `drug_catalog` 表。
3. 若均未命中且配置了外部免费条码查询 API，则联网查询一次并自动回写进 `drug_catalog`（`source = 'API_CACHE'`），实现本地库越用越全。

### 6.4 前端人工核对确认页规范
- 任何扫码或拍照识别结果**禁止静默直接入库**，必须跳转到「识别结果核对页」：
  - 顶部展示原图缩略图（方便用户对照实拍药盒）与 **Top-3 标准库候选切换标签**（点击一键覆盖药名、分类、适用人群、默认开封保质期）。
  - 字段置信度视觉提示：匹配标准库的字段显示绿标「标准库已校验」；**有效期字段**以及所有 `medium/low` 置信度字段默认琥珀黄边框高亮，缺失时标红提醒手填。
  - 底部设置明确确认按钮：「已核对药名与有效期，确认入库」。

---

## 7. 环境变量规范（`backend/.env.example`）
```env
# 基础配置
DATABASE_URL=sqlite:///./xiangshou.db
JWT_SECRET_KEY=change-me-in-production
JWT_EXPIRE_HOURS=168

# AI 识别运行模式: mock | single | pipeline
AI_RECOGNIZE_MODE=mock

# Stage 1: 阿里云百炼千问视觉模型（OpenAI 兼容接口）
QWEN_BASE_URL=[https://dashscope.aliyuncs.com/compatible-mode/v1](https://dashscope.aliyuncs.com/compatible-mode/v1)
QWEN_API_KEY=
QWEN_VL_MODEL=qwen-vl-ocr

# Stage 2 / Single 模式: DeepSeek 模型（请按控制台实际模型 ID 填写）
DEEPSEEK_BASE_URL=[https://api.deepseek.com/v1](https://api.deepseek.com/v1)
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-v4.1-flash

# 可选：第三方免费 69 码查询接口
BARCODE_API_URL=
BARCODE_API_KEY=
```

---

## 8. 分阶段开发计划与验收标准

### Phase 1：后端底座、核心算法与种子数据
- **任务内容**：
  1. 初始化 `/backend` 工程、SQLAlchemy 5 张主表（`users`, `families`, `medicines`, `batches`, `usage_logs`）及建表逻辑。
  2. 实现认证与家庭接口：注册（自动创建默认家庭空间）、登录（JWT）、个人信息、通过 6 位邀请码加入家庭。
  3. 实现药品 CRUD、多批次入库、一键开封（自动触发有效截止日重算）、FEFO 自动扣减、过期批次清理（`DISCARD`）、补货清单、首页聚合统计（总数/安全/临期/紧急/过期/低库存）及操作流水查询。
  4. 编写 `seed_demo.py`：生成 2 个测试账号（管理员 `admin` / `123456`，成员 `member` / `123456`）及 **18 种典型家庭药品与多批号数据**（完整覆盖安全、临期、紧急、已过期、滴眼液开封折算、低库存场景）。
  5. 为「开封效期折算」与「FEFO 跨批次扣减」编写 pytest 单元测试。
- **验收标准**：本地启动 FastAPI，`/docs` Swagger 界面可跑通全部接口，pytest 全部通过。

### Phase 2：前端核心页面与前后端联调
- **任务内容**：
  1. 初始化 `/frontend`（uni-app Vue 3 + TypeScript + Pinia），配置请求基址、JWT 自动携带与 401 跳转登录拦截。
  2. 实现页面：
     - **登录 / 注册页**（简洁卡片布局 + 一键填入演示账号快捷入口，方便答辩）。
     - **药箱首页看板**：顶部四色统计卡片（在库总数、临期关注、紧急预警、已过期/低库存入口）+ 搜索栏 + 症状分类/存放位置/适用人群筛选栏 + 药品列表卡片。
     - **药品详情页**：展示药品主信息与所有批次列表（按有效截止日升序），支持单批次「标记开封」「过期清理」，以及顶部「快速取用（FEFO）」弹窗。
     - **手动新增 / 补录批次页**：支持新建药品或给已有药品追加新批号。
     - **补货清单页、操作流水页、家庭空间管理页**（查看/复制邀请码、加入家庭、退出登录）。
- **验收标准**：H5 端浏览器完整跑通“注册/登录 → 浏览筛选 → 新增批次 → 标记开封观察效期缩短 → FEFO 取用自动扣减最快过期批次 → 过期清理 → 查看流水”。

### Phase 3：标准药品库、定时预警与 AI 防错入库
- **任务内容**：
  1. 后端接入 `APScheduler`，每日凌晨 `00:05` 自动刷新全库批次效期状态，并暴露手动触发刷新接口方便演示测试。
  2. 新增第 6 张表 `drug_catalog` 及 `seed_catalog.py`（预置 **150 条**常见家庭 OTC 药品标准数据，含别名、分类、适用人群、默认单位与滴眼液/糖浆开封保质期建议）。
  3. 实现 `GET /api/catalog/barcode/{code}`（家庭查重 → 本地库 → 可选外部 API 缓存回写）与 `POST /api/recognize/box`（支持 `mock` / `single` / `pipeline` 三模式）。
  4. 前端在录入入口增加「扫码录入（`uni.scanCode` + H5 手动输入 69 码调试框）」与「拍照识药盒」，并完整实现**人工核对确认页**（原图缩略图 + Top-3 候选切换 + 置信度高亮 + 强制确认提交）。
- **验收标准**：Mock 模式下前端完整走通拍照上传 → 分步进度提示 → 候选词条切换 → 有效期标黄核对 → 确认入库；配置真实 API Key 后可无缝切换至 `single` 或 `pipeline` 模式。

### Phase 4：联调打磨与毕设交付物整理
- **任务内容**：
  1. 完善根目录 `README.md`（包含环境依赖、一键初始化种子数据、前后端启动命令、演示账号说明、API 配置指南）。
  2. 补充异常边界处理与空状态 UI，导出最终版数据库表结构字段说明文档（可直接用于论文数据字典章节）。
  3. 整理真机/H5 端核心页面截图与 10 个真实药盒的识别准确率对比测试记录。

---

## 9. 给 AI 开发平台的启动指令
请阅读以上全部设计规格，严格按照【Phase 1 → Phase 2 → Phase 3 → Phase 4】顺序分阶段推进。
**当前请只聚焦 Phase 1**：先输出 Phase 1 的详细实施计划（文件清单、ORM 字段与 API 路由定义），等待我确认后再开始编写代码。