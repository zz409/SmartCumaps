# Smart Cumaps · 校园服务 Agent

一个使用 **Kotlin + Jetpack Compose** 开发的 Android 校园服务应用，后端为 **Python FastAPI + SQLite**，并接入**本地 Ollama 模型**完成工具调用。应用只有两个主页面：

- **工作台**：传统的点击式校园服务大厅，视觉参考杭州师范大学工作台的绿色风格。
- **智能助手**：自然语言 Agent 聊天页，可以查课表、查空闲教室、预约/查看/删除（取消）教室预约、提交后勤报修、借书/还书/续借，也可以查询当前时间、联网搜索。

> 这是课程/演示项目。教室、课表、预约数据都是本地模拟数据，应用与杭州师范大学官方无关。
> “本地模型”指运行在电脑（或局域网内另一台机器）上的 Ollama，不是手机端离线推理。

| 工作台 | 智能助手 | 确认卡片 |
| --- | --- | --- |
| ![工作台](docs/screenshots/service-hall.png) | ![智能助手](docs/screenshots/agent-chat.png) | ![确认卡片](docs/screenshots/agent-confirm.png) |

| 教室预定 | 我的预约 | 我的课表 |
| --- | --- | --- |
| ![教室预定](docs/screenshots/booking-sheet.png) | ![我的预约](docs/screenshots/bookings-sheet.png) | ![我的课表](docs/screenshots/timetable-sheet.png) |

## 已实现功能

### 工作台（传统点击操作）
- 顶部学校标题、搜索框（按名称/简介过滤服务）、快捷入口和服务宫格。
- **教室预定**：按未来 7 天、楼栋筛选教室；展示每间教室 5 个固定时段的空闲状态；选择时段后填写用途并确认；成功后自动刷新占用状态。弹层内还新增了“我的预约”标签，可直接查看并取消进行中的教室预约。
- **我的预约**：查看进行中的预约，确认后取消；空状态可跳转教室预定。
- **我的课表**：按周展示周一至周日课程，切换日期查看当天课程。
- **后勤报修**：提供水龙头/水管漏水、电灯/电路故障、空调故障、门窗/门锁损坏、桌椅/家具损坏、卫生间堵塞/漏水、墙面/地面破损和其他 8 个选项；填写报修地点（“其他”需填写问题描述）后提交，立即生成报修记录，可在同一弹层的“报修记录”标签查看。界面见 [repair-sheet.png](docs/screenshots/repair-sheet.png)。
- **图书借阅**：同一弹层包含“馆藏图书”和“我的借阅”两个标签。可按书名/作者/分类搜索 10 本馆藏并查看可借复本数；点击“借阅”生成借阅记录，借期 14 天；在“我的借阅”中查看应还日期、申请续借（每本仅 1 次，延长 7 天，逾期不可续借）或归还。界面见 [library-sheet.png](docs/screenshots/library-sheet.png) 和 [library-loans.png](docs/screenshots/library-loans.png)。
- 其他入口（学工、教务、一卡通、校车等）保留为“暂未接入”的占位服务。
- 右上角设置可修改后端地址；顶部状态条显示服务端/模型状态，并可点击重试。

### 智能助手（自然语言操控 Agent）
- 支持以下自然语言操作：
  - “我明天有什么课？”/“本周课表”
  - “明天有哪些教室可以预约”/“明天有哪些空教室”——只给日期也会直接列出当天可预约的教室，不需要先给具体时间段
  - “查明天下午 2 点到 4 点的空闲教室”
  - “帮我预约明天 14:00 到 16:00 的 301 教室”
  - “看看我的预约”/“我预约了哪些教室”
  - “取消预约 #1”/“删除预约 #1”（两者同义，生成取消确认卡片）
  - “取消 5 和 6”/“#5,#6”/“取消预约 #5 和 #6”（一次取消多条预约，生成一张批量确认卡片）
  - “报修有哪些项目”/“我要报修水龙头漏水，地点：恕园1号楼101”/“我的报修记录”
  - “现在几点了？”/“今天星期几”/“明天星期几”
  - “搜索一下杭州师范大学最近的新闻”
  - “图书馆有哪些书”/“我想借《三体》”/“我借了哪些书”/“申请续借《三体》”/“归还《三体》”
  - “我明天有什么课？”会直接返回正确星期对应的课程，不会追问时间段；效果见 [agent-timetable.png](docs/screenshots/agent-timetable.png)。
