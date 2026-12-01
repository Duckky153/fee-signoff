"""The page's data, rebuilt from the published runs and the summaries only (plan 7.7 step 3).

    python3 harness/export.py              from runs/fresh-1 (the record) and the published run folders
    python3 harness/export.py --standin    from practice recordings, for building the page before the fresh run
    python3 harness/export.py --check      rebuild in memory and compare with the committed site/data

Writes site/data/page.json and copies each shown run's signoff.html into site/data/runs/<key>/. Every figure on the
page comes from a run's own files or from summary.json; nothing is typed.
"""
import csv
import io
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'servers'))
sys.path.insert(0, str(ROOT / 'servers' / 'calc'))
import fundfiles as FF  # noqa: E402
import render  # noqa: E402

SERVER = {'books': 'Books', 'calc': 'Calculator'}
S2 = json.loads((ROOT / 'harness' / 'summary_sentences.json').read_text())


def short(name):
    """mcp__books__get_document -> (Books, get_document): the page never shows the transport's name."""
    parts = name.split('__')
    return (SERVER.get(parts[1], parts[1]), parts[2]) if len(parts) == 3 else ('', name)


def conversation(run_dir):
    items, tool_names = [], {}
    for line in (run_dir / 'transcript.jsonl').read_text().splitlines():
        e = json.loads(line)
        t = e.get('t', 0)
        if e.get('type') == 'assistant':
            for c in e['message'].get('content', []):
                if c.get('type') == 'text':
                    items.append({'t': t, 'kind': 'reply', 'text': c['text']})
                elif c.get('type') == 'tool_use':
                    tool_names[c['id']] = c['name']
                    if c['name'] == 'Skill':
                        items.append({'t': t, 'kind': 'skill', 'text': 'Skill loaded: fee-signoff'})
                        continue
                    server, tool = short(c['name'])
                    args = c.get('input') or {}
                    inp = json.dumps(args, ensure_ascii=False, indent=1)
                    summ = (args.get('doc_id') or (f'{args.get("quarter")}, {len(args.get("terms") or {})} terms' if tool == 'compute_fees'
                            else f'{args.get("field")}: {args.get("reason")}' if tool == 'ask_about_terms' else 'no input'))
                    items.append({'t': t, 'kind': 'call', 'server': server, 'tool': tool, 'text': inp[:160], 'summary': summ,
                                  'full': inp})
        elif e.get('type') == 'user' and isinstance(e['message'].get('content'), list):
            for c in e['message']['content']:
                if c.get('type') == 'tool_result':
                    name = tool_names.get(c.get('tool_use_id'), '')
                    if name == 'Skill':
                        continue
                    body = c['content'] if isinstance(c['content'], str) else ' '.join(x.get('text', '') for x in c['content'])
                    items.append({'t': t, 'kind': 'result', 'server': short(name)[0], 'tool': short(name)[1],
                                  'error': bool(c.get('is_error')), 'text': body[:200], 'summary': result_summary(short(name)[1], body),
                                  'full': body})
    return items


def result_summary(tool, body):
    """One plain line for a tool's result in the conversation view; the full result opens on a click."""
    try:
        r = json.loads(body)
    except ValueError:
        return body[:120]
    if 'reason' in r and 'message' in r:
        return 'Refused: ' + r['message'][:160]
    if tool == 'get_document':
        return f'{r.get("title", "")}: {len(r.get("clauses", []))} clauses'
    if tool == 'list_investors':
        return f'{len(r.get("partners", []))} partners, total commitments ${int(r["total_commitments"].split(".")[0]):,}'
    if tool == 'list_documents':
        return ', '.join(d['doc_id'] for d in r.get('documents', []))
    if tool == 'list_positions':
        return f'{len(r.get("positions", []))} positions'
    if tool == 'fund_overview':
        return f'{r.get("name")}, books as of {r.get("as_of")}, last closed quarter {r.get("last_closed_quarter")}'
    if tool == 'compute_fees':
        return f'{r.get("tie_count")}; file and note saved'
    if tool == 'ask_about_terms':
        return r.get('message', '')
    return body[:120]


def steps(conv, result):
    gets = [c for c in conv if c['kind'] == 'call' and c['tool'] == 'get_document']
    inv = next((c for c in conv if c['kind'] == 'result' and c['tool'] == 'list_investors'), None)
    n_partners = len(json.loads(inv['full'])['partners']) if inv else 0
    docs = ' and side letter' if any('side-letter' in c['full'] for c in gets) else ''
    fee_partners = sum(1 for r in result['rows'] if r['kind'] == 'fee') if result else 0
    out = [{'server': 'Books', 'text': f'Read the agreement{docs.replace(" and side letter", " and the side letter")}'},
           {'server': 'Books', 'text': f'Read the books: {n_partners} partners'}]
    if result:
        out += [{'server': 'Calculator', 'text': f'Code, not the AI, worked out {fee_partners} fees'},
                {'server': 'Calculator', 'text': 'Saved the file and the note'}]
    return out


