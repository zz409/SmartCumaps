# Backend · Smart Cumaps Campus Agent

FastAPI + SQLite 后端，为 Android 端提供校园服务接口，并通过本地 Ollama 模型实现工具调用型 Agent。

整体安装和 Android 端运行步骤见 [../README.md](../README.md)；本文件聚焦后端接口、Agent 工具和测试。

## 启动

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

- 默认监听 `0.0.0.0:8000`。
- Swagger：<http://127.0.0.1:8000/docs>。
- 管理端网页：<http://127.0.0.1:8000/admin/>（静态文件在 `backend/admin/`，由 FastAPI 直接托管）。
- 直接使用 uvicorn 也可以：`.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`。
- 第一次请求会读取 `.env`（如果 `python-dotenv` 已安装；否则使用内置的简单解析）。

配置项见 [../README.md](../README.md#配置项backendenv)。默认模型为 `qwen2.5:3b`。

## 目录

```text
backend/
├─ admin/           管理端网页静态资源（index.html / styles.css / app.js / favicon.svg）
├─ web/             学生网页版静态资源（index.html / styles.css / app.js）
├─ app/
│  ├─ main.py       FastAPI 应用与 REST 路由
│  ├─ admin_routes.py 管理端 API（/api/admin/*）
│  ├─ auth_routes.py 注册/登录/me/退出与 require_user 依赖
│  ├─ identity.py   PBKDF2 密码哈希、令牌哈希、请求用户上下文
│  ├─ services_routes.py 失物招领/校园卡/校车/图书馆座位接口
│  ├─ shuttle.py    校车线路与工作日/周末时刻数据
│  ├─ messages_routes.py 一对一私信接口与用户搜索
│  ├─ mail_routes.py 站内校园邮箱接口
│  ├─ agent.py      Ollama 工具调用循环、规则模式、确认执行
│  ├─ toolbox.py    工具 JSON Schema 与执行业务
│  ├─ db.py         SQLite 建表、种子、查询、预约冲突、账号、校园生活服务数据
│  ├─ repair.py     报修项目目录与校验
│  ├─ library.py    馆藏种子、借阅期限和续借规则
│  ├─ search.py     联网搜索（360 搜索 / Bing RSS）
│  ├─ catalog.py    服务列表（工作台宫格）
│  ├─ config.py     环境变量与 .env 加载
│  ├─ models.py     Pydantic 请求模型
│  ├─ timeutil.py   上海时区、日期/时间校验
│  └─ errors.py     BookingError
├─ tests/           pytest（TestClient + 临时数据库 + 强制规则模式）
├─ ollama/          可选 Modelfile（ModelScope GGUF 导入）
├─ requirements.txt
├─ requirements-dev.txt
├─ run.py           python run.py 启动入口
└─ .env.example
```

数据库默认文件为 `backend/data/campus.db`（首次启动自动建表、写入 14 间教室、演示课表、9 个报修项目、10 本馆藏图书、4 条失物招领示例、3 个自习区域共 20 个图书馆座位，并自动补齐 5 个演示账号；另有 `users`、`auth_tokens`、`repairs`、`books`、`loans`、`lost_found_items`、`campus_cards`、`campus_card_transactions`、`seat_areas`、`seats`、`seat_reservations`、`private_messages`、`campus_emails`、`sessions`、`actions` 等表）。旧数据库启动时会自动补建新表，并给 `sessions` 增加 `owner` 列（旧值默认 `me`）。停止后端后删除该文件即可重置演示数据和账号。

## 账号与认证

- 注册/登录返回 `{"token": "...", "expiresAt": "...", "user": {...}}`；后续请求带 `Authorization: Bearer <token>`。
- 账号为 3–20 位字母、数字或下划线（大小写不敏感，保存为小写），密码 6–64 位；昵称可选，默认使用账号名。
- 后端启动时自动确保以下演示账号存在；已存在则跳过，不覆盖已有账号或密码：`student_lin` / `campus123`（林晓）、`student_chen` / `campus123`（陈晨）、`student_zhao` / `campus123`（赵雨）、`teacher_wang` / `teacher123`（王老师）、`club_sports` / `club12345`（体育社团）。
- 密码校验使用 PBKDF2-HMAC-SHA256（16 字节随机盐、160000 次迭代）哈希写入 `users.password_hash`；登录令牌是随机生成的 256 位 token，数据库只保存它的 SHA-256 哈希，有效期 30 天。
- 为满足本地演示让管理端能看到用户登录密码的需求，注册和演示账号会在 `users.initial_password` 额外保存明文初始密码（旧数据库启动时自动加列）。历史账号如果没有对应的初始密码记录，管理端返回的 `password` 为 `null`，页面显示“未记录”，无法从原密码哈希反推出明文。正式环境必须移除这个字段，改用管理员重置密码并只显示一次的流程。
- 需要登录的接口：`/api/bookings`、`/api/repairs`、`/api/library/loans`（含归还/续借）、`/api/agent/chat`、`/api/agent/confirm`，以及失物招领、校园卡、校车、图书馆座位、私信、校园邮箱和用户搜索接口。未登录或令牌失效返回 401。
- `/api/health`、`/api/services`、`/api/classrooms*`、`/api/library/books`、`/api/repair-options`、`/api/timetable*` 是公共/固定演示数据接口，保持可匿名读取。
- 预约的 `requester`、报修的 `reporter`、借阅的 `user`、`sessions.owner` 都按当前登录账号隔离：列表只返回自己的记录，取消预约/归还/续借都会校验 owner；读取/确认另一个账号的 Agent 会话返回 404。
- 旧版数据中的 `me` 不属于任何新账号，仍可由管理端查看并标记为“旧版演示”。
- 管理端 `/api/admin/*` 目前仍没有管理员登录鉴权；管理端页面会显示记录所属账号，但仍只建议在本机或可信网络使用。

认证端点的请求示例：

```http
POST /api/auth/register
Content-Type: application/json

{"username":"xiaoming","displayName":"小明","password":"campus-123"}
```

```http
GET /api/bookings
Authorization: Bearer <token>
```

其他账号端点：`POST /api/auth/login`（`username` + `password`）、`GET /api/auth/me`、`POST /api/auth/logout`（撤销当前 token）。

## REST API

所有业务 JSON 字段使用 camelCase，日期为 `YYYY-MM-DD`，时间为 `HH:MM`（24 小时制，上海时区）。

### `GET /api/health`

```json
{
  "status": "ok",
  "time": "2026-12-19T21:50:11+08:00",
  "ollama": {
    "baseUrl": "http://127.0.0.1:11434",
    "model": "qwen2.5:3b",
    "reachable": true,
    "modelAvailable": true,
    "models": ["qwen2.5:3b"],
    "mode": "model"
  },
  "warning": null
}
```

- `mode: "model"`：模型可用；`mode: "fallback"`：Ollama 不可达、模型缺失或设置了 `CAMPUS_AGENT_FORCE_FALLBACK=1`。
- 应用顶部显示的就是这份状态；未就绪时可点击重试。

### `GET /api/services`

返回工作台服务列表：

```json
{
  "services": [
    {
      "id": "classroom_booking",
      "name": "教室预定",
      "subtitle": "查空闲教室，在线预约",
      "icon": "meeting_room",
      "enabled": true
    }
  ]
}
```

### `GET /api/classrooms/availability?date=YYYY-MM-DD`

省略 `date` 时取今天。返回每间教室在 5 个固定时段是否可预约：

```json
{
  "date": "2026-12-20",
  "weekday": "周日",
  "slots": [
    { "start": "08:00", "end": "09:40" },
    { "start": "10:10", "end": "11:50" }
  ],
  "buildings": ["恕园1号楼", "恕园2号楼", "实验楼"],
  "classrooms": [
    {
      "id": 1,
      "name": "恕园1-101",
      "building": "恕园1号楼",
      "roomNo": "101",
      "capacity": 60,
      "floor": 1,
      "equipment": ["多媒体"],
      "slots": [
        { "start": "08:00", "end": "09:40", "available": true }
      ]
    }
  ]
}
```

`slots` 是时段的简表，`classrooms[].slots` 是对应教室的可用性。当天已经开始的时段会被标记为不可用。

### `GET /api/classrooms`

返回 14 间教室的基础信息（不含时段）。

### `GET /api/bookings`

只返回今天及以后、状态为 `active` 的进行中预约：

```json
{
  "bookings": [
    {
      "id": 1,
      "classroomId": 11,
      "classroomName": "实验楼-301",
      "building": "实验楼",
      "roomNo": "301",
      "date": "2026-12-20",
      "weekday": "周日",
      "startTime": "14:00",
      "endTime": "16:00",
      "purpose": "学习自习",
      "status": "active",
      "createdAt": "2026-12-19T21:51:30+08:00"
    }
  ]
}
```

### `POST /api/bookings`

请求：

```json
{
  "classroomId": 11,
  "date": "2026-12-20",
  "startTime": "14:00",
  "endTime": "16:00",
  "purpose": "学习自习"
}
```

成功返回 `201` 和 `{"booking": {...}}`。

校验规则：
- 日期在今天至未来 30 天内；
- 时间在 `08:00–21:00` 内，结束晚于开始，时长 `30 分钟–4 小时`；
- 教室存在，同一教室同一天时间不重叠；
- 当天已经开始的时段不允许预约；
- 冲突返回 `409`，消息形如“该教室在 14:00–16:00 已被预约，请换个时段或教室”。

### `DELETE /api/bookings/{id}`

取消一条 `active` 预约，返回 `{"booking": {..., "status": "cancelled"}}`。不存在或已取消返回 `404`。

### `GET /api/repair-options`

返回常见报修项目，`requiresDescription` 表示是否必须填写问题描述（“其他”为 `true`）：

```json
{
  "options": [
    {
      "id": "plumbing",
      "label": "水龙头/水管漏水",
      "hint": "水龙头、水管、水表等漏水",
      "requiresDescription": false
    },
    {
      "id": "other",
      "label": "其他",
      "hint": "其他设施问题，请补充问题描述",
      "requiresDescription": true
    }
  ]
}
```

### `GET /api/repairs`

返回报修记录（按时间倒序）：

```json
{
  "repairs": [
    {
      "id": 1,
      "optionId": "plumbing",
      "optionLabel": "水龙头/水管漏水",
      "location": "恕园1号楼101",
      "description": "水龙头一直滴水",
      "reporter": "me",
      "status": "submitted",
      "statusLabel": "已提交",
      "createdAt": "2026-12-20T19:51:13+08:00"
    }
  ]
}
```

### `POST /api/repairs`

传统报修表单使用，直接生成记录：

```json
{
  "optionId": "plumbing",
  "location": "恕园1号楼101",
  "description": "水龙头一直滴水"
}
```

- 返回 `201` 和 `{"repair": {...}}`。
- `optionId` 必须来自 `/api/repair-options`；`optionId=other` 时 `description` 必填。
- Agent 报修走 `submit_repair` 工具 + `/api/agent/confirm`，不直接调用本接口。

### `GET /api/library/books?q=`

返回图书馆藏。`q` 可选，按书名/作者/分类过滤；`availableCopies` 为可借复本数：

```json
{
  "books": [
    {
      "id": 3,
      "title": "三体",
      "author": "刘慈欣",
      "category": "科幻",
      "callNumber": "I247.55/Liu",
      "totalCopies": 3,
      "availableCopies": 3,
      "description": "中国科幻小说代表作。"
    }
  ]
}
```

### `GET /api/library/loans`

返回当前借阅中的记录（按应还日期排序）：

```json
{
  "loans": [
    {
      "id": 1,
      "bookId": 3,
      "bookTitle": "三体",
      "author": "刘慈欣",
      "category": "科幻",
      "borrowedAt": "2026-12-20T20:41:14+08:00",
      "dueDate": "2027-01-03",
      "returnedAt": null,
      "status": "borrowed",
      "statusLabel": "借阅中",
      "renewCount": 0,
      "maxRenewals": 1,
      "canRenew": true,
      "overdue": false
    }
  ]
}
```

### `POST /api/library/loans`

传统图书借阅页借书使用，直接创建借阅记录：

```json
{ "bookId": 3 }
```

- 返回 `201` 和 `{"loan": {...}}`。
- 借期 14 天；同一用户不能重复借同一本书；可借复本为 0 时返回 `409`。
- Agent 借书走 `borrow_book` 工具 + `/api/agent/confirm`，不直接调用本接口。

### `POST /api/library/loans/{id}/renew`

申请续借当前借阅中的图书，返回更新后的 `{"loan": {...}}`。每本图书只能续借 1 次，每次延长 7 天；已续借过、已逾期或已归还返回 `409`。Agent 续借走 `renew_loan` 工具 + 确认卡片。

### `POST /api/library/loans/{id}/return`

归还一本当前借阅中的图书，返回 `{"loan": {..., "status": "returned", "statusLabel": "已归还"}}`；已归还返回 `409`。Agent 归还走 `return_book` 工具 + 确认卡片。

### `GET /api/timetable/week`

返回包含本周（周一到周日）的课表：

```json
{
  "weekStart": "2026-12-14",
  "weekEnd": "2026-12-20",
  "days": [
    {
      "date": "2026-12-14",
      "weekday": "周一",
      "label": "12月14日",
      "courses": [
        {
          "id": 1,
          "weekday": 1,
          "startTime": "08:00",
          "endTime": "09:40",
          "name": "高等数学A",
          "teacher": "王老师",
          "location": "恕园1-101"
        }
      ]
    }
  ]
}
```

`GET /api/timetable?date=YYYY-MM-DD` 返回单日结构（`date`、`weekday`、`label`、`courses`）。

### `POST /api/agent/chat`

请求：

```json
{
  "sessionId": "2f5c...",
  "message": "帮我预约明天14:00到16:00的301教室"
}
```

`sessionId` 可省略，服务端会生成。响应：

```json
{
  "sessionId": "2f5c...",
  "reply": "已为你准备好预定卡片：实验楼-301（实验楼），12月20日 周日 14:00–16:00，用途：学习自习。请在下方卡片中确认，确认后才会提交。",
  "pendingAction": {
    "id": "0d7a2f...",
    "type": "book",
    "title": "确认教室预定",
    "summary": "预定 实验楼-301，12月20日 周日 14:00–16:00，用途：学习自习。",
    "details": {
      "教室": "实验楼-301（实验楼 301）",
      "日期": "12月20日 周日",
      "时间": "14:00–16:00",
      "用途": "学习自习"
    },
    "confirmLabel": "确认预定",
    "cancelLabel": "暂不预定",
    "expiresAt": ""
  },
  "events": [
    { "name": "search_classrooms", "label": "查询空闲教室", "ok": true },
    { "name": "book_classroom", "label": "准备教室预定", "ok": true }
  ],
  "mode": "model",
  "model": "qwen2.5:3b",
  "warning": null,
  "link": null
}
```

- `mode` 为 `"model"` 或 `"fallback"`；`warning` 会说明降级原因。
- `pendingAction` 只在模型调用/规则流程生成待确认操作时出现；取消预约时为 `type: "cancel"`。
- `link` 是可选的前端跳转信息，格式为 `{"label": "前往我的预约", "target": "my_bookings"}`，`target` 可为 `my_bookings`、`classroom_booking`、`timetable`、`repair`、`repair_records`、`library` 或 `library_loans`。有 `pendingAction` 时 `link` 为 `null`；确认成功后 `/api/agent/confirm` 也会返回跳转链接（预约/取消指向 `my_bookings`，报修指向 `repair_records`，图书借阅/归还/续借指向 `library_loans`），Android 在消息下方显示为可点击链接。
- 待确认操作有效期为 **20 分钟**；相同 session 同类型的旧待确认操作会被新操作取代。

### `POST /api/agent/confirm`

请求：

```json
{
  "sessionId": "2f5c...",
  "actionId": "0d7a2f...",
  "approved": true
}
```

响应（成功）：

```json
{
  "sessionId": "2f5c...",
  "actionId": "0d7a2f...",
  "approved": true,
  "status": "confirmed",
  "reply": "预定成功！实验楼-301，12月20日 周日 14:00–16:00，预约编号 #1。可在「我的预约」中查看或取消。",
  "booking": { "...": "同 /api/bookings 的 booking 结构" },
  "bookings": [],
  "repair": null,
  "loan": null,
  "actionType": "book",
  "link": { "label": "前往我的预约", "target": "my_bookings" }
}
```

- 拒绝（`approved: false`）时 `status` 为 `cancelled`，`reply` 说明已取消本次操作，不修改预约；报修被拒绝时说明没有生成记录。
- 确认时若发现时段冲突，返回 HTTP 200、`status: "failed"`，并在 `reply` 中说明，预约不会创建。
- 批量取消（`actionType: "cancel"` 且 payload 中有多个 `bookings`）确认后会一次取消全部记录，在 `bookings` 数组中返回每条取消后的预约，`booking` 仍为第一条记录。
- `type: "repair"` 的确认请求会生成报修记录，返回 `repair` 对象和 `actionType: "repair"`，`link.target` 为 `repair_records`。
- `actionType` 为 `library_borrow` / `library_return` / `library_renew` 的确认请求会分别执行借书、还书或续借，返回 `loan` 对象；成功后 `link.target` 为 `library_loans`。续借仍遵循每本 1 次、延长 7 天、逾期不可续借的规则。
- 重复确认/操作已过期返回 `409`；session 与 action 不匹配返回 `404`。

## 校园生活服务 API

以下接口都要求 `Authorization: Bearer <token>`，数据归属于当前登录账号（校车时刻表为公共静态数据）。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/lost-found` | 失物招领列表（含 `mine` 标记，按未完结优先排序） |
| POST | `/api/lost-found` | 发布寻物/招领；`kind` 为 `lost` 或 `found`，`eventDate` 不能晚于今天 |
| POST | `/api/lost-found/{id}/close` | 发布者把自己的信息标记为已完结；非发布者返回 403 |
| GET | `/api/campus-card` | 当前账号的演示校园卡余额与交易记录；首次访问自动开卡并赠送 100 元演示余额 |
| POST | `/api/campus-card/topup` | 模拟充值，body `{"amount": 50}`，整数 1–500 元 |
| GET | `/api/shuttle/routes` | 两条校车线路、停靠站点、预计时长与工作日/周末时刻 |
| GET | `/api/library/seats/availability?date=YYYY-MM-DD` | 某天各区域、座位与时段是否可预约 |
| GET | `/api/library/seats/reservations` | 当前账号今天及以后的 active 座位预约 |
| POST | `/api/library/seats/reservations` | 预约座位，body `{"seatId","date","startTime","endTime"}` |
| DELETE | `/api/library/seats/reservations/{id}` | 取消自己的座位预约（软取消，`status` 变为 `cancelled`） |

- 图书馆座位有 3 个区域、20 个座位、4 个固定时段：`09:00–11:00`、`13:00–15:00`、`15:00–17:00`、`18:30–20:30`；只允许预约今天起 7 天内且尚未开始的时段。
- 同一座位同一日期时间重叠的 active 预约返回 409；同一账号同一时段也最多只能预约一个座位。取消或已过期的预约不占用名额。
- 校园卡使用整数分存储金额（`balanceCents` / `amountCents`），并同时返回两位小数的 `balance` / `amount` 供展示；这是本地模拟数据，不会发起真实支付。
- 校车时刻由 `app/shuttle.py` 维护，`/api/shuttle/routes` 会根据上海时间的星期自动返回对应的工作日/周末时刻和 `scheduleLabel`。
- 网络故障报修复用现有 `/api/repairs`，新增 option id `network`（“校园网/网络故障”）；管理端报修状态流转、学生端“报修记录”和账号隔离照常生效。

## 私信 API

私信是一对一的账号消息，所有接口都需要 Bearer token，后端始终以当前登录账号作为 `viewer`/`sender`，不接收客户端传入的发送者。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/messages/conversations` | 最近会话列表：对方资料、最后一条私信、未读数、`unreadTotal` |
| GET | `/api/messages/unread-count` | 当前账号的未读私信总数 |
| GET | `/api/messages/with/{username}` | 当前账号与某位同学的完整会话（按发送顺序） |
| POST | `/api/messages/with/{username}` | 发送私信，body `{"content": "..."}`，1–500 字 |
| POST | `/api/messages/with/{username}/read` | 把对方发给当前账号的未读私信标为已读，返回 `{"marked": n}` |
| GET | `/api/users/search?q=` | 按账号/昵称搜索其他账号（不返回当前账号，最多 20 条） |

- 会话由发送者和接收者唯一确定，消息记录在 `private_messages`；`/api/messages/with/{username}` 只查询 `sender`、`recipient` 恰为当前账号与对方的记录，不能读取第三人的私信。
- 每条消息返回 `id`、`sender`、`recipient`、`content`、`createdAt`、`readAt` 和以当前账号视角计算的 `mine`；`readAt` 为空表示对方尚未打开该会话。打开会话后客户端调用 `POST .../read`，发送者下一次拉取会看到已读状态。
- 不能给自己发私信（400）、不能给不存在的账号发消息（404）、空白内容和超过 500 字的请求会被拒绝；用户搜索只返回公开的 id、账号、昵称和创建时间。
- Android `MessagesSheet` 在聊天页每约 4 秒轮询一次新消息与会话；未读总数在会话列表/刷新时更新。当前没有 WebSocket 或系统级推送，也没有图片/文件、撤回、群聊和拉黑。
- 管理端没有展示私信内容，保持一对一的私密性。

## 校园邮箱 API

校园邮箱是站内账号之间的一对一邮箱，不连接 SMTP，也不会向真实互联网邮箱发送邮件。所有接口都需要 Bearer token，发送者/收件人由当前登录账号决定。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/mail` | 当前账号邮箱：`inbox`、`sent`、`unread`；首次打开会给该账号插入一封来自 `mailbot` 的欢迎邮件 |
| GET | `/api/mail/unread-count` | 当前账号未读邮件数 |
| POST | `/api/mail` | 发送邮件，body `{"to","subject","body"}`；`to` 可为账号或 `账号@campus.local` |
| GET | `/api/mail/{id}` | 查看邮件详情；若当前账号是收件人且未读，同时设置 `read_at`，返回 `isRead`/`readAt` |
| POST | `/api/mail/{id}/delete` | 从当前账号的收件箱或已发送中删除（写入对应的 `recipient_deleted` / `sender_deleted` 标记） |

- 邮件保存在 `campus_emails`；每条邮件包含发件人/收件人的公开账号信息、主题、正文、创建时间、已读时间和以当前账号视角计算的 `sentByMe`。
- 发件人和收件人都可以读详情并删除自己的副本；其他账号访问详情/删除返回 404。删除一方不影响另一方的文件夹。
- 收件人地址：不带 `@` 的账号自动补全为 `<账号>@campus.local`；带 `@` 时只接受 `@campus.local` 域。收件人必须是已注册账号。
- 主题 1–120 字、正文 1–3000 字；`mailbot` 与 `campus_notice` 为系统保留账号名，不能被注册。
- `GET /api/mail/{id}` 的“打开即已读”行为用于收件人；发件人查看已发送邮件可看到收件人的 `readAt` 状态（“对方已读 / 对方未读”）。
- Android 邮箱支持收件箱/已发送、未读计数、写邮件（可查找同学）、详情、回复、删除；当前没有附件、草稿箱、抄送/密送、回收站或系统推送。

## 学生网页版

- 启动后端后访问 `/web/`；静态文件由 `main.py` 的 `app.mount("/web", StaticFiles(..., html=True))` 提供，不需要安装或额外构建。页面只引用本地 `styles.css` / `app.js`，不依赖外部 CDN。
- 浏览器直接调用现有 REST API，登录令牌保存在 `localStorage` 并作为 `Authorization: Bearer <token>` 发送；所有账号隔离、错误处理与 Android 端一致。演示账号按钮只是填入本 README 中的演示账号。
- 已覆盖工作台（搜索服务、未读徽标）、教室预定/我的预约/我的课表、图书借阅、一卡通、校车、失物招领、图书馆座位、后勤报修/网络报修、消息、校园邮箱、智能助手和“我的”退出登录；桌面端是侧边导航，窄屏自动切换为底部导航，消息/邮箱为双栏布局（手机宽度下为列表/详情切换）。
- 网页版智能助手直接调用现有 `POST /api/agent/chat` 与 `POST /api/agent/confirm`：支持多轮会话、工具事件标签、可点击来源链接、待确认操作（确认/取消/处理中/成功/失败）和结果跳转；浏览器会话编号保存在前端状态中，刷新页面或点击“新对话”后开始新会话。该页面也不支持修改后端服务器地址。
- 后端路由与静态文件测试见 `tests/test_api.py::test_user_web_portal_is_served`；另用 headless Edge 对登录、各服务面板和网页版 Agent 做过真实浏览器冒烟验证。

## 管理端 API 与网页

管理端是 `backend/admin/` 下的独立单页应用，页面地址为 `/admin/`。它直接调用 `app/admin_routes.py` 中的管理端 API，数据与 Android 端共用同一个 SQLite 数据库。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/admin/accounts` | 全部已注册账户：编号、账号、昵称、站内邮箱、注册时间和预约/报修/借阅/私信/邮件数量 |
| GET | `/api/admin/bookings` | 全部教室预约（包括已取消和历史记录） |
| POST | `/api/admin/bookings/{id}/cancel` | 管理员取消一条进行中的预约 |
| GET | `/api/admin/repairs` | 全部报修记录 |
| PATCH | `/api/admin/repairs/{id}` | 更新报修状态：`submitted` / `in_progress` / `completed` / `cancelled` |
| GET | `/api/admin/loans` | 全部借阅记录（包括已归还） |
| POST | `/api/admin/loans/{id}/return` | 管理员代归还，可借复本数恢复 |
| POST | `/api/admin/loans/{id}/renew` | 管理员代续借；沿用每本 1 次、每次 7 天、逾期不可续借的规则 |
| GET / POST | `/api/admin/books` | 查看馆藏 / 新增图书 |
| PUT / DELETE | `/api/admin/books/{id}` | 编辑馆藏信息与复本数 / 删除没有借阅记录的图书 |

- 管理端可以新增/编辑图书、把总复本数调为 0 下架；总复本数不能低于当前在借数量；有借阅历史的图书不能删除。
- `/api/admin/accounts` 按 id 倒序返回所有 `users` 账户，其中 `password` 为 `initial_password` 记录的初始登录密码（历史账号未记录时为 `null`）；`bookingCount`、`repairCount`、`loanCount`、`messageCount`、`emailCount` 为关联记录总数（包含历史记录）。接口不返回 `password_hash` 或登录令牌；当前页面仅支持只读查看与搜索。管理端没有鉴权，因此明文初始密码只适合本机演示环境。
- 报修状态标签：`submitted` → 已提交，`in_progress` → 处理中，`completed` → 已完成，`cancelled` → 已取消。Android 端直接读取 `statusLabel`，所以管理端更新后学生端会同步显示。
- 管理端网页包括五个视图：总览、教室预约、后勤报修、图书借阅（借阅记录 / 馆藏图书两个标签）、账户，支持状态筛选、搜索、确认弹窗、操作提示和手机宽度适配。
- 管理端没有额外构建步骤，也不依赖外部 CDN。当前没有管理员登录鉴权，默认只适合本机或可信网络使用。

## Agent 工具

工具在 `app/toolbox.py` 定义 JSON Schema 并执行，`app/agent.py` 负责与 Ollama 的循环。

| 工具 | 作用 |
| --- | --- |
| `search_classrooms` | 按日期、起止时间、可选楼名/人数查空闲教室（最多返回 8 间） |
| `list_day_classrooms` | 只按日期查询当天可预约的教室；不需要起止时间，返回每间教室的空闲固定时段（只列出至少有一个空闲时段的教室） |
| `get_timetable` | 查某天课表，或 `whole_week=true` 查整周 |
| `get_current_time` | 查询当前北京时间、日期和星期 |
| `web_search` | 联网搜索（news/weather/实时外部信息），返回标题、链接和摘要 |
| `list_bookings` | 列进行中的预约及编号 |
| `book_classroom` | 校验空闲后生成待确认的预定操作（写入 `actions`） |
| `cancel_booking` | 校验预约后生成待确认的取消操作 |
| `cancel_bookings` | 当用户一次给出多个预约编号（如“5和6”“#5,#6”）或明确要多条取消时，生成一张批量取消确认卡片 |
| `list_repair_options` | 返回常见报修项目 |
| `submit_repair` | 校验报修项目、地点和“其他”描述后生成待确认操作 |
| `list_repairs` | 查看报修记录 |
| `search_books` | 按书名/作者/分类查询馆藏图书及可借复本 |
| `list_library_loans` | 查看当前借阅中的图书、应还日期和是否可续借 |
| `borrow_book` | 校验图书与可借复本后生成待确认借阅操作 |
| `return_book` | 校验当前借阅后生成待确认归还操作 |
| `renew_loan` | 校验续借资格后生成待确认续借操作（每本 1 次，延长 7 天） |

- 模型永远不能直接操作 SQLite：只能调用工具；工具内部再做校验。
- `book_classroom`、`cancel_booking`、`cancel_bookings`、`submit_repair`、`borrow_book`、`return_book`、`renew_loan` 仅创建 pending action；`/api/agent/confirm` 才真正执行。
- `search_books` / `list_library_loans` 是只读工具；借阅工具校验图书可借复本、重复借阅、续借次数和逾期状态。
- 系统提示词由后端拼入当前上海时间、日期和工具使用规则，要求模型把“明天/周三”等换算成具体日期。
- 每次请求最多 8 轮模型调用；工具调用过程返回给 Android 用于显示 chip。
- 规则模式（`_rule_based`）直接解析常见中文表达：日期、时间段、教室编号、查课表、查看/取消（删除）预约、报修项目和报修记录；它和模型流程共用相同的工具与确认卡片。
- 图书借阅的常见查询和命令也由后端直接识别并走相同工具：查馆藏、搜图书、看当前借阅、借书、还书、续借；查询只读信息，写操作生成确认卡片，不依赖小模型记忆规则。
- 联网搜索通过 `app/search.py` 实现：中文查询先用 360 搜索，失败或无结果时回退到 Bing RSS；英文查询先用 Bing，再回退 360。搜索在工具线程中执行，不阻塞确认请求。回答中的来源链接由 Android 渲染为可点击链接。
- 当前时间、日期、星期查询由后端的 `get_current_time` 工具直接回答，不依赖训练记忆；该工具同时返回明天和未来 7 天的日期/星期。课表查询由后端解析日期后直接调用 `get_timetable`，不要求时间段，避免模型追问时间或把星期算错。联网搜索依赖后端主机能够访问搜索引擎；若全部失败会返回“联网搜索暂时不可用”的错误。

### 确定性校验与调试

- 如果模型在用户明确要求预约/取消时没有调用 `book_classroom` / `cancel_booking`，后端会运行规则流程补齐确认卡片（响应 `warning` 会提示“已自动补全确认卡片”）。
- 预约时，后端只把用户在自己消息里明确说出的日期/时间视为已知（不采用模型自行假设的时间）。用户只给教室或日期、缺少时间段时，会在调用模型前直接追问缺少的信息；用户随后只回复“14:00到15:00”或“301教室”时，会用最近两条用户消息合并出日期/时间/教室并生成确认卡片。
- 用户只给日期、没有给具体时间段（例如“明天有哪些教室可以预约”“明天有哪些空教室”）时，Agent 调用 `list_day_classrooms` 直接列出当天可预约的教室，不会继续追问时间段。模型模式下这类明确的日期查询由后端直接走工具并返回列表，避免小模型错误地要求时间段；规则模式也有同样的处理分支。
- 每次成功的 `search_classrooms` 调用会在会话里保存最近一次查询（日期、起止时间、候选教室，30 分钟内有效）。如果模型随后只说“在下方卡片确认”却没有调用 `book_classroom`，或用户用“帮我预约1”“第2个”来选择候选，后端会用这份上下文直接准备确认卡片。日期级查询（`list_day_classrooms`）会清除这份时间段上下文，避免之后误用旧时间段。
- Agent 报修流程由后端确定性地补全：报修项目、地点和“其他”描述会从当前或最近几条用户消息中提取，信息齐全后调用 `submit_repair` 生成确认卡片；缺少信息时先追问，用户只回复地点或问题描述时继续补全。“保修/维修/修理”均按报修处理，“勤13-204”等地点简写可识别；如果此前模型只以文字请求“确认报修信息”，用户回复“没问题/确认”时会改为生成确认卡片。确认后才写入 `repairs` 表，并返回 `repair` 记录和“查看报修记录”链接。报修项目与记录的查询也会直接走工具，不触发教室预定。
- 图书借阅：后端解析“图书馆有哪些书”“有没有《三体》”“我借了哪些书”“我想借《三体》”“还《三体》”“续借《三体》”“申请延长还书时间”等表达，直接调用对应工具；借书、还书、续借生成确认卡片，确认后才修改 `loans` 表。每本 1 次续借、逾期不可续借、借期 14 天等规则在工具和数据库校验中强制执行。
- “我预约了哪些教室”“我的预约”“预约记录”等查看请求由后端直接调用 `list_bookings` 输出，不会经过预定工具；因此在已有空闲查询上下文或有已确认预约时也不会再次尝试预定。“删除预约”与“取消预约”同义：带编号时直接生成取消确认卡片，多条未指定编号时先列出让用户选。如果上一条助手消息正在询问预约编号，用户回复“5和6”或“#5,#6”会被识别为批量取消并生成一张确认卡片；显式说“取消 5 和 6”也会走同样的批量流程。
- 成功生成预定/取消卡片或确认卡片时，会清除该会话的查询上下文，防止后续“我预约了哪些教室”之类的请求误用旧时段再预定。
- 如果模型生成的预定教室与用户消息中明确指定的教室不一致，后端会撤销错误操作，按用户指定的教室重新校验后重建卡片；若指定教室不可用，则返回文字说明和候选，不替换成别的教室。取消预约时也会校验用户写出的预约编号。
- 教室名称支持 `恕园1-101`、`恕园1号楼101`、`恕园1号楼 101`、`恕园1101` 等写法；只有房间号（如 `101教室`）仍在多间教室之间歧义。
- 模型如果提到卡片但后端没有生成任何待确认操作，会在返回给手机之前移除这类错误提示，改为说明尚未生成卡片。
- 上述兜底不会跳过用户确认，任何写操作仍然只能通过 `/api/agent/confirm` 完成。
- 手动排查模型调用：`python scripts/smoke_agent.py "帮我预约明天14:00到16:00的301教室"`（会打印健康状态和完整响应）。

### Ollama 调用

- 使用原生 `/api/chat`（非流式），带 `tools`、`options.temperature=0.1`、`num_ctx=8192`。
- 健康检查使用 `GET /api/tags`，2 秒超时；模型名匹配支持 `model` 与 `model:latest`。
- 模型工具调用的 arguments 支持对象或 JSON 字符串两种返回；最多 8 轮，之后给固定回复避免循环。
- 如需调试模型原始响应，可查看 uvicorn 日志。

## 测试

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

- `tests/conftest.py` 使用临时数据库、连接不可达的 Ollama 地址并设置 `CAMPUS_AGENT_FORCE_FALLBACK=1`，因此测试不依赖模型。
- 覆盖：账号注册/登录/me/退出/重复账号/参数校验，未登录 401，不同账号的预约/报修/借阅和 Agent 会话隔离；健康/服务、空闲查询、预约、冲突 409、取消、课表、参数错误、规则模式课表/预定/取消全流程、确认拒绝、重复确认 409、指定教室不一致时的确定性纠正、教室名称多种写法、查询上下文补齐卡片、编号指代、错别字房间名、错误卡片提示清理、只给日期的教室列表查询（不需要时间段）、预约缺少时间时追问、只回复时间段/教室时从最近用户消息合并生成卡片、Agent 增加/查看/删除预约全流程和查看时不误触发再次预定、一次取消多条预约（数字回复与批量确认卡片）、报修项目/提交/记录与“其他”必填描述、报修同义词“保修”与地点简写、文字确认后生成报修卡片、图书馆藏/搜索/借阅/可借复本/续借 1 次/逾期规则/归还与 Agent 借书-续借-还书全流程、当前时间/相对日期/明天课表查询、搜索工具路由与搜索结果解析、管理端 HTML 页面 / 全部预约与取消 / 报修状态流转 / 借阅续借归还 / 图书新增编辑删除与复本约束，以及 Agent 消息的跳转链接。

- 校园生活服务接口覆盖：失物招领示例数据/发布/关闭权限/未来日期校验，校园卡初始余额/模拟充值/金额校验，校车线路与工作日/周末时刻，图书馆座位可用性/预约冲突/同一时段限制/取消释放，网络故障报修分类，以及新接口未登录 401。

- 私信接口覆盖：用户搜索与排除自己、发送/回复、会话最后一条消息与未读数、标记已读、重复标记、自我保护（不能发给自己）、不存在用户 404、空/超长内容校验和未登录 401。

- 校园邮箱接口覆盖：欢迎邮件与已读状态、收件箱/已发送、发送/回复、收件人格式与站内域校验、空/超长内容、发件人与收件人各自的删除、第三人访问 404、保留账号名注册被拒绝以及未登录 401。

- 管理端账户接口覆盖：列出全部注册账户与 5 个演示账号、按 id 倒序、昵称/邮箱/时间及五个使用量字段、演示账号和注册账户的初始密码字段与实际密码一致、不泄露密码哈希或令牌，以及演示账号可直接登录。

- 学生网页版静态资源覆盖：`/web/` 返回登录页 HTML，`/web/app.js` 与 `/web/styles.css` 可访问，根接口包含 `web: "/web/"`；浏览器端另做了登录、工作台、预约/课表/图书/一卡通/校车/失物招领/座位/报修、消息、邮箱、智能助手多轮对话与待确认操作、我的和退出登录的交互冒烟验证。

## 重置数据和账号

- 删除 `backend/data/campus.db`（以及 `campus.db-wal`、`campus.db-shm`）后重启后端即可重新播种，同时清空所有账号与登录令牌，并重新生成 5 个演示账号。
- 账号、密码哈希和登录令牌分别在 `users` 与 `auth_tokens` 表；退出登录只撤销当前 token。旧版 `me` 数据不归属任何新账号。
- 管理端 `/api/admin/*` 还没有管理员鉴权；后续接入管理员账号时应在管理端路由中加入角色/权限校验与操作审计。
- 待确认操作保存在 `actions` 表；确认、拒绝、失败、过期或取代都会更新状态，历史记录保留。

## 生产化建议

- 为管理端增加管理员认证/授权与操作审计；为账号登录增加找回密码、验证码、登录设备管理和防暴力破解；
- 为 HTTP 增加限流、日志脱敏和输入长度限制；
- 对接真实教务/课表/教室系统，替换种子数据；
- 生产环境启用 HTTPS、收紧 CORS 白名单、安全存储移动端令牌并加入限流与审计；
- 若需要手机离线推理，应改为在 Android 端集成 llama.cpp/MediaPipe 等运行时（当前采用 Ollama 服务方案）。