- 先由本地 Ollama 模型进行工具调用，再展示回答；工具调用过程以“查询空闲教室”“准备教室预定”“准备提交报修”“查询当前时间”“联网搜索”“查询馆藏图书”“准备借阅图书”等小标签显示。
- 对应服务的结果消息下方会附一个可点击链接（“前往我的预约”“打开教室预定”“查看我的课表”“打开后勤报修”“查看报修记录”“打开图书借阅”“查看我的借阅”），点击后直接切回服务页并打开对应弹层。效果见 [agent-jump-link.png](docs/screenshots/agent-jump-link.png) 和 [agent-jump-bookings.png](docs/screenshots/agent-jump-bookings.png)。
- 图书借阅的 Agent 流程同样使用确认卡片：查馆藏和我的借阅直接返回结果；借书、还书、续借会生成待确认卡片，用户确认后才写入 `loans` 表或修改应还日期。效果见 [agent-library-catalog.png](docs/screenshots/agent-library-catalog.png)、[agent-library-borrow.png](docs/screenshots/agent-library-borrow.png) 和 [agent-library-loans.png](docs/screenshots/agent-library-loans.png)。
- 查询当前时间会调用 `get_current_time` 工具，返回北京时间、日期和星期。联网搜索会调用 `web_search` 工具（中文查询优先走 360 搜索，Bing RSS 作为备用），返回标题、链接和摘要；回答中的 Markdown 来源链接在 App 内会渲染为可点击链接并打开浏览器。效果见 [agent-current-time.png](docs/screenshots/agent-current-time.png) 和 [agent-web-search.png](docs/screenshots/agent-web-search.png)。
- **预约、取消、Agent 报修和 Agent 图书借阅/归还/续借必须经过确认卡片**：模型只能生成待确认操作，用户在卡片上点击确认后，后端才真正写入 SQLite；模型无法绕过这一层直接改数据。传统报修表单点击“提交报修”、工作台图书借阅页点击“借阅/归还/申请续借”则直接调用接口完成。
- 预订前会检查教室、日期、开放时间、时长和冲突；确认时再次校验，避免并发冲突。
- 模型不可用（Ollama 未启动 / 模型未拉取）时自动退化为规则解析模式，核心流程仍可演示；界面会明确提示“规则模式”。
- 设置后端地址后聊天会重置；聊天记录保留在当前应用进程内，服务端会话历史保存在 SQLite。

### 后端
- FastAPI 自动生成 Swagger 文档：<http://127.0.0.1:8000/docs>。
- 14 间模拟教室、固定时段、预约冲突检测、演示课表、报修记录、10 本图书馆藏和借阅记录。
- Ollama `/api/chat` 工具调用循环，工具包括：
  `search_classrooms`、`list_day_classrooms`、`get_timetable`、`get_current_time`、`web_search`、`list_bookings`、`book_classroom`、`cancel_booking`、`cancel_bookings`、`list_repair_options`、`submit_repair`、`list_repairs`、`search_books`、`list_library_loans`、`borrow_book`、`return_book`、`renew_loan`。
- 待确认操作（actions）带 20 分钟有效期，支持确认/拒绝/并发领取保护。
- 详细接口和数据结构见 [backend/README.md](backend/README.md)。

## 目录结构