def clause_texts(fund_dir, as_of):
    fund = FF.Fund(fund_dir, as_of)
    out = {}
    for d in fund.documents():
        doc = fund.document(d['doc_id'])
        for c in doc['clauses']:
            key = c['clause'] if d['doc_id'] == 'agreement' else f'{d["doc_id"].replace("-", " ")}, clause {c["clause"]}'
            out[key] = (c['heading'] + ' ' + c['text']).strip()
    return out


def working_line(r):
    """The row's sum in plain words, from result.json's pieces: base x rate / 4 x days, each quarter of a catch-up."""
    if r['kind'] == 'gp':
        return 'The agreement charges the GP partner no fee.'
    parts = []
    for p in r['pieces']:
        frac = '' if p['days'] == p['days_in_quarter'] else f' \u00d7 {p["days"]}/{p["days_in_quarter"]}'
        q = f'{render.quarter_words(p["quarter"])}: ' if r['line'] == 'catch_up' else ''
        parts.append(f'{q}{render.base_text(p["base"])} \u00d7 {p["rate"]}% \u00f7 4{frac}')
    if r['line'] == 'catch_up':
        return '; '.join(parts) + f'; each quarter rounded, sum {render.usd(r["fee"])}'
    return ' + '.join(parts) + f' = {render.usd(r["fee"])}'


def run_view(run_dir, fund_dir, key, label, site, write=True):
    info = json.loads((run_dir / 'run.json').read_text())
    q = info['quarter']
    res_path = run_dir / 'out' / q / 'result.json'
    result = json.loads(res_path.read_text()) if res_path.exists() else None
    conv = conversation(run_dir)
    replies = [c['text'] for c in conv if c['kind'] == 'reply']
    reply = replies[-1] if replies else ''
    words = reply.split()
    notes = sorted((run_dir / 'outbox').glob('*.md'))
    view = {'key': key, 'label': label, 'fund': info['fund'], 'quarter': q, 'quarter_words': render.quarter_words(q),
            'as_of': info['as_of'], 'as_of_words': render.day_words(info['as_of']),
            'question': json.loads((ROOT / 'harness' / 'settings.json').read_text())['question'].split(' ', 1)[1],
            'steps': steps(conv, result), 'reply_short': ' '.join(words[:25]), 'reply_more': len(words) > 25,
            'reply': reply, 'conversation': conv, 'seconds': info['seconds'],
            'note': notes[0].read_text() if notes else None, 'note_name': notes[0].name if notes else None,
            'file': None, 'rows': []}
    if result:
        dest = site / 'data' / 'runs' / key
        if write:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(run_dir / 'out' / q / 'signoff.html', dest / 'signoff.html')
        elif (dest / 'signoff.html').read_bytes() != (run_dir / 'out' / q / 'signoff.html').read_bytes():
            raise SystemExit(f'differs: {dest / "signoff.html"}')
        view['file'] = f'data/runs/{key}/signoff.html'
        working = {r['partner_id']: r for r in csv.DictReader(io.StringIO(
            '\n'.join(ln for ln in (run_dir / 'out' / q / 'signoff.csv').read_text().splitlines() if not ln.startswith('#'))))}
        texts = clause_texts(fund_dir, info['as_of'])
        terms = json.loads((run_dir / 'out' / q / 'terms.json').read_text())
        quotes = sorted({t['quote'] for t in terms.values()})   # sorted, so a fresh export is byte for byte the same
        sl_doc = terms['side_letters']['source']['doc_id'].replace('-', ' ')
        for i, r in enumerate(result['rows'], 1):
            cl = r['clause']
            ids = [c.strip() for c in cl.split(',')]
            keys = [f'{sl_doc}, clause {c[3:]}' if c.startswith('SL ') else c for c in ids]
            text = '\n'.join(f'{k}: {texts.get(k, "")}' for k in keys if texts.get(k))
            d = abs(int(r['booked'].replace('.', '')) - int(r['fee'].replace('.', '')))
            miss_line = '' if r['ties'] else S2['second_line'].replace('[investor]', r['name']).replace(
                '[b]', render.usd(r['booked'])[1:]).replace('[a]', render.usd(r['fee'])[1:]).replace('[d]', f'{d // 100:,}.{d % 100:02d}')
            view['rows'].append({'n': i, 'partner_id': r['partner_id'], 'name': r['name'], 'fee': r['fee'], 'miss_line': miss_line,
                                 'booked': r['booked'], 'booked_entry': r['booked_entry'], 'ties': r['ties'],
                                 'kind': r['kind'], 'line': r['line'], 'working': working_line(r),
                                 'clause': cl, 'clause_text': text,
                                 'quoted': [qt for qt in quotes if qt and qt in text]})
        view['total'] = result['total']
        view['ledger_entry'] = result['total'].get('ledger_entry')
    return view


