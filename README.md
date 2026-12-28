# Smart Cumaps · 校园服务 Agent

一个使用 **Kotlin + Jetpack Compose** 开发的 Android 校园服务应用，后端为 **Python FastAPI + SQLite**，并接入**本地 Ollama 模型**完成工具调用。打开 Android 客户端后先注册/登录账号，进入后底部有五个主页面：

- **服务（工作台）**：传统的点击式校园服务大厅，视觉参考杭州师范大学工作台的绿色风格。
- **消息**：账号之间的站内一对一私信；可按账号/昵称搜索同学、查看最近会话并进入聊天页。
- **邮箱**：站内校园邮箱；包含收件箱/已发送、写邮件、邮件详情、回复和删除。
- **智能助手**：自然语言 Agent 聊天页，可以查课表、查空闲教室、预约/查看/删除（取消）教室预约、提交后勤报修、借书/还书/续借，也可以查询当前时间、联网搜索。
- **我的**：查看当前账号资料、校园邮箱和注册时间，快捷进入消息/邮箱，修改服务器设置，以及退出登录。

此外还提供两个网页入口：**学生网页版**（`/web/`）供普通用户登录并使用校园服务；独立的**管理端网页**（`/admin/`）供管理员处理教室预约、报修进度和图书借阅，并查看全部注册账户。两者都无需构建，随 FastAPI 后端一起启动。

账号只要求用户名、密码和可选的昵称；登录后，教室预约、报修记录、借阅记录和智能助手会话都按账号隔离。

> 这是课程/演示项目。教室、课表、预约数据都是本地模拟数据，应用与杭州师范大学官方无关。
> “本地模型”指运行在电脑（或局域网内另一台机器）上的 Ollama，不是手机端离线推理。

| 工作台 | 智能助手 | 确认卡片 |
| --- | --- | --- |
| ![工作台](docs/screenshots/service-hall.png) | ![智能助手](docs/screenshots/agent-chat.png) | ![确认卡片](docs/screenshots/agent-confirm.png) |

| 账号登录 | 设置与账号 |
| --- | --- |
| ![账号登录](docs/screenshots/account-login.png) | ![设置与账号](docs/screenshots/account-settings.png) |

| 失物招领 | 校园一卡通 | 校车查询 |
| --- | --- | --- |
| ![失物招领](docs/screenshots/lost-found.png) | ![校园一卡通](docs/screenshots/campus-card.png) | ![校车查询](docs/screenshots/shuttle.png) |

| 图书馆座位 | 网络故障报修 |
| --- | --- |
| ![图书馆座位](docs/screenshots/library-seat.png) | ![网络故障报修](docs/screenshots/network-repair.png) |

| 私信会话 | 最近会话 | 从失物招领发起私信 |
| --- | --- | --- |
| ![私信会话](docs/screenshots/messages-chat.png) | ![最近会话](docs/screenshots/messages-list.png) | ![从失物招领发起私信](docs/screenshots/messages-lostfound.png) |

| 校园邮箱 · 收件箱 | 邮件详情 | 写邮件 |
| --- | --- | --- |
| ![校园邮箱收件箱](docs/screenshots/mail-inbox.png) | ![邮件详情](docs/screenshots/mail-detail.png) | ![写邮件](docs/screenshots/mail-compose.png) |

| 教室预定 | 我的预约 | 我的课表 |
| --- | --- | --- |
| ![教室预定](docs/screenshots/booking-sheet.png) | ![我的预约](docs/screenshots/bookings-sheet.png) | ![我的课表](docs/screenshots/timetable-sheet.png) |

| 管理总览 | 教室预约管理 | 后勤报修管理 |
| --- | --- | --- |
| ![管理总览](docs/screenshots/admin-overview.png) | ![教室预约管理](docs/screenshots/admin-bookings.png) | ![后勤报修管理](docs/screenshots/admin-repairs.png) |

| 图书借阅管理 | 馆藏图书管理 |
| --- | --- |
| ![图书借阅管理](docs/screenshots/admin-library.png) | ![馆藏图书管理](docs/screenshots/admin-books.png) |

| 学生网页版 · 登录 | 学生网页版 · 工作台 | 学生网页版 · 教室预定 |
| --- | --- | --- |
| ![学生网页版登录](docs/screenshots/web-login.png) | ![学生网页版工作台](docs/screenshots/web-home.png) | ![学生网页版教室预定](docs/screenshots/web-classroom.png) |