```text
SmartCumaps/
├─ app/                         Android 端（Jetpack Compose）
│  └─ src/main/java/com/example/smartcumaps/
│     ├─ MainActivity.kt
│     ├─ data/                  OkHttp API 客户端、模型、时间工具
│     └─ ui/                    两个主页面、底部弹层、主题
├─ backend/                     FastAPI 后端
│  ├─ app/                      main.py / agent.py / toolbox.py / db.py ...
│  ├─ tests/                    pytest
│  ├─ ollama/                   可选：ModelScope GGUF 导入用 Modelfile
│  ├─ requirements.txt
│  ├─ requirements-dev.txt
│  ├─ .env.example
│  └─ README.md
├─ docs/screenshots/
├─ gradle/  gradlew.bat  build.gradle.kts  settings.gradle.kts
└─ README.md
```

## 快速开始

### 1. 准备本地模型（Ollama）

先确认 Ollama 可用，并拉取模型（默认使用 `qwen2.5:3b`）：

```powershell
ollama serve
ollama pull qwen2.5:3b
ollama list
```

- 想要更好的对话质量，可以在 `backend/.env` 中设置 `OLLAMA_MODEL=qwen2.5:7b` 并拉取 7B 模型。
- 第一次对话会触发模型加载，可能需要几十秒；模型加载完成后响应会快很多。
- 如果你的网络访问 Ollama 官方仓库很慢，可以跳到下面的“**模型下载较慢时**”。

### 2. 启动后端

在项目根目录打开 PowerShell：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

Linux / macOS 使用对应命令：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

- 默认监听 `0.0.0.0:8000`，Swagger 文档：<http://127.0.0.1:8000/docs>。
- 检查健康状态：`curl http://127.0.0.1:8000/api/health`。
  - `ollama.mode` 为 `"model"`：本地模型可用，Agent 使用模型工具调用。
  - `ollama.mode` 为 `"fallback"`：Ollama 不可达或模型未安装，Agent 使用规则兜底。
- 如果 PowerShell 执行策略不允许激活虚拟环境，可直接运行 `.\.venv\Scripts\python.exe run.py`。
- 国内网络下如果 `pip install` 很慢，可临时加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。

### 3. 构建并安装 Android 应用

```powershell
# 回到项目根目录
.\gradlew.bat :app:assembleDebug
adb install -r .\app\build\outputs\apk\debug\app-debug.apk
```

- 模拟器：应用默认后端地址为 `http://10.0.2.2:8000`，无需修改即可连上电脑上的后端。
- 真机：手机和电脑连接同一 Wi-Fi；在应用右上角设置中填写电脑的局域网地址，例如 `http://192.168.1.100:8000`。
  - 后端需要监听 `0.0.0.0`（`run.py` 默认如此）。
  - 首次启动可能需要在 Windows 防火墙允许 Python 访问专用网络。
  - 之后点击设置或状态胶囊旁的“重试”，状态会从“规则模式 / 服务未连接”变为“本地模型 · qwen2.5:3b”。
- 本项目使用 `compileSdk 37`、`minSdk 24`、AGP `9.3.3`、Kotlin `2.2.10`。Android 端为本地开发开启了 HTTP 明文流量，生产环境应改用 HTTPS。

### 键盘与中文输入

- 智能助手页的页面切换按钮位于输入框上方，输入框贴近页面底部；键盘弹出时页面切换按钮隐藏，输入框顶到键盘上方。效果见 [agent-keyboard.png](docs/screenshots/agent-keyboard.png)。
- **Android 应用无法强制系统输入法的语言**。当前开发模拟器已经把 Gboard 添加了“中文（简体）- 拼音”并切换到拼音布局，隐藏再打开键盘后仍保持中文。
- 本机模拟器有两种“只显示工具条、不弹完整键盘”的原因，均已处理：
  - Gboard 的 `Settings → Write in text fields → Use stylus to write in text fields` 原来为开启状态，会把手写工具栏显示在输入框旁边；现已关闭。
  - AVD（`Medium_Phone`）原本 `hw.keyboard=yes`、Gboard 为英文；已将 `config.ini` 的 `hw.keyboard` 改为 `no` 并冷启动（原配置备份为 `C:\Users\zz\.android\avd\Medium_Phone.avd\config.ini.before-keyboard-fix`）。
