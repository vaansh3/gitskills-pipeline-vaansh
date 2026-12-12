(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); };
  var EXAMPLES = ['pdf extraction', 'git commit', 'code review', 'docker', 'security audit', 'sql optimization', '数据库'];
  var state = {
    current: null, raw: false, token: 0, timer: null, picked: [], shown: [], risky: {}, pv: 0,
    stars: '', status: ['kept'], sel: { license: [], language: [] }, facets: { license: [], language: [], status: [] },
    open: { license: false, language: false }, find: { license: '', language: '' }
  };
  var FIELDS = ['name', 'description', 'body'];
  var KINDS = ['license', 'language'];
  var TOP = 5;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function num(n) { return Number(n || 0).toLocaleString(); }

  function params(extra) {
    var p = new URLSearchParams();
    var q = $('#q').value.trim();
    if (q) p.set('q', q);
    if (state.stars) p.set('min_stars', state.stars);
    KINDS.forEach(function (k) { state.sel[k].forEach(function (v) { p.append(k, v); }); });
    if ($('#f-scripts').checked) p.set('scripts', '1');
    if ($('#f-code').checked) p.set('code', '1');
    if ($('#f-bulk').checked) p.set('hide_bulk', '1');
    if (statusChanged()) state.status.forEach(function (v) { p.append('status', v); });
    if ($('#f-risk').value) p.set('risk', $('#f-risk').value);
    var chosen = FIELDS.filter(function (f) { return $('#in-' + f).checked; });
    if (chosen.length && chosen.length < FIELDS.length) p.set('in', chosen.join(','));
    for (var k in (extra || {})) p.set(k, extra[k]);
    return p;
  }

  function showEmpty() {
    var box = $('#results'); box.textContent = '';
    var d = el('div', 'empty');
    d.appendChild(el('h3', '', 'Search the skill collection'));
    d.appendChild(el('div', '', 'Type keywords above, or click an example.'));
    box.appendChild(d);
    $('#preview').textContent = '';
    solo(true);
  }

  function solo(on) { document.querySelector('.layout').classList.toggle('solo', on); }

  var RISK_ASK = 'Security warning: this skill looks unsafe.\n\n';
  function askRisk(reasons) { return window.confirm(RISK_ASK + reasons.join('\n') + '\n\nDownload it anyway?'); }
  function guardDownload(a, reasons) {
    if (reasons && reasons.length) a.addEventListener('click', function (e) { if (!askRisk(reasons)) e.preventDefault(); });
    return a;
  }

  function badge(text, cls) { return el('span', 'badge' + (cls ? ' ' + cls : ''), text); }

  var WHERE = { name: 'Name', description: 'Description', body: 'Body' };

  var tipBox = null;

  function f2(x) { return Number(x).toFixed(2); }

  function block(title, note) {
    var b = el('div', 'mt-block');
    b.appendChild(el('div', 'mt-h', title));
    if (note) b.appendChild(el('div', 'mt-note', note));
    return b;
  }

  function row(label, value, cls) {
    var d = el('div', 'mt-row' + (cls ? ' ' + cls : ''));
    d.appendChild(el('span', 'mt-l', label));
    d.appendChild(el('span', 'mt-v', value));
    return d;
  }

  function buildTip(r) {
    var c = r.calc, box = el('div', 'mtip');
    box.appendChild(el('div', 'mt-title', 'How ' + r.score + '% is worked out'));
    if (!c) { box.appendChild(el('div', 'mt-note', 'Matched in the ' + r.match_in + '.')); return box; }
    var some = r.match === 'some', fixed = !some && c.low === 100 && c.high === 100;

    var b1 = block('Step 1: where it matched', fixed
      ? 'You chose where to look, so all your words in the ' + r.match_in + ' count as a full match.'
      : (some ? 'Only some of your words matched, so the range is low.' : 'The best place your words appear sets the range.'));
    var ranges = some ? { name: [15, 19], description: [10, 14], body: [5, 9] }
                      : { name: [80, 100], description: [50, 79], body: [20, 49] };
    ['name', 'description', 'body'].forEach(function (k) {
      var here = k === r.match_in, v = (here && fixed) ? [100, 100] : ranges[k];
      b1.appendChild(row(WHERE[k], v[0] === v[1] ? v[0] + '%' : v[0] + ' to ' + v[1] + '%', here ? 'on' : ''));
    });
    box.appendChild(b1);

    var cov = 1 + c.cover, st = 1 + 0.05 * c.pop;
    var b2 = block('Step 2: strength (0 to 1)', 'How close the match is. Multiply these:');
    b2.appendChild(row('Text match vs best result', f2(c.text)));
    b2.appendChild(row('x Words found (1 to 2)', f2(cov)));
    var by = c.cover_by || {};
    Object.keys(by).forEach(function (k) {
      b2.appendChild(row(WHERE[k] + ': ' + (by[k] >= 1 ? 'all words' : by[k] > 0 ? 'some words' : 'not found'), f2(by[k]), 'sub'));
    });
    b2.appendChild(row('x Stars bonus (' + (r.stars || 0) + ' stars)', st.toFixed(3)));
    b2.appendChild(row('   = 1 + 5% x log10(1 + stars) / 3', '', 'sub'));
    var prod = c.text * cov * st;
    if (c.bulk) { b2.appendChild(row('x Bulk-repo penalty', '0.70')); prod *= 0.7; }
    b2.appendChild(row('Product', prod.toFixed(3), 'sum'));
    b2.appendChild(row('/ highest possible (2 x 1.05)', '2.10'));
    b2.appendChild(row('Strength', f2(c.strength), 'sum'));
    box.appendChild(b2);

    var raw = c.low + (c.high - c.low) * c.strength;
    var b3 = block('Step 3: final %');
    b3.appendChild(row(c.low + ' + (' + c.high + ' - ' + c.low + ') x ' + f2(c.strength), raw.toFixed(1)));
    b3.appendChild(row('Match', r.score + '%', 'sum big'));
    box.appendChild(b3);
    return box;
  }

  function showTip(b, r) {
    hideTip();
    tipBox = buildTip(r);
    document.body.appendChild(tipBox);
    var a = b.getBoundingClientRect(), w = tipBox.offsetWidth, h = tipBox.offsetHeight;
    var x = a.left - w - 12; if (x < 8) x = Math.min(a.right + 12, window.innerWidth - w - 8);
    var y = Math.max(8, Math.min(a.top - 8, window.innerHeight - h - 8));
    tipBox.style.left = Math.max(8, x) + 'px'; tipBox.style.top = y + 'px';
  }

  function hideTip() { if (tipBox) { tipBox.remove(); tipBox = null; } }

  function matchBadge(r) {
    var b = el('div', 'match ' + r.match_in + (r.match === 'some' ? ' some' : ''));
    b.tabIndex = 0;
    b.addEventListener('mouseenter', function () { showTip(b, r); });
    b.addEventListener('mouseleave', hideTip);
    b.addEventListener('focus', function () { showTip(b, r); });
    b.addEventListener('blur', hideTip);
    return finishBadge(b, r);
  }

  function finishBadge(b, r) {
    var top = el('div', 'm-top');
    top.appendChild(el('strong', '', r.score + '%'));
    top.appendChild(el('span', 'm-in', WHERE[r.match_in] || ''));
    b.appendChild(top);
    var bar = el('div', 'm-bar'); var fill = document.createElement('i');
    fill.style.width = Math.max(4, Math.min(100, r.score)) + '%'; bar.appendChild(fill);
    b.appendChild(bar);
    return b;
  }

  function foundIn(f) {
    var box = el('div', 'foundin'); box.appendChild(el('span', 'fi-lbl', 'Words found in'));
    [['name', 'Name'], ['description', 'Description'], ['body', 'Body']].forEach(function (p) {
      var v = f[p[0]] || [0, 0], got = v[0], all = v[1];
      var cls = got === 0 ? 'none' : (got >= all ? 'full' : 'part');
      var chip = el('span', 'fi ' + cls, p[1] + (cls === 'part' ? ' ' + got + '/' + all : ''));
      chip.title = p[1] + ': ' + (all <= 1 ? (got ? 'the word is there' : 'the word is not there') : got + ' of ' + all + ' of your words are there');
      box.appendChild(chip);
    });
    return box;
  }

  function setPicked(id, on) {
    var i = state.picked.indexOf(id);
    if (on && i < 0) state.picked.push(id);
    if (!on && i >= 0) state.picked.splice(i, 1);
    updateSelBar();
  }
  function pickedInListOrder() { return state.shown.filter(function (id) { return state.picked.indexOf(id) >= 0; }); }
  function updateSelBar() {
    var n = state.picked.length;
    var t = $('#sel-count'), b = $('#sel-download'); if (!t || !b) return;
    t.textContent = n ? num(n) + ' selected' : 'None selected';
    b.textContent = n ? 'Download selected (' + num(n) + ') as .zip' : 'Download selected as .zip';
    b.disabled = !n;
    document.querySelectorAll('.pick-box').forEach(function (c) { c.checked = state.picked.indexOf(Number(c.dataset.id)) >= 0; });
  }
  function selBar() {
    var bar = el('div', 'selbar');
    var all = el('button', 'btn', 'Select all shown'); all.type = 'button';
    all.addEventListener('click', function () { state.picked = state.shown.slice(); updateSelBar(); });
    var none = el('button', 'btn', 'Clear'); none.type = 'button';
    none.addEventListener('click', function () { state.picked = []; updateSelBar(); });
    var cnt = el('span', 'sel-count', ''); cnt.id = 'sel-count';
    var dl = el('button', 'btn primary', ''); dl.type = 'button'; dl.id = 'sel-download';
    dl.addEventListener('click', function () {
      var ids = pickedInListOrder(); if (!ids.length) return;
      var bad = []; ids.forEach(function (id) { (state.risky[id] || []).forEach(function (t) { if (bad.indexOf(t) < 0) bad.push(t); }); });
      if (bad.length && !askRisk(['Some selected skills are flagged:'].concat(bad))) return;
      window.location.href = '/zip?ids=' + ids.join(',');
    });
    bar.appendChild(all); bar.appendChild(none); bar.appendChild(cnt); bar.appendChild(dl);
    return bar;
  }

  function riskNote(reasons, small) {
    var n = el('div', 'riskbox' + (small ? ' small' : ''));
    n.setAttribute('role', 'alert');
    n.appendChild(el('strong', '', '⚠ Possible security risk'));
    reasons.forEach(function (t) { n.appendChild(el('div', 'risk-line', t)); });
    if (!small) n.appendChild(el('div', 'risk-line', 'Do not run scripts from this skill before reading them. An AI that follows its instructions could leak secrets. This check is simple and can miss things.'));
    return n;
  }

  function card(r) {
    var c = el('article', 'card' + (r.risk && r.risk.length ? ' risky' : '')); c.dataset.id = r.id;
    c.tabIndex = 0; c.setAttribute('role', 'group'); c.setAttribute('aria-label', (r.name || 'skill') + (r.risk && r.risk.length ? ' (security warning)' : ''));
    if (r.has_scripts) { var cm = el('span', 'codemark corner', '</>'); cm.title = 'Includes code files'; c.appendChild(cm); }
    var row = el('div', 'row1');
    var tb = el('div', 'titlebox');
    var pick = el('label', 'pick'); pick.title = 'Tick to include this skill in "Download selected"';
    var cb = document.createElement('input'); cb.type = 'checkbox'; cb.className = 'pick-box'; cb.dataset.id = r.id;
    cb.checked = state.picked.indexOf(r.id) >= 0; cb.setAttribute('aria-label', 'Select ' + (r.name || 'skill') + ' for download');
    cb.addEventListener('change', function () { setPicked(r.id, cb.checked); });
    pick.appendChild(cb); tb.appendChild(pick);
    tb.appendChild(el('h3', '', r.name || '(unnamed)'));
    row.appendChild(tb);
    row.appendChild(matchBadge(r));
    c.appendChild(row);
    var d = el('p', 'desc');
    d.innerHTML = r.description || '';
    if (r.description) c.appendChild(d);
    if (r.snippet) { var s = el('p', 'snip'); s.innerHTML = r.snippet; c.appendChild(s); }
    if (r.found_in) c.appendChild(foundIn(r.found_in));
    if (r.risk && r.risk.length) c.appendChild(riskNote(r.risk, true));
    var meta = el('div', 'meta');
    meta.appendChild(badge('★ ' + num(r.stars)));
    meta.appendChild(badge(r.license, r.license === 'None' || r.license === 'Unclear' ? 'warn' : ''));
    if (r.language) meta.appendChild(badge(r.language));
    if (r.has_references && !r.has_scripts) meta.appendChild(badge('references', 'good'));
    if (r.bulk_repo) meta.appendChild(badge('bulk repo', 'warn'));
    if (r.match === 'some') meta.appendChild(badge('partial match', 'warn'));
    if (r.copies) meta.appendChild(badge(r.copies + ' copies merged'));
    if (r.status && r.status !== 'kept') meta.appendChild(badge(r.status_label + (r.duplicate_of ? ' of ' + r.duplicate_of : ''), 'warn'));
    else if (r.is_duplicate) meta.appendChild(badge('duplicate of ' + r.duplicate_of, 'warn'));
    c.appendChild(meta);
    c.appendChild(el('div', 'repo', r.repo + ' / ' + r.path));
    var act = el('div', 'actions');
    var pvb = el('button', 'btn', 'Preview'); pvb.type = 'button'; pvb.className += ' pvbtn';
    pvb.setAttribute('aria-label', 'Preview ' + (r.name || 'skill'));
    pvb.addEventListener('click', function () { select(r.id, true, true); });
    act.appendChild(pvb);
    var dl = el('a', 'btn primary', 'Download'); dl.href = '/download/' + r.id; guardDownload(dl, r.risk); act.appendChild(dl);
    if (r.n_files || r.n_dirs) {
      var fd = el('a', 'btn', r.n_files_included ? 'Folder (' + (r.n_files_included + 1) + ' files)' : 'Folder'); fd.href = '/download-folder/' + r.id; guardDownload(fd, r.risk); act.appendChild(fd);
    }
    var gh = el('a', 'btn', 'GitHub'); gh.href = r.url; gh.target = '_blank'; gh.rel = 'noopener noreferrer'; act.appendChild(gh);
    c.appendChild(act);
    return c;
  }

  function render(data) {
    var box = $('#results'); box.textContent = '';
    var items = data.results || [];
    if (!items.length) {
      var d = el('div', 'empty');
      d.appendChild(el('h3', '', 'No skills found'));
      d.appendChild(el('div', '', 'Try fewer or different words, tick more of Name / Description / Body, or clear a filter.'));
      box.appendChild(d); $('#preview').textContent = ''; solo(true); return;
    }
    solo(false);
    var head = el('div', 'results-head');
    var isMax = $('#f-limit').value === 'max';
    var left = el('span');
    var cnt = el('strong', '', isMax ? num(items.length) + ' skills' : 'Showing ' + num(items.length));
    left.appendChild(cnt);
    var tail = el('span', '', '');
    left.appendChild(tail);
    head.appendChild(left);
    var z = el('a', 'btn', isMax ? 'Download all ' + num(items.length) + ' as .zip' : 'Download these ' + num(items.length) + ' as .zip');
    z.href = '/zip?' + params({ limit: $('#f-limit').value }).toString(); var badOnes = items.filter(function (r) { return r.risk && r.risk.length; });
    if (badOnes.length) guardDownload(z, [badOnes.length + ' of these skills are flagged, for example "' + badOnes[0].name + '".']);
    head.appendChild(z);
    function note(t) { tail.textContent = (data.browse ? ' flagged as possibly unsafe' : ' for “' + data.query + '”') + t; }
    if (isMax) note('');
    else {
      note(' · counting all matches...');
      var my = state.token;
      fetch('/api/count?' + params().toString()).then(function (r) { return r.json(); }).then(function (c) {
        if (my !== state.token) return;
        var n = Math.max(c.total || 0, items.length);
        cnt.textContent = 'Showing ' + num(items.length) + ' of ' + num(n) + ' skills';
        note(n > items.length ? ' · pick Max (all) to see every one' : '');
      }).catch(function () { note(''); });
    }
    box.appendChild(head);
    state.shown = items.map(function (r) { return r.id; });
    state.risky = {}; items.forEach(function (r) { if (r.risk && r.risk.length) state.risky[r.id] = r.risk; });
    state.picked = state.picked.filter(function (id) { return state.shown.indexOf(id) >= 0; });
    box.appendChild(selBar());
    if (items.some(function (r) { return r.match === 'some'; })) {
      box.appendChild(el('div', 'note', 'Skills matching all your words come first, then partial matches.'));
    }
    var PAGE = 150, done = 0, more = null;
    function addCards() {
      var end = Math.min(items.length, done + PAGE);
      for (var i = done; i < end; i++) box.insertBefore(card(items[i]), more);
      done = end; updateSelBar();
      if (more) {
        more.textContent = '';
        if (done >= items.length) { more.remove(); more = null; return; }
        var left = items.length - done;
        more.appendChild(el('span', '', 'Showing ' + num(done) + ' of ' + num(items.length) + ' skills. '));
        var b1 = el('button', 'btn', 'Show ' + num(Math.min(PAGE, left)) + ' more'); b1.type = 'button';
        b1.addEventListener('click', addCards);
        var b2 = el('button', 'btn', 'Show all ' + num(items.length)); b2.type = 'button';
        b2.addEventListener('click', function () { PAGE = items.length; addCards(); });
        more.appendChild(b1); more.appendChild(b2);
      }
    }
    if (items.length > PAGE) { more = el('div', 'pager'); box.appendChild(more); }
    addCards();
    select(items[0].id, false);
  }

  function search() {
    var q = $('#q').value.trim();
    var qs = params(); if ($('#f-limit').value !== '15') qs.set('limit', $('#f-limit').value);
    history.replaceState(null, '', qs.toString() ? '?' + qs.toString() : location.pathname);
    updateSideCount();
    if (!q && $('#f-risk').value.indexOf('only') !== 0) { state.token++; scopeCounts(state.token); showEmpty(); return; }
    var my = ++state.token;
    scopeCounts(my);
    $('#results').setAttribute('aria-busy', 'true');
    qs.set('limit', $('#f-limit').value);
    fetch('/api/search?' + qs.toString()).then(function (r) { return r.json(); }).then(function (data) {
      if (my !== state.token) return;
      $('#results').removeAttribute('aria-busy'); render(data);
    }).catch(function () {
      if (my !== state.token) return;
      var box = $('#results'); box.textContent = '';
      box.appendChild(el('div', 'empty', 'Could not reach the search server. Is it still running?')); solo(true);
    });
  }

  function select(id, scroll, focus) {
    document.querySelectorAll('.card.sel').forEach(function (n) { n.classList.remove('sel'); n.removeAttribute('aria-current'); });
    var c = document.querySelector('.card[data-id="' + id + '"]'); if (c) { c.classList.add('sel'); c.setAttribute('aria-current', 'true'); }
    var my = ++state.pv, box = $('#preview');
    state.current = null; box.textContent = '';
    var wait = el('div', 'pv-state', 'Loading preview...'); wait.setAttribute('role', 'status'); box.appendChild(wait);
    function failed(why) {
      if (my !== state.pv) return;
      box.textContent = '';
      var e = el('div', 'pv-state bad'); e.setAttribute('role', 'alert');
      e.appendChild(el('strong', '', 'Could not load this skill\'s preview. '));
      e.appendChild(el('span', '', why + ' What you see here is not a skill: nothing is shown so you do not read the wrong one.'));
      var rb = el('button', 'btn', 'Try again'); rb.type = 'button';
      rb.addEventListener('click', function () { select(id, false, true); });
      e.appendChild(rb); box.appendChild(e);
    }
    fetch('/api/skill/' + id).then(function (r) {
      if (!r.ok) throw new Error('The server answered ' + r.status + '.');
      return r.json();
    }).then(function (s) {
      if (my !== state.pv) return;
      if (!s || s.error) throw new Error('The skill was not found.');
      state.current = s; renderPreview();
      if (scroll && window.matchMedia('(max-width: 960px)').matches) $('#preview').scrollIntoView({ behavior: 'smooth' });
      if (focus) { box.focus(); }
    }).catch(function (e) { failed(e && e.message ? e.message : 'The server could not be reached.'); });
  }

  function renderPreview() {
    var s = state.current, box = $('#preview'); box.textContent = '';
    if (!s) return;
    var head = el('div', 'pv-head');
    head.appendChild(el('h2', '', s.name));
    var repo = el('div', 'repo'); var a = el('a', '', s.repo + ' / ' + s.path);
    a.href = 'https://github.com/' + s.repo + '/blob/HEAD/' + s.path; a.target = '_blank'; a.rel = 'noopener noreferrer';
    repo.appendChild(a); head.appendChild(repo);
    var bar = el('div', 'actions');
    var dl = el('a', 'btn primary', 'Download SKILL.md'); dl.href = '/download/' + s.id; guardDownload(dl, s.risk); bar.appendChild(dl);
    if (s.n_files || s.n_dirs) {
      var fd = el('a', 'btn', s.n_files_included ? 'Download folder (' + (s.n_files_included + 1) + ' files)' : 'Download folder'); fd.href = '/download-folder/' + s.id; guardDownload(fd, s.risk); bar.appendChild(fd);
    }
    var cp = el('button', 'btn', 'Copy'); cp.type = 'button';
    cp.addEventListener('click', function () {
      navigator.clipboard.writeText(s.content || '').then(function () { cp.textContent = 'Copied'; setTimeout(function () { cp.textContent = 'Copy'; }, 1400); });
    });
    bar.appendChild(cp);
    var seg = el('span', 'seg');
    [['Rendered', false], ['Raw', true]].forEach(function (p) {
      var b = el('button', state.raw === p[1] ? 'on' : '', p[0]); b.type = 'button';
      b.addEventListener('click', function () { state.raw = p[1]; renderPreview(); });
      seg.appendChild(b);
    });
    bar.appendChild(seg);
    head.appendChild(bar); box.appendChild(head);
    if (s.risk && s.risk.length) box.appendChild(riskNote(s.risk, false));
    var body = el('div', 'pv-body');
    if (state.raw) { var pre = el('pre', 'raw'); pre.textContent = s.content || ''; body.appendChild(pre); }
    else body.innerHTML = window.GitSkillsMd.md(s.content || '');
    if (s.n_files || s.n_dirs) { box.appendChild(el('div', 'files', '')); loadFiles(s.id, box.lastChild); }
    box.appendChild(body);
  }

  function loadFiles(id, holder) {
    fetch('/api/files/' + id).then(function (r) { return r.json(); }).then(function (d) {
      if (!state.current || state.current.id !== id) return;
      holder.appendChild(el('div', 'files-title', 'Skill code & supporting files'));
      var list = el('div', 'files-list'); holder.appendChild(list);
      var view = el('pre', 'file-view'); view.hidden = true; holder.appendChild(view);
      d.files.forEach(function (f) {
        var row = el('div', 'file-row');
        if (f.dir) {
          row.appendChild(el('span', 'file-missing', f.name + '/  (sub-folder, not in dataset) - '));
          var da = el('a', '', 'open on GitHub'); da.href = d.folder_url + '/' + encodeURI(f.name); da.target = '_blank'; da.rel = 'noopener noreferrer';
          row.appendChild(da); list.appendChild(row); return;
        }
        var label = f.name + '  (' + num(f.size) + ' bytes)';
        if (f.included) {
          var b = el('button', 'file-btn', label); b.type = 'button';
          b.addEventListener('click', function () {
            fetch('/api/file/' + id + '?name=' + encodeURIComponent(f.name)).then(function (r) { return r.json(); }).then(function (x) {
              view.textContent = x.content || ''; view.hidden = false; view.scrollIntoView({ block: 'nearest' });
            });
          });
          row.appendChild(b);
        } else {
          row.appendChild(el('span', 'file-missing', label + ' - not in dataset, '));
          var a = el('a', '', 'view on GitHub'); a.href = d.folder_url; a.target = '_blank'; a.rel = 'noopener noreferrer';
          row.appendChild(a);
        }
        list.appendChild(row);
      });
    }).catch(function () {
      if (state.current && state.current.id === id) holder.appendChild(el('div', 'files-title', 'Could not load the file list for this skill.'));
    });
  }

  function renderStars() {
    document.querySelectorAll('#f-stars button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.v === state.stars ? 'true' : 'false');
    });
  }

  function toggleSel(kind, value, on) {
    var list = state.sel[kind], i = list.indexOf(value);
    if (on && i < 0) list.push(value);
    if (!on && i >= 0) list.splice(i, 1);
    search();
  }

  function renderFacet(kind) {
    var box = $('#f-' + kind + '-list'), find = $('#find-' + kind);
    var rows = state.facets[kind], sel = state.sel[kind], open = state.open[kind];
    var needle = state.find[kind].toLowerCase();
    box.textContent = '';
    find.hidden = !(open && rows.length > 12);
    var shown;
    if (open) {
      shown = rows.filter(function (r) { return !needle || r.value.toLowerCase().indexOf(needle) >= 0; });
    } else {
      shown = rows.slice(0, TOP);
      rows.forEach(function (r) { if (sel.indexOf(r.value) >= 0 && shown.indexOf(r) < 0) shown.push(r); });
    }
    var list = el('div', 'flist' + (open ? ' scroll' : ''));
    shown.forEach(function (r) {
      var lab = el('label', 'frow'); lab.title = r.value;
      var cb = document.createElement('input'); cb.type = 'checkbox'; cb.value = r.value; cb.checked = sel.indexOf(r.value) >= 0;
      cb.addEventListener('change', function () { toggleSel(kind, r.value, cb.checked); });
      lab.appendChild(cb); lab.appendChild(el('span', 't', r.value)); lab.appendChild(el('span', 'n', num(r.n)));
      list.appendChild(lab);
    });
    if (!shown.length) list.appendChild(el('div', 'fnone', rows.length ? 'No match' : 'None in the data'));
    box.appendChild(list);
    if (rows.length > TOP) {
      var more = el('button', 'linkbtn fmore', open ? 'Show fewer' : 'Show all ' + num(rows.length));
      more.type = 'button'; more.setAttribute('aria-expanded', open ? 'true' : 'false');
      more.addEventListener('click', function () {
        state.open[kind] = !state.open[kind]; state.find[kind] = ''; find.value = ''; renderFacet(kind);
        if (state.open[kind] && !find.hidden) find.focus();
      });
      box.appendChild(more);
    }
  }

  function activeFilters() {
    var n = (state.stars ? 1 : 0) + state.sel.license.length + state.sel.language.length;
    ['#f-scripts', '#f-code', '#f-bulk'].forEach(function (s) { if ($(s).checked) n++; });
    if (statusChanged()) n++;
    if ($('#f-risk').value) n++;
    if (FIELDS.some(function (f) { return !$('#in-' + f).checked; })) n++;
    return n;
  }

  function updateSideCount() {
    var n = activeFilters(), b = $('#side-n');
    b.textContent = n; b.classList.toggle('on', n > 0);
  }

  function scopeCounts(my) {
    var q = $('#q').value.trim();
    FIELDS.forEach(function (f) { $('#cnt-' + f).textContent = ''; });
    if (!q) return;
    fetch('/api/fieldcounts?' + params().toString()).then(function (r) { return r.json(); }).then(function (c) {
      if (my !== state.token) return;
      FIELDS.forEach(function (f) { $('#cnt-' + f).textContent = num(c[f] || 0); });
    }).catch(function () {});
  }

  function statusChanged() {
    return !(state.status.length === 1 && state.status[0] === 'kept');
  }

  // Poisoned-skill counts follow the Database Split boxes that are ticked (Unique only by default).
  function renderRiskCounts() {
    var by = state.facets.riskByStatus || {};
    var sum = function (k) {
      return state.status.reduce(function (t, s) { return t + ((by[s] || {})[k] || 0); }, 0);
    };
    var tot = sum('all');
    $('#risk-n').textContent = tot ? num(tot) : '0';
    ['c1', 'c2', 'c3', 'c4', 'c5', 'c6'].forEach(function (c) {
      var n = sum(c);
      $('#risk-n-' + c).textContent = num(n);
    });
  }

  function renderStatus() {
    var box = $('#f-status-list');
    box.textContent = '';
    (state.facets.status || []).forEach(function (st) {
      var lab = el('label', 'frow'); lab.title = st.hint || '';
      var cb = document.createElement('input'); cb.type = 'checkbox'; cb.value = st.value;
      cb.checked = state.status.indexOf(st.value) >= 0;
      cb.addEventListener('change', function () {
        state.status = state.status.filter(function (v) { return v !== st.value; });
        if (cb.checked) state.status.push(st.value);
        if (!state.status.length) { state.status = ['kept']; renderStatus(); }  // never leave it empty: fall back to the main library
        renderRiskCounts();
        search();
      });
      lab.appendChild(cb);
      lab.appendChild(el('span', 't', st.label));
      lab.appendChild(el('span', 'n', num(st.n)));
      box.appendChild(lab);
    });
  }

  function setRisk(v) {
    v = (v === 'only' || v === 'hide' || /^only:c[1-6]$/.test(v || '')) ? v : '';
    $('#f-risk').value = v;
    $('#f-risk-only').checked = v.indexOf('only') === 0;
    $('#f-risk-hide').checked = v === 'hide';
    ['c1', 'c2', 'c3', 'c4', 'c5', 'c6'].forEach(function (c) { $('#f-risk-' + c).checked = v === 'only:' + c; });
  }

  function clearFilters() {
    state.stars = ''; state.sel = { license: [], language: [] };
    state.find = { license: '', language: '' };
    KINDS.forEach(function (k) { $('#find-' + k).value = ''; renderFacet(k); });
    ['#f-scripts', '#f-code', '#f-bulk'].forEach(function (s) { $(s).checked = false; });
    state.status = ['kept']; renderStatus(); renderRiskCounts();
    setRisk('');
    FIELDS.forEach(function (f) { $('#in-' + f).checked = true; });
    renderStars(); search();
  }

  function init() {
    var chips = $('#chips');
    EXAMPLES.forEach(function (t) {
      var b = el('button', 'chip', t); b.type = 'button';
      b.addEventListener('click', function () { $('#q').value = t; search(); });
      chips.appendChild(b);
    });
    var p = new URLSearchParams(location.search);
    $('#q').value = p.get('q') || '';
    $('#f-scripts').checked = p.get('scripts') === '1';
    $('#f-code').checked = p.get('code') === '1';
    $('#f-bulk').checked = p.get('hide_bulk') === '1';
    state.status = p.getAll('status').filter(Boolean);
    if (!state.status.length) state.status = p.get('dups') === '1' ? ['kept', 'near_duplicate'] : ['kept'];
    setRisk(p.get('risk'));
    var inParam = (p.get('in') || '').split(',');
    var useAll = !FIELDS.some(function (f) { return inParam.indexOf(f) >= 0; });
    FIELDS.forEach(function (f) { $('#in-' + f).checked = useAll || inParam.indexOf(f) >= 0; });

    var lim = p.get('limit');
    if (lim && Array.prototype.some.call($('#f-limit').options, function (o) { return (o.value || o.text) === lim; })) $('#f-limit').value = lim;
    state.stars = p.get('min_stars') || '';
    state.sel.license = p.getAll('license').filter(Boolean);
    state.sel.language = p.getAll('language').filter(Boolean);
    renderStars();

    fetch('/api/facets').then(function (r) { return r.json(); }).then(function (f) {
      $('#total').textContent = num(f.all_total || f.total) + ' skills indexed';
      state.facets.status = f.statuses || [];
      renderStatus();
      state.facets.riskByStatus = f.risk_by_status || {};
      if (!f.risky) { $('#f-risk-only').disabled = true; $('#f-risk-hide').disabled = true; }
      renderRiskCounts();
      state.facets.license = f.licenses.filter(function (r) { return r.value; });
      state.facets.language = f.languages.filter(function (r) { return r.value; });
      KINDS.forEach(renderFacet);
      search();
    });

    KINDS.forEach(function (k) {
      $('#find-' + k).addEventListener('input', function (e) { state.find[k] = e.target.value; renderFacet(k); });
    });
    document.querySelectorAll('#f-stars button').forEach(function (b) {
      b.addEventListener('click', function () { state.stars = b.dataset.v; renderStars(); search(); });
    });
    ['only', 'hide'].forEach(function (v) {
      $('#f-risk-' + v).addEventListener('change', function (e) { setRisk(e.target.checked ? v : ''); search(); });
    });
    ['c1', 'c2', 'c3', 'c4', 'c5', 'c6'].forEach(function (c) {  // sub-filters of "Keep only poisoned skills"
      $('#f-risk-' + c).addEventListener('change', function (e) { setRisk(e.target.checked ? 'only:' + c : 'only'); search(); });
    });
    $('#f-clear').addEventListener('click', clearFilters);
    $('#side-toggle').addEventListener('click', function () {
      var on = $('#side').classList.toggle('open');
      $('#side-toggle').setAttribute('aria-expanded', on ? 'true' : 'false');
    });

    $('#form').addEventListener('submit', function (e) { e.preventDefault(); clearTimeout(state.timer); search(); });
    $('#q').addEventListener('input', function () { clearTimeout(state.timer); state.timer = setTimeout(search, $('#f-limit').value === 'max' ? 800 : 320); });
    ['#f-limit', '#f-scripts', '#f-code', '#f-bulk'].forEach(function (s) { $(s).addEventListener('change', search); });
    FIELDS.forEach(function (f) {
      $('#in-' + f).addEventListener('change', function (e) {
        if (!FIELDS.some(function (x) { return $('#in-' + x).checked; })) e.target.checked = true;
        search();
      });
    });
    $('#results').addEventListener('click', function (e) {
      if (e.target.closest('a,button,.pick')) return;
      var c = e.target.closest('.card'); if (c) select(c.dataset.id, true);
    });
    $('#results').addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var t = e.target, c = t.closest && t.closest('.card');
      if (!c) return;
      if (t === c || (e.key === 'Enter' && t.closest('.match'))) { e.preventDefault(); select(c.dataset.id, true, true); }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'SELECT') { e.preventDefault(); $('#q').focus(); }
    });
  }
  init();
})();
