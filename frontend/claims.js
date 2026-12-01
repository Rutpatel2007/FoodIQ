/*
 * FoodIQ Published Claim Audit workspace (Phase 18).
 * Displays backend results only: every recalculation, comparability verdict and proposed verdict comes from
 * /api/v1/claims. The browser computes nothing financial. Final verdicts are set only by a named reviewer.
 */
Object.assign(research, {
  canRole(role) {
    const order = ['viewer', 'analyst', 'reviewer', 'admin'];
    const u = window.foodiqAuth && window.foodiqAuth.user;
    return !!u && order.indexOf(u.role) >= order.indexOf(role);
  },
  claimVerdictBadge(v, final) {
    if (!v) return '<span class="badge badge-level-3">not evaluated</span>';
    const cls = { CORRECT: 'badge-level-1', CORRECT_WITH_QUALIFICATION: 'badge-level-2', MISLEADING: 'badge-level-3', UNSUPPORTED: 'badge-level-3',
                  INCORRECT: 'badge-level-4', INCOMPARABLE: 'badge-level-4' }[v] || 'badge-level-3';
    return `<span class="badge ${cls}" title="${final ? 'Final (reviewed)' : 'Proposed by the engine; not final'}">${final ? '' : 'proposed: '}${this.esc(v.replace(/_/g, ' '))}</span>`;
  },
  outcomeBadge(o) {
    const cls = { PASS: 'badge-level-1', QUALIFIED: 'badge-level-2', MISLEADING: 'badge-level-3', UNSUPPORTED: 'badge-level-3', INCORRECT: 'badge-level-4', INCOMPARABLE: 'badge-level-4' }[o] || 'badge-level-3';
    return `<span class="badge ${cls}">${this.esc(o)}</span>`;
  },

  async renderClaims() {
    const s = await this.get('/claims/summary');
    const se = document.getElementById('claims-summary');
    if (se) se.innerHTML = s.__error ? this.errorBox(s) : `
      <div style="display:flex; flex-wrap:wrap; gap:1.2rem; align-items:baseline;">
        <span><strong>${s.total_claims}</strong> claims in the register</span>
        <span><strong>${s.reviewed}</strong> of ${s.total_claims} reviewed</span>
        <span><strong>${s.awaiting_review}</strong> awaiting review</span>
        <span><strong>${s.needs_evidence}</strong> need evidence</span>
      </div>
      <div style="margin-top:0.5rem;">Final verdicts (of ${s.final_denominator} reviewed): ${Object.entries(s.final_verdicts).map(([k, v]) => `${this.esc(k.replace(/_/g, ' ').toLowerCase())} <strong>${v}</strong>`).join(' · ')}</div>
      <div style="margin-top:0.25rem; color:var(--text-secondary)">Proposed by the engine (of ${s.proposed_denominator}): ${Object.entries(s.proposed_verdicts).map(([k, v]) => `${this.esc(k.replace(/_/g, ' ').toLowerCase())} ${v}`).join(' · ')}</div>
      <div style="margin-top:0.25rem; font-size:0.75rem; color:var(--text-muted)">${this.esc(s.sample_note)} Sources: ${Object.entries(s.by_source_type).map(([k, v]) => `${this.esc(k.replace(/_/g, ' ').toLowerCase())} ${v}`).join(', ')}.</div>`;
    const qs = new URLSearchParams();
    const val = id => (document.getElementById(id) || {}).value || '';
    [['search', 'claims-search'], ['company', 'claims-company'], ['claim_type', 'claims-type'], ['verdict', 'claims-verdict'], ['status', 'claims-status'],
     ['date_from', 'claims-from'], ['date_to', 'claims-to']].forEach(([k, id]) => { if (val(id)) qs.set(k, val(id)); });
    const rows = await this.get('/claims?' + qs.toString());
    const el = document.getElementById('claims-list');
    if (!el) return;
    if (rows.__error) { el.innerHTML = this.errorBox(rows); return; }
    el.innerHTML = rows.length ? `<div style="color:var(--text-secondary); margin-bottom:0.4rem;">${rows.length} claim(s)</div>` + rows.map(c => `
      <div style="padding:0.5rem 0.4rem; border-bottom:1px solid var(--border-color); cursor:pointer;" onclick="research.showClaim('${this.esc(c.claim_id)}')">
        <div style="display:flex; justify-content:space-between; gap:0.5rem;"><span style="font-size:0.72rem; color:var(--text-muted)">${this.esc(c.claim_id)} · ${this.esc(c.company)} · ${this.esc(c.claim_type)} · ${this.esc(c.publication_date || 'date n/a')}</span>
        <span>${c.reviewer_status === 'REVIEWED' ? this.claimVerdictBadge(c.final_verdict, true) : this.claimVerdictBadge(c.proposed_verdict, false)}</span></div>
        <div>“${this.esc(c.claim_text.length > 170 ? c.claim_text.slice(0, 170) + '…' : c.claim_text)}”</div>
        <div style="font-size:0.72rem; color:var(--text-secondary)">${this.esc(c.claim_source)} · ${this.esc(c.reviewer_status.replace(/_/g, ' ').toLowerCase())}</div>
      </div>`).join('') : 'No claims match these filters.';
  },

  checkInputs(r) {
    const ins = (r.inputs || []).filter(x => x && typeof x === 'object');
    if (!ins.length) return '';
    return '<div style="margin-top:0.2rem;">' + ins.map(i => `<span style="margin-right:0.8rem; white-space:nowrap;">${this.esc(i.contract_id)} ${this.esc(i.period || '')}${i.segment ? ' (' + this.esc(i.segment) + ')' : ''}: <strong>${this.fmt(i.value, 4)}</strong> ${this.esc(i.unit || '')} · ${i.source_page_id ? this.pageLink(i.source_page_id) : this.esc(i.status)}</span>`).join('') + '</div>';
  },

  checkRow(r) {
    let extra = this.checkInputs(r);
    if (r.computed_range) extra += `<div style="color:var(--text-secondary)">Recomputed ${this.fmt(r.computed, 4)} (range allowing input rounding ${this.fmt(r.computed_range[0], 4)} to ${this.fmt(r.computed_range[1], 4)})${r.breaks_crossed && r.breaks_crossed.length ? ' · breaks crossed: ' + r.breaks_crossed.map(b => this.esc(b)).join(', ') : ''}</div>`;
    if (r.comparability_verdict) {
      extra += `<div style="margin-top:0.25rem;">Comparability engine: ${this.verdictBadge(r.comparability_verdict)} <span style="font-size:0.72rem;color:var(--text-muted)">${this.esc(r.evaluation_id || '')}</span></div>`;
      if (r.metric_a) extra += `<div>A: ${this.esc(r.metric_a.contract_id)} ${this.esc(r.metric_a.period)} = ${this.fmt(r.metric_a.value, 4)} ${this.esc(r.metric_a.unit)} (${this.pageLink(r.metric_a.source_page_id)}) · B: ${this.esc(r.metric_b.contract_id)} ${this.esc(r.metric_b.period)} = ${this.fmt(r.metric_b.value, 4)} ${this.esc(r.metric_b.unit)} (${this.pageLink(r.metric_b.source_page_id)})</div>`;
      if (r.adjustment) extra += `<div>Adjustment: ${this.esc(r.adjustment.name)} → ${r.adjustment.applies ? this.fmt(r.adjustment.adjusted_value, 2) + '%' : 'not applicable for this period'}</div>`;
      if (r.allowed) extra += `<div style="color:var(--text-secondary)">Allowed: ${this.esc(r.allowed)} Prohibited: ${this.esc(r.prohibited)}</div>`;
    }
    if (r.evidence) extra += r.evidence.map(e => `<div>${e.located ? '✓' : '✗'} ${this.pageLink(e.page_id)} — “${this.esc(e.excerpt)}”</div>`).join('');
    if (r.explanation_source) extra += `<div>${r.management_stated ? '✓ located' : '✗ not located'}: ${this.pageLink(r.explanation_source.page_id)} — “${this.esc(r.explanation_source.excerpt)}” · driver data disclosed: ${r.driver_data_disclosed ? 'yes' : 'no'}</div>`;
    if (r.supporting_checks) extra += r.supporting_checks.map(s => `<div style="margin-left:1rem;">${this.outcomeBadge(s.outcome)} ${this.esc(s.label || s.type)}: ${this.esc(s.detail)}${this.checkInputs(s)}</div>`).join('');
    return `<tr><td style="vertical-align:top; white-space:nowrap;">${this.outcomeBadge(r.outcome)}</td>
      <td style="vertical-align:top;"><strong>${this.esc(r.label || r.type)}</strong> <span style="font-size:0.7rem;color:var(--text-muted)">${this.esc(r.type)}</span><br>${this.esc(r.detail)}${extra}</td></tr>`;
  },

  async showClaim(id) {
    const el = document.getElementById('claims-detail');
    el.innerHTML = 'Loading…';
    const c = await this.get('/claims/' + encodeURIComponent(id));
    if (c.__error) { el.innerHTML = this.errorBox(c); return; }
    const ev = c.evaluation_json || {};
    const reviewed = c.reviewer_status === 'REVIEWED';
    const srcLink = c.claim_source_ref && /-P\d+$/.test(c.claim_source_ref) ? this.pageLink(c.claim_source_ref) : this.esc(c.claim_source_ref || '');
    el.innerHTML = `
      <div style="font-size:0.72rem; color:var(--text-muted)">${this.esc(c.claim_id)} · ${this.esc(c.claim_type)} · ${this.esc(c.company)}${c.segment ? ' · ' + this.esc(c.segment) : ''} · period ${this.esc(c.reporting_period || 'not stated')}</div>
      <blockquote style="margin:0.5rem 0; padding:0.5rem 0.8rem; border-left:3px solid var(--color-primary); background:var(--bg-hover, rgba(0,0,0,0.03));">${this.esc(c.claim_text)}</blockquote>
      <div>Source: ${this.esc(c.claim_source)} · ${srcLink} · ${this.esc(c.claim_author || 'author n/a')} · published ${this.esc(c.publication_date || 'n/a')}</div>
      <div style="margin-top:0.6rem; display:flex; gap:1rem; flex-wrap:wrap; align-items:center;">
        <span>Engine proposal: ${this.claimVerdictBadge(c.proposed_verdict, false)}</span>
        <span>Final: ${reviewed ? this.claimVerdictBadge(c.final_verdict, true) : '<span style="color:var(--text-secondary)">not yet reviewed</span>'}</span>
        <span>Status: <strong>${this.esc(c.reviewer_status.replace(/_/g, ' ').toLowerCase())}</strong></span>
        <button class="btn-secondary-action" style="width:auto;" onclick="research.reevaluateClaim('${this.esc(c.claim_id)}')">Re-run checks</button>
      </div>
      <div style="margin-top:0.4rem;">${this.esc(c.proposed_rationale || '')}</div>
      ${c.metric ? `<div style="margin-top:0.4rem;">Metric contracts: ${this.esc(c.metric)}${c.expected_definition ? ' · expected definition: ' + this.esc(c.expected_definition) : ''}</div>` : ''}
      ${c.evaluation_method ? `<div>Method: ${this.esc(c.evaluation_method)}</div>` : ''}
      ${c.limitations ? `<div style="color:var(--color-warning)">Limitations: ${this.esc(c.limitations)}</div>` : ''}
      ${c.correction ? `<div><strong>Correction / qualification:</strong> ${this.esc(c.correction)}</div>` : ''}
      <h4 style="margin:0.8rem 0 0.3rem;">Checks (${(ev.checks || []).length}) · engine ${this.esc(ev.engine_version || '')} · ${this.esc(ev.evaluated_at || '')}</h4>
      <table class="data-table" style="width:100%; font-size:0.8rem;"><tbody>${(ev.checks || []).map(r => this.checkRow(r)).join('') || '<tr><td>No structured checks yet.</td></tr>'}</tbody></table>
      <h4 style="margin:0.8rem 0 0.3rem;">Review</h4>
      ${this.canRole('reviewer') ? '' : '<div style="color:var(--text-secondary)">Reviewing needs the reviewer role; your account can read the audit only.</div><div style="display:none">'}
      <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:0.4rem;">
        <span style="align-self:center;">Reviewer: <strong>${this.esc((window.foodiqAuth && foodiqAuth.user && foodiqAuth.user.display_name) || '')}</strong></span>
        <select id="rv-action" class="form-input" onchange="document.getElementById('rv-verdict').style.display=this.value==='OVERRIDE'?'':'none'">
          <option value="APPROVE">Approve the proposed verdict</option><option value="OVERRIDE">Override the verdict</option>
          <option value="RETURN_FOR_EVIDENCE">Return for evidence</option><option value="REOPEN">Reopen</option></select>
        <select id="rv-verdict" class="form-input" style="display:none;">${['CORRECT', 'CORRECT_WITH_QUALIFICATION', 'MISLEADING', 'INCORRECT', 'INCOMPARABLE', 'UNSUPPORTED'].map(v => `<option>${v}</option>`).join('')}</select>
      </div>
      <textarea id="rv-reason" class="form-input" rows="2" style="width:100%; margin-top:0.4rem;" placeholder="Reason (required to override or return for evidence)"></textarea>
      <textarea id="rv-correction" class="form-input" rows="2" style="width:100%; margin-top:0.3rem;" placeholder="Correction or qualification to publish with the verdict (optional)"></textarea>
      <button class="btn-primary-action" style="width:auto; margin-top:0.3rem;" onclick="research.submitReview('${this.esc(c.claim_id)}')">Record review</button>
      <span id="rv-msg" style="margin-left:0.6rem;"></span>${this.canRole('reviewer') ? '' : '</div>'}
      <h4 style="margin:0.8rem 0 0.3rem;">History (append-only)</h4>
      <table class="data-table" style="width:100%; font-size:0.76rem;"><thead><tr><th>When (UTC)</th><th>Actor</th><th>Action</th><th>Status</th><th>Proposed → final</th><th>Reason / change</th></tr></thead><tbody>
      ${(c.history || []).map(h => `<tr><td>${this.esc(h.created_at)}</td><td>${this.esc(h.actor)} <span style="color:var(--text-muted)">(${this.esc(h.actor_type)})</span></td><td>${this.esc(h.action)}</td>
        <td>${this.esc(h.previous_status || '—')} → ${this.esc(h.new_status || '—')}</td><td>${this.esc(h.proposed_verdict || '—')} → ${this.esc(h.final_verdict || '—')}</td>
        <td>${this.esc(h.changes || '')} ${this.esc(h.reason || '')}</td></tr>`).join('')}</tbody></table>`;
  },

  async reevaluateClaim(id) {
    const r = await this.post('/claims/' + encodeURIComponent(id) + '/evaluate', {});
    if (r.__error) { document.getElementById('claims-detail').insertAdjacentHTML('afterbegin', this.errorBox(r)); return; }
    await this.showClaim(id); this.renderClaims();
  },

  async submitReview(id) {
    const body = { action: document.getElementById('rv-action').value,
                   reason: document.getElementById('rv-reason').value.trim() || null, correction: document.getElementById('rv-correction').value.trim() || null };
    if (body.action === 'OVERRIDE') body.final_verdict = document.getElementById('rv-verdict').value;
    const r = await this.post('/claims/' + encodeURIComponent(id) + '/review', body);
    if (r.__error) { document.getElementById('rv-msg').innerHTML = `<span style="color:var(--color-negative)">${this.esc(r.__error.replace(/^Error: /, ''))}</span>`; return; }
    await this.showClaim(id); this.renderClaims();
  },

  toggleClaimForm() {
    const card = document.getElementById('claims-form-card');
    const open = card.style.display === 'none';
    card.style.display = open ? '' : 'none';
    if (!open) return;
    document.getElementById('claims-form').innerHTML = `
      <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:0.4rem;">

        <input id="cf-source" class="form-input" placeholder="Publication / source (required)">
        <input id="cf-author" class="form-input" placeholder="Author or publisher">
        <input id="cf-date" class="form-input" type="date" title="Publication date">
        <select id="cf-srctype" class="form-input"><option value="THIRD_PARTY">Third-party publication</option><option value="COMPANY_DISCLOSURE">Company disclosure</option><option value="ANALYST_ENTRY">Analyst note</option></select>
        <select id="cf-company" class="form-input"><option>ETERNAL</option><option>SWIGGY</option><option value="BOTH">Both (comparison)</option></select>
        <select id="cf-type" class="form-input"><option>NUMERICAL</option><option>COMPARATIVE</option><option>CAUSAL</option><option>ACCOUNTING</option><option>QUALITATIVE</option></select>
        <input id="cf-period" class="form-input" placeholder="Reporting period, e.g. Q2FY27">
        <input id="cf-ref" class="form-input" placeholder="URL or page reference">
      </div>
      <textarea id="cf-text" class="form-input" rows="3" style="width:100%; margin-top:0.4rem;" placeholder="Exact claim wording, copied without changes (required)"></textarea>
      <details style="margin-top:0.3rem;"><summary>Structured checks (optional; without them the claim is recorded as unsupported until checks are added)</summary>
        <div style="color:var(--text-secondary); margin:0.3rem 0;">JSON list. Example: [{"type":"value","contract":"SWIGGY.QC.GOV","period":"Q2FY27","claimed":9230},
        {"type":"change","contract":"SWIGGY.QC.GOV","from":"Q2FY26","to":"Q2FY27","measure":"percent","claimed":31.4}]. Comparisons use "comparison" with contract_a/contract_b and periods; they always go through the comparability engine.</div>
        <textarea id="cf-checks" class="form-input" rows="4" style="width:100%; font-family:monospace;"></textarea></details>
      <button class="btn-primary-action" style="width:auto; margin-top:0.3rem;" onclick="research.submitClaim()">Record claim and run checks</button>
      <span id="cf-msg" style="margin-left:0.6rem;"></span>`;
  },

  async submitClaim() {
    const v = id => document.getElementById(id).value.trim();
    let checks = null;
    if (v('cf-checks')) {
      try { checks = JSON.parse(v('cf-checks')); } catch (e) { document.getElementById('cf-msg').innerHTML = '<span style="color:var(--color-negative)">Checks are not valid JSON.</span>'; return; }
    }
    const body = { claim_text: document.getElementById('cf-text').value, claim_source: v('cf-source'),
                   claim_source_type: v('cf-srctype'), claim_author: v('cf-author') || null, publication_date: v('cf-date') || null,
                   company: v('cf-company'), claim_type: v('cf-type'), reporting_period: v('cf-period') || null, claim_source_ref: v('cf-ref') || null,
                   checks_json: checks };
    const r = await this.post('/claims', body);
    if (r.__error) { document.getElementById('cf-msg').innerHTML = `<span style="color:var(--color-negative)">${this.esc(r.__error.replace(/^Error: /, ''))}</span>`; return; }
    document.getElementById('claims-form-card').style.display = 'none';
    await this.renderClaims(); this.showClaim(r.claim_id);
  },
});

(function () {
  const prev = FoodIQApp.prototype.renderCurrentWorkspace;
  FoodIQApp.prototype.renderCurrentWorkspace = function (paneId) {
    if (paneId === 'tab-claims') return research.renderClaims();
    return prev.call(this, paneId);
  };
})();