- 换新模拟器遇到只显示工具条/不弹键盘时：关闭 Gboard 的 `Use stylus to write in text fields`，确认添加了“中文（简体）- 拼音”，必要时把 AVD 的 `hw.keyboard` 设为 `no` 后冷启动。也可以在当前 Gboard 工具栏菜单里临时选 `Show on-screen keyboard`（`Alt+K`）。
- 真机不需要改 AVD；在手机的输入法设置里添加并切换到中文即可。

### 模型下载较慢时（ModelScope 备用方案）

Ollama 官方仓库下载可能很慢。`backend/ollama/Modelfile.qwen2.5-3b` 提供了与 Ollama 官方 `qwen2.5:3b` 模板一致的 Modelfile，可以从 ModelScope 下载 GGUF 后本地创建同名模型：

```powershell
# 在一个空目录中执行，例如 D:\ollama-models
curl.exe -L -o qwen2.5-3b-instruct-q4_k_m.gguf "https://www.modelscope.cn/models/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/master/qwen2.5-3b-instruct-q4_k_m.gguf"
Copy-Item <项目路径>\backend\ollama\Modelfile.qwen2.5-3b .\Modelfile
ollama create qwen2.5:3b -f .\Modelfile
ollama list
```

`Modelfile` 中的 `FROM` 默认指向当前目录的 `qwen2.5-3b-instruct-q4_k_m.gguf`。下载完成后应约 2.1 GB。

## 配置项（`backend/.env`）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 服务地址；Ollama 在另一台机器时改成局域网地址 |
| `OLLAMA_MODEL` | `qwen2.5:3b` | 本地模型名；需先 `ollama pull` 或 `ollama create` |
| `OLLAMA_TIMEOUT` | `120` | 单次 Ollama 请求超时（秒） |
| `DATABASE_PATH` | `./data/campus.db` | SQLite 文件；相对路径按 backend 目录解析 |
| `CAMPUS_AGENT_FORCE_FALLBACK` | `0` | 设为 `1` 强制规则模式（测试用） |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | 仅 `python run.py` 使用 |

后端启动时读取这些环境变量；修改 `.env` 后需要重启后端。模拟器与真机的后端地址则在 Android 应用设置中修改。

## 后端接口速览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 后端、Ollama、模型可用状态 |
| GET | `/api/services` | 服务列表及是否已接入 |
| GET | `/api/classrooms` | 教室列表 |
| GET | `/api/classrooms/availability?date=YYYY-MM-DD` | 某天各教室 5 个时段的空闲状态 |
| GET | `/api/bookings` | 进行中的教室预约 |
| POST | `/api/bookings` | 直接创建预约（传统页面使用） |
| DELETE | `/api/bookings/{id}` | 取消预约 |
| GET | `/api/repair-options` | 常见报修项目 |
| GET | `/api/repairs` | 报修记录 |
| POST | `/api/repairs` | 提交报修并生成记录（传统报修表单使用） |
| GET | `/api/library/books?q=` | 图书馆藏（可按书名/作者/分类搜索） |
| GET | `/api/library/loans` | 当前借阅中的图书 |
| POST | `/api/library/loans` | 借书（传统图书借阅页使用） |
| POST | `/api/library/loans/{id}/renew` | 申请续借，延长 7 天 |
| POST | `/api/library/loans/{id}/return` | 归还图书 |
| GET | `/api/timetable/week` | 本周课表 |
| GET | `/api/timetable?date=YYYY-MM-DD` | 某天课表 |
| POST | `/api/agent/chat` | Agent 对话，可能返回 `pendingAction` |
| POST | `/api/agent/confirm` | 确认/拒绝一个待处理操作 |

## 演示数据与业务规则

