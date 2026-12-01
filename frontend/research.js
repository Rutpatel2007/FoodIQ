/*
 * FoodIQ research workspaces (Phases 12-17): Metric Registry, Comparability Workbench, Definition Drift,
 * Evidence Explorer, Historical Analysis and Management Commitments.
 * Every value shown comes from /api/v1 responses; missing values are shown as such, never filled in.
 */
const research = {
  cache: {},
  esc(v) { return (v === null || v === undefined) ? '' : String(v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); },
  fmt(v, d = 2) { return (v === null || v === undefined || Number.isNaN(v)) ? '<span style="color:var(--text-muted)">not available</span>' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }); },
  async get(url) {
    try { const r = await fetch('/api/v1' + url); if (!r.ok) throw new Error(r.status + ' ' + (await r.text())); return (await r.json()).data; }
    catch (e) { console.warn('API error', url, e); return { __error: String(e) }; }
  },
  async post(url, body) {
    try { const r = await fetch('/api/v1' + url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json(); if (!r.ok) throw new Error(Array.isArray(j.detail) ? j.detail.map(d => (d.loc || []).slice(-1)[0] + ': ' + d.msg).join('; ') : (j.detail || r.status)); return j.data; }
    catch (e) { return { __error: String(e) }; }
  },
  errorBox(e) { return `<div style="color:var(--color-negative)">Could not load data: ${this.esc(e.__error)}</div>`; },
  verdictBadge(v) {
    const cls = { COMPARABLE: 'badge-level-1', COMPARABLE_AFTER_ADJUSTMENT: 'badge-level-2', DIRECTIONAL_ONLY: 'badge-level-3', BLOCKED: 'badge-level-4' }[v] || 'badge-level-3';
    return `<span class="badge ${cls}" style="font-size:0.95rem; padding:0.35rem 0.7rem;">${this.esc((v || '').replace(/_/g, ' '))}</span>`;
  },
  statusBadge(s) {
    const good = ['DELIVERED', 'SOURCE_VERIFIED', 'ACTIVE', 'REPORTED', 'CORRECTED_AND_VERIFIED', 'STATEMENT_LOCATED_ON_PAGE'];
    const bad = ['NOT_DELIVERED', 'UNVERIFIED', 'BLOCKED', 'UNAVAILABLE'];
    const cls = good.includes(s) ? 'badge-level-1' : bad.includes(s) ? 'badge-level-4' : 'badge-level-3';
    return `<span class="badge ${cls}">${this.esc(s)}</span>`;
  },
  pageLink(pageId) {
    if (!pageId) return '<span style="color:var(--text-muted)">no page</span>';
    const m = pageId.match(/^(.*)-P(\d+)$/);
    return m ? `<a href="/api/v1/evidence/documents/${encodeURIComponent(m[1])}/pdf#page=${parseInt(m[2], 10)}" target="_blank" rel="noopener">${this.esc(pageId)}</a>` : this.esc(pageId);
  },

  // ---------------------------------------------------------------- Phase 12
  async renderRegistry() {
    if (!this.cache.contracts) {
      this.cache.contracts = await this.get('/registry/metrics');
      if (!this.cache.contracts.__error) {
        const cats = [...new Set(this.cache.contracts.map(c => c.metric_category))].sort();
        const sts = [...new Set(this.cache.contracts.map(c => c.status))].sort();
        document.getElementById('reg-category').innerHTML += cats.map(c => `<option>${c}</option>`).join('');
        document.getElementById('reg-status').innerHTML += sts.map(c => `<option>${c}</option>`).join('');
      }
      const v = await this.get('/registry/validation');
      const el = document.getElementById('reg-validation');
      if (el && !v.__error) el.textContent = `${v.contracts} contracts · ${v.versions} versions · validation: ${v.errors} errors, ${(v.issue_counts.WARNING || 0)} warnings, ${(v.issue_counts.REVIEW || 0)} review items`;
    }
    const tbody = document.getElementById('reg-tbody');
    if (this.cache.contracts.__error) { tbody.innerHTML = `<tr><td colspan="7">${this.errorBox(this.cache.contracts)}</td></tr>`; return; }
    const q = (document.getElementById('reg-search').value || '').toLowerCase();
    const comp = document.getElementById('reg-company').value, cat = document.getElementById('reg-category').value, st = document.getElementById('reg-status').value;
    const rows = this.cache.contracts.filter(c => (!comp || c.company_id === comp) && (!cat || c.metric_category === cat) && (!st || c.status === st)
      && (!q || (c.metric_name + c.contract_id + (c.definition || '')).toLowerCase().includes(q)));
    tbody.innerHTML = rows.length ? rows.map(c => `
      <tr style="cursor:pointer;" onclick="research.showContract('${this.esc(c.contract_id)}')">
        <td><strong>${this.esc(c.metric_name)}</strong><br><span style="font-size:0.7rem;color:var(--text-muted)">${this.esc(c.contract_id)}</span></td>
        <td>${this.esc(c.company_id)}</td><td>${this.esc(c.metric_category)}</td><td>${this.esc(c.unit)}</td><td>${this.esc(c.reporting_basis)}</td>
        <td>${this.statusBadge(c.status)}</td><td class="numeric num">${c.observation_count ?? '—'}</td></tr>`).join('')
      : '<tr><td colspan="7">No metrics match these filters.</td></tr>';
  },
  async showContract(id) {
    const el = document.getElementById('reg-detail');
    el.innerHTML = 'Loading…';
    const d = await this.get('/registry/metrics/' + encodeURIComponent(id));
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    const row = (k, v) => `<tr><td style="color:var(--text-secondary); width:34%;">${k}</td><td>${v}</td></tr>`;
    el.innerHTML = `
      <h3 style="margin:0 0 0.4rem;">${this.esc(d.metric_name)}</h3>
      <table class="financial-table" style="font-size:0.8rem;">
        ${row('Contract / key', this.esc(d.contract_id) + ' · ' + this.esc(d.canonical_key))}
        ${row('Company / segment', this.esc(d.company_id) + ' / ' + this.esc(d.segment_id || 'all segments (derived)'))}
        ${row('Category · unit · currency', `${this.esc(d.metric_category)} · ${this.esc(d.unit)} · ${this.esc(d.currency || 'n/a')}`)}
        ${row('Numerator', this.esc(d.numerator || 'not stated separately'))}
        ${row('Denominator', this.esc(d.denominator || 'not a ratio'))}
        ${row('Formula', this.esc(d.formula || 'reported by the company'))}
        ${row('Definition', this.esc(d.definition || 'not defined in the corpus'))}
        ${row('Definition source', this.pageLink(d.source_page_id) + (d.source_note ? ' · ' + this.esc(d.source_note) : ''))}
        ${row('Basis · frequency', this.esc(d.reporting_basis) + ' · ' + this.esc(d.reporting_frequency))}
        ${row('Valid', `${this.esc(d.valid_from || '?')} → ${this.esc(d.valid_to || 'current')} (version ${d.definition_version})`)}
        ${row('Status', this.statusBadge(d.status))}
        ${row('Comparability notes', this.esc(d.comparability_notes || '—'))}
        ${d.input_contracts ? row('Formula inputs', d.input_contracts.map(i => `<a style="cursor:pointer;color:var(--color-primary)" onclick="research.showContract('${i}')">${i}</a>`).join(', ')) : ''}
        ${d.missing_input_behaviour ? row('Missing inputs', this.esc(d.missing_input_behaviour)) : ''}
      </table>
      <h4 style="margin:0.8rem 0 0.3rem;">Definition versions</h4>
      ${d.versions.map(v => `<div style="margin-bottom:0.35rem;">v${v.version} · ${this.esc(v.valid_from || '?')} → ${this.esc(v.valid_to || 'current')} · ${this.statusBadge(v.status)}<br>${this.esc(v.definition || '')}<br><span style="color:var(--text-secondary)">${this.esc(v.change_reason || '')} ${v.break_id ? '· break ' + this.esc(v.break_id) : ''} · ${this.pageLink(v.source_page_id)}</span></div>`).join('')}
      ${d.structural_break_records.length ? `<h4 style="margin:0.8rem 0 0.3rem;">Structural breaks</h4>${d.structural_break_records.map(b => `<div>${this.esc(b.break_id)} (${this.esc(b.effective_period)}): ${this.esc(b.comparison_restrictions)}</div>`).join('')}` : ''}
      ${d.comparability_rules.length ? `<h4 style="margin:0.8rem 0 0.3rem;">Reviewed comparability rules</h4>${d.comparability_rules.map(r => `<div>${this.esc(r.rule_id)}: <strong>${this.esc(r.comparability_tier)}</strong> — ${this.esc(r.methodology_caveats)}</div>`).join('')}` : ''}
      ${d.validation_issues.length ? `<h4 style="margin:0.8rem 0 0.3rem;">Validation</h4>${d.validation_issues.map(i => `<div>${this.esc(i.severity)} ${this.esc(i.code)}: ${this.esc(i.message)}</div>`).join('')}` : ''}
      ${d.observations.length ? `<h4 style="margin:0.8rem 0 0.3rem;">Observations</h4><div style="color:var(--text-secondary);font-size:0.75rem;">Select a quarter to see its full evidence trail.</div>${d.observations.map(o => `<a style="cursor:pointer;color:var(--color-primary)" onclick="research.openEvidence('${this.esc(d.contract_id)}','${this.esc(o.observation_id)}')">${this.esc(o.quarter)}</a>: ${this.fmt(o.value)} <span style="color:var(--text-muted)">(${this.esc(o.observation_type)}, ${this.pageLink(o.source_page_id)})</span>`).join('<br>')}` : ''}`;
  },

  // ---------------------------------------------------------------- Phase 13
  async initWorkbench() {
    if (!this.cache.contracts) this.cache.contracts = await this.get('/registry/metrics');
    if (!this.cache.quarters) this.cache.quarters = await this.get('/historical/quarters');
    const opts = this.cache.contracts.__error ? '' : this.cache.contracts.map(c => `<option value="${c.contract_id}">${this.esc(c.metric_name)} (${c.contract_id})</option>`).join('');
    const qs = (this.cache.quarters || []).map(q => `<option>${q}</option>`).join('');
    for (const id of ['wb-a', 'wb-b']) { const s = document.getElementById(id); if (s && !s.options.length) s.innerHTML = opts; }
    for (const id of ['wb-pa', 'wb-pb']) { const s = document.getElementById(id); if (s && !s.options.length) { s.innerHTML = qs; s.value = this.cache.quarters[this.cache.quarters.length - 1]; } }
    this.renderHistory();
  },
  example(n) {
    const set = (a, b, pa, pb, sa = '', sb = '') => { document.getElementById('wb-a').value = a; document.getElementById('wb-b').value = b;
      document.getElementById('wb-pa').value = pa; document.getElementById('wb-pb').value = pb; document.getElementById('wb-sa').value = sa; document.getElementById('wb-sb').value = sb; };
    if (n === 1) set('ETERNAL.QC.DARK_STORES', 'SWIGGY.QC.DARK_STORES', 'Q2FY27', 'Q2FY27');
    if (n === 2) set('DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV', 'SWIGGY.FOOD.ADJ_EBITDA_MARGIN', 'Q1FY26', 'Q1FY26', 'ETERNAL_FOOD');
    if (n === 3) set('ETERNAL.FOOD.ADJ_REVENUE', 'SWIGGY.FOOD.ADJ_REVENUE', 'Q2FY27', 'Q2FY27');
    if (n === 4) set('SWIGGY.FOOD.CM_PCT', 'ETERNAL.FOOD.ADJ_EBITDA', 'Q2FY27', 'Q2FY27');
    this.runComparison();
  },
  async runComparison() {
    const el = document.getElementById('wb-result');
    el.innerHTML = 'Evaluating…';
    const body = { contract_a: document.getElementById('wb-a').value, contract_b: document.getElementById('wb-b').value,
      period_a: document.getElementById('wb-pa').value, period_b: document.getElementById('wb-pb').value,
      segment_a: document.getElementById('wb-sa').value || null, segment_b: document.getElementById('wb-sb').value || null };
    const r = await this.post('/workbench/evaluate', body);
    if (r.__error) { el.innerHTML = this.errorBox(r); return; }
    const side = m => `<div><strong>${this.esc(m.name)}</strong> (${this.esc(m.company)}, ${this.esc(m.segment || '')}, ${this.esc(m.period)})<br>
      Value: ${this.fmt(m.value)} ${this.esc(m.unit)} · status ${this.esc(m.value_status)}<br>Denominator: ${this.esc(m.denominator || 'not a ratio')}<br>
      Value source: ${this.pageLink(m.source_page_id)} · Definition: ${this.pageLink(m.definition_page)}</div>`;
    el.innerHTML = `
      <div style="display:flex; align-items:center; gap:0.8rem; margin-bottom:0.6rem;">${this.verdictBadge(r.verdict)}
        <span style="color:var(--text-secondary)">${this.esc(r.evaluation_id)} · rule set ${this.esc(r.rule_set_version)}</span></div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:1rem; margin-bottom:0.6rem;">${side(r.metric_a)}${side(r.metric_b)}</div>
      ${r.gap !== null && r.gap !== undefined ? `<div><strong>Permitted difference (A − B):</strong> ${this.fmt(r.gap)}</div>` : `<div><strong>No difference is shown</strong> for this verdict.</div>`}
      ${r.adjustment ? `<div style="margin-top:0.5rem;"><strong>Adjustment:</strong> ${this.esc(r.adjustment.name)} — <code>${this.esc(r.adjustment.formula)}</code><br>
        Inputs: ${r.adjustment.inputs.map(i => `${this.esc(i.contract_id)} = ${this.fmt(i.value)} (${this.pageLink(i.source_page_id)})`).join('; ')}<br>
        Adjusted value: ${this.fmt(r.adjustment.adjusted_value)} · applies: ${r.adjustment.applies}<br>${this.esc(r.adjustment.cross_check || '')}<br><em>${this.esc(r.adjustment.limitations)}</em></div>` : ''}
      <div style="margin-top:0.5rem;"><strong>Allowed:</strong> ${this.esc(r.allowed_interpretation)}<br><strong>Not allowed:</strong> ${this.esc(r.prohibited_interpretation)}</div>
      <table class="financial-table" style="margin-top:0.6rem; font-size:0.78rem;"><thead><tr><th>Rule / dimension</th><th>Result</th><th>Finding</th></tr></thead><tbody>
        ${r.rules_evaluated.map(d => `<tr><td>${this.esc(d.dimension)}</td><td>${this.verdictBadge(d.cap)}</td><td>${this.esc(d.finding)}</td></tr>`).join('')}</tbody></table>
      ${r.limitations ? `<div style="margin-top:0.4rem; color:var(--text-secondary)">Limitations: ${this.esc(r.limitations)}</div>` : ''}`;
    this.renderHistory();
  },
  async renderHistory() {
    const h = await this.get('/workbench/history?limit=15');
    const el = document.getElementById('wb-history');
    if (!el) return;
    el.innerHTML = h.__error ? this.errorBox(h) : (h.length ? h.map(e => `${this.esc(e.evaluated_at)} · ${this.esc(e.contract_a)} (${this.esc(e.period_a)}) vs ${this.esc(e.contract_b)} (${this.esc(e.period_b)}) → <strong>${this.esc(e.verdict)}</strong> · ${this.esc(e.rule_set_version)}`).join('<br>') : 'No evaluations recorded yet.');
  },

  // ---------------------------------------------------------------- Phase 14
  async renderDrift() {
    const el = document.getElementById('drift-list');
    const comp = document.getElementById('drift-company').value, st = document.getElementById('drift-status').value;
    const rows = await this.get(`/drift/breaks?${comp ? 'company=' + comp + '&' : ''}${st ? 'status=' + st : ''}`);
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    el.innerHTML = rows.length ? rows.map(b => `
      <div style="border-left:3px solid ${b.verification_status === 'SOURCE_VERIFIED' ? 'var(--color-positive)' : 'var(--color-warning)'}; padding:0.4rem 0.7rem; margin-bottom:0.6rem;">
        <strong>${this.esc(b.effective_period)}</strong> · ${this.esc(b.company_id)} · ${this.esc(b.change_category)} · ${this.statusBadge(b.verification_status)} ${b.materiality ? '· materiality ' + this.esc(b.materiality) : ''}<br>
        ${this.esc(b.description)}<br>
        <span style="color:var(--text-secondary)">Announced: ${this.esc(b.announcement_period || 'unknown')} · Affected periods: ${this.esc((b.affected_periods || []).join(', '))} · Restated: ${this.esc(b.restated)}</span><br>
        ${b.previous_definition ? `Before: ${this.esc(b.previous_definition)}<br>` : ''}${b.new_definition ? `After: ${this.esc(b.new_definition)}<br>` : ''}
        Restriction: ${this.esc(b.comparison_restrictions)}<br>${b.permitted_adjustments ? 'Permitted: ' + this.esc(b.permitted_adjustments) + '<br>' : ''}
        Evidence: ${this.pageLink(b.evidence_page_id)} ${b.evidence_excerpt ? '— “' + this.esc(b.evidence_excerpt) + '”' : ''}<br>
        Metrics: ${b.affected_contracts.map(c => `<a style="cursor:pointer;color:var(--color-primary)" onclick="app.switchTab('tab-registry'); research.showContract('${c}')">${c}</a>`).join(', ')}
        ${b.analyst_notes ? `<br><em>${this.esc(b.analyst_notes)}</em>` : ''}
      </div>`).join('') : 'No breaks match these filters.';
  },

  // ---------------------------------------------------------------- Phase 15
  async renderSources() {
    const cov = await this.get('/evidence/coverage');
    const ce = document.getElementById('ev-coverage');
    if (ce) ce.innerHTML = cov.__error ? this.errorBox(cov) : Object.entries(cov).map(([k, v]) => `<span style="margin-right:1rem;"><strong>${v}</strong> ${k.replace(/_/g, ' ')}</span>`).join('');
    const docs = await this.get('/evidence/documents');
    const tb = document.getElementById('sources-documents-tbody');
    if (tb) tb.innerHTML = docs.__error ? `<tr><td colspan="8">${this.errorBox(docs)}</td></tr>` : docs.map(d => `
      <tr><td><span class="badge badge-level-2">${this.esc(d.document_id)}</span></td><td>${this.esc(d.company_id)}</td><td>${this.esc(d.original_file_name)}</td>
      <td>${this.esc(d.fiscal_quarter)} ${this.esc(d.fiscal_year)}</td><td>${this.esc(d.document_type)}</td>
      <td class="numeric num">${this.fmt(d.total_pages, 0)} (${d.indexed_pages})</td><td class="numeric num">${d.observation_count}</td>
      <td>${d.pdf_url ? `<a href="${d.pdf_url}" target="_blank" rel="noopener">open (checksum verified)</a>` : 'no verified file'}</td></tr>`).join('');
    if (!this.cache.contracts) this.cache.contracts = await this.get('/registry/metrics');
    const sel = document.getElementById('ev-metric');
    if (sel && !sel.options.length && !this.cache.contracts.__error) {
      sel.innerHTML = this.cache.contracts.filter(c => c.observation_metric_id).map(c => `<option value="${c.contract_id}">${this.esc(c.metric_name)}</option>`).join('');
      this.renderObservations();
    }
  },
  async openEvidence(contractId, observationId) {
    app.switchTab('tab-sources');
    await this.renderSources();
    const sel = document.getElementById('ev-metric');
    if (sel) { sel.value = contractId; await this.renderObservations(); }
    await this.showLineage(observationId);
    const el = document.getElementById('ev-lineage');
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  },
  async renderObservations() {
    const id = document.getElementById('ev-metric').value;
    const d = await this.get('/registry/metrics/' + encodeURIComponent(id));
    const tb = document.getElementById('ev-obs-tbody');
    if (d.__error) { tb.innerHTML = `<tr><td colspan="4">${this.errorBox(d)}</td></tr>`; return; }
    tb.innerHTML = d.observations.length ? d.observations.map(o => `<tr style="cursor:pointer;" onclick="research.showLineage('${this.esc(o.observation_id)}')">
      <td>${this.esc(o.quarter)}</td><td class="numeric num">${this.fmt(o.value)}</td><td>${this.statusBadge(o.observation_type)}</td><td>${this.esc(o.source_page_id)}</td></tr>`).join('')
      : '<tr><td colspan="4">No observations for this metric.</td></tr>';
  },
  async showLineage(id) {
    const el = document.getElementById('ev-lineage');
    el.innerHTML = 'Loading…';
    const d = await this.get('/evidence/observations/' + encodeURIComponent(id));
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    const o = d.observation;
    el.innerHTML = `
      <div>${this.statusBadge(d.evidence_class)} <strong>${this.esc(o.metric_id)}</strong> · ${this.esc(o.segment_id)} · ${this.esc(o.fiscal_quarter)}${this.esc(o.fiscal_year)}</div>
      <div>Value: <strong>${this.fmt(o.value)}</strong> ${this.esc(o.unit)} · raw extraction: <code>${this.esc(o.raw_source_value)}</code> · status ${this.esc(o.validation_status)}</div>
      <div>Document: <strong>${this.esc(d.document.document_id)}</strong> · ${this.esc(d.document.document_type)} · file ${this.esc(d.document.original_file_name)} · physical PDF page <strong>${this.esc(d.page.pdf_page_number)}</strong>
        ${d.pdf_url ? ` · <a href="${d.pdf_url}" target="_blank" rel="noopener">open page</a>` : ' · PDF not available'}</div>
      <div style="color:var(--text-secondary); font-size:0.75rem;">${this.esc(d.page.printed_page_note)}</div>
      ${d.corrections.length ? `<h4 style="margin:0.6rem 0 0.2rem;">Correction history</h4>${d.corrections.map(c => `${this.esc(c.correction_id)} (${this.esc(c.type)}): ${this.esc(c.original_value)} → ${this.esc(c.corrected_value)}; page ${this.esc(c.original_page)} → evidence ${this.esc(c.evidence)} [${this.esc(c.evidence_type)}]; ${this.esc(c.reason)} (${this.esc(c.recorded_at)})`).join('<br>')}` : '<div>No corrections.</div>'}
      <h4 style="margin:0.6rem 0 0.2rem;">Lineage chain ${d.lineage_complete ? '(complete)' : '(incomplete)'}</h4>
      ${d.lineage_chain.map(s => `${s.present ? '✓' : '✗'} ${this.esc(s.stage)}: ${this.esc(Array.isArray(s.detail) ? s.detail.join(', ') : s.detail)}`).join('<br>')}
      ${d.contract ? `<div style="margin-top:0.4rem;">Definition: <a style="cursor:pointer;color:var(--color-primary)" onclick="app.switchTab('tab-registry'); research.showContract('${d.contract.contract_id}')">${this.esc(d.contract.contract_id)}</a></div>` : ''}
      ${d.page_text_excerpt ? `<details style="margin-top:0.4rem;"><summary>Extracted page text</summary><pre style="white-space:pre-wrap; font-size:0.72rem;">${this.esc(d.page_text_excerpt)}</pre></details>` : '<div>No extracted text for this page (image-only page).</div>'}`;
  },

  // ---------------------------------------------------------------- Phase 16
  async initHistorical() {
    if (!this.cache.contracts) this.cache.contracts = await this.get('/registry/metrics');
    if (!this.cache.quarters) this.cache.quarters = await this.get('/historical/quarters');
    const sel = document.getElementById('hist-metric');
    if (sel && !sel.options.length && !this.cache.contracts.__error) {
      sel.innerHTML = this.cache.contracts.filter(c => c.status !== 'NO_OBSERVATIONS').map(c => `<option value="${c.contract_id}">${this.esc(c.metric_name)}</option>`).join('');
      sel.value = 'ETERNAL.QC.ADJ_REVENUE';
      const qs = this.cache.quarters.map(q => `<option>${q}</option>`).join('');
      document.getElementById('hist-from').innerHTML = qs; document.getElementById('hist-to').innerHTML = qs;
      document.getElementById('hist-from').value = 'Q1FY26'; document.getElementById('hist-to').value = 'Q2FY26';
    }
    await this.renderHistorical();
    this.renderDecomposition();
  },
  async renderHistorical() {
    const id = document.getElementById('hist-metric').value, seg = document.getElementById('hist-seg').value;
    const d = await this.get(`/historical/series/${encodeURIComponent(id)}${seg ? '?segment=' + encodeURIComponent(seg) : ''}`);
    if (d.__error) { document.getElementById('hist-notes').innerHTML = this.errorBox(d); return; }
    const c = d.contract;
    document.getElementById('hist-title').textContent = `${c.metric_name} — ${c.unit}${c.denominator ? ' (denominator: ' + c.denominator + ')' : ''}`;
    document.getElementById('hist-tbody').innerHTML = d.points.map(p => `<tr><td>${p.quarter}</td><td class="numeric num">${this.fmt(p.value)}</td><td>${this.statusBadge(p.evidence_class)}</td><td>${p.source_page_id ? this.pageLink(p.source_page_id) : (p.inputs ? 'derived from ' + p.inputs.map(i => this.esc(i.contract_id)).join(' and ') : '—')}</td></tr>`).join('');
    document.getElementById('hist-notes').innerHTML = `Basis: ${this.esc(c.reporting_basis)}${c.formula ? ' · formula ' + this.esc(c.formula) : ''}. Gaps are not joined.
      ${d.break_markers.length ? 'Structural breaks: ' + d.break_markers.map(b => `${this.esc(b.effective_period)} ${this.esc(b.break_id)} (${this.esc(b.materiality)})`).join('; ') : 'No verified structural break on this metric.'}`;
    const canvas = document.getElementById('histChart');
    if (this.cache.histChart) this.cache.histChart.destroy();
    const breakQs = new Set(d.break_markers.map(b => b.effective_period));
    this.cache.histChart = new Chart(canvas, {
      type: 'line',
      data: { labels: d.points.map(p => p.quarter), datasets: [{ label: `${c.metric_name} (${c.unit})`, data: d.points.map(p => p.value), spanGaps: false,
        borderColor: '#2563EB', backgroundColor: '#2563EB',
        pointRadius: d.points.map(p => breakQs.has(p.quarter) ? 7 : 3), pointStyle: d.points.map(p => breakQs.has(p.quarter) ? 'triangle' : 'circle'),
        segment: { borderDash: ctx => breakQs.has(d.points[ctx.p1DataIndex].quarter) ? [4, 4] : undefined } }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { afterLabel: ctx => breakQs.has(d.points[ctx.dataIndex].quarter) ? 'Structural break effective this quarter' : '' } } } }
    });
  },
  async runVariance() {
    const id = document.getElementById('hist-metric').value, seg = document.getElementById('hist-seg').value;
    const f = document.getElementById('hist-from').value, t = document.getElementById('hist-to').value;
    const v = await this.get(`/historical/variance/${encodeURIComponent(id)}?from_q=${f}&to_q=${t}${seg ? '&segment=' + encodeURIComponent(seg) : ''}`);
    const el = document.getElementById('hist-variance');
    if (v.__error) { el.innerHTML = this.errorBox(v); return; }
    el.innerHTML = `<div>${this.statusBadge(v.status)}</div>
      <div>${this.esc(v.from)}: ${this.fmt(v.from_value)} → ${this.esc(v.to)}: ${this.fmt(v.to_value)} ${this.esc(v.unit)}</div>
      ${v.change ? `<div>Change: ${this.fmt(v.change.absolute)} ${this.esc(v.change.unit)}${v.change.percent !== null ? ' (' + this.fmt(v.change.percent) + '%)' : ''}${v.change.bps !== null ? ' = ' + this.fmt(v.change.bps, 1) + ' bps' : ''}</div>`
        : '<div>No change is calculated for this pair.</div>'}
      ${v.breaks_crossed.length ? `<div>Crosses: ${v.breaks_crossed.map(b => this.esc(b.break_id) + ' — ' + this.esc(b.restriction)).join('<br>')}</div>` : ''}
      <div style="color:var(--text-secondary)">${this.esc(v.note)}</div>
      <div style="margin-top:0.4rem;">Inputs: ${(v.inputs || []).map(i => i ? `${this.esc(i.quarter)} ${this.fmt(i.value)} (${i.source_page_id ? this.pageLink(i.source_page_id) : this.esc(i.evidence_class)})` : 'missing').join(' · ')}</div>`;
  },
  async renderDecomposition() {
    const q = this.cache.quarters || [];
    const d = await this.get(`/historical/decomposition?company=SWIGGY&segment=SWIGGY_QUICK_COMMERCE&from_q=${q[q.length - 2]}&to_q=${q[q.length - 1]}`);
    const el = document.getElementById('hist-decomp');
    if (d.__error) { el.innerHTML = this.errorBox(d); return; }
    el.innerHTML = d.status !== 'COMPUTED' ? this.esc(d.reason || d.status) : `
      ${this.esc(d.from)} → ${this.esc(d.to)}: total GOV change ₹${this.fmt(d.total_change_cr)} Cr = volume effect ₹${this.fmt(d.volume_effect_cr)} Cr + value-per-order effect ₹${this.fmt(d.price_effect_cr)} Cr + interaction ₹${this.fmt(d.interaction_cr)} Cr
      (${d.reconciles ? 'reconciles exactly' : 'does not reconcile'}). GOV per order ₹${this.fmt(d.gov_per_order_from)} → ₹${this.fmt(d.gov_per_order_to)}.<br>
      <span style="color:var(--text-secondary)">${this.esc(d.identity)} · ${this.esc(d.P)} · ${this.esc(d.interpretation)} Inputs: ${d.inputs.map(i => this.pageLink(i.source_page_id)).join(', ')}.</span>`;
  },

  // ---------------------------------------------------------------- Phase 17
  async renderCommitments() {
    const s = await this.get('/commitments/summary');
    const se = document.getElementById('cmt-summary');
    if (se) se.innerHTML = s.__error ? this.errorBox(s) : ['ETERNAL', 'SWIGGY'].map(c => `<div><strong>${c}:</strong> ${this.esc(s[c].statement)}
      <span style="color:var(--text-secondary)">(${Object.entries(s[c].counts).filter(([, n]) => n).map(([k, n]) => `${n} ${k.replace(/_/g, ' ').toLowerCase()}`).join(', ')})</span></div>`).join('')
      + `<div style="color:var(--text-secondary); margin-top:0.3rem;">${this.esc(s.scope_note)} ${s.legacy_unverified_records} earlier tracker records are kept for audit but not evaluated (their wording was not found on the cited pages).</div>`;
    const p = new URLSearchParams();
    for (const [k, id] of [['company', 'cmt-company'], ['status', 'cmt-status'], ['commitment_type', 'cmt-type'], ['search', 'cmt-search']]) { const v = document.getElementById(id).value; if (v) p.set(k, v); }
    if (document.getElementById('cmt-legacy').checked) p.set('include_legacy', 'true');
    const rows = await this.get('/commitments?' + p.toString());
    const el = document.getElementById('cmt-list');
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    el.innerHTML = rows.length ? rows.map(c => `
      <div style="border-bottom:1px solid var(--border-color); padding:0.55rem 0;">
        ${this.statusBadge(c.evaluation_status)} ${this.statusBadge(c.verification_status)} <strong>${this.esc(c.commitment_title)}</strong>
        <span style="color:var(--text-secondary)">· ${this.esc(c.company_id)} · ${this.esc(c.business_segment || '')} · ${this.esc(c.commitment_type)}</span><br>
        “${this.esc(c.original_statement)}” — ${c.source_pdf_url ? `<a href="${c.source_pdf_url}" target="_blank" rel="noopener">${this.esc(c.source_page_id)}</a>` : this.esc(c.source_document_name || 'source not in archive')}
        (announced ${this.esc(c.announcement_period || '?')})<br>
        Target: ${c.target_value !== null ? this.fmt(c.target_value) : 'no numeric target'} ${this.esc(c.target_unit || '')} · deadline ${this.esc(c.target_deadline || 'none stated')} · metric ${this.esc(c.target_contract_id || c.target_metric || '—')}<br>
        Result: ${this.esc(c.actual_result || 'not available')} ${c.actual_source_page_id ? '(' + this.pageLink(c.actual_source_page_id) + ')' : ''}<br>
        <span style="color:var(--text-secondary)">Method: ${this.esc(c.evaluation_method)} ${this.esc(c.evaluation_notes || '')}</span>
      </div>`).join('') : 'No commitments match these filters.';
  },
};

// Route the new and extended workspaces through the existing navigation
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
