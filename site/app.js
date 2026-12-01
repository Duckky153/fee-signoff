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
    $('qsmall').textContent = 'The CFO asks Claude (books as of ' + String(v.as_of_words).replace(/ /g, '\u00a0') + '):';
    $('question').textContent = v.question;
    $('steps').innerHTML = v.steps.map(function (s) { return '<li><span class="srv">' + esc(s.server) + '</span>' + esc(s.text) + '</li>'; }).join('');
    // only the reply's first line here; the whole reply is in Whole conversation
    $('reply').innerHTML = '<span class="rk">Claude’s answer:</span> “' + esc(String(v.reply || '').split('\n')[0]) + '”';
    var sum = page.summary;
    var rows = state.run === 'main' ? sum.check_rows : null;
    $('checks').hidden = !rows;
    $('checks').innerHTML = rows ? '<div class="lab">' + esc(sum.check_label) + '</div>' + rows.map(function (c) {
      return '<div class="crow' + (c.ok ? '' : ' no') + '"><span class="box" aria-hidden="true"></span>' + esc(c.text) + '</div>';
    }).join('') : '';
    $('seeq').hidden = !(state.run === 'main' && page.views.second);
    var links = ['<a href="#conversation">Whole conversation</a>'];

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
    // the file comes first in every view; the drafted note or question follows it
    $('notefirst').hidden = true;
    var question = /question/.test(v.note_name || '');
    $('notelabel').textContent = 'The CFO’s draft ' + (question ? 'question' : 'note') + ' to the fund’s accountants (saved in outbox/, not sent)';
    if (v.note) { $('note').hidden = false; $('notetext').textContent = v.note; } else { $('note').hidden = true; }
    $('filecap').innerHTML = v.file ? '<b>The sign-off file the skill wrote.</b> Open any investor’s row to see the working.<br><span class="key">Fee: what the agreement’s terms give. Booked: what the books show.' +
      (state.run === 'second' ? '' : '<span class="rd"> Rate and Days: during / after the investment period.</span>') +
      (v.rows.some(function (x) { return /SL/.test(x.clause); }) ? ' SL\u00a01:\u00a0side\u00a0letter\u00a01.' : '') + '</span>' : '';
    // the headline is the result's first sentence; the rest, and why there is one fee fewer than partners, sit under it
    var full = state.run === 'second' && v.line ? v.line : state.run === 'practice' ? v.label : page.summary.result_line;
    var cut = full.indexOf('. ');
    $('result').textContent = cut > 0 ? full.slice(0, cut + 1) : full;
    var fees = v.rows.filter(function (x) { return x.kind === 'fee'; }).length;
    var gp = v.rows.filter(function (x) { return x.kind === 'gp' && Number(x.fee) === 0; }).length;
    var why = gp === 1 && fees === v.rows.length - 1 ? 'The fund has ' + v.rows.length + ' partners; the GP pays no fee, so ' + fees + ' fees.' : '';
    var flagged = state.run === 'second' && v.miss_line && v.rows.some(function (x) { return !x.ties && v.miss_line.indexOf(x.name) >= 0; });
    var back = state.run === 'main' ? '' : ' <a class="back" href="#run">Back to ' + esc(page.views.main.quarter_words) + '</a>';
    $('resultsub').innerHTML = esc([cut > 0 ? full.slice(cut + 2) : '', flagged ? 'The skill’s file flags it.' : '', why].filter(Boolean).join(' ')) + back;
    var head = $('viewhead');
    if (state.run === 'second' && v.miss_line) {
      head.hidden = false;
      head.innerHTML = '<span class="amber">' + esc(v.miss_line) + '</span>';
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
        ' tr.pg-detail td{background:#FDFDFC;font-size:14px;color:#08120C;padding:10px 12px} .pg-k{color:#505A55} mark{background:#82FA9A}' +
        // readability pass: larger type and looser lines, a quiet commitments row, a strong tint on a line that does not tie,
        // a narrow clause column and quoted words set as quotes in the terms table; the file's words are unchanged
        ' table,th{font-size:14px} td{line-height:1.5} .label,.italic,.srow,.mark,.notes p,.sub{font-size:14px} .band{font-size:16px}' +
        ' tr.mintrow td{background:#EDF0F0;color:#08120C} tr.miss td{background:#FDE68A} tr.miss td.c-bk{font-weight:600}' +
        ' tr.miss .tick.no{background:#FFFFFF;box-shadow:0 0 0 1.5px #D97706}' +
        ' table.terms td.clause{width:1%;min-width:4.5em;white-space:normal} table.terms td.quote{font-style:italic;border-left:2px solid #82FA9A;padding-left:8px}' +
        ' table.terms .mark{display:block;width:max-content;margin:2px 0;font-weight:550;color:#386C5C;background:#EDF0F0;padding:1px 6px;font-size:13px}' +
        ' .pg-clause{display:block;max-width:640px} @media (max-width:560px){table.terms tr{padding:6px 0 10px}}';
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
        lines.push('<span class="pg-k">Working</span><br>' + esc(r.working).replace(' + ', '<br>+ ').replace(' = ', '<br>= '));
        lines.push('<span class="pg-k">Clause ' + esc(r.clause) + '</span><span class="pg-clause">' + text.replace(/\n/g, '<br>') + '</span>');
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
      var who = c.kind === 'call' ? c.server + ' · ' + String(c.tool).replace(/_/g, ' ') : c.kind === 'result' ? c.server + ' replied' + (c.error ? ' (refused)' : '') :
        c.kind === 'reply' ? 'Claude' : 'Skill';
      var body = c.kind === 'reply' || c.kind === 'skill' ? '<div>' + esc(c.text) + '</div>' :
        '<button class="fold' + (c.error ? ' err' : '') + (c.summary === 'no input' ? ' quiet' : '') + '" data-i="' + i + '" aria-expanded="false">' + esc(c.summary || c.text) + '</button><div class="full" hidden></div>';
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
    var t2 = s.quarters.map(function (r) { return '<p>' + esc(r[0]) + ': ' + esc([r[1], r[2]].filter(Boolean).join(' ')) + '.</p>'; }).join('');
    overlay('How it was tested', '<div class="tested"><div class="cap">THE TEST FUND, WHICH IT HAD NEVER SEEN</div>' + t1 + '<p>' + esc(s.line) + '</p>' +
      '<div class="cap">THE TWO QUARTERS</div>' + t2 + '<p><a href="#practice">The practice fund the skill was built on</a></p>' +
      '<p><a href="https://github.com/Duckky153/fee-signoff#how-it-was-tested">Full method and every miss (README)</a></p></div>');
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
