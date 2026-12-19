/* BizLibrary SCIM API v1.2 docs — client-side interactions (no live API calls) */
(function () {
  'use strict';
  var DATA = JSON.parse(document.getElementById('spec-data').textContent);
  var BASE = DATA.baseUrl;
  var ops = DATA.ops;
  var byId = {};
  ops.forEach(function (o) { byId[o.id] = o; });

  // Pair each x-api-key route with its OAuth twin (same method, path with/without /oauth/)
  var twin = {};
  ops.forEach(function (o) {
    var other = o.oauth ? o.path.replace('/scim/v2/oauth/', '/scim/v2/') : o.path.replace('/scim/v2/', '/scim/v2/oauth/');
    var t = ops.find(function (x) { return x.method === o.method && x.path === other; });
    if (t) twin[o.id] = t.id;
  });

  var state = { auth: 'apikey', lang: 'curl', active: ops[0].id, values: {}, respEx: 0 };

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function familyKey(op) { return op.method + ' ' + op.path.replace('/scim/v2/oauth/', '/scim/v2/'); }
  function defaults(op) {
    var v = { billing_id: 'YOUR_BILLING_ID', resource_type: 'users', id: 'YOUR_SYNC_GUID', bodyIdx: null, filter: '' };
    op.params.forEach(function (p) { if (p.enum && p.enum.length) v[p.name] = p.enum[0]; });
    return v;
  }
  function vals(op) { var k = familyKey(op); if (!state.values[k]) state.values[k] = defaults(op); return state.values[k]; }
  function bodyIdx(op) {
    var v = vals(op);
    if (v.bodyIdx !== null && v.bodyIdx !== undefined) return v.bodyIdx;
    var rt = (v.resource_type || '').toLowerCase().replace(/s$/, '');
    var i = op.bodyExamples.findIndex(function (x) { return rt && x.name.toLowerCase().indexOf(rt) === 0; });
    return i >= 0 ? i : 0;
  }

  // The endpoint shown in the console: the active one, or its twin when the auth mode differs
  function shownOp() {
    var op = byId[state.active] || ops[0];
    var wantOauth = state.auth === 'oauth';
    if (op.oauth !== wantOauth && twin[op.id]) return byId[twin[op.id]];
    return op;
  }

  function buildUrl(op) {
    var v = vals(op);
    var path = op.path.replace(/\{([^}]+)\}/g, function (_, n) {
      var val = (v[n] || '').trim();
      return val ? encodeURI(val) : '{' + n + '}';
    });
    return BASE + path;
  }

  function buildBody(op) {
    if (!op.bodyExamples || !op.bodyExamples.length) return null;
    var v = vals(op);
    var ex = op.bodyExamples[Math.min(bodyIdx(op), op.bodyExamples.length - 1)];
    var body = JSON.parse(JSON.stringify(ex.value));
    if (v.filter && body && typeof body === 'object' && !Array.isArray(body)) body.filter = v.filter;
    return body;
  }

  function authHeaderLines(kind) {
    if (state.auth === 'oauth') return { name: 'Authorization', value: 'Bearer YOUR_OAUTH_TOKEN' };
    return { name: 'x-api-key', value: 'YOUR_API_KEY' };
  }

  function snippet(op, lang) {
    var url = buildUrl(op);
    var body = buildBody(op);
    var h = authHeaderLines();
    var m = op.method;
    var json = body ? JSON.stringify(body, null, 2) : null;
    if (lang === 'curl') {
      var s = 'curl -X ' + m + ' "' + url + '" \\\n  -H "' + h.name + ': ' + h.value + '" \\\n  -H "Accept: application/json"';
      if (json) s += ' \\\n  -H "Content-Type: application/json" \\\n  -d \'' + json.replace(/\n/g, '\n  ') + '\'';
      return s;
    }
    if (lang === 'csharp') {
      var cs = 'using System.Net.Http;\nusing System.Text;\n\nusing var client = new HttpClient();\nvar request = new HttpRequestMessage(HttpMethod.' + (m.charAt(0) + m.slice(1).toLowerCase()) + ',\n    "' + url + '");\n';
      cs += 'request.Headers.TryAddWithoutValidation("' + h.name + '", "' + h.value + '");\nrequest.Headers.Accept.ParseAdd("application/json");\n';
      if (json) cs += 'request.Content = new StringContent(\n    @"' + json.replace(/"/g, '""').replace(/\n/g, '\n    ') + '",\n    Encoding.UTF8, "application/json");\n';
      cs += '\nvar response = await client.SendAsync(request);\nvar payload = await response.Content.ReadAsStringAsync();\nConsole.WriteLine(payload);';
      return cs;
    }
    if (lang === 'node') {
      var nd = 'const response = await fetch("' + url + '", {\n  method: "' + m + '",\n  headers: {\n    "' + h.name + '": "' + h.value + '",\n    "Accept": "application/json"' + (json ? ',\n    "Content-Type": "application/json"' : '') + '\n  }';
      if (json) nd += ',\n  body: JSON.stringify(' + json.replace(/\n/g, '\n  ') + ')';
      nd += '\n});\n\nconst data = await response.json();\nconsole.log(data);';
      return nd;
    }
    // python
    var py = 'import requests\n\nurl = "' + url + '"\nheaders = {\n    "' + h.name + '": "' + h.value + '",\n    "Accept": "application/json",\n}\n';
    if (json) {
      var pjson = json.replace(/\btrue\b/g, 'True').replace(/\bfalse\b/g, 'False').replace(/\bnull\b/g, 'None');
      py += 'payload = ' + pjson.replace(/\n/g, '\n') + '\n\nresponse = requests.' + m.toLowerCase() + '(url, headers=headers, json=payload)\n';
    } else {
      py += '\nresponse = requests.' + m.toLowerCase() + '(url, headers=headers)\n';
    }
    py += 'print(response.status_code)\nprint(response.json())';
    return py;
  }

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  function renderConsole() {
    var active = byId[state.active] || ops[0];
    var op = shownOp();
    var mEl = $('#conMethod');
    mEl.textContent = op.method;
    mEl.className = 'm m-' + op.method.toLowerCase();
    $('#conPath').textContent = op.path;
    $('#snippet').querySelector('code').textContent = snippet(op, state.lang);

    var note = $('#familyNote');
    if (op.id !== active.id) {
      note.innerHTML = 'Showing the ' + (op.oauth ? 'OAuth Bearer' : 'x-api-key') + ' twin of the selected endpoint.';
    } else if (op.oauth !== (state.auth === 'oauth')) {
      note.textContent = '';
    } else {
      note.textContent = op.oauth ? 'OAuth route · Authorization: Bearer token' : 'Standard route · x-api-key header';
    }

    var sel = $('#respEx');
    var r = op.responses[0];
    var exs = r ? r.examples : [];
    $('#respCode').textContent = r ? r.code : '—';
    var key = op.id;
    if (sel.dataset.for !== key) {
      sel.innerHTML = exs.map(function (x, i) { return '<option value="' + i + '">' + esc(x.name) + '</option>'; }).join('');
      sel.dataset.for = key;
      sel.hidden = exs.length < 2;
      state.respEx = 0;
    }
    var ex = exs[Math.min(state.respEx, Math.max(exs.length - 1, 0))];
    $('#respPreview').querySelector('code').textContent = ex ? JSON.stringify(ex.value, null, 2) : (r ? r.description : '');

    $$('.side-link[data-op]').forEach(function (a) { a.classList.toggle('active', a.dataset.op === active.id); });
    $$('.op[data-op]').forEach(function (c) { c.classList.toggle('active-op', c.dataset.op === active.id); });
    renderBuilders();
  }

  function renderBuilders() {
    $$('.builder').forEach(function (b) {
      var op = byId[b.dataset.builder];
      if (op) b.querySelector('[data-url]').textContent = op.method + '  ' + buildUrl(op);
    });
  }

  function syncBuilderInputs(opId) {
    var op = byId[opId];
    var b = $('.builder[data-builder="' + opId + '"]');
    if (!op || !b) return;
    var v = vals(op);
    $$('[data-param]', b).forEach(function (el) { if (el.value !== v[el.dataset.param]) el.value = v[el.dataset.param] || ''; });
    var be = $('[data-bodyex]', b); if (be) be.value = String(bodyIdx(op));
    var f = $('[data-filter]', b); if (f && f.value !== v.filter) f.value = v.filter || '';
  }

  function setAuth(mode) {
    state.auth = mode;
    $$('[data-auth-mode]').forEach(function (b) {
      var on = b.dataset.authMode === mode;
      b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $$('[data-auth-card]').forEach(function (c) { c.classList.toggle('on', c.dataset.authCard === mode); });
    // Dim sidebar entries from the other auth family (still clickable)
    $$('.side-link[data-op]').forEach(function (a) {
      var op = byId[a.dataset.op];
      a.classList.toggle('dim', !!op && op.oauth !== (mode === 'oauth'));
    });
    state.respEx = 0;
    var sel = $('#respEx'); sel.dataset.for = '';
    renderConsole();
  }

  function setActive(id, scrollConsole) {
    if (!byId[id]) return;
    state.active = id;
    $('#respEx').dataset.for = '';
    renderConsole();
  }

  // Auth toggles
  $$('[data-auth-mode]').forEach(function (b) { b.addEventListener('click', function () { setAuth(b.dataset.authMode); }); });

  // Language tabs
  $$('.lang').forEach(function (b) {
    b.addEventListener('click', function () {
      state.lang = b.dataset.lang;
      $$('.lang').forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-selected', on ? 'true' : 'false'); });
      renderConsole();
    });
  });
  $('#respEx').addEventListener('change', function () { state.respEx = parseInt(this.value, 10) || 0; renderConsole(); });

  // Copy helpers
  function copyText(text, btn) {
    var done = function () { var old = btn.textContent; btn.textContent = 'Copied!'; setTimeout(function () { btn.textContent = old; }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(text); done(); });
    } else { fallback(text); done(); }
  }
  function fallback(text) {
    var ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
  }
  $$('[data-copy-base]').forEach(function (b) { b.addEventListener('click', function () { copyText(BASE, b); }); });
  $('#copySnippet').addEventListener('click', function () { copyText($('#snippet').textContent, this); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-copy-url]');
    if (!b) return;
    var op = byId[b.closest('.builder').dataset.builder];
    copyText(buildUrl(op), b);
  });

  // Builder inputs
  $$('.builder').forEach(function (b) {
    var op = byId[b.dataset.builder];
    vals(op);
    syncBuilderInputs(op.id);
    b.addEventListener('input', function (e) {
      var v = vals(op);
      var t = e.target;
      if (t.dataset.param) { v[t.dataset.param] = t.value; if (t.dataset.param === 'resource_type') v.bodyIdx = null; }
      if (t.hasAttribute('data-bodyex')) v.bodyIdx = parseInt(t.value, 10) || 0;
      if (t.hasAttribute('data-filter')) v.filter = t.value;
      if (state.active !== op.id) state.active = op.id;
      renderConsole();
    });
    b.addEventListener('change', function (e) { if (e.target.tagName === 'SELECT') b.dispatchEvent(new Event('input', { bubbles: false })); });
    b.addEventListener('focusin', function () { if (state.active !== op.id) setActive(op.id); });
  });

  // Example / response tabs inside cards
  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-extab]');
    if (t) {
      var g = t.closest('[data-exgroup]');
      $$('[data-extab]', g).forEach(function (x) { x.classList.toggle('on', x === t); });
      var scope = g.parentElement;
      var panes = Array.prototype.filter.call(scope.children, function (c) { return c.hasAttribute('data-expane'); });
      panes.forEach(function (p) { p.classList.toggle('hide', p.dataset.expane !== t.dataset.extab); });
    }
    var r = e.target.closest('[data-restab]');
    if (r) {
      var rg = r.closest('[data-resgroup]');
      $$('[data-restab]', rg).forEach(function (x) { x.classList.toggle('on', x === r); });
      var card = r.closest('.op');
      $$(':scope > [data-respane]', card).forEach(function (p) { p.classList.toggle('hide', p.dataset.respane !== r.dataset.restab); });
    }
  });

  // Selecting an endpoint (sidebar links, anchors) sets it active and matches auth to its family
  function activateFromHash() {
    var id = decodeURIComponent(location.hash.replace('#', ''));
    if (byId[id]) {
      state.active = id;
      var op = byId[id];
      if (op.oauth !== (state.auth === 'oauth')) { setAuth(op.oauth ? 'oauth' : 'apikey'); return; }
      renderConsole();
    }
  }
  window.addEventListener('hashchange', activateFromHash);
  document.addEventListener('click', function (e) {
    var card = e.target.closest('.op[data-op]');
    if (card && state.active !== card.dataset.op && !e.target.closest('a')) setActive(card.dataset.op);
  });

  // Scroll spy: the endpoint nearest the top becomes active
  var cards = $$('.op[data-op]');
  var ticking = false;
  var lockUntil = 0, lockId = null;
  function lockSpy(id) { lockId = id; lockUntil = Date.now() + 1600; }
  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[href^="#"]');
    if (!a) return;
    var id = decodeURIComponent(a.getAttribute('href').slice(1));
    if (byId[id]) lockSpy(id);
  }, true);
  window.addEventListener('hashchange', function () { var id = decodeURIComponent(location.hash.slice(1)); if (byId[id]) lockSpy(id); });
  function spy() {
    ticking = false;
    var y = parseInt(getComputedStyle(document.documentElement).scrollPaddingTop, 10) || 84;
    var best = null;
    for (var i = 0; i < cards.length; i++) {
      var rect = cards[i].getBoundingClientRect();
      if (rect.top - y <= 40) best = cards[i]; else break;
    }
    if (lockId) {
      if (Date.now() < lockUntil) {
        if (best && best.dataset.op === lockId) lockId = null;
        else { if (state.active !== lockId) setActive(lockId); return; }
      } else lockId = null;
    }
    if (best && best.dataset.op !== state.active) setActive(best.dataset.op);
  }
  window.addEventListener('scroll', function () { if (!ticking) { ticking = true; requestAnimationFrame(spy); } }, { passive: true });

  // Sidebar filter
  var filter = $('#filter');
  filter.addEventListener('input', function () {
    var q = filter.value.trim().toLowerCase();
    var terms = q.split(/\s+/).filter(Boolean);
    var any = false;
    $$('.side-link[data-search]').forEach(function (a) {
      var hay = a.dataset.search;
      var ok = terms.every(function (t) { return hay.indexOf(t) !== -1; });
      a.hidden = !ok;
      if (ok) any = true;
    });
    $$('.side-group[data-group]').forEach(function (g) {
      var visible = $$('.side-link[data-search]', g).some(function (a) { return !a.hidden; });
      g.hidden = !visible;
      var head = $('.side-head', g);
      if (q && head && head.hasAttribute('aria-expanded')) { head.setAttribute('aria-expanded', 'true'); }
    });
    $('#noResults').hidden = any;
  });

  // Collapsible groups
  $$('.side-head[aria-controls]').forEach(function (h) {
    h.addEventListener('click', function () { h.setAttribute('aria-expanded', h.getAttribute('aria-expanded') === 'true' ? 'false' : 'true'); });
  });

  // Mobile drawer
  var sidebar = $('#sidebar'), scrim = $('#scrim'), menuBtn = $('#menuBtn');
  function openDrawer() { sidebar.classList.add('open'); scrim.hidden = false; menuBtn.setAttribute('aria-expanded', 'true'); setTimeout(function () { filter.focus(); }, 50); }
  function closeDrawer() { sidebar.classList.remove('open'); scrim.hidden = true; menuBtn.setAttribute('aria-expanded', 'false'); }
  menuBtn.addEventListener('click', openDrawer);
  $('#closeDrawer').addEventListener('click', closeDrawer);
  scrim.addEventListener('click', closeDrawer);
  sidebar.addEventListener('click', function (e) { if (e.target.closest('.side-link') && window.innerWidth <= 900) closeDrawer(); });

  // Console sheet (tablet/mobile)
  var consoleEl = $('#console'), fab = $('#openConsole');
  fab.addEventListener('click', function () { consoleEl.classList.add('open'); fab.classList.add('hide-fab'); });
  $('#closeConsole').addEventListener('click', function () { consoleEl.classList.remove('open'); fab.classList.remove('hide-fab'); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { closeDrawer(); consoleEl.classList.remove('open'); fab.classList.remove('hide-fab'); } });

  setAuth('apikey');
  activateFromHash();
  renderConsole();
})();
