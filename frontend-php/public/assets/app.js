/*
 * UEBA UI behavior. Deliberately tiny and framework-free: the app is
 * server-rendered (fast first paint, low cognitive load), and JS handles
 * progressive enhancement — inline drill-down, the correlation drawer, CSV
 * export, live in-place list refresh, and mute/delete row actions. UI state is
 * minimal: filters live in the URL query string; the only client state is the
 * current correlation context.
 */
const UEBA = (function () {
  let _ctx = { eventId: null, pivots: ['user', 'ip'], window: 5 };

  async function fetchFragment(url, opts) {
    const res = await fetch(url, Object.assign({ headers: { 'X-Requested-With': 'fetch' } }, opts || {}));
    return await res.text();
  }

  // Inline evidence / raw drill-down from a table row.
  async function toggleDetail(btn) {
    const row = btn.closest('tr.row');
    const target = document.getElementById(row.dataset.rowid);
    if (!target) return;
    if (target.classList.contains('open')) { target.classList.remove('open'); row.removeAttribute('aria-expanded'); return; }
    const slot = target.querySelector('.detail-slot');
    slot.innerHTML = await fetchFragment(row.dataset.detail);
    target.classList.add('open');
    row.setAttribute('aria-expanded', 'true');
  }

  // Row click also expands (but not when clicking a button/link).
  document.addEventListener('click', function (e) {
    const row = e.target.closest('tr.row');
    if (row && !e.target.closest('button, a')) {
      const btn = row.querySelector('button');
      if (btn) toggleDetail(btn);
    }
  });

  // --- correlation drawer (the star feature) ---
  async function correlate(eventId, pivotsCsv, win) {
    _ctx = { eventId: eventId, pivots: pivotsCsv.split(','), window: win };
    openDrawer();
    await load();
  }
  function setCorrelationContext(eventId, pivots, win) {
    _ctx = { eventId: eventId, pivots: pivots && pivots.length ? pivots : ['user', 'ip'], window: win };
  }
  function togglePivot(p) {
    const i = _ctx.pivots.indexOf(p);
    if (i >= 0) { if (_ctx.pivots.length > 1) _ctx.pivots.splice(i, 1); }
    else _ctx.pivots.push(p);
    load();
  }
  function reCorrelate(win) { _ctx.window = parseInt(win, 10); load(); }
  async function load() {
    const q = new URLSearchParams({ event_id: _ctx.eventId, pivots: _ctx.pivots.join(','), window_minutes: _ctx.window });
    document.getElementById('corr-body').innerHTML = await fetchFragment('/correlation?' + q.toString());
  }
  function openDrawer() {
    document.getElementById('corr-drawer').classList.add('open');
    document.getElementById('corr-backdrop').classList.add('open');
  }
  function closeCorrelation() {
    document.getElementById('corr-drawer').classList.remove('open');
    document.getElementById('corr-backdrop').classList.remove('open');
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeCorrelation(); });

  // --- alert disposition ---
  async function setDisposition(ev, alertId) {
    ev.preventDefault();
    const sel = ev.target.querySelector('select');
    const res = await fetch('/alerts/' + encodeURIComponent(alertId) + '/disposition', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'fetch' },
      body: new URLSearchParams({ disposition: sel.value }),
    });
    ev.target.querySelector('button').textContent = res.ok ? 'Saved ✓' : 'Error';
    return false;
  }

  // --- mute / delete / restore (Phase 1C/1D) ---
  // mute  = suppress from active views + counts, evidence kept (non-destructive).
  // delete= hide from ALL views + counts, evidence preserved, admin-only, confirmed.
  async function itemAction(kind, id, action, extra) {
    const body = new URLSearchParams(Object.assign({ action: action }, extra || {}));
    const res = await fetch('/' + kind + '/' + encodeURIComponent(id) + '/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'fetch' },
      body: body,
    });
    let data = {};
    try { data = await res.json(); } catch (e) { /* non-json */ }
    return { ok: res.ok && data.ok !== false, status: res.status, data: data };
  }
  const singular = (k) => (k === 'alerts' ? 'alert' : 'event');
  async function mute(kind, id) {
    const r = await itemAction(kind, id, 'muted');
    if (r.ok) { await refreshRows(); toast('Muted ' + singular(kind), 'warn', () => restore(kind, id)); }
    else toast('Mute failed: ' + (r.data.error || r.status), 'err');
  }
  async function del(kind, id) {
    if (!confirm('Delete this ' + singular(kind) + '?\n\nIt will be hidden from all views and counts. The underlying evidence is preserved and an admin can restore it.')) return;
    const r = await itemAction(kind, id, 'deleted');
    if (r.ok) { await refreshRows(); toast('Deleted ' + singular(kind), 'err', () => restore(kind, id)); }
    else if (r.status === 403) toast('Delete requires an admin role', 'err');
    else toast('Delete failed: ' + (r.data.error || r.status), 'err');
  }
  async function restore(kind, id) {
    const r = await itemAction(kind, id, 'restore');
    if (r.ok) { await refreshRows(); toast('Restored ' + singular(kind), 'ok'); }
    else toast('Restore failed: ' + (r.data.error || r.status), 'err');
  }
  function toggleMuted(on) {
    const qs = new URLSearchParams(location.search);
    if (on) qs.set('include_muted', '1'); else qs.delete('include_muted');
    location.search = qs.toString();
  }
  function toggleFlagged(on) {
    const qs = new URLSearchParams(location.search);
    if (on) qs.set('flagged', '1'); else qs.delete('flagged');
    location.search = qs.toString();
  }

  // --- manual incident flag (Phase 3) ---
  async function flag(uid) {
    const r = await itemAction('events', uid, 'flag');
    if (r.ok) { await refreshRows(); toast('Flagged as incident', 'ok'); }
    else toast('Flag failed: ' + (r.data.error || r.status), 'err');
  }
  async function unflag(uid) {
    const r = await itemAction('events', uid, 'unflag');
    if (r.ok) { await refreshRows(); toast('Incident flag removed', 'ok'); }
    else toast('Unflag failed: ' + (r.data.error || r.status), 'err');
  }
  async function bulkFlag() {
    const n = _sel.size; if (!n) return;
    if (_kind() !== 'events') { toast('Incident flags apply to events', 'warn'); return; }
    const r = await _bulk('flag');
    if (r.ok) { clearSelection(); await refreshRows(); toast('Flagged ' + (r.data.count ?? n) + ' as incident', 'ok'); }
    else toast('Bulk flag failed: ' + (r.data.error || r.status), 'err');
  }

  // --- multi-select + bulk actions (Phase 2) ---
  // Selection is a Set of item ids (authoritative), re-applied to rendered rows
  // after any live refresh via syncSelectionBar(), so selection survives updates.
  const _sel = new Set();
  const _tbl = () => document.querySelector('table[data-kind]');
  const _kind = () => { const t = _tbl(); return t ? t.getAttribute('data-kind') : ''; };
  const _itemType = () => (_kind() === 'alerts' ? 'alert' : 'event');

  function toggleSelect(cb) {
    const row = cb.closest('tr.row'); if (!row) return;
    const id = row.dataset.id;
    if (cb.checked) { _sel.add(id); row.classList.add('selected'); }
    else { _sel.delete(id); row.classList.remove('selected'); }
    syncSelectionBar();
  }
  function toggleSelectAll(cb) {
    const t = _tbl(); if (!t) return;
    t.querySelectorAll('tbody tr.row').forEach((row) => {
      const c = row.querySelector('.row-check'); if (c) c.checked = cb.checked;
      if (cb.checked) { _sel.add(row.dataset.id); row.classList.add('selected'); }
      else { _sel.delete(row.dataset.id); row.classList.remove('selected'); }
    });
    syncSelectionBar();
  }
  function clearSelection() {
    _sel.clear();
    document.querySelectorAll('tr.row.selected').forEach((r) => r.classList.remove('selected'));
    document.querySelectorAll('.row-check, .select-all').forEach((c) => { c.checked = false; });
    syncSelectionBar();
  }
  function syncSelectionBar() {
    const t = _tbl();
    if (t) {
      const rows = Array.from(t.querySelectorAll('tbody tr.row'));
      rows.forEach((row) => {
        const on = _sel.has(row.dataset.id);
        row.classList.toggle('selected', on);
        const c = row.querySelector('.row-check'); if (c) c.checked = on;
      });
      const all = t.querySelector('.select-all');
      if (all) all.checked = rows.length > 0 && rows.every((r) => _sel.has(r.dataset.id));
    }
    const bar = document.getElementById('bulk-bar');
    if (bar) bar.hidden = _sel.size === 0;
    const n = document.getElementById('bulk-n'); if (n) n.textContent = _sel.size;
  }
  function _selectedIdsInDomOrder() {
    const t = _tbl(); if (!t) return [];
    return Array.from(t.querySelectorAll('tbody tr.row.selected')).map((r) => r.dataset.id).filter(Boolean);
  }

  async function _bulk(action, extra) {
    const ids = Array.from(_sel);
    if (!ids.length) return { ok: false };
    const body = new URLSearchParams(Object.assign(
      { item_type: _itemType(), action: action, ids: ids.join(',') }, extra || {}));
    const res = await fetch('/bulk/action', {
      method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'fetch' }, body,
    });
    let data = {}; try { data = await res.json(); } catch (e) { /* */ }
    return { ok: res.ok && data.ok !== false, status: res.status, data };
  }
  async function bulkMute() {
    const n = _sel.size; if (!n) return;
    const r = await _bulk('muted');
    if (r.ok) { clearSelection(); await refreshRows(); toast('Muted ' + (r.data.applied ?? n) + ' item' + (n > 1 ? 's' : ''), 'warn'); }
    else toast('Bulk mute failed: ' + (r.data.error || r.status), 'err');
  }
  async function bulkDelete() {
    const n = _sel.size; if (!n) return;
    if (!confirm('Delete ' + n + ' selected item' + (n > 1 ? 's' : '') + '?\n\nThey will be hidden from all views and counts. Evidence is preserved and an admin can restore them.')) return;
    const r = await _bulk('deleted');
    if (r.ok) { clearSelection(); await refreshRows(); toast('Deleted ' + (r.data.applied ?? n) + ' item' + (n > 1 ? 's' : ''), 'err'); }
    else if (r.status === 403) toast('Delete requires an admin role', 'err');
    else toast('Bulk delete failed: ' + (r.data.error || r.status), 'err');
  }
  function bulkCorrelate() {
    if (_kind() !== 'events') { toast('Correlate applies to events', 'warn'); return; }
    const ids = _selectedIdsInDomOrder();
    if (!ids.length) { toast('Select events to correlate', 'warn'); return; }
    // anchor = the most recent selected event (rows are time-DESC); widen the
    // window to cover the set (heuristic, capped) — reuses the single-anchor engine.
    const anchor = ids[0];
    const win = Math.min(240, Math.max(15, ids.length * 15));
    correlate(anchor, 'user,ip', win);
  }
  function bulkDraft() {
    draftMessage(_kind(), Array.from(_sel));
  }

  // --- reusable modal (used by drafting; Phase 2 basic, Phase 7 enriches) ---
  function modal(title, bodyHtml) {
    closeModal();
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop open'; wrap.id = 'ueba-modal';
    wrap.innerHTML =
      '<div class="modal" role="dialog" aria-modal="true">' +
      '<div class="modal-head"><h3>' + title + '</h3>' +
      '<button class="x" type="button" aria-label="close" onclick="UEBA.closeModal()">✕</button></div>' +
      '<div class="modal-body">' + bodyHtml + '</div></div>';
    wrap.addEventListener('click', (e) => { if (e.target === wrap) closeModal(); });
    document.body.appendChild(wrap);
    return wrap;
  }
  function closeModal() { const m = document.getElementById('ueba-modal'); if (m) m.remove(); }

  // Server-side, scope-applied, correlation-aware draft (Phase 7). Shows email +
  // WhatsApp drafts in a tabbed modal; editable + copyable. Draft/copy only.
  const _draft = { email: '', whatsapp: '' };
  async function draftMessage(kind, ids) {
    if (!ids || !ids.length) { toast('Select events to draft a message', 'warn'); return; }
    modal('Drafting…', '<div class="muted small">Building a correlation-aware summary…</div>');
    let d = {};
    try {
      const res = await fetch('/draft', {
        method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'fetch' },
        body: new URLSearchParams({ ids: ids.join(',') }),
      });
      d = await res.json();
    } catch (e) { d = { ok: false, error: 'request failed' }; }
    if (!d.ok) { modal('Draft message', '<div class="alert-err">' + (d.error || 'could not build a draft') + '</div>'); return; }
    _draft.email = d.email || ''; _draft.whatsapp = d.whatsapp || '';
    const body =
      '<div class="draft-tabs">' +
      '<button class="btn xs on" id="tab-email" type="button" onclick="UEBA.draftTab(\'email\')">Email</button>' +
      '<button class="btn xs" id="tab-whatsapp" type="button" onclick="UEBA.draftTab(\'whatsapp\')">WhatsApp</button>' +
      '<span class="muted small" style="margin-left:auto">' + d.count + ' event' + (d.count > 1 ? 's' : '') + ' · ' + (d.priority || '') + '</span>' +
      '</div>' +
      '<textarea id="draft-text" rows="12" style="width:100%">' + _draft.email.replace(/</g, '&lt;') + '</textarea>' +
      '<div class="form-actions"><button class="btn primary" type="button" onclick="UEBA.copyDraft()">Copy</button>' +
      '<button class="btn ghost" type="button" onclick="UEBA.closeModal()">Close</button></div>';
    modal('Draft message (' + d.count + ' event' + (d.count > 1 ? 's' : '') + ')', body);
  }
  function draftTab(which) {
    const ta = document.getElementById('draft-text'); if (!ta) return;
    ta.value = which === 'whatsapp' ? _draft.whatsapp : _draft.email;
    const e = document.getElementById('tab-email'); const w = document.getElementById('tab-whatsapp');
    if (e) e.classList.toggle('on', which === 'email');
    if (w) w.classList.toggle('on', which === 'whatsapp');
  }
  function copyDraft() {
    const ta = document.getElementById('draft-text'); if (!ta) return;
    ta.select();
    try { navigator.clipboard.writeText(ta.value); toast('Copied to clipboard', 'ok'); }
    catch (e) { document.execCommand('copy'); toast('Copied', 'ok'); }
  }

  // --- account management helpers ---
  function addScope(line) {
    const ta = document.querySelector('textarea[name="scopes"]'); if (!ta) return;
    const v = ta.value.replace(/\s+$/, '');
    ta.value = (v ? v + '\n' : '') + line.replace(/&lt;/g, '<').replace(/&gt;/g, '>');
    ta.focus();
  }

  // --- per-rule detection settings popup ---
  function _field(f, val) {
    const nm = 'p_' + f.key;
    const v = (val === null || val === undefined) ? (f.default ?? '') : val;
    let ctl;
    if (f.type === 'bool') {
      ctl = '<input type="checkbox" name="' + nm + '" value="1"' + (v ? ' checked' : '') + '>';
    } else if (f.type === 'enum') {
      ctl = '<select name="' + nm + '">' + (f.options || []).map((o) =>
        '<option value="' + o + '"' + (String(v) === String(o) ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>';
    } else {
      const at = (a, k) => (f[k] !== undefined ? ' ' + a + '="' + f[k] + '"' : '');
      ctl = '<input type="number" name="' + nm + '"' + at('min', 'min') + at('max', 'max') + at('step', 'step') + ' value="' + v + '">';
    }
    return '<label title="' + (f.help || '') + '">' + f.label + (f.help ? ' <span class="muted small">ⓘ</span>' : '') + ctl + '</label>';
  }
  function editRule(code) {
    let data = [];
    try { data = JSON.parse(document.getElementById('rules-data').textContent); } catch (e) { return; }
    const rule = data.find((r) => r.rule_code === code); if (!rule) return;
    const na = (x) => (x === null || x === undefined ? '' : x);
    let form = '<form id="rule-form" onsubmit="return UEBA.saveRule(event)">'
      + '<input type="hidden" name="rule_code" value="' + code + '">'
      + '<div class="muted small" style="margin-bottom:8px">' + (rule.category || '') + '</div>'
      + '<div class="grid-form">'
      + '<label class="chk">Enabled <input type="checkbox" name="enabled" value="1"' + (rule.enabled ? ' checked' : '') + '></label>'
      + '<label>Threshold <input type="number" min="1" name="threshold" value="' + na(rule.threshold) + '"' + (rule.threshold === null ? ' placeholder="n/a"' : '') + '></label>'
      + '<label>Window (min) <input type="number" min="0" name="window_minutes" value="' + na(rule.window_minutes) + '"' + (rule.window_minutes === null ? ' placeholder="n/a"' : '') + '></label>';
    (rule.param_schema || []).forEach((f) => { form += _field(f, (rule.params || {})[f.key]); });
    form += '</div><div class="form-actions"><button class="btn primary" type="submit">Save rule</button>'
      + '<button class="btn ghost" type="button" onclick="UEBA.closeModal()">Cancel</button></div></form>';
    modal('Edit rule — ' + (rule.rule_name || code) + ' (' + code + ')', form);
  }
  async function saveRule(ev) {
    ev.preventDefault();
    const form = ev.target;
    const body = new URLSearchParams(new FormData(form));
    // checkboxes: ensure enabled sends 0 when unchecked
    if (!form.querySelector('input[name="enabled"]').checked) body.set('enabled', '0');
    body.set('csrf', document.getElementById('rules-data').getAttribute('data-csrf') || '');
    const res = await fetch('/settings/rule', { method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'fetch' }, body });
    let d = {}; try { d = await res.json(); } catch (e) { /* */ }
    if (res.ok && d.ok !== false) { closeModal(); toast('Rule saved — worker applies next cycle', 'ok'); setTimeout(() => location.reload(), 700); }
    else toast('Save failed: ' + (d.error || res.status), 'err');
    return false;
  }

  // --- theme system (Phase 5) ---
  function _applyThemeLabel() {
    const light = document.documentElement.getAttribute('data-theme') === 'light';
    const icon = document.getElementById('theme-icon'); const lbl = document.getElementById('theme-label');
    if (icon) icon.textContent = light ? '☀' : '☾';
    if (lbl) lbl.textContent = light ? 'Light' : 'Dark';
  }
  function setTheme(t) {
    if (t === 'light') document.documentElement.setAttribute('data-theme', 'light');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('ueba-theme', t === 'light' ? 'light' : 'dark'); } catch (e) { /* */ }
    _applyThemeLabel();
  }
  function toggleTheme() {
    setTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
  }
  document.addEventListener('DOMContentLoaded', _applyThemeLabel);

  // --- toast ---
  function toast(msg, kind, undoFn) {
    let host = document.querySelector('.toast-host');
    if (!host) { host = document.createElement('div'); host.className = 'toast-host'; document.body.appendChild(host); }
    const t = document.createElement('div');
    t.className = 'toast ' + (kind || '');
    t.textContent = msg;
    if (undoFn) {
      const a = document.createElement('a');
      a.href = '#'; a.textContent = 'Undo';
      a.onclick = (e) => { e.preventDefault(); t.remove(); undoFn(); };
      t.appendChild(a);
    }
    host.appendChild(t);
    setTimeout(() => { t.style.opacity = '0'; setTimeout(() => t.remove(), 200); }, undoFn ? 6000 : 3000);
  }

  // --- live in-place list refresh (no full page reload) ---
  // Re-fetches ONLY the table-body rows for the current filters (URL query string),
  // preserving expanded rows, selected rows, and scroll across the swap. This
  // function is resilient: it never throws to the caller, so a transient fetch
  // error can't corrupt the live-poller's baseline (which previously caused a
  // repeated-refresh loop). Returns true on success, false otherwise.
  const cssEsc = (v) => (window.CSS && CSS.escape ? CSS.escape(v) : v);
  async function refreshRows() {
    const table = document.querySelector('table[data-live]');
    if (!table) return false;
    const kind = table.getAttribute('data-live'); // 'alerts' | 'events'
    try {
      const openIds = Array.from(table.querySelectorAll('tr.detail-row.open')).map((r) => r.id);
      const selectedIds = Array.from(table.querySelectorAll('tr.row.selected')).map((r) => r.dataset.id);
      const prevIds = new Set(Array.from(table.querySelectorAll('tbody tr.row')).map((r) => r.dataset.id));
      const scrollY = window.scrollY;
      const qs = new URLSearchParams(location.search);
      qs.set('fragment', 'rows');
      const html = await fetchFragment('/' + kind + '?' + qs.toString());
      table.querySelector('tbody').innerHTML = html;
      // gentle flash for rows that are new since the previous render (live cue)
      table.querySelectorAll('tbody tr.row').forEach((r) => {
        if (!prevIds.has(r.dataset.id)) r.classList.add('row-new');
      });
      // restore selection
      for (const id of selectedIds) {
        const row = table.querySelector('tr.row[data-id="' + cssEsc(id) + '"]');
        if (row) { row.classList.add('selected'); const cb = row.querySelector('.row-check'); if (cb) cb.checked = true; }
      }
      // restore expanded detail rows (best-effort; a failure here doesn't abort)
      for (const id of openIds) {
        const dr = document.getElementById(id);
        const row = table.querySelector('tr.row[data-rowid="' + cssEsc(id) + '"]');
        if (!dr || !row) continue;
        try {
          dr.querySelector('.detail-slot').innerHTML = await fetchFragment(row.dataset.detail);
          dr.classList.add('open');
          row.setAttribute('aria-expanded', 'true');
        } catch (e) { /* leave collapsed */ }
      }
      window.scrollTo(0, scrollY);
      if (typeof UEBA.syncSelectionBar === 'function') UEBA.syncSelectionBar();
      return true;
    } catch (e) {
      return false; // never propagate — poller baseline stays consistent
    }
  }

  // --- CSV export (preserved from the original tool) ---
  function exportTable(tableId, filename) {
    const table = document.getElementById(tableId);
    if (!table) return;
    const rows = [];
    table.querySelectorAll('thead tr').forEach((tr) => rows.push(cells(tr, 'th')));
    table.querySelectorAll('tbody tr').forEach((tr) => {
      if (tr.classList.contains('detail-row') || tr.classList.contains('empty-row')) return;
      rows.push(cells(tr, 'td'));
    });
    const csv = rows.map((r) => r.map(csvCell).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
  }
  function cells(tr, tag) {
    return Array.from(tr.querySelectorAll(tag)).map((c) => c.textContent.trim().replace(/\s+/g, ' '));
  }
  function csvCell(v) { return '"' + String(v).replace(/"/g, '""') + '"'; }

  return { toggleDetail, correlate, setCorrelationContext, togglePivot, reCorrelate,
           closeCorrelation, setDisposition, testEvent: null, loadSample: null, exportTable,
           mute, del, restore, itemAction, toggleMuted, toggleFlagged, toast, refreshRows,
           flag, unflag, bulkFlag,
           toggleSelect, toggleSelectAll, clearSelection, syncSelectionBar,
           bulkMute, bulkDelete, bulkCorrelate, bulkDraft, draftMessage, draftTab,
           modal, closeModal, copyDraft, setTheme, toggleTheme, addScope, editRule, saveRule };
})();

// connector test-event helpers (only present on the connector page)
UEBA.testEvent = async function (sourceType) {
  const payload = document.getElementById('test-payload').value;
  document.getElementById('test-result').innerHTML = '<div class="muted small">Testing…</div>';
  document.getElementById('test-result').innerHTML = await fetch('/connectors/test-event', {
    method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ source_type: sourceType, payload: payload }),
  }).then((r) => r.text());
};
UEBA.loadSample = function () {
  const ta = document.getElementById('test-payload');
  ta.value = ta.defaultValue;
  document.getElementById('test-result').innerHTML = '';
};
window.UEBA = UEBA;