| 学生网页版 · 消息 | 学生网页版 · 邮箱详情 | 手机宽度适配 |
| --- | --- | --- |
| ![学生网页版消息](docs/screenshots/web-messages.png) | ![学生网页版邮箱详情](docs/screenshots/web-mail-detail.png) | ![学生网页版手机宽度](docs/screenshots/web-mobile-home.png) |

| 学生网页版 · 智能助手 | 待确认操作卡片 | 网页版 · 手机宽度 |
| --- | --- | --- |
| ![学生网页版智能助手](docs/screenshots/web-agent.png) | ![学生网页版待确认操作](docs/screenshots/web-agent-pending.png) | ![学生网页版手机宽度智能助手](docs/screenshots/web-agent-mobile.png) |

## 已实现功能

### 账号登录（Android）

- 启动页提供 **登录 / 注册** 切换：账号为 3–20 位字母、数字或下划线，密码至少 6 位，可填写昵称；注册成功后自动登录。
- 登录令牌保存在本机，重新打开 app 会自动验证并进入；登录状态失效时会退回登录页并提示。
- 登录页可打开“服务器与连接”设置，修改后端地址；在已登录状态下修改服务器地址会退出当前账号。
- 登录后工作台会显示昵称问候；底部“我的”页面展示账号资料并提供退出登录，右上角设置里也可以看到当前账号并退出登录。
- 账号数据隔离：预约、报修、借阅只显示当前账号的记录，也不能取消/归还/续借他人的记录；智能助手会话与待确认操作同样按账号隔离。
- 密码校验使用 PBKDF2-HMAC-SHA256 哈希，登录令牌也只保存 SHA-256 哈希；但为了让本地演示的管理端能看到登录密码，账号注册时会把明文初始密码额外记录在 `users.initial_password`（历史账号没有记录，会显示“未记录”）。正式环境必须移除这个字段。

### 演示账号

后端首次启动会自动创建以下 5 个演示账号（已存在时跳过，不会覆盖已有账号），可以直接用来登录体验私信、邮箱和“我的”页面：

| 账号 | 昵称 | 密码 |
| --- | --- | --- |
| `student_lin` | 林晓 | `campus123` |
| `student_chen` | 陈晨 | `campus123` |
| `student_zhao` | 赵雨 | `campus123` |
| `teacher_wang` | 王老师 | `teacher123` |
| `club_sports` | 体育社团 | `club12345` |

> 以上仅为本地课程演示账号，请不要在公网环境使用这些密码。管理端“账户”页会显示它们的初始密码。

### 管理端（网页）

启动后端后访问 <http://127.0.0.1:8000/admin/>。管理端是独立的响应式网页，不依赖额外的前端构建工具。

- **管理总览**：进行中预约、待处理报修、借阅中图书、馆藏总量四个指标；待处理报修列表、借阅提醒、近期教室预约和报修状态分布图。
- **教室预约管理**：查看所有预约（含历史、已取消），按状态筛选和搜索；可以取消进行中的预约，取消后该时段立即重新开放。
- **后勤报修管理**：按状态筛选和搜索；待处理报修可以“开始处理”，处理中可以“完成处理”或“取消报修”，已完成/已取消的记录也支持重新处理或恢复待处理。状态变化会同步到 Android 端。
- **图书借阅管理**：查看全部借阅记录（含已归还），搜索书名/作者/编号；管理员可以代为续借（仍遵循每本 1 次、逾期不可续借）或归还。
- **馆藏图书管理**：新增图书、编辑图书信息、调整总复本数、删除没有借阅记录的图书；有借阅历史的图书可以调到 0 复本下架，但不能直接删除。
- **账户管理**：新增“账户”导航，列出所有注册账户的编号、昵称/账号、**登录密码（初始密码）**、站内邮箱、注册时间、使用情况统计和状态，支持按账号、昵称或邮箱搜索；不展示密码哈希或登录令牌。界面见 [admin-accounts.png](docs/screenshots/admin-accounts.png)。
- 为满足本地演示需要，注册时和 5 个演示账号会把初始密码额外记录在 `users.initial_password`，管理端账户页直接显示该字段；如果账号是开启“记录初始密码”之前的历史账号，则页面显示“未记录”，因为原有的 PBKDF2 密码哈希无法还原出明文密码。**该明文记录仅适用于本机演示，正式环境应移除，改用重置密码流程。**
- 页面支持搜索、状态筛选、确认弹窗、操作提示、空状态和手机宽度适配。
- 管理端会显示记录的所属账号（旧数据标记为“旧版演示”）。管理端网页目前仍未接入管理员登录鉴权，适合本机或可信网络；部署公网前请加管理员认证和权限控制。

