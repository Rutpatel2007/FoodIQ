/*
 * FoodIQ Research & Decision Reports (Phase 19). The browser only chooses a report type and parameters, then shows
 * the stored, validated report rendered by the backend. No figure is computed here.
 */
Object.assign(research, {
  reportParamFields: {
    company: () => `<select id="rp-company" class="form-input"><option value="ETERNAL">Eternal</option><option value="SWIGGY">Swiggy</option></select>`,
    period: () => `<select id="rp-period" class="form-input">${(research.cache.quarters || []).slice().reverse().map(q => `<option value="${q}">${UI.quarter(q)}</option>`).join('')}</select>`,
    from_q: () => `<select id="rp-from_q" class="form-input">${(research.cache.quarters || []).map(q => `<option value="${q}">${UI.quarter(q)}</option>`).join('')}</select>`,
    to_q: () => `<select id="rp-to_q" class="form-input">${(research.cache.quarters || []).slice().reverse().map(q => `<option value="${q}">${UI.quarter(q)}</option>`).join('')}</select>`,
    segment_type: () => `<select id="rp-segment_type" class="form-input">${['FOOD', 'QUICK_COMMERCE', 'OUT_OF_HOME', 'B2B_SUPPLY', 'B2C', 'CONSOLIDATED'].map(s => `<option value="${s}">${UI.humanize(s)}</option>`).join('')}</select>`,
    segment: (t) => {
      const opts = { UNIT_ECONOMICS: ['SWIGGY_QUICK_COMMERCE', 'ETERNAL_QUICK_COMMERCE', 'SWIGGY_FOOD', 'ETERNAL_FOOD'],
                     PROFITABILITY_VARIANCE: ['SWIGGY_FOOD', 'SWIGGY_QUICK_COMMERCE', 'SWIGGY_OUT_OF_HOME', 'ETERNAL_FOOD', 'ETERNAL_QUICK_COMMERCE', 'ETERNAL_GOING_OUT'],
                     COMPANY_PERFORMANCE: ['', 'ETERNAL_FOOD', 'ETERNAL_QUICK_COMMERCE', 'ETERNAL_GOING_OUT', 'ETERNAL_HYPERPURE', 'SWIGGY_FOOD', 'SWIGGY_QUICK_COMMERCE', 'SWIGGY_OUT_OF_HOME', 'SWIGGY_SUPPLY_CHAIN'] }[t] || [];
      return `<select id="rp-segment" class="form-input">${opts.map(s => `<option value="${s}">${s ? UI.humanize(s) : 'All segments'}</option>`).join('')}</select>`;
    },
    claim_ids: () => `<select id="rp-claim_ids" class="form-input" multiple size="7">${(research.cache.claimList || []).map(c => `<option value="${c.claim_id}">${c.claim_id} · ${research.esc(c.claim_text.slice(0, 60))}</option>`).join('')}</select>`,
  },

  async renderReportStudio() {
    if (!this.cache.reportTypes || this.cache.reportTypes.__error) {
      const [types, q, cl] = await Promise.all([this.get('/research-reports/types'), this.quarters(), this.get('/claims')]);
      this.cache.reportTypes = types;
      this.cache.claimList = cl.__error ? [] : cl;
      const sel = document.getElementById('rr-type');
      if (!types.__error) sel.innerHTML = types.map(t => `<option value="${this.esc(t.report_type)}">${this.esc(t.name)}</option>`).join('');
      else document.getElementById('rr-params').innerHTML = this.errorBox(types);
      this.renderReportParams();
    }
    this.renderReportList();
  },

  renderReportParams() {
    const t = (this.cache.reportTypes || []).find && this.cache.reportTypes.find(x => x.report_type === document.getElementById('rr-type').value);
    if (!t) return;
    const params = t.required.concat(t.optional);
    document.getElementById('rr-params').innerHTML = params.length ? params.map(p =>
      `<label class="field" style="margin-top:var(--s3)"><span>${this.esc(UI.humanize(p.replace(/_q$/, '').replace(/_ids$/, 's')))}${t.optional.includes(p) ? ' (optional)' : ''}</span>${this.reportParamFields[p] ? this.reportParamFields[p](t.report_type) : ''}</label>`).join('')
      : '<p class="small secondary" style="margin-top:var(--s3)">No parameters: the report covers the whole database.</p>';
  },

  async renderReportList() {
    const el = document.getElementById('rr-list');
    if (!el) return;
    if (!el.innerHTML.trim()) el.innerHTML = UI.loading(3);
    const rows = await this.get('/research-reports');
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    el.innerHTML = rows.length ? `<table class="tbl"><thead><tr><th>Report</th><th>Type</th><th class="r">Version</th><th>Generated (UTC)</th><th>Validation</th></tr></thead><tbody>` +
      rows.map(r => `<tr class="clickable ${r.report_id === this.cache.openReport ? 'selected' : ''}" data-id="${this.esc(r.report_id)}" onclick="research.openReport('${this.esc(r.report_id)}')">
        <td class="wrap">${this.esc(r.title)}<span class="cell-sub mono">${this.esc(r.report_id)} · ${this.esc(r.actor)}</span></td>
        <td class="small">${this.esc(UI.humanize(r.report_type))}</td>
        <td class="r">v${r.version}</td><td class="small nowrap">${this.esc(String(r.generated_at || '').replace('T', ' ').replace(/\+00:00$/, ''))}</td>
        <td>${UI.status(r.validation_status)}</td></tr>`).join('') + '</tbody></table>'
      : UI.empty('No reports yet', 'Generate one with the form on the left.');
  },

  async generateResearchReport() {
    const msg = document.getElementById('rr-msg');
    if (!this.canRole('analyst')) { msg.className = 'inline-msg'; msg.textContent = 'Generating reports needs the analyst role; your account can open stored reports.'; return; }
    const type = document.getElementById('rr-type').value;
    const t = this.cache.reportTypes.find(x => x.report_type === type);
    const params = {};
    for (const p of t.required.concat(t.optional)) {
      const el = document.getElementById('rp-' + p);
      if (!el) continue;
      params[p] = el.multiple ? [...el.selectedOptions].map(o => o.value) : el.value;
    }
    const btn = document.getElementById('rr-generate');
    btn.setAttribute('aria-busy', 'true'); btn.disabled = true;
    msg.className = 'inline-msg'; msg.textContent = 'Generating and validating…';
    const r = await this.post('/research-reports', { report_type: type, params });
    btn.removeAttribute('aria-busy'); btn.disabled = false;
    if (r.__error) { msg.className = 'inline-msg err'; msg.textContent = r.__error.replace(/^Error: /, ''); return; }
    msg.className = 'inline-msg ok'; msg.textContent = 'Report stored.';
    await this.renderReportList();
    this.openReport(r.report_id);
  },

  async openReport(id) {
    this.cache.openReport = id;
    document.querySelectorAll('#rr-list tbody tr').forEach(tr => tr.classList.toggle('selected', tr.dataset.id === id));
    const el = document.getElementById('rr-view');
    el.innerHTML = UI.loading(4);
    const r = await this.get('/research-reports/' + encodeURIComponent(id));
    if (r.__error) { el.innerHTML = this.errorBox(r); return; }
    const failed = r.validation.checks.filter(c => !c.passed);
    const enc = encodeURIComponent(id);
    el.innerHTML = `
      <div class="report-doc-head">
        <div>
          <div class="page-eyebrow">${this.esc(UI.humanize(r.report_type || ''))}</div>
          <div class="detail-title">${this.esc(r.title)}</div>
          <div class="detail-meta"><span class="mono">${this.esc(r.report_id)}</span><span>Version ${r.version}${r.supersedes ? ' · supersedes ' + this.esc(r.supersedes) : ''}</span>
            ${UI.status(r.validation_status)}${UI.status(r.data_status === 'CURRENT' ? 'CURRENT' : 'STALE', r.data_status === 'CURRENT' ? 'Data current' : 'Source data changed since generation')}</div>
        </div>
        <div style="display:flex; gap:var(--s2)">
          <a class="btn btn-sm" href="/api/v1/research-reports/${enc}/export/pdf" target="_blank" rel="noopener">${UI.icon('download', 'icon-xs')}PDF</a>
          <a class="btn btn-sm" href="/api/v1/research-reports/${enc}/export/html" target="_blank" rel="noopener">${UI.icon('external', 'icon-xs')}HTML</a>
          <a class="btn btn-sm" href="/api/v1/research-reports/${enc}/export/csv">${UI.icon('download', 'icon-xs')}CSV</a>
        </div>
      </div>
      ${failed.length ? `<div class="note neg" style="margin-top:var(--s3)">${UI.icon('alert')}<span><strong>Validation failures.</strong> ${failed.map(f => this.esc(f.rule) + ' (' + this.esc((f.items || []).slice(0, 3).join('; ')) + ')').join(' · ')}</span></div>` : ''}
      <div class="version-list"><span>Versions:</span>${r.history.map(h => `<a onclick="research.openReport('${this.esc(h.report_id)}')">v${h.version}</a><span>${this.esc(String(h.generated_at || '').slice(0, 10))} · ${this.esc(UI.humanize(h.validation_status))}</span>`).join('')}</div>
      <iframe class="report-frame" title="Report preview" src="/api/v1/research-reports/${enc}/export/html"></iframe>`;
  },
});

(function () {
  const prev = FoodIQApp.prototype.renderCurrentWorkspace;
  FoodIQApp.prototype.renderCurrentWorkspace = function (paneId) {
    if (paneId === 'tab-reports') return research.renderReportStudio();
    return prev.call(this, paneId);
  };
})();