/*
 * Live updates (Phase 1B). Disciplined incremental polling of a lightweight
 * /live/summary (SSE avoided: php-fpm/Apache would tie up a worker per client —
 * polling is the honest fit for this stack). On change we refresh ONLY the list
 * table body in place (UEBA.refreshRows), preserving filters (URL), expanded
 * rows, and scroll — never a full page reload. Pauses on hidden tab; exponential
 * backoff on error. Shows live / reconnecting / "updated Xs ago".
 */
(function () {
  // Single-channel guard: even if app.js is somehow evaluated twice, only one
  // live-update loop (one timer, one set of listeners) is ever created.
  if (window.__uebaLiveInit) return;
  window.__uebaLiveInit = true;

  const page = document.body.getAttribute('data-page') || '';
  const LIST_PAGES = { alerts: 1, events: 1 };
  const RELOAD_PAGES = { health: 1, platform: 1 };
  const DASHBOARD = page === 'dashboard';
  if (!(page in LIST_PAGES) && !(page in RELOAD_PAGES) && !DASHBOARD) return;

  const baseInterval = (page in RELOAD_PAGES) ? 30000 : 10000;
  let interval = baseInterval, timer = null, baseline = null, lastOk = null, busy = false;
  let connected = true;   // sticky: 'reconnecting' persists until a good tick
  let paused = false;     // tab hidden -> paused (honest, distinct from reconnecting)
  const ind = document.getElementById('live-indicator');
  const txt = document.getElementById('live-text');

  // Single source of truth for the indicator, so the 1s ticker can't stomp state.
  function render() {
    if (!ind) return;
    ind.classList.toggle('reconnecting', !connected && !paused);
    ind.classList.toggle('paused', paused);
    if (!txt) return;
    if (paused) txt.textContent = 'paused';
    else if (!connected) txt.textContent = 'reconnecting…';
    else if (lastOk) txt.textContent = 'updated ' + Math.max(0, Math.round((Date.now() - lastOk) / 1000)) + 's ago';
    else txt.textContent = 'live';
  }

  function sig(d) {
    return {
      aC: (d.alerts && d.alerts.count) || 0, aL: (d.alerts && d.alerts.latest) || '',
      eC: (d.events && d.events.count) || 0, eL: (d.events && d.events.latest) || '',
    };
  }

  async function onData(d) {
    lastOk = Date.now();
    connected = true;
    if (page in RELOAD_PAGES) { location.reload(); return; }
    const s = sig(d);
    if (!baseline) { baseline = s; render(); return; }
    if (DASHBOARD) {
      const sev = (d.alerts && d.alerts.by_severity) || {};
      document.querySelectorAll('.stat').forEach((el) => {
        const l = el.querySelector('.stat-l'); const n = el.querySelector('.stat-n');
        if (!l || !n) return;
        const key = l.textContent.trim().toLowerCase();
        if (key === 'critical') n.textContent = sev['Critical'] || 0;
        if (key === 'high') n.textContent = sev['High'] || 0;
      });
      baseline = s; render(); return;
    }
    const changed = page === 'alerts'
      ? (s.aL !== baseline.aL || s.aC !== baseline.aC)
      : (s.eL !== baseline.eL || s.eC !== baseline.eC);
    const nn = page === 'alerts' ? Math.max(0, s.aC - baseline.aC) : Math.max(0, s.eC - baseline.eC);
    // CRITICAL: advance the baseline BEFORE refreshing. If refreshRows fails, the
    // baseline is already up to date, so we never re-fire the same change on the
    // next tick — this is the root-cause fix for the refresh loop.
    baseline = s;
    if (changed) {
      const ok = await UEBA.refreshRows();   // resilient: never throws
      if (ok && nn > 0) UEBA.toast(nn + ' new ' + (page === 'alerts' ? 'alert' : 'event') + (nn > 1 ? 's' : ''), 'ok');
    }
    render();
  }

  async function tick() {
    if (busy) return;                 // never run two ticks at once
    if (document.hidden) { paused = true; render(); return schedule(); }
    paused = false;
    busy = true;
    try {
      const res = await fetch('/live/summary', { headers: { 'X-Requested-With': 'fetch' } });
      if (!res.ok) throw new Error('http ' + res.status);
      await onData(await res.json());
      interval = baseInterval;
    } catch (e) {
      connected = false;                          // sticky until a good tick
      render();
      interval = Math.min(interval * 2, 60000);   // exponential backoff
    } finally { busy = false; }
    schedule();
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(tick, interval); }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { paused = true; render(); }
    else { paused = false; clearTimeout(timer); tick(); }
  });
  setInterval(render, 1000);          // refresh "updated Xs ago" without stomping state
  tick();
})();