### 学生网页版

启动后端后访问 <http://127.0.0.1:8000/web/>。学生网页版是 `backend/web/` 下的独立响应式单页应用，不需要安装 Android 应用或额外构建工具，与 Android 端共用同一套账号和数据。

- **登录 / 注册 / 演示账号**：支持登录、注册和 5 个演示账号一键填入；登录令牌保存在浏览器 `localStorage`，退出登录会调用注销接口并清除本地令牌。
- **工作台**：登录后展示问候、未读消息/邮件徽标、可搜索的服务宫格和快捷入口；服务列表来自同一个 `/api/services`。
- **校园服务**：教室预定与我的预约、我的课表、图书借阅/归还/续借、校园一卡通余额与模拟充值、校车查询、失物招领发布/筛选/完结、图书馆座位预约/取消、后勤报修/网络故障报修都已接入网页端。
- **消息 / 校园邮箱**：消息支持会话列表、账号/昵称搜索、打开会话、标记已读和发送消息；邮箱支持收件箱/已发送、写邮件、查找同学、查看详情、回复和删除。
- **智能助手**：新增独立的“智能助手”页面，支持多轮对话、建议问题、工具事件标签、来源链接、确认/取消/处理中/成功/失败状态的待确认卡片，以及确认结果里的服务跳转按钮（例如“前往我的预约”）；可点击“新对话”重新开始。模型不可用时会显示后端规则模式的结果。
- **我的**：展示账号资料和校园邮箱，可退出登录；桌面端使用左侧导航，窄屏使用底部导航，页面布局会在手机宽度下自动适配。
- 学生网页版目前聚焦于校园服务、消息、邮箱、智能助手和“我的”，暂不支持修改后端服务器地址。界面见 [web-login.png](docs/screenshots/web-login.png)、[web-home.png](docs/screenshots/web-home.png)、[web-classroom.png](docs/screenshots/web-classroom.png)、[web-messages.png](docs/screenshots/web-messages.png)、[web-mail-detail.png](docs/screenshots/web-mail-detail.png)、[web-agent.png](docs/screenshots/web-agent.png)、[web-agent-pending.png](docs/screenshots/web-agent-pending.png)、[web-agent-mobile.png](docs/screenshots/web-agent-mobile.png) 和 [web-mobile-home.png](docs/screenshots/web-mobile-home.png)。

### 底部导航与独立页面

- 登录后主界面底部是五个页签：**服务 / 消息 / 邮箱 / 助手 / 我的**，点击即可切换；原来的工作台和智能助手仍分别是“服务”和“助手”页。
- **消息** 是独立的私信页面：顶部是页面标题、搜索和刷新，下面是最近会话列表；点进会话进入全屏聊天页，返回按钮和系统返回键回到会话列表，再按系统返回回到服务页。
- **邮箱** 是独立的校园邮箱页面：收件箱 / 已发送切换、写邮件、邮件详情都在页面内完成；聊天页和邮件详情页会收起底部导航，返回列表后恢复。
- **我的** 是账号页面：展示昵称、账号、账号编号、校园邮箱、注册时间和“已登录”状态，提供消息/邮箱快捷入口、“服务器与连接”设置以及带确认弹窗的“退出登录”；确认退出会清除本机登录状态并注销当前令牌。界面见 [profile.png](docs/screenshots/profile.png) 和 [profile-logout.png](docs/screenshots/profile-logout.png)。
- 从工作台点击“私信”或“校园邮箱”、从失物招领点击“私信发布者”，都会直接切到对应页面；页面里的输入框获得焦点弹出键盘时，底部导航自动隐藏，避免遮挡输入区域。
- 界面见 [messages-list.png](docs/screenshots/messages-list.png)、[messages-chat.png](docs/screenshots/messages-chat.png)、[mail-inbox.png](docs/screenshots/mail-inbox.png) 和 [mail-detail.png](docs/screenshots/mail-detail.png)。

