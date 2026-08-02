/* ═══════════════════════════════════════════════════════
   App — 入口 / 启动引导 / 认证初始化
   ═══════════════════════════════════════════════════════ */

// ─── Toast ──────────────────────────────────
let toastTimer;
function toast(msg, type = 'success') {
  const container = document.querySelector('.toast-container') || (() => {
    const c = document.createElement('div');
    c.className = 'toast-container';
    document.body.appendChild(c);
    return c;
  })();
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 300); }, 3000);
}

// ─── Auth Init ──────────────────────────────
function initAuth() {
  const tabs = document.querySelectorAll('.auth-tab');
  const formLogin = document.getElementById('form-login');
  const formRegister = document.getElementById('form-register');
  const errEl = document.getElementById('auth-error');

  function showErr(msg) { errEl.textContent = msg; errEl.classList.remove('hidden'); }
  function hideErr() { errEl.classList.add('hidden'); }

  const tabsContainer = document.querySelector('.auth-tabs-pill');
  tabs.forEach(t => t.addEventListener('click', () => {
    tabs.forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    hideErr();
    const isLogin = t.dataset.tab === 'login';
    formLogin.classList.toggle('hidden', !isLogin);
    formRegister.classList.toggle('hidden', isLogin);
    if (tabsContainer) {
      tabsContainer.classList.toggle('register-active', !isLogin);
    }
  }));

  formLogin.addEventListener('submit', async e => {
    e.preventDefault(); hideErr();
    const btn = formLogin.querySelector('button[type="submit"]');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner spinner-sm"></span> 登录中…';
    try {
      const fd = new FormData(formLogin);
      const data = await auth.login(fd.get('username'), fd.get('password'));
      setToken(data.access_token);
      Router.navigate('chat');
      initAuthedApp();
    } catch (err) {
      showErr(err.message);
      btn.disabled = false;
      btn.textContent = '登 录';
    }
  });

  formRegister.addEventListener('submit', async e => {
    e.preventDefault(); hideErr();
    const btn = formRegister.querySelector('button[type="submit"]');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner spinner-sm"></span> 注册中…';
    try {
      const fd = new FormData(formRegister);
      await auth.register(fd.get('username'), fd.get('email'), fd.get('password'));
      toast('注册成功，请登录');
      tabs[0].click();
      formLogin.querySelector('[name=username]').value = fd.get('username');
    } catch (err) {
      showErr(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = '注 册';
    }
  });

  // Password visibility toggle
  document.querySelectorAll('.input-icon[data-action="toggle-password"]').forEach(btn => {
    btn.addEventListener('click', () => {
      const input = btn.parentElement.querySelector('input');
      if (input.type === 'password') {
        input.type = 'text';
        btn.textContent = '🙈';
      } else {
        input.type = 'password';
        btn.textContent = '👁';
      }
    });
  });
}

// 登录后的应用初始化：注册路由守卫/钩子 + 初始化聊天与评测页（评测页按钮依赖此初始化）
function initAuthedApp() {
  try {
    Router.guard('eval', () => !!getToken());
    Router.pageShow('eval', () => EvalPage.onShow());
    Router.pageHide('eval', () => EvalPage.onHide());
    if (typeof Chat !== 'undefined') Chat.init();
    if (typeof EvalPage !== 'undefined') EvalPage.init();
  } catch (err) {
    console.error('initAuthedApp failed:', err);
  }
}

// ─── Boot ───────────────────────────────────
document.addEventListener('DOMContentLoaded', async () => {
  // Init theme early to avoid flash
  Theme.init();

  // Init router
  Router.init();

  // Restore sidebar state
  if (localStorage.getItem('sidebar-collapsed') === 'true') {
    document.querySelector('.sidebar')?.classList.add('collapsed');
  }

  // Init auth
  initAuth();

  // Check token
  if (getToken()) {
    try {
      await auth.me();
      const lastKb = localStorage.getItem('lastKbId');
      if (lastKb && typeof ChatState !== 'undefined') ChatState.currentKbId = parseInt(lastKb);
      Router.navigate('chat');
      initAuthedApp();
    } catch {
      clearToken();
      Router.navigate('auth');
    }
  } else {
    Router.navigate('auth');
  }
});
