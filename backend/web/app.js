(() => {
    'use strict';

    const TOKEN_KEY = 'smartcumaps_web_token';
    const app = document.getElementById('app');
    const modalRoot = document.getElementById('modalRoot');
    const toastRoot = document.getElementById('toastRoot');

    const DEMO_ACCOUNTS = [
        ['student_lin', '林晓', 'campus123'],
        ['student_chen', '陈晨', 'campus123'],
        ['student_zhao', '赵雨', 'campus123'],
        ['teacher_wang', '王老师', 'teacher123'],
        ['club_sports', '体育社团', 'club12345'],
    ];

    const SERVICE_ICONS = {
        classroom_booking: '🏫', my_bookings: '📋', timetable: '📅', campus_mail: '📮',
        network_repair: '🌐', library: '📚', lost_found: '🎒', campus_card: '💳',
        shuttle: '🚌', library_seat: '🪑', messages: '💬', repair: '🛠️',
        student_affairs: '🎓', academic_affairs: '🏛️', utilities: '💡',
        activities: '📣', dormitory: '🏠',
    };

    const VIEW_META = {
        home: { title: '工作台', subtitle: '今天想办点什么？校园服务都在这里' },
        messages: { title: '消息', subtitle: '和同学一对一聊天，未读消息会在这里提醒你' },
        mail: { title: '校园邮箱', subtitle: '站内邮件，给同学写一封信' },
        agent: { title: '智能助手', subtitle: '用自然语言查课表、约教室、借书、报修' },
        profile: { title: '我的', subtitle: '账号资料与登录设置' },
    };

    const AGENT_WELCOME = '你好，我是师大智服助手 👋\n我可以帮你查课表、找空闲教室、预约或取消教室、提交后勤报修、借书还书和续借，也可以查当前时间、联网搜索。\n直接说你想做什么，或者点下面的建议试试。';
    const AGENT_PROMPTS = [
        '我明天有什么课？',
        '查明天下午2点的空闲教室',
        '帮我预约明天14:00到16:00的301教室',
        '看看我的预约',
        '报修有哪些项目',
        '图书馆有哪些书',
        '我借了哪些书',
        '现在几点了？',
    ];

    const state = {
        token: localStorage.getItem(TOKEN_KEY) || '',
        user: null,
        view: 'home',
        authMode: 'login',
        authBusy: false,
        authError: '',
        authNotice: '',
        authForm: { username: '', displayName: '', password: '' },
        services: [],
        servicesLoaded: false,
        servicesLoading: false,
        servicesError: '',
        serviceQuery: '',
        health: null,
        badges: { messages: 0, mail: 0 },
        conv: { list: [], unreadTotal: 0, loading: false, error: '' },
        msgQuery: '',
        msgSearch: null,
        msgSearchLoading: false,
        msgSearchError: '',
        activePeer: null,
        thread: null,
        threadLoading: false,
        threadError: '',
        messageDraft: '',
        sendingMessage: false,
        mailbox: null,
        mailboxLoading: false,
        mailboxError: '',
        mailTab: 'inbox',
        openedMail: null,
        mailDetailError: '',
        compose: null,
        confirm: null,
        service: null,
        agentMessages: [{
            id: 1,
            role: 'assistant',
            content: AGENT_WELCOME,
            events: [],
            pending: null,
            pendingStatus: 'none',
            pendingError: '',
            warning: null,
            mode: null,
            link: null,
        }],
        agentNextId: 2,
        agentInput: '',
        agentBusy: false,
        agentSessionId: '',
    };

    // ------------------------------------------------------------------ utils

    function esc(value) {
        return String(value ?? '').replace(/[&<>"']/g, (char) => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
        })[char]);
    }

    function num(value) {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : 0;
    }

    function pad2(value) {
        return String(value).padStart(2, '0');
    }

    function shDate(offset = 0) {
        try {
            const formatter = new Intl.DateTimeFormat('en-CA', {
                timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
            });
            const base = new Date(`${formatter.format(new Date())}T12:00:00+08:00`);
            base.setUTCDate(base.getUTCDate() + offset);
            return base.toISOString().slice(0, 10);
        } catch (_) {
            const now = new Date();
            return new Date(now.getTime() + offset * 86400000).toISOString().slice(0, 10);
        }
    }

    function addDays(isoDate, days) {
        const base = new Date(`${isoDate}T12:00:00Z`);
        if (Number.isNaN(base.getTime())) return shDate();
        base.setUTCDate(base.getUTCDate() + days);
        return base.toISOString().slice(0, 10);
    }

    function greeting() {
        let hour = new Date().getHours();
        try {
            hour = Number(new Intl.DateTimeFormat('en-US', {
                timeZone: 'Asia/Shanghai', hour: '2-digit', hour12: false,
            }).format(new Date()));
        } catch (_) { /* use local time */ }
        if (hour < 6) return '夜深了';
        if (hour < 11) return '早上好';
        if (hour < 14) return '中午好';
        if (hour < 18) return '下午好';
        return '晚上好';
    }

    function todayLabel() {
        try {
            return new Intl.DateTimeFormat('zh-CN', {
                timeZone: 'Asia/Shanghai', month: 'long', day: 'numeric', weekday: 'long',
            }).format(new Date());
        } catch (_) {
            return shDate();
        }
    }

    function cnDateTime(value) {
        if (!value) return '—';
        const text = String(value);
        const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(text);
        if (!match) return text;
        const month = Number(match[2]);
        const day = Number(match[3]);
        return `${month}月${day}日${match[4] ? ` ${match[4]}:${match[5]}` : ''}`;
    }

    function shortDateTime(value) {
        if (!value) return '';
        const text = String(value).replace('T', ' ');
        if (text.length >= 16) return text.slice(5, 16);
        return text;
    }

    function initialOf(name) {
        return Array.from(String(name || '?').trim())[0] || '?';
    }

    function badge(label, tone = 'gray') {
        return `<span class="badge badge-${tone}">${esc(label)}</span>`;
    }

    function emptyState(emoji, title, text, extra = '') {
        return `<div class="service-empty"><span class="empty-emoji">${emoji}</span><strong>${esc(title)}</strong>${text ? `<p class="muted">${esc(text)}</p>` : ''}${extra}</div>`;
    }

    function serviceIcon(id) {
        return SERVICE_ICONS[id] || '📌';
    }

    function toast(message, type = 'success') {
        const node = document.createElement('div');
        node.className = `toast ${type === 'error' ? 'error' : (type === 'info' ? 'info' : '')}`;
        node.setAttribute('role', type === 'error' ? 'alert' : 'status');
        node.textContent = message;
        while (toastRoot.children.length >= 4) toastRoot.firstElementChild.remove();
        toastRoot.appendChild(node);
        window.setTimeout(() => {
            node.classList.add('is-leaving');
            window.setTimeout(() => node.remove(), 220);
        }, 3300);
    }

    function formatDetail(detail) {
        if (typeof detail === 'string') return detail;
        if (Array.isArray(detail)) {
            return detail.map((item) => item && (item.msg || item.message) ? String(item.msg || item.message) : '')
                .filter(Boolean).join('；') || '请求参数有误';
        }
        return '';
    }

    async function api(path, options = {}) {
        const config = { method: options.method || 'GET', headers: { Accept: 'application/json' } };
        if (options.body !== undefined) {
            config.headers['Content-Type'] = 'application/json';
            config.body = JSON.stringify(options.body);
        }
        if (state.token) config.headers.Authorization = `Bearer ${state.token}`;
        let response;
        try {
            response = await fetch(path, config);
        } catch (_) {
            throw new Error('无法连接服务，请确认后端已启动');
        }
        const text = await response.text();
        let data = null;
        if (text) {
            try { data = JSON.parse(text); } catch (_) { data = null; }
        }
        if (response.status === 401 && !options.allowUnauthorized && state.user) {
            clearSession('登录已过期，请重新登录');
            throw new Error('登录已过期，请重新登录');
        }
        if (!response.ok) {
            const error = new Error(formatDetail(data && data.detail) || `请求失败（HTTP ${response.status}）`);
            error.status = response.status;
            throw error;
        }
        return data || {};
    }

    function updateBadges() {
        document.querySelectorAll('[data-badge]').forEach((node) => {
            const kind = node.dataset.badge;
            const value = num(state.badges[kind]);
            node.textContent = value > 99 ? '99+' : String(value);
            node.hidden = value <= 0;
        });
    }

    async function refreshBadges() {
        if (!state.user) return;
        try {
            const [messageData, mailData] = await Promise.all([
                api('/api/messages/unread-count'),
                api('/api/mail/unread-count'),
            ]);
            state.badges.messages = num(messageData.unread);
            state.badges.mail = num(mailData.unread);
            updateBadges();
        } catch (_) {
            // Badge refresh is non-critical; page actions will show connectivity errors.
        }
    }

    function navBadge(kind) {
        const value = num(state.badges[kind]);
        return `<span class="nav-badge" data-badge="${kind}"${value > 0 ? '' : ' hidden'}>${value > 99 ? '99+' : value}</span>`;
    }

    // ------------------------------------------------------------------- auth

    function renderAuth() {
        const login = state.authMode === 'login';
        const f = state.authForm;
        return `<main class="auth-screen">
            <section class="auth-layout">
                <div class="auth-hero">
                    <div class="brand-lockup">
                        <span class="brand-mark">师</span>
                        <span><strong>师大智服</strong><small>SMART CUMAPS · STUDENT WEB</small></span>
                    </div>
                    <div class="auth-hero-copy">
                        <span class="hero-kicker">CAMPUS LIFE, IN ONE TAB</span>
                        <h1>校园生活，<br>在浏览器里继续。</h1>
                        <p>登录你的师大智服账号，在电脑或手机上预约教室、查课表、借书、收发消息和校园邮件。</p>
                        <div class="auth-feature-list">
                            <span>📅 教室与座位预约</span>
                            <span>📚 图书借阅</span>
                            <span>💬 私信与校园邮箱</span>
                        </div>
                    </div>
                </div>
                <div class="auth-card">
                    <h2>${login ? '欢迎回来' : '创建账号'}</h2>
                    <p class="auth-lead">${login ? '登录后继续使用你的校园服务' : '只需一个账号，即可使用全部校园服务'}</p>
                    <div class="auth-tabs" role="tablist" aria-label="登录或注册">
                        <button type="button" class="${login ? 'active' : ''}" data-action="auth-mode" data-mode="login">登录</button>
                        <button type="button" class="${!login ? 'active' : ''}" data-action="auth-mode" data-mode="register">注册</button>
                    </div>
                    ${state.authNotice ? `<div class="inline-notice">${esc(state.authNotice)}</div>` : ''}
                    ${state.authError ? `<div class="auth-error">${esc(state.authError)}</div>` : ''}
                    <form class="auth-form" id="authForm" autocomplete="on">
                        <label class="field">
                            <span>账号</span>
                            <input id="authUsername" name="username" value="${esc(f.username)}" placeholder="字母、数字或下划线，3–20 位" maxlength="64" autocomplete="username" required>
                        </label>
                        ${login ? '' : `<label class="field">
                            <span>昵称 <small>（可选）</small></span>
                            <input id="authDisplayName" name="displayName" value="${esc(f.displayName)}" placeholder="别人看到的名字" maxlength="30" autocomplete="nickname">
                        </label>`}
                        <label class="field">
                            <span>密码</span>
                            <input id="authPassword" name="password" type="password" value="${esc(f.password)}" placeholder="至少 6 位" maxlength="64" autocomplete="${login ? 'current-password' : 'new-password'}" required>
                        </label>
                        <button class="btn btn-primary" type="submit" ${state.authBusy ? 'disabled' : ''}>${state.authBusy ? '请稍候…' : (login ? '登录校园服务' : '注册并登录')}</button>
                    </form>
                    <div class="auth-demo">
                        <span class="auth-demo-label">${login ? '想直接体验？点击填入演示账号：' : '注册后也可以用已有演示账号登录'}</span>
                        <div class="demo-chips">
                            ${DEMO_ACCOUNTS.map(([username, name]) => `<button class="demo-chip" type="button" data-demo-user="${username}" title="${name}">${esc(name)} · ${username}</button>`).join('')}
                        </div>
                    </div>
                </div>
            </section>
        </main>`;
    }

    async function submitAuth() {
        if (state.authBusy) return;
        const username = state.authForm.username.trim();
        const password = state.authForm.password;
        if (!username || !password) {
            state.authError = '请输入账号和密码';
            render();
            return;
        }
        state.authBusy = true;
        state.authError = '';
        state.authNotice = '';
        render();
        const login = state.authMode === 'login';
        try {
            const payload = login
                ? { username, password }
                : {
                    username,
                    password,
                    displayName: state.authForm.displayName.trim() || undefined,
                };
            const data = await api(login ? '/api/auth/login' : '/api/auth/register', {
                method: 'POST', body: payload, allowUnauthorized: true,
            });
            state.token = data.token;
            localStorage.setItem(TOKEN_KEY, data.token);
            state.user = data.user;
            state.authBusy = false;
            state.authForm.password = '';
            state.authNotice = '';
            state.view = 'home';
            state.service = null;
            state.confirm = null;
            state.compose = null;
            render();
            await bootstrapApp();
        } catch (error) {
            state.authBusy = false;
            state.authError = error.message || '登录失败，请稍后再试';
            render();
        }
    }

    function clearSession(notice = '') {
        if (state.token) localStorage.removeItem(TOKEN_KEY);
        state.token = '';
        state.user = null;
        state.view = 'home';
        state.authMode = 'login';
        state.authBusy = false;
        state.authError = '';
        state.authNotice = notice;
        state.authForm.password = '';
        state.service = null;
        state.confirm = null;
        state.compose = null;
        state.services = [];
        state.servicesLoaded = false;
        state.servicesLoading = false;
        state.servicesError = '';
        state.health = null;
        state.badges = { messages: 0, mail: 0 };
        state.conv = { list: [], unreadTotal: 0, loading: false, error: '' };
        state.msgQuery = '';
        state.msgSearch = null;
        state.msgSearchError = '';
        state.activePeer = null;
        state.thread = null;
        state.threadError = '';
        state.messageDraft = '';
        state.sendingMessage = false;
        state.mailbox = null;
        state.mailboxError = '';
        state.openedMail = null;
        state.mailDetailError = '';
        state.mailTab = 'inbox';
        state.agentMessages = [newAgentWelcome()];
        state.agentNextId = 2;
        state.agentInput = '';
        state.agentBusy = false;
        state.agentSessionId = '';
        render();
    }

    // ------------------------------------------------------------------ shell

    function navItem(view, icon, label, badgeKind = '') {
        return `<button type="button" data-nav="${view}" class="${state.view === view ? 'active' : ''}">
            <span class="nav-icon" aria-hidden="true">${icon}</span>
            <span class="nav-label">${label}</span>
            ${badgeKind ? navBadge(badgeKind) : ''}
        </button>`;
    }

    function renderShell() {
        const user = state.user;
        const meta = VIEW_META[state.view] || VIEW_META.home;
        return `<div class="app-shell">
            <aside class="sidebar">
                <div class="sidebar-brand">
                    <span class="brand-mark">师</span>
                    <span><strong>师大智服</strong><small>学生端 · CAMPUS WEB</small></span>
                </div>
                <nav class="side-nav" aria-label="学生端导航">
                    ${navItem('home', '🏠', '工作台')}
                    ${navItem('messages', '💬', '消息', 'messages')}
                    ${navItem('mail', '📮', '邮箱', 'mail')}
                    ${navItem('agent', '✨', '智能助手')}
                    ${navItem('profile', '👤', '我的')}
                </nav>
                <div class="sidebar-spacer"></div>
                <button type="button" class="sidebar-profile" data-nav="profile">
                    <span class="avatar">${esc(initialOf(user.displayName))}</span>
                    <span><strong>${esc(user.displayName)}</strong><small>@${esc(user.username)}</small></span>
                </button>
                <p class="sidebar-foot">教室、课表、图书、一卡通、校车、失物招领...<br>一个账号，整个校园。</p>
            </aside>
            <div class="app-main">
                <header class="topbar">
                    <div>
                        <div class="mobile-topbrand"><span class="brand-mini">师</span>师大智服 · 学生端</div>
                        <span class="topbar-eyebrow">学生端 · CAMPUS WEB</span>
                        <h1>${meta.title}</h1>
                        <p>${meta.subtitle}</p>
                    </div>
                    <button type="button" class="topbar-user" data-nav="profile" aria-label="打开我的页面">
                        <span class="avatar">${esc(initialOf(user.displayName))}</span>
                        <span class="user-text">${esc(user.displayName)}<small>@${esc(user.username)}</small></span>
                        <span class="user-chevron">›</span>
                    </button>
                </header>
                <main class="view-root">${renderView()}</main>
            </div>
            <nav class="mobile-nav" aria-label="底部导航">
                ${navItem('home', '🏠', '首页')}
                ${navItem('messages', '💬', '消息', 'messages')}
                ${navItem('mail', '📮', '邮箱', 'mail')}
                ${navItem('agent', '✨', '助手')}
                ${navItem('profile', '👤', '我的')}
            </nav>
        </div>`;
    }

    function renderView() {
        if (state.view === 'messages') return renderMessagesView();
        if (state.view === 'mail') return renderMailView();
        if (state.view === 'agent') return renderAgentView();
        if (state.view === 'profile') return renderProfileView();
        return renderHomeView();
    }

    function render() {
        if (!state.user) {
            app.innerHTML = renderAuth();
            modalRoot.innerHTML = '';
            document.body.classList.remove('modal-open');
            return;
        }
        app.innerHTML = renderShell();
        renderModal();
        afterRender();
    }

    function afterRender() {
        if (state.view === 'messages' && state.activePeer) {
            const body = document.getElementById('threadBody');
            if (body) body.scrollTop = body.scrollHeight;
        }
        if (state.view === 'agent') {
            const body = document.getElementById('agentMessages');
            if (body) body.scrollTop = body.scrollHeight;
        }
        updateBadges();
    }

    // ------------------------------------------------------------------- home

    function filteredServices() {
        const query = state.serviceQuery.trim().toLowerCase();
        if (!query) return state.services;
        return state.services.filter((item) => includesText([item.name, item.subtitle], query));
    }

    function includesText(fields, query) {
        const needle = String(query || '').trim().toLowerCase();
        if (!needle) return true;
        return fields.filter(Boolean).join(' ').toLowerCase().includes(needle);
    }

    function serviceGridHtml() {
        const items = filteredServices();
        if (!items.length) {
            return state.services.length
                ? emptyState('🔎', '没有找到对应服务', '换个关键词试试，或清空搜索查看全部服务。')
                : emptyState('📡', '服务列表暂时为空', '点击重试，重新获取校园服务列表。');
        }
        return items.map((item) => {
            const enabled = Boolean(item.enabled);
            const actionAttr = enabled
                ? (item.id === 'messages' || item.id === 'campus_mail' ? `data-nav="${item.id === 'messages' ? 'messages' : 'mail'}"` : `data-service="${esc(item.id)}"`)
                : 'disabled';
            return `<button type="button" class="service-card ${enabled ? '' : 'disabled'}" ${actionAttr}>
                <span class="service-icon" aria-hidden="true">${serviceIcon(item.id)}</span>
                <span class="service-copy">
                    <span class="service-name">${esc(item.name)}</span>
                    <span class="service-sub">${esc(item.subtitle || '')}</span>
                    <span class="service-status">${enabled ? '打开 →' : '暂未接入'}</span>
                </span>
            </button>`;
        }).join('');
    }

    function renderHomeView() {
        const heroStats = `
            <span class="hero-stat">💬 未读消息 <strong>${num(state.badges.messages)}</strong></span>
            <span class="hero-stat">📮 未读邮件 <strong>${num(state.badges.mail)}</strong></span>
            <span class="hero-stat">🟢 服务 ${state.health ? '在线' : '连接中'}</span>`;
        let grid = '';
        if (state.servicesLoading && !state.services.length) {
            grid = `<div class="service-loading">正在加载校园服务…</div>`;
        } else if (state.servicesError && !state.services.length) {
            grid = `<div class="service-error">服务列表加载失败：${esc(state.servicesError)}</div>
                <button type="button" class="btn btn-ghost btn-sm" data-action="reload-home">重新加载</button>`;
        } else {
            grid = serviceGridHtml();
        }
        return `<div class="home-view">
            <section class="home-hero">
                <span class="hero-date">📅 ${esc(todayLabel())}</span>
                <h2>${greeting()}，${esc(state.user.displayName)}。</h2>
                <p>查空闲教室、约座位、借书、看课表，或者给同学写封邮件。</p>
                <label class="home-search">
                    <span aria-hidden="true">🔍</span>
                    <input id="serviceSearch" type="search" value="${esc(state.serviceQuery)}" placeholder="搜索校园服务，如：教室、图书、校车…" autocomplete="off">
                </label>
                <div class="hero-stats">${heroStats}</div>
            </section>
            <div class="section-head">
                <h3>全部服务</h3>
                <span class="count" id="serviceCount">${state.services.length ? `${state.services.filter((x) => x.enabled).length} 项已接入 · 共 ${state.services.length} 项` : ''}</span>
            </div>
            <div id="serviceGrid" class="service-grid">${grid}</div>
            <div class="home-bottom-grid">
                <section class="info-card">
                    <h3>快捷进入</h3>
                    <p>这些常用服务可以直接打开。</p>
                    <div class="quick-actions">
                        <button type="button" class="quick-action" data-service="my_bookings">📋 我的预约</button>
                        <button type="button" class="quick-action" data-service="timetable">📅 我的课表</button>
                        <button type="button" class="quick-action" data-service="library">📚 图书借阅</button>
                        <button type="button" class="quick-action" data-service="lost_found">🎒 失物招领</button>
                    </div>
                </section>
                <section class="info-card">
                    <h3>当前登录</h3>
                    <p>账号数据在电脑和 App 之间实时同步。</p>
                    <div class="status-line">
                        <span class="status-dot"></span>
                        <strong style="font-size:12px;">${esc(state.user.displayName)}</strong>
                        <span class="muted" style="font-size:11px;">@${esc(state.user.username)} · ${esc(state.user.username)}@campus.local</span>
                    </div>
                    <div class="quick-actions" style="margin-top:10px;">
                        <button type="button" class="quick-action" data-nav="profile">👤 账号与退出</button>
                        <button type="button" class="quick-action" data-action="reload-home">🔄 刷新服务状态</button>
                    </div>
                </section>
            </div>
        </div>`;
    }

    function updateServiceGrid() {
        const grid = document.getElementById('serviceGrid');
        if (grid) grid.innerHTML = serviceGridHtml();
        const count = document.getElementById('serviceCount');
        if (count) {
            const items = state.services;
            count.textContent = items.length
                ? (state.serviceQuery.trim() ? `找到 ${filteredServices().length} 项` : `${items.filter((x) => x.enabled).length} 项已接入 · 共 ${items.length} 项`)
                : '';
        }
    }

    async function bootstrapApp() {
        if (!state.user) return;
        state.servicesLoading = true;
        state.servicesError = '';
        state.services = [];
        state.servicesLoaded = false;
        state.health = null;
        render();
        try {
            const data = await api('/api/services');
            state.services = data.services || [];
            state.servicesLoaded = true;
        } catch (error) {
            state.servicesError = error.message || '加载失败';
        } finally {
            state.servicesLoading = false;
        }
        try {
            state.health = await api('/api/health');
        } catch (_) {
            state.health = null;
        }
        await refreshBadges();
        if (state.user) render();
    }

    async function navigate(view) {
        if (!state.user) return;
        if (!['home', 'messages', 'mail', 'agent', 'profile'].includes(view)) view = 'home';
        if (view === state.view && !state.service && !state.confirm && !state.compose) {
            window.scrollTo({ top: 0, behavior: 'smooth' });
            return;
        }
        state.service = null;
        state.confirm = null;
        state.compose = null;
        state.view = view;
        if (view === 'messages') {
            state.activePeer = null;
            state.thread = null;
            state.threadError = '';
            state.messageDraft = '';
            state.msgSearch = null;
            state.msgSearchError = '';
            state.conv.error = '';
        }
        if (view === 'mail') {
            state.openedMail = null;
            state.mailDetailError = '';
            state.mailboxError = '';
        }
        render();
        window.scrollTo({ top: 0 });
        if (view === 'messages') await loadConversations();
        if (view === 'mail') await loadMailbox();
    }

    // ---------------------------------------------------------------- messages

    async function loadConversations() {
        state.conv.loading = true;
        state.conv.error = '';
        if (state.view === 'messages') render();
        try {
            const data = await api('/api/messages/conversations');
            state.conv.list = data.conversations || [];
            state.conv.unreadTotal = num(data.unreadTotal);
            state.badges.messages = state.conv.unreadTotal;
        } catch (error) {
            state.conv.error = error.message || '加载会话失败';
        } finally {
            state.conv.loading = false;
            if (state.view === 'messages' && state.user) render();
            updateBadges();
        }
    }

    function renderMessageSearchResults() {
        if (state.msgSearchLoading) {
            return `<div class="search-results"><div class="search-results-title">正在查找同学…</div></div>`;
        }
        if (state.msgSearchError) {
            return `<div class="search-results"><div class="search-results-title">查找失败：${esc(state.msgSearchError)}</div></div>`;
        }
        if (state.msgSearch === null) return '';
        if (!state.msgSearch.length) {
            return `<div class="search-results"><div class="search-results-title">没有找到对应同学，换个账号或昵称试试</div></div>`;
        }
        return `<div class="search-results">
            <div class="search-results-title">找到 ${state.msgSearch.length} 位同学，点击开始私信</div>
            ${state.msgSearch.slice(0, 8).map((user) => `<button type="button" class="search-user" data-action="open-peer" data-username="${esc(user.username)}">
                <span class="avatar">${esc(initialOf(user.displayName))}</span>
                <span><strong>${esc(user.displayName)}</strong><small>@${esc(user.username)}</small></span>
            </button>`).join('')}
        </div>`;
    }

    function renderMessagesView() {
        const conv = state.conv;
        const peer = state.activePeer;
        const listHtml = conv.loading && !conv.list.length
            ? `<div class="load-note">正在加载会话…</div>`
            : (conv.error && !conv.list.length
                ? `<div class="pane-error">${esc(conv.error)}</div>`
                : (conv.list.length
                    ? conv.list.map((item) => {
                        const user = item.peer || {};
                        const last = item.lastMessage || {};
                        const active = state.activePeer === user.username;
                        const unread = num(item.unreadCount);
                        return `<button type="button" class="conv-item ${active ? 'active' : ''}" data-action="open-peer" data-username="${esc(user.username)}">
                            <span class="avatar">${esc(initialOf(user.displayName))}</span>
                            <span class="conv-copy">
                                <span class="conv-top"><span class="conv-name">${esc(user.displayName || user.username)}</span><span class="conv-time">${esc(shortDateTime(last.createdAt))}</span></span>
                                <span class="conv-preview"><span>${last.mine ? '我：' : ''}${esc(last.content || '')}</span>${unread > 0 ? `<span class="unread-badge">${unread > 99 ? '99+' : unread}</span>` : ''}</span>
                            </span>
                        </button>`;
                    }).join('')
                    : emptyState('💬', '还没有私信', '在上方搜索同学的账号或昵称，开始第一段对话。')));

        let threadHtml = '';
        if (!peer) {
            threadHtml = `<div class="thread-empty">
                <span class="empty-emoji">💌</span>
                <strong>选择一位同学开始聊天</strong>
                <span>从左侧选择会话，或者搜索同学发起新对话。</span>
            </div>`;
        } else {
            const person = (state.thread && state.thread.peer) || { username: peer, displayName: peer };
            let body = '';
            if (state.threadLoading && !state.thread) {
                body = `<div class="service-loading">正在打开会话…</div>`;
            } else if (state.threadError && !state.thread) {
                body = `<div class="thread-empty"><span class="empty-emoji">⚠️</span><strong>会话加载失败</strong><span>${esc(state.threadError)}</span><button type="button" class="btn btn-soft btn-sm" data-action="open-peer" data-username="${esc(peer)}">重试</button></div>`;
            } else if (state.thread) {
                body = renderThreadBubbles(state.thread.messages || []);
            } else {
                body = `<div class="service-loading">正在打开会话…</div>`;
            }
            threadHtml = `<div class="thread-head">
                    <button type="button" class="btn btn-ghost btn-xs" data-action="close-thread" aria-label="返回会话列表">← 会话</button>
                    <span class="avatar">${esc(initialOf(person.displayName))}</span>
                    <span class="thread-person"><strong>${esc(person.displayName || peer)}</strong><small>@${esc(person.username || peer)}</small></span>
                    <button type="button" class="icon-btn" data-action="thread-refresh" aria-label="刷新会话">↻</button>
                </div>
                <div class="thread-body" id="threadBody">${body}</div>
                <form class="message-form" id="messageForm">
                    <textarea id="messageInput" maxlength="500" placeholder="输入私信…" aria-label="私信内容">${esc(state.messageDraft)}</textarea>
                    <div class="composer-meta">
                        <span class="char-count" id="messageCount">${state.messageDraft.length}/500</span>
                        <button type="submit" class="btn btn-primary btn-sm" id="messageSendBtn" ${state.sendingMessage || !state.messageDraft.trim() ? 'disabled' : ''}>${state.sendingMessage ? '发送中…' : '发送'}</button>
                    </div>
                </form>`;
        }

        return `<div class="messages-layout ${peer ? 'chat-open' : ''}">
            <section class="conv-pane">
                <div class="pane-head"><h2>消息</h2><p>${conv.unreadTotal > 0 ? `有 ${conv.unreadTotal} 条未读私信` : '和同学一对一聊天'}</p></div>
                <div class="conv-tools">
                    <form class="search-inline" id="messageSearchForm">
                        <input id="messageSearchInput" type="search" value="${esc(state.msgQuery)}" placeholder="按账号或昵称找同学" autocomplete="off" aria-label="搜索同学">
                        <button type="submit" class="btn btn-soft btn-sm">${state.msgSearchLoading ? '查找中…' : '搜索'}</button>
                    </form>
                </div>
                ${renderMessageSearchResults()}
                <div class="conv-list">${listHtml}</div>
            </section>
            <section class="thread-pane">${threadHtml}</section>
        </div>`;
    }

    function renderThreadBubbles(messages) {
        if (!messages.length) {
            return `<div class="thread-empty"><span class="empty-emoji">👋</span><strong>还没有消息</strong><span>发一条消息，打个招呼吧。</span></div>`;
        }
        return messages.map((message) => `<div class="bubble-row ${message.mine ? 'mine' : ''}">
            <div class="bubble">${esc(message.content)}</div>
            <div class="bubble-meta">${esc(shortDateTime(message.createdAt))}${message.mine ? ` · ${message.readAt ? '已读' : '已送达'}` : ''}</div>
        </div>`).join('');
    }

    function updateComposerDom() {
        const count = document.getElementById('messageCount');
        if (count) count.textContent = `${state.messageDraft.length}/500`;
        const button = document.getElementById('messageSendBtn');
        if (button) {
            button.disabled = state.sendingMessage || !state.messageDraft.trim();
            button.textContent = state.sendingMessage ? '发送中…' : '发送';
        }
    }

    async function submitMessageSearch() {
        const query = state.msgQuery.trim();
        state.msgSearchError = '';
        if (!query) {
            state.msgSearch = null;
            state.msgSearchLoading = false;
            render();
            return;
        }
        state.msgSearchLoading = true;
        state.msgSearch = null;
        render();
        try {
            const data = await api(`/api/users/search?q=${encodeURIComponent(query)}`);
            state.msgSearch = data.users || [];
        } catch (error) {
            state.msgSearchError = error.message || '查找失败';
            state.msgSearch = [];
        } finally {
            state.msgSearchLoading = false;
            if (state.view === 'messages') render();
        }
    }

    async function openConversation(username) {
        const peer = String(username || '').trim();
        if (!peer) return;
        state.activePeer = peer;
        state.thread = null;
        state.threadLoading = true;
        state.threadError = '';
        state.messageDraft = '';
        state.msgSearch = null;
        state.msgSearchError = '';
        render();
        try {
            const data = await api(`/api/messages/with/${encodeURIComponent(peer)}`);
            if (state.view !== 'messages' || state.activePeer !== peer) return;
            state.thread = data;
            state.threadLoading = false;
            const hasUnread = (data.messages || []).some((message) => !message.mine && !message.readAt);
            if (hasUnread) {
                try {
                    await api(`/api/messages/with/${encodeURIComponent(peer)}/read`, { method: 'POST' });
                    state.conv.list = state.conv.list.map((item) => item.peer && item.peer.username === peer ? { ...item, unreadCount: 0 } : item);
                    state.conv.unreadTotal = state.conv.list.reduce((sum, item) => sum + num(item.unreadCount), 0);
                    state.badges.messages = state.conv.unreadTotal;
                } catch (_) { /* leaving the unread marker is safe; it will be retried on poll */ }
            }
            if (state.view === 'messages' && state.activePeer === peer) render();
            updateBadges();
        } catch (error) {
            if (state.view === 'messages' && state.activePeer === peer) {
                state.threadLoading = false;
                state.threadError = error.message || '打开会话失败';
                render();
            }
        }
    }

    async function closeThread() {
        state.activePeer = null;
        state.thread = null;
        state.threadError = '';
        state.messageDraft = '';
        state.sendingMessage = false;
        render();
        await loadConversations();
    }

    async function sendMessage() {
        if (state.sendingMessage || !state.activePeer) return;
        const text = state.messageDraft.trim();
        if (!text) return;
        const peer = state.activePeer;
        state.sendingMessage = true;
        state.threadError = '';
        render();
        try {
            const data = await api(`/api/messages/with/${encodeURIComponent(peer)}`, {
                method: 'POST', body: { content: text },
            });
            if (state.view !== 'messages' || state.activePeer !== peer) return;
            if (state.thread) {
                state.thread = { ...state.thread, messages: [...(state.thread.messages || []), data.message] };
            }
            state.messageDraft = '';
            state.sendingMessage = false;
            render();
        } catch (error) {
            state.sendingMessage = false;
            state.threadError = error.message || '发送失败';
            if (state.view === 'messages' && state.activePeer === peer) render();
            toast(error.message || '发送失败', 'error');
        }
    }

    async function pollThread() {
        if (!state.user || document.hidden || state.view !== 'messages' || !state.activePeer || state.threadLoading) return;
        if (state.confirm || state.compose || state.service) return;
        const peer = state.activePeer;
        try {
            const fresh = await api(`/api/messages/with/${encodeURIComponent(peer)}`);
            if (state.view !== 'messages' || state.activePeer !== peer || !state.thread) return;
            const changed = JSON.stringify(fresh.messages || []) !== JSON.stringify(state.thread.messages || [])
                || JSON.stringify(fresh.peer || {}) !== JSON.stringify(state.thread.peer || {});
            if (changed) {
                state.thread = fresh;
                if (document.activeElement && document.activeElement.id === 'messageInput') {
                    const body = document.getElementById('threadBody');
                    if (body) {
                        body.innerHTML = renderThreadBubbles(fresh.messages || []);
                        body.scrollTop = body.scrollHeight;
                    }
                } else {
                    render();
                }
            }
            const hasUnread = (fresh.messages || []).some((message) => !message.mine && !message.readAt);
            if (hasUnread) {
                try {
                    await api(`/api/messages/with/${encodeURIComponent(peer)}/read`, { method: 'POST' });
                    state.conv.list = state.conv.list.map((item) => item.peer && item.peer.username === peer ? { ...item, unreadCount: 0 } : item);
                    state.conv.unreadTotal = state.conv.list.reduce((sum, item) => sum + num(item.unreadCount), 0);
                    state.badges.messages = state.conv.unreadTotal;
                    updateBadges();
                } catch (_) { /* retry on next poll */ }
            }
        } catch (_) {
            // Polling is best-effort; manual refresh still works.
        }
    }

    // -------------------------------------------------------------------- mail

    async function loadMailbox(options = {}) {
        if (!options.quiet) {
            state.mailboxLoading = true;
            state.mailboxError = '';
            if (state.view === 'mail') render();
        }
        try {
            const data = await api('/api/mail');
            state.mailbox = data;
            state.badges.mail = num(data.unread);
            state.mailboxError = '';
        } catch (error) {
            state.mailboxError = error.message || '加载邮箱失败';
        } finally {
            state.mailboxLoading = false;
            if (state.view === 'mail' && state.user) render();
            updateBadges();
        }
    }

    function mailListItemHtml(mail) {
        const inbox = state.mailTab === 'inbox';
        const person = inbox ? mail.sender : mail.recipient;
        const unread = inbox && !mail.isRead;
        const active = state.openedMail && state.openedMail.id === mail.id;
        const displayName = person ? (person.displayName || person.username) : '未知';
        const preview = String(mail.body || '').replace(/\s+/g, ' ').trim();
        return `<button type="button" class="mail-item ${unread ? 'unread' : ''} ${active ? 'active' : ''}" data-action="open-mail" data-id="${mail.id}">
            <span class="mail-item-top">
                ${unread ? '<span class="unread-dot" aria-hidden="true"></span>' : ''}
                <strong>${inbox ? esc(displayName) : `发给 ${esc(displayName)}`}</strong>
                <small>${esc(shortDateTime(mail.createdAt))}</small>
            </span>
            <span class="mail-item-subject">${esc(mail.subject)}</span>
            <span class="mail-item-preview">${mail.sentByMe ? (mail.isRead ? '对方已读 · ' : '对方未读 · ') : ''}${esc(preview)}</span>
        </button>`;
    }

    function renderMailDetail(mail) {
        const inbox = state.mailTab === 'inbox';
        const sender = mail.sender || {};
        const recipient = mail.recipient || {};
        const person = inbox ? sender : recipient;
        const canReply = !mail.sentByMe && inbox && sender.username !== 'mailbot';
        return `<div class="mail-detail">
            <div class="mail-detail-head">
                <button type="button" class="btn btn-ghost btn-xs" data-action="mail-back" aria-label="返回邮件列表">← 邮件列表</button>
                <h2>邮件详情</h2>
            </div>
            <div class="mail-detail-scroll">
                <h3 class="mail-subject">${esc(mail.subject)}</h3>
                <div class="mail-meta">
                    <div class="mail-meta-row"><span>发件人</span><strong>${esc(sender.displayName || sender.username || '未知')}<small>${esc(sender.username || '')}@campus.local</small></strong></div>
                    <div class="mail-meta-row"><span>收件人</span><strong>${esc(recipient.displayName || recipient.username || '未知')}<small>${esc(recipient.username || '')}@campus.local</small></strong></div>
                    <div class="mail-meta-row"><span>时间</span><span>${esc(cnDateTime(mail.createdAt))}</span></div>
                    ${mail.sentByMe ? `<div class="mail-meta-row"><span>状态</span><span>${mail.isRead ? '对方已读' : '对方未读'}${mail.readAt ? ` · ${esc(cnDateTime(mail.readAt))}` : ''}</span></div>` : ''}
                </div>
                <div class="mail-body">${esc(mail.body)}</div>
            </div>
            <div class="mail-actions">
                ${canReply ? `<button type="button" class="btn btn-soft btn-sm" data-action="mail-reply">↩ 回复</button>` : ''}
                <button type="button" class="btn btn-danger-soft btn-sm" data-action="mail-delete">删除邮件</button>
            </div>
        </div>`;
    }

    function renderMailView() {
        const mailbox = state.mailbox;
        const inbox = state.mailTab === 'inbox';
        const list = mailbox ? (inbox ? mailbox.inbox || [] : mailbox.sent || []) : [];
        let listHtml;
        if (state.mailboxLoading && !mailbox) {
            listHtml = `<div class="load-note">正在加载邮箱…</div>`;
        } else if (state.mailboxError && !mailbox) {
            listHtml = `<div class="pane-error">${esc(state.mailboxError)}</div><div class="form-actions" style="padding:0 14px;"><button type="button" class="btn btn-ghost btn-sm" data-action="mail-refresh">重试</button></div>`;
        } else if (!list.length) {
            listHtml = inbox
                ? emptyState('📭', '收件箱是空的', '点击“写邮件”给同学写一封信吧。')
                : emptyState('📤', '还没有发过邮件', '发出的邮件会保留在这里。');
        } else {
            listHtml = list.map(mailListItemHtml).join('');
        }
        let detailHtml = '';
        if (state.mailDetailError) {
            detailHtml = `<div class="mail-detail-empty"><span class="empty-emoji">⚠️</span><strong>邮件加载失败</strong><span>${esc(state.mailDetailError)}</span><button type="button" class="btn btn-soft btn-sm" data-action="mail-back">返回列表</button></div>`;
        } else if (state.openedMail) {
            detailHtml = renderMailDetail(state.openedMail);
        } else {
            detailHtml = `<div class="mail-detail-empty"><span class="empty-emoji">📨</span><strong>选择一封邮件查看</strong><span>在左侧选择要阅读的邮件，或点击“写邮件”开始。</span></div>`;
        }
        return `<div class="mail-shell ${state.openedMail ? 'mail-open' : ''}">
            <section class="mail-list-pane">
                <div class="mail-head">
                    <div><h2>${inbox ? '收件箱' : '已发送'}</h2><p>${esc(state.user.username)}@campus.local · ${inbox && mailbox ? `${num(mailbox.unread)} 封未读` : '站内邮箱'}</p></div>
                    <div class="form-actions">
                        <button type="button" class="icon-btn" data-action="mail-refresh" aria-label="刷新邮箱" title="刷新邮箱">↻</button>
                        <button type="button" class="btn btn-primary btn-sm" data-action="mail-compose">写邮件</button>
                    </div>
                </div>
                <div class="mail-tabs">
                    <button type="button" class="mail-tab ${inbox ? 'active' : ''}" data-action="mail-tab" data-tab="inbox">收件箱${inbox && mailbox && num(mailbox.unread) > 0 ? ` · ${num(mailbox.unread)}` : ''}</button>
                    <button type="button" class="mail-tab ${!inbox ? 'active' : ''}" data-action="mail-tab" data-tab="sent">已发送</button>
                </div>
                <div class="mail-list">${listHtml}</div>
            </section>
            <section class="mail-detail-pane">${detailHtml}</section>
        </div>`;
    }

    async function openMailById(id) {
        const mailbox = state.mailbox;
        const source = [...(mailbox && mailbox.inbox ? mailbox.inbox : []), ...(mailbox && mailbox.sent ? mailbox.sent : [])]
            .find((item) => item.id === Number(id));
        state.mailDetailError = '';
        if (source) {
            state.openedMail = source;
            render();
        }
        try {
            const data = await api(`/api/mail/${id}`);
            if (state.view !== 'mail') return;
            state.openedMail = data.email;
            state.mailDetailError = '';
            render();
            try {
                const fresh = await api('/api/mail');
                state.mailbox = fresh;
                state.badges.mail = num(fresh.unread);
                if (state.view === 'mail') render();
                updateBadges();
            } catch (_) { /* details are already visible; badges refresh on next poll */ }
        } catch (error) {
            if (state.view === 'mail') {
                state.mailDetailError = error.message || '邮件加载失败';
                render();
            }
        }
    }

    function openCompose(initial = {}) {
        state.compose = {
            to: initial.to || '',
            subject: initial.subject || '',
            body: initial.body || '',
            contacts: null,
            contactLoading: false,
            contactError: '',
            error: '',
            busy: false,
        };
        state.confirm = null;
        renderModal();
        const field = document.getElementById('composeTo');
        if (field) field.focus();
    }

    function renderComposeContacts() {
        const compose = state.compose;
        if (!compose) return '';
        if (compose.contactLoading) return `<div class="search-results"><div class="search-results-title">正在查找同学…</div></div>`;
        if (compose.contactError) return `<div class="search-results"><div class="search-results-title">查找失败：${esc(compose.contactError)}</div></div>`;
        if (!compose.contacts) return '';
        if (!compose.contacts.length) return `<div class="search-results"><div class="search-results-title">没有找到对应同学，可以直接填写账号@campus.local</div></div>`;
        return `<div class="search-results">
            <div class="search-results-title">找到 ${compose.contacts.length} 位同学，点击填入收件人</div>
            ${compose.contacts.slice(0, 8).map((user) => `<button type="button" class="search-user" data-action="compose-pick-user" data-username="${esc(user.username)}">
                <span class="avatar">${esc(initialOf(user.displayName))}</span>
                <span><strong>${esc(user.displayName)}</strong><small>@${esc(user.username)} · ${esc(user.username)}@campus.local</small></span>
            </button>`).join('')}
        </div>`;
    }

    function renderComposeModal() {
        const compose = state.compose;
        if (!compose) return '';
        return `<div class="modal-backdrop">
            <section class="modal-card modal-sm" role="dialog" aria-modal="true" aria-label="写邮件">
                <div class="modal-header">
                    <div class="modal-icon" aria-hidden="true">✍️</div>
                    <div class="modal-title-wrap"><h2>写邮件</h2><p>发送给站内同学，不会发到真实互联网邮箱</p></div>
                    <button type="button" class="icon-btn modal-close" data-action="close-compose" aria-label="关闭写邮件">✕</button>
                </div>
                <form id="mailComposeForm">
                    <div class="modal-body">
                        ${compose.error ? `<div class="auth-error" style="margin-bottom:11px;">${esc(compose.error)}</div>` : ''}
                        <div class="field">
                            <span>收件人</span>
                            <div class="search-inline">
                                <input id="composeTo" value="${esc(compose.to)}" placeholder="账号或 账号@campus.local" maxlength="120" autocomplete="off">
                                <button type="button" class="btn btn-soft btn-sm" data-action="compose-find-user">${compose.contactLoading ? '查找中…' : '查找同学'}</button>
                            </div>
                            <small>也可以直接填写同学账号，例如 student_chen。</small>
                        </div>
                        <div id="composeContacts">${renderComposeContacts()}</div>
                        <div class="field" style="margin-top:11px;">
                            <span>主题</span>
                            <input id="composeSubject" value="${esc(compose.subject)}" placeholder="这封邮件是关于什么的？" maxlength="120">
                        </div>
                        <div class="field" style="margin-top:11px;">
                            <span>正文</span>
                            <textarea id="composeBody" rows="6" maxlength="3000" placeholder="写点什么吧…">${esc(compose.body)}</textarea>
                            <small>最多 3000 个字符</small>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-ghost" data-action="close-compose" ${compose.busy ? 'disabled' : ''}>取消</button>
                        <button type="submit" class="btn btn-primary" ${compose.busy ? 'disabled' : ''}>${compose.busy ? '发送中…' : '发送邮件'}</button>
                    </div>
                </form>
            </section>
        </div>`;
    }

    async function submitCompose() {
        const compose = state.compose;
        if (!compose || compose.busy) return;
        const to = compose.to.trim();
        const subject = compose.subject.trim();
        const body = compose.body.trim();
        if (!to || !subject || !body) {
            compose.error = '请填写收件人、主题和正文';
            renderModal();
            return;
        }
        compose.busy = true;
        compose.error = '';
        renderModal();
        try {
            await api('/api/mail', { method: 'POST', body: { to, subject, body } });
            state.compose = null;
            state.view = 'mail';
            state.openedMail = null;
            state.mailDetailError = '';
            state.mailTab = 'sent';
            state.mailbox = null;
            toast('邮件已发送');
            render();
            await loadMailbox();
        } catch (error) {
            if (state.compose === compose) {
                compose.busy = false;
                compose.error = error.message || '发送失败';
                renderModal();
            }
        }
    }

    async function findComposeContacts() {
        const compose = state.compose;
        if (!compose) return;
        const query = compose.to.trim();
        if (!query) {
            compose.contactError = '请先填写账号或昵称';
            compose.contacts = null;
            renderModal();
            return;
        }
        if (query.includes('@')) {
            compose.contactError = '已填写完整邮箱地址，可以直接发送';
            compose.contacts = null;
            renderModal();
            return;
        }
        compose.contactLoading = true;
        compose.contactError = '';
        compose.contacts = null;
        renderModal();
        try {
            const data = await api(`/api/users/search?q=${encodeURIComponent(query)}`);
            compose.contacts = data.users || [];
        } catch (error) {
            compose.contactError = error.message || '查找失败';
            compose.contacts = [];
        } finally {
            compose.contactLoading = false;
            if (state.compose === compose) renderModal();
        }
    }

    function requestDeleteMail() {
        const mail = state.openedMail;
        if (!mail) return;
        state.confirm = {
            title: '删除这封邮件？',
            message: `《${mail.subject}》\n\n删除后只会从当前账号的邮箱列表中移除。`,
            confirmLabel: '确认删除',
            danger: true,
            icon: '🗑️',
            onConfirm: async () => {
                try {
                    await api(`/api/mail/${mail.id}/delete`, { method: 'POST' });
                    toast('邮件已删除');
                    state.openedMail = null;
                    state.mailDetailError = '';
                    state.mailbox = null;
                    state.mailboxLoading = true;
                    render();
                    await loadMailbox();
                } catch (error) {
                    toast(error.message || '删除失败', 'error');
                }
            },
        };
        renderModal();
    }

    // ----------------------------------------------------------------- profile

    function renderProfileView() {
        const user = state.user;
        const healthText = state.health ? '后端在线' : '连接检测中';
        const modelText = state.health && state.health.ollama
            ? (state.health.ollama.mode === 'model' ? '本地模型已就绪' : '规则模式可用')
            : '—';
        return `<div class="profile-grid">
            <section class="profile-card">
                <div class="profile-cover">
                    <div class="profile-person">
                        <span class="profile-avatar">${esc(initialOf(user.displayName))}</span>
                        <div>
                            <h2>${esc(user.displayName)}</h2>
                            <p>@${esc(user.username)}</p>
                        </div>
                        <span class="badge badge-green" style="margin-left:auto; background:rgba(255,255,255,.17); color:#fff;">已登录</span>
                    </div>
                </div>
                <div class="profile-body">
                    <div class="info-row"><span class="info-label">账号编号</span><span class="info-value">#${user.id}</span></div>
                    <div class="info-row"><span class="info-label">登录账号</span><span class="info-value">${esc(user.username)}</span></div>
                    <div class="info-row"><span class="info-label">校园邮箱</span><span class="info-value">${esc(user.username)}@campus.local</span></div>
                    ${user.createdAt ? `<div class="info-row"><span class="info-label">注册时间</span><span class="info-value">${esc(cnDateTime(user.createdAt))}</span></div>` : ''}
                    <div class="info-row"><span class="info-label">账号状态</span><span class="info-value">${badge('已登录', 'green')}</span></div>
                </div>
            </section>
            <div class="profile-side">
                <div class="profile-shortcuts">
                    <button type="button" class="shortcut-btn" data-nav="messages">
                        <span class="service-icon">💬</span>
                        <span class="shortcut-copy"><strong>消息</strong><small>和同学一对一聊天</small></span>
                    </button>
                    <button type="button" class="shortcut-btn" data-nav="mail">
                        <span class="service-icon">📮</span>
                        <span class="shortcut-copy"><strong>邮箱</strong><small>收件箱与已发送</small></span>
                    </button>
                </div>
                <div class="server-card">
                    <h3>当前服务</h3>
                    <p>${esc(window.location.origin)} · ${esc(healthText)} · ${esc(modelText)}</p>
                </div>
                <div class="profile-logout">
                    <button type="button" class="logout-btn" data-action="logout">↪ 退出登录</button>
                    <p class="logout-hint">退出后会清除浏览器保存的登录令牌，并注销当前设备的登录状态。</p>
                </div>
            </div>
        </div>`;
    }

    function requestLogout() {
        state.confirm = {
            title: '退出登录？',
            message: '退出后需要重新输入账号和密码才能登录，本机保存的登录状态会被清除。',
            confirmLabel: '确认退出',
            danger: true,
            icon: '↪',
            onConfirm: async () => {
                try {
                    await api('/api/auth/logout', { method: 'POST' });
                } catch (_) {
                    // Even if the network logout fails, clear the local session.
                }
                clearSession('');
                toast('已退出登录', 'info');
            },
        };
        renderModal();
    }

    // ------------------------------------------------------------ service modal

    function serviceMeta(id) {
        return state.services.find((item) => item.id === id) || { id, name: id, subtitle: '' };
    }

    function defaultServiceUi(id) {
        if (id === 'classroom_booking') return { date: shDate(1), building: 'all', draft: null };
        if (id === 'timetable') return { anchor: shDate() };
        if (id === 'library') return { tab: 'books', query: '' };
        if (id === 'lost_found') return { filter: 'all', showForm: false };
        if (id === 'library_seat') return { date: shDate(1), areaId: null, slotIndex: 0 };
        if (id === 'repair' || id === 'network_repair') {
            return { optionId: id === 'network_repair' ? 'network' : '' };
        }
        return {};
    }

    async function openService(id) {
        if (id === 'messages') { await navigate('messages'); return; }
        if (id === 'campus_mail') { await navigate('mail'); return; }
        const meta = serviceMeta(id);
        state.confirm = null;
        state.compose = null;
        state.service = {
            id,
            title: meta.name || id,
            subtitle: meta.subtitle || '',
            icon: serviceIcon(id),
            loading: true,
            error: '',
            data: null,
            ui: defaultServiceUi(id),
        };
        render();
        await loadService();
        state.service && window.setTimeout(() => {
            const close = document.querySelector('[data-action="close-service"]');
            if (close) close.focus();
        }, 0);
    }

    function closeService() {
        state.service = null;
        render();
    }

    async function loadService() {
        const service = state.service;
        if (!service) return;
        service.loading = true;
        service.error = '';
        render();
        try {
            let data;
            if (service.id === 'classroom_booking') {
                data = await api(`/api/classrooms/availability?date=${encodeURIComponent(service.ui.date)}`);
                if (!service.ui.building || (service.ui.building !== 'all' && !(data.buildings || []).includes(service.ui.building))) {
                    service.ui.building = 'all';
                }
            } else if (service.id === 'my_bookings') {
                data = await api('/api/bookings');
            } else if (service.id === 'timetable') {
                data = await api(`/api/timetable/week?date=${encodeURIComponent(service.ui.anchor)}`);
            } else if (service.id === 'library') {
                const [books, loans] = await Promise.all([api('/api/library/books'), api('/api/library/loans')]);
                data = { books: books.books || [], loans: loans.loans || [] };
            } else if (service.id === 'campus_card') {
                data = await api('/api/campus-card');
            } else if (service.id === 'shuttle') {
                data = await api('/api/shuttle/routes');
            } else if (service.id === 'lost_found') {
                data = await api('/api/lost-found');
            } else if (service.id === 'library_seat') {
                const [availability, reservations] = await Promise.all([
                    api(`/api/library/seats/availability?date=${encodeURIComponent(service.ui.date)}`),
                    api('/api/library/seats/reservations'),
                ]);
                data = { availability, reservations: reservations.reservations || [] };
                const areas = availability.areas || [];
                if (!areas.some((area) => area.id === service.ui.areaId)) {
                    service.ui.areaId = areas.length ? areas[0].id : null;
                }
                const slotCount = (availability.slots || []).length;
                if (service.ui.slotIndex < 0 || service.ui.slotIndex >= slotCount) service.ui.slotIndex = 0;
            } else if (service.id === 'repair' || service.id === 'network_repair') {
                const [options, repairs] = await Promise.all([api('/api/repair-options'), api('/api/repairs')]);
                data = { options: options.options || [], repairs: repairs.repairs || [] };
                const ids = data.options.map((item) => item.id);
                if (!service.ui.optionId || !ids.includes(service.ui.optionId)) {
                    service.ui.optionId = data.options[0] ? data.options[0].id : '';
                }
            } else {
                throw new Error('这个服务暂未接入网页端');
            }
            if (state.service !== service) return;
            service.data = data;
        } catch (error) {
            if (state.service === service) service.error = error.message || '加载失败';
        } finally {
            if (state.service === service) {
                service.loading = false;
                render();
            }
        }
    }

    function renderServiceModal(service) {
        let body;
        if (service.loading && !service.data) {
            body = `<div class="service-loading">⏳ 正在加载${esc(service.title)}…</div>`;
        } else if (service.error && !service.data) {
            body = `<div class="service-error">${esc(service.error)}</div><div class="form-actions"><button type="button" class="btn btn-primary btn-sm" data-action="service-retry">重新加载</button></div>`;
        } else {
            body = renderServiceBody(service);
        }
        return `<div class="modal-backdrop">
            <section class="modal-card" role="dialog" aria-modal="true" aria-label="${esc(service.title)}">
                <div class="modal-header">
                    <div class="modal-icon" aria-hidden="true">${service.icon}</div>
                    <div class="modal-title-wrap"><h2>${esc(service.title)}</h2><p>${esc(service.subtitle || '')}${service.error && service.data ? ` · 上次刷新失败：${esc(service.error)}` : ''}</p></div>
                    <button type="button" class="icon-btn modal-close" data-action="close-service" aria-label="关闭">✕</button>
                </div>
                <div class="modal-body">${body}</div>
            </section>
        </div>`;
    }

    function renderServiceBody(service) {
        switch (service.id) {
            case 'classroom_booking': return renderClassroomBody(service);
            case 'my_bookings': return renderBookingsBody(service);
            case 'timetable': return renderTimetableBody(service);
            case 'library': return renderLibraryBody(service);
            case 'campus_card': return renderCampusCardBody(service);
            case 'shuttle': return renderShuttleBody(service);
            case 'lost_found': return renderLostFoundBody(service);
            case 'library_seat': return renderSeatBody(service);
            case 'repair':
            case 'network_repair': return renderRepairBody(service);
            default: return emptyState('📌', '该服务暂未接入', '请使用 Android 客户端或其他已接入服务。');
        }
    }

    // --------------------------------------------------------- classroom booking

    function renderClassroomBody(service) {
        const data = service.data || {};
        const ui = service.ui;
        const rooms = (data.classrooms || []).filter((room) => ui.building === 'all' || room.building === ui.building);
        let draftHtml = '';
        if (ui.draft) {
            const draft = ui.draft;
            draftHtml = `<div class="booking-draft">
                <div class="draft-copy"><strong>已选：${esc(draft.roomName)}</strong>${esc(data.date)} · ${esc(draft.start)}–${esc(draft.end)}</div>
                <form id="bookingForm">
                    <input id="bookingPurpose" maxlength="100" value="学习自习" placeholder="用途（如：小组讨论）" aria-label="预约用途">
                    <button type="submit" class="btn btn-primary btn-sm">确认预约</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-action="clear-booking-draft">取消</button>
                </form>
            </div>`;
        }
        const roomHtml = rooms.length ? `<div class="card-grid">${rooms.map((room) => `<article class="room-card">
            <h3>${esc(room.name)}</h3>
            <div class="room-meta">${esc(room.building)} · ${esc(room.floor)} 楼 · ${num(room.capacity)} 人${room.equipment && room.equipment.length ? ` · ${esc(room.equipment.join(' / '))}` : ''}</div>
            <div class="room-slots">${(room.slots || []).map((slot) => {
                const selected = ui.draft && ui.draft.roomId === room.id && ui.draft.start === slot.start && ui.draft.end === slot.end;
                return `<button type="button" class="slot-btn ${selected ? 'selected' : ''}" data-action="book-slot" data-room-id="${room.id}" data-room-name="${esc(room.name)}" data-start="${esc(slot.start)}" data-end="${esc(slot.end)}" ${slot.available ? '' : 'disabled'} title="${slot.available ? '点击选择这个时段' : '该时段已被预约'}">${esc(slot.start)}–${esc(slot.end)}</button>`;
            }).join('')}</div>
        </article>`).join('')}</div>` : emptyState('🏫', '这个条件下没有教室', '换一个日期或楼栋试试。');
        return `<div class="service-toolbar">
                <div class="toolbar-controls">
                    <label class="field"><span>预约日期</span><input id="classroomDate" type="date" value="${esc(ui.date)}" min="${shDate()}" max="${shDate(30)}"></label>
                    <label class="field"><span>楼栋</span><select id="classroomBuilding">
                        <option value="all" ${ui.building === 'all' ? 'selected' : ''}>全部楼栋</option>
                        ${(data.buildings || []).map((building) => `<option value="${esc(building)}" ${ui.building === building ? 'selected' : ''}>${esc(building)}</option>`).join('')}
                    </select></label>
                </div>
                <div class="service-summary">${esc(data.weekday || '')} · ${data.date || ''} · 共 ${rooms.length} 间教室</div>
            </div>
            ${draftHtml}
            ${roomHtml}`;
    }

    // ------------------------------------------------------------ my bookings

    function renderBookingsBody(service) {
        const bookings = (service.data && service.data.bookings) || [];
        if (!bookings.length) {
            return emptyState('📋', '还没有预约记录', '预约一间空教室后，你的记录会出现在这里。', '<button type="button" class="btn btn-primary btn-sm" data-service="classroom_booking" style="margin-top:10px;">去预约教室</button>');
        }
        const items = bookings.map((booking) => {
            const active = booking.status === 'active';
            return `<article class="record-card">
                <div class="record-main">
                    <h3>${esc(booking.classroomName || '教室')} ${badge(booking.status === 'active' ? '进行中' : '已取消', active ? 'green' : 'gray')}</h3>
                    <div class="record-sub">#${booking.id} · ${esc(booking.building || '')} ${esc(booking.roomNo || '')} · ${esc(booking.date || '')} ${esc(booking.weekday || '')}<br>${esc(booking.startTime || '')}–${esc(booking.endTime || '')} · 用途：${esc(booking.purpose || '—')}</div>
                </div>
                <div class="record-actions">${active ? `<button type="button" class="btn btn-danger-soft btn-sm" data-action="cancel-booking" data-id="${booking.id}">取消预约</button>` : ''}</div>
            </article>`;
        }).join('');
        return `<div class="service-toolbar"><span class="service-summary">共 ${bookings.length} 条预约 · 开始前可以取消</span><button type="button" class="btn btn-soft btn-sm" data-service="classroom_booking">＋ 新预约</button></div><div class="record-list">${items}</div>`;
    }

    // --------------------------------------------------------------- timetable

    function renderTimetableBody(service) {
        const data = service.data || {};
        const today = shDate();
        const days = data.days || [];
        const dayHtml = days.map((day) => `<div class="day-col ${day.date === today ? 'today' : ''}">
            <div class="day-head"><strong>${esc(day.weekday || '')}</strong><small>${esc(day.label || day.date || '')}${day.date === today ? ' · 今天' : ''}</small></div>
            ${(day.courses || []).length ? day.courses.map((course) => `<div class="course">
                <strong>${esc(course.name)}</strong>
                <small>${esc(course.startTime || '')}–${esc(course.endTime || '')}<br>${esc(course.location || '')}${course.teacher ? ` · ${esc(course.teacher)}` : ''}</small>
            </div>`).join('') : '<div class="day-free">无课程</div>'}
        </div>`).join('');
        return `<div class="service-toolbar">
                <div class="toolbar-controls">
                    <button type="button" class="btn btn-ghost btn-sm" data-action="timetable-shift" data-days="-7">← 上一周</button>
                    <button type="button" class="btn btn-soft btn-sm" data-action="timetable-today">回到本周</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-action="timetable-shift" data-days="7">下一周 →</button>
                </div>
                <div class="service-summary">${esc(data.weekStart || '')} 至 ${esc(data.weekEnd || '')}</div>
            </div>
            <div class="day-grid">${dayHtml}</div>`;
    }

    // ----------------------------------------------------------------- library

    function renderLibraryBody(service) {
        const data = service.data || {};
        const ui = service.ui;
        const books = data.books || [];
        const loans = data.loans || [];
        const tabs = `<div class="segmented" role="tablist" aria-label="图书借阅">
            <button type="button" class="${ui.tab === 'books' ? 'active' : ''}" data-action="library-tab" data-tab="books">馆藏图书 <span class="count">${books.length}</span></button>
            <button type="button" class="${ui.tab === 'loans' ? 'active' : ''}" data-action="library-tab" data-tab="loans">我的借阅 <span class="count">${loans.length}</span></button>
        </div>`;
        if (ui.tab === 'loans') {
            const rows = loans.length ? loans.map((loan) => {
                const returned = loan.status === 'returned';
                const tone = returned ? 'green' : (loan.overdue ? 'red' : 'blue');
                const active = loan.status === 'borrowed';
                return `<article class="record-card">
                    <div class="record-main">
                        <h3>《${esc(loan.bookTitle)}》 ${badge(loan.statusLabel || (returned ? '已归还' : '借阅中'), tone)}</h3>
                        <div class="record-sub">${esc(loan.author || '')} · ${esc(loan.category || '')}<br>借出 ${esc(String(loan.borrowedAt || '').slice(0, 10))} · 应还 ${esc(String(loan.dueDate || '').slice(0, 10))}${loan.returnedAt ? ` · 已归还 ${esc(String(loan.returnedAt).slice(0, 16).replace('T', ' '))}` : ''} · 已续借 ${num(loan.renewCount)}/${num(loan.maxRenewals)} 次</div>
                    </div>
                    <div class="record-actions">${active ? `<button type="button" class="btn btn-ghost btn-sm" data-action="loan-renew" data-id="${loan.id}" ${loan.canRenew ? '' : 'disabled'} title="${loan.overdue ? '已逾期，无法续借' : '每本仅可续借一次，延长 7 天'}">续借</button><button type="button" class="btn btn-primary btn-sm" data-action="loan-return" data-id="${loan.id}">归还</button>` : ''}</div>
                </article>`;
            }).join('') : emptyState('📖', '还没有借阅记录', '切换到“馆藏图书”借一本书看看吧。');
            return `<div class="service-toolbar">${tabs}<span class="service-summary">借期 14 天 · 每本可续借 1 次 · 逾期不可续借</span></div><div class="record-list">${rows}</div>`;
        }
        const query = (ui.query || '').trim();
        const filtered = query ? books.filter((book) => includesText([book.title, book.author, book.category, book.callNumber, book.description], query)) : books;
        const cards = filtered.length ? `<div class="book-grid">${filtered.map((book) => `<article class="book-card">
            <div class="book-title">《${esc(book.title)}》</div>
            <div class="book-author">${esc(book.author)} · ${esc(book.category)} · ${esc(book.callNumber)}</div>
            <p class="book-desc">${esc(book.description || '暂无简介')}</p>
            <div class="book-foot"><span class="availability">可借 <strong>${num(book.availableCopies)}</strong> / ${num(book.totalCopies)} 本</span><button type="button" class="btn btn-primary btn-xs" data-action="borrow-book" data-id="${book.id}" ${num(book.availableCopies) > 0 ? '' : 'disabled'}>${num(book.availableCopies) > 0 ? '借阅' : '暂无可借'}</button></div>
        </article>`).join('')}</div>` : emptyState('🔎', '没有找到可借图书', query ? '换一个关键词，或者在“我的借阅”里查看已借图书。' : '馆藏暂时为空。');
        return `<div class="service-toolbar">${tabs}<span class="service-summary">馆藏共 ${books.length} 种${query ? ` · 当前筛选 ${filtered.length} 种` : ''}</span></div>
            <form id="librarySearchForm" class="row-form" style="margin-bottom:12px;">
                <label class="field" style="flex:1 1 250px;"><span>搜索馆藏</span><input id="librarySearchInput" type="search" value="${esc(query)}" placeholder="书名、作者、分类或索书号" autocomplete="off"></label>
                <button type="submit" class="btn btn-soft btn-sm">搜索</button>
                ${query ? '<button type="button" class="btn btn-ghost btn-sm" data-action="clear-library-search">清空</button>' : ''}
            </form>
            ${cards}`;
    }

    // -------------------------------------------------------------- campus card

    function renderCampusCardBody(service) {
        const data = service.data || {};
        const card = data.card || {};
        const transactions = data.transactions || [];
        const txHtml = transactions.length ? transactions.map((item) => {
            const negative = num(item.amountCents) < 0;
            const amount = Math.abs(Number(item.amount || 0)).toFixed(2);
            return `<div class="tx-row">
                <div class="tx-copy"><strong>${esc(item.title)}</strong><small>${esc(cnDateTime(item.createdAt))}</small></div>
                <span class="tx-amount ${negative ? 'negative' : ''}">${negative ? '−' : '+'} ¥${amount}</span>
            </div>`;
        }).join('') : emptyState('🧾', '暂无交易记录', '');
        return `<div class="card-hero">
                <div class="card-label">校园一卡通 · 演示余额</div>
                <div class="card-balance">¥ ${Number(card.balance || 0).toFixed(2)}</div>
                <div class="card-number">${esc(card.cardNo || '—')}</div>
                <div class="card-holder">${esc(card.holder || state.user.displayName)} · ${esc(card.username || state.user.username)}</div>
            </div>
            <h3 class="subheading">模拟充值 <span class="count">仅更新演示余额，不会产生真实扣款</span></h3>
            <div class="topup-row">
                <button type="button" class="btn btn-soft btn-sm" data-action="card-topup" data-amount="20">充 20 元</button>
                <button type="button" class="btn btn-soft btn-sm" data-action="card-topup" data-amount="50">充 50 元</button>
                <button type="button" class="btn btn-soft btn-sm" data-action="card-topup" data-amount="100">充 100 元</button>
                <form id="topupForm">
                    <label class="field"><span>自定义金额（1–500 元）</span><input id="topupAmount" type="number" min="1" max="500" step="1" placeholder="输入整数金额"></label>
                    <button type="submit" class="btn btn-primary btn-sm">充值</button>
                </form>
            </div>
            <h3 class="subheading">交易记录 <span class="count">${transactions.length} 条</span></h3>
            <div class="tx-list">${txHtml}</div>`;
    }

    // ------------------------------------------------------------------ shuttle

    function timeChips(times, nowTime) {
        let foundNext = false;
        return (times || []).map((time) => {
            let cls = 'time-chip';
            if (!foundNext && nowTime && time >= nowTime) {
                cls += ' next';
                foundNext = true;
            }
            return `<span class="${cls}">${esc(time)}${cls.includes('next') ? ' · 下一班' : ''}</span>`;
        }).join('');
    }

    function renderShuttleBody(service) {
        const data = service.data || {};
        const nowTime = data.now ? String(data.now).slice(11, 16) : '';
        const routes = data.routes || [];
        const routeHtml = routes.map((route) => `<article class="shuttle-route">
            <h3>${esc(route.name)} <span class="muted" style="font-size:10.5px;font-weight:400;">约 ${num(route.durationMinutes)} 分钟</span></h3>
            <div class="route-stops">${(route.stops || []).map(esc).join(' → ')}</div>
            <div class="time-row"><span class="service-summary">去程</span>${timeChips(route.outboundTimes, nowTime)}</div>
            <div class="time-row"><span class="service-summary">返程</span>${timeChips(route.inboundTimes, nowTime)}</div>
        </article>`).join('');
        return `<div class="service-toolbar">
                <div class="service-summary">${esc(data.date || '')} ${esc(data.weekday || '')} · ${esc(nowTime)} · ${data.isWeekend ? '周末' : '工作日'}时刻</div>
                <span class="badge badge-blue">🕒 下一班高亮</span>
            </div>
            ${routeHtml || emptyState('🚌', '暂无校车线路', '请稍后再试。')}`;
    }

    // -------------------------------------------------------------- lost found

    function renderLostFoundBody(service) {
        const data = service.data || {};
        const ui = service.ui;
        const items = data.items || [];
        const counts = {
            all: items.length,
            lost: items.filter((item) => item.kind === 'lost').length,
            found: items.filter((item) => item.kind === 'found').length,
            mine: items.filter((item) => item.mine).length,
        };
        const filtered = items.filter((item) => {
            if (ui.filter === 'mine') return Boolean(item.mine);
            if (ui.filter === 'lost' || ui.filter === 'found') return item.kind === ui.filter;
            return true;
        });
        const filterHtml = `<div class="segmented" role="tablist" aria-label="失物招领筛选">
            <button type="button" class="${ui.filter === 'all' ? 'active' : ''}" data-action="lf-filter" data-filter="all">全部 <span class="count">${counts.all}</span></button>
            <button type="button" class="${ui.filter === 'lost' ? 'active' : ''}" data-action="lf-filter" data-filter="lost">寻物 <span class="count">${counts.lost}</span></button>
            <button type="button" class="${ui.filter === 'found' ? 'active' : ''}" data-action="lf-filter" data-filter="found">招领 <span class="count">${counts.found}</span></button>
            <button type="button" class="${ui.filter === 'mine' ? 'active' : ''}" data-action="lf-filter" data-filter="mine">我的发布 <span class="count">${counts.mine}</span></button>
        </div>`;
        const formHtml = ui.showForm ? `<form id="lostFoundForm" class="form-grid" style="border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:14px;background:#fbfdfc;">
            <label class="field"><span>类型</span><select id="lfKind"><option value="lost">寻物启事（我丢了东西）</option><option value="found">招领启事（我捡到东西）</option></select></label>
            <label class="field"><span>物品名称</span><input id="lfTitle" maxlength="80" placeholder="如：校园卡、蓝色水杯" required></label>
            <label class="field"><span>物品分类</span><select id="lfCategory"><option>证件</option><option>电子产品</option><option>书籍</option><option>衣物</option><option>钥匙</option><option>水杯</option><option>雨伞</option><option>其他</option></select></label>
            <label class="field"><span>地点</span><input id="lfLocation" maxlength="60" placeholder="如：图书馆一楼大厅" required></label>
            <label class="field"><span>丢失/拾取日期</span><input id="lfDate" type="date" value="${shDate()}" max="${shDate()}" required></label>
            <label class="field"><span>联系方式（可选）</span><input id="lfContact" maxlength="60" placeholder="站内账号或手机号"></label>
            <label class="field span-2"><span>详细描述（可选）</span><textarea id="lfDescription" maxlength="300" rows="2" placeholder="描述物品特征，方便失主或拾到者辨认"></textarea></label>
            <div class="form-actions span-2"><button type="submit" class="btn btn-primary btn-sm">发布信息</button><button type="button" class="btn btn-ghost btn-sm" data-action="lf-toggle-form">取消</button></div>
        </form>` : '';
        const cards = filtered.length ? `<div class="lost-grid">${filtered.map((item) => `<article class="lost-card">
            <div class="lost-top"><h3>${esc(item.title)}</h3>${badge(item.kindLabel || (item.kind === 'lost' ? '寻物启事' : '招领启事'), item.kind === 'lost' ? 'amber' : 'blue')}</div>
            <div class="lost-meta">${esc(item.category || '')} · ${esc(item.location || '')} · ${esc(item.eventDate || '')}</div>
            <div class="lost-desc">${esc(item.description || '暂无补充描述')}</div>
            <div class="lost-foot">
                <span>发布者：${esc(item.posterName || item.poster || '校园服务站')}${item.contact ? ` · 联系 ${esc(item.contact)}` : ''}${item.mine ? ' · 我的发布' : ''}</span>
                ${item.mine && item.status === 'open' ? `<button type="button" class="btn btn-ghost btn-xs" data-action="lf-close" data-id="${item.id}">标记已完结</button>` : badge(item.statusLabel || '', item.status === 'open' ? 'green' : 'gray')}
            </div>
        </article>`).join('')}</div>` : emptyState('🎒', '暂时没有符合条件的失物招领信息', '换一个筛选条件，或者发布一条新的寻物/招领信息。');
        return `<div class="service-toolbar">
                ${filterHtml}
                <button type="button" class="btn btn-primary btn-sm" data-action="lf-toggle-form">${ui.showForm ? '收起发布表' : '＋ 发布信息'}</button>
            </div>
            ${formHtml}${cards}`;
    }

    // ------------------------------------------------------------- library seat

    function renderSeatBody(service) {
        const data = service.data || {};
        const availability = data.availability || {};
        const reservations = data.reservations || [];
        const ui = service.ui;
        const slots = availability.slots || [];
        const areas = availability.areas || [];
        const area = areas.find((item) => item.id === ui.areaId) || areas[0];
        const slot = slots[ui.slotIndex] || slots[0] || { start: '', end: '' };
        let seatHtml = emptyState('🪑', '暂时没有座位数据', '请换一个日期试试。');
        if (area) {
            seatHtml = `<div class="seat-area-box">
                <div class="seat-area-head">${esc(area.name)} <small>${esc(area.floor)} 楼 · ${esc(area.description || '')}</small></div>
                <div class="seat-grid">${(area.seats || []).map((seat) => {
                    const stateSlot = (seat.slots || []).find((item) => item.start === slot.start && item.end === slot.end);
                    const free = stateSlot && stateSlot.available;
                    const title = `${seat.seatNo} · ${(seat.features || []).join(' / ') || '普通座位'} · ${free ? '可预约' : '已占用'}`;
                    return `<button type="button" class="seat-btn" data-action="reserve-seat" data-seat-id="${seat.id}" data-seat-no="${esc(seat.seatNo)}" ${free ? '' : 'disabled'} title="${esc(title)}">${esc(seat.seatNo)}</button>`;
                }).join('')}</div>
                <div class="seat-legend">可选时段：${esc(slot.start)}–${esc(slot.end)} · 划线的座位在该时段不可预约${area.seats && area.seats[0] && area.seats[0].features && area.seats[0].features.length ? ' · 悬停可看座位特点' : ''}</div>
            </div>`;
        }
        const reservationHtml = reservations.length ? `<div class="record-list">${reservations.map((item) => `<article class="record-card">
            <div class="record-main"><h3>${esc(item.seatNo || '座位')} ${badge(item.statusLabel || '已预约', item.status === 'active' ? 'green' : 'gray')}</h3><div class="record-sub">${esc(item.areaName || '')} · ${esc(item.floor || '')} 楼<br>${esc(item.date || '')} · ${esc(item.startTime || '')}–${esc(item.endTime || '')}</div></div>
            <div class="record-actions">${item.status === 'active' ? `<button type="button" class="btn btn-danger-soft btn-sm" data-action="cancel-seat" data-id="${item.id}">取消预约</button>` : ''}</div>
        </article>`).join('')}</div>` : `<p class="muted" style="font-size:11.5px;">还没有座位预约。</p>`;
        return `<div class="service-toolbar">
                <div class="toolbar-controls">
                    <label class="field"><span>日期</span><input id="seatDate" type="date" value="${esc(ui.date)}" min="${shDate()}" max="${shDate(7)}"></label>
                    <label class="field"><span>自习区域</span><select id="seatArea">${areas.map((item) => `<option value="${item.id}" ${item.id === ui.areaId ? 'selected' : ''}>${esc(item.name)}（${num(item.floor)} 楼）</option>`).join('')}</select></label>
                    <label class="field"><span>时段</span><select id="seatSlot">${slots.map((item, index) => `<option value="${index}" ${index === ui.slotIndex ? 'selected' : ''}>${esc(item.start)}–${esc(item.end)}</option>`).join('')}</select></label>
                </div>
                <div class="service-summary">${esc(availability.weekday || '')} · 点击可预约座位</div>
            </div>
            <div class="seat-layout">
                ${seatHtml}
                <div><h3 class="subheading" style="margin-top:0;">我的座位预约 <span class="count">${reservations.length}</span></h3>${reservationHtml}</div>
            </div>`;
    }

    // ------------------------------------------------------------------ repairs

    function renderRepairBody(service) {
        const data = service.data || {};
        const ui = service.ui;
        const options = data.options || [];
        const repairs = data.repairs || [];
        const formHtml = `<form id="repairForm" class="form-grid">
            <label class="field span-2"><span>报修项目</span><select id="repairOption">${options.map((option) => `<option value="${esc(option.id)}" ${option.id === ui.optionId ? 'selected' : ''}>${esc(option.label)}${option.requiresDescription ? '（需填写问题描述）' : ''}</option>`).join('')}</select></label>
            <label class="field span-2"><span>报修地点</span><input id="repairLocation" maxlength="100" placeholder="例如：恕园1号楼101" required></label>
            <label class="field span-2"><span>问题描述（部分项目必填）</span><textarea id="repairDescription" maxlength="500" rows="2" placeholder="简单描述一下问题，方便维修人员准备工具"></textarea></label>
            <div class="form-actions span-2"><button type="submit" class="btn btn-primary btn-sm">提交报修</button><small class="muted">提交后会生成报修记录，可在下方查看进度</small></div>
        </form>`;
        const recordHtml = repairs.length ? `<div class="record-list">${repairs.map((repair) => {
            const tone = repair.status === 'completed' ? 'green' : (repair.status === 'cancelled' ? 'gray' : (repair.status === 'in_progress' ? 'blue' : 'amber'));
            return `<article class="record-card">
                <div class="record-main"><h3>${esc(repair.optionLabel || '报修')} ${badge(repair.statusLabel || repair.status || '', tone)}</h3><div class="record-sub">#${repair.id} · ${esc(repair.location || '')}${repair.description ? ` · ${esc(repair.description)}` : ''}<br>${esc(cnDateTime(repair.createdAt))}</div></div>
            </article>`;
        }).join('')}</div>` : `<p class="muted" style="font-size:11.5px;">还没有报修记录。</p>`;
        return `<h3 class="subheading" style="margin-top:0;">填写报修信息</h3>
            ${formHtml}
            <h3 class="subheading">报修记录 <span class="count">${repairs.length}</span></h3>
            ${recordHtml}`;
    }

    // ------------------------------------------------------------------ agent

    function newAgentWelcome() {
        return {
            id: 1,
            role: 'assistant',
            content: AGENT_WELCOME,
            events: [],
            pending: null,
            pendingStatus: 'none',
            pendingError: '',
            warning: null,
            mode: null,
            link: null,
        };
    }

    function newAgentSessionId() {
        try {
            if (globalThis.crypto && typeof globalThis.crypto.randomUUID === 'function') {
                return globalThis.crypto.randomUUID();
            }
        } catch (_) { /* fall through for non-secure contexts */ }
        return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    }

    function agentLinkify(content) {
        const pattern = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|(https?:\/\/[^\s，。；、）)]+)/g;
        const text = String(content || '');
        let result = '';
        let last = 0;
        let match;
        while ((match = pattern.exec(text)) !== null) {
            result += esc(text.slice(last, match.index));
            const label = match[1] || match[3];
            const url = match[2] || match[3];
            result += `<a class="agent-md-link" href="${esc(url)}" target="_blank" rel="noreferrer">${esc(label)}</a>`;
            last = pattern.lastIndex;
        }
        result += esc(text.slice(last));
        return result;
    }

    function renderAgentPending(message) {
        const pending = message.pending;
        if (!pending) return '';
        const status = message.pendingStatus || 'pending';
        const details = Object.entries(pending.details || {}).map(([key, value]) => `<div class="agent-pending-detail"><span>${esc(key)}</span><strong>${esc(value)}</strong></div>`).join('');
        let footer = '';
        if (status === 'pending') {
            footer = `<div class="agent-pending-actions">
                    <button type="button" class="btn btn-primary btn-sm" data-action="agent-confirm" data-approved="true" data-message-id="${message.id}" ${state.agentBusy ? 'disabled' : ''}>${esc(pending.confirmLabel || '确认')}</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-action="agent-confirm" data-approved="false" data-message-id="${message.id}" ${state.agentBusy ? 'disabled' : ''}>${esc(pending.cancelLabel || '取消')}</button>
                </div>
                ${message.pendingError ? `<p class="agent-pending-error">${esc(message.pendingError)}</p>` : ''}`;
        } else if (status === 'processing') {
            footer = `<div class="agent-pending-status processing">正在提交…</div>`;
        } else if (status === 'confirmed') {
            footer = `<div class="agent-pending-status ok">✓ 已确认</div>`;
        } else if (status === 'cancelled') {
            footer = `<div class="agent-pending-status muted">已取消</div>`;
        } else {
            footer = `<div class="agent-pending-status failed">操作未成功</div>${message.pendingError ? `<p class="agent-pending-error">${esc(message.pendingError)}</p>` : ''}`;
        }
        return `<div class="agent-pending status-${esc(status)}">
            <div class="agent-pending-title"><span aria-hidden="true">📌</span>${esc(pending.title || '确认操作')}</div>
            ${pending.summary ? `<p class="agent-pending-summary">${esc(pending.summary)}</p>` : ''}
            ${details ? `<div class="agent-pending-details">${details}</div>` : ''}
            ${footer}
        </div>`;
    }

    function renderAgentMessage(message) {
        if (message.role === 'user') {
            return `<div class="agent-row user"><div class="agent-bubble user">${esc(message.content)}</div></div>`;
        }
        if (message.role === 'error') {
            return `<div class="agent-row assistant"><span class="agent-avatar" aria-hidden="true">✦</span><div class="agent-bubble agent-error">${esc(message.content || '请求失败')}</div></div>`;
        }
        const events = (message.events || []).length ? `<div class="agent-events">${message.events.map((event) => `<span class="agent-event ${event.ok ? 'ok' : 'fail'}">${event.ok ? '✓' : '✕'} ${esc(event.label || event.name || '')}</span>`).join('')}</div>` : '';
        const link = message.link ? `<button type="button" class="agent-link-btn" data-action="agent-link" data-target="${esc(message.link.target || '')}">${esc(message.link.label || '打开')} →</button>` : '';
        const warning = message.warning ? `<p class="agent-warning">ℹ️ ${esc(message.warning)}</p>` : '';
        const meta = message.mode ? `<div class="agent-message-meta">${message.mode === 'model' ? '本地模型' : '规则模式'}</div>` : '';
        return `<div class="agent-row assistant">
            <span class="agent-avatar" aria-hidden="true">✦</span>
            <div class="agent-column">
                <div class="agent-bubble assistant">
                    ${events}
                    <div class="agent-text">${agentLinkify(message.content)}</div>
                </div>
                ${link}
                ${message.pending ? renderAgentPending(message) : ''}
                ${warning}
                ${meta}
            </div>
        </div>`;
    }

    function renderAgentSuggestions() {
        return `<div class="agent-suggestions">
            <span class="agent-suggest-label">试试这样问我</span>
            <div class="agent-suggest-grid">
                ${AGENT_PROMPTS.map((prompt) => `<button type="button" class="agent-suggest" data-action="agent-suggest" data-prompt="${esc(prompt)}" ${state.agentBusy ? 'disabled' : ''}>${esc(prompt)} <span aria-hidden="true">→</span></button>`).join('')}
            </div>
        </div>`;
    }

    function renderAgentView() {
        const modeLabel = state.health && state.health.ollama && state.health.ollama.mode === 'model'
            ? '本地模型已就绪'
            : '规则模式可用';
        return `<div class="agent-page">
            <section class="agent-panel">
                <div class="agent-head">
                    <div class="agent-identity">
                        <span class="agent-avatar large" aria-hidden="true">✦</span>
                        <div><h2>师大智服助手</h2><p class="agent-status"><span class="status-dot"></span>${esc(modeLabel)} · 用自然语言办理校园服务</p></div>
                    </div>
                    <button type="button" class="btn btn-ghost btn-sm" data-action="agent-reset" ${state.agentBusy ? 'disabled' : ''}>＋ 新对话</button>
                </div>
                <div class="agent-messages" id="agentMessages" aria-live="polite">
                    ${state.agentMessages.map(renderAgentMessage).join('')}
                    ${state.agentBusy ? '<div class="agent-row assistant agent-typing"><span class="agent-avatar" aria-hidden="true">✦</span><div class="agent-bubble assistant">正在思考…</div></div>' : ''}
                </div>
                ${state.agentMessages.length <= 1 ? renderAgentSuggestions() : ''}
                <form class="agent-composer" id="agentForm">
                    <textarea id="agentInput" maxlength="2000" rows="1" placeholder="问点什么，比如：课表、预约、报修、借书" aria-label="对智能助手说" ${state.agentBusy ? 'disabled' : ''}>${esc(state.agentInput)}</textarea>
                    <div class="agent-composer-side">
                        <span class="agent-charcount" id="agentCount">${state.agentInput.length}/2000</span>
                        <button type="submit" id="agentSendBtn" class="btn btn-primary btn-sm" ${state.agentBusy || !state.agentInput.trim() ? 'disabled' : ''}>${state.agentBusy ? '思考中…' : '发送'}</button>
                    </div>
                </form>
                <p class="agent-disclaimer">AI 可能会出错，重要信息（预约、金额、联系方式）请到对应服务页确认。</p>
            </section>
        </div>`;
    }

    function updateAgentComposerDom() {
        const count = document.getElementById('agentCount');
        if (count) count.textContent = `${state.agentInput.length}/2000`;
        const button = document.getElementById('agentSendBtn');
        if (button) {
            button.disabled = state.agentBusy || !state.agentInput.trim();
            button.textContent = state.agentBusy ? '思考中…' : '发送';
        }
        const input = document.getElementById('agentInput');
        if (input) {
            input.style.height = 'auto';
            input.style.height = `${Math.min(input.scrollHeight || 44, 130)}px`;
        }
    }

    async function sendAgentMessage(textOverride) {
        if (state.agentBusy) return;
        const raw = textOverride !== undefined ? textOverride : state.agentInput;
        const text = String(raw || '').trim();
        if (!text) return;
        if (!state.agentSessionId) state.agentSessionId = newAgentSessionId();
        state.agentMessages.push({
            id: state.agentNextId++,
            role: 'user',
            content: text,
            events: [],
            pending: null,
            pendingStatus: 'none',
            pendingError: '',
            warning: null,
            link: null,
            mode: null,
        });
        state.agentInput = '';
        state.agentBusy = true;
        if (state.view === 'agent') render();
        try {
            const response = await api('/api/agent/chat', {
                method: 'POST',
                body: { sessionId: state.agentSessionId, message: text },
            });
            if (response.sessionId) state.agentSessionId = response.sessionId;
            state.agentMessages.push({
                id: state.agentNextId++,
                role: 'assistant',
                content: response.reply || '',
                events: response.events || [],
                pending: response.pendingAction || null,
                pendingStatus: response.pendingAction ? 'pending' : 'none',
                pendingError: '',
                warning: response.warning || null,
                mode: response.mode || null,
                link: response.link || null,
            });
            state.agentBusy = false;
            if (state.view === 'agent' && state.user) render();
        } catch (error) {
            state.agentMessages.push({
                id: state.agentNextId++,
                role: 'error',
                content: error.message || '请求失败，请稍后再试',
                events: [],
                pending: null,
                pendingStatus: 'none',
                pendingError: '',
                warning: null,
                link: null,
                mode: null,
            });
            state.agentBusy = false;
            if (state.view === 'agent' && state.user) render();
            toast(error.message || '请求失败', 'error');
        }
    }

    function resetAgentConversation() {
        if (state.agentBusy) return;
        state.agentSessionId = newAgentSessionId();
        state.agentMessages = [newAgentWelcome()];
        state.agentNextId = 2;
        state.agentInput = '';
        render();
    }

    async function confirmAgentPending(messageId, approved) {
        if (state.agentBusy) return;
        const message = state.agentMessages.find((item) => item.id === Number(messageId));
        if (!message || !message.pending || message.pendingStatus !== 'pending') return;
        state.agentBusy = true;
        message.pendingStatus = 'processing';
        message.pendingError = '';
        if (state.view === 'agent') render();
        try {
            const result = await api('/api/agent/confirm', {
                method: 'POST',
                body: { sessionId: state.agentSessionId, actionId: message.pending.id, approved },
            });
            const status = !result.approved || result.status === 'cancelled'
                ? 'cancelled'
                : (result.status === 'confirmed' ? 'confirmed' : 'failed');
            message.pendingStatus = status;
            message.pendingError = status === 'failed' ? (result.reply || '操作没有成功') : '';
            state.agentMessages.push({
                id: state.agentNextId++,
                role: status === 'failed' ? 'error' : 'assistant',
                content: result.reply || '',
                events: [],
                pending: null,
                pendingStatus: 'none',
                pendingError: '',
                warning: null,
                link: result.link || null,
                mode: null,
            });
            state.agentBusy = false;
            if (state.view === 'agent' && state.user) render();
        } catch (error) {
            const statusCode = num(error.status);
            if (statusCode === 404 || statusCode === 409) {
                message.pendingStatus = 'failed';
                message.pendingError = error.message || '操作未成功';
                state.agentMessages.push({
                    id: state.agentNextId++,
                    role: 'error',
                    content: error.message || '操作未成功',
                    events: [],
                    pending: null,
                    pendingStatus: 'none',
                    pendingError: '',
                    warning: null,
                    link: null,
                    mode: null,
                });
            } else {
                message.pendingStatus = 'pending';
                message.pendingError = error.message || '网络请求失败，请重试';
            }
            state.agentBusy = false;
            if (state.view === 'agent' && state.user) render();
            toast(error.message || '操作失败', 'error');
        }
    }

    async function openAgentTarget(target) {
        if (!target) return;
        if (target === 'library_loans') {
            await openService('library');
            if (state.service && state.service.id === 'library') {
                state.service.ui.tab = 'loans';
                render();
            }
            return;
        }
        if (target === 'repair_records') {
            await openService('repair');
            return;
        }
        if (['classroom_booking', 'my_bookings', 'timetable', 'repair', 'network_repair', 'library', 'lost_found', 'campus_card', 'shuttle', 'library_seat'].includes(target)) {
            await openService(target);
            return;
        }
        toast(`这个入口暂未支持：${target}`, 'info');
    }

    // ------------------------------------------------------------ modal shell

    function renderConfirmModal(confirm) {
        return `<div class="modal-backdrop">
            <section class="modal-card modal-sm" role="alertdialog" aria-modal="true" aria-label="${esc(confirm.title)}">
                <div class="modal-header">
                    <div class="modal-icon" aria-hidden="true">${confirm.icon || '❔'}</div>
                    <div class="modal-title-wrap"><h2>${esc(confirm.title)}</h2></div>
                </div>
                <div class="modal-body"><p style="white-space:pre-line; margin:0;">${esc(confirm.message || '')}</p></div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-ghost" data-action="confirm-cancel">取消</button>
                    <button type="button" class="btn ${confirm.danger ? 'btn-danger' : 'btn-primary'}" data-action="confirm-ok">${esc(confirm.confirmLabel || '确认')}</button>
                </div>
            </section>
        </div>`;
    }

    function renderModal() {
        let html = '';
        if (state.confirm) html = renderConfirmModal(state.confirm);
        else if (state.compose) html = renderComposeModal();
        else if (state.service) html = renderServiceModal(state.service);
        modalRoot.innerHTML = html;
        document.body.classList.toggle('modal-open', Boolean(html));
    }

    function closeTopModal() {
        if (state.confirm) {
            state.confirm = null;
            renderModal();
            return;
        }
        if (state.compose) {
            if (!state.compose.busy) {
                state.compose = null;
                renderModal();
            }
            return;
        }
        if (state.service) closeService();
    }

    // ---------------------------------------------------------- service actions

    async function topupCard(amount) {
        const service = state.service;
        if (!service || service.id !== 'campus_card' || service.ui.topupBusy) return;
        const value = Number(amount);
        if (!Number.isInteger(value) || value < 1 || value > 500) {
            toast('请输入 1–500 的整数金额', 'error');
            return;
        }
        service.ui.topupBusy = true;
        try {
            await api('/api/campus-card/topup', { method: 'POST', body: { amount: value } });
            toast(`已模拟充值 ${value} 元`);
            await loadService();
        } catch (error) {
            toast(error.message || '充值失败', 'error');
        } finally {
            if (state.service && state.service.id === 'campus_card') state.service.ui.topupBusy = false;
        }
    }

    function askConfirm(config) {
        state.confirm = config;
        state.compose = null;
        renderModal();
    }

    async function refreshThreadNow() {
        const peer = state.activePeer;
        if (!peer) return;
        try {
            const fresh = await api(`/api/messages/with/${encodeURIComponent(peer)}`);
            if (state.view !== 'messages' || state.activePeer !== peer) return;
            state.thread = fresh;
            state.threadError = '';
            if ((fresh.messages || []).some((message) => !message.mine && !message.readAt)) {
                try {
                    await api(`/api/messages/with/${encodeURIComponent(peer)}/read`, { method: 'POST' });
                    state.conv.list = state.conv.list.map((item) => item.peer && item.peer.username === peer ? { ...item, unreadCount: 0 } : item);
                    state.conv.unreadTotal = state.conv.list.reduce((sum, item) => sum + num(item.unreadCount), 0);
                    state.badges.messages = state.conv.unreadTotal;
                } catch (_) { /* keep unread marker for later */ }
            }
            render();
        } catch (error) {
            toast(error.message || '刷新会话失败', 'error');
        }
    }

    // ---------------------------------------------------------------- events

    document.addEventListener('click', async (event) => {
        if (event.target && event.target.classList && event.target.classList.contains('modal-backdrop')) {
            closeTopModal();
            return;
        }
        const demo = event.target.closest('[data-demo-user]');
        if (demo) {
            const username = demo.dataset.demoUser;
            const account = DEMO_ACCOUNTS.find((item) => item[0] === username);
            if (account) {
                state.authMode = 'login';
                state.authError = '';
                state.authNotice = '';
                state.authForm.username = account[0];
                state.authForm.password = account[2];
                render();
                toast(`已填入 ${account[1]} 的演示账号，点击登录即可`, 'info');
            }
            return;
        }
        const nav = event.target.closest('[data-nav]');
        if (nav) {
            await navigate(nav.dataset.nav);
            return;
        }
        const serviceButton = event.target.closest('[data-service]');
        if (serviceButton) {
            if (!serviceButton.disabled) await openService(serviceButton.dataset.service);
            return;
        }
        const button = event.target.closest('[data-action]');
        if (!button || button.disabled) return;
        const action = button.dataset.action;
        const data = button.dataset;
        try {
            if (action === 'auth-mode') {
                state.authMode = data.mode === 'register' ? 'register' : 'login';
                state.authError = '';
                state.authNotice = '';
                render();
            } else if (action === 'close-service') {
                closeService();
            } else if (action === 'service-retry') {
                await loadService();
            } else if (action === 'reload-home') {
                await bootstrapApp();
            } else if (action === 'clear-booking-draft') {
                if (state.service) {
                    state.service.ui.draft = null;
                    render();
                }
            } else if (action === 'book-slot') {
                if (!state.service || state.service.id !== 'classroom_booking') return;
                state.service.ui.draft = {
                    roomId: Number(data.roomId),
                    roomName: data.roomName || '教室',
                    date: state.service.ui.date,
                    start: data.start,
                    end: data.end,
                };
                render();
            } else if (action === 'cancel-booking') {
                const id = Number(data.id);
                askConfirm({
                    title: '取消这条预约？',
                    message: '取消后，该教室时段会重新开放给其他同学。',
                    confirmLabel: '确认取消', danger: true, icon: '🗓️',
                    onConfirm: async () => {
                        await api(`/api/bookings/${id}`, { method: 'DELETE' });
                        toast('预约已取消');
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'timetable-shift') {
                if (!state.service) return;
                state.service.ui.anchor = addDays(state.service.ui.anchor, Number(data.days || 0));
                await loadService();
            } else if (action === 'timetable-today') {
                if (!state.service) return;
                state.service.ui.anchor = shDate();
                await loadService();
            } else if (action === 'library-tab') {
                if (!state.service) return;
                state.service.ui.tab = data.tab === 'loans' ? 'loans' : 'books';
                render();
            } else if (action === 'clear-library-search') {
                if (!state.service) return;
                state.service.ui.query = '';
                render();
            } else if (action === 'borrow-book') {
                const id = Number(data.id);
                const service = state.service;
                if (!service) return;
                const book = (service.data.books || []).find((item) => item.id === id);
                if (!book) return;
                askConfirm({
                    title: '借阅这本书？',
                    message: `《${book.title}》\n借期 14 天，每本可续借 1 次。`,
                    confirmLabel: '确认借阅', icon: '📚',
                    onConfirm: async () => {
                        await api('/api/library/loans', { method: 'POST', body: { bookId: id } });
                        toast(`已借阅《${book.title}》`);
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'loan-renew') {
                const id = Number(data.id);
                askConfirm({
                    title: '申请续借？',
                    message: '续借成功后应还日期延长 7 天，每本图书仅可续借 1 次。',
                    confirmLabel: '确认续借', icon: '🔁',
                    onConfirm: async () => {
                        await api(`/api/library/loans/${id}/renew`, { method: 'POST' });
                        toast('续借成功，应还日期已延长 7 天');
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'loan-return') {
                const id = Number(data.id);
                askConfirm({
                    title: '归还这本书？',
                    message: '确认后借阅记录会标记为已归还，可借复本数立即恢复。',
                    confirmLabel: '确认归还', icon: '📚',
                    onConfirm: async () => {
                        await api(`/api/library/loans/${id}/return`, { method: 'POST' });
                        toast('图书已归还');
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'card-topup') {
                await topupCard(data.amount);
            } else if (action === 'lf-filter') {
                if (!state.service) return;
                state.service.ui.filter = ['lost', 'found', 'mine'].includes(data.filter) ? data.filter : 'all';
                render();
            } else if (action === 'lf-toggle-form') {
                if (!state.service) return;
                state.service.ui.showForm = !state.service.ui.showForm;
                render();
            } else if (action === 'lf-close') {
                const id = Number(data.id);
                askConfirm({
                    title: '标记这条信息为已完结？',
                    message: '标记后其他同学会看到“已完结”，信息仍会保留在列表中。',
                    confirmLabel: '标记已完结', icon: '✅',
                    onConfirm: async () => {
                        await api(`/api/lost-found/${id}/close`, { method: 'POST' });
                        toast('已标记为已完结');
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'reserve-seat') {
                const service = state.service;
                if (!service) return;
                const availability = service.data.availability || {};
                const area = (availability.areas || []).find((item) => item.id === service.ui.areaId) || (availability.areas || [])[0];
                const slot = (availability.slots || [])[service.ui.slotIndex] || (availability.slots || [])[0];
                if (!area || !slot) return;
                const seat = (area.seats || []).find((item) => item.id === Number(data.seatId));
                if (!seat) return;
                askConfirm({
                    title: '预约这个座位？',
                    message: `${area.name} · ${seat.seatNo}\n${service.ui.date} ${slot.start}–${slot.end}`,
                    confirmLabel: '确认预约', icon: '🪑',
                    onConfirm: async () => {
                        await api('/api/library/seats/reservations', {
                            method: 'POST',
                            body: { seatId: seat.id, date: service.ui.date, startTime: slot.start, endTime: slot.end },
                        });
                        toast(`已预约 ${area.name} ${seat.seatNo}`);
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'cancel-seat') {
                const id = Number(data.id);
                askConfirm({
                    title: '取消这条座位预约？',
                    message: '取消后该座位时段会重新开放，你仍可以预约其他时段。',
                    confirmLabel: '确认取消', danger: true, icon: '🪑',
                    onConfirm: async () => {
                        await api(`/api/library/seats/reservations/${id}`, { method: 'DELETE' });
                        toast('座位预约已取消');
                        if (state.service) await loadService();
                    },
                });
            } else if (action === 'mail-refresh') {
                await loadMailbox();
            } else if (action === 'mail-compose') {
                openCompose();
            } else if (action === 'mail-tab') {
                state.mailTab = data.tab === 'sent' ? 'sent' : 'inbox';
                state.openedMail = null;
                state.mailDetailError = '';
                render();
            } else if (action === 'open-mail') {
                await openMailById(Number(data.id));
            } else if (action === 'mail-back') {
                state.openedMail = null;
                state.mailDetailError = '';
                render();
            } else if (action === 'mail-reply') {
                if (state.openedMail) {
                    const subject = state.openedMail.subject || '';
                    openCompose({
                        to: state.openedMail.sender.username,
                        subject: subject.startsWith('Re:') ? subject : `Re: ${subject}`.slice(0, 120),
                    });
                }
            } else if (action === 'mail-delete') {
                requestDeleteMail();
            } else if (action === 'close-compose') {
                if (state.compose && !state.compose.busy) {
                    state.compose = null;
                    renderModal();
                }
            } else if (action === 'compose-find-user') {
                await findComposeContacts();
            } else if (action === 'compose-pick-user') {
                if (state.compose) {
                    state.compose.to = data.username || '';
                    state.compose.contacts = null;
                    state.compose.contactError = '';
                    renderModal();
                }
            } else if (action === 'logout') {
                requestLogout();
            } else if (action === 'confirm-ok') {
                const pending = state.confirm;
                if (!pending) return;
                state.confirm = null;
                renderModal();
                if (pending.onConfirm) await pending.onConfirm();
            } else if (action === 'confirm-cancel') {
                state.confirm = null;
                renderModal();
            } else if (action === 'open-peer') {
                if (state.view === 'messages') await openConversation(data.username);
            } else if (action === 'close-thread') {
                await closeThread();
            } else if (action === 'thread-refresh') {
                await refreshThreadNow();
            } else if (action === 'agent-reset') {
                resetAgentConversation();
            } else if (action === 'agent-suggest') {
                await sendAgentMessage(data.prompt || '');
            } else if (action === 'agent-confirm') {
                await confirmAgentPending(Number(data.messageId), data.approved === 'true');
            } else if (action === 'agent-link') {
                await openAgentTarget(data.target || '');
            }
        } catch (error) {
            toast(error.message || '操作失败', 'error');
        }
    });

    document.addEventListener('change', async (event) => {
        const target = event.target;
        if (!target || !target.id) return;
        const service = state.service;
        try {
            if (target.id === 'classroomDate' && service && service.id === 'classroom_booking' && target.value) {
                service.ui.date = target.value;
                service.ui.draft = null;
                service.data = null;
                await loadService();
            } else if (target.id === 'classroomBuilding' && service && service.id === 'classroom_booking') {
                service.ui.building = target.value || 'all';
                service.ui.draft = null;
                render();
            } else if (target.id === 'seatDate' && service && service.id === 'library_seat' && target.value) {
                service.ui.date = target.value;
                service.ui.areaId = null;
                service.ui.slotIndex = 0;
                service.data = null;
                await loadService();
            } else if (target.id === 'seatArea' && service && service.id === 'library_seat') {
                service.ui.areaId = Number(target.value);
                render();
            } else if (target.id === 'seatSlot' && service && service.id === 'library_seat') {
                service.ui.slotIndex = Number(target.value);
                render();
            } else if (target.id === 'repairOption' && service) {
                service.ui.optionId = target.value;
            }
        } catch (error) {
            toast(error.message || '加载失败', 'error');
        }
    });

    document.addEventListener('input', (event) => {
        const target = event.target;
        if (!target || !target.id) return;
        if (target.id === 'authUsername') state.authForm.username = target.value;
        else if (target.id === 'authDisplayName') state.authForm.displayName = target.value;
        else if (target.id === 'authPassword') state.authForm.password = target.value;
        else if (target.id === 'serviceSearch') {
            state.serviceQuery = target.value;
            updateServiceGrid();
        } else if (target.id === 'messageSearchInput') {
            state.msgQuery = target.value;
            if (!target.value.trim()) {
                state.msgSearch = null;
                state.msgSearchError = '';
                const results = document.querySelector('.conv-pane .search-results');
                if (results) results.remove();
            }
        } else if (target.id === 'messageInput') {
            state.messageDraft = target.value;
            updateComposerDom();
        } else if (target.id === 'agentInput') {
            state.agentInput = target.value;
            updateAgentComposerDom();
        } else if (target.id === 'composeTo' && state.compose) {
            state.compose.to = target.value;
            state.compose.contacts = null;
            const box = document.getElementById('composeContacts');
            if (box) box.innerHTML = '';
        } else if (target.id === 'composeSubject' && state.compose) {
            state.compose.subject = target.value;
        } else if (target.id === 'composeBody' && state.compose) {
            state.compose.body = target.value;
        }
    });

    document.addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.target;
        if (!form || !form.id) return;
        try {
            if (form.id === 'authForm') {
                state.authForm.username = document.getElementById('authUsername')?.value || '';
                state.authForm.password = document.getElementById('authPassword')?.value || '';
                if (document.getElementById('authDisplayName')) state.authForm.displayName = document.getElementById('authDisplayName').value;
                await submitAuth();
            } else if (form.id === 'messageSearchForm') {
                state.msgQuery = document.getElementById('messageSearchInput')?.value || state.msgQuery;
                await submitMessageSearch();
            } else if (form.id === 'messageForm') {
                state.messageDraft = document.getElementById('messageInput')?.value || state.messageDraft;
                await sendMessage();
            } else if (form.id === 'mailComposeForm') {
                await submitCompose();
            } else if (form.id === 'bookingForm') {
                const service = state.service;
                if (!service || service.id !== 'classroom_booking' || !service.ui.draft) return;
                const draft = service.ui.draft;
                const purpose = (document.getElementById('bookingPurpose')?.value || '').trim() || '学习自习';
                await api('/api/bookings', {
                    method: 'POST',
                    body: {
                        classroomId: draft.roomId,
                        date: service.ui.date,
                        startTime: draft.start,
                        endTime: draft.end,
                        purpose,
                    },
                });
                toast(`已预约 ${draft.roomName} · ${draft.start}–${draft.end}`);
                service.ui.draft = null;
                await loadService();
            } else if (form.id === 'librarySearchForm') {
                if (!state.service) return;
                state.service.ui.query = (document.getElementById('librarySearchInput')?.value || '').trim();
                state.service.ui.tab = 'books';
                render();
            } else if (form.id === 'topupForm') {
                const input = document.getElementById('topupAmount');
                await topupCard(input ? input.value : '');
            } else if (form.id === 'lostFoundForm') {
                const service = state.service;
                if (!service || service.id !== 'lost_found') return;
                const payload = {
                    kind: document.getElementById('lfKind')?.value || 'lost',
                    title: (document.getElementById('lfTitle')?.value || '').trim(),
                    category: document.getElementById('lfCategory')?.value || '其他',
                    location: (document.getElementById('lfLocation')?.value || '').trim(),
                    eventDate: document.getElementById('lfDate')?.value || shDate(),
                    description: (document.getElementById('lfDescription')?.value || '').trim(),
                    contact: (document.getElementById('lfContact')?.value || '').trim(),
                };
                await api('/api/lost-found', { method: 'POST', body: payload });
                toast('信息已发布');
                service.ui.showForm = false;
                service.ui.filter = 'all';
                await loadService();
            } else if (form.id === 'repairForm') {
                const service = state.service;
                if (!service || (service.id !== 'repair' && service.id !== 'network_repair')) return;
                const optionId = document.getElementById('repairOption')?.value || '';
                const location = (document.getElementById('repairLocation')?.value || '').trim();
                const description = (document.getElementById('repairDescription')?.value || '').trim();
                if (!optionId) {
                    toast('请选择报修项目', 'error');
                    return;
                }
                await api('/api/repairs', { method: 'POST', body: { optionId, location, description } });
                toast('报修已提交，可在下方查看记录');
                service.ui.optionId = optionId;
                await loadService();
            } else if (form.id === 'agentForm') {
                state.agentInput = document.getElementById('agentInput')?.value || state.agentInput;
                await sendAgentMessage();
            }
        } catch (error) {
            toast(error.message || '操作失败', 'error');
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeTopModal();
            return;
        }
        if (event.target && event.target.id === 'messageInput' && event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            const form = document.getElementById('messageForm');
            if (form) form.requestSubmit();
        }
        if (event.target && event.target.id === 'agentInput' && event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            const form = document.getElementById('agentForm');
            if (form) form.requestSubmit();
        }
    });

    // -------------------------------------------------------------------- init

    async function init() {
        if (state.token) {
            try {
                const data = await api('/api/auth/me', { allowUnauthorized: true });
                state.user = data.user;
                state.view = 'home';
                render();
                await bootstrapApp();
            } catch (error) {
                state.token = '';
                localStorage.removeItem(TOKEN_KEY);
                state.user = null;
                state.authNotice = error.message || '登录已过期，请重新登录';
                render();
            }
        } else {
            render();
        }
    }

    window.setInterval(() => { if (state.user) refreshBadges(); }, 12000);
    window.setInterval(() => { pollThread(); }, 4000);
    init();
})();