### 工作台（传统点击操作）
- 顶部学校标题、搜索框（按名称/简介过滤服务）、快捷入口和服务宫格。
- **教室预定**：按未来 7 天、楼栋筛选教室；展示每间教室 5 个固定时段的空闲状态；选择时段后填写用途并确认；成功后自动刷新占用状态。弹层内还新增了“我的预约”标签，可直接查看并取消进行中的教室预约。
- **我的预约**：查看进行中的预约，确认后取消；空状态可跳转教室预定。
- **我的课表**：按周展示周一至周日课程，切换日期查看当天课程。
- **后勤报修**：提供水龙头/水管漏水、电灯/电路故障、空调故障、门窗/门锁损坏、桌椅/家具损坏、卫生间堵塞/漏水、墙面/地面破损、校园网/网络故障和其他共 9 个选项；填写报修地点（“其他”需填写问题描述）后提交，立即生成报修记录，可在同一弹层的“报修记录”标签查看。界面见 [repair-sheet.png](docs/screenshots/repair-sheet.png)。
- **图书借阅**：同一弹层包含“馆藏图书”和“我的借阅”两个标签。可按书名/作者/分类搜索 10 本馆藏并查看可借复本数；点击“借阅”生成借阅记录，借期 14 天；在“我的借阅”中查看应还日期、申请续借（每本仅 1 次，延长 7 天，逾期不可续借）或归还。界面见 [library-sheet.png](docs/screenshots/library-sheet.png) 和 [library-loans.png](docs/screenshots/library-loans.png)。
- 失物招领、校园一卡通、校车查询、图书馆座位、网络故障报修 5 个入口已落地，见下方“校园生活服务”；“私信”和“校园邮箱”也可从工作台进入独立页面；学工、教务、水电费充值、活动管理、公寓管理仍保留为“暂未接入”的占位服务。
- 右上角设置可修改后端地址；顶部状态条显示服务端/模型状态，并可点击重试。

### 校园生活服务

以下服务都从工作台进入，使用当前登录账号的 Bearer 令牌，展示数据也会按账号隔离。

- **失物招领**：浏览全部寻物/招领信息，可按“寻物启事 / 招领启事 / 我的发布”筛选；可以发布寻物或招领信息（物品名称、分类、地点、日期、描述、联系方式），发布者可以把自己的信息标记为已完结。系统自带 4 条校园服务站示例信息。界面见 [lost-found.png](docs/screenshots/lost-found.png)。
- **校园一卡通**：查看校园卡持有人、卡号、可用余额和交易记录；支持 20 / 50 / 100 元三档“模拟充值”并实时更新余额与流水。新账号自动获得演示卡和 100 元演示余额；页面会明确说明不会产生真实扣款。界面见 [campus-card.png](docs/screenshots/campus-card.png)。
- **校车查询**：查看两条校区班车线路（仓前校区 ⇄ 下沙校区、仓前校区 ⇄ 玉皇山校区）的停靠站点、预计时长和发车时刻；自动区分工作日/周末时刻，并标出下一班车。界面见 [shuttle.png](docs/screenshots/shuttle.png)。
- **图书馆座位**：可选未来 7 天、4 个固定时段，在 3 个自习区（二楼静音自习区、三楼研讨区、四楼靠窗区）的 20 个座位中预约；显示座位设施和当前时段是否可约，并自动默认到下一个还有空位的时段；遇到已被预约/同一时段重复预约会给出明确提示。支持查看并取消自己的预约。界面见 [library-seat.png](docs/screenshots/library-seat.png)。
- **网络故障报修**：新增“校园网/网络故障”报修项目，进入后默认选中该项目；提交后复用后勤报修流程进入“报修记录”，管理端也能看到并更新处理状态。界面见 [network-repair.png](docs/screenshots/network-repair.png)。

### 私信

