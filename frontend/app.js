/**
 * FoodIQ workstation: application shell and the financial workspaces (overview, company profiles,
 * financial analysis, unit economics, peer benchmarking, relationship studies).
 * Every figure comes from the FastAPI endpoints under /api/v1. The browser formats values for display;
 * it does not compute financial results and never fills in a missing value.
 */

const PANES = {
  'tab-overview': ['FoodIQ', 'Executive overview'],
  'tab-company': ['Financials', 'Company profiles'],
  'tab-financials': ['Financials', 'Financial analysis'],
  'tab-unit-economics': ['Financials', 'Unit economics'],
  'tab-competitive': ['Financials', 'Peer benchmarking'],
  'tab-registry': ['Research', 'Metric registry'],
  'tab-workbench': ['Research', 'Comparability workbench'],
  'tab-drift': ['Research', 'Definition drift'],
  'tab-historical': ['Research', 'Historical analysis'],
  'tab-quantitative': ['Research', 'Relationship studies'],
  'tab-sources': ['Audit & evidence', 'Evidence explorer'],
  'tab-claims': ['Audit & evidence', 'Published claim audit'],
  'tab-credibility': ['Audit & evidence', 'Management commitments'],
  'tab-reports': ['Output', 'Research reports'],
  'tab-library': ['Output', 'Research library'],
  'tab-governance': ['Research', 'Comparability governance'],
};

class FoodIQApp {
  constructor() {
    this.apiBase = '/api/v1';
    this.state = {
      activePane: 'tab-overview',
      period: 'Q2FY27',
      chartMetric: 'revenue',
      segmentCompany: 'Eternal',
      selectedCompany: 'Eternal',
      finView: 'decomp',
      finSelected: null,
    };
    this.cache = {};
    this.charts = UI.charts;
  }

  async init() {
    try { if (localStorage.getItem('foodiq-sidebar') === 'collapsed') document.body.classList.add('sidebar-collapsed'); } catch (e) { /* storage unavailable */ }
    this.bindEvents();
    const fromHash = this.paneFromHash();
    if (fromHash && fromHash !== 'tab-overview') {
      this.switchTab(fromHash, { fromHash: true });
      this.renderOverview(true);      // fills the sidebar data status
    } else {
      this.updateChrome('tab-overview');
      await this.renderOverview();
    }
  }

