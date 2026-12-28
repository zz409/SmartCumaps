(() => {
    'use strict';

    const API_BASE = '/api/admin';
    const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    const REPAIR_ORDER = ['submitted', 'in_progress', 'completed', 'cancelled'];

    const VIEW_META = {
        overview: {
            title: '管理总览',
            subtitle: '掌握教室预约、后勤报修、图书借阅与账户的实时情况',
        },
        bookings: {
            title: '教室预约管理',
            subtitle: '查看全部预约记录，处理需要取消的预约',
        },
        repairs: {
            title: '后勤报修管理',
            subtitle: '跟进报修进度，从待处理到完成',
        },
        library: {
            title: '图书借阅管理',
            subtitle: '管理借阅记录、续借归还和馆藏图书',
        },
        accounts: {
            title: '账户管理',
            subtitle: '查看所有注册账户与使用情况',
        },
    };

    const REPAIR_STATUS = {
        submitted: { label: '待处理', tone: 'amber' },
        in_progress: { label: '处理中', tone: 'blue' },
        completed: { label: '已完成', tone: 'green' },
        cancelled: { label: '已取消', tone: 'gray' },
    };

    const BOOKING_STATUS = {
        active: { label: '进行中', tone: 'green' },
        cancelled: { label: '已取消', tone: 'gray' },
    };

    const state = {
        view: viewFromHash(),
        loaded: false,
        loading: true,
        loadingData: false,
        refreshing: false,
        error: null,
        lastUpdated: null,
        libraryTab: 'loans',
        data: { bookings: [], repairs: [], loans: [], books: [], accounts: [] },
        filters: {
            bookingsStatus: 'all',
            bookingsQuery: '',
            repairsStatus: 'all',
            repairsQuery: '',
            loansStatus: 'all',
            loansQuery: '',
            booksQuery: '',
            accountsQuery: '',
        },
    };

    const appRoot = document.getElementById('app');
    const modalRoot = document.getElementById('modalRoot');
    const toastRoot = document.getElementById('toastRoot');
    const sidebar = document.getElementById('sidebar');
    const sidebarBackdrop = document.getElementById('sidebarBackdrop');
    const refreshButton = document.getElementById('refreshButton');
    const refreshIcon = document.getElementById('refreshIcon');
    const menuButton = document.getElementById('menuButton');
    const pageTitle = document.getElementById('pageTitle');
    const pageSubtitle = document.getElementById('pageSubtitle');
    const connectionPill = document.getElementById('connectionPill');
    const connectionText = document.getElementById('connectionText');
    const updatedAt = document.getElementById('updatedAt');

    let modalState = null;

    // ------------------------------------------------------------------ utils

    const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

    function escapeHtml(value) {
        return String(value ?? '').replace(/[&<>"']/g, (char) => ESCAPES[char]);
    }

    function icon(name, extraClass = '') {
        return `<svg class="icon ${extraClass}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
    }

    function number(value) {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : 0;
    }

    function pad2(value) {
        return String(value).padStart(2, '0');
    }

    function dateParts(iso) {
        const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
        if (!match) {
            return null;
        }
        return { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
    }

    function cnDate(iso) {
        const parts = dateParts(iso);
        return parts ? `${parts.month}月${parts.day}日` : (iso || '—');
    }

    function cnWeekday(iso) {
        const parts = dateParts(iso);
        if (!parts) {
            return '';
        }
        return WEEKDAYS[new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay()];
    }

    function cnDateTime(iso) {
        const parts = dateParts(iso);
        if (!parts) {
            return iso || '—';
        }
        const timeMatch = /T(\d{2}):(\d{2})/.exec(String(iso));
        const time = timeMatch ? ` ${timeMatch[1]}:${timeMatch[2]}` : '';
        return `${parts.month}月${parts.day}日${time}`;
    }

    function shanghaiToday() {
        try {
            const parts = new Intl.DateTimeFormat('en-CA', {
                timeZone: 'Asia/Shanghai',
                year: 'numeric',
                month: '2-digit',
                day: '2-digit',
            }).formatToParts(new Date());
            const read = (type) => (parts.find((part) => part.type === type) || {}).value || '';
            return `${read('year')}-${read('month')}-${read('day')}`;
        } catch (_) {
            return new Date().toISOString().slice(0, 10);
        }
    }

    function daysFromToday(iso) {
        const today = shanghaiToday();
        const a = dateParts(today);
        const b = dateParts(iso);
        if (!a || !b) {
            return 0;
        }
        const todayUtc = Date.UTC(a.year, a.month - 1, a.day);
        const targetUtc = Date.UTC(b.year, b.month - 1, b.day);
        return Math.round((targetUtc - todayUtc) / 86400000);
    }

    function addDays(iso, days) {
        const parts = dateParts(iso);
        if (!parts) {
            return iso;
        }
        const date = new Date(Date.UTC(parts.year, parts.month - 1, parts.day + days));
        return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}-${pad2(date.getUTCDate())}`;
    }

    function timeLabel(date) {
        if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
            return '';
        }
        return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    }

    function includesText(fields, query) {
        const needle = String(query || '').trim().toLowerCase();
        if (!needle) {
            return true;
        }
        return fields.filter(Boolean).join(' ').toLowerCase().includes(needle);
    }

    function viewFromHash() {
        const raw = location.hash.replace(/^#\/?/, '').split('?')[0];
        return Object.prototype.hasOwnProperty.call(VIEW_META, raw) ? raw : 'overview';
    }

    function bookingStatusMeta(status) {
        return BOOKING_STATUS[status] || { label: status || '未知', tone: 'gray' };
    }

    function repairStatusMeta(status) {
        return REPAIR_STATUS[status] || { label: status || '未知', tone: 'gray' };
    }

    function loanStatusMeta(loan) {
        if (loan.status === 'returned') {
            return { label: '已归还', tone: 'green' };
        }
        if (loan.overdue) {
            return { label: '已逾期', tone: 'red' };
        }
        return { label: '借阅中', tone: 'blue' };
    }

    function dueRelativeText(loan) {
        const days = daysFromToday(loan.dueDate);
        if (days < 0) {
            return `已逾期 ${Math.abs(days)} 天`;
        }
        if (days === 0) {
            return '今天到期';
        }
        if (days === 1) {
            return '明天到期';
        }
        return `还有 ${days} 天`;
    }

    function badge(label, tone) {
        return `<span class="badge badge-${tone}">${escapeHtml(label)}</span>`;
    }

    function ownerLabel(value) {
        const raw = String(value || '').trim().replace(/^@/, '');
        if (!raw) return '未知用户';
        return raw === 'me' ? '旧版演示' : `@${raw}`;
    }

    function emptyState(iconName, title, text, actionHtml = '') {
        return `<div class="empty">
            <div class="empty-icon">${icon(iconName)}</div>
            <strong>${escapeHtml(title)}</strong>
            <span>${escapeHtml(text)}</span>
            ${actionHtml}
        </div>`;
    }

    function bookHue(book) {
        const source = `${book.category || ''}${book.title || ''}`;
        let hash = 0;
        for (const char of source) {
            hash = ((hash * 31) + (char.codePointAt(0) || 0)) >>> 0;
        }
        return hash % 360;
    }

    // ---------------------------------------------------------------- requests

    function detailMessage(detail) {
        if (typeof detail === 'string') {
            return detail;
        }
        if (Array.isArray(detail)) {
            return detail
                .map((item) => {
                    const message = item && (item.msg || item.message);
                    return message ? String(message) : '';
                })
                .filter(Boolean)
                .join('；') || '请求参数有误';
        }
        return '';
    }

    async function apiRequest(path, options = {}) {
        const config = { method: options.method || 'GET', headers: { Accept: 'application/json' } };
        if (options.body !== undefined) {
            config.headers['Content-Type'] = 'application/json';
            config.body = JSON.stringify(options.body);
        }
        let response;
        try {
            response = await fetch(`${API_BASE}${path}`, config);
        } catch (_) {
            throw new Error('无法连接管理服务，请确认后端已启动');
        }
        const text = await response.text();
        let data = null;
        if (text) {
            try {
                data = JSON.parse(text);
            } catch (_) {
                data = null;
            }
        }
        if (!response.ok) {
            const message = detailMessage(data && data.detail) || `请求失败（HTTP ${response.status}）`;
            throw new Error(message);
        }
        return data || {};
    }

    async function loadData({ quiet = false } = {}) {
        if (state.loadingData) {
            return;
        }
        state.loadingData = true;
        if (!quiet) {
            state.refreshing = true;
        }
        updateRefreshIndicator();
        try {
            const [bookings, repairs, loans, books, accounts] = await Promise.all([
                apiRequest('/bookings'),
                apiRequest('/repairs'),
                apiRequest('/loans'),
                apiRequest('/books'),
                apiRequest('/accounts'),
            ]);
            state.data = {
                bookings: bookings.bookings || [],
                repairs: repairs.repairs || [],
                loans: loans.loans || [],
                books: books.books || [],
                accounts: accounts.accounts || [],
            };
            state.loaded = true;
            state.error = null;
            state.lastUpdated = new Date();
        } catch (error) {
            state.error = error.message || '加载数据失败';
            if (state.loaded || !quiet) {
                showToast(state.error, 'error');
            }
        } finally {
            state.loading = false;
            state.loadingData = false;
            state.refreshing = false;
            updateRefreshIndicator();
            render();
        }
    }

    // ---------------------------------------------------------------- feedback

    function showToast(message, type = 'success') {
        const tone = type === 'error' ? 'error' : (type === 'info' ? 'info' : 'success');
        const toast = document.createElement('div');
        toast.className = `toast toast-${tone}`;
        toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
        const iconName = tone === 'error' ? 'alert' : (tone === 'info' ? 'doc' : 'check');
        toast.innerHTML = `<span class="toast-icon">${icon(iconName, 'icon-sm')}</span><span>${escapeHtml(message)}</span>`;
        while (toastRoot.children.length >= 4) {
            toastRoot.firstElementChild.remove();
        }
        toastRoot.appendChild(toast);
        window.setTimeout(() => {
            toast.classList.add('is-leaving');
            window.setTimeout(() => toast.remove(), 230);
        }, 3600);
    }

    // ------------------------------------------------------------------ modal

    function openModal({
        title,
        subtitle = '',
        bodyHtml = '',
        confirmLabel = '确认',
        cancelLabel = '取消',
        tone = 'primary',
        large = false,
        hideCancel = false,
        onConfirm = null,
        onOpen = null,
    }) {
        if (modalState) {
            modalState.forceClose();
        }
        const lastFocus = document.activeElement;
        modalRoot.innerHTML = `<div class="modal-backdrop">
            <div class="modal-panel ${large ? 'is-wide' : ''}" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
                <div class="modal-header">
                    <div>
                        <h2>${escapeHtml(title)}</h2>
                        ${subtitle ? `<p class="modal-subtitle">${escapeHtml(subtitle)}</p>` : ''}
                    </div>
                    <button type="button" class="modal-close" data-modal-close aria-label="关闭">${icon('close', 'icon-sm')}</button>
                </div>
                <div class="modal-body">${bodyHtml}</div>
                <div class="modal-error" data-modal-error></div>
                <div class="modal-footer">
                    ${hideCancel ? '' : `<button type="button" class="btn btn-ghost" data-modal-cancel>${escapeHtml(cancelLabel)}</button>`}
                    <button type="button" class="btn ${tone === 'danger' ? 'btn-danger' : 'btn-primary'}" data-modal-primary>${escapeHtml(confirmLabel)}</button>
                </div>
            </div>
        </div>`;

        const backdrop = modalRoot.querySelector('.modal-backdrop');
        const panel = modalRoot.querySelector('.modal-panel');
        const errorBox = panel.querySelector('[data-modal-error]');
        const primaryButton = panel.querySelector('[data-modal-primary]');
        const cancelButton = panel.querySelector('[data-modal-cancel]');
        const closeButton = panel.querySelector('[data-modal-close]');
        let busy = false;

        function destroy() {
            modalRoot.innerHTML = '';
            document.body.classList.remove('modal-open');
            modalState = null;
            if (lastFocus && typeof lastFocus.focus === 'function' && lastFocus.isConnected) {
                lastFocus.focus();
            }
        }

        modalState = {
            isBusy: () => busy,
            close: () => {
                if (!busy) {
                    destroy();
                }
            },
            forceClose: destroy,
        };

        function showModalError(message) {
            errorBox.textContent = message;
            errorBox.classList.add('show');
        }

        function setBusy(nextBusy) {
            busy = nextBusy;
            primaryButton.disabled = nextBusy;
            if (cancelButton) {
                cancelButton.disabled = nextBusy;
            }
            closeButton.disabled = nextBusy;
        }

        function requestClose() {
            if (!busy) {
                destroy();
            }
        }

        backdrop.addEventListener('click', (event) => {
            if (event.target === backdrop) {
                requestClose();
            }
        });
        closeButton.addEventListener('click', requestClose);
        if (cancelButton) {
            cancelButton.addEventListener('click', requestClose);
        }
        primaryButton.addEventListener('click', async () => {
            if (busy) {
                return;
            }
            if (!onConfirm) {
                destroy();
                return;
            }
            setBusy(true);
            errorBox.classList.remove('show');
            try {
                await onConfirm(panel);
                destroy();
            } catch (error) {
                setBusy(false);
                showModalError(error && error.message ? error.message : '操作失败，请稍后重试');
            }
        });

        document.body.classList.add('modal-open');
        if (typeof onOpen === 'function') {
            onOpen(panel, { primaryButton, close: requestClose, setError: showModalError });
        }
        const firstField = panel.querySelector('.modal-body input, .modal-body textarea');
        if (firstField) {
            window.setTimeout(() => firstField.focus(), 30);
        } else {
            window.setTimeout(() => primaryButton.focus(), 30);
        }
    }

    // ------------------------------------------------------------------ header

    function updateHeader() {
        const meta = VIEW_META[state.view];
        pageTitle.textContent = meta.title;
        pageSubtitle.textContent = meta.subtitle;
        document.title = `${meta.title} · 管理端`;
        const offline = Boolean(state.error);
        connectionPill.classList.toggle('offline', offline);
        if (!state.loaded && !offline) {
            connectionText.textContent = '正在连接';
        } else {
            connectionText.textContent = offline ? '连接异常' : '数据已连接';
        }
        updatedAt.textContent = state.lastUpdated ? `最后同步 ${timeLabel(state.lastUpdated)}` : '正在同步…';
    }

    function updateRefreshIndicator() {
        if (!refreshButton || !refreshIcon) {
            return;
        }
        refreshButton.disabled = state.refreshing || state.loadingData;
        refreshIcon.classList.toggle('spin', state.refreshing);
        updateHeader();
    }

    function updateNav() {
        document.querySelectorAll('.nav-item').forEach((button) => {
            const active = button.dataset.view === state.view;
            button.classList.toggle('active', active);
            if (active) {
                button.setAttribute('aria-current', 'page');
            } else {
                button.removeAttribute('aria-current');
            }
        });
    }

    function openSidebar() {
        sidebar.classList.add('open');
        sidebarBackdrop.classList.add('show');
    }

    function closeSidebar() {
        sidebar.classList.remove('open');
        sidebarBackdrop.classList.remove('show');
    }

    function setView(view) {
        if (!Object.prototype.hasOwnProperty.call(VIEW_META, view)) {
            view = 'overview';
        }
        closeSidebar();
        if (state.view === view) {
            window.scrollTo({ top: 0, behavior: 'smooth' });
            render();
            return;
        }
        state.view = view;
        closeSidebar();
        window.scrollTo({ top: 0 });
        const targetHash = `#/${view}`;
        if (location.hash !== targetHash) {
            location.hash = targetHash;
        } else {
            render();
        }
    }

    // --------------------------------------------------------------- filtering

    function filterBookings() {
        const filter = state.filters.bookingsStatus;
        const query = state.filters.bookingsQuery;
        return state.data.bookings
            .filter((booking) => filter === 'all' || booking.status === filter)
            .filter((booking) => includesText(
                [`#${booking.id}`, booking.classroomName, booking.building, booking.roomNo, booking.purpose, booking.date, booking.requester],
                query,
            ))
            .sort((a, b) => {
                if (a.status !== b.status) {
                    return a.status === 'active' ? -1 : 1;
                }
                const aKey = `${a.date} ${a.startTime}`;
                const bKey = `${b.date} ${b.startTime}`;
                return a.status === 'active'
                    ? aKey.localeCompare(bKey) || a.id - b.id
                    : bKey.localeCompare(aKey) || b.id - a.id;
            });
    }

    function bookingCounts() {
        return {
            all: state.data.bookings.length,
            active: state.data.bookings.filter((item) => item.status === 'active').length,
            cancelled: state.data.bookings.filter((item) => item.status === 'cancelled').length,
        };
    }

    function filterRepairs() {
        const filter = state.filters.repairsStatus;
        const query = state.filters.repairsQuery;
        return state.data.repairs
            .filter((repair) => filter === 'all' || repair.status === filter)
            .filter((repair) => includesText(
                [`#${repair.id}`, repair.optionLabel, repair.location, repair.description, repair.reporter],
                query,
            ))
            .sort((a, b) => {
                const order = { in_progress: 0, submitted: 1, completed: 2, cancelled: 3 };
                const byStatus = (order[a.status] ?? 9) - (order[b.status] ?? 9);
                return byStatus || String(b.createdAt).localeCompare(String(a.createdAt));
            });
    }

    function repairCounts() {
        const counts = { all: state.data.repairs.length };
        REPAIR_ORDER.forEach((status) => {
            counts[status] = state.data.repairs.filter((item) => item.status === status).length;
        });
        return counts;
    }

    function loansWithFlag() {
        return state.data.loans.map((loan) => ({
            ...loan,
            _overdue: loan.status === 'borrowed' && Boolean(loan.overdue),
        }));
    }

    function filterLoans() {
        const filter = state.filters.loansStatus;
        const query = state.filters.loansQuery;
        return loansWithFlag()
            .filter((loan) => {
                if (filter === 'all') return true;
                if (filter === 'borrowed') return loan.status === 'borrowed';
                if (filter === 'overdue') return loan.status === 'borrowed' && loan.overdue;
                if (filter === 'returned') return loan.status === 'returned';
                return true;
            })
            .filter((loan) => includesText(
                [`#${loan.id}`, `#${loan.bookId}`, loan.bookTitle, loan.author, loan.category, loan.user],
                query,
            ))
            .sort((a, b) => {
                const aActive = a.status === 'borrowed';
                const bActive = b.status === 'borrowed';
                if (aActive !== bActive) {
                    return aActive ? -1 : 1;
                }
                if (aActive) {
                    return String(a.dueDate).localeCompare(String(b.dueDate)) || a.id - b.id;
                }
                return String(b.returnedAt || b.dueDate).localeCompare(String(a.returnedAt || a.dueDate)) || b.id - a.id;
            });
    }

    function loanCounts() {
        const active = state.data.loans.filter((loan) => loan.status === 'borrowed');
        return {
            all: state.data.loans.length,
            borrowed: active.length,
            overdue: active.filter((loan) => loan.overdue).length,
            returned: state.data.loans.length - active.length,
        };
    }

    function filterBooks() {
        return state.data.books.filter((book) => includesText(
            [book.title, book.author, book.category, book.callNumber, book.description],
            state.filters.booksQuery,
        ));
    }

    function filterAccounts() {
        return state.data.accounts.filter((account) => includesText(
            [
                `#${account.id}`,
                account.username,
                account.displayName,
                account.emailAddress,
                account.createdAt,
            ],
            state.filters.accountsQuery,
        ));
    }

    // ---------------------------------------------------------------- render

    function render({ preserveFocus = false } = {}) {
        const active = document.activeElement;
        const activeId = active && active.id ? active.id : null;
        const selection = active && typeof active.selectionStart === 'number'
            ? { start: active.selectionStart, end: active.selectionEnd }
            : null;

        updateNav();
        updateHeader();

        if (!state.loaded) {
            if (state.error) {
                appRoot.innerHTML = `<div class="error-state">
                    <div class="error-icon">${icon('alert', 'icon-lg')}</div>
                    <h2>管理服务暂时不可用</h2>
                    <p>${escapeHtml(state.error)}</p>
                    <button type="button" class="btn btn-primary" data-action="retry">${icon('refresh')}重新连接</button>
                </div>`;
            } else {
                appRoot.innerHTML = `<div class="initial-loader"><div class="spinner"></div><span>正在连接管理服务…</span></div>`;
            }
            return;
        }

        let html = '';
        if (state.error) {
            html += `<div class="inline-error"><span>${escapeHtml(state.error)}</span><button type="button" class="btn btn-sm btn-ghost" data-action="retry">${icon('refresh', 'icon-xs')}重试</button></div>`;
        }
        html += renderView();
        appRoot.innerHTML = html;

        if (preserveFocus && activeId) {
            const target = document.getElementById(activeId);
            if (target) {
                target.focus();
                if (selection && typeof target.setSelectionRange === 'function') {
                    try {
                        target.setSelectionRange(selection.start, selection.end);
                    } catch (_) {
                        // ignore fields that don't support selection ranges
                    }
                }
            }
        }
    }

    function renderView() {
        switch (state.view) {
            case 'bookings':
                return renderBookingsView();
            case 'repairs':
                return renderRepairsView();
            case 'library':
                return renderLibraryView();
            case 'accounts':
                return renderAccountsView();
            case 'overview':
            default:
                return renderOverviewView();
        }
    }

    // ---------------------------------------------------------------- overview

    function renderOverviewView() {
        const data = state.data;
        const today = shanghaiToday();
        const activeBookings = data.bookings.filter((booking) => booking.status === 'active');
        const todayBookings = activeBookings.filter((booking) => booking.date === today);
        const pendingRepairs = data.repairs.filter((repair) => repair.status === 'submitted' || repair.status === 'in_progress');
        const submittedRepairs = pendingRepairs.filter((repair) => repair.status === 'submitted').length;
        const inProgressRepairs = pendingRepairs.filter((repair) => repair.status === 'in_progress').length;
        const activeLoans = loansWithFlag().filter((loan) => loan.status === 'borrowed');
        const overdueLoans = activeLoans.filter((loan) => loan.overdue);
        const totalCopies = data.books.reduce((sum, book) => sum + number(book.totalCopies), 0);
        const availableCopies = data.books.reduce((sum, book) => sum + number(book.availableCopies), 0);

        const stats = `
            <section class="stats-grid" aria-label="数据概览">
                <button type="button" class="stat-card tone-green" data-action="goto" data-view="bookings">
                    <div class="stat-top"><span class="stat-label">进行中预约</span><span class="stat-icon">${icon('calendar')}</span></div>
                    <div class="stat-value">${activeBookings.length}</div>
                    <p class="stat-note">今日 <strong>${todayBookings.length}</strong> 场 · 共 ${data.bookings.length} 条记录</p>
                </button>
                <button type="button" class="stat-card tone-amber" data-action="goto" data-view="repairs">
                    <div class="stat-top"><span class="stat-label">待处理报修</span><span class="stat-icon">${icon('wrench')}</span></div>
                    <div class="stat-value">${pendingRepairs.length}</div>
                    <p class="stat-note">待处理 <strong>${submittedRepairs}</strong> · 处理中 <strong>${inProgressRepairs}</strong></p>
                </button>
                <button type="button" class="stat-card tone-blue" data-action="goto" data-view="library">
                    <div class="stat-top"><span class="stat-label">借阅中</span><span class="stat-icon">${icon('book')}</span></div>
                    <div class="stat-value">${activeLoans.length}</div>
                    <p class="stat-note">其中逾期 <strong>${overdueLoans.length}</strong> 本 · 查看全部借阅</p>
                </button>
                <button type="button" class="stat-card tone-purple" data-action="goto" data-view="library">
                    <div class="stat-top"><span class="stat-label">馆藏图书</span><span class="stat-icon">${icon('layers')}</span></div>
                    <div class="stat-value">${data.books.length}</div>
                    <p class="stat-note">共 <strong>${totalCopies}</strong> 册 · 可借 <strong>${availableCopies}</strong> 册</p>
                </button>
            </section>`;

        const invoice = pendingRepairs
            .slice()
            .sort((a, b) => {
                if (a.status !== b.status) {
                    return a.status === 'submitted' ? -1 : 1;
                }
                return String(b.createdAt).localeCompare(String(a.createdAt));
            })
            .slice(0, 4);

        const pendingPanel = `<section class="panel">
            <div class="panel-head">
                <div class="panel-title-group">
                    <h2>待处理报修</h2>
                    <p class="panel-sub">优先处理新提交和正在进行的报修</p>
                </div>
                <button type="button" class="text-btn" data-action="goto" data-view="repairs">查看全部 ${icon('chevron', 'icon-xs')}</button>
            </div>
            <div class="panel-body">
                ${invoice.length ? `<div class="task-list">${invoice.map((repair) => {
                    const meta = repairStatusMeta(repair.status);
                    return `<div class="task-row">
                        <div class="task-icon">${icon('wrench')}</div>
                        <div class="task-main">
                            <div class="task-title">${escapeHtml(repair.optionLabel)} ${badge(meta.label, meta.tone)}</div>
                            <div class="task-meta">${escapeHtml(repair.location)}${repair.description ? ` · ${escapeHtml(repair.description)}` : ''}</div>
                        </div>
                        <div class="task-side">
                            <small>#${repair.id}</small>
                            <small>${escapeHtml(cnDateTime(repair.createdAt))}</small>
                        </div>
                    </div>`;
                }).join('')}</div>` : emptyState('check', '没有待处理报修', '所有报修都已处理完成，或暂时没有新的报修。')}
            </div>
        </section>`;

        const dueLoans = activeLoans
            .slice()
            .sort((a, b) => String(a.dueDate).localeCompare(String(b.dueDate)) || a.id - b.id)
            .slice(0, 4);

        const loanPanel = `<section class="panel">
            <div class="panel-head">
                <div class="panel-title-group">
                    <h2>借阅提醒</h2>
                    <p class="panel-sub">优先关注已逾期和即将到期的图书</p>
                </div>
                <button type="button" class="text-btn" data-action="goto" data-view="library">查看借阅 ${icon('chevron', 'icon-xs')}</button>
            </div>
            <div class="panel-body">
                ${dueLoans.length ? `<div class="task-list">${dueLoans.map((loan) => {
                    const status = loanStatusMeta(loan);
                    return `<div class="task-row">
                        <div class="task-icon" style="background: ${loan.overdue ? 'var(--red-soft)' : 'var(--blue-soft)'}; color: ${loan.overdue ? 'var(--red)' : 'var(--blue)'};">${icon('book')}</div>
                        <div class="task-main">
                            <div class="task-title">《${escapeHtml(loan.bookTitle)}》 ${loan.overdue ? badge(status.label, status.tone) : ''}</div>
                            <div class="task-meta">${escapeHtml(loan.author)} · 借阅人 ${escapeHtml(ownerLabel(loan.user))}</div>
                        </div>
                        <div class="due-line ${loan.overdue ? 'overdue' : ''}">
                            <strong>${escapeHtml(cnDate(loan.dueDate))} ${escapeHtml(cnWeekday(loan.dueDate))}</strong>
                            <span>${escapeHtml(dueRelativeText(loan))}</span>
                        </div>
                    </div>`;
                }).join('')}</div>` : emptyState('book', '暂无借阅中的图书', '当学生借阅图书后，这里会显示最近的借阅提醒。')}
            </div>
        </section>`;

        const upcoming = activeBookings
            .filter((booking) => booking.date >= today)
            .slice()
            .sort((a, b) => `${a.date} ${a.startTime}`.localeCompare(`${b.date} ${b.startTime}`) || a.id - b.id)
            .slice(0, 4);

        const bookingPanel = `<section class="panel">
            <div class="panel-head">
                <div class="panel-title-group">
                    <h2>近期教室预约</h2>
                    <p class="panel-sub">按时间顺序展示接下来的教室预约</p>
                </div>
                <button type="button" class="text-btn" data-action="goto" data-view="bookings">查看全部 ${icon('chevron', 'icon-xs')}</button>
            </div>
            <div class="panel-body">
                ${upcoming.length ? `<div class="task-list">${upcoming.map((booking) => {
                    const parts = dateParts(booking.date) || { month: '', day: '' };
                    return `<div class="task-row">
                        <div class="date-tile"><b>${parts.month}/${parts.day}</b><small>${escapeHtml(booking.weekday || cnWeekday(booking.date))}</small></div>
                        <div class="task-main">
                            <div class="task-title">${escapeHtml(booking.classroomName)}</div>
                            <div class="task-meta">${escapeHtml(booking.purpose)} · ${escapeHtml(booking.building)}</div>
                        </div>
                        <div class="task-side">
                            <small>${escapeHtml(booking.startTime)}–${escapeHtml(booking.endTime)}</small>
                            <small>#${booking.id}</small>
                        </div>
                    </div>`;
                }).join('')}</div>` : emptyState('door', '暂无近期教室预约', '当学生预约教室后，预约会出现在这里。', `<button type="button" class="btn btn-ghost btn-sm" data-action="goto" data-view="bookings">查看预约记录</button>`)}
            </div>
        </section>`;

        const counts = repairCounts();
        const totalRepairs = counts.all;
        const donutColors = { submitted: '#d99a3f', in_progress: '#5c8bb8', completed: '#2d9774', cancelled: '#aab7b0' };
        let cursor = 0;
        const gradientParts = [];
        REPAIR_ORDER.forEach((status) => {
            const count = counts[status] || 0;
            if (!count || !totalRepairs) return;
            const start = (cursor / totalRepairs) * 100;
            cursor += count;
            const end = (cursor / totalRepairs) * 100;
            gradientParts.push(`${donutColors[status]} ${start}% ${end}%`);
        });
        const donutBackground = gradientParts.length ? `conic-gradient(${gradientParts.join(', ')})` : '#e5eee8';
        const legend = REPAIR_ORDER.map((status) => `<div class="legend-row">
                <span class="legend-dot" style="background: ${donutColors[status]}"></span>
                <span class="legend-label">${escapeHtml(repairStatusMeta(status).label)}</span>
                <span class="legend-count">${counts[status] || 0}</span>
            </div>`).join('');

        const donutPanel = `<section class="panel">
            <div class="panel-head">
                <div class="panel-title-group">
                    <h2>报修处理分布</h2>
                    <p class="panel-sub">按当前报修状态统计</p>
                </div>
                <span class="badge badge-teal">实时</span>
            </div>
            <div class="panel-body">
                <div class="donut-layout">
                    <div class="donut" style="background: ${donutBackground}" aria-label="报修状态分布">
                        <div class="donut-center"><b>${totalRepairs}</b><span>条报修</span></div>
                    </div>
                    <div class="legend">${legend}</div>
                </div>
            </div>
        </section>`;

        return `${stats}<div class="dash-grid">${pendingPanel}${loanPanel}${bookingPanel}${donutPanel}</div>`;
    }

    // ---------------------------------------------------------------- bookings

    function renderBookingsView() {
        const counts = bookingCounts();
        const filters = [
            { value: 'all', label: '全部', count: counts.all },
            { value: 'active', label: '进行中', count: counts.active },
            { value: 'cancelled', label: '已取消', count: counts.cancelled },
        ];
        const items = filterBookings();
        const filterHtml = filters.map((item) => `<button type="button" class="${state.filters.bookingsStatus === item.value ? 'active' : ''}" data-action="set-filter" data-scope="bookings" data-value="${item.value}">${escapeHtml(item.label)} <span class="count">${item.count}</span></button>`).join('');
        const filteredEmpty = state.filters.bookingsStatus !== 'all' || state.filters.bookingsQuery.trim() !== '';

        const tableHtml = items.length ? `<div class="table-wrap">
            <table class="admin-table">
                <thead><tr><th>预约编号</th><th>预约人</th><th>教室</th><th>日期与时间</th><th>用途</th><th>状态</th><th class="col-actions">操作</th></tr></thead>
                <tbody>${items.map((booking) => {
                    const status = bookingStatusMeta(booking.status);
                    return `<tr>
                        <td class="col-id"><span class="id-chip">#${booking.id}</span></td>
                        <td><div class="cell-main">${escapeHtml(ownerLabel(booking.requester))}</div></td>
                        <td><div class="cell-main">${escapeHtml(booking.classroomName)}</div><div class="cell-sub">${escapeHtml(booking.building)} · ${escapeHtml(booking.roomNo)}</div></td>
                        <td><div class="cell-main cell-time">${escapeHtml(cnDate(booking.date))} ${escapeHtml(booking.weekday || cnWeekday(booking.date))}</div><div class="cell-sub">${escapeHtml(booking.startTime)}–${escapeHtml(booking.endTime)}</div></td>
                        <td><div class="cell-main cell-truncate" title="${escapeHtml(booking.purpose)}">${escapeHtml(booking.purpose || '—')}</div></td>
                        <td>${badge(status.label, status.tone)}</td>
                        <td class="col-actions">${booking.status === 'active'
                            ? `<button type="button" class="btn btn-sm btn-danger-soft" data-action="booking-cancel" data-id="${booking.id}">${icon('close', 'icon-xs')}取消预约</button>`
                            : `<span class="muted">—</span>`}</td>
                    </tr>`;
                }).join('')}</tbody>
            </table>
        </div>` : emptyState(iconNameForBookingEmpty(filteredEmpty), filteredEmpty ? '没有符合条件的预约' : '还没有教室预约', filteredEmpty ? '换个筛选条件或搜索关键词试试。' : '学生通过工作台或智能助手预约教室后，记录会出现在这里。',
            filteredEmpty ? `<button type="button" class="btn btn-ghost btn-sm" data-action="clear-filter" data-scope="bookings">清除筛选条件</button>` : '');

        return `<div class="view-stack">
            <div class="toolbar">
                <div class="toolbar-left">
                    <div class="segmented" role="tablist" aria-label="按预约状态筛选">${filterHtml}</div>
                </div>
                <div class="toolbar-right">
                    <label class="search-box" for="bookingsSearch">
                        ${icon('search')}
                        <input id="bookingsSearch" type="search" value="${escapeHtml(state.filters.bookingsQuery)}" placeholder="搜索教室、用途、预约人或编号" autocomplete="off">
                    </label>
                </div>
            </div>
            <section class="panel table-panel">
                <div class="table-meta"><span>当前显示 <strong>${items.length}</strong> 条 · 共 <strong>${counts.all}</strong> 条预约记录</span><span>取消后，该教室时段会重新开放</span></div>
                ${tableHtml}
            </section>
        </div>`;
    }

    function iconNameForBookingEmpty(filtered) {
        return filtered ? 'search' : 'calendar';
    }

    // ----------------------------------------------------------------- repairs

    function renderRepairsView() {
        const counts = repairCounts();
        const filters = [
            { value: 'all', label: '全部' },
            ...REPAIR_ORDER.map((status) => ({ value: status, label: repairStatusMeta(status).label })),
        ];
        const items = filterRepairs();
        const filteredEmpty = state.filters.repairsStatus !== 'all' || state.filters.repairsQuery.trim() !== '';
        const filterHtml = filters.map((item) => `<button type="button" class="${state.filters.repairsStatus === item.value ? 'active' : ''}" data-action="set-filter" data-scope="repairs" data-value="${item.value}">${escapeHtml(item.label)} <span class="count">${counts[item.value] || 0}</span></button>`).join('');

        const cards = items.length ? `<div class="repairs-grid">${items.map((repair) => {
            const meta = repairStatusMeta(repair.status);
            let actions = '';
            if (repair.status === 'submitted') {
                actions += `<button type="button" class="btn btn-primary btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="in_progress">${icon('play', 'icon-xs')}开始处理</button>`;
                actions += `<button type="button" class="btn btn-danger-soft btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="cancelled">${icon('close', 'icon-xs')}取消报修</button>`;
            } else if (repair.status === 'in_progress') {
                actions += `<button type="button" class="btn btn-primary btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="completed">${icon('check', 'icon-xs')}完成处理</button>`;
                actions += `<button type="button" class="btn btn-danger-soft btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="cancelled">${icon('close', 'icon-xs')}取消报修</button>`;
            } else if (repair.status === 'completed') {
                actions += `<button type="button" class="btn btn-ghost btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="in_progress">${icon('undo', 'icon-xs')}重新处理</button>`;
            } else if (repair.status === 'cancelled') {
                actions += `<button type="button" class="btn btn-ghost btn-sm" data-action="repair-status" data-id="${repair.id}" data-status="submitted">${icon('undo', 'icon-xs')}恢复待处理</button>`;
            }
            return `<article class="repair-card ${repair.status === 'completed' ? 'is-completed' : ''}" aria-label="报修 #${repair.id} ${escapeHtml(repair.optionLabel)}">
                <div class="repair-card-top">
                    <div class="repair-title-wrap">
                        <div class="repair-icon">${icon('wrench')}</div>
                        <div>
                            <h3 class="repair-title">${escapeHtml(repair.optionLabel)}</h3>
                            <div class="repair-no">报修编号 #${repair.id} · ${escapeHtml(ownerLabel(repair.reporter))}</div>
                        </div>
                    </div>
                    ${badge(meta.label, meta.tone)}
                </div>
                <div class="repair-location">${icon('pin', 'icon-sm')}<span>${escapeHtml(repair.location)}</span></div>
                <p class="repair-desc ${repair.description ? '' : 'is-empty'}">${repair.description ? escapeHtml(repair.description) : '未填写问题描述'}</p>
                <div class="repair-meta">
                    <span>${icon('clock', 'icon-xs')}${escapeHtml(cnDateTime(repair.createdAt))}</span>
                </div>
                <div class="repair-foot"><div class="repair-actions">${actions}</div></div>
            </article>`;
        }).join('')}</div>` : emptyState(filteredEmpty ? 'search' : 'inbox', filteredEmpty ? '没有符合条件的报修' : '还没有报修记录', filteredEmpty ? '换个筛选条件或搜索关键词试试。' : '学生提交报修后，记录会出现在这里。',
            filteredEmpty ? `<button type="button" class="btn btn-ghost btn-sm" data-action="clear-filter" data-scope="repairs">清除筛选条件</button>` : '');

        return `<div class="view-stack">
            <div class="toolbar">
                <div class="toolbar-left">
                    <div class="segmented" role="tablist" aria-label="按报修状态筛选">${filterHtml}</div>
                </div>
                <div class="toolbar-right">
                    <label class="search-box" for="repairsSearch">
                        ${icon('search')}
                        <input id="repairsSearch" type="search" value="${escapeHtml(state.filters.repairsQuery)}" placeholder="搜索项目、地点或描述" autocomplete="off">
                    </label>
                </div>
            </div>
            <div class="section-summary"><span>当前显示 <strong>${items.length}</strong> 条 · 共 <strong>${counts.all}</strong> 条报修</span><span>状态变更会实时同步到学生端</span></div>
            ${cards}
        </div>`;
    }

    // ----------------------------------------------------------------- library

    function renderLibraryView() {
        const tab = state.libraryTab;
        const tabs = `<div class="library-tabs" role="tablist" aria-label="图书借阅管理">
            <button type="button" class="library-tab ${tab === 'loans' ? 'active' : ''}" data-action="library-tab" data-tab="loans">借阅记录 <span class="tab-count">${state.data.loans.length}</span></button>
            <button type="button" class="library-tab ${tab === 'books' ? 'active' : ''}" data-action="library-tab" data-tab="books">馆藏图书 <span class="tab-count">${state.data.books.length}</span></button>
        </div>`;

        if (tab === 'books') {
            return `<div class="view-stack">
                <div class="library-tabs-row">
                    ${tabs}
                    <button type="button" class="btn btn-primary" data-action="book-add">${icon('plus')}新增图书</button>
                </div>
                ${renderBooksSection()}
            </div>`;
        }

        return `<div class="view-stack">
            <div class="library-tabs-row">
                ${tabs}
                <span class="muted" style="font-size: 11px;">每本可续借 1 次，每次延长 7 天；逾期不可续借</span>
            </div>
            ${renderLoansSection()}
        </div>`;
    }

    function renderLoansSection() {
        const counts = loanCounts();
        const filters = [
            { value: 'all', label: '全部', count: counts.all },
            { value: 'borrowed', label: '借阅中', count: counts.borrowed },
            { value: 'overdue', label: '已逾期', count: counts.overdue },
            { value: 'returned', label: '已归还', count: counts.returned },
        ];
        const items = filterLoans();
        const filteredEmpty = state.filters.loansStatus !== 'all' || state.filters.loansQuery.trim() !== '';
        const filterHtml = filters.map((item) => `<button type="button" class="${state.filters.loansStatus === item.value ? 'active' : ''}" data-action="set-filter" data-scope="loans" data-value="${item.value}">${escapeHtml(item.label)} <span class="count">${item.count}</span></button>`).join('');

        const tableHtml = items.length ? `<div class="table-wrap">
            <table class="admin-table">
                <thead><tr><th>借阅编号</th><th>图书</th><th>借出 / 应还</th><th>续借</th><th>状态</th><th class="col-actions">操作</th></tr></thead>
                <tbody>${items.map((loan) => {
                    const status = loanStatusMeta(loan);
                    const active = loan.status === 'borrowed';
                    const renewTitle = loan.canRenew ? '续借 7 天，每本仅限 1 次' : (loan.overdue ? '已逾期，无法续借' : '已续借过，无法再次续借');
                    return `<tr>
                        <td class="col-id"><span class="id-chip">#${loan.id}</span></td>
                        <td><div class="cell-main">《${escapeHtml(loan.bookTitle)}》</div><div class="cell-sub">${escapeHtml(loan.author)} · ${escapeHtml(loan.category)} · 借阅人 ${escapeHtml(ownerLabel(loan.user))}</div></td>
                        <td><div class="cell-main cell-time">${escapeHtml(cnDate(loan.borrowedAt))} → ${escapeHtml(cnDate(loan.dueDate))} ${escapeHtml(cnWeekday(loan.dueDate))}</div><div class="cell-sub">借出 ${escapeHtml(cnDateTime(loan.borrowedAt))}${loan.returnedAt ? ` · 归还 ${escapeHtml(cnDateTime(loan.returnedAt))}` : ''}</div></td>
                        <td><span class="cell-time">${number(loan.renewCount)}/${number(loan.maxRenewals)}</span></td>
                        <td>${badge(status.label, status.tone)}</td>
                        <td class="col-actions">${active
                            ? `<button type="button" class="btn btn-ghost btn-sm" data-action="loan-renew" data-id="${loan.id}" ${loan.canRenew ? '' : 'disabled'} title="${escapeHtml(renewTitle)}">${icon('undo', 'icon-xs')}续借</button>
                               <button type="button" class="btn btn-primary btn-sm" data-action="loan-return" data-id="${loan.id}">${icon('check', 'icon-xs')}归还</button>`
                            : `<span class="muted">—</span>`}</td>
                    </tr>`;
                }).join('')}</tbody>
            </table>
        </div>` : emptyState(filteredEmpty ? 'search' : 'book', filteredEmpty ? '没有符合条件的借阅记录' : '还没有借阅记录', filteredEmpty ? '换个筛选条件或搜索关键词试试。' : '学生借阅图书后，记录会出现在这里。',
            filteredEmpty ? `<button type="button" class="btn btn-ghost btn-sm" data-action="clear-filter" data-scope="loans">清除筛选条件</button>` : '');

        return `<div class="view-stack">
            <div class="toolbar">
                <div class="toolbar-left">
                    <div class="segmented" role="tablist" aria-label="按借阅状态筛选">${filterHtml}</div>
                </div>
                <div class="toolbar-right">
                    <label class="search-box" for="loansSearch">
                        ${icon('search')}
                        <input id="loansSearch" type="search" value="${escapeHtml(state.filters.loansQuery)}" placeholder="搜索书名、作者、借阅人或编号" autocomplete="off">
                    </label>
                </div>
            </div>
            <section class="panel table-panel">
                <div class="table-meta"><span>当前显示 <strong>${items.length}</strong> 条 · 共 <strong>${counts.all}</strong> 条借阅记录</span><span>管理员代为归还或续借后，学生端会同步更新</span></div>
                ${tableHtml}
            </section>
        </div>`;
    }

    function renderBooksSection() {
        const items = filterBooks();
        const filteredEmpty = state.filters.booksQuery.trim() !== '';
        const totalTitles = state.data.books.length;
        const totalCopies = state.data.books.reduce((sum, book) => sum + number(book.totalCopies), 0);
        const availableCopies = state.data.books.reduce((sum, book) => sum + number(book.availableCopies), 0);

        const cards = items.length ? `<div class="books-grid">${items.map((book) => {
            const total = number(book.totalCopies);
            const available = number(book.availableCopies);
            const loaded = number(book.availableCopies);
            const percent = total > 0 ? Math.round((loaded / total) * 100) : 0;
            const hasHistory = state.data.loans.some((loan) => loan.bookId === book.id);
            const firstChar = Array.from(String(book.title || '书').trim())[0] || '书';
            return `<article class="book-card" aria-label="图书《${escapeHtml(book.title)}》">
                <div class="book-head">
                    <div class="book-cover" style="--hue: ${bookHue(book)}" aria-hidden="true">${escapeHtml(firstChar)}</div>
                    <div class="book-info">
                        <h3 class="book-title">《${escapeHtml(book.title)}》</h3>
                        <div class="book-author">${escapeHtml(book.author)}</div>
                        <div class="book-tags">
                            <span class="book-tag">${escapeHtml(book.category)}</span>
                            ${total === 0 ? '<span class="badge badge-gray">已下架</span>' : ''}
                        </div>
                    </div>
                </div>
                <p class="book-desc ${book.description ? '' : 'is-empty'}">${book.description ? escapeHtml(book.description) : '暂无简介'}</p>
                <div class="book-stats">
                    <div class="book-stock"><span>可借 <strong>${available}</strong> / ${total}</span><span>${total === 0 ? '已下架' : `共 ${total} 册`}</span></div>
                    <div class="stock-bar ${percent === 0 ? 'is-empty' : ''}"><i style="width: ${Math.max(0, Math.min(100, percent))}%"></i></div>
                </div>
                <div class="book-actions">
                    <span class="book-call">馆藏号 ${escapeHtml(book.callNumber)}</span>
                    <div class="book-buttons">
                        <button type="button" class="icon-btn-soft" data-action="book-edit" data-id="${book.id}" aria-label="编辑《${escapeHtml(book.title)}》" title="编辑图书">${icon('edit', 'icon-sm')}</button>
                        <button type="button" class="icon-btn-soft danger" data-action="book-delete" data-id="${book.id}" aria-label="删除《${escapeHtml(book.title)}》" title="${hasHistory ? '已有借阅记录，不能删除' : '删除图书'}" ${hasHistory ? 'disabled' : ''}>${icon('trash', 'icon-sm')}</button>
                    </div>
                </div>
            </article>`;
        }).join('')}</div>` : emptyState(filteredEmpty ? 'search' : 'book', filteredEmpty ? '没有找到馆藏图书' : '还没有馆藏图书', filteredEmpty ? '换个关键词试试。' : '点击“新增图书”添加第一本馆藏。',
            filteredEmpty ? `<button type="button" class="btn btn-ghost btn-sm" data-action="clear-filter" data-scope="books">清除搜索</button>` : `<button type="button" class="btn btn-primary btn-sm" data-action="book-add">${icon('plus', 'icon-xs')}新增图书</button>`);

        return `<div class="view-stack">
            <div class="toolbar">
                <div class="toolbar-left"><div class="section-summary"><span>共 <strong>${totalTitles}</strong> 种馆藏 · <strong>${totalCopies}</strong> 册 · 可借 <strong>${availableCopies}</strong> 册</span></div></div>
                <div class="toolbar-right">
                    <label class="search-box" for="booksSearch">
                        ${icon('search')}
                        <input id="booksSearch" type="search" value="${escapeHtml(state.filters.booksQuery)}" placeholder="搜索书名、作者或分类" autocomplete="off">
                    </label>
                </div>
            </div>
            ${cards}
        </div>`;
    }

    // ---------------------------------------------------------------- accounts

    function renderAccountsView() {
        const accounts = state.data.accounts || [];
        const items = filterAccounts();
        const filteredEmpty = state.filters.accountsQuery.trim() !== '';
        const missingPasswordCount = accounts.filter((account) => !account.password).length;
        const passwordNote = missingPasswordCount
            ? `本地演示环境：显示已记录的初始密码 · ${missingPasswordCount} 个历史账号仅保存密码哈希，无法显示`
            : '本地演示环境：显示已记录的初始密码 · 不展示登录令牌';
        const tableHtml = items.length ? `<div class="table-wrap">
            <table class="admin-table accounts-table">
                <thead><tr><th>编号</th><th>账户</th><th>密码</th><th>校园邮箱</th><th>注册时间</th><th>使用情况</th><th>状态</th></tr></thead>
                <tbody>${items.map((account) => {
                    const displayName = account.displayName || account.username;
                    const initial = Array.from(String(displayName).trim())[0] || '?';
                    const email = account.emailAddress || `${account.username}@campus.local`;
                    const password = account.password
                        ? `<span class="account-password">${escapeHtml(account.password)}</span>`
                        : '<span class="account-password is-empty" title="该账号创建于记录初始密码之前，只保存了密码哈希">未记录</span>';
                    const usage = [
                        ['预约', account.bookingCount],
                        ['报修', account.repairCount],
                        ['借阅', account.loanCount],
                        ['私信', account.messageCount],
                        ['邮件', account.emailCount],
                    ].map(([label, value]) => `<span class="usage-chip${number(value) ? '' : ' is-zero'}">${escapeHtml(label)} <strong>${number(value)}</strong></span>`).join('');
                    return `<tr>
                        <td class="col-id"><span class="id-chip">#${account.id}</span></td>
                        <td>
                            <div class="account-user">
                                <span class="account-avatar" aria-hidden="true">${escapeHtml(initial.toUpperCase())}</span>
                                <div>
                                    <div class="cell-main">${escapeHtml(displayName)}</div>
                                    <div class="cell-sub">@${escapeHtml(account.username)}</div>
                                </div>
                            </div>
                        </td>
                        <td>${password}</td>
                        <td><div class="account-email">${escapeHtml(email)}</div></td>
                        <td><div class="cell-main cell-time">${escapeHtml(cnDateTime(account.createdAt))}</div></td>
                        <td><div class="account-usage">${usage}</div></td>
                        <td>${badge('已注册', 'green')}</td>
                    </tr>`;
                }).join('')}</tbody>
            </table>
        </div>` : emptyState(filteredEmpty ? 'search' : 'users', filteredEmpty ? '没有符合条件的账户' : '还没有注册账户', filteredEmpty ? '换个账号、昵称或邮箱关键词试试。' : '用户在 Android 端注册后，账户会出现在这里。',
            filteredEmpty ? `<button type="button" class="btn btn-ghost btn-sm" data-action="clear-filter" data-scope="accounts">清除搜索条件</button>` : '');

        return `<div class="view-stack">
            <div class="toolbar">
                <div class="toolbar-left">
                    <span class="account-summary-note">${icon('users')} 共 <strong>${accounts.length}</strong> 个已注册账户</span>
                </div>
                <div class="toolbar-right">
                    <label class="search-box" for="accountsSearch">
                        ${icon('search')}
                        <input id="accountsSearch" type="search" value="${escapeHtml(state.filters.accountsQuery)}" placeholder="搜索账号、昵称或邮箱" autocomplete="off">
                    </label>
                </div>
            </div>
            <section class="panel table-panel">
                <div class="table-meta"><span>当前显示 <strong>${items.length}</strong> 个 · 共 <strong>${accounts.length}</strong> 个账户，最新注册在前</span><span>${escapeHtml(passwordNote)}</span></div>
                ${tableHtml}
            </section>
        </div>`;
    }

    // ----------------------------------------------------------------- actions

    function clearFilter(scope) {
        if (scope === 'bookings') {
            state.filters.bookingsStatus = 'all';
            state.filters.bookingsQuery = '';
        } else if (scope === 'repairs') {
            state.filters.repairsStatus = 'all';
            state.filters.repairsQuery = '';
        } else if (scope === 'loans') {
            state.filters.loansStatus = 'all';
            state.filters.loansQuery = '';
        } else if (scope === 'books') {
            state.filters.booksQuery = '';
        } else if (scope === 'accounts') {
            state.filters.accountsQuery = '';
        }
        render();
    }

    function openBookingCancel(booking) {
        if (!booking) return;
        openModal({
            title: `取消预约 #${booking.id}？`,
            subtitle: '取消后，该教室时段会重新开放给学生预约',
            bodyHtml: `<div class="modal-note">
                <strong>${escapeHtml(booking.classroomName)}</strong><br>
                <span class="note-em">${escapeHtml(cnDate(booking.date))} ${escapeHtml(booking.weekday || cnWeekday(booking.date))} ${escapeHtml(booking.startTime)}–${escapeHtml(booking.endTime)}</span><br>
                用途：${escapeHtml(booking.purpose || '—')}
            </div>`,
            confirmLabel: '确认取消',
            tone: 'danger',
            onConfirm: async () => {
                await apiRequest(`/bookings/${booking.id}/cancel`, { method: 'POST' });
                showToast(`预约 #${booking.id} 已取消`);
                await loadData({ quiet: true });
            },
        });
    }

    async function updateRepairStatus(repairId, status, sourceButton) {
        if (sourceButton) {
            sourceButton.disabled = true;
        }
        try {
            await apiRequest(`/repairs/${repairId}`, { method: 'PATCH', body: { status } });
            const label = repairStatusMeta(status).label;
            showToast(`报修 #${repairId} 已更新为「${label}」`);
            await loadData({ quiet: true });
        } catch (error) {
            showToast(error.message, 'error');
            if (sourceButton) {
                sourceButton.disabled = false;
            }
        }
    }

    function openRepairCancel(repair) {
        if (!repair) return;
        openModal({
            title: `取消报修 #${repair.id}？`,
            subtitle: '取消后该报修不再继续处理，学生端会显示为“已取消”',
            bodyHtml: `<div class="modal-note">
                <strong>${escapeHtml(repair.optionLabel)}</strong><br>
                <span class="note-em">${escapeHtml(repair.location)}</span><br>
                ${repair.description ? escapeHtml(repair.description) : '未填写问题描述'}
            </div>`,
            confirmLabel: '取消报修',
            tone: 'danger',
            onConfirm: async () => {
                await apiRequest(`/repairs/${repair.id}`, { method: 'PATCH', body: { status: 'cancelled' } });
                showToast(`报修 #${repair.id} 已取消`);
                await loadData({ quiet: true });
            },
        });
    }

    function openLoanReturn(loan) {
        if (!loan) return;
        openModal({
            title: `确认归还《${loan.bookTitle}》？`,
            subtitle: '管理员代为归还后，这本书的可借复本数会立即恢复',
            bodyHtml: `<div class="modal-note">
                <strong>《${escapeHtml(loan.bookTitle)}》</strong><br>
                借阅编号：#${loan.id} · 借阅人：${escapeHtml(ownerLabel(loan.user))}<br>
                <span class="note-em">应还日期：${escapeHtml(cnDate(loan.dueDate))} ${escapeHtml(cnWeekday(loan.dueDate))}</span>
            </div>`,
            confirmLabel: '确认归还',
            onConfirm: async () => {
                await apiRequest(`/loans/${loan.id}/return`, { method: 'POST' });
                showToast(`《${loan.bookTitle}》已归还`);
                await loadData({ quiet: true });
            },
        });
    }

    function openLoanRenew(loan) {
        if (!loan || !loan.canRenew) {
            showToast('当前借阅不能续借', 'error');
            return;
        }
        const newDue = addDays(loan.dueDate, 7);
        openModal({
            title: `为《${loan.bookTitle}》续借？`,
            subtitle: '续借会延长应还日期；每本图书仅可续借 1 次',
            bodyHtml: `<div class="modal-note">
                <strong>《${escapeHtml(loan.bookTitle)}》</strong><br>
                借阅编号：#${loan.id}<br>
                当前应还：<span class="note-em">${escapeHtml(cnDate(loan.dueDate))} ${escapeHtml(cnWeekday(loan.dueDate))}</span><br>
                续借后应还：<span class="note-em">${escapeHtml(cnDate(newDue))} ${escapeHtml(cnWeekday(newDue))}</span>
            </div>`,
            confirmLabel: '确认续借',
            onConfirm: async () => {
                await apiRequest(`/loans/${loan.id}/renew`, { method: 'POST' });
                showToast(`《${loan.bookTitle}》续借成功，应还日期延长至 ${cnDate(newDue)}`);
                await loadData({ quiet: true });
            },
        });
    }

    function openBookForm(bookId) {
        const book = bookId ? state.data.books.find((item) => item.id === bookId) : null;
        if (bookId && !book) {
            showToast('没有找到这本图书', 'error');
            return;
        }
        const categories = Array.from(new Set(state.data.books.map((item) => item.category).filter(Boolean))).sort();
        const value = (field) => escapeHtml(book ? (book[field] ?? '') : '');
        const totalMin = book ? 0 : 1;
        const totalValue = book ? book.totalCopies : 1;
        const body = `<form id="bookForm" class="form-grid" novalidate autocomplete="off">
            <label class="field" for="bookTitle"><span>书名</span><input id="bookTitle" type="text" maxlength="120" value="${value('title')}" placeholder="例如：城南旧事"></label>
            <div class="form-row">
                <label class="field" for="bookAuthor"><span>作者</span><input id="bookAuthor" type="text" maxlength="80" value="${value('author')}" placeholder="作者姓名"></label>
                <label class="field" for="bookCategory"><span>分类</span><input id="bookCategory" type="text" maxlength="40" list="bookCategoryOptions" value="${value('category')}" placeholder="例如：文学"></label>
            </div>
            <div class="form-row">
                <label class="field" for="bookCallNumber"><span>馆藏号</span><input id="bookCallNumber" type="text" maxlength="60" value="${value('callNumber')}" placeholder="例如：I247.5/Chen"></label>
                <label class="field" for="bookTotalCopies"><span>总复本数 <small class="field-hint">${book ? '设为 0 可下架' : ''}</small></span><input id="bookTotalCopies" type="number" min="${totalMin}" max="999" step="1" value="${escapeHtml(totalValue)}"></label>
            </div>
            <label class="field" for="bookDescription"><span>简介 <small class="field-hint">选填</small></span><textarea id="bookDescription" maxlength="500" placeholder="用一两句话介绍这本书">${value('description')}</textarea></label>
            <datalist id="bookCategoryOptions">${categories.map((category) => `<option value="${escapeHtml(category)}"></option>`).join('')}</datalist>
        </form>`;
        openModal({
            title: book ? '编辑图书' : '新增图书',
            subtitle: book ? `正在编辑图书 #${book.id}` : '添加后将立即进入馆藏并允许学生借阅',
            bodyHtml: body,
            confirmLabel: book ? '保存修改' : '添加图书',
            large: true,
            onOpen: (panel) => {
                const form = panel.querySelector('#bookForm');
                if (form) {
                    form.addEventListener('submit', (event) => {
                        event.preventDefault();
                        const primary = panel.querySelector('[data-modal-primary]');
                        if (primary) primary.click();
                    });
                }
            },
            onConfirm: async () => {
                const read = (id) => String((document.getElementById(id) || {}).value || '').trim();
                const title = read('bookTitle');
                const author = read('bookAuthor');
                const category = read('bookCategory');
                const callNumber = read('bookCallNumber');
                const description = read('bookDescription');
                if (!title) throw new Error('请填写书名');
                if (!author) throw new Error('请填写作者');
                if (!category) throw new Error('请填写分类');
                if (!callNumber) throw new Error('请填写馆藏号');
                const totalRaw = read('bookTotalCopies');
                if (!/^\d+$/.test(totalRaw)) throw new Error('总复本数必须是非负整数');
                const totalCopies = Number(totalRaw);
                if (totalCopies < totalMin) throw new Error(`总复本数不能少于 ${totalMin}`);
                if (totalCopies > 999) throw new Error('总复本数不能超过 999');
                const payload = { title, author, category, callNumber, totalCopies, description };
                if (book) {
                    await apiRequest(`/books/${book.id}`, { method: 'PUT', body: payload });
                    showToast(`《${title}》的馆藏信息已更新`);
                } else {
                    await apiRequest('/books', { method: 'POST', body: payload });
                    showToast(`已添加图书《${title}》`);
                }
                await loadData({ quiet: true });
            },
        });
    }

    function openBookDelete(book) {
        if (!book) return;
        if (state.data.loans.some((loan) => loan.bookId === book.id)) {
            showToast('这本图书已有借阅记录，不能删除；可以编辑把总复本数设为 0 下架', 'error');
            return;
        }
        const hasActive = state.data.loans.some((loan) => loan.bookId === book.id && loan.status === 'borrowed');
        if (hasActive) {
            showToast('这本图书当前仍有在借，不能删除', 'error');
            return;
        }
        openModal({
            title: `删除《${book.title}》？`,
            subtitle: '删除后不可恢复，请确认这本图书没有借阅记录',
            bodyHtml: `<div class="modal-note">
                <strong>《${escapeHtml(book.title)}》</strong> · ${escapeHtml(book.author)}<br>
                ${escapeHtml(book.category)} · 馆藏号 ${escapeHtml(book.callNumber)}<br>
                当前复本数：${number(book.totalCopies)} 册
            </div>`,
            confirmLabel: '删除图书',
            tone: 'danger',
            onConfirm: async () => {
                await apiRequest(`/books/${book.id}`, { method: 'DELETE' });
                showToast(`已删除图书《${book.title}》`);
                await loadData({ quiet: true });
            },
        });
    }

    async function handleClick(event) {
        const target = event.target.closest('[data-action]');
        if (!target || target.disabled) {
            return;
        }
        const action = target.dataset.action;
        if (action === 'goto') {
            setView(target.dataset.view);
        } else if (action === 'retry') {
            await loadData();
        } else if (action === 'set-filter') {
            const scope = target.dataset.scope;
            const value = target.dataset.value;
            if (scope === 'bookings') state.filters.bookingsStatus = value;
            if (scope === 'repairs') state.filters.repairsStatus = value;
            if (scope === 'loans') state.filters.loansStatus = value;
            render();
        } else if (action === 'clear-filter') {
            clearFilter(target.dataset.scope);
        } else if (action === 'library-tab') {
            state.libraryTab = target.dataset.tab;
            render();
        } else if (action === 'booking-cancel') {
            const booking = state.data.bookings.find((item) => item.id === Number(target.dataset.id));
            openBookingCancel(booking);
        } else if (action === 'repair-status') {
            const id = Number(target.dataset.id);
            const status = target.dataset.status;
            const repair = state.data.repairs.find((item) => item.id === id);
            if (!repair) return;
            if (status === 'cancelled') {
                openRepairCancel(repair);
            } else if (status !== repair.status) {
                await updateRepairStatus(id, status, target);
            }
        } else if (action === 'loan-return') {
            const loan = state.data.loans.find((item) => item.id === Number(target.dataset.id));
            openLoanReturn(loan);
        } else if (action === 'loan-renew') {
            const loan = state.data.loans.find((item) => item.id === Number(target.dataset.id));
            openLoanRenew(loan);
        } else if (action === 'book-add') {
            openBookForm(null);
        } else if (action === 'book-edit') {
            openBookForm(Number(target.dataset.id));
        } else if (action === 'book-delete') {
            const book = state.data.books.find((item) => item.id === Number(target.dataset.id));
            openBookDelete(book);
        }
    }

    function handleInput(event) {
        const target = event.target;
        if (!(target instanceof HTMLInputElement)) {
            return;
        }
        if (target.id === 'bookingsSearch') {
            state.filters.bookingsQuery = target.value;
        } else if (target.id === 'repairsSearch') {
            state.filters.repairsQuery = target.value;
        } else if (target.id === 'loansSearch') {
            state.filters.loansQuery = target.value;
        } else if (target.id === 'booksSearch') {
            state.filters.booksQuery = target.value;
        } else if (target.id === 'accountsSearch') {
            state.filters.accountsQuery = target.value;
        } else {
            return;
        }
        render({ preserveFocus: true });
    }

    // --------------------------------------------------------------------- init

    function bindEvents() {
        document.querySelectorAll('.nav-item').forEach((button) => {
            button.addEventListener('click', () => {
                setView(button.dataset.view);
            });
        });
        menuButton.addEventListener('click', openSidebar);
        sidebarBackdrop.addEventListener('click', closeSidebar);
        refreshButton.addEventListener('click', () => loadData());
        appRoot.addEventListener('click', handleClick);
        appRoot.addEventListener('input', handleInput);

        window.addEventListener('hashchange', () => {
            const next = viewFromHash();
            state.view = next;
            closeSidebar();
            window.scrollTo({ top: 0 });
            render();
        });

        document.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape') return;
            if (modalState) {
                if (!modalState.isBusy()) modalState.close();
            } else if (sidebar.classList.contains('open')) {
                closeSidebar();
            }
        });
    }

    function init() {
        if (!location.hash || viewFromHash() === 'overview' && !/^#\/(overview|bookings|repairs|library|accounts)/.test(location.hash)) {
            history.replaceState(null, '', `${location.pathname}${location.search}#/overview`);
        }
        bindEvents();
        state.view = viewFromHash();
        render();
        loadData();
    }

    init();
})();