- 工作台“私信”入口与底部“消息”页签打开同一个独立的**消息页面**：可按账号或昵称搜索同学，也可从最近会话继续聊天；失物招领里其他同学发布的信息也提供“私信发布者”入口（点击后切到消息页面并直接打开对应会话）。
- 会话列表显示对方昵称、账号、最后一条消息、时间和未读数量；打开会话后会标记对方发来的消息为已读，发送者一侧可在气泡中看到“已送达 / 已读”。
- 聊天页每约 4 秒自动拉取新消息；发送内容 1–500 字，支持多行输入，按发送按钮提交。
- 只有发送者和接收者能看到对应私信；不能给自己发私信、不能给不存在的账号发消息；接口始终按当前登录账号筛选会话和读取范围。
- 当前使用前台轮询，不包含系统级推送通知；未读数量在打开“消息”页或刷新会话列表时更新。界面见 [messages-chat.png](docs/screenshots/messages-chat.png)、[messages-list.png](docs/screenshots/messages-list.png) 和 [messages-lostfound.png](docs/screenshots/messages-lostfound.png)。

### 校园邮箱

- 工作台“校园邮箱”入口与底部“邮箱”页签打开同一个独立的**校园邮箱页面**；它是**站内一对一邮箱**，每个账号的邮箱地址为 `账号@campus.local`，不会向真实互联网邮箱发信。
- **收件箱 / 已发送**两个文件夹，显示未读数、发件人/收件人、主题、正文预览和时间；打开邮件会标记为已读，已发送邮件可看到“对方已读 / 对方未读”。
- **写邮件**：填写收件人（账号或 `账号@campus.local`）、主题（最多 120 字）和正文（最多 3000 字），可按账号/昵称查找同学并点选为收件人；支持在邮件详情里“回复”（自动填入 `Re: 主题`）。
- 新账号第一次打开邮箱会收到一封“校园邮箱小助手”的欢迎邮件；可以删除收件箱或已发送里的邮件，删除只影响当前账号自己的文件夹。
- 邮件仅发送者和接收者可见；其他账号访问邮件详情/删除会返回 404。管理端不展示邮件内容。
- 当前没有附件、草稿箱、抄送/密送、回收站和系统级推送；界面见 [mail-inbox.png](docs/screenshots/mail-inbox.png)、[mail-detail.png](docs/screenshots/mail-detail.png)、[mail-compose.png](docs/screenshots/mail-compose.png) 和 [mail-sent.png](docs/screenshots/mail-sent.png)。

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
│     └─ ui/                    五个主页面（服务/消息/邮箱/助手/我的）、底部弹层、主题
├─ backend/                     FastAPI 后端
│  ├─ app/                      main.py / admin_routes.py / agent.py / toolbox.py / db.py ...
│  ├─ admin/                    管理端网页（index.html / styles.css / app.js）
│  ├─ web/                      学生网页版（index.html / styles.css / app.js）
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

- 默认监听 `0.0.0.0:8000`，Swagger 文档：<http://127.0.0.1:8000/docs>；学生网页版：<http://127.0.0.1:8000/web/>；管理端：<http://127.0.0.1:8000/admin/>。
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

- 首次打开会进入账号登录页：可以点击“注册”创建账号并自动登录，也可以使用上方的演示账号；之后重新打开会保持登录。底部“我的”页面可以查看账号资料并退出登录（右上角设置里也能退出）。注册和登录都走同一后端，因此账号数据按 `backend/data/campus.db` 持久化。
- 模拟器：应用默认后端地址为 `http://10.0.2.2:8000`，无需修改即可连上电脑上的后端。
- 真机：手机和电脑连接同一 Wi-Fi；在应用右上角设置中填写电脑的局域网地址，例如 `http://192.168.1.100:8000`。
  - 后端需要监听 `0.0.0.0`（`run.py` 默认如此）。
  - 首次启动可能需要在 Windows 防火墙允许 Python 访问专用网络。
  - 之后点击设置或状态胶囊旁的“重试”，状态会从“规则模式 / 服务未连接”变为“本地模型 · qwen2.5:3b”。
- 本项目使用 `compileSdk 37`、`minSdk 24`、AGP `9.3.3`、Kotlin `2.2.10`。Android 端为本地开发开启了 HTTP 明文流量，生产环境应改用 HTTPS。

### 键盘与中文输入