- 时间统一按 **Asia/Shanghai** 处理。
- 教室开放时间 `08:00–21:00`；单次预约 `30 分钟–4 小时`；最多可看/约未来 30 天。
- 固定时段（工作台使用）：`08:00–09:40`、`10:10–11:50`、`13:30–15:10`、`15:30–17:10`、`18:30–20:10`。
- 只问“明天有哪些教室可以预约”时，Agent 会查询当天各固定时段，列出至少还有一个空闲时段的教室，不再追问具体时间；只有预约教室时才必须给出起止时间。
- 预约冲突检测只针对同一教室、同一天、状态为 `active` 且时间重叠的记录。
- “我的预约”只列出今天及以后、状态为 `active` 的预约；取消为软删除，状态变为 `cancelled`，时段重新开放。
- 课表按 weekday 种子数据展示；周六/周日无课。
- 图书借阅：初始馆藏 10 种，借期 14 天，每本图书每人同时只能有一条借阅中记录；每本可续借 1 次，每次延长 7 天；已逾期不能续借；归还后恢复可借复本。
- 重置演示数据：停止后端，删除 `backend/data/campus.db`（以及同目录的 `-wal`、`-shm` 文件），重新启动即可自动重新建表和播种。

## Agent 设计与安全边界

1. 后端把当前日期/时间（上海时区）、用户消息、会话历史和工具 JSON Schema 发给 Ollama 的 `/api/chat`。
2. 模型只能调用 `backend/app/toolbox.py` 中定义的工具；工具在服务端做参数校验和数据库读写。
3. `book_classroom` / `cancel_booking` / `cancel_bookings` / `submit_repair` / 图书借阅相关写工具 **只生成待确认操作**并返回 `pendingAction`，由 Android 显示为确认卡片。
4. 用户点击确认后调用 `/api/agent/confirm`；后端原子领取（`claim_action`）该操作并再次校验，然后才写数据库。
5. 待确认操作 20 分钟过期；重复点击、过期、被新操作取代都会返回明确错误。
6. 如果 Ollama 没有响应或模型不存在，后端使用规则解析模式（`agent.py` 中的 `_rule_based`），同样走确认卡片流程。
7. 日期/时间校验：查教室时可以只给日期（“明天有哪些教室可以预约”）；但预约教室时，后端只认用户在最近消息里明确说过的日期和时间。用户只说了教室/日期而没说时间段时，后端会直接追问缺少的日期或时间段，不让小模型自行假设“明天14:00-15:00”。用户在追问后只回复“14:00到15:00”或“301教室”时，后端会把最近几条用户消息中的日期、时间和教室合并起来生成确认卡片；不会把模型自己编造的时间当成用户输入。
8. 确定性校验：如果模型应该生成确认卡片却没有生成，或只查了空闲教室却误称“卡片已准备好”，后端会让模型重试一次工具调用，并用最近一次空闲查询（30 分钟内有效）的日期/时间和候选教室补齐确认卡片，支持“帮我预约1”“第2个”等指代；如果模型把用户明确指定的教室或预约编号换成了别的，后端会撤销错误卡片并按用户指定对象重新校验/重建。没有对应卡片时，“请在下方卡片确认”之类的文字会被移除并换成真实提示。无论哪条路径，都需要用户点击确认卡片后才会写入数据库。
9. 查看/删除预约：“我预约了哪些教室”“我的预约”“预约记录”等查询会由后端直接调用 `list_bookings` 列出进行中的预约（编号、教室、日期时间、用途），不会触发新预定；Agent 中的“删除预约”与“取消预约”同义，有编号时生成取消确认卡片，无编号且有多条时先列出编号询问。如果用户回复“5和6”“#5,#6”或直接说“取消 5 和 6”，后端会识别为批量取消并生成一张“确认取消 N 条预约”的卡片，不会只回复文字。预定/取消卡片一旦生成，旧查询上下文会被清除，避免后续查看操作误触发再次预定。
10. 后勤报修：报修项目由 `list_repair_options` 提供，Agent 会先确认项目、地点，选择“其他”时还必须提供问题描述；信息齐全后调用 `submit_repair` 生成确认卡片，用户确认后才会写入 `repairs` 表。用户说“保修/维修/修理”也按报修处理，支持“勤13-204”这类地点简写；用户在追问后只回复地点或问题描述时，后端会结合最近用户消息继续补全；如果此前模型只以文字询问“确认报修信息”，用户回复“没问题/确认”时会改为生成确认卡片。查询“我的报修记录”会直接调用 `list_repairs`。
11. 当前时间与联网搜索：用户问当前时间、日期或星期时，后端直接调用 `get_current_time` 返回北京时间；`get_current_time` 还会返回明天与未来 7 天的日期/星期，避免模型自行推算星期出错。课表查询由后端解析日期后直接调用 `get_timetable`，不需要时间段（如“我明天有什么课”会返回 12月21日 周一 的课程）。涉及时效性或外部信息时，模型调用 `web_search`，后端访问搜索引擎（中文查询使用 360 搜索，失败时回退到 Bing RSS）并返回标题、链接和摘要。模型被要求在回答中使用 `[标题](URL)` 形式列出可点击来源；不把校园内部数据交给网络搜索。
12. 图书借阅：`search_books` 查询馆藏，`list_library_loans` 查看当前借阅；`borrow_book`、`return_book`、`renew_loan` 只生成待确认操作，后端在 `/api/agent/confirm` 中校验并写入 `loans` 表。馆藏、借阅记录、借书、还书和续借的常见自然语言表达由后端直接识别并走相同工具，避免小模型把“借书”误当成教室预定；借期 14 天，每本最多续借 1 次、延长 7 天，逾期不可续借。

