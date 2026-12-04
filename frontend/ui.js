/*
 * FoodIQ shared UI helpers: escaping, display formatting, status indicators, empty/loading/error states and the
 * chart theme. Formatting only changes how a value is written; it never alters, rounds away or fills in a value.
 */
const UI = (() => {
  const esc = v => (v === null || v === undefined) ? '' : String(v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const NA = '<span class="na" title="Not available">—</span>';

  const TONES = {
    pos: ['DELIVERED', 'SOURCE_VERIFIED', 'ACTIVE', 'REPORTED', 'CORRECTED_AND_VERIFIED', 'STATEMENT_LOCATED_ON_PAGE', 'VERIFIED',
      'COMPARABLE', 'CORRECT', 'PASS', 'COMPUTED', 'CURRENT', 'ELIGIBLE_AND_RECONCILED', 'AUDITED_AND_RECONCILED', 'CALCULATED_SEGMENT_MATCHED', 'SUCCESS'],
    adj: ['COMPARABLE_AFTER_ADJUSTMENT', 'CORRECT_WITH_QUALIFICATION', 'QUALIFIED', 'PARTIALLY_DELIVERED', 'DERIVED', 'CALCULATED',
      'IN_PROGRESS', 'LINKED_TO_VERIFIED_BREAK', 'DERIVED_FROM_REPORTED'],
    warn: ['DIRECTIONAL_ONLY', 'MISLEADING', 'UNSUPPORTED', 'CANDIDATE', 'PENDING_EVALUATION', 'REQUIRES_FURTHER_EVIDENCE', 'AWAITING_REVIEW',
      'NEEDS_EVIDENCE', 'INSUFFICIENT_EVIDENCE', 'REVIEW', 'PARTIAL', 'DEFINITION_PARTIAL', 'MANAGEMENT_STATEMENT'],
    neg: ['BLOCKED', 'NOT_DELIVERED', 'UNVERIFIED', 'INCORRECT', 'INCOMPARABLE', 'FAILED', 'VALIDATION_FAILED', 'ERROR', 'STALE'],
    hollow: ['NOT_MEASURABLE', 'UNAVAILABLE', 'NO_OBSERVATIONS', 'NOT_EVALUATED', 'REJECTED_CANDIDATE', 'NOT_DISCLOSED'],
  };
  const toneOf = code => {
    const c = String(code || '').toUpperCase();
    for (const [t, list] of Object.entries(TONES)) if (list.includes(c)) return t;
    if (c.startsWith('INELIGIBLE')) return 'hollow';
    if (c.includes('VERIFIED') && !c.includes('UN')) return 'pos';
    return 'neutral';
  };
  const humanize = code => {
    if (code === null || code === undefined || code === '') return '';
    const s = String(code).replace(/_/g, ' ').toLowerCase();
    return s.charAt(0).toUpperCase() + s.slice(1)
      .replace(/\b(gov|nov|qc|cm|ebitda|aov|pdf|ols|fdr|b2c|b2b|id|bps|yoy|qoq|inr)\b/g, m => m.toUpperCase());
  };

  const ICON_NAMES = new Set(['overview', 'building', 'chart', 'package', 'compare', 'sigma', 'book', 'scale', 'history', 'trend', 'shield', 'target',
    'file-search', 'file', 'search', 'help', 'chevron-down', 'chevron-right', 'panel', 'menu', 'x', 'download', 'external', 'logout', 'info', 'check',
    'alert', 'arrow-right', 'plus', 'refresh']);

  const api = {
    esc, isNum, NA, toneOf, humanize,

    icon(name, cls = '') {
      return ICON_NAMES.has(name) ? `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${name}"></use></svg>` : '';
    },

    /* Numbers: tabular figures, true minus sign, missing shown as a dash (never zero). */
    num(v, d = 2, opt = {}) {
      if (!isNum(v)) return opt.naText ? `<span class="na">${esc(opt.naText)}</span>` : NA;
      const s = Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: opt.fixed ? d : 0 });
      const sign = v < 0 ? '−' : (opt.signed && v > 0 ? '+' : '');
      const body = `${sign}${opt.prefix || ''}${s}${opt.suffix || ''}`;
      return opt.color ? `<span class="${v < 0 ? 'neg' : v > 0 ? 'pos' : ''}">${body}</span>` : body;
    },
    cr(v, d = 0) { return api.num(v, d, { prefix: '₹' }); },
    pct(v, d = 1, signed = false) { return api.num(v, d, { suffix: '%', signed }); },
    plain(v, d = 2) { return isNum(v) ? Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: d }).replace(/^/, v < 0 ? '−' : '') : '—'; },
    quarter(q) { return q ? String(q).replace(/^(Q\d)\s*(FY\d+)$/i, '$1 $2') : ''; },
    quarterKey(q) { const m = String(q || '').match(/Q(\d)\s*FY(\d+)/i); return m ? parseInt(m[2], 10) * 4 + parseInt(m[1], 10) : 0; },

    status(code, label, extra = '') {
      if (!code) return '';
      return `<span class="status s-${toneOf(code)} ${extra}">${esc(label || humanize(code))}</span>`;
    },
    tag(text, tone = '', title = '') {
      return `<span class="tag ${tone ? 't-' + tone : ''}"${title ? ` title="${esc(title)}"` : ''}>${esc(text)}</span>`;
    },
    company(name) {
      const n = String(name || '');
      const key = /swiggy|instamart/i.test(n) ? 'swiggy' : /eternal|zomato|blinkit/i.test(n) ? 'eternal' : '';
      const label = n === n.toUpperCase() ? n.charAt(0) + n.slice(1).toLowerCase() : n;
      return `<span class="kpi-co">${key ? `<span class="co-dot ${key}"></span>` : ''}${esc(label)}</span>`;
    },

    /* Link to the physical PDF page for a page id such as ETERNAL-Q3FY25-P04 */
    page(pageId) {
      if (!pageId) return '<span class="src-none">no source page</span>';
      const m = String(pageId).match(/^(.*)-P(\d+)$/);
      if (!m) return `<span class="mono xsmall">${esc(pageId)}</span>`;
      return `<a class="src-link" href="/api/v1/evidence/documents/${encodeURIComponent(m[1])}/pdf#page=${parseInt(m[2], 10)}" target="_blank" rel="noopener" title="Open the source PDF at page ${parseInt(m[2], 10)}">${api.icon('file')}${esc(pageId)}</a>`;
    },

    loading(lines = 3) {
      const w = ['w80', '', 'w60', 'w40'];
      return `<div class="panel-body" aria-busy="true">${Array.from({ length: lines }, (_, i) => `<span class="skeleton ${w[i % w.length]}"></span>`).join('')}</div>`;
    },
    loadingRow(cols, rows = 4) {
      return Array.from({ length: rows }, () => `<tr>${Array.from({ length: cols }, () => '<td><span class="skeleton w80"></span></td>').join('')}</tr>`).join('');
    },
    empty(title, text = '') { return `<div class="empty-state"><strong>${esc(title)}</strong>${esc(text)}</div>`; },
    emptyRow(cols, title, text = '') { return `<tr><td colspan="${cols}">${api.empty(title, text)}</td></tr>`; },
    error(e) {
      const msg = (e && e.__error) ? e.__error : String(e || 'Unknown error');
      return `<div class="error-state" role="alert">${api.icon('alert')}<span>Could not load data from the FoodIQ API. ${esc(msg.replace(/^Error:\s*/, ''))}</span></div>`;
    },
    errorRow(cols, e) { return `<tr><td colspan="${cols}">${api.error(e)}</td></tr>`; },

    setActive(selector, predicate) { document.querySelectorAll(selector).forEach(b => b.classList.toggle('active', !!predicate(b))); },

    /* ------------------------------------------------------------ Charts */
    colors: { eternal: '#2B4C9B', swiggy: '#C4661A', accent: '#2446A6', pos: '#1D7A4E', neg: '#B3352F', neutral: '#A2A9B4', grid: '#EDEFF2', axis: '#CDD2D9', text: '#6A7381' },
    charts: {},
    chart(canvasId, config) {
      const canvas = document.getElementById(canvasId);
      if (!canvas || typeof Chart === 'undefined') return null;
      if (api.charts[canvasId]) { api.charts[canvasId].destroy(); delete api.charts[canvasId]; }
      api.chartMessage(canvasId, null);
      api.charts[canvasId] = new Chart(canvas, config);
      return api.charts[canvasId];
    },
    chartMessage(canvasId, message) {
      const canvas = document.getElementById(canvasId);
      if (!canvas) return;
      const box = canvas.parentElement;
      let m = box.querySelector('.chart-empty');
      if (!message) { if (m) m.remove(); return; }
      if (api.charts[canvasId]) { api.charts[canvasId].destroy(); delete api.charts[canvasId]; }
      if (!m) { m = document.createElement('div'); m.className = 'chart-empty'; box.appendChild(m); }
      m.textContent = message;
    },
    axis(title, opts = {}) {
      return Object.assign({
        grid: { color: api.colors.grid, drawTicks: false },
        border: { display: false },
        ticks: { padding: 8, color: api.colors.text },
        title: title ? { display: true, text: title, color: api.colors.text, font: { size: 11, weight: '500' }, padding: { bottom: 4 } } : { display: false },
      }, opts);
    },
    xAxis(title, opts = {}) {
      return Object.assign({
        grid: { display: false },
        border: { color: api.colors.axis },
        ticks: { padding: 6, color: api.colors.text, maxRotation: 0, autoSkipPadding: 12 },
        title: title ? { display: true, text: title, color: api.colors.text, font: { size: 11, weight: '500' } } : { display: false },
      }, opts);
    },
    legend(items) {
      return items.map(i => `<span class="legend-swatch"><i class="${i.line ? 'line' : ''}" style="background:${i.color};${i.dashed ? `background:repeating-linear-gradient(90deg,${i.color} 0 4px,transparent 4px 7px);` : ''}"></i>${esc(i.label)}</span>`).join('');
    },
  };

  if (typeof Chart !== 'undefined') {
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    Chart.defaults.font.family = "'IBM Plex Sans', -apple-system, 'Segoe UI', sans-serif";
    Chart.defaults.font.size = 11;
    Chart.defaults.color = api.colors.text;
    Chart.defaults.borderColor = api.colors.grid;
    Chart.defaults.animation = reduce ? false : { duration: 220 };
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.responsive = true;
    Chart.defaults.plugins.legend.display = false;
    Object.assign(Chart.defaults.plugins.tooltip, {
      backgroundColor: '#1E2530', titleColor: '#FFFFFF', bodyColor: '#E5E7EB', footerColor: '#B8BEC8',
      padding: 10, cornerRadius: 4, displayColors: true, boxWidth: 8, boxHeight: 8, boxPadding: 4, usePointStyle: true,
      titleFont: { weight: '600', size: 12 }, bodyFont: { size: 11 }, footerFont: { size: 10, weight: '400' },
    });
    Chart.defaults.elements.line.borderWidth = 2;
    Chart.defaults.elements.line.tension = 0;
    Chart.defaults.elements.point.radius = 2.5;
    Chart.defaults.elements.point.hoverRadius = 5;
    Chart.defaults.elements.bar.borderRadius = 1;
  }
  return api;
})();