- 底部导航固定显示五个页签；在智能助手页位于输入框上方，输入框贴近页面底部；键盘弹出时底部导航隐藏，输入框顶到键盘上方。效果见 [agent-keyboard.png](docs/screenshots/agent-keyboard.png)。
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
| GET | `/api/lost-found` | 失物招领信息（寻物 / 招领） |
| POST | `/api/lost-found` | 发布寻物或招领信息 |
| POST | `/api/lost-found/{id}/close` | 发布者标记自己的信息为已完结 |
| GET | `/api/campus-card` | 当前账号的校园卡余额与交易记录 |
| POST | `/api/campus-card/topup` | 模拟充值（1–500 元，整数金额） |
| GET | `/api/shuttle/routes` | 校车线路与当前时刻表 |
| GET | `/api/library/seats/availability?date=YYYY-MM-DD` | 某天图书馆座位与时段可用情况 |
| GET / POST | `/api/library/seats/reservations` | 我的座位预约 / 预约一个座位 |
| DELETE | `/api/library/seats/reservations/{id}` | 取消自己的座位预约 |
| GET | `/api/messages/conversations` | 当前账号的最近会话与未读数 |
| GET | `/api/messages/unread-count` | 当前账号未读私信总数 |
| GET / POST | `/api/messages/with/{username}` | 读取与某位同学的私信 / 发送私信 |
| POST | `/api/messages/with/{username}/read` | 把对方发来的私信标记为已读 |
| GET | `/api/users/search?q=` | 按账号或昵称搜索同学（私信/写邮件时使用，排除自己） |
| GET | `/api/mail` | 当前账号的收件箱、已发送和未读数 |
| GET | `/api/mail/unread-count` | 当前账号未读邮件数 |
| POST | `/api/mail` | 发送站内邮件（`to`、`subject`、`body`） |
| GET | `/api/mail/{id}` | 打开邮件详情，并把收到的未读邮件标记为已读 |
| POST | `/api/mail/{id}/delete` | 从当前账号的收件箱或已发送中删除邮件 |
| GET | `/api/timetable/week` | 本周课表 |
| GET | `/api/timetable?date=YYYY-MM-DD` | 某天课表 |
| POST | `/api/auth/register` | 注册并返回 Bearer 令牌 |
| POST | `/api/auth/login` | 登录并返回 Bearer 令牌 |
| GET | `/api/auth/me` | 当前登录账号 |
| POST | `/api/auth/logout` | 退出并撤销当前令牌 |
| POST | `/api/agent/chat` | Agent 对话，可能返回 `pendingAction` |
| POST | `/api/agent/confirm` | 确认/拒绝一个待处理操作 |
| GET | `/api/admin/accounts` | 管理端：所有注册账户（含站内邮箱、注册时间和使用情况统计） |
| GET | `/api/admin/bookings` | 管理端：全部预约（含已取消） |
| POST | `/api/admin/bookings/{id}/cancel` | 管理端：取消预约 |
| GET | `/api/admin/repairs` | 管理端：全部报修 |
| PATCH | `/api/admin/repairs/{id}` | 管理端：更新报修状态（submitted / in_progress / completed / cancelled） |
| GET | `/api/admin/loans` | 管理端：全部借阅记录（含已归还） |
| POST | `/api/admin/loans/{id}/return` | 管理端：代为归还 |
| POST | `/api/admin/loans/{id}/renew` | 管理端：代为续借 |
| GET / POST | `/api/admin/books` | 管理端：馆藏列表 / 新增图书 |
| PUT / DELETE | `/api/admin/books/{id}` | 管理端：编辑 / 删除图书 |

`/api/bookings`、`/api/repairs`、`/api/library/loans`、`/api/agent/chat`、`/api/agent/confirm`，以及新增的 `/api/lost-found*`、`/api/campus-card*`、`/api/shuttle/routes`、`/api/library/seats/*`、`/api/messages/*`、`/api/mail*`、`/api/users/search` 需要带 `Authorization: Bearer <token>`；未登录返回 401。`/api/health`、`/api/services`、`/api/classrooms*`、`/api/library/books`、`/api/repair-options`、`/api/timetable*` 作为公共或固定演示数据保持可匿名读取；管理端接口目前沿用上面的本地演示说明。

## 演示数据与业务规则

