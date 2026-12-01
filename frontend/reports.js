/*
 * FoodIQ Research & Decision Reports (Phase 19). The browser only chooses a report type and parameters, then shows
 * the stored, validated report rendered by the backend. No figure is computed here.
 */
Object.assign(research, {
  reportParamFields: {
    company: () => `<select id="rp-company" class="form-input"><option>ETERNAL</option><option>SWIGGY</option></select>`,
    period: () => `<select id="rp-period" class="form-input">${(research.cache.quarters || []).slice().reverse().map(q => `<option>${q}</option>`).join('')}</select>`,
    from_q: () => `<select id="rp-from_q" class="form-input">${(research.cache.quarters || []).map(q => `<option>${q}</option>`).join('')}</select>`,
    to_q: () => `<select id="rp-to_q" class="form-input">${(research.cache.quarters || []).slice().reverse().map(q => `<option>${q}</option>`).join('')}</select>`,
    segment_type: () => `<select id="rp-segment_type" class="form-input">${['FOOD', 'QUICK_COMMERCE', 'OUT_OF_HOME', 'B2B_SUPPLY', 'B2C', 'CONSOLIDATED'].map(s => `<option>${s}</option>`).join('')}</select>`,
    segment: (t) => {
      const opts = { UNIT_ECONOMICS: ['SWIGGY_QUICK_COMMERCE', 'ETERNAL_QUICK_COMMERCE', 'SWIGGY_FOOD', 'ETERNAL_FOOD'],
                     PROFITABILITY_VARIANCE: ['SWIGGY_FOOD', 'SWIGGY_QUICK_COMMERCE', 'SWIGGY_OUT_OF_HOME', 'ETERNAL_FOOD', 'ETERNAL_QUICK_COMMERCE', 'ETERNAL_GOING_OUT'],
                     COMPANY_PERFORMANCE: ['', 'ETERNAL_FOOD', 'ETERNAL_QUICK_COMMERCE', 'ETERNAL_GOING_OUT', 'ETERNAL_HYPERPURE', 'SWIGGY_FOOD', 'SWIGGY_QUICK_COMMERCE', 'SWIGGY_OUT_OF_HOME', 'SWIGGY_SUPPLY_CHAIN'] }[t] || [];
      return `<select id="rp-segment" class="form-input">${opts.map(s => `<option value="${s}">${s || 'All segments'}</option>`).join('')}</select>`;
    },
    claim_ids: () => `<select id="rp-claim_ids" class="form-input" multiple size="6">${(research.cache.claimList || []).map(c => `<option value="${c.claim_id}">${c.claim_id} · ${research.esc(c.claim_text.slice(0, 60))}</option>`).join('')}</select>`,
  },

  async renderReportStudio() {
    if (!this.cache.reportTypes) {
      this.cache.reportTypes = await this.get('/research-reports/types');
      const q = await this.get('/historical/quarters');
      this.cache.quarters = q.__error ? [] : (q.quarters || q);
      const cl = await this.get('/claims');
      this.cache.claimList = cl.__error ? [] : cl;
      const sel = document.getElementById('rr-type');
      if (!this.cache.reportTypes.__error) sel.innerHTML = this.cache.reportTypes.map(t => `<option value="${t.report_type}">${this.esc(t.name)}</option>`).join('');
      this.renderReportParams();
    }
    this.renderReportList();
  },

  renderReportParams() {
    const t = (this.cache.reportTypes || []).find(x => x.report_type === document.getElementById('rr-type').value);
    if (!t) return;
    document.getElementById('rr-params').innerHTML = t.required.concat(t.optional).map(p =>
      `<label style="display:block;margin-top:0.3rem;">${this.esc(p.replace(/_/g, ' '))}${t.optional.includes(p) ? ' (optional)' : ''}<br>${this.reportParamFields[p] ? this.reportParamFields[p](t.report_type) : ''}</label>`).join('')
      || '<div style="color:var(--text-secondary);margin-top:0.3rem;">No parameters: covers the whole database.</div>';
  },

  async renderReportList() {
    const rows = await this.get('/research-reports');
    const el = document.getElementById('rr-list');
    if (!el) return;
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    el.innerHTML = rows.length ? `<table class="data-table" style="width:100%;"><thead><tr><th>Report</th><th>Version</th><th>Generated (UTC)</th><th>Validation</th></tr></thead><tbody>` +
      rows.map(r => `<tr style="cursor:pointer" onclick="research.openReport('${this.esc(r.report_id)}')"><td>${this.esc(r.title)}<br><span style="font-size:0.7rem;color:var(--text-muted)">${this.esc(r.report_id)} · by ${this.esc(r.actor)}</span></td>
        <td>v${r.version}</td><td>${this.esc(r.generated_at)}</td><td>${this.statusBadge(r.validation_status === 'VERIFIED' ? 'SOURCE_VERIFIED' : 'BLOCKED').replace(/SOURCE_VERIFIED|BLOCKED/, this.esc(r.validation_status))}</td></tr>`).join('') + '</tbody></table>'
      : 'No reports yet.';
  },

  async generateResearchReport() {
    if (!this.canRole('analyst')) { document.getElementById('rr-msg').textContent = 'Generating reports needs the analyst role; your account can open stored reports.'; return; }
    const type = document.getElementById('rr-type').value;
    const t = this.cache.reportTypes.find(x => x.report_type === type);
    const params = {};
    for (const p of t.required.concat(t.optional)) {
      const el = document.getElementById('rp-' + p);
      if (!el) continue;
      params[p] = el.multiple ? [...el.selectedOptions].map(o => o.value) : el.value;
    }
    const msg = document.getElementById('rr-msg');
    msg.textContent = 'Generating and validating…';
    const r = await this.post('/research-reports', { report_type: type, params });
    if (r.__error) { msg.innerHTML = `<span style="color:var(--color-negative)">${this.esc(r.__error.replace(/^Error: /, ''))}</span>`; return; }
    msg.textContent = '';
    await this.renderReportList();
    this.openReport(r.report_id);
  },

  async openReport(id) {
    const r = await this.get('/research-reports/' + encodeURIComponent(id));
    const el = document.getElementById('rr-view');
    if (r.__error) { el.innerHTML = this.errorBox(r); return; }
    const failed = r.validation.checks.filter(c => !c.passed);
    el.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; gap:0.8rem; align-items:center;">
        <strong>${this.esc(r.title)}</strong>
        <span>v${r.version}${r.supersedes ? ' (supersedes ' + this.esc(r.supersedes) + ')' : ''}</span>
        <span class="badge ${r.validation_status === 'VERIFIED' ? 'badge-level-1' : 'badge-level-4'}">${this.esc(r.validation_status.replace(/_/g, ' '))}</span>
        <span class="badge ${r.data_status === 'CURRENT' ? 'badge-level-1' : 'badge-level-3'}">${r.data_status === 'CURRENT' ? 'data current' : 'source data changed since generation'}</span>
        <a href="/api/v1/research-reports/${encodeURIComponent(id)}/export/pdf" target="_blank" rel="noopener">PDF</a>
        <a href="/api/v1/research-reports/${encodeURIComponent(id)}/export/html" target="_blank" rel="noopener">HTML</a>
        <a href="/api/v1/research-reports/${encodeURIComponent(id)}/export/csv">CSV</a>
      </div>
      ${failed.length ? `<div style="color:var(--color-negative); margin-top:0.4rem;">Validation failures: ${failed.map(f => this.esc(f.rule) + ' (' + this.esc((f.items || []).slice(0, 3).join('; ')) + ')').join(' · ')}</div>` : ''}
      <div style="margin-top:0.4rem; color:var(--text-secondary)">Versions: ${r.history.map(h => `<a style="cursor:pointer;color:var(--color-primary)" onclick="research.openReport('${this.esc(h.report_id)}')">v${h.version}</a> (${this.esc(h.generated_at)}, ${this.esc(h.validation_status)})`).join(' · ')}</div>
      <iframe title="Report preview" src="/api/v1/research-reports/${encodeURIComponent(id)}/export/html" style="width:100%; height:75vh; border:1px solid var(--border-color); margin-top:0.6rem; background:#fff;"></iframe>`;
  },
});

(function () {
  const prev = FoodIQApp.prototype.renderCurrentWorkspace;
  FoodIQApp.prototype.renderCurrentWorkspace = function (paneId) {
    if (paneId === 'tab-reports') return research.renderReportStudio();
    return prev.call(this, paneId);
  };
})();
