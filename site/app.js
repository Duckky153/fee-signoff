// The page: one recorded run, drawn from data/page.json only. No browser storage; it fetches only its own data.
(function () {
  'use strict';
  var page = null;
  var state = { view: 'run', run: 'main', row: null, replyOpen: false, allRows: false };
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var usd = function (s) { var neg = String(s).charAt(0) === '-'; var p = String(s).replace('-', '').split('.'); return (neg ? '-$' : '$') + Number(p[0]).toLocaleString('en-US') + '.' + p[1]; };
  var mmss = function (t) { var s = Math.round(t); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); };

  function view() { return page.views[state.run] || page.views.main; }

  function drawRun() {
    var v = view(), sum = page.summary, main = state.run === 'main';
    // one headline (the result's first sentence) and one plain sentence under it; the rest is in How it was tested
    var full = state.run === 'second' && v.line ? v.line : state.run === 'practice' ? v.label : sum.result_line;
    var cut = full.indexOf('. ');
    $('result').textContent = cut > 0 ? full.slice(0, cut + 1) : full;
    var line = main ? sum.intro : '';
    if (state.run === 'second') {
      // the fee result is the headline; the planted line is never the headline and is never called an error (plan 46, 47).
      // When the skill's file marks that line as not tying, the sentence under the headline says so.
      line = cut > 0 ? full.slice(cut + 2) : '';
      var flagged = v.miss_line && v.rows.some(function (x) { return !x.ties && v.miss_line.indexOf(x.name) >= 0; });
      if (flagged && /\.$/.test(line)) line = line.slice(0, -1) + ', and the skill\u2019s file shows it does not tie.';
    }
    $('resultsub').textContent = line;
    $('resultsub').hidden = !line;
    $('crumb').hidden = main;
    $('crumb').innerHTML = main ? '' : '<a href="#run">Back to ' + esc(page.views.main.quarter_words) + '</a>';
    // the side card: the separate check, five short lines, as on the company's own check cards
    var rows = main ? sum.check_rows : null;
    $('side').hidden = !rows;
    $('checks').innerHTML = rows ? '<div class="lab">' + esc(sum.check_label) + '</div>' + rows.map(function (c) {
      return '<div class="crow' + (c.ok ? '' : ' no') + '"><span class="box" aria-hidden="true"></span>' + esc(c.text) + '</div>';
    }).join('') : '';
    $('seeq').hidden = !(main && page.views.second);
    $('links').innerHTML = (v.file ? '<a href="' + esc(v.file) + '" target="_blank" rel="noopener">Open the whole sign-off file</a>' : '') +
      '<a href="#conversation">Whole conversation</a>';
    var f = $('file');
    if (v.file) {
      $('nofile').hidden = true; f.hidden = false;
      if (f.getAttribute('src') !== v.file) { f.setAttribute('src', v.file); } else { wireFile(); }
    } else {
      f.hidden = true; $('nofile').hidden = false;
      $('nofile').textContent = 'No file was written in this run.';
    }
    var question = /question/.test(v.note_name || '');
    $('notelabel').textContent = 'The CFO\u2019s draft ' + (question ? 'question' : 'note') + ' to the fund\u2019s accountants (saved in outbox/, not sent)';
    // the practice fund's note is cut: the practice fund is not the test
    if (v.note && state.run !== 'practice') { $('note').hidden = false; $('notetext').textContent = v.note; } else { $('note').hidden = true; }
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
        ' tr.miss .tick.no{background:#FFFFFF;box-shadow:0 0 0 1.5px #D97706;width:15px;height:15px;vertical-align:-3px}' +
        // the mark beside a line that does not tie reads as "!": a bar with a dot under it, not a bare stroke that can read as "i"
        ' tr.miss .tick.no::after{left:6.5px;top:3px;width:2px;height:5.5px;border-radius:1px}' +
        ' tr.miss .tick.no::before{content:"";position:absolute;left:6.5px;top:10px;width:2px;height:2px;border-radius:1px;background:#D97706}' +
        ' tr.miss{background:#FDE68A} tr.miss td+td{box-shadow:-1px 0 0 0 #FDE68A} tr.pg-open{background:#F4F4F5} tr.pg-open td+td{box-shadow:-1px 0 0 0 #F4F4F5}' +
        ' tr.pg-detail{background:#FDFDFC} tr[data-row]:hover{background:#F8FCFC} tr[data-row]:hover td+td{box-shadow:-1px 0 0 0 #F8FCFC}' +
        ' table.terms td.clause{width:1%;min-width:4.5em;white-space:normal} table.terms td.quote{font-style:italic;border-left:2px solid #82FA9A;padding-left:8px}' +
        ' table.terms .mark{display:block;width:max-content;margin:2px 0;font-weight:550;color:#386C5C;background:#EDF0F0;padding:1px 6px;font-size:13px}' +
        ' .pg-clause{display:block;max-width:640px} @media (max-width:560px){table.terms tr{padding:6px 0 10px}}' +
        // less crowded (2026-12-02): on the page the file shows its fee table only, three columns and six investors at a time,
        // rows at least 40 px tall and table text at 16 px; "Open the whole sign-off file" shows it as written
        ' body.pg-compact .italic, body.pg-compact tr.mintrow, body.pg-compact .c-base, body.pg-compact .c-rate, body.pg-compact .c-days,' +
        ' body.pg-compact .c-clause, body.pg-compact .sheet > .wrap ~ * {display:none}' +
        ' body.pg-compact:not(.pg-all) tr.pg-more{display:none}' +
        ' body.pg-compact .sheet{padding:32px 32px 28px} body.pg-compact h1{font-size:20px;margin:4px 0 16px}' +
        ' body.pg-compact table.fees th, body.pg-compact table.fees td{font-size:16px;line-height:1.4;padding:9px 14px}' +
        ' body.pg-compact tr.pg-detail td{font-size:15px;line-height:1.5}' +
        ' tr.pg-showall td{padding:4px 14px !important;border-bottom:1px solid #C6CECB}' +
        ' tr.pg-showall button{font:inherit;font-size:16px;color:#386C5C;background:none;border:0;padding:6px 0;cursor:pointer;min-height:30px}' +
        ' tr.pg-showall button:focus-visible{outline:2px solid #386C5C;outline-offset:2px}' +
        ' @media (max-width:560px){body.pg-compact .sheet{padding:16px 10px 14px} body.pg-compact table.fees th, body.pg-compact table.fees td{padding:9px 6px;font-size:15px}' +
        ' body.pg-compact td.name{min-width:0} body.pg-compact h1{font-size:18px}}';
      doc.head.appendChild(st);
      var toggle = function (tr) {
        var n = Number(tr.getAttribute('data-row'));
        location.hash = state.row === n ? viewHash() : '#row-' + n;
      };
      doc.addEventListener('click', function (e) {
        var more = e.target.closest && e.target.closest('tr.pg-showall button');
        if (more) { state.allRows = !state.allRows; wireFile(); return; }
        var tr = e.target.closest && e.target.closest('tr[data-row]');
        if (tr) toggle(tr);
      });
      doc.addEventListener('keydown', function (e) {
        var tr = e.target.closest && e.target.closest('tr[data-row]');
        if (tr && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggle(tr); }
      });
      var trs = doc.querySelectorAll('tr[data-row]');
      for (var k = 0; k < trs.length; k++) { trs[k].setAttribute('tabindex', '0'); trs[k].setAttribute('role', 'button'); }
      doc.body.classList.add('pg-compact');
      var all = Array.prototype.slice.call(trs), misses = all.filter(function (t) { return t.classList.contains('miss'); });
      var room = Math.max(0, 6 - misses.length), shown = 0;
      all.forEach(function (t) {
        var keep = t.classList.contains('miss') || (shown < room && ++shown);
        if (!keep) t.classList.add('pg-more');
      });
      if (doc.querySelector('tr.pg-more')) {
        var sr = doc.createElement('tr');
        sr.className = 'pg-showall';
        sr.innerHTML = '<td colspan="' + all[0].children.length + '"><button type="button"></button></td>';
        var total = doc.querySelector('tr.total');
        total.parentNode.insertBefore(sr, total);
      }
    }
    var hiddenOpen = state.row && doc.querySelector('tr.pg-more[data-row="' + state.row + '"]');
    if (hiddenOpen) state.allRows = true;
    doc.body.classList.toggle('pg-all', !!state.allRows);
    var btn = doc.querySelector('tr.pg-showall button');
    if (btn) btn.textContent = state.allRows ? 'Show fewer investors' : 'Show all ' + doc.querySelectorAll('tr[data-row]').length + ' investors';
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
    var was = state.run;
    if (h === 'second-quarter' && page.views.second) { state.run = 'second'; }
    else if (h === 'practice' && page.views.practice) { state.run = 'practice'; }
    else if (/^row-\d+$/.test(h)) { state.row = Number(h.slice(4)); }
    else if (h === 'run') { state.run = 'main'; }
    if (state.run !== was) state.allRows = false;
    drawRun();
    if (h === 'conversation') drawConversation();
    if (h === 'tested') drawTested();
    if (h === 'procedure') drawProcedure();
  }

  function apply(s) {
    // The film hook: the same state always draws the same page.
    state.run = s.run || 'main'; state.row = s.row || null; state.replyOpen = !!s.replyOpen; state.allRows = !!s.allRows;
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
    if (p.standin) { $('standin').hidden = false; $('standin').textContent = 'Stand-in: practice runs, shown until the test fund’s run is recorded. Not a result.'; }
    window.addEventListener('hashchange', route);
    route();
    if (/[?&]film=1/.test(location.search)) { window.__app = { apply: apply }; import('./film.js').catch(function () {}); }
  });
})();