  // ---------------------------------------------------------------- Events
  bindEvents() {
    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        document.getElementById('global-search-input')?.focus();
      }
      if (e.key === 'Escape') {
        this.closeAllModals();
        document.getElementById('global-search-dropdown')?.classList.remove('active');
        document.getElementById('user-menu')?.classList.remove('open');
        this.closeMobileNav();
      }
    });

    const input = document.getElementById('global-search-input');
    if (input) {
      input.addEventListener('input', e => this.handleGlobalSearch(e.target.value.trim()));
      input.addEventListener('focus', e => { this.loadSearchIndex(); if (e.target.value.trim()) this.handleGlobalSearch(e.target.value.trim()); });
      input.addEventListener('keydown', e => this.searchKeys(e));
    }

    document.addEventListener('click', (e) => {
      const sc = document.querySelector('.global-search-container');
      if (sc && !sc.contains(e.target)) document.getElementById('global-search-dropdown')?.classList.remove('active');
      const um = document.getElementById('user-menu');
      if (um && !um.contains(e.target)) um.classList.remove('open');
    });

    window.addEventListener('hashchange', () => {
      const p = this.paneFromHash();
      if (p && p !== this.state.activePane) this.switchTab(p, { fromHash: true });
    });
  }

  paneFromHash() {
    const h = (location.hash || '').replace(/^#\/?/, '');
    if (!h) return null;
    const id = 'tab-' + h;
    return PANES[id] ? id : null;
  }

  async apiGet(endpoint) {
    try {
      const res = await fetch(`${this.apiBase}${endpoint}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      console.error(`API GET error on ${endpoint}:`, err);
      return null;
    }
  }

  async apiPost(endpoint, payload) {
    try {
      const res = await fetch(`${this.apiBase}${endpoint}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      console.error(`API POST error on ${endpoint}:`, err);
      return null;
    }
  }

  async cached(key, endpoint) {
    if (!this.cache[key]) this.cache[key] = this.apiGet(endpoint);
    const v = await this.cache[key];
    if (!v) delete this.cache[key];
    return v;
  }

  // ---------------------------------------------------------------- Navigation
  switchTab(paneId, opts = {}) {
    if (paneId.startsWith('pane-')) paneId = paneId.replace('pane-', 'tab-');
    if (!document.getElementById(paneId)) return;
    this.state.activePane = paneId;
    document.querySelectorAll('.workspace-pane').forEach(p => p.classList.toggle('active', p.id === paneId));
    this.updateChrome(paneId);
    if (!opts.fromHash) {
      const h = '#' + paneId.replace('tab-', '');
      if (location.hash !== h) history.pushState(null, '', h);
    }
    this.closeMobileNav();
    window.scrollTo({ top: 0 });
    this.renderCurrentWorkspace(paneId);
  }

  updateChrome(paneId) {
    document.querySelectorAll('.sidebar-nav-item').forEach(b => b.classList.toggle('active', b.getAttribute('data-pane') === paneId));
    const [section, page] = PANES[paneId] || ['FoodIQ', ''];
    const s = document.getElementById('crumb-section'), c = document.getElementById('crumb-page');
    if (s) s.textContent = section;
    if (c) c.textContent = page;
    document.title = `${page} · FoodIQ`;
  }

  switchSubTab(paneId, subTabId) {
    if (paneId.startsWith('pane-')) paneId = paneId.replace('pane-', 'tab-');
    if (paneId === 'tab-financials') { this.state.finView = subTabId === 'margin-bridge' ? 'margin-bridge' : 'decomp'; }
    this.switchTab(paneId);
  }

  toggleNavGroup() { /* navigation groups are now always visible */ }

  toggleSidebar() {
    const collapsed = document.body.classList.toggle('sidebar-collapsed');
    try { localStorage.setItem('foodiq-sidebar', collapsed ? 'collapsed' : 'expanded'); } catch (e) { /* ignore */ }
    setTimeout(() => Object.values(UI.charts).forEach(c => c && c.resize()), 220);
  }
  openMobileNav() { document.body.classList.add('nav-open'); }
  closeMobileNav() { document.body.classList.remove('nav-open'); }
  toggleUserMenu(e) { e.stopPropagation(); document.getElementById('user-menu')?.classList.toggle('open'); }

  selectCompany(company) {
    this.state.selectedCompany = company;
    if (this.state.activePane === 'tab-company') this.renderCompanyAnalysis(company);
    else this.switchTab('tab-company');
  }

  changePeriod(period) {
    this.state.period = period;
    ['overview-period-select', 'company-period-select'].forEach(id => { const el = document.getElementById(id); if (el) el.value = period; });
    this.renderCurrentWorkspace(this.state.activePane);
  }

  fillPeriodSelects(quarters) {
    if (!Array.isArray(quarters) || !quarters.length) return;
    const html = quarters.slice().reverse().map(q => `<option value="${UI.esc(q)}">${UI.esc(UI.quarter(q))}</option>`).join('');
    ['overview-period-select', 'company-period-select'].forEach(id => {
      const el = document.getElementById(id);
      if (el && el.dataset.filled !== '1') { el.innerHTML = html; el.dataset.filled = '1'; }
      if (el) el.value = this.state.period;
    });
  }

  renderCurrentWorkspace(paneId) {
    switch (paneId) {
      case 'tab-overview': return this.renderOverview();
      case 'tab-company': return this.renderCompanyAnalysis(this.state.selectedCompany);
      case 'tab-financials': return this.renderFinancials();
      case 'tab-unit-economics': return this.renderUnitEconomics();
      case 'tab-competitive': return this.renderCompetitive();
      case 'tab-quantitative': return this.renderQuantitative();
      case 'tab-credibility': return this.renderCredibility();
      case 'tab-sources': return this.renderSources();
      default: return null;
    }
  }

  // ================================================================ 1. Overview
  async renderOverview(statusOnly = false) {
    const kpiEl = document.getElementById('overview-kpi-container');
    if (!statusOnly && kpiEl && !this.cache.overviewData) kpiEl.innerHTML = Array.from({ length: 4 }, () => `<div class="kpi">${UI.loading(3)}</div>`).join('');
    const data = await this.apiGet(`/analytics/overview-summary?quarter=${encodeURIComponent(this.state.period)}`);
    if (!data) {
      if (kpiEl) kpiEl.outerHTML = `<div class="kpi-strip" id="overview-kpi-container">${UI.error('The overview summary is unavailable.')}</div>`;
      return;
    }
    this.cache.overviewData = data;
    this.renderDataStatus(data.data_status || {});
    this.fillPeriodSelects(data.available_quarters);
    if (statusOnly) return;

    const q = UI.quarter(data.selected_quarter || this.state.period);
    const ds = data.data_status || {};
    const ctx = document.getElementById('overview-context');
    if (ctx) ctx.innerHTML = [
      `<span class="context-item">Period <strong>${UI.esc(q)}</strong></span>`,
      `<span class="context-item">Currency <strong>INR</strong> · crore unless stated</span>`,
      ds.latest_source_publication ? `<span class="context-item">Latest source published <strong>${UI.esc(ds.latest_source_publication)}</strong></span>` : '',
      ds.metric_observations !== undefined ? `<span class="context-item"><strong>${UI.num(ds.metric_observations, 0)}</strong> observations · ${UI.num(ds.unverified_observations, 0)} unverified excluded</span>` : '',
    ].join('');

    this.renderKpis(data.executive_kpis || []);
    this.renderRevenueTrendChart(data.revenue_trend);

    const tk = document.getElementById('overview-takeaways-container');
    const tkSub = document.getElementById('takeaways-sub');
    if (tkSub) tkSub.textContent = `${q} · each linked to its source page`;
    if (tk) tk.innerHTML = (data.key_takeaways || []).length ? data.key_takeaways.map(t => `
      <li class="clickable" onclick="app.showEvidenceModal('${UI.esc(t.id)}')" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
        <div class="finding-text">${UI.esc(t.text)}</div>
        <div class="item-foot">${UI.status(t.evidence_tier)}<span class="mono">${UI.esc(this.shortSource(t.source_doc))}</span></div>
      </li>`).join('') : `<li>${UI.empty('No findings for this quarter')}</li>`;

    this.renderCommitmentsWidget(data.management_commitments);

    const qc = document.getElementById('overview-quant-container');
    if (qc) qc.innerHTML = (data.quantitative_studies || []).length ? data.quantitative_studies.map(s => `
      <li class="clickable" onclick="app.showStudyModal('${UI.esc(s.study_id)}')" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
        <div style="display:flex; justify-content:space-between; gap:12px; align-items:baseline;">
          <span>${UI.esc(s.display_title || s.title)}</span>
          ${UI.status(s.is_significant_after_fdr ? 'PASS' : 'NOT_EVALUATED', s.significance_label)}
        </div>
        <div class="item-meta" style="margin-top:4px;"><span class="mono">${UI.esc(s.study_id)}</span><span>r ${UI.num(s.r_value, 3)}</span><span>R² ${UI.num(s.r_squared, 3)}</span><span>n ${UI.num(s.sample_size_n, 0)}</span></div>
      </li>`).join('') : `<li>${UI.empty('No studies available')}</li>`;

    this.setSegmentCompany(this.state.segmentCompany);
    this.renderAovScatterChart(data.aov_scatter_data);
  }

  renderDataStatus(ds) {
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = (v === null || v === undefined || v === '') ? '—' : v; };
    set('stat-live', ds.status);
    set('stat-docs', ds.source_documents);
    set('stat-pages', ds.total_pdf_pages !== undefined ? `${ds.total_pdf_pages} (${ds.source_pages_indexed})` : null);
    set('stat-obs', ds.metric_observations);
    set('stat-unverified', ds.unverified_observations);
    set('stat-conflicts', ds.total_source_conflicts !== undefined && ds.total_source_conflicts !== null ? `${ds.open_source_conflicts} of ${ds.total_source_conflicts}` : null);
    set('stat-ingested', ds.last_ingestion_run);
    set('stat-corrected', ds.last_data_correction);
    set('stat-schema', ds.schema_revision ? `schema ${ds.schema_revision}` : null);
  }

  renderKpis(kpis) {
    const el = document.getElementById('overview-kpi-container');
    if (!el) return;
    el.innerHTML = kpis.length ? kpis.map(k => `
      <div class="kpi" role="button" tabindex="0" onclick="app.showKpiModal('${UI.esc(k.id)}')" onkeydown="if(event.key==='Enter')this.click()" title="Show values and sources">
        <div class="kpi-head"><span class="kpi-title">${UI.esc(k.title)}</span>${k.tooltip ? `<span class="kpi-info" data-tip="${UI.esc(k.tooltip)}">${UI.icon('info', 'icon-xs')}</span>` : ''}</div>
        <div class="kpi-rows">
          ${(k.metrics || []).map(m => {
            const unavailable = m.value_type === 'UNAVAILABLE' || m.raw_value === null || m.raw_value === undefined;
            return `<div class="kpi-row">
              ${UI.company(m.company || m.label)}
              <span class="kpi-val ${unavailable ? 'unavailable' : ''} ${m.is_negative ? 'negative' : ''}">${UI.esc(m.value)}</span>
              <span class="kpi-basis">${UI.esc(m.basis || '')}</span>
            </div>`;
          }).join('')}
        </div>
        <div class="kpi-foot"><span class="delta">${UI.esc(k.yoy_delta || '')}</span><span>Sources</span></div>
      </div>`).join('') : UI.empty('No headline metrics for this quarter');
  }

  shortSource(s) {
    if (!s) return 'no source';
    const m = String(s).match(/^(.*?)(?:,\s*p\.?\s*(\d+))?$/);
    const name = (m && m[1]) || s;
    const short = name.length > 34 ? name.slice(0, 31) + '…' : name;
    return m && m[2] ? `${short}, p. ${m[2]}` : short;
  }

  // ---------------------------------------------------------------- Trend chart
  setChartMetric(metric) {
    this.state.chartMetric = metric;
    UI.setActive('#btn-chart-rev, #btn-chart-gov, #btn-chart-cm', b => (b.id === 'btn-chart-rev' && metric === 'revenue') || (b.id === 'btn-chart-gov' && metric === 'gov_nov') || (b.id === 'btn-chart-cm' && metric === 'cm_pct'));
    this.renderRevenueTrendChart(this.cache.overviewData?.revenue_trend);
  }

  renderRevenueTrendChart(t) {
    if (!t) { UI.chartMessage('revenueTrendChart', 'Trend data is unavailable.'); return; }
    const C = UI.colors, mode = this.state.chartMetric;
    const title = document.getElementById('trend-title'), sub = document.getElementById('trend-sub');
    const legend = document.getElementById('trend-legend'), notes = document.getElementById('trend-notes');
    const cr = v => (v === null || v === undefined) ? 'not reported' : `₹${Number(v).toLocaleString('en-US')} Cr`;
    let datasets, yTitle, yFmt, tipFmt, legendItems;

    if (mode === 'cm_pct') {
      title.textContent = 'Quick commerce contribution margin';
      sub.textContent = '% of GOV · Instamart as reported; Blinkit does not disclose a comparable figure';
      datasets = [{ type: 'line', label: 'Instamart CM (% of GOV)', data: t.instamart_cm, borderColor: C.swiggy, backgroundColor: C.swiggy, spanGaps: false }];
      const blinkitAny = (t.blinkit_cm || []).some(v => v !== null && v !== undefined);
      if (blinkitAny) datasets.unshift({ type: 'line', label: 'Blinkit CM', data: t.blinkit_cm, borderColor: C.eternal, backgroundColor: C.eternal, spanGaps: false });
      yTitle = 'Contribution margin, % of GOV';
      yFmt = v => `${v}%`;
      tipFmt = v => (v === null || v === undefined) ? 'not disclosed' : `${Number(v).toFixed(1)}%`;
      legendItems = [{ label: 'Instamart (Swiggy)', color: C.swiggy, line: true }].concat(blinkitAny ? [{ label: 'Blinkit (Eternal)', color: C.eternal, line: true }] : [{ label: 'Blinkit: not disclosed', color: '#D3D8DF', line: true }]);
    } else {
      const rev = mode === 'revenue';
      title.textContent = rev ? 'Consolidated adjusted revenue by quarter' : 'B2C order value by quarter';
      sub.textContent = rev ? 'INR crore · as each company defines it; not a like-for-like comparison' : 'INR crore · Eternal reports NOV, Swiggy reports GOV: different measures';
      const e = rev ? t.eternal_revenue : t.eternal_gov_nov, s = rev ? t.swiggy_revenue : t.swiggy_gov_nov;
      const eL = rev ? 'Eternal adjusted revenue' : 'Eternal B2C NOV', sL = rev ? 'Swiggy adjusted revenue' : 'Swiggy B2C GOV';
      datasets = [
        { type: 'bar', label: eL, data: e, backgroundColor: C.eternal, barPercentage: 0.82, categoryPercentage: 0.62 },
        { type: 'bar', label: sL, data: s, backgroundColor: C.swiggy, barPercentage: 0.82, categoryPercentage: 0.62 },
      ];
      yTitle = 'INR crore';
      yFmt = v => Number(v).toLocaleString('en-US');
      tipFmt = cr;
      legendItems = [{ label: rev ? 'Eternal' : 'Eternal (NOV)', color: C.eternal }, { label: rev ? 'Swiggy' : 'Swiggy (GOV)', color: C.swiggy }];
    }
    legend.innerHTML = UI.legend(legendItems);
    notes.innerHTML = (t.notes || []).map(n => `<p>${UI.esc(n)}</p>`).join('');

    UI.chart('revenueTrendChart', {
      data: { labels: t.quarters, datasets },
      options: {
        interaction: { mode: 'index', intersect: false },
        plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${tipFmt(c.raw)}` } } },
        scales: {
          x: UI.xAxis(''),
          y: UI.axis(yTitle, { beginAtZero: mode !== 'cm_pct', ticks: { padding: 8, color: C.text, callback: yFmt },
            grid: { color: ctx => (mode === 'cm_pct' && ctx.tick && ctx.tick.value === 0) ? '#9AA2AE' : C.grid, drawTicks: false } }),
        },
      },
    });
  }

  // ---------------------------------------------------------------- Segment table
  setSegmentCompany(comp) {
    this.state.segmentCompany = comp;
    UI.setActive('#btn-seg-eternal, #btn-seg-swiggy', b => b.id === (comp === 'Eternal' ? 'btn-seg-eternal' : 'btn-seg-swiggy'));
    const title = document.getElementById('segment-table-title');
    if (title) title.textContent = `Segment performance, ${comp} · ${UI.quarter(this.state.period)}`;
    this.renderSegmentPerformanceTable(comp);
  }

  renderSegmentPerformanceTable(company) {
    const tbody = document.getElementById('overview-segment-tbody');
    if (!tbody || !this.cache.overviewData?.segment_tables) return;
    const rows = this.cache.overviewData.segment_tables[company] || [];
    const cell = (txt, neg) => `<span class="${neg ? 'neg' : ''}">${UI.esc(txt === null || txt === undefined || txt === '' ? '—' : txt)}</span>`;
    tbody.innerHTML = rows.length ? rows.map(r => {
      const total = r.is_total || /^total/i.test(r.segment || '');
      return `<tr class="${total ? 'total-row' : ''}">
        <td>${UI.esc(r.segment)}${r.revenue_measure && !total ? `<span class="cell-sub">${UI.esc(r.revenue_measure)}</span>` : ''}</td>
        <td class="r">${cell(r.flow_formatted)}${r.flow_basis ? ` <span class="tag">${UI.esc(r.flow_basis)}</span>` : ''}</td>
        <td class="r">${cell(r.revenue_formatted)}</td>
        <td class="r">${cell(r.cm_formatted, r.is_cm_negative)}</td>
        <td class="r">${cell(r.adj_ebitda_formatted, r.is_ebitda_negative)}</td>
        <td class="r">${cell(r.yoy_growth, String(r.yoy_growth || '').startsWith('-'))}</td>
      </tr>`;
    }).join('') : UI.emptyRow(6, 'No segment disclosures for this quarter');
  }

  renderCommitmentsWidget(mc) {
    const el = document.getElementById('overview-commitments-container');
    if (!el) return;
    if (!mc) { el.innerHTML = UI.empty('Commitment summary unavailable'); return; }
    el.innerHTML = ['eternal', 'swiggy'].filter(k => mc[k]).map(k => {
      const c = mc[k];
      const total = c.total_commitments || 0;
      const notDelivered = Math.max((c.evaluable_count || 0) - (c.delivered_count || 0), 0);
      const w = n => total ? `${(n / total) * 100}%` : '0';
      return `<div class="commit-co" onclick="app.switchTab('tab-credibility')" role="button" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
        <div class="commit-co-head">
          <span class="commit-co-name">${UI.company(c.company)}</span>
          <span class="commit-co-figure"><strong>${UI.num(c.delivered_count, 0)}</strong> of ${UI.num(c.evaluable_count, 0)} evaluable delivered</span>
        </div>
        <div class="pbar" title="${UI.esc(c.statement || '')}"><span style="width:${w(c.delivered_count)};background:var(--pos)"></span><span style="width:${w(notDelivered)};background:#C58A1A"></span><span style="width:${w(c.pending_count)};background:#DADEE4"></span></div>
        <div class="legend-inline"><span><i style="background:var(--pos)"></i>Delivered ${UI.num(c.delivered_count, 0)}</span><span><i style="background:#C58A1A"></i>Not fully delivered ${UI.num(notDelivered, 0)}</span><span><i style="background:#DADEE4"></i>Not yet evaluable ${UI.num(c.pending_count, 0)} of ${UI.num(total, 0)}</span></div>
      </div>`;
    }).join('');
  }

  // ---------------------------------------------------------------- Scatter
  renderAovScatterChart(sd) {
    if (!sd) { UI.chartMessage('aovScatterChart', 'Scatter data is unavailable.'); return; }
    const C = UI.colors;
    const r2b = document.getElementById('r2-blinkit'), r2i = document.getElementById('r2-instamart');
    if (r2b) r2b.textContent = sd.blinkit.n ? `Blinkit R² ${sd.blinkit.r_squared_formatted}` : 'Blinkit: AOV and CM not disclosed';
    if (r2i) r2i.textContent = sd.instamart.r_squared_formatted ? `Instamart R² ${sd.instamart.r_squared_formatted}` : 'Instamart: —';
    const series = [];
    const legend = [];
    [['blinkit', 'Blinkit (Eternal)', C.eternal], ['instamart', 'Instamart (Swiggy)', C.swiggy]].forEach(([k, label, color]) => {
      const d = sd[k];
      const pts = (d.points || []).map(p => ({ x: p.aov, y: p.cm, q: p.quarter }));
      if (!pts.length) return;
      series.push({ type: 'scatter', label, data: pts, backgroundColor: color, borderColor: color, pointRadius: 4, pointHoverRadius: 6 });
      legend.push({ label, color });
      if (d.slope !== null && d.slope !== undefined) {
        // Fitted line drawn only across the observed AOV range (no extrapolation)
        const xs = pts.map(p => p.x), lo = Math.min(...xs), hi = Math.max(...xs);
        series.push({ type: 'line', label: `${label} fitted`, data: [{ x: lo, y: d.slope * lo + d.intercept }, { x: hi, y: d.slope * hi + d.intercept }], borderColor: color, borderWidth: 1.25, borderDash: [4, 4], pointRadius: 0, pointHoverRadius: 0 });
        legend.push({ label: 'Fitted (observed range)', color, line: true, dashed: true });
      }
    });
    const lg = document.getElementById('scatter-legend');
    if (lg) lg.innerHTML = UI.legend(legend);
    if (!series.length) { UI.chartMessage('aovScatterChart', 'Neither company discloses both AOV and contribution margin for quick commerce.'); return; }
    UI.chart('aovScatterChart', {
      type: 'scatter',
      data: { datasets: series },
      options: {
        plugins: { tooltip: { filter: i => i.dataset.type !== 'line', callbacks: { title: i => i[0]?.raw?.q ? UI.quarter(i[0].raw.q) : '', label: c => ` ${c.dataset.label}: AOV ₹${c.raw.x}, CM ${Number(c.raw.y).toFixed(1)}% of GOV` } } },
        scales: {
          x: UI.axis('Average order value (₹)', { type: 'linear', grace: '5%', grid: { display: false }, border: { color: C.axis } }),
          y: UI.axis('CM, % of GOV', { grace: '10%', ticks: { padding: 8, color: C.text, callback: v => `${v}%` }, grid: { color: ctx => ctx.tick && ctx.tick.value === 0 ? '#9AA2AE' : C.grid, drawTicks: false } }),
        },
      },
    });
  }

  // ---------------------------------------------------------------- Overview modals
  showKpiModal(kpiId) {
    const kpi = (this.cache.overviewData?.executive_kpis || []).find(k => k.id === kpiId);
    if (!kpi) return;
    const rows = (kpi.metrics || []).map(m => `<tr><td>${UI.company(m.company || m.label)}<span class="cell-sub">${UI.esc(m.label)}</span></td><td class="r">${UI.esc(m.value)}</td><td>${UI.status(m.value_type)}</td><td>${UI.esc(m.basis || '—')}</td><td class="mono xsmall">${UI.esc(m.source || 'No source: value unavailable')}</td></tr>`).join('');
    this.openDrilldown(kpi.title, `${UI.quarter(this.cache.overviewData.selected_quarter)} · metric code ${kpiId}`, `
      ${kpi.tooltip ? `<div class="note">${UI.icon('info')}<span>${UI.esc(kpi.tooltip)}</span></div>` : ''}
      <h4 style="margin-top:var(--s5)">Values and sources</h4>
      <div class="table-wrap"><table class="tbl"><thead><tr><th>Company</th><th class="r">Value</th><th>Type</th><th>Basis</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${kpi.yoy_delta ? `<h4>Year-on-year</h4><p>${UI.esc(kpi.yoy_delta)}</p>` : ''}
      ${kpi.calculation ? `<h4>Calculation</h4><p class="mono small">${UI.esc(kpi.calculation)}</p>` : ''}`);
  }

  async showEvidenceModal(takeawayId) {
    const t = (this.cache.overviewData?.key_takeaways || []).find(x => x.id === takeawayId);
    if (!t) return;
    const src = await this.resolveSource(t.source_doc);
    this.openEvidence('Source of finding', `${UI.quarter(this.cache.overviewData.selected_quarter)} · ${t.id}`, `
      <blockquote class="quote">${UI.esc(t.text)}</blockquote>
      <h4 style="margin-top:var(--s5)">Evidence</h4>
      <dl class="kv-grid">
        <dt>Evidence tier</dt><dd>${UI.status(t.evidence_tier)}</dd>
        <dt>Finding type</dt><dd>${UI.esc(UI.humanize(t.type))}</dd>
        ${this.sourceRows(src)}
      </dl>`);
  }

  async showSource(fileName, page, context) {
    const src = await this.resolveSource(`${fileName}${page ? ', p. ' + page : ''}`);
    this.openEvidence('Source disclosure', context || '', `<dl class="kv-grid">${this.sourceRows(src)}</dl>`);
  }

  sourceRows(src) {
    return `<dt>Source document</dt><dd class="mono small">${UI.esc(src.fileName || 'not recorded')}</dd>
      <dt>Physical page</dt><dd>${src.page ? UI.esc(src.page) : '<span class="na">not recorded</span>'}</dd>
      ${src.doc ? `<dt>Document</dt><dd>${UI.esc(src.doc.document_id)} · ${UI.esc(src.doc.document_type || '')} · ${UI.esc(src.doc.fiscal_quarter || '')} ${UI.esc(src.doc.fiscal_year || '')}</dd>` : ''}
      <dt>Open</dt><dd>${src.pdfUrl ? `<a href="${src.pdfUrl}" target="_blank" rel="noopener">${UI.icon('external', 'icon-sm')} Open the PDF${src.page ? ' at page ' + UI.esc(src.page) : ''}</a>` : '<span class="na">No verified file for this source in the archive</span>'}</dd>`;
  }

  async resolveSource(sourceStr) {
    const m = String(sourceStr || '').match(/^(.*?)(?:,\s*p\.?\s*(\d+))?$/);
    const fileName = m ? m[1].trim() : '', page = m && m[2] ? parseInt(m[2], 10) : null;
    const docs = await this.cached('evDocs', '/evidence/documents');
    const list = docs && Array.isArray(docs.data) ? docs.data : [];
    const doc = list.find(d => d.original_file_name === fileName);
    const pdfUrl = doc && doc.pdf_url ? `${doc.pdf_url.split('#')[0]}${page ? '#page=' + page : ''}` : null;
    return { fileName, page, doc, pdfUrl };
  }

  async showStudyModal(studyId) {
    const data = await this.cached('quant', '/quantitative/relationships');
    const s = (data?.studies || []).find(x => x.study_id === studyId);
    if (!s) { this.openDrilldown(studyId, '', UI.empty('Study details are unavailable')); return; }
    const p = v => UI.isNum(v) ? (v < 0.0001 ? '< 0.0001' : v.toFixed(4)) : '—';
    const qs = s.quarters_evaluated || [];
    this.openDrilldown(s.title, `${s.study_id} · ${s.company || ''} ${s.segment ? '· ' + UI.humanize(s.segment) : ''}`, `
      <div style="display:flex; gap:var(--s3); flex-wrap:wrap; margin-bottom:var(--s4);">
        ${UI.status(s.is_significant_after_fdr ? 'PASS' : 'NOT_EVALUATED', s.is_significant_after_fdr ? 'Significant after FDR correction' : 'Not significant after FDR correction', 'strong')}
        ${s.statistical_finding ? UI.tag(UI.humanize(s.statistical_finding)) : ''}
      </div>
      <dl class="kv-grid">
        <dt>Variables</dt><dd><span class="mono">${UI.esc(s.metric_x)}</span> against <span class="mono">${UI.esc(s.metric_y)}</span></dd>
        <dt>Sample</dt><dd>n = ${UI.num(s.sample_size_n, 0)}${qs.length ? ` · ${UI.esc(UI.quarter(qs[0]))} to ${UI.esc(UI.quarter(qs[qs.length - 1]))}` : ''}</dd>
        <dt>Levels</dt><dd class="num">Pearson r ${UI.num(s.pearson_r_level, 3)} · Spearman ρ ${UI.num(s.spearman_rho_level, 3)} · R² ${UI.num(s.r_squared, 3)} · p ${p(s.p_value_level)}${Array.isArray(s.ci_95_level) ? ` · 95% CI ${UI.num(s.ci_95_level[0], 3)} to ${UI.num(s.ci_95_level[1], 3)}` : ''}</dd>
        <dt>First differences</dt><dd class="num">r ${UI.num(s.first_difference_detrending_r, 3)} · p ${p(s.first_difference_p_value)}</dd>
        <dt>One-quarter lag</dt><dd class="num">r ${UI.num(s.lag_1_correlation_r, 3)} · p ${p(s.lag_1_p_value)}</dd>
        <dt>FDR (Benjamini–Hochberg)</dt><dd class="num">rank ${UI.num(s.bh_rank, 0)} · critical value ${UI.num(s.bh_critical_value, 4)}</dd>
      </dl>
      ${s.economic_interpretation ? `<h4>Interpretation</h4><p>${UI.esc(s.economic_interpretation)}</p>` : ''}
      ${s.confounding_variables ? `<h4>Possible confounders</h4><p>${UI.esc(s.confounding_variables)}</p>` : ''}
      ${s.methodological_limitations ? `<h4>Limitations</h4><div class="note warn">${UI.icon('alert')}<span>${UI.esc(s.methodological_limitations)}</span></div>` : ''}`);
  }

  openDrilldown(title, sub, body) {
    document.getElementById('drilldown-title').textContent = title;
    document.getElementById('drilldown-sub').textContent = sub || '';
    document.getElementById('drilldown-body').innerHTML = body;
    this.openModal('modal-drilldown');
  }
  openEvidence(title, sub, body) {
    document.getElementById('modal-evidence-title').textContent = title;
    document.getElementById('modal-evidence-sub').textContent = sub || '';
    document.getElementById('modal-evidence-body').innerHTML = body;
    this.openModal('modal-evidence');
  }

  // ================================================================ 2. Company profiles
  async renderCompanyAnalysis(company) {
    UI.setActive('#co-tab-eternal, #co-tab-swiggy', b => b.id === (company === 'Eternal' ? 'co-tab-eternal' : 'co-tab-swiggy'));
    const tbody = document.getElementById('company-table-tbody');
    if (tbody && !tbody.innerHTML.trim()) tbody.innerHTML = UI.loadingRow(8);
    const data = await this.apiGet(`/analytics/company-overview?company=${encodeURIComponent(company)}&quarter=${encodeURIComponent(this.state.period)}`);
    if (!data) { if (tbody) tbody.innerHTML = UI.errorRow(8, 'Company data is unavailable.'); return; }
    this.fillPeriodSelects(data.available_quarters);

    const title = document.getElementById('company-pane-title'), sub = document.getElementById('company-pane-subtitle');
    if (title) title.textContent = data.company;
    if (sub) sub.innerHTML = `${UI.esc(data.ticker)} · segment disclosures for ${UI.esc(UI.quarter(data.selected_quarter))}${data.is_latest ? ' (latest reported quarter)' : ''}, with the source page of every figure.`;

    const summary = document.getElementById('company-profile-summary');
    if (summary && data.company_totals) {
      const t = data.company_totals;
      const stat = x => x ? `<div class="stat">
        <div class="stat-label">${UI.esc(x.label)}</div>
        <div class="stat-value ${UI.isNum(x.value_cr) && x.value_cr < 0 ? 'neg' : ''}">${UI.isNum(x.value_cr) ? UI.cr(x.value_cr) + ' <span class="small muted">Cr</span>' : '<span class="na small">Not in database</span>'}</div>
        <div class="stat-note">${UI.status(x.value_type)} ${x.source_doc ? `· <a onclick="app.showSource('${UI.esc(x.source_doc)}', ${parseInt(x.source_page, 10) || 'null'}, '${UI.esc(x.label)}')">${UI.esc(this.shortSource(x.source_doc + ', p. ' + x.source_page))}</a>` : ''}</div>
      </div>` : '';
      summary.innerHTML = `<div class="stat-strip">${stat(t.flow)}${stat(t.adjusted_revenue)}${stat(t.adj_ebitda)}</div>`;
    }

    document.getElementById('company-table-thead').innerHTML = `<tr><th>Segment</th><th>Flow</th><th class="r">Flow (₹ Cr)</th><th class="r">Revenue (₹ Cr)</th><th class="r">Take rate</th><th class="r">CM %</th><th class="r">Adj. EBITDA (₹ Cr)</th><th class="r">Adj. EBITDA margin</th><th>Source</th></tr>`;
    const pct = (v, d, basis) => UI.isNum(v) ? `${UI.num(v, d, { fixed: true, suffix: '%' })} ${basis}` : UI.NA;
    tbody.innerHTML = (data.segments || []).length ? data.segments.map(s => `
      <tr class="${s.segment_id === 'Total' ? 'total-row' : ''}">
        <td>${UI.esc(s.segment_name)}${s.revenue_measure ? `<span class="cell-sub">${UI.esc(s.revenue_measure)}</span>` : ''}</td>
        <td>${s.flow_label ? UI.tag(s.flow_label) : UI.NA}</td>
        <td class="r">${UI.isNum(s.flow_val_cr) ? UI.num(s.flow_val_cr, 0) : UI.NA}</td>
        <td class="r">${UI.isNum(s.adjusted_revenue_cr) ? UI.num(s.adjusted_revenue_cr, 0) : (UI.isNum(s.statutory_revenue_cr) ? UI.num(s.statutory_revenue_cr, 0) + '<span class="cell-sub">reported</span>' : UI.NA)}</td>
        <td class="r">${pct(s.take_rate_pct, 2, app.basisLabel(s.take_rate_basis))}</td>
        <td class="r ${s.contribution_margin_pct < 0 ? 'neg' : ''}">${UI.isNum(s.contribution_margin_pct) ? UI.num(s.contribution_margin_pct, 1, { fixed: true, suffix: '%' }) + ' ' + app.basisLabel(s.contribution_margin_basis) : '<span class="na" title="Not disclosed">n/d</span>'}</td>
        <td class="r ${s.adj_ebitda_cr < 0 ? 'neg' : ''}">${UI.isNum(s.adj_ebitda_cr) ? UI.num(s.adj_ebitda_cr, 0) : UI.NA}</td>
        <td class="r">${pct(s.adj_ebitda_margin_pct, 2, app.basisLabel(s.margin_basis))}</td>
        <td>${s.source_doc ? `<a class="src-link" onclick="app.showSource('${UI.esc(s.source_doc)}', ${parseInt(s.source_page, 10) || 'null'}, '${UI.esc(s.segment_name)}')">${UI.icon('file')}p. ${UI.esc(s.source_page)}</a>` : '<span class="src-none">no source</span>'}</td>
      </tr>`).join('') : UI.emptyRow(9, 'No segment disclosures for this quarter');
  }

  basisLabel(basis) {
    // Turns a recorded denominator code into a short label, e.g. 'of NOV, derived'
    if (!basis) return '';
    const b = String(basis).toUpperCase();
    const den = b.endsWith('B2C_GOV') ? 'B2C GOV' : b.endsWith('ADJUSTED_REVENUE') ? 'adj. revenue' : b.endsWith('GOV') ? 'GOV' : b.endsWith('NOV') ? 'NOV' : b.endsWith('REVENUE') ? 'revenue' : b;
    return `<span class="tag" title="${UI.esc(basis)}">of ${den}${b.startsWith('DERIVED') ? ', derived' : ''}</span>`;
  }

  // ================================================================ 3. Financial analysis
  async renderFinancials() { return this.switchFinancialView(this.state.finView); }

  async switchFinancialView(view) {
    this.state.finView = view === 'margin-bridge' ? 'margin-bridge' : 'decomp';
    const isDecomp = this.state.finView === 'decomp';
    UI.setActive('#fin-tab-decomp, #fin-tab-margin', b => b.id === (isDecomp ? 'fin-tab-decomp' : 'fin-tab-margin'));
    const tbody = document.getElementById('financials-tbody');
    tbody.innerHTML = UI.loadingRow(8);
    const res = isDecomp ? await this.cached('decomp', '/analytics/decomposition') : await this.cached('bridge', '/analytics/margin-bridge');
    if (!res || !Array.isArray(res.data)) { tbody.innerHTML = UI.errorRow(8, 'Decomposition data is unavailable.'); return; }
    const rows = res.data;
    const keyOf = r => isDecomp ? `${r.company}|${r.segment}` : `${r.company}|${r.segment}|${r.margin_metric}`;
    const eligible = r => isDecomp ? /^ELIGIBLE/.test(r.status || '') : /RECONCILED/.test(r.status || '');
    const keys = [...new Set(rows.map(keyOf))];
    const sel = document.getElementById('fin-series');
    const label = k => { const [c, s, m] = k.split('|'); return `${c} · ${UI.humanize(s).replace('Quickcommerce', 'Quick commerce')}${m ? ' · ' + (m === 'contribution_margin_pct' ? 'contribution margin' : 'adj. EBITDA margin') : ''}`; };
    const prev = sel.dataset.view === this.state.finView ? sel.value : '';
    sel.innerHTML = keys.map(k => { const n = rows.filter(r => keyOf(r) === k && eligible(r)).length; return `<option value="${UI.esc(k)}">${UI.esc(label(k))}${n ? '' : ' (not decomposable)'}</option>`; }).join('');
    sel.dataset.view = this.state.finView;
    sel.value = prev && keys.includes(prev) ? prev : (keys.find(k => rows.some(r => keyOf(r) === k && eligible(r))) || keys[0]);
    this.cache.finRows = { rows, keyOf, eligible, isDecomp };
    this.state.finSelected = null;
    this.renderFinancialView();
  }

  renderFinancialView() {
    const f = this.cache.finRows;
    if (!f) return;
    const key = document.getElementById('fin-series').value;
    const rows = f.rows.filter(r => f.keyOf(r) === key).sort((a, b) => UI.quarterKey(b.quarter) - UI.quarterKey(a.quarter));
    const thead = document.getElementById('financials-thead'), tbody = document.getElementById('financials-tbody');
    const title = document.getElementById('financials-card-title'), sub = document.getElementById('financials-card-sub');
    const meta = document.getElementById('fin-meta');
    const nElig = rows.filter(f.eligible).length;
    meta.textContent = `${rows.length} quarter pairs · ${nElig} decomposable`;
    const prevQ = r => { const i = UI.quarterKey(r.quarter) - 1; const q = ((i - 1) % 4) + 1, y = Math.floor((i - 1) / 4); return i > 0 ? `Q${q}FY${y}` : ''; };
    const pair = r => `${UI.quarter(prevQ(r))} → ${UI.quarter(r.quarter)}`;

    if (f.isDecomp) {
      const basis = (rows[0]?.metric_basis || '').replace(/_cr$/, '').toUpperCase();
      title.textContent = `${basis || 'Order value'} change: volume, basket and interaction`;
      sub.textContent = `INR crore · exact four-term identity: volume + basket + interaction + residual = change in ${basis}`;
      thead.innerHTML = `<tr><th>Period</th><th class="r">Previous ${UI.esc(basis)}</th><th class="r">Volume effect</th><th class="r">Basket effect</th><th class="r">Interaction</th><th class="r">Residual</th><th class="r">Total change</th><th class="r">Growth</th><th>Status</th></tr>`;
      tbody.innerHTML = rows.length ? rows.map((r, i) => `
        <tr class="clickable" data-idx="${i}" onclick="app.selectFinRow(${i})">
          <td class="nowrap">${UI.esc(pair(r))}</td>
          <td class="r">${UI.num(r.previous_value, 0)}</td>
          <td class="r">${UI.num(r.volume_effect_cr, 1, { signed: true, color: true })}</td>
          <td class="r">${UI.num(r.basket_effect_cr, 1, { signed: true, color: true })}</td>
          <td class="r">${UI.num(r.interaction_effect_cr, 1, { signed: true })}</td>
          <td class="r">${UI.num(r.residual_cr, 2, { signed: true })}</td>
          <td class="r strong">${UI.num(r.delta_value, 1, { signed: true, color: true })}</td>
          <td class="r">${UI.isNum(r.growth_rate_pct) ? UI.pct(r.growth_rate_pct, 1, true) : UI.NA}</td>
          <td>${UI.status(r.status)}</td>
        </tr>`).join('') : UI.emptyRow(9, 'No decompositions for this series');
    } else {
      const r0 = rows[0] || {};
      const measure = r0.margin_metric === 'contribution_margin_pct' ? 'Contribution margin' : 'Adj. EBITDA margin';
      const top = String(r0.topline_metric || '').replace('_cr', '').toUpperCase();
      title.textContent = `${measure} bridge`;
      sub.innerHTML = `Basis points · margin as % of ${UI.esc(top)}${r0.company === 'Eternal' ? ' (derived)' : ''} · change = take-rate effect + unallocated cost effect + residual`;
      thead.innerHTML = `<tr><th>Period</th><th class="r">Margin from → to</th><th class="r">Take-rate effect</th><th class="r">Unallocated cost effect</th><th class="r">Residual</th><th class="r">Total change</th><th>Status</th></tr>`;
      tbody.innerHTML = rows.length ? rows.map((b, i) => `
        <tr class="clickable" data-idx="${i}" onclick="app.selectFinRow(${i})">
          <td class="nowrap">${UI.esc(pair(b))}</td>
          <td class="r">${UI.isNum(b.previous_margin_pct) ? UI.pct(b.previous_margin_pct, 2) : '—'} → ${UI.isNum(b.current_margin_pct) ? UI.pct(b.current_margin_pct, 2) : '—'}</td>
          <td class="r">${UI.num(b.take_rate_effect_bps, 1, { signed: true, color: true })}</td>
          <td class="r">${UI.num(b.unallocated_cost_efficiency_bps, 1, { signed: true, color: true })}</td>
          <td class="r">${UI.num(b.bridge_residual_bps, 1, { signed: true })}</td>
          <td class="r strong">${UI.isNum(b.delta_margin_bps) ? UI.num(b.delta_margin_bps, 1, { signed: true, color: true }) + ' bps' : UI.NA}</td>
          <td>${UI.status(b.status)}</td>
        </tr>`).join('') : UI.emptyRow(7, 'No margin bridges for this series');
    }
    this.cache.finVisible = rows;
    const firstElig = rows.findIndex(f.eligible);
    this.selectFinRow(firstElig >= 0 ? firstElig : 0);
  }

  selectFinRow(i) {
    const f = this.cache.finRows, rows = this.cache.finVisible || [];
    const r = rows[i];
    document.querySelectorAll('#financials-tbody tr').forEach(tr => tr.classList.toggle('selected', tr.dataset.idx === String(i)));
    const detail = document.getElementById('fin-detail');
    const ctitle = document.getElementById('financials-chart-title'), csub = document.getElementById('financials-chart-sub');
    if (!r) { UI.chartMessage('finWaterfallChart', 'No data for this series.'); detail.innerHTML = ''; return; }
    const C = UI.colors;
    const src = r.source_doc ? `<a class="src-link" onclick="app.showSource('${UI.esc(r.source_doc)}', ${parseInt(r.source_page, 10) || 'null'}, 'Decomposition input')">${UI.icon('file')}${UI.esc(this.shortSource(r.source_doc + ', p. ' + r.source_page))}</a>` : '<span class="src-none">no source</span>';
    ctitle.textContent = `${r.company} · ${UI.humanize(r.segment).replace('Quickcommerce', 'Quick commerce')} · ${UI.quarter(r.quarter)}`;

    let steps, unit;
    if (f.isDecomp) {
      unit = '₹ Cr';
      csub.textContent = 'INR crore · from the previous quarter to the selected quarter';
      csub.textContent = `INR crore · change from ₹${UI.plain(r.previous_value, 0)} Cr to ₹${UI.plain(r.current_value, 0)} Cr`;
      steps = UI.isNum(r.volume_effect_cr) ? [
        { label: 'Volume', value: r.volume_effect_cr }, { label: 'Basket (AOV)', value: r.basket_effect_cr },
        { label: 'Interaction', value: r.interaction_effect_cr }, { label: 'Residual', value: r.residual_cr },
        { label: 'Total change', value: r.delta_value, total: true },
      ] : null;
      detail.innerHTML = `<dl class="kv-grid">
        <dt>Status</dt><dd>${UI.status(r.status)}</dd>
        <dt>Value</dt><dd class="num">₹${UI.plain(r.previous_value, 0)} → ₹${UI.plain(r.current_value, 0)} Cr</dd>
        <dt>Orders (mn)</dt><dd class="num">${UI.num(r.previous_orders_mn, 1)} → ${UI.num(r.total_orders_mn, 1)}</dd>
        <dt>AOV (₹)</dt><dd class="num">${UI.num(r.previous_aov_inr, 0)} → ${UI.num(r.aov_inr, 0)}</dd>
        <dt>Shares of change</dt><dd class="num small">volume ${UI.pct(r.volume_share_pct)} · basket ${UI.pct(r.basket_share_pct)} · interaction ${UI.pct(r.interaction_share_pct)} · residual ${UI.pct(r.residual_share_pct)}</dd>
        <dt>Source</dt><dd>${src}</dd>
      </dl>${r.methodology_notes ? `<p class="small secondary" style="margin-top:var(--s3)">${UI.esc(r.methodology_notes)}</p>` : ''}`;
    } else {
      unit = 'bps';
      csub.textContent = 'Basis points · components of the margin change';
      steps = UI.isNum(r.delta_margin_bps) ? [
        { label: 'Take-rate effect', value: r.take_rate_effect_bps }, { label: 'Unallocated cost effect', value: r.unallocated_cost_efficiency_bps },
        { label: 'Residual', value: r.bridge_residual_bps }, { label: 'Total change', value: r.delta_margin_bps, total: true },
      ] : null;
      detail.innerHTML = `<dl class="kv-grid">
        <dt>Status</dt><dd>${UI.status(r.status)}</dd>
        <dt>Margin</dt><dd class="num">${UI.pct(r.previous_margin_pct, 2)} → ${UI.pct(r.current_margin_pct, 2)}</dd>
        <dt>Take rate</dt><dd class="num">${UI.pct(r.previous_take_rate_pct, 2)} → ${UI.pct(r.take_rate_pct, 2)}</dd>
        <dt>Bridge type</dt><dd>${UI.esc(UI.humanize(r.bridge_type))}</dd>
        <dt>Source</dt><dd>${src}</dd>
      </dl>${r.methodology_notes ? `<p class="small secondary" style="margin-top:var(--s3)">${UI.esc(r.methodology_notes)}</p>` : ''}`;
    }
    if (!steps || steps.some(s => !UI.isNum(s.value))) { UI.chartMessage('finWaterfallChart', `Not decomposable: ${UI.humanize(r.status)}.`); return; }

    // Floating bars: positions are drawing coordinates for the API's components; totals use the API's own values
    let run = 0;
    const bars = steps.map((s, idx) => {
      if (s.total) { run = s.value; return [0, s.value]; }
      if (idx === 0) run = 0;
      const from = run; run += s.value; return [from, run];
    });
    UI.chart('finWaterfallChart', {
      type: 'bar',
      data: { labels: steps.map(s => s.label), datasets: [{ data: bars, backgroundColor: steps.map(s => s.total ? '#4B5565' : (s.value < 0 ? C.neg : C.pos)), barPercentage: 0.6 }] },
      options: {
        plugins: { tooltip: { displayColors: false, callbacks: { label: c => ` ${UI.plain(steps[c.dataIndex].value, 2)} ${unit}` } } },
        scales: { x: UI.xAxis(''), y: UI.axis(unit === 'bps' ? 'Basis points' : 'INR crore', { beginAtZero: true, grace: '6%', ticks: { padding: 8, color: C.text, callback: v => Number(v).toLocaleString('en-US') } }) },
      },
    });
  }

  // ================================================================ 4. Unit economics
  async renderUnitEconomics() {
    const tbody = document.getElementById('unit-econ-tbody'), netBody = document.getElementById('store-network-tbody');
    if (tbody && !tbody.innerHTML.trim()) tbody.innerHTML = UI.loadingRow(9);
    const [ue, net] = await Promise.all([this.cached('ue', '/analytics/unit-economics'), this.cached('net', '/analytics/network-comparison')]);
    const inr = (v, d = 0, color = false) => UI.isNum(v) ? UI.num(v, d, { prefix: '₹', color }) : UI.NA;
    if (tbody) tbody.innerHTML = !ue?.data ? UI.errorRow(9, 'Unit economics are unavailable.') : ue.data.slice().sort((a, b) => a.company.localeCompare(b.company) || UI.quarterKey(b.quarter) - UI.quarterKey(a.quarter)).map(u => `
      <tr>
        <td>${UI.company(u.company)}</td><td class="nowrap">${UI.esc(UI.quarter(u.quarter))}</td>
        <td class="r">${inr(u.aov_inr)}</td><td class="r">${inr(u.revenue_per_order_inr, 2)}</td>
        <td class="r">${inr(u.contribution_profit_per_order_inr, 2, true)}</td><td class="r">${inr(u.adj_ebitda_per_order_inr, 2, true)}</td>
        <td class="r">${inr(u.voucher_subsidy_per_order_inr, 2)}</td><td class="r">${UI.isNum(u.dark_stores) ? UI.num(u.dark_stores, 0) : UI.NA}</td>
        <td>${UI.status(u.status)}</td>
      </tr>`).join('');

    const rows = net?.data ? net.data.slice().sort((a, b) => UI.quarterKey(a.quarter) - UI.quarterKey(b.quarter)) : [];
    if (netBody) netBody.innerHTML = !net?.data ? UI.errorRow(5, 'Network data is unavailable.') : rows.slice().reverse().map(n => `
      <tr><td class="nowrap">${UI.esc(UI.quarter(n.quarter))}</td>
        <td class="r">${UI.isNum(n.blinkit_stores) ? UI.num(n.blinkit_stores, 0) : UI.NA}</td><td class="r">${UI.isNum(n.instamart_stores) ? UI.num(n.instamart_stores, 0) : UI.NA}</td>
        <td class="r">${inr(n.blinkit_nov_throughput_store_day_avg)}</td><td class="r">${inr(n.instamart_nov_throughput_store_day_avg)}</td></tr>`).join('');

    const C = UI.colors;
    document.getElementById('store-legend').innerHTML = UI.legend([{ label: 'Blinkit (Eternal)', color: C.eternal }, { label: 'Instamart (Swiggy)', color: C.swiggy }]);
    if (!rows.length) { UI.chartMessage('storeNetworkChart', 'Store counts are unavailable.'); return; }
    UI.chart('storeNetworkChart', {
      type: 'bar',
      data: { labels: rows.map(r => UI.quarter(r.quarter)), datasets: [
        { label: 'Blinkit stores', data: rows.map(r => r.blinkit_stores), backgroundColor: C.eternal, barPercentage: 0.82, categoryPercentage: 0.62 },
        { label: 'Instamart stores', data: rows.map(r => r.instamart_stores), backgroundColor: C.swiggy, barPercentage: 0.82, categoryPercentage: 0.62 },
      ] },
      options: {
        interaction: { mode: 'index', intersect: false },
        plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${UI.isNum(c.raw) ? Number(c.raw).toLocaleString('en-US') : 'not reported'}` } } },
        scales: { x: UI.xAxis(''), y: UI.axis('Stores, period end', { beginAtZero: true, ticks: { padding: 8, color: C.text, callback: v => Number(v).toLocaleString('en-US') } }) },
      },
    });
  }

  // ================================================================ 5. Peer benchmarking
  async renderCompetitive() {
    const tbody = document.getElementById('competitive-gaps-tbody');
    if (tbody && !tbody.innerHTML.trim()) tbody.innerHTML = UI.loadingRow(8, 6);
    const data = await this.cached('gaps', '/competitive/gaps');
    if (!data?.gaps) { tbody.innerHTML = UI.errorRow(8, 'Peer comparison data is unavailable.'); return; }
    const gaps = data.gaps;
    const qSel = document.getElementById('cmp-quarter'), sSel = document.getElementById('cmp-segment');
    if (qSel.options.length <= 1) {
      [...new Set(gaps.map(g => g.quarter))].sort((a, b) => UI.quarterKey(b) - UI.quarterKey(a)).forEach(q => qSel.insertAdjacentHTML('beforeend', `<option value="${UI.esc(q)}">${UI.esc(UI.quarter(q))}</option>`));
      [...new Set(gaps.map(g => g.segment))].sort().forEach(s => sSel.insertAdjacentHTML('beforeend', `<option value="${UI.esc(s)}">${UI.esc(UI.humanize(s).replace('Quickcommerce', 'Quick commerce'))}</option>`));
    }
    const order = ['COMPARABLE', 'COMPARABLE_AFTER_ADJUSTMENT', 'DIRECTIONAL_ONLY', 'BLOCKED'];
    const counts = Object.fromEntries(order.map(v => [v, gaps.filter(g => g.comparability_verdict === v).length]));
    document.getElementById('cmp-summary').innerHTML = `<div class="stat"><div class="stat-label">Metric pairs evaluated</div><div class="stat-value">${UI.num(data.total_gap_records ?? gaps.length, 0)}</div></div>` +
      order.map(v => `<div class="stat"><div class="stat-label">${UI.status(v)}</div><div class="stat-value">${UI.num(counts[v], 0)}</div></div>`).join('');
    this.renderCompetitiveRows();
  }

  metricLabel(code) {
    const map = { gov: 'GOV', nov: 'NOV', cm: 'CM', aov: 'AOV', adj: 'Adj.', ebitda: 'EBITDA', yoy: 'YoY', qoq: 'QoQ', b2c: 'B2C' };
    const unit = /_cr$/.test(code) ? ' (₹ Cr)' : /_pct/.test(code) ? ' (%)' : /_inr$/.test(code) ? ' (₹)' : /_mn$/.test(code) ? ' (mn)' : '';
    const words = String(code || '').replace(/_(cr|pct|inr|mn)$/, '').split('_').map(w => map[w] || w);
    const s = words.join(' ');
    return s.charAt(0).toUpperCase() + s.slice(1) + unit;
  }

  renderCompetitiveRows() {
    Promise.resolve(this.cache.gaps).then(data => {
      if (!data?.gaps) return;
      const q = document.getElementById('cmp-quarter').value, s = document.getElementById('cmp-segment').value, v = document.getElementById('cmp-verdict').value;
      const rows = data.gaps.filter(g => (!q || g.quarter === q) && (!s || g.segment === s) && (!v || g.comparability_verdict === v))
        .sort((a, b) => UI.quarterKey(b.quarter) - UI.quarterKey(a.quarter) || String(a.segment).localeCompare(b.segment));
      document.getElementById('cmp-count').textContent = `${rows.length} of ${data.gaps.length} pairs`;
      const val = x => UI.isNum(x) ? UI.num(x, 2) : UI.NA;
      document.getElementById('competitive-gaps-tbody').innerHTML = rows.length ? rows.map(g => `
        <tr>
          <td class="nowrap">${UI.esc(UI.quarter(g.quarter))}</td>
          <td>${UI.esc(UI.humanize(g.segment).replace('Quickcommerce', 'Quick commerce'))}</td>
          <td>${UI.esc(this.metricLabel(g.metric))}${g.eternal_basis || g.swiggy_basis ? `<span class="cell-sub">E ${this.basisLabel(g.eternal_basis) || '—'} · S ${this.basisLabel(g.swiggy_basis) || '—'}</span>` : ''}</td>
          <td class="r">${val(g.eternal_value)}</td>
          <td class="r">${val(g.swiggy_value)}</td>
          <td class="r">${g.is_comparison_blocked ? '<span class="na" title="The comparability rules block a difference for this pair">not permitted</span>' : `${UI.num(g.gap_absolute, 2, { signed: true })}${UI.isNum(g.gap_percentage) ? `<span class="cell-sub">${UI.pct(g.gap_percentage, 1, true)}</span>` : ''}`}</td>
          <td>${UI.status(g.comparability_verdict || g.comparability_level)}</td>
          <td class="wrap small"><span class="cell-id">${UI.esc(g.comparability_rule_id || '')}</span> <span class="secondary">${UI.esc(g.comparability_note || '')}</span></td>
        </tr>`).join('') : UI.emptyRow(8, 'No pairs match these filters');
    });
  }

  // ================================================================ 6. Relationship studies
  async renderQuantitative() {
    const tbody = document.getElementById('quant-studies-tbody');
    if (tbody && !tbody.innerHTML.trim()) tbody.innerHTML = UI.loadingRow(9);
    const data = await this.cached('quant', '/quantitative/relationships');
    const p = v => UI.isNum(v) ? (v < 0.0001 ? '< 0.0001' : v.toFixed(4)) : UI.NA;
    if (!data?.studies) { tbody.innerHTML = UI.errorRow(9, 'Relationship studies are unavailable.'); return; }
    const sig = data.studies.filter(s => s.is_significant_after_fdr).length;
    document.getElementById('quant-summary').innerHTML = `
      <div class="stat"><div class="stat-label">Studies</div><div class="stat-value">${UI.num(data.total_studies ?? data.studies.length, 0)}</div></div>
      <div class="stat"><div class="stat-label">Significant after FDR correction</div><div class="stat-value">${UI.num(sig, 0)}</div></div>
      <div class="stat"><div class="stat-label">FDR threshold (q)</div><div class="stat-value">${UI.num(data.fdr_q_threshold, 2)}</div></div>`;
    tbody.innerHTML = data.studies.map(s => `
      <tr class="clickable" onclick="app.showStudyModal('${UI.esc(s.study_id)}')">
        <td>${UI.esc(s.title)}<span class="cell-sub mono">${UI.esc(s.study_id)} · ${UI.esc(s.company || '')}</span></td>
        <td class="small"><span class="mono">${UI.esc(s.metric_x)}</span><span class="cell-sub mono">${UI.esc(s.metric_y)}</span></td>
        <td class="r">${UI.num(s.sample_size_n, 0)}</td>
        <td class="r">${UI.num(s.pearson_r_level, 3)}</td>
        <td class="r">${UI.num(s.r_squared, 3)}</td>
        <td class="r">${p(s.p_value_level)}</td>
        <td class="r">${p(s.first_difference_p_value)}</td>
        <td>${s.is_significant_after_fdr ? UI.status('PASS', 'Significant') : UI.status('NOT_EVALUATED', 'Not significant')}</td>
        <td class="small">${UI.esc(UI.humanize(s.statistical_finding || s.status))}</td>
      </tr>`).join('');
  }

  renderCredibility() { /* replaced by research.renderCommitments */ }
  renderSources() { /* replaced by research.renderSources */ }

  // ---------------------------------------------------------------- Global search
  async loadSearchIndex() {
    if (this.searchIndex) return this.searchIndex;
    const items = Object.entries(PANES).filter(([id]) => !['tab-library', 'tab-governance'].includes(id))
      .map(([id, [section, page]]) => ({ kind: 'Workspace', title: page, subtitle: section, run: () => this.switchTab(id) }));
    items.push({ kind: 'Company', title: 'Eternal Limited', subtitle: 'Zomato, Blinkit, District, Hyperpure', run: () => this.selectCompany('Eternal') });
    items.push({ kind: 'Company', title: 'Swiggy Limited', subtitle: 'Food delivery, Instamart, out-of-home', run: () => this.selectCompany('Swiggy') });
    this.searchIndex = items;
    const reg = await this.cached('registry', '/registry/metrics');
    if (reg && Array.isArray(reg.data)) {
      reg.data.forEach(c => items.push({ kind: 'Metric', title: c.metric_name, subtitle: c.contract_id, extra: `${c.definition || ''} ${c.unit || ''}`,
        run: () => { this.switchTab('tab-registry'); research.showContract(c.contract_id); } }));
    }
    return items;
  }

  async handleGlobalSearch(query) {
    const dd = document.getElementById('global-search-dropdown');
    if (!dd) return;
    if (!query || query.length < 2) { dd.classList.remove('active'); return; }
    const items = await this.loadSearchIndex();
    const q = query.toLowerCase();
    const hits = items.filter(r => `${r.title} ${r.subtitle} ${r.extra || ''}`.toLowerCase().includes(q))
      .sort((a, b) => (b.title.toLowerCase().startsWith(q) - a.title.toLowerCase().startsWith(q))).slice(0, 12);
    this.searchHits = hits;
    this.searchActive = 0;
    if (!hits.length) { dd.innerHTML = `<div class="search-empty">No workspace, company or metric matches “${UI.esc(query)}”.</div>`; dd.classList.add('active'); return; }
    let lastKind = '';
    dd.innerHTML = hits.map((r, i) => {
      const head = r.kind !== lastKind ? `<div class="search-group-label">${UI.esc(r.kind === 'Company' ? 'Companies' : r.kind + 's')}</div>` : '';
      lastKind = r.kind;
      return `${head}<div class="search-item ${i === 0 ? 'is-active' : ''}" role="option" data-i="${i}" onmousedown="event.preventDefault(); app.executeSearchItem(${i})">
        <div><div class="search-item-title">${UI.esc(r.title)}</div><div class="search-item-subtitle">${UI.esc(r.subtitle)}</div></div></div>`;
    }).join('');
    dd.classList.add('active');
  }

  searchKeys(e) {
    const dd = document.getElementById('global-search-dropdown');
    if (!dd || !dd.classList.contains('active') || !this.searchHits?.length) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      this.searchActive = (this.searchActive + (e.key === 'ArrowDown' ? 1 : -1) + this.searchHits.length) % this.searchHits.length;
      dd.querySelectorAll('.search-item').forEach(el => el.classList.toggle('is-active', el.dataset.i === String(this.searchActive)));
      dd.querySelector('.search-item.is-active')?.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
      e.preventDefault();
      this.executeSearchItem(this.searchActive);
    }
  }

  executeSearchItem(i) {
    const item = (this.searchHits || [])[i];
    const dd = document.getElementById('global-search-dropdown');
    if (dd) dd.classList.remove('active');
    const input = document.getElementById('global-search-input');
    if (input) { input.value = ''; input.blur(); }
    if (item) item.run();
  }

  // ---------------------------------------------------------------- Modals and utilities
  openModal(id) {
    const m = document.getElementById(id);
    if (!m) return;
    m.classList.remove('hidden');
    m.querySelector('.close-btn')?.focus();
  }
  closeModal(id) { document.getElementById(id)?.classList.add('hidden'); }
  closeAllModals() { document.querySelectorAll('.modal-overlay').forEach(m => m.classList.add('hidden')); }

  exportTableCSV(tableId, filename) {
    const table = document.getElementById(tableId);
    if (!table) return;
    const csv = [...table.querySelectorAll('tr')].map(r => [...r.querySelectorAll('th, td')].map(c => `"${c.innerText.replace(/\s+/g, ' ').trim().replace(/"/g, '""')}"`).join(','));
    const url = URL.createObjectURL(new Blob(['﻿' + csv.join('\n')], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url; a.download = filename; a.click();
    URL.revokeObjectURL(url);
  }
}

const app = new FoodIQApp();
document.addEventListener('DOMContentLoaded', () => {
  if (window.FOODIQ_SIGNED_IN === false) return;  // auth.js shows the sign-in form instead
  app.init();
});
