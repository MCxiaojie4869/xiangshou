# 箱守（XiangShou）— 家庭智能药箱管理系统

> 面向普通家庭居家用药管理场景的跨端软件系统，围绕 **“批号级库存效期追踪、FEFO 先到期先出扣减、双模型防错识药入库、AI 药箱对话管家与家庭协同用药关怀”** 构建全链路闭环，一套前端源码同时支持 **H5 网页端** 与 **微信小程序**，并自适应 **手机窄屏 / 平板 / 桌面 PC 大屏**。

---

## 一、核心功能亮点

### 1. 账户安全与家庭共享空间
- **手机号主登录体系**：支持 11 位手机号注册/登录（兼容邮箱与管理员预设账号）、密码登录、验证码登录与 4 位字母数字混合图形验证码防刷校验。
- **多租户家庭隔离**：注册即创建专属家庭药箱空间，支持通过 **6 位唯一邀请码**邀请家人加入共享库存与流水；服务端严格按 `family_id` 隔离数据，并记录登录安全审计与连续失败锁定保护。

### 2. 一药多批号与开封后效期折算引擎
- **档案与批号解耦**：同一药品支持管理多个不同有效期的采购批号，支持 12 类规范居家症状分类（自定义分类自动匹配「其他」图标）、用户自定义存放位置与存放实景照、药盒实物图钉标注。
- **动态效期折算状态机**：针对滴眼液（28 天）、糖浆/混悬液（30 天）等拆封后保质期缩短的制剂，首次标记开封后自动按 `min(包装效期, 开封日期 + 开封保质天数)` 折算真实有效截止日，划分为 `SAFE` / `WARNING` / `URGENT` / `EXPIRED` 四级状态；已过期批次自动锁定禁止普通取用，仅允许执行过期清理（`DISCARD`）。
- **每日自动巡检**：后端内置 `APScheduler`，每日凌晨 `00:05` 自动刷新全库批次效期状态。

### 3. FEFO（先到期先出）跨批次智能扣减与补货预警
- **单事务跨批次扣减**：日常取药或用药打卡时，自动过滤过期批次，按折算后有效截止日升序（`effective_expire_date ASC, id ASC`）跨批次依次扣减库存并写入 `OUT_FEFO` 流水台账。
- **低库存补货清单与统计看板**：当未过期可用余量低于等于设定阈值时自动进入补货清单并点亮角标；操作流水支持按入库、用药取用、标记开封、清理台账分类筛选。

### 4. 千条标准药库与双模型防错入库
- **1,020 条国家准字号标准词条**：内置 `drug_catalog` 本地常备药参考库，支持 69 商品条码三级查重（家庭历史 → 本地标准库 → 可选外部条码 API 缓存沉淀）与药名模糊匹配联想快填。
- **双阶段识药 + 人机协同防幻觉**：先由阿里云百炼千问视觉模型（`qwen-vl-ocr`）提取药盒表面文字，结合本地标准库 Top-3 候选经 DeepSeek 语义清洗后输出字段级置信度；强制严禁模型编造有效期，所有识别结果均须经前端「人工核对确认页」确认后方可入库。

### 5. 沉浸式全屏会话 AI 药箱管家
- **自然语言工具调用（Tool-Calling）**：在全屏可滚动对话窗口中，通过自然语言查询家中常备药、巡检临期与补货清单、记录取药、调整存放位置，或直接拍照建档。
- **单轮多图并发识别与封面切换**：支持单次多选或分批追加上传最多 **6 张**药盒实拍图（同药正反面自动合并，多盒异药自动分卡），生成带 `photo_index` 绑定的交互式确认卡片，可在卡片内切换 `图 1 / 图 2` 封面图并核对效期后一键落库；同时提供 **AI 联用安全核查** 与 **拍说明书大白话提炼**。

### 6. 家庭健康档案、每日打卡与多端响应式适配
- **全龄家庭关怀**：支持为老人、儿童创建代管健康档案（过敏原、慢性病史、特殊状态），支持每日规律用药提醒与联动 FEFO 扣库存打卡、一键生成高对比度「就医速览急救卡」及长辈大字「关怀版」模式。
- **手机 / 平板 / 电脑三端自适应**：支持窄屏手机防溢出排版、平板双栏与电脑桌面三栏等高对齐网格，并在微信小程序端开启 `resizable: true` 适配 iPad 与 PC 端微信大屏窗口。

