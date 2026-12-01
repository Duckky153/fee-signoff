// The page: one recorded run, drawn from data/page.json only. No browser storage; it fetches only its own data.
(function () {
  'use strict';
  var page = null;
  var state = { view: 'run', run: 'main', row: null, replyOpen: false };
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var usd = function (s) { var neg = String(s).charAt(0) === '-'; var p = String(s).replace('-', '').split('.'); return (neg ? '-$' : '$') + Number(p[0]).toLocaleString('en-US') + '.' + p[1]; };
  var mmss = function (t) { var s = Math.round(t); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); };

  function view() { return page.views[state.run] || page.views.main; }

  function drawRun() {
    var v = view();
    $('qsmall').textContent = 'Question · books as of ' + v.as_of_words;
    $('question').textContent = v.question;
    $('steps').innerHTML = v.steps.map(function (s) { return '<li><span class="srv">' + esc(s.server) + '</span>' + esc(s.text) + '</li>'; }).join('');
    var r = state.replyOpen || !v.reply_more ? v.reply : v.reply_short;
    $('reply').innerHTML = '“' + esc(r) + (v.reply_more && !state.replyOpen ? '…” <button id="more" aria-expanded="false">more</button>' : '”');
    var more = $('more');
    if (more) more.onclick = function () { state.replyOpen = true; drawRun(); };
    var sum = page.summary;
    var rows = state.run === 'main' ? sum.check_rows : null;
    $('checks').hidden = !rows;
    $('checks').innerHTML = rows ? '<div class="lab">' + esc(sum.check_label) + '</div>' + rows.map(function (c) {
      return '<div class="crow' + (c.ok ? '' : ' no') + '"><span class="box" aria-hidden="true"></span>' + esc(c.text) + '</div>';
    }).join('') : '';
    var links = ['<a href="#conversation">Whole conversation</a>'];
    if (state.run === 'main' && page.views.second) links.push('<a href="#second-quarter">A line that does not tie</a>');

    $('links').innerHTML = links.join('');
    var f = $('file');
    $('openfile').setAttribute('href', v.file || '#');
    if (v.file) {
      $('nofile').hidden = true; f.hidden = false;
      if (f.getAttribute('src') !== v.file) { f.setAttribute('src', v.file); } else { wireFile(); }
    } else {
      f.hidden = true; $('nofile').hidden = false;
      $('nofile').textContent = 'No file was written in this run.';
    }
    var first = state.run === 'second' && v.note;
    $('notefirst').hidden = !first;
    if (first) $('notefirst').innerHTML = '<div class="note-label">The question, as saved in outbox/</div><pre>' + esc(v.note) + '</pre>';
    if (v.note && !first) { $('note').hidden = false; $('notetext').textContent = v.note; } else { $('note').hidden = true; }
    $('result').textContent = state.run === 'second' && v.line ? v.line : state.run === 'practice' ? v.label : page.summary.result_line;
    var head = $('viewhead');
    if (state.run === 'second') {
      head.hidden = false;
      head.innerHTML = '<a class="back" href="#run">Back to the main run</a>' + (v.miss_line ? '<span class="amber">' + esc(v.miss_line) + '</span> ' : '') +
        esc(v.caption || '');
    } else if (state.run === 'practice') {
      head.hidden = false;
      head.innerHTML = '<a class="back" href="#run">Back to the main run</a>' + esc(v.label);
    } else { head.hidden = true; }
  }

  function wireFile() {
    var f = $('file');
    var doc = f.contentDocument;
    if (!doc || !doc.body) return;
    if (!doc.getElementById('pg-style')) {
      var st = doc.createElement('style');
      st.id = 'pg-style';
      var base = location.href.replace(/[#?].*$/, '').replace(/[^/]*$/, '');
      st.textContent = '@font-face{font-family:Aspekta;font-weight:450;src:url(' + base + 'fonts/Aspekta-450.woff2) format("woff2")}' +
        '@font-face{font-family:Aspekta;font-weight:550;src:url(' + base + 'fonts/Aspekta-550.woff2) format("woff2")}' +
        'thead tr{background:#08120C} th+th{box-shadow:-1px 0 0 0 #08120C} tr[data-row]:focus-visible{outline:2px solid #386C5C;outline-offset:-2px} tr[data-row]{cursor:pointer} tr[data-row]:hover td{background:#F8FCFC} tr.pg-open td{background:#F4F4F5}' +
        ' tr.pg-detail td{background:#FDFDFC;font-size:13px;color:#08120C;padding:10px 12px} .pg-k{color:#505A55} mark{background:#82FA9A}';
      doc.head.appendChild(st);
      var toggle = function (tr) {
        var n = Number(tr.getAttribute('data-row'));
        location.hash = state.row === n ? viewHash() : '#row-' + n;
      };
      doc.addEventListener('click', function (e) {
        var tr = e.target.closest && e.target.closest('tr[data-row]');
        if (tr) toggle(tr);
      });
      doc.addEventListener('keydown', function (e) {
        var tr = e.target.closest && e.target.closest('tr[data-row]');
        if (tr && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggle(tr); }
      });
      var trs = doc.querySelectorAll('tr[data-row]');
      for (var k = 0; k < trs.length; k++) { trs[k].setAttribute('tabindex', '0'); trs[k].setAttribute('role', 'button'); }
    }
    var old = doc.querySelectorAll('.pg-detail, .pg-open');
    for (var i = 0; i < old.length; i++) { if (old[i].classList.contains('pg-detail')) old[i].remove(); else old[i].classList.remove('pg-open'); }
    if (state.row) {
      var tr = doc.querySelector('tr[data-row="' + state.row + '"]');
      var r = view().rows[state.row - 1];
      if (tr && r) {
        tr.classList.add('pg-open');
        var text = esc(r.clause_text);
        r.quoted.forEach(function (q) { text = text.split(esc(q)).join('<mark>' + esc(q) + '</mark>'); });
        var lines = [];
        if (!r.ties && r.miss_line) lines.push('<b>' + esc(r.miss_line) + '</b>');
        lines.push('<span class="pg-k">Working</span> ' + esc(r.working));
        lines.push('<span class="pg-k">Clause ' + esc(r.clause) + '</span><br>' + text.replace(/\n/g, '<br>'));
        lines.push('<span class="pg-k">Booked</span> ' + (r.booked_entry ? 'entry ' + esc(r.booked_entry) + ', ' + usd(r.booked) : 'no entry, counted as $0.00'));
        var d = doc.createElement('tr');
        d.className = 'pg-detail';
        // The detail spans the row's own columns and never widens them (width 0, then the cell's full width).
        d.innerHTML = '<td colspan="' + tr.children.length + '"><div style="width:0;min-width:100%">' + lines.join('<br>') + '</div></td>';
        tr.parentNode.insertBefore(d, tr.nextSibling);
      }
    }
    f.style.height = '0px';
    f.style.height = doc.documentElement.scrollHeight + 'px';
  }

  function viewHash() { return state.run === 'second' ? '#second-quarter' : state.run === 'practice' ? '#practice' : '#run'; }

  function overlay(title, html) {
    $('overlay-title').textContent = title;
    $('overlay-body').innerHTML = html;
    $('overlay').hidden = false;
    $('close').focus();
  }

  function drawConversation() {
    var v = view();
    var items = v.conversation.map(function (c, i) {
      var who = c.kind === 'call' ? c.server + ' · ' + c.tool : c.kind === 'result' ? c.server + ' replied' + (c.error ? ' (refused)' : '') :
        c.kind === 'reply' ? 'Claude' : 'Skill';
      var body = c.kind === 'reply' || c.kind === 'skill' ? '<div>' + esc(c.text) + '</div>' :
        '<button class="fold' + (c.error ? ' err' : '') + '" data-i="' + i + '" aria-expanded="false">' + esc(c.summary || c.text) + '</button><div class="full" hidden></div>';
      return '<li><span class="t">' + mmss(c.t) + '</span><div><div class="who">' + esc(who) + '</div>' + body + '</div></li>';
    });
    overlay('Whole conversation', '<p>The question: “' + esc(v.question) + '” · books as of ' + esc(v.as_of_words) +
      '. The model’s thinking is left out here and in the published transcript.</p><ul class="conv">' + items.join('') + '</ul>');
    var btns = $('overlay-body').querySelectorAll('button.fold');
    for (var i = 0; i < btns.length; i++) {
      btns[i].onclick = function () {
        var c = v.conversation[Number(this.getAttribute('data-i'))];
        var full = this.nextSibling;
        if (full.hidden) { full.innerHTML = '<pre>' + esc(c.full) + '</pre>'; full.hidden = false; this.setAttribute('aria-expanded', 'true'); }
        else { full.hidden = true; this.setAttribute('aria-expanded', 'false'); }
      };
    }
  }

  function drawTested() {
    var s = page.summary.sheet;
    if (!s) { overlay('How it was tested', '<p>The test has not run yet. Method: README.</p><p><a href="#practice">The practice fund the skill was built on</a></p>'); return; }
    var t1 = '<table><tr><th></th><th>The AI reading</th><th>Pattern rules, no AI</th></tr>' + s.rows.map(function (r) {
      return '<tr><td>' + esc(r[0]) + '</td><td>' + esc(r[1]) + '</td><td>' + esc(r[2]) + '</td></tr>'; }).join('') + '</table>';
    var t2 = '<table>' + s.quarters.map(function (r) { return '<tr><td>' + esc(r[0]) + '</td><td>' + esc(r[1]) + '</td><td>' + esc(r[2]) + '</td></tr>'; }).join('') + '</table>';
    overlay('How it was tested', '<div class="tested"><div class="cap">A FUND IT HAD NEVER SEEN</div>' + t1 + '<p>' + esc(s.line) + '</p>' +
      '<div class="cap">THE TWO QUARTERS</div>' + t2 + '<p><a href="#practice">The practice fund the skill was built on</a></p>' +
      '<p><a href="https://github.com/Duckky153/fee-signoff#how-it-was-tested">Method and every miss: README</a></p></div>');
  }

  function drawProcedure() {
    var lines = page.procedure.split('\n');
    var html = '', list = false;
    lines.forEach(function (ln, i) {
      if (i === 0 && ln.indexOf('# ') === 0) return;
      if (ln.indexOf('## ') === 0) { if (list) { html += '</ol>'; list = false; } html += '<h3>' + esc(ln.slice(3)) + '</h3>'; }
      else if (/^\d+\. /.test(ln)) { if (!list) { html += '<ol>'; list = true; } html += '<li>' + esc(ln.replace(/^\d+\. /, '')) + '</li>'; }
      else if (ln.trim()) { if (list) { html += '</ol>'; list = false; } html += '<p>' + esc(ln) + '</p>'; }
    });
    if (list) html += '</ol>';
    overlay((lines[0] || '').replace(/^# /, ''), '<div class="proc">' + html + '</div>');
  }

  function route() {
    var h = location.hash.replace('#', '') || 'run';
    $('overlay').hidden = true;
    state.row = null;
    if (h === 'second-quarter' && page.views.second) { state.run = 'second'; }
    else if (h === 'practice' && page.views.practice) { state.run = 'practice'; }
    else if (/^row-\d+$/.test(h)) { state.row = Number(h.slice(4)); }
    else if (h === 'run') { state.run = 'main'; }
    drawRun();
    if (h === 'conversation') drawConversation();
    if (h === 'tested') drawTested();
    if (h === 'procedure') drawProcedure();
  }

  function apply(s) {
    // The film hook: the same state always draws the same page.
    state.run = s.run || 'main'; state.row = s.row || null; state.replyOpen = !!s.replyOpen;
    drawRun();
    var steps = $('steps').children;
    if (typeof s.stepsShown === 'number') for (var i = 0; i < steps.length; i++) steps[i].style.visibility = i < s.stepsShown ? 'visible' : 'hidden';
    $('file').style.visibility = s.fileShown === false ? 'hidden' : 'visible';
    $('overlay').hidden = true;
    if (s.panel === 'conversation') drawConversation();
    if (s.panel === 'tested') drawTested();
  }

  $('file').addEventListener('load', wireFile);
  $('close').onclick = function () { location.hash = viewHash(); };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !$('overlay').hidden) $('close').onclick(); });
  window.addEventListener('resize', wireFile);
  fetch('data/page.json').then(function (r) { return r.json(); }).then(function (p) {
    page = p;
    $('intro').textContent = p.summary.intro;
    $('result').textContent = p.summary.result_line;
    if (p.standin) { $('standin').hidden = false; $('standin').textContent = 'Stand-in: practice runs, shown until the test fund’s run is recorded. Not a result.'; }
    window.addEventListener('hashchange', route);
    route();
    if (/[?&]film=1/.test(location.search)) { window.__app = { apply: apply }; import('./film.js').catch(function () {}); }
  });
})();