- 时间统一按 **Asia/Shanghai** 处理。
- 教室开放时间 `08:00–21:00`；单次预约 `30 分钟–4 小时`；最多可看/约未来 30 天。
- 固定时段（工作台使用）：`08:00–09:40`、`10:10–11:50`、`13:30–15:10`、`15:30–17:10`、`18:30–20:10`。
- 只问“明天有哪些教室可以预约”时，Agent 会查询当天各固定时段，列出至少还有一个空闲时段的教室，不再追问具体时间；只有预约教室时才必须给出起止时间。
- 预约冲突检测只针对同一教室、同一天、状态为 `active` 且时间重叠的记录。
- “我的预约”只列出今天及以后、状态为 `active` 的预约；取消为软删除，状态变为 `cancelled`，时段重新开放。
- 课表按 weekday 种子数据展示；周六/周日无课。
- 图书借阅：初始馆藏 10 种，借期 14 天，每本图书每人同时只能有一条借阅中记录；每本可续借 1 次，每次延长 7 天；已逾期不能续借；归还后恢复可借复本。
- 报修状态：`submitted`（已提交/待处理）→ `in_progress`（处理中）→ `completed`（已完成），也可以被管理员取消为 `cancelled`；Android 端通过 `statusLabel` 同步显示“处理中”“已完成”“已取消”等状态。
- 管理端修改馆藏总复本数时不能低于当前在借数量；有历史借阅记录的图书不能删除，可以把总复本数调到 0 下架。
- 账号登录令牌有效期为 30 天；退出登录只撤销当前令牌。旧版 `me` 数据保留在管理端，标记为“旧版演示”，不归属任何新账号。
- 后端启动时自动补齐 5 个演示账号（`student_lin`、`student_chen`、`student_zhao`、`teacher_wang`、`club_sports`）；用户名已存在时跳过，不修改已有账号。管理端账户列表为只读，显示已记录的初始登录密码，不返回密码哈希或令牌；历史账号如果密码哈希不匹配已记录的演示密码，则 `password` 为空，页面显示“未记录”。
- 失物招领自带 4 条“校园服务站”示例信息；登录用户可发布寻物/招领，事发日期不能晚于今天，只有发布者本人可以把自己的信息标记为已完结。
- 校园一卡通为演示卡：首次访问自动开卡并赠送 100 元演示余额，可模拟充值 1–500 元整数金额，只更新本地 SQLite 余额与流水，不会产生真实扣款。
- 校车查询包含仓前校区 ⇄ 下沙校区、仓前校区 ⇄ 玉皇山校区两条线路；工作日与周末使用不同时刻，界面会根据当前时间标出下一班车。
- 图书馆座位共 3 个区域 20 个座位；每天 4 个固定时段 `09:00–11:00`、`13:00–15:00`、`15:00–17:00`、`18:30–20:30`，仅可预约今天起 7 天内。同一座位同一时段只能有一条 active 预约，同一账号同一时段也只能预约一个座位；可在“我的预约”中取消。
- 私信：登录用户可按账号或昵称找到其他同学，消息长度 1–500 字；不能给自己或不存在账号发消息。消息只对发送者和接收者可见，打开会话会把对方消息标记为已读；当前聊天页每约 4 秒轮询新消息，不含系统级推送。
- 校园邮箱：账号地址为 `账号@campus.local`；主题最多 120 字、正文最多 3000 字，收件人可填账号或完整地址。首次打开邮箱会收到“校园邮箱小助手”的欢迎邮件；打开收到的邮件会标记已读，删除只是从当前账号的收件箱/已发送中移除，不删除对方的副本。该功能为站内演示，不连接 SMTP。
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

后端测试覆盖：账号注册/登录/退出/重复账号/参数校验、不同账号的预约/报修/借阅/Agent 会话隔离、未登录 401，以及服务/健康状态、教室占用与冲突、预约取消、课表、参数校验、规则模式对话、Agent 预定/取消确认、操作被拒绝后重放（409）、用户指定教室与模型选择不一致时的确定性纠正、教室名称多种写法/错别字场景、最近一次查询上下文补齐卡片、编号选择（“帮我预约1”）、无卡片时的错误提示清理、只给日期的教室列表查询（不需要具体时间段）、预约缺少时间时追问、只回复时间段/教室时从最近用户消息合并生成卡片、Agent 增加/查看/删除预约全流程和查看时不误触发再次预定、一次取消多条预约（数字回复与批量确认卡片）、报修项目/提交/记录与“其他”必填描述、报修同义词“保修”与地点简写、文字确认后生成报修卡片、图书馆藏/借阅/续借/归还全流程与可借复本校验、当前时间/相对日期/明天课表查询、搜索结果解析、管理端页面与接口（全部预约、取消预约、报修状态流转、借阅归还与续借、图书新增/编辑/下架/删除约束），以及 Agent 消息的跳转链接（查看预约/查课表/查空闲教室/报修/图书借阅对应目标页面）。