## 测试

```powershell
# 后端
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q

# Android（编译验证）
cd ..
.\gradlew.bat :app:assembleDebug
```

后端测试覆盖：服务/健康状态、教室占用与冲突、预约取消、课表、参数校验、规则模式对话、Agent 预定/取消确认、操作被拒绝后重放（409）、用户指定教室与模型选择不一致时的确定性纠正、教室名称多种写法/错别字场景、最近一次查询上下文补齐卡片、编号选择（“帮我预约1”）、无卡片时的错误提示清理、只给日期的教室列表查询（不需要具体时间段）、预约缺少时间时追问、只回复时间段/教室时从最近用户消息合并生成卡片、Agent 增加/查看/删除预约全流程和查看时不误触发再次预定、一次取消多条预约（数字回复与批量确认卡片）、报修项目/提交/记录与“其他”必填描述、报修同义词“保修”与地点简写、文字确认后生成报修卡片、图书馆藏/借阅/续借/归还全流程与可借复本校验、当前时间/相对日期/明天课表查询、搜索结果解析，以及 Agent 消息的跳转链接（查看预约/查课表/查空闲教室/报修/图书借阅对应目标页面）。

## 已知限制

- 没有登录与用户隔离，所有演示预约共用一个用户；不适合直接暴露到公网。
- 未对接真实教务、学工、教室门禁或一卡通系统；课表/教室/预约均为种子数据。
- 未实现模型流式输出，需等待模型完整回答后一次性返回。
- 小尺寸本地模型（如 3B）偶尔可能漏调用工具或误解日期；可通过切换 7B 模型或调整提示词改善。
- 联网搜索依赖后端所在网络能够访问 360 搜索 / Bing；离线或搜索引擎不可用时会返回明确的失败提示，不会编造搜索结果。
- 手机端不内嵌模型；离线/无后端时无法使用 Agent（但传统页面在有后端时也可仅用规则模式）。
- 系统输入法语言由设备决定，应用无法强制切成中文；需要在系统输入法中添加并选择中文键盘。
- 本地开发使用 HTTP 明文；生产环境需 HTTPS、鉴权、限流和更严格的审计。

更多后端细节、示例请求响应与测试说明见 [backend/README.md](backend/README.md)。