---

## 二、技术栈与目录结构

| 层级 | 核心技术选型 |
| :--- | :--- |
| **跨端前端** | `uni-app`（Vue 3 + TypeScript + Vite + Pinia），一套代码编译 H5 与微信小程序 |
| **后端服务** | `Python 3.11+`、`FastAPI`、`SQLAlchemy 2.0`、`Pydantic v2`、`PyJWT`、`APScheduler` |
| **数据存储** | 开发演示默认 `SQLite`（单文件零配置），ORM 层无缝兼容 `MySQL 8.0 / PostgreSQL` |
| **AI 接入层** | `AsyncOpenAI` 兼容协议，支持 `mock` / `single` / `pipeline` 模式（千问视觉 OCR + DeepSeek） |
| **自动化测试** | 后端 `Pytest`（57 项单元测试全覆盖）、前端 `vue-tsc` / `tsc --noEmit` 类型校验 |

```text
xiangshou/
├── README.md                         # 项目使用与部署说明文档
├── plan.md                           # 分阶段开发规划规格
├── start-dev.bat                     # Windows 本地前后端一键启动脚本
├── backend/
│   ├── .env.example                  # 环境变量配置模板
│   ├── requirements.txt              # Python 依赖清单
│   ├── app/
│   │   ├── main.py                   # FastAPI 入口、CORS、静态媒体与定时巡检注册
│   │   ├── config.py                 # Pydantic 环境变量配置
│   │   ├── database.py               # SQLAlchemy 引擎与 Session 依赖
│   │   ├── models/                   # 13 张关系型 ORM 数据模型
│   │   ├── schemas/                  # Pydantic 请求与响应数据契约
│   │   ├── routers/                  # 业务路由（auth, family, medicines, batches, logs, plans, catalog, ai 等）
│   │   ├── services/                 # 核心引擎（expiry_engine, fefo_service, ai_recognize, ai_agent, catalog_matcher）
│   │   └── scripts/                  # 数据初始化（seed_demo.py, seed_catalog.py, seed_large_dataset.py）
│   └── tests/                        # 57 项核心算法与 API 集成单元测试
└── frontend/
    ├── package.json                  # 前端构建脚本（dev:h5 / build:h5 / build:mp-weixin / type-check）
    └── src/
        ├── App.vue                   # 全局主题变量与响应式样式入口
        ├── main.ts                   # Vue 3 + Pinia 启动入口（含 H5 picker 样式注入）
        ├── manifest.json             # H5 与微信小程序配置（含 resizable 自适应）
        ├── pages.json                # 17 个页面路由与导航栏配置
        ├── api/                      # HTTP 请求拦截器与业务 API 定义
        ├── stores/                   # Pinia 状态管理（user, medicine, recognize, ui）
        ├── styles/                   # 全局动效与手机/平板/PC 响应式样式表
        ├── components/               # 公共组件（AgentActionCard, BottomNav, MedicineAvatar 等）
        └── pages/                    # 17 个核心功能页面
```

---

## 三、数据库表结构与内置数据规模

执行初始化脚本后，系统自动建齐全部 **13 张核心数据表** 并填充 **3,721 条** 真实结构化演示数据（单表与业务表均超过 1,000 条）：

| 数据表 | 说明 | 初始演示规模 |
| :--- | :--- | :---: |
| `drug_catalog` | 国家准字号家庭常备药标准参考库（覆盖 12 类症状与 69 条码） | **1,020 条** |
| `usage_logs` | 入库 / FEFO 取用 / 开封 / 过期清理操作流水台账 | **1,113 条** |
| `medication_checkins` | 慢病与日常用药计划历史打卡记录 | **795 条** |
| `batches` | 批号级效期库存与开封折算记录 | **340 条** |
| `medicines` | 跨家庭药品主档案（含实拍图与图钉标注） | **228 条** |
| `login_logs` / `refresh_tokens` / `verification_codes` | 登录安全审计、刷新令牌与验证码表 | **107 条** |
| `health_profiles` / `medication_plans` / `users` / `families` / `location_photos` | 多家庭隔离空间、成员档案、用药计划与位置实景 | **118 条** |

---

## 四、快速开始（本地运行与多端编译）

### 1. 环境准备
- **Python** `3.11+`（Windows 安装时请勾选 `Add python.exe to PATH`）
- **Node.js** `20 LTS`（或 `18+`）
- （可选）**微信开发者工具**（用于预览微信小程序真机与 PC/iPad 端）

