/* ═══════════════════════════════════════════════════════
   Router — 页面路由 + 历史状态管理
   ═══════════════════════════════════════════════════════ */

const Router = {
  _pages: ['page-auth', 'page-chat', 'page-manage', 'page-eval'],
  _current: null,
  _guards: {},
  _onShow: {},
  _onHide: {},

  init() {
    // Handle browser back/forward
    window.addEventListener('popstate', e => {
      if (e.state && e.state.page) {
        this.navigate(e.state.page, { push: false });
      }
    });
  },

  pageShow(page, fn) { this._onShow[page] = fn; },
  pageHide(page, fn) { this._onHide[page] = fn; },
  guard(page, fn) { this._guards[page] = fn; },

  navigate(page, opts = {}) {
    const { push = true, data = {} } = opts;

    // Run guard
    if (this._guards[page] && !this._guards[page](page)) {
      return false;
    }

    // Call onHide for current page
    if (this._current && this._onHide[this._current]) {
      this._onHide[this._current]();
    }

    const prev = this._current;

    // Hide all pages
    this._pages.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.classList.add('hidden');
    });

    // Show target
    const target = document.getElementById(`page-${page}`);
    if (target) {
      target.classList.remove('hidden');
      // Trigger entrance animation on main content
      const main = target.querySelector('.main-area, .manage-area, .auth-card');
      if (main && prev !== page) {
        main.style.animation = 'none';
        main.offsetHeight; // trigger reflow
        main.style.animation = `fadeInUp .35s ease forwards`;
      }
    }

    if (push) {
      const url = page === 'chat' ? '/' : `/${page}`;
      history.pushState({ page, ...data }, '', url);
    }

    this._current = page;

    // Call onShow for new page
    if (this._onShow[page]) {
      this._onShow[page]();
    }

    return true;
  },

  get current() { return this._current; }
};