校园生活服务测试：失物招领种子数据/发布/关闭权限/未来日期校验，校园卡初始余额/模拟充值/金额校验，校车线路与工作日周末时刻，图书馆座位可用性/预约冲突/同一时段限制/取消后释放，网络故障报修分类，以及这些新接口的未登录 401 检查。

私信测试：账号/昵称搜索与排除自己、发送与回复、会话最后一条消息、未读数、打开会话后标记已读、重复标记返回 0、给自己发消息返回 400、空内容/过长内容校验、不存在用户返回 404、未登录 401。

校园邮箱测试：欢迎邮件与已读状态、收件箱/已发送列表、发送后收件人未读与发件人“对方已读”、回复流程、站内地址校验、无效收件人/空主题/空正文/超长内容校验、收件人/发件人删除、第三人访问返回 404、未登录 401。

账户列表测试：管理端 `/api/admin/accounts` 返回全部注册账户与 5 个演示账号，包含昵称、站内邮箱、注册时间、初始密码和功能使用数，不包含密码哈希或令牌；管理端返回的演示账号密码与实际演示密码一致，演示账号可以直接登录。

学生网页版测试：验证 `/web/`、`/web/app.js`、`/web/styles.css` 和根入口的 `web` 字段；另使用 headless Edge 实测登录、工作台、教室预约与取消、课表、图书借阅、一卡通充值、校车、失物招领表单、座位预约、网络报修、消息发送、邮箱写信、智能助手多轮对话、待确认卡片确认、结果跳转、我的页面、退出登录和手机宽度布局。

## 已知限制

- Android 端已有账号注册/登录与数据隔离，但还没有找回密码、邮箱/短信验证、登录设备管理等功能；管理端网页仍未接入管理员登录鉴权，只适合本机或可信网络。整体仍不适合直接暴露到公网。
- 未对接真实教务、学工、教室门禁或一卡通系统；课表/教室/预约均为种子数据。
- 校园生活服务目前为本地演示：一卡通不会产生真实扣款，校车时刻为静态数据，失物招领和图书馆座位未接入真实校园系统；学工、教务、水电费充值、活动管理、公寓管理仍是占位入口。
- 私信目前没有接入系统级推送，只在聊天页打开时轮询新消息；也未支持撤回、图片/文件、群聊和拉黑。
- 校园邮箱目前是站内演示邮箱，不会向真实互联网邮箱发信，也没有附件、草稿箱、抄送/密送、回收站、邮件推送或全文搜索。
- 管理端“账户”页面目前为只读，不支持在网页中新增、禁用、删除账户或重置密码；如需更多演示账号，可在 Android 端注册。
- 为了让管理端显示登录密码，本地演示环境在 `users.initial_password` 中额外保存了明文初始密码；这只是演示取舍。正式环境应删除该字段并只保存哈希，改用“管理员重置密码并显示一次”的流程，同时为管理端增加登录鉴权。
- 学生网页版暂不支持修改后端服务器地址；它依赖后端运行，浏览器关闭后自动更新停止（之后可重新进入页面刷新）。智能助手对话的上下文保存在当前网页会话中，刷新页面或点击“新对话”会开始一段新对话。
- 未实现模型流式输出，需等待模型完整回答后一次性返回。
- 小尺寸本地模型（如 3B）偶尔可能漏调用工具或误解日期；可通过切换 7B 模型或调整提示词改善。
- 联网搜索依赖后端所在网络能够访问 360 搜索 / Bing；离线或搜索引擎不可用时会返回明确的失败提示，不会编造搜索结果。
- 手机端不内嵌模型；离线/无后端时无法使用 Agent（但传统页面在有后端时也可仅用规则模式）。
- 系统输入法语言由设备决定，应用无法强制切成中文；需要在系统输入法中添加并选择中文键盘。
- 本地开发使用 HTTP 明文；生产环境需 HTTPS、鉴权、限流和更严格的审计。

更多后端细节、示例请求响应与测试说明见 [backend/README.md](backend/README.md)。