> **Windows 极速一键启动（推荐）**：装好 Python 与 Node.js 后，直接双击项目根目录的 `start-dev.bat`，脚本将**自动创建虚拟环境、安装前后端依赖、生成默认离线 `.env`、初始化演示数据库并自动打开浏览器预览**，无需手动执行下方命令。

### 2. 后端安装与数据初始化

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 复制环境变量模板（默认 AI_RECOGNIZE_MODE=mock 可零配置直接运行）
Copy-Item .env.example .env

# 初始化全部 13 张表、1,020 条标准药品库及超 3,600 条全库演示数据
.\.venv\Scripts\python.exe -m app.scripts.seed_demo
```

> 如需清空重来，可执行 `.\.venv\Scripts\python.exe -m app.scripts.seed_demo --reset`；如只需无损补齐千条级数据集，可执行 `.\.venv\Scripts\python.exe -m app.scripts.seed_large_dataset`。

### 3. 前端依赖安装

```powershell
cd frontend
npm install
```

### 4. 一键启动前后端（Windows 推荐）

直接在项目根目录双击或运行：

```powershell
.\start-dev.bat
```

或分终端手动启动：

```powershell
# 终端 1：启动后端 FastAPI（端口 8000）
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 终端 2：启动前端 H5 开发服务器（端口 5173）
cd frontend
npm run dev:h5
```

启动完成后即可访问：
- **H5 端应用预览**：`http://localhost:5173`
- **Swagger 交互式 API 文档**：`http://127.0.0.1:8000/docs`

### 5. 编译微信小程序与 H5 生产包

```powershell
cd frontend

# 编译 H5 生产包 -> frontend/dist/build/h5
npm run build:h5

# 编译微信小程序包 -> frontend/dist/build/mp-weixin
npm run build:mp-weixin
```

编译完成后，打开 **微信开发者工具** 导入 `frontend/dist/build/mp-weixin` 目录即可运行（本地调试时请在右上角「详情 → 本地设置」中勾选「不校验合法域名」）。

---

## 五、AI 环境变量配置说明

编辑 `backend/.env` 可在离线 Mock、单模型和双模型流水线模式间自由切换：

```env
# 离线演示模式: mock | 单模型模式: single | 双模型推荐模式: pipeline
AI_RECOGNIZE_MODE=pipeline

# Stage 1: 阿里云百炼千问视觉模型（负责药盒 OCR 文字与钢印效期提取）
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_API_KEY=your_dashscope_api_key
QWEN_VL_MODEL=qwen-vl-ocr

# Stage 2 & AI 管家对话: DeepSeek 模型（负责标准库纠偏、用药问答与 Tool-Calling）
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_MODEL=deepseek-chat
```

---

## 六、内置演示与评测账号

登录页底部内置 **「一键体验管理员登录」** 快捷按钮，也可手动输入以下账号：

| 角色 | 登录手机号 / 用户名 | 密码 | 所属家庭空间 | 共享邀请码 |
| :--- | :--- | :---: | :--- | :---: |
| **家庭管理员（推荐）** | `13800138000` / `admin` | `123456` | 箱守演示家庭（含实拍药盒、图钉标注与完整效期分布） | `XS2026` |
| **家庭普通成员** | `13900139000` / `member` | `123456` | 可通过邀请码加入共享药箱 | — |
| **多租户社区样本家庭** | `fam01_admin` ~ `fam12_admin` | `123456` | 12 组独立隔离的样本家庭空间 | `SMP001` ~ `SMP012` |

---

## 七、自动化测试与质量验证

```powershell
# 运行后端全部 57 项单元测试（涵盖效期折算、FEFO 扣减、认证安全、AI 识药与 AI 管家多图识别）
cd backend
.\.venv\Scripts\python.exe -m pytest tests\ -q

# 运行前端 TypeScript 全量类型检查
cd frontend
npm run type-check
```

---

## 免责声明

本系统所提供的药品分类索引、效期预警计算、说明书摘要提炼及 AI 辅助识别/咨询功能仅用于家庭日常药品整理与健康科普，**不构成任何临床医疗诊断、处方或用药指导**。请务必严格遵照药品官方说明书及执业医师、药师指导安全用药；如遇身体不适或紧急状况，请立即前往正规医疗机构就诊。
