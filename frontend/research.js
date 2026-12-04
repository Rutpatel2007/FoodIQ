/*
 * FoodIQ research workspaces (Phases 12-17): Metric registry, Comparability workbench, Definition drift,
 * Evidence explorer, Historical analysis and Management commitments.
 * Every value shown comes from /api/v1 responses; missing values are shown as such, never filled in.
 */
const research = {
  cache: {},
  esc: UI.esc,
  fmt(v, d = 2) { return UI.isNum(Number(v)) && v !== null && v !== '' ? UI.num(Number(v), d) : '<span class="na">not available</span>'; },
  async get(url) {
    try { const r = await fetch('/api/v1' + url); if (!r.ok) throw new Error(r.status + ' ' + (await r.text())); return (await r.json()).data; }
    catch (e) { console.warn('API error', url, e); return { __error: String(e) }; }
  },
  async post(url, body) {
    try {
      const r = await fetch('/api/v1' + url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!r.ok) throw new Error(Array.isArray(j.detail) ? j.detail.map(d => (d.loc || []).slice(-1)[0] + ': ' + d.msg).join('; ') : (j.detail || r.status));
      return j.data;
    } catch (e) { return { __error: String(e) }; }
  },
  errorBox(e) { return UI.error(e); },
  verdictBadge(v) { return UI.status(v, null, 'strong'); },
  statusBadge(s) { return UI.status(s); },
  pageLink(pageId) { return UI.page(pageId); },
  segLabel(s) { return s ? UI.humanize(String(s).replace(/^(ETERNAL|SWIGGY)_/, '')) : ''; },

  async contracts() {
    if (!this.cache.contracts || this.cache.contracts.__error) {
      const r = await app.cached('registry', '/registry/metrics');
      this.cache.contracts = r && Array.isArray(r.data) ? r.data : { __error: 'registry unavailable' };
    }
    return this.cache.contracts;
  },
  async quarters() {
    if (!this.cache.quarters || this.cache.quarters.__error) {
      const q = await this.get('/historical/quarters');
      this.cache.quarters = q.__error ? [] : (q.quarters || q);
    }
    return this.cache.quarters;
  },

  // ---------------------------------------------------------------- Phase 12: Metric registry
  async renderRegistry() {
    const tbody = document.getElementById('reg-tbody');
    if (!this.cache.contracts) tbody.innerHTML = UI.loadingRow(6, 8);
    const contracts = await this.contracts();
    if (contracts.__error) { tbody.innerHTML = UI.errorRow(6, contracts); return; }
    const catSel = document.getElementById('reg-category'), stSel = document.getElementById('reg-status');
    if (catSel.options.length <= 1) {
      [...new Set(contracts.map(c => c.metric_category))].sort().forEach(c => catSel.insertAdjacentHTML('beforeend', `<option value="${this.esc(c)}">${this.esc(UI.humanize(c))}</option>`));
      [...new Set(contracts.map(c => c.status))].sort().forEach(s => stSel.insertAdjacentHTML('beforeend', `<option value="${this.esc(s)}">${this.esc(UI.humanize(s))}</option>`));
      this.get('/registry/validation').then(v => {
        const el = document.getElementById('reg-validation');
        if (el && !v.__error) el.textContent = `${v.contracts} contracts · ${v.versions} versions · validation: ${v.errors} errors, ${v.issue_counts.WARNING || 0} warnings, ${v.issue_counts.REVIEW || 0} for review`;
      });
    }
    const q = (document.getElementById('reg-search').value || '').toLowerCase();
    const comp = document.getElementById('reg-company').value, cat = catSel.value, st = stSel.value;
    const rows = contracts.filter(c => (!comp || c.company_id === comp) && (!cat || c.metric_category === cat) && (!st || c.status === st)
      && (!q || (c.metric_name + c.contract_id + (c.definition || '')).toLowerCase().includes(q)));
    tbody.innerHTML = rows.length ? rows.map(c => `
      <tr class="clickable ${c.contract_id === this.cache.selectedContract ? 'selected' : ''}" data-id="${this.esc(c.contract_id)}" onclick="research.showContract('${this.esc(c.contract_id)}')">
        <td>${this.esc(c.metric_name)}<span class="cell-id" style="display:block">${this.esc(c.contract_id)}</span></td>
        <td>${UI.company(c.company_id)}</td>
        <td class="small">${this.esc(c.unit)}</td>
        <td class="small">${this.esc(UI.humanize(c.reporting_basis))}</td>
        <td>${UI.status(c.status)}</td>
        <td class="r">${UI.isNum(c.observation_count) ? c.observation_count : UI.NA}</td>
      </tr>`).join('') : UI.emptyRow(6, 'No metrics match these filters', 'Clear a filter or change the search.');
  },

  async showContract(id) {
    this.cache.selectedContract = id;
    document.querySelectorAll('#reg-tbody tr').forEach(tr => tr.classList.toggle('selected', tr.dataset.id === id));
    const el = document.getElementById('reg-detail');
    el.innerHTML = UI.loading(6);
    const d = await this.get('/registry/metrics/' + encodeURIComponent(id));
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    const kv = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
    el.innerHTML = `
      <div class="detail-title">${this.esc(d.metric_name)}</div>
      <div class="detail-meta"><span class="mono">${this.esc(d.contract_id)}</span>${UI.status(d.status)}<span>version ${this.esc(d.definition_version)}</span></div>

      <div class="section-title" style="margin-top:var(--s5)">Definition</div>
      <div class="definition">${this.esc(d.definition || 'Not defined in the source corpus.')}</div>
      <div class="detail-meta" style="margin-top:var(--s2)">Defined at ${this.pageLink(d.source_page_id)}${d.source_note ? ` <span>${this.esc(d.source_note)}</span>` : ''}</div>

      <div class="section-title">Measurement</div>
      <dl class="kv-grid">
        ${kv('Company / segment', `${this.esc(d.company_id)} · ${this.esc(d.segment_id ? this.segLabel(d.segment_id) : 'all segments (derived)')}`)}
        ${kv('Category', this.esc(UI.humanize(d.metric_category)))}
        ${kv('Unit · currency', `${this.esc(d.unit)} · ${this.esc(d.currency || 'n/a')}`)}
        ${kv('Numerator', this.esc(d.numerator || 'not stated separately'))}
        ${kv('Denominator', this.esc(d.denominator || 'not a ratio'))}
        ${kv('Formula', d.formula ? `<code>${this.esc(d.formula)}</code>` : 'reported by the company')}
        ${kv('Basis · frequency', `${this.esc(UI.humanize(d.reporting_basis))} · ${this.esc(UI.humanize(d.reporting_frequency))}`)}
        ${kv('Valid', `${this.esc(UI.quarter(d.valid_from) || '?')} → ${this.esc(UI.quarter(d.valid_to) || 'current')}`)}
        ${d.input_contracts ? kv('Formula inputs', d.input_contracts.map(i => `<a onclick="research.showContract('${this.esc(i)}')" class="mono small">${this.esc(i)}</a>`).join(', ')) : ''}
        ${d.missing_input_behaviour ? kv('Missing inputs', this.esc(d.missing_input_behaviour)) : ''}
        ${kv('Comparability notes', this.esc(d.comparability_notes || '—'))}
      </dl>

      <div class="section-title">Definition versions</div>
      <div class="timeline">${d.versions.map(v => `
        <div class="tl-item"><div class="tl-when">v${v.version}<span>${this.esc(UI.quarter(v.valid_from) || '?')} → ${this.esc(UI.quarter(v.valid_to) || 'current')}</span></div><div class="tl-rail"><span class="tl-dot ${UI.toneOf(v.status) === 'pos' ? 'd-pos' : ''}"></span></div>
          <div class="tl-body"><div class="tl-head">${UI.status(v.status)}${v.break_id ? UI.tag(v.break_id, 'warn') : ''}</div>
            <div class="small">${this.esc(v.definition || '')}</div>
            <div class="item-foot">${v.change_reason ? `<span>${this.esc(v.change_reason)}</span>` : ''}${this.pageLink(v.source_page_id)}</div></div></div>`).join('')}</div>

      ${d.structural_break_records.length ? `<div class="section-title">Structural breaks</div>${d.structural_break_records.map(b => `<div class="note warn">${UI.icon('alert')}<span><strong>${this.esc(b.break_id)}</strong> · effective ${this.esc(UI.quarter(b.effective_period))}. ${this.esc(b.comparison_restrictions)}</span></div>`).join('')}` : ''}
      ${d.comparability_rules.length ? `<div class="section-title">Reviewed comparability rules</div><table class="tbl compact"><tbody>${d.comparability_rules.map(r => `<tr><td class="cell-id nowrap">${this.esc(r.rule_id)}</td><td>${this.esc(UI.humanize(r.comparability_tier))}</td><td class="small secondary">${this.esc(r.methodology_caveats)}</td></tr>`).join('')}</tbody></table>` : ''}
      ${d.validation_issues.length ? `<div class="section-title">Validation</div>${d.validation_issues.map(i => `<div class="note ${i.severity === 'ERROR' ? 'neg' : 'warn'}">${UI.icon('alert')}<span><strong>${this.esc(UI.humanize(i.severity))}</strong> · <span class="mono">${this.esc(i.code)}</span>: ${this.esc(i.message)}</span></div>`).join('')}` : ''}
      ${d.observations.length ? `<div class="section-title">Observations</div>
        <table class="tbl compact"><thead><tr><th>Quarter</th><th class="r">Value</th><th>Type</th><th>Source</th></tr></thead><tbody>
        ${d.observations.map(o => `<tr class="clickable" onclick="research.openEvidence('${this.esc(d.contract_id)}','${this.esc(o.observation_id)}')" title="Open the evidence trail"><td>${this.esc(UI.quarter(o.quarter))}</td><td class="r">${this.fmt(o.value)}</td><td>${UI.status(o.observation_type)}</td><td>${this.pageLink(o.source_page_id)}</td></tr>`).join('')}
        </tbody></table><div class="detail-meta" style="margin-top:var(--s2)">Select a quarter to open its full evidence trail.</div>` : '<div class="section-title">Observations</div><div class="small muted">No observations recorded for this metric.</div>'}`;
    el.closest('.detail-sticky')?.scrollTo({ top: 0 });
  },

  // ---------------------------------------------------------------- Phase 13: Comparability workbench
  async initWorkbench() {
    const contracts = await this.contracts();
    const qs = await this.quarters();
    const opts = contracts.__error ? '' : contracts.map(c => `<option value="${this.esc(c.contract_id)}">${this.esc(c.metric_name)} · ${this.esc(c.contract_id)}</option>`).join('');
    const qopts = qs.slice().reverse().map(q => `<option value="${this.esc(q)}">${this.esc(UI.quarter(q))}</option>`).join('');
    for (const id of ['wb-a', 'wb-b']) { const s = document.getElementById(id); if (s && !s.options.length) s.innerHTML = opts; }
    for (const id of ['wb-pa', 'wb-pb']) { const s = document.getElementById(id); if (s && !s.options.length) { s.innerHTML = qopts; s.value = qs[qs.length - 1]; } }
    this.renderHistory();
  },
  example(n) {
    const set = (a, b, pa, pb, sa = '', sb = '') => {
      document.getElementById('wb-a').value = a; document.getElementById('wb-b').value = b;
      document.getElementById('wb-pa').value = pa; document.getElementById('wb-pb').value = pb;
      document.getElementById('wb-sa').value = sa; document.getElementById('wb-sb').value = sb;
    };
    if (n === 1) set('ETERNAL.QC.DARK_STORES', 'SWIGGY.QC.DARK_STORES', 'Q2FY27', 'Q2FY27');
    if (n === 2) set('DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV', 'SWIGGY.FOOD.ADJ_EBITDA_MARGIN', 'Q1FY26', 'Q1FY26', 'ETERNAL_FOOD');
    if (n === 3) set('ETERNAL.FOOD.ADJ_REVENUE', 'SWIGGY.FOOD.ADJ_REVENUE', 'Q2FY27', 'Q2FY27');
    if (n === 4) set('SWIGGY.FOOD.CM_PCT', 'ETERNAL.FOOD.ADJ_EBITDA', 'Q2FY27', 'Q2FY27');
    this.runComparison();
  },
  async runComparison() {
    const el = document.getElementById('wb-result');
    const btn = document.getElementById('wb-run');
    if (btn) btn.setAttribute('aria-busy', 'true');
    el.innerHTML = `<div class="panel">${UI.loading(4)}</div>`;
    const body = { contract_a: document.getElementById('wb-a').value, contract_b: document.getElementById('wb-b').value,
      period_a: document.getElementById('wb-pa').value, period_b: document.getElementById('wb-pb').value,
      segment_a: document.getElementById('wb-sa').value || null, segment_b: document.getElementById('wb-sb').value || null };
    const r = await this.post('/workbench/evaluate', body);
    if (btn) btn.removeAttribute('aria-busy');
    if (r.__error) { el.innerHTML = this.errorBox(r); return; }
    const side = (tag, m) => `<div class="panel span-6">
      <div class="panel-header"><div><div class="panel-title">${tag} · ${this.esc(m.name)}</div><div class="panel-sub">${this.esc(m.company)}${m.segment ? ' · ' + this.esc(this.segLabel(m.segment)) : ''} · ${this.esc(UI.quarter(m.period))}</div></div></div>
      <div class="panel-body"><dl class="kv-grid">
        <dt>Value</dt><dd><span class="strong num">${this.fmt(m.value)}</span> ${this.esc(m.unit)}</dd>
        <dt>Value status</dt><dd>${UI.status(m.value_status)}</dd>
        <dt>Denominator</dt><dd>${this.esc(m.denominator || 'not a ratio')}</dd>
        <dt>Value source</dt><dd>${this.pageLink(m.source_page_id)}</dd>
        <dt>Definition</dt><dd>${this.pageLink(m.definition_page)}</dd>
      </dl></div></div>`;
    const gap = r.gap !== null && r.gap !== undefined;
    el.innerHTML = `
      <div class="verdict-banner v-${this.esc(r.verdict)}">
        <div>${UI.status(r.verdict, null, 'strong')}</div>
        <div class="verdict-meta" style="text-align:right">${this.esc(r.evaluation_id)} · rule set ${this.esc(r.rule_set_version)}</div>
        <div style="grid-column:span 2; margin-top:var(--s2); display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:var(--s4);" class="small">
          <div><div class="field-label">Permitted interpretation</div><div>${this.esc(r.allowed_interpretation)}</div></div>
          <div><div class="field-label">Not permitted</div><div>${this.esc(r.prohibited_interpretation)}</div></div>
        </div>
      </div>
      <div class="grid" style="margin-top:var(--s4)">${side('A', r.metric_a)}${side('B', r.metric_b)}</div>
      <div class="grid">
        <div class="panel span-${r.adjustment ? 6 : 12}">
          <div class="panel-header"><div class="panel-title">Difference (A − B)</div></div>
          <div class="panel-body">${gap ? `<div class="stat-value">${UI.num(r.gap, 2, { signed: true })}</div><div class="small muted">Permitted by the verdict above.</div>` : '<div class="small secondary">No difference is calculated for this verdict.</div>'}</div>
        </div>
        ${r.adjustment ? `<div class="panel span-6">
          <div class="panel-header"><div><div class="panel-title">Adjustment applied</div><div class="panel-sub">${this.esc(r.adjustment.name)}</div></div>${UI.status(r.adjustment.applies ? 'COMPUTED' : 'NOT_EVALUATED', r.adjustment.applies ? 'Applies' : 'Does not apply')}</div>
          <div class="panel-body"><dl class="kv-grid">
            <dt>Formula</dt><dd><code>${this.esc(r.adjustment.formula)}</code></dd>
            <dt>Inputs</dt><dd>${r.adjustment.inputs.map(i => `<div><span class="mono small">${this.esc(i.contract_id)}</span> = ${this.fmt(i.value)} ${this.pageLink(i.source_page_id)}</div>`).join('')}</dd>
            <dt>Adjusted value</dt><dd class="strong num">${this.fmt(r.adjustment.adjusted_value)}</dd>
            ${r.adjustment.cross_check ? `<dt>Cross-check</dt><dd>${this.esc(r.adjustment.cross_check)}</dd>` : ''}
          </dl>${r.adjustment.limitations ? `<div class="note warn" style="margin-top:var(--s3)">${UI.icon('alert')}<span>${this.esc(r.adjustment.limitations)}</span></div>` : ''}</div>
        </div>` : ''}
      </div>
      <div class="panel" style="margin-top:var(--s4)">
        <div class="panel-header"><div><div class="panel-title">Rules evaluated</div><div class="panel-sub">The strictest result sets the verdict</div></div></div>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>Dimension</th><th>Result</th><th>Finding</th></tr></thead><tbody>
          ${r.rules_evaluated.map(d => `<tr><td class="nowrap">${this.esc(d.dimension)}</td><td class="nowrap">${UI.status(d.cap)}</td><td class="wrap small">${this.esc(d.finding)}</td></tr>`).join('')}
        </tbody></table></div>
        ${r.limitations ? `<div class="panel-footer"><strong>Limitations.</strong> ${this.esc(r.limitations)}</div>` : ''}
      </div>`;
    this.renderHistory();
  },
  async renderHistory() {
    const el = document.getElementById('wb-history');
    if (!el) return;
    const h = await this.get('/workbench/history?limit=15');
    el.innerHTML = h.__error ? this.errorBox(h) : (h.length ? `<table class="tbl compact"><thead><tr><th>Evaluated (UTC)</th><th>Metric A</th><th>Metric B</th><th>Verdict</th><th>Rule set</th></tr></thead><tbody>
      ${h.map(e => `<tr><td class="nowrap small">${this.esc(String(e.evaluated_at || '').replace('T', ' ').replace(/\+00:00$/, ''))}</td><td><span class="mono small">${this.esc(e.contract_a)}</span><span class="cell-sub">${this.esc(UI.quarter(e.period_a))}</span></td><td><span class="mono small">${this.esc(e.contract_b)}</span><span class="cell-sub">${this.esc(UI.quarter(e.period_b))}</span></td><td>${UI.status(e.verdict)}</td><td class="cell-id">${this.esc(e.rule_set_version)}</td></tr>`).join('')}
      </tbody></table>` : UI.empty('No evaluations recorded yet'));
  },

  // ---------------------------------------------------------------- Phase 14: Definition drift
  async renderDrift() {
    const el = document.getElementById('drift-list');
    el.innerHTML = UI.loading(5);
    const comp = document.getElementById('drift-company').value, st = document.getElementById('drift-status').value;
    const rows = await this.get(`/drift/breaks?${comp ? 'company=' + comp + '&' : ''}${st ? 'status=' + st : ''}`);
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    const verified = rows.filter(b => b.verification_status === 'SOURCE_VERIFIED').length;
    document.getElementById('drift-count').textContent = `${rows.length} records · ${verified} source-verified`;
    const sorted = rows.slice().sort((a, b) => UI.quarterKey(b.effective_period) - UI.quarterKey(a.effective_period) || String(a.company_id).localeCompare(b.company_id));
    const dot = s => s === 'SOURCE_VERIFIED' ? 'd-pos' : (s === 'REJECTED_CANDIDATE' ? '' : 'd-warn');
    el.innerHTML = sorted.length ? `<div class="timeline">${sorted.map(b => `
      <div class="tl-item">
        <div class="tl-when">${this.esc(UI.quarter(b.effective_period))}<span>effective</span></div>
        <div class="tl-rail"><span class="tl-dot ${dot(b.verification_status)}"></span></div>
        <div class="tl-body">
          <div class="tl-head">${UI.company(b.company_id)}<span class="tag">${this.esc(UI.humanize(b.change_category))}</span>${UI.status(b.verification_status)}${b.materiality ? `<span class="xsmall muted">Materiality ${this.esc(UI.humanize(b.materiality).toLowerCase())}</span>` : ''}<span class="cell-id" style="margin-left:auto">${this.esc(b.break_id)}</span></div>
          <div class="tl-title">${this.esc(b.description)}</div>
          <div class="tl-grid">
            ${b.previous_definition ? `<div class="k">Before</div><div>${this.esc(b.previous_definition)}</div>` : ''}
            ${b.new_definition ? `<div class="k">After</div><div>${this.esc(b.new_definition)}</div>` : ''}
            <div class="k">Restriction</div><div><strong>${this.esc(b.comparison_restrictions || '—')}</strong></div>
            ${b.permitted_adjustments ? `<div class="k">Permitted</div><div>${this.esc(b.permitted_adjustments)}</div>` : ''}
            <div class="k">Periods affected</div><div class="num">${(b.affected_periods || []).map(q => this.esc(UI.quarter(q))).join(', ') || '—'} · announced ${this.esc(UI.quarter(b.announcement_period) || 'unknown')} · restated ${this.esc(UI.humanize(b.restated) || '—')}</div>
            <div class="k">Evidence</div><div>${this.pageLink(b.evidence_page_id)}${b.evidence_excerpt ? ` <span class="secondary">“${this.esc(b.evidence_excerpt)}”</span>` : ''}</div>
            <div class="k">Metrics</div><div>${(b.affected_contracts || []).map(c => `<a class="mono small" onclick="app.switchTab('tab-registry'); research.showContract('${this.esc(c)}')">${this.esc(c)}</a>`).join(', ')}</div>
            ${b.analyst_notes ? `<div class="k">Analyst note</div><div class="secondary">${this.esc(b.analyst_notes)}</div>` : ''}
          </div>
        </div>
      </div>`).join('')}</div>` : UI.empty('No breaks match these filters');
  },

  // ---------------------------------------------------------------- Phase 15: Evidence explorer
  async renderSources() {
    const ce = document.getElementById('ev-coverage');
    const tb = document.getElementById('sources-documents-tbody');
    if (tb && !tb.innerHTML.trim()) tb.innerHTML = UI.loadingRow(8, 5);
    const [cov, docsRes] = await Promise.all([this.get('/evidence/coverage'), app.cached('evDocs', '/evidence/documents')]);
    if (ce) {
      const items = [['Source documents', 'source_documents'], ['PDF pages (indexed)', 'physical_pages', 'indexed_pages'], ['Observations', 'observations'],
        ['Verified', 'verified_observations'], ['Corrected', 'corrected_observations'], ['Unverified', 'unverified_observations'], ['Open conflicts', 'source_conflicts_open', 'source_conflicts']];
      ce.innerHTML = cov.__error ? this.errorBox(cov) : items.map(([label, k, k2]) => `<div class="stat"><div class="stat-label">${label}</div><div class="stat-value">${UI.num(cov[k], 0)}${k2 ? ` <span class="small muted">${k === 'source_conflicts_open' ? 'of ' : '('}${UI.num(cov[k2], 0)}${k === 'source_conflicts_open' ? '' : ')'}</span>` : ''}</div></div>`).join('');
    }
    const docs = docsRes && Array.isArray(docsRes.data) ? docsRes.data : null;
    if (tb) tb.innerHTML = !docs ? UI.errorRow(8, 'Source documents are unavailable.') : docs.map(d => `
      <tr><td class="cell-id">${this.esc(d.document_id)}</td><td>${UI.company(d.company_id)}</td><td class="small" style="max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${this.esc(d.original_file_name)}">${this.esc(d.original_file_name)}</td>
      <td class="nowrap">${this.esc(d.fiscal_quarter)} ${this.esc(d.fiscal_year)}</td><td class="small">${this.esc(UI.humanize(d.document_type))}</td>
      <td class="r">${UI.num(d.total_pages, 0)} <span class="muted">(${UI.num(d.indexed_pages, 0)})</span></td><td class="r">${UI.num(d.observation_count, 0)}</td>
      <td>${d.pdf_url ? `<a class="src-link" href="${this.esc(d.pdf_url)}" target="_blank" rel="noopener" title="Checksum verified">${UI.icon('external')}Open</a>` : '<span class="src-none">no verified file</span>'}</td></tr>`).join('');
    const cnt = document.getElementById('ev-doc-count');
    if (cnt && docs) cnt.textContent = `${docs.length} documents`;
    const contracts = await this.contracts();
    const sel = document.getElementById('ev-metric');
    if (sel && !sel.options.length && !contracts.__error) {
      sel.innerHTML = contracts.filter(c => c.observation_metric_id).map(c => `<option value="${this.esc(c.contract_id)}">${this.esc(c.metric_name)}</option>`).join('');
      this.renderObservations();
    }
  },
  async openEvidence(contractId, observationId) {
    app.switchTab('tab-sources');
    await this.renderSources();
    const sel = document.getElementById('ev-metric');
    if (sel) { sel.value = contractId; await this.renderObservations(); }
    await this.showLineage(observationId);
    document.getElementById('ev-lineage')?.closest('.panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  },
  async renderObservations() {
    const id = document.getElementById('ev-metric').value;
    const tb = document.getElementById('ev-obs-tbody');
    tb.innerHTML = UI.loadingRow(4, 5);
    const d = await this.get('/registry/metrics/' + encodeURIComponent(id));
    if (d.__error) { tb.innerHTML = UI.errorRow(4, d); return; }
    tb.innerHTML = d.observations.length ? d.observations.map(o => `<tr class="clickable ${o.observation_id === this.cache.selectedObs ? 'selected' : ''}" data-id="${this.esc(o.observation_id)}" onclick="research.showLineage('${this.esc(o.observation_id)}')">
      <td class="nowrap">${this.esc(UI.quarter(o.quarter))}</td><td class="r">${this.fmt(o.value)}</td><td>${UI.status(o.observation_type)}</td><td class="cell-id">${this.esc(o.source_page_id || '—')}</td></tr>`).join('')
      : UI.emptyRow(4, 'No observations for this metric');
  },
  async showLineage(id) {
    this.cache.selectedObs = id;
    document.querySelectorAll('#ev-obs-tbody tr').forEach(tr => tr.classList.toggle('selected', tr.dataset.id === id));
    const el = document.getElementById('ev-lineage');
    el.innerHTML = UI.loading(6);
    const d = await this.get('/evidence/observations/' + encodeURIComponent(id));
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    const o = d.observation;
    el.innerHTML = `
      <div class="detail-title"><span class="num">${this.fmt(o.value)}</span> <span class="small secondary">${this.esc(o.unit)}</span></div>
      <div class="detail-meta"><span class="mono">${this.esc(o.metric_id)}</span><span>${this.esc(this.segLabel(o.segment_id))}</span><span>${this.esc(o.fiscal_quarter)}${this.esc(o.fiscal_year)}</span>${UI.status(d.evidence_class)}</div>
      <div class="section-title" style="margin-top:var(--s5)">Source</div>
      <dl class="kv-grid">
        <dt>Raw extraction</dt><dd><code>${this.esc(o.raw_source_value)}</code></dd>
        <dt>Validation</dt><dd>${UI.status(o.validation_status)}</dd>
        <dt>Document</dt><dd><span class="mono small">${this.esc(d.document.document_id)}</span> · ${this.esc(UI.humanize(d.document.document_type))}<span class="cell-sub">${this.esc(d.document.original_file_name)}</span></dd>
        <dt>Physical page</dt><dd><strong>${this.esc(d.page.pdf_page_number)}</strong>${d.pdf_url ? ` · <a href="${this.esc(d.pdf_url)}" target="_blank" rel="noopener">open the page ${UI.icon('external', 'icon-xs')}</a>` : ' · <span class="na">PDF not available</span>'}${d.page.printed_page_note ? `<span class="cell-sub">${this.esc(d.page.printed_page_note)}</span>` : ''}</dd>
        ${d.contract ? `<dt>Definition</dt><dd><a class="mono small" onclick="app.switchTab('tab-registry'); research.showContract('${this.esc(d.contract.contract_id)}')">${this.esc(d.contract.contract_id)}</a></dd>` : ''}
      </dl>
      <div class="section-title">Corrections</div>
      ${d.corrections.length ? `<table class="tbl compact"><thead><tr><th>Correction</th><th class="r">Original</th><th class="r">Corrected</th><th>Evidence</th></tr></thead><tbody>${d.corrections.map(c => `<tr><td><span class="cell-id">${this.esc(c.correction_id)}</span><span class="cell-sub">${this.esc(UI.humanize(c.type))} · ${this.esc(c.recorded_at)}</span></td><td class="r">${this.esc(c.original_value)}</td><td class="r strong">${this.esc(c.corrected_value)}</td><td class="small">${this.esc(c.evidence)} <span class="muted">(${this.esc(c.evidence_type)})</span><span class="cell-sub">Page ${this.esc(c.original_page)} · ${this.esc(c.reason)}</span></td></tr>`).join('')}</tbody></table>` : '<div class="small muted">No corrections recorded.</div>'}
      <div class="section-title">Lineage chain ${d.lineage_complete ? UI.status('VERIFIED', 'Complete') : UI.status('UNVERIFIED', 'Incomplete')}</div>
      <ol class="steps">${d.lineage_chain.map(s => `<li><span class="step-mark ${s.present ? '' : 'missing'}">${UI.icon(s.present ? 'check' : 'x')}</span><div><div class="step-stage">${this.esc(UI.humanize(s.stage))}</div><div class="step-detail">${this.esc(Array.isArray(s.detail) ? s.detail.join(', ') : s.detail)}</div></div></li>`).join('')}</ol>
      ${d.page_text_excerpt ? `<details class="disclosure"><summary>${UI.icon('chevron-right', 'icon-sm')}Extracted page text</summary><pre class="excerpt">${this.esc(d.page_text_excerpt)}</pre></details>` : '<div class="small muted" style="margin-top:var(--s3)">No extracted text for this page (image-only page).</div>'}`;
  },

  // ---------------------------------------------------------------- Phase 16: Historical analysis
  async initHistorical() {
    const contracts = await this.contracts();
    const qs = await this.quarters();
    const sel = document.getElementById('hist-metric');
    if (sel && !sel.options.length && !contracts.__error) {
      sel.innerHTML = contracts.filter(c => c.status !== 'NO_OBSERVATIONS').map(c => `<option value="${this.esc(c.contract_id)}">${this.esc(c.metric_name)}</option>`).join('');
      sel.value = 'ETERNAL.QC.ADJ_REVENUE';
      const qopts = qs.map(q => `<option value="${this.esc(q)}">${this.esc(UI.quarter(q))}</option>`).join('');
      document.getElementById('hist-from').innerHTML = qopts; document.getElementById('hist-to').innerHTML = qopts;
      document.getElementById('hist-from').value = 'Q1FY26'; document.getElementById('hist-to').value = 'Q2FY26';
    }
    await this.renderHistorical();
    this.renderDecomposition();
  },
  async renderHistorical() {
    const id = document.getElementById('hist-metric').value, seg = document.getElementById('hist-seg').value;
    const d = await this.get(`/historical/series/${encodeURIComponent(id)}${seg ? '?segment=' + encodeURIComponent(seg) : ''}`);
    const notes = document.getElementById('hist-notes');
    if (d.__error) { notes.innerHTML = this.errorBox(d); UI.chartMessage('histChart', 'Series unavailable.'); return; }
    const c = d.contract, C = UI.colors;
    document.getElementById('hist-title').textContent = c.metric_name;
    document.getElementById('hist-sub').textContent = `${c.unit}${c.denominator ? ' · denominator: ' + c.denominator : ''} · ${UI.humanize(c.reporting_basis)}`;
    document.getElementById('hist-tbody').innerHTML = d.points.slice().reverse().map(p => `<tr><td class="nowrap">${this.esc(UI.quarter(p.quarter))}</td><td class="r">${this.fmt(p.value)}</td><td>${UI.status(p.evidence_class)}</td><td>${p.source_page_id ? this.pageLink(p.source_page_id) : (p.inputs ? `<span class="small secondary">derived from ${p.inputs.map(i => `<span class="mono">${this.esc(i.contract_id)}</span>`).join(' and ')}</span>` : UI.NA)}</td></tr>`).join('');
    notes.innerHTML = `<p>${c.formula ? `Formula <code>${this.esc(c.formula)}</code>. ` : ''}Missing quarters are left as gaps and are not joined.</p>
      <p>${d.break_markers.length ? 'Structural breaks: ' + d.break_markers.map(b => `<strong>${this.esc(UI.quarter(b.effective_period))}</strong> ${this.esc(b.break_id)} (materiality ${this.esc(String(b.materiality || '').toLowerCase())})`).join('; ') + '. The line is dashed into a break quarter.' : 'No verified structural break on this metric.'}</p>`;
    const breakQs = new Set(d.break_markers.map(b => b.effective_period));
    document.getElementById('hist-legend').innerHTML = UI.legend([{ label: 'Value', color: C.accent, line: true }].concat(breakQs.size ? [{ label: 'Into a structural break', color: C.accent, line: true, dashed: true }] : []));
    if (!d.points.some(p => UI.isNum(p.value))) { UI.chartMessage('histChart', 'No values are available for this metric.'); return; }
    UI.chart('histChart', {
      type: 'line',
      data: { labels: d.points.map(p => UI.quarter(p.quarter)), datasets: [{ label: `${c.metric_name}`, data: d.points.map(p => p.value), spanGaps: false,
        borderColor: C.accent, backgroundColor: C.accent,
        pointRadius: d.points.map(p => breakQs.has(p.quarter) ? 6 : 3), pointStyle: d.points.map(p => breakQs.has(p.quarter) ? 'triangle' : 'circle'),
        segment: { borderDash: ctx => breakQs.has(d.points[ctx.p1DataIndex].quarter) ? [4, 4] : undefined } }] },
      options: {
        plugins: { tooltip: { displayColors: false, callbacks: {
          label: ctx => ` ${UI.plain(ctx.raw, 2)} ${c.unit}`,
          afterLabel: ctx => { const p = d.points[ctx.dataIndex]; return `${UI.humanize(p.evidence_class)}${breakQs.has(p.quarter) ? '\nStructural break effective this quarter' : ''}`; } } } },
        scales: { x: UI.xAxis(''), y: UI.axis(c.unit, { ticks: { padding: 8, color: C.text, callback: v => Number(v).toLocaleString('en-US') } }) },
      },
    });
  },
  async runVariance() {
    const id = document.getElementById('hist-metric').value, seg = document.getElementById('hist-seg').value;
    const f = document.getElementById('hist-from').value, t = document.getElementById('hist-to').value;
    const el = document.getElementById('hist-variance');
    el.innerHTML = UI.loading(4);
    const v = await this.get(`/historical/variance/${encodeURIComponent(id)}?from_q=${f}&to_q=${t}${seg ? '&segment=' + encodeURIComponent(seg) : ''}`);
    if (v.__error) { el.innerHTML = this.errorBox(v); return; }
    el.innerHTML = `<div>${UI.status(v.status, null, 'strong')}</div>
      <dl class="kv-grid" style="margin-top:var(--s3)">
        <dt>${this.esc(UI.quarter(v.from))}</dt><dd class="num">${this.fmt(v.from_value)} ${this.esc(v.unit)}</dd>
        <dt>${this.esc(UI.quarter(v.to))}</dt><dd class="num">${this.fmt(v.to_value)} ${this.esc(v.unit)}</dd>
        <dt>Change</dt><dd class="num">${v.change ? `<strong>${UI.num(v.change.absolute, 2, { signed: true })}</strong> ${this.esc(v.change.unit)}${v.change.percent !== null ? ` · ${UI.pct(v.change.percent, 2, true)}` : ''}${v.change.bps !== null ? ` · ${UI.num(v.change.bps, 1, { signed: true })} bps` : ''}` : '<span class="secondary">Not calculated for this pair</span>'}</dd>
        <dt>Inputs</dt><dd>${(v.inputs || []).map(i => i ? `<div class="small"><span class="num">${this.esc(UI.quarter(i.quarter))} ${this.fmt(i.value)}</span> ${i.source_page_id ? this.pageLink(i.source_page_id) : UI.status(i.evidence_class)}</div>` : '<div class="na small">missing</div>').join('')}</dd>
      </dl>
      ${v.breaks_crossed.length ? v.breaks_crossed.map(b => `<div class="note warn" style="margin-top:var(--s3)">${UI.icon('alert')}<span><strong>${this.esc(b.break_id)}</strong>: ${this.esc(b.restriction)}</span></div>`).join('') : ''}
      ${v.note ? `<p class="small secondary" style="margin-top:var(--s3)">${this.esc(v.note)}</p>` : ''}`;
  },
  async renderDecomposition() {
    const q = await this.quarters();
    const el = document.getElementById('hist-decomp');
    el.innerHTML = UI.loading(3);
    const d = await this.get(`/historical/decomposition?company=SWIGGY&segment=SWIGGY_QUICK_COMMERCE&from_q=${q[q.length - 2]}&to_q=${q[q.length - 1]}`);
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    if (d.status !== 'COMPUTED') { el.innerHTML = `<div class="note">${UI.icon('info')}<span>${this.esc(d.reason || UI.humanize(d.status))}</span></div>`; return; }
    el.innerHTML = `
      <div class="small secondary">${this.esc(UI.quarter(d.from))} → ${this.esc(UI.quarter(d.to))} · INR crore</div>
      <table class="tbl compact" style="margin-top:var(--s2)"><tbody>
        <tr><td>Volume effect</td><td class="r">${UI.num(d.volume_effect_cr, 2, { signed: true })}</td></tr>
        <tr><td>Value-per-order effect</td><td class="r">${UI.num(d.price_effect_cr, 2, { signed: true })}</td></tr>
        <tr><td>Interaction</td><td class="r">${UI.num(d.interaction_cr, 2, { signed: true })}</td></tr>
        <tr class="total-row"><td>Total GOV change</td><td class="r">${UI.num(d.total_change_cr, 2, { signed: true })}</td></tr>
      </tbody></table>
      <dl class="kv-grid" style="margin-top:var(--s3)">
        <dt>Reconciliation</dt><dd>${d.reconciles ? UI.status('VERIFIED', 'Reconciles exactly') : UI.status('FAILED', 'Does not reconcile')}</dd>
        <dt>GOV per order</dt><dd class="num">₹${UI.plain(d.gov_per_order_from, 2)} → ₹${UI.plain(d.gov_per_order_to, 2)}</dd>
        <dt>Identity</dt><dd class="small"><code>${this.esc(d.identity)}</code></dd>
        <dt>Inputs</dt><dd>${d.inputs.map(i => this.pageLink(i.source_page_id)).join(' ')}</dd>
      </dl>
      <p class="small secondary" style="margin-top:var(--s3)">${this.esc(d.P || '')} ${this.esc(d.interpretation || '')}</p>`;
  },

  // ---------------------------------------------------------------- Phase 17: Management commitments
  async renderCommitments() {
    const se = document.getElementById('cmt-summary');
    const el = document.getElementById('cmt-list');
    if (!el.innerHTML.trim()) el.innerHTML = UI.loading(5);
    const p = new URLSearchParams();
    for (const [k, id] of [['company', 'cmt-company'], ['status', 'cmt-status'], ['commitment_type', 'cmt-type'], ['search', 'cmt-search']]) { const v = document.getElementById(id).value; if (v) p.set(k, v); }
    if (document.getElementById('cmt-legacy').checked) p.set('include_legacy', 'true');
    const [s, rows] = await Promise.all([this.cache.cmtSummary || this.get('/commitments/summary'), this.get('/commitments?' + p.toString())]);
    if (!s.__error) this.cache.cmtSummary = s;
    const order = [['DELIVERED', 'var(--pos)'], ['PARTIALLY_DELIVERED', 'var(--info)'], ['NOT_DELIVERED', 'var(--neg)'], ['IN_PROGRESS', '#8FA4CF'], ['PENDING_EVALUATION', '#C58A1A'], ['INSUFFICIENT_EVIDENCE', '#E0C48C'], ['NOT_MEASURABLE', '#DADEE4']];
    if (se) se.innerHTML = s.__error ? this.errorBox(s) : `<div class="grid" style="margin-bottom:var(--s4)">${['ETERNAL', 'SWIGGY'].map(c => {
      const x = s[c], tot = x.identified || 0;
      return `<div class="panel span-6"><div class="panel-body">
        <div class="commit-co-head"><span class="commit-co-name">${UI.company(c)}</span><span class="commit-co-figure"><strong>${UI.num(x.delivered, 0)}</strong> of ${UI.num(x.evaluable, 0)} evaluable delivered · ${UI.num(tot, 0)} identified</span></div>
        <div class="pbar" style="height:8px">${order.map(([k, col]) => x.counts[k] ? `<span style="width:${(x.counts[k] / tot) * 100}%;background:${col}" title="${UI.humanize(k)}: ${x.counts[k]}"></span>` : '').join('')}</div>
        <div class="legend-inline">${order.filter(([k]) => x.counts[k]).map(([k, col]) => `<span><i style="background:${col}"></i>${UI.humanize(k)} ${x.counts[k]}</span>`).join('')}</div>
        <p class="small secondary" style="margin-top:var(--s3)">${this.esc(x.statement)}</p>
      </div></div>`;
    }).join('')}</div>
      <div class="note" style="margin-bottom:var(--s4)">${UI.icon('info')}<span>${this.esc(s.scope_note)} ${UI.num(s.legacy_unverified_records, 0)} earlier tracker records are kept for audit but not evaluated: their wording was not found on the cited pages.</span></div>`;

    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    document.getElementById('cmt-count').textContent = `${rows.length} commitments`;
    this.cache.cmtRows = rows;
    el.innerHTML = rows.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Status</th><th>Commitment</th><th>Announced</th><th>Deadline</th><th class="r">Target</th><th>Result</th><th>Source</th></tr></thead><tbody>
      ${rows.map((c, i) => `
        <tr class="clickable" onclick="research.toggleCommitment(${i}, this)" aria-expanded="false">
          <td class="nowrap">${UI.status(c.evaluation_status)}</td>
          <td class="wrap">${this.esc(c.commitment_title)}<span class="cell-sub">${this.esc(c.company_id)} · ${this.esc(this.segLabel(c.business_segment))} · ${this.esc(UI.humanize(c.commitment_type))}</span></td>
          <td class="nowrap">${this.esc(UI.quarter(c.announcement_period) || '?')}</td>
          <td class="nowrap">${this.esc(UI.quarter(c.target_deadline) || 'none stated')}</td>
          <td class="r">${c.target_value !== null && c.target_value !== undefined ? `${this.fmt(c.target_value)} <span class="cell-sub">${this.esc(c.target_unit || '')}</span>` : '<span class="na">no numeric target</span>'}</td>
          <td class="small">${this.esc(c.actual_result || 'not available')}</td>
          <td>${c.source_page_id ? this.pageLink(c.source_page_id) : `<span class="src-none">${this.esc(c.source_document_name || 'source not in archive')}</span>`}</td>
        </tr>`).join('')}</tbody></table></div>` : UI.empty('No commitments match these filters');
  },
  toggleCommitment(i, tr) {
    const next = tr.nextElementSibling;
    if (next && next.classList.contains('expand-row')) { next.remove(); tr.setAttribute('aria-expanded', 'false'); return; }
    const c = this.cache.cmtRows[i];
    tr.setAttribute('aria-expanded', 'true');
    tr.insertAdjacentHTML('afterend', `<tr class="expand-row"><td colspan="7">
      <blockquote class="quote">${this.esc(c.original_statement)}</blockquote>
      <div class="quote-src">${c.source_pdf_url ? `<a href="${this.esc(c.source_pdf_url)}" target="_blank" rel="noopener">${this.esc(c.source_page_id)}</a>` : this.esc(c.source_document_name || 'source not in archive')} · announced ${this.esc(UI.quarter(c.announcement_period) || '?')} · ${UI.status(c.verification_status)}</div>
      <dl class="kv-grid" style="margin-top:var(--s3)">
        <dt>Target metric</dt><dd>${this.esc(c.target_metric || '—')}${c.target_contract_id ? ` <span class="mono small">${this.esc(c.target_contract_id)}</span>` : ''}</dd>
        ${c.baseline_value !== null && c.baseline_value !== undefined ? `<dt>Baseline</dt><dd class="num">${this.fmt(c.baseline_value)} ${this.esc(c.target_unit || '')}</dd>` : ''}
        <dt>Evaluation period</dt><dd>${this.esc(UI.quarter(c.evaluation_period) || '—')}</dd>
        <dt>Result</dt><dd>${this.esc(c.actual_result || 'not available')} ${c.actual_source_page_id ? this.pageLink(c.actual_source_page_id) : ''}</dd>
        <dt>Method</dt><dd>${this.esc(c.evaluation_method || '—')}</dd>
        ${c.evaluation_notes ? `<dt>Notes</dt><dd class="secondary">${this.esc(c.evaluation_notes)}</dd>` : ''}
      </dl></td></tr>`);
  },
};

// Route the research workspaces through the shell's navigation
(function () {
  const orig = FoodIQApp.prototype.renderCurrentWorkspace;
  FoodIQApp.prototype.renderCurrentWorkspace = function (paneId) {
    if (paneId === 'tab-registry') return research.renderRegistry();
    if (paneId === 'tab-workbench') return research.initWorkbench();
    if (paneId === 'tab-drift') return research.renderDrift();
    if (paneId === 'tab-historical') return research.initHistorical();
    return orig.call(this, paneId);
  };
  FoodIQApp.prototype.renderCredibility = function () { return research.renderCommitments(); };
  FoodIQApp.prototype.renderSources = function () { return research.renderSources(); };
})();
