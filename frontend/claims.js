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
    if (!v) return UI.status('NOT_EVALUATED', 'Not evaluated');
    const label = UI.humanize(v);
    return final
      ? `<span class="status s-${UI.toneOf(v)} strong" title="Final verdict recorded by a reviewer">${UI.esc(label)}</span>`
      : `<span class="status s-hollow" title="Proposed by the engine; not a final verdict">Proposed: ${UI.esc(label)}</span>`;
  },
  outcomeBadge(o) { return UI.status(o); },

  async renderClaims() {
    const se = document.getElementById('claims-summary');
    const el = document.getElementById('claims-list');
    if (!el) return;
    if (!el.innerHTML.trim()) el.innerHTML = `<li>${UI.loading(5)}</li>`;
    const qs = new URLSearchParams();
    const val = id => (document.getElementById(id) || {}).value || '';
    [['search', 'claims-search'], ['company', 'claims-company'], ['claim_type', 'claims-type'], ['verdict', 'claims-verdict'], ['status', 'claims-status'],
     ['date_from', 'claims-from'], ['date_to', 'claims-to']].forEach(([k, id]) => { if (val(id)) qs.set(k, val(id)); });
    const [s, rows] = await Promise.all([this.get('/claims/summary'), this.get('/claims?' + qs.toString())]);

    if (se) se.innerHTML = s.__error ? this.errorBox(s) : `
      <div class="stat-strip">
        <div class="stat"><div class="stat-label">Claims in register</div><div class="stat-value">${UI.num(s.total_claims, 0)}</div></div>
        <div class="stat"><div class="stat-label">Reviewed by a person</div><div class="stat-value">${UI.num(s.reviewed, 0)} <span class="small muted">of ${UI.num(s.total_claims, 0)}</span></div></div>
        <div class="stat"><div class="stat-label">Awaiting review</div><div class="stat-value">${UI.num(s.awaiting_review, 0)}</div></div>
        <div class="stat"><div class="stat-label">Need evidence</div><div class="stat-value">${UI.num(s.needs_evidence, 0)}</div></div>
        <div class="stat" style="flex:2 1 300px"><div class="stat-label">Engine proposals (of ${UI.num(s.proposed_denominator, 0)}), not final</div>
          <div class="stat-note" style="margin-top:6px; display:flex; flex-wrap:wrap; gap:4px 12px;">${Object.entries(s.proposed_verdicts).map(([k, v]) => `<span>${UI.esc(UI.humanize(k))} <strong class="num" style="color:var(--text-1)">${v}</strong></span>`).join('')}</div></div>
      </div>
      <div class="note" style="margin:calc(-1 * var(--s2)) 0 var(--s4)">${UI.icon('info')}<span>Final verdicts (of ${UI.num(s.final_denominator, 0)} reviewed): ${Object.entries(s.final_verdicts).map(([k, v]) => `${UI.esc(UI.humanize(k).toLowerCase())} ${v}`).join(' · ')}. ${UI.esc(s.sample_note)} Sources: ${Object.entries(s.by_source_type).map(([k, v]) => `${UI.esc(UI.humanize(k).toLowerCase())} ${v}`).join(', ')}.</span></div>`;

    if (rows.__error) { el.innerHTML = `<li>${this.errorBox(rows)}</li>`; return; }
    const cnt = document.getElementById('claims-count');
    if (cnt) cnt.textContent = `${rows.length} shown`;
    el.innerHTML = rows.length ? rows.map(c => `
      <li class="clickable ${c.claim_id === this.cache.selectedClaim ? 'selected' : ''}" data-id="${UI.esc(c.claim_id)}" onclick="research.showClaim('${UI.esc(c.claim_id)}')" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
        <div class="item-meta"><span class="mono">${UI.esc(c.claim_id)}</span><span>${UI.esc(UI.humanize(c.company))}</span><span>${UI.esc(UI.humanize(c.claim_type))}</span><span>${UI.esc(c.publication_date || 'date n/a')}</span>
          <span style="margin-left:auto">${c.reviewer_status === 'REVIEWED' ? this.claimVerdictBadge(c.final_verdict, true) : this.claimVerdictBadge(c.proposed_verdict, false)}</span></div>
        <div class="item-text">${UI.esc(c.claim_text.length > 180 ? c.claim_text.slice(0, 180) + '…' : c.claim_text)}</div>
        <div class="item-foot"><span>${UI.esc(c.claim_source)}</span>${UI.status(c.reviewer_status)}</div>
      </li>`).join('') : `<li>${UI.empty('No claims match these filters')}</li>`;
  },

  checkInputs(r) {
    const ins = (r.inputs || []).filter(x => x && typeof x === 'object');
    if (!ins.length) return '';
    return '<div class="item-foot">' + ins.map(i => `<span class="nowrap"><span class="mono">${UI.esc(i.contract_id)}</span> ${UI.esc(UI.quarter(i.period || ''))}${i.segment ? ' (' + UI.esc(this.segLabel(i.segment)) + ')' : ''}: <strong class="num" style="color:var(--text-1)">${this.fmt(i.value, 4)}</strong> ${UI.esc(i.unit || '')} ${i.source_page_id ? this.pageLink(i.source_page_id) : UI.status(i.status)}</span>`).join('') + '</div>';
  },

  checkRow(r) {
    let extra = this.checkInputs(r);
    if (r.computed_range) extra += `<div class="small secondary" style="margin-top:4px">Recomputed <span class="num">${this.fmt(r.computed, 4)}</span> (range allowing input rounding ${this.fmt(r.computed_range[0], 4)} to ${this.fmt(r.computed_range[1], 4)})${r.breaks_crossed && r.breaks_crossed.length ? ' · breaks crossed: ' + r.breaks_crossed.map(b => UI.esc(b)).join(', ') : ''}</div>`;
    if (r.comparability_verdict) {
      extra += `<div style="margin-top:6px">Comparability engine: ${this.verdictBadge(r.comparability_verdict)} <span class="cell-id">${UI.esc(r.evaluation_id || '')}</span></div>`;
      if (r.metric_a) extra += `<div class="small" style="margin-top:2px">A: <span class="mono">${UI.esc(r.metric_a.contract_id)}</span> ${UI.esc(UI.quarter(r.metric_a.period))} = ${this.fmt(r.metric_a.value, 4)} ${UI.esc(r.metric_a.unit)} ${this.pageLink(r.metric_a.source_page_id)} · B: <span class="mono">${UI.esc(r.metric_b.contract_id)}</span> ${UI.esc(UI.quarter(r.metric_b.period))} = ${this.fmt(r.metric_b.value, 4)} ${UI.esc(r.metric_b.unit)} ${this.pageLink(r.metric_b.source_page_id)}</div>`;
      if (r.adjustment) extra += `<div class="small">Adjustment: ${UI.esc(r.adjustment.name)} → ${r.adjustment.applies ? this.fmt(r.adjustment.adjusted_value, 2) + '%' : 'not applicable for this period'}</div>`;
      if (r.allowed) extra += `<div class="small secondary">Allowed: ${UI.esc(r.allowed)} Prohibited: ${UI.esc(r.prohibited)}</div>`;
    }
    if (r.evidence) extra += r.evidence.map(e => `<div class="small" style="margin-top:4px">${e.located ? UI.status('VERIFIED', 'Located') : UI.status('UNVERIFIED', 'Not located')} ${this.pageLink(e.page_id)} <span class="secondary">“${UI.esc(e.excerpt)}”</span></div>`).join('');
    if (r.explanation_source) extra += `<div class="small" style="margin-top:4px">${r.management_stated ? UI.status('VERIFIED', 'Located') : UI.status('UNVERIFIED', 'Not located')} ${this.pageLink(r.explanation_source.page_id)} <span class="secondary">“${UI.esc(r.explanation_source.excerpt)}”</span> · driver data disclosed: ${r.driver_data_disclosed ? 'yes' : 'no'}</div>`;
    if (r.supporting_checks) extra += r.supporting_checks.map(s => `<div style="margin:6px 0 0 var(--s4); padding-left:var(--s3); border-left:2px solid var(--divider);">${this.outcomeBadge(s.outcome)} <strong class="small">${UI.esc(s.label || s.type)}</strong> <span class="small secondary">${UI.esc(s.detail)}</span>${this.checkInputs(s)}</div>`).join('');
    return `<tr><td class="nowrap">${this.outcomeBadge(r.outcome)}</td>
      <td class="wrap"><strong>${UI.esc(r.label || r.type)}</strong> <span class="cell-id">${UI.esc(r.type)}</span><div class="small">${UI.esc(r.detail)}</div>${extra}</td></tr>`;
  },

  async showClaim(id) {
    this.cache.selectedClaim = id;
    document.querySelectorAll('#claims-list > li').forEach(li => li.classList.toggle('selected', li.dataset.id === id));
    const el = document.getElementById('claims-detail');
    el.innerHTML = UI.loading(6);
    const c = await this.get('/claims/' + encodeURIComponent(id));
    if (c.__error) { el.innerHTML = this.errorBox(c); return; }
    const ev = c.evaluation_json || {};
    const reviewed = c.reviewer_status === 'REVIEWED';
    const srcLink = c.claim_source_ref && /-P\d+$/.test(c.claim_source_ref) ? this.pageLink(c.claim_source_ref) : UI.esc(c.claim_source_ref || '');
    const canReview = this.canRole('reviewer');
    el.innerHTML = `
      <div class="detail-meta"><span class="mono">${UI.esc(c.claim_id)}</span><span>${UI.esc(UI.humanize(c.claim_type))}</span><span>${UI.esc(UI.humanize(c.company))}${c.segment ? ' · ' + UI.esc(this.segLabel(c.segment)) : ''}</span><span>Period ${UI.esc(UI.quarter(c.reporting_period) || 'not stated')}</span></div>
      <blockquote class="quote" style="margin-top:var(--s3)">${UI.esc(c.claim_text)}</blockquote>
      <div class="quote-src">${UI.esc(c.claim_source)} ${srcLink ? '· ' + srcLink : ''} · ${UI.esc(c.claim_author || 'author n/a')} · published ${UI.esc(c.publication_date || 'n/a')}</div>

      <div class="grid" style="margin-top:var(--s4); gap:var(--s3)">
        <div class="span-6" style="padding:var(--s3); border:1px dashed var(--border-strong); border-radius:var(--r-sm);">
          <div class="field-label">Engine proposal · automated</div>
          <div style="margin-top:6px">${this.claimVerdictBadge(c.proposed_verdict, false)}</div>
          <div class="small secondary" style="margin-top:6px">${UI.esc(c.proposed_rationale || '')}</div>
        </div>
        <div class="span-6" style="padding:var(--s3); border:1px solid var(--border); border-radius:var(--r-sm); background:${reviewed ? 'var(--surface)' : 'var(--surface-sunken)'};">
          <div class="field-label">Human review</div>
          <div style="margin-top:6px">${reviewed ? this.claimVerdictBadge(c.final_verdict, true) : '<span class="status s-hollow">No final verdict: not yet reviewed</span>'}</div>
          <div class="small secondary" style="margin-top:6px">Status: ${UI.esc(UI.humanize(c.reviewer_status))}</div>
        </div>
      </div>

      ${c.metric || c.evaluation_method ? `<dl class="kv-grid" style="margin-top:var(--s4)">
        ${c.metric ? `<dt>Metric contracts</dt><dd class="mono small">${UI.esc(c.metric)}</dd>` : ''}
        ${c.expected_definition ? `<dt>Expected definition</dt><dd>${UI.esc(c.expected_definition)}</dd>` : ''}
        ${c.evaluation_method ? `<dt>Method</dt><dd>${UI.esc(c.evaluation_method)}</dd>` : ''}
      </dl>` : ''}
      ${c.limitations ? `<div class="note warn" style="margin-top:var(--s3)">${UI.icon('alert')}<span><strong>Limitations.</strong> ${UI.esc(c.limitations)}</span></div>` : ''}
      ${c.correction ? `<div class="note" style="margin-top:var(--s3)">${UI.icon('info')}<span><strong>Correction or qualification.</strong> ${UI.esc(c.correction)}</span></div>` : ''}

      <div class="section-title" style="display:flex; align-items:center; justify-content:space-between;">
        <span>Checks (${(ev.checks || []).length}) · engine ${UI.esc(ev.engine_version || '')} · ${UI.esc(String(ev.evaluated_at || '').replace('T', ' ').replace(/\+00:00$/, ''))}</span>
        <button class="btn btn-sm" onclick="research.reevaluateClaim('${UI.esc(c.claim_id)}')">${UI.icon('refresh', 'icon-xs')}Re-run checks</button>
      </div>
      <table class="tbl compact"><tbody>${(ev.checks || []).map(r => this.checkRow(r)).join('') || '<tr><td>No structured checks yet.</td></tr>'}</tbody></table>

      <div class="section-title">Record a review</div>
      ${canReview ? `
        <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:var(--s3); align-items:end;">
          <div class="field"><span>Reviewer</span><div style="height:32px; display:flex; align-items:center;">${UI.esc((window.foodiqAuth && foodiqAuth.user && foodiqAuth.user.display_name) || '')}</div></div>
          <label class="field"><span>Action</span><select id="rv-action" class="form-input" onchange="document.getElementById('rv-verdict-wrap').style.display=this.value==='OVERRIDE'?'':'none'">
            <option value="APPROVE">Approve the proposed verdict</option><option value="OVERRIDE">Override the verdict</option>
            <option value="RETURN_FOR_EVIDENCE">Return for evidence</option><option value="REOPEN">Reopen</option></select></label>
          <label class="field" id="rv-verdict-wrap" style="display:none"><span>Final verdict</span><select id="rv-verdict" class="form-input">${['CORRECT', 'CORRECT_WITH_QUALIFICATION', 'MISLEADING', 'INCORRECT', 'INCOMPARABLE', 'UNSUPPORTED'].map(v => `<option value="${v}">${UI.humanize(v)}</option>`).join('')}</select></label>
        </div>
        <label class="field" style="margin-top:var(--s3)"><span>Reason (required to override or return for evidence)</span><textarea id="rv-reason" class="form-input" rows="2"></textarea></label>
        <label class="field" style="margin-top:var(--s3)"><span>Correction or qualification to publish with the verdict (optional)</span><textarea id="rv-correction" class="form-input" rows="2"></textarea></label>
        <div style="display:flex; align-items:center; gap:var(--s3); margin-top:var(--s3)"><button class="btn btn-primary" onclick="research.submitReview('${UI.esc(c.claim_id)}')">Record review</button><span id="rv-msg" class="inline-msg"></span></div>`
      : `<div class="note">${UI.icon('info')}<span>Recording a review needs the reviewer role. Your account can read the audit only.</span></div>`}

      <div class="section-title">History · append-only</div>
      <div class="table-wrap"><table class="tbl compact"><thead><tr><th>When (UTC)</th><th>Actor</th><th>Action</th><th>Status</th><th>Proposed → final</th><th>Reason or change</th></tr></thead><tbody>
      ${(c.history || []).map(h => `<tr><td class="nowrap small">${UI.esc(String(h.created_at || '').replace('T', ' ').replace(/\+00:00$/, ''))}</td><td>${UI.esc(h.actor)}<span class="cell-sub">${UI.esc(h.actor_type)}</span></td><td class="small">${UI.esc(UI.humanize(h.action))}</td>
        <td class="small nowrap">${UI.esc(UI.humanize(h.previous_status) || '—')} → ${UI.esc(UI.humanize(h.new_status) || '—')}</td><td class="small nowrap">${UI.esc(UI.humanize(h.proposed_verdict) || '—')} → ${UI.esc(UI.humanize(h.final_verdict) || '—')}</td>
        <td class="small wrap">${UI.esc(h.changes || '')} ${UI.esc(h.reason || '')}</td></tr>`).join('') || '<tr><td colspan="6" class="muted">No history.</td></tr>'}</tbody></table></div>`;
    el.closest('.detail-sticky')?.scrollTo({ top: 0 });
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
    if (r.__error) { document.getElementById('rv-msg').innerHTML = `<span class="inline-msg err">${UI.esc(r.__error.replace(/^Error: /, ''))}</span>`; return; }
    await this.showClaim(id); this.renderClaims();
  },

  toggleClaimForm() {
    const card = document.getElementById('claims-form-card');
    const open = card.style.display === 'none';
    card.style.display = open ? '' : 'none';
    if (!open) return;
    document.getElementById('claims-form').innerHTML = `
      <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:var(--s3);">
        <label class="field"><span>Publication or source (required)</span><input id="cf-source" class="form-input"></label>
        <label class="field"><span>Author or publisher</span><input id="cf-author" class="form-input"></label>
        <label class="field"><span>Publication date</span><input id="cf-date" class="form-input" type="date"></label>
        <label class="field"><span>Source type</span><select id="cf-srctype" class="form-input"><option value="THIRD_PARTY">Third-party publication</option><option value="COMPANY_DISCLOSURE">Company disclosure</option><option value="ANALYST_ENTRY">Analyst note</option></select></label>
        <label class="field"><span>Company</span><select id="cf-company" class="form-input"><option value="ETERNAL">Eternal</option><option value="SWIGGY">Swiggy</option><option value="BOTH">Both (comparison)</option></select></label>
        <label class="field"><span>Claim type</span><select id="cf-type" class="form-input"><option value="NUMERICAL">Numerical</option><option value="COMPARATIVE">Comparative</option><option value="CAUSAL">Causal</option><option value="ACCOUNTING">Accounting</option><option value="QUALITATIVE">Qualitative</option></select></label>
        <label class="field"><span>Reporting period</span><input id="cf-period" class="form-input" placeholder="e.g. Q2FY27"></label>
        <label class="field"><span>URL or page reference</span><input id="cf-ref" class="form-input"></label>
      </div>
      <label class="field" style="margin-top:var(--s3)"><span>Exact claim wording, copied without changes (required)</span><textarea id="cf-text" class="form-input" rows="3"></textarea></label>
      <details class="disclosure"><summary>${UI.icon('chevron-right', 'icon-sm')}Structured checks (optional)</summary>
        <p class="small secondary" style="margin-bottom:var(--s2)">Without checks the claim is recorded as unsupported until checks are added. JSON list, for example: <code>[{"type":"value","contract":"SWIGGY.QC.GOV","period":"Q2FY27","claimed":9230}, {"type":"change","contract":"SWIGGY.QC.GOV","from":"Q2FY26","to":"Q2FY27","measure":"percent","claimed":31.4}]</code>. Comparisons use "comparison" with contract_a/contract_b and periods; they always go through the comparability engine.</p>
        <textarea id="cf-checks" class="form-input" rows="4" style="width:100%; font-family:var(--font-mono); font-size:12px;"></textarea></details>
      <div style="display:flex; align-items:center; gap:var(--s3); margin-top:var(--s4)"><button class="btn btn-primary" onclick="research.submitClaim()">Record claim and run checks</button><button class="btn btn-ghost" onclick="research.toggleClaimForm()">Cancel</button><span id="cf-msg" class="inline-msg"></span></div>`;
    document.getElementById('cf-source').focus();
  },

  async submitClaim() {
    const v = id => document.getElementById(id).value.trim();
    let checks = null;
    if (v('cf-checks')) {
      try { checks = JSON.parse(v('cf-checks')); } catch (e) { document.getElementById('cf-msg').innerHTML = '<span class="inline-msg err">Checks are not valid JSON.</span>'; return; }
    }
    const body = { claim_text: document.getElementById('cf-text').value, claim_source: v('cf-source'),
                   claim_source_type: v('cf-srctype'), claim_author: v('cf-author') || null, publication_date: v('cf-date') || null,
                   company: v('cf-company'), claim_type: v('cf-type'), reporting_period: v('cf-period') || null, claim_source_ref: v('cf-ref') || null,
                   checks_json: checks };
    const r = await this.post('/claims', body);
    if (r.__error) { document.getElementById('cf-msg').innerHTML = `<span class="inline-msg err">${UI.esc(r.__error.replace(/^Error: /, ''))}</span>`; return; }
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
