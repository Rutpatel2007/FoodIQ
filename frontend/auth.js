/*
 * FoodIQ sign-in (Productisation 3). Loaded before app.js.
 * - Adds the CSRF header to every same-origin write request.
 * - Checks the session before the application starts; when signed out, shows the sign-in form and does not start it.
 * - Shows the signed-in user and a sign-out control in the sidebar.
 */
(function () {
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    init = init || {};
    const method = (init.method || (input && input.method) || 'GET').toUpperCase();
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const sameOrigin = url.startsWith('/') || url.startsWith(location.origin);
    if (method !== 'GET' && method !== 'HEAD' && sameOrigin) {
      const h = new Headers(init.headers || {});
      h.set('X-FoodIQ-CSRF', '1');
      init.headers = h;
    }
    return origFetch(input, init).then(res => {
      if (res.status === 401 && sameOrigin && !url.includes('/auth/')) window.foodiqAuth && window.foodiqAuth.showLogin('Your session has ended. Please sign in again.');
      return res;
    });
  };

  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  window.foodiqAuth = {
    user: null,
    showLogin(message) {
      if (document.getElementById('foodiq-login')) return;
      const el = document.createElement('div');
      el.id = 'foodiq-login';
      el.setAttribute('role', 'dialog');
      el.setAttribute('aria-modal', 'true');
      el.setAttribute('aria-labelledby', 'foodiq-login-title');
      el.innerHTML = `
        <form class="login-card" onsubmit="event.preventDefault(); foodiqAuth.submit();">
          <div class="login-brand"><svg class="brand-mark" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="4" fill="#1C2B4F"/><rect x="6" y="11" width="3" height="7" rx="0.5" fill="#FFFFFF"/><rect x="10.5" y="6" width="3" height="12" rx="0.5" fill="#FFFFFF" opacity="0.72"/><rect x="15" y="9" width="3" height="9" rx="0.5" fill="#C4661A"/></svg><span class="brand-word">Food<b>IQ</b></span></div>
          <h1 id="foodiq-login-title">Sign in</h1>
          <p class="login-sub">Evidence-backed financial research on Eternal and Swiggy disclosures</p>
          ${message ? `<p class="login-msg">${esc(message)}</p>` : ''}
          <label>Username<input id="login-user" autocomplete="username" required maxlength="40"></label>
          <label>Password<input id="login-pass" type="password" autocomplete="current-password" required maxlength="200"></label>
          <button class="btn-primary-action" type="submit">Sign in</button>
          <p id="login-error" class="login-error" role="alert"></p>
          <p class="login-foot">Accounts are created by your FoodIQ administrator.</p>
        </form>`;
      document.body.appendChild(el);
      setTimeout(() => document.getElementById('login-user').focus(), 0);
    },
    async submit() {
      const r = await origFetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-FoodIQ-CSRF': '1' },
        body: JSON.stringify({ username: document.getElementById('login-user').value, password: document.getElementById('login-pass').value }) });
      if (!r.ok) { document.getElementById('login-error').textContent = (await r.json()).detail || 'Sign-in failed'; return; }
      location.reload();
    },
    async logout() {
      await fetch('/api/v1/auth/logout', { method: 'POST' });
      location.reload();
    },
    renderUser() {
      const pop = document.getElementById('user-menu-pop');
      if (!pop || !this.user || pop.dataset.ready === '1') return;
      pop.dataset.ready = '1';
      pop.innerHTML = `<div class="user-menu-head"><strong>${esc(this.user.display_name)}</strong><span>${esc(this.user.username)} · ${esc(this.user.role)}</span></div>
        <button type="button" class="menu-item" role="menuitem" onclick="app.openModal('modal-methodology')"><svg class="icon icon-sm" aria-hidden="true"><use href="#i-help"/></svg>Methodology</button>
        <button type="button" class="menu-item sidebar-signout" role="menuitem" onclick="foodiqAuth.logout()"><svg class="icon icon-sm" aria-hidden="true"><use href="#i-logout"/></svg>Sign out</button>`;
      const name = document.getElementById('user-menu-name');
      if (name) name.textContent = this.user.display_name;
      const av = document.getElementById('user-avatar');
      if (av) { av.textContent = this.user.display_name.split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase(); av.title = `${this.user.display_name} (${this.user.role})`; }
    },
  };

  // Synchronous session check so the application never starts (and never fires API calls) while signed out
  try {
    const xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/v1/auth/me', false);
    xhr.send();
    window.foodiqAuth.user = xhr.status === 200 ? JSON.parse(xhr.responseText).data : null;
  } catch (e) { window.foodiqAuth.user = null; }
  window.FOODIQ_SIGNED_IN = !!window.foodiqAuth.user;
  document.addEventListener('DOMContentLoaded', () => {
    if (!window.FOODIQ_SIGNED_IN) window.foodiqAuth.showLogin();
    else {
      window.foodiqAuth.renderUser();
      let dismissed = false;
      try { dismissed = localStorage.getItem('foodiq-guide-dismissed') === '1'; } catch (e) { dismissed = false; }
      const g = document.getElementById('getting-started');
      if (g && !dismissed) g.hidden = false;
    }
  });
})();