def build(standin=False, record=None, base=None, write=True):
    site = ROOT / 'site'
    data = site / 'data'
    if write and (data / 'runs').exists():
        shutil.rmtree(data / 'runs')
    base = pathlib.Path(base) if base else ROOT / 'local' / 'standin' / 'runs' if standin else ROOT / 'runs'
    views = {}
    if standin:
        plan = [('main', 'practice-a/2026-Q1-run-1', 'practice-a', 'Stand-in: practice fund A, run as of Mar 31, 2026'),
                ('second', 'practice-b/2023-Q1-run-1', 'practice-b', 'Stand-in: practice fund B, its last later close'),
                ('practice', 'practice-a/2026-Q1-run-1', 'practice-a', 'Practice fund (the skill was built on it)')]
        summary = standin_summary(base)
    else:
        rec = pathlib.Path(record) if record else ROOT / 'runs' / 'fresh-1'
        summary = json.loads((rec / 'summary.json').read_text())
        idx = json.loads((rec / 'published.json').read_text())   # view key -> run folder, written when runs are exported
        plan = [(k, v['folder'], v['fund'], v['label'], v.get('base'), v.get('fund_dir')) for k, v in idx.items()]
    plan = [p if len(p) == 6 else p + (None, None) for p in plan]
    for key, folder, fund, label, vbase, fdir in plan:
        views[key] = run_view((ROOT / vbase if vbase else base) / folder,
                              ROOT / fdir if fdir else ROOT / 'funds' / fund, key, label, site, write)
    if 'second' in views:
        sec = summary.get('second') or {}
        views['second'].update({'line': sec.get('line'), 'miss_line': sec.get('miss_line'), 'caption': sec.get('caption')})
    procedure = (ROOT / 'PROCEDURE.md').read_text() if (ROOT / 'PROCEDURE.md').exists() else ''
    keep = ('outcome', 'intro', 'result_line', 'check_label', 'check_rows', 'sheet', 'second')
    short = {k: summary.get(k) for k in keep}
    no_ai = (summary.get('readme') or {}).get('no_ai', '')
    if short.get('sheet') and no_ai.startswith(short['sheet']['line']) and no_ai != short['sheet']['line']:
        # The sheet's line carries the README's reason too, so the page and the README say the same.
        short['sheet'] = dict(short['sheet'], line='. '.join(no_ai.split('. ')[:2]).rstrip('.') + '.')
    page = {'standin': standin, 'summary': short, 'views': views, 'procedure': procedure}
    if write:
        (data / 'page.json').write_text(json.dumps(page, indent=1, ensure_ascii=False) + '\n')
    return page


def standin_summary(base):
    """Only for building the page: the separate check's record of the practice recordings, filled into the same
    sentences. Marked stand-in everywhere it shows."""
    def chk(folder, fund, q):
        out = subprocess.run([sys.executable, str(ROOT / 'check' / 'check_run.py'), str(base / folder), str(ROOT / 'funds' / fund),
                              str(ROOT / 'truth' / f'{fund}.json'), q], capture_output=True, text=True)
        return json.loads(out.stdout)
    m = chk('practice-a/2026-Q1-run-1', 'practice-a', '2026-Q1')
    s2 = chk('practice-b/2023-Q1-run-1', 'practice-b', '2023-Q1')
    S = json.loads((ROOT / 'harness' / 'summary_sentences.json').read_text())
    b = m['fee_partners']
    return {'outcome': 'standin', 'intro': S['intro'],
            'result_line': S['result']['practice'].replace('[B]', str(b)),
            'check_label': S['check_label'],
            'check_rows': [{'ok': m['fees_right'] == b, 'text': S['check_rows']['fees_all'].replace('[B]', str(b))},
                           {'ok': m['books_line_right'], 'text': S['check_rows']['books_ties'].replace(', entry [id]', '')},
                           {'ok': True, 'text': S['check_rows']['terms'].replace('[k]', str(m['terms_setting']['k']))}],
            'second': {'line': 'Stand-in, practice fund B, its final close quarter: ' + str(s2['fees_right']) + ' of ' + str(s2['fee_partners']) +
                       ' fees right to the cent.', 'miss_line': standin_miss(base), 'caption': S['second_caption']},
            'sheet': None}


def standin_miss(base):
    res = json.loads((base / 'practice-b/2023-Q1-run-1/out/2023-Q1/result.json').read_text())
    m = next(x for x in res['rows'] if not x['ties'])
    d = abs(int(m['booked'].replace('.', '')) - int(m['fee'].replace('.', '')))
    return S2['second_line'].replace('[investor]', m['name']).replace('[b]', render.usd(m['booked'])[1:]).replace(
        '[a]', render.usd(m['fee'])[1:]).replace('[d]', f'{d // 100:,}.{d % 100:02d}')


if __name__ == '__main__':
    if '--check' in sys.argv:
        before = (ROOT / 'site' / 'data' / 'page.json').read_text()
        after = json.dumps(build(write=False), indent=1, ensure_ascii=False) + '\n'
        print('matches' if before == after else 'differs')
        sys.exit(0 if before == after else 1)
    build(standin='--standin' in sys.argv)
    print('finished')
