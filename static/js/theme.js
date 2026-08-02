/* ═══════════════════════════════════════════════════════
   Theme — 暗色模式切换 + localStorage 持久化
   ═══════════════════════════════════════════════════════ */

const Theme = {
  KEY: 'theme-preference',

  init() {
    const saved = localStorage.getItem(this.KEY);
    if (saved === 'dark') {
      this.setDark();
    } else if (saved === 'light') {
      this.setLight();
    } else {
      // auto: follow system preference
      if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
        this.setDark();
      }
    }

    // Listen for system changes
    window.matchMedia('(prefers-color-scheme: dark)')
      .addEventListener('change', e => {
        if (!localStorage.getItem(this.KEY)) {
          e.matches ? this.setDark() : this.setLight();
        }
      });

    this._bindToggle();
  },

  toggle() {
    const current = document.documentElement.getAttribute('data-theme');
    if (current === 'dark') {
      this.setLight();
      localStorage.setItem(this.KEY, 'light');
    } else {
      this.setDark();
      localStorage.setItem(this.KEY, 'dark');
    }
  },

  setDark() {
    document.documentElement.setAttribute('data-theme', 'dark');
    this._updateIcons('dark');
  },

  setLight() {
    document.documentElement.setAttribute('data-theme', 'light');
    this._updateIcons('light');
  },

  _updateIcons(mode) {
    const icons = document.querySelectorAll('.theme-toggle-icon');
    icons.forEach(el => {
      el.textContent = mode === 'dark' ? '☀' : '🌙';
    });
  },

  _bindToggle() {
    document.querySelectorAll('.theme-toggle').forEach(btn => {
      btn.addEventListener('click', () => this.toggle());
    });
  }
};
