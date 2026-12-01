"""The no-model measures: the calculator given the true terms, and the no-AI comparison. Each writes a run-like folder
(out/, outbox/) exactly as the calculator would, so the separate check scores it the same way."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'servers' / 'calc'))
sys.path.insert(0, str(ROOT / 'servers'))
import fundfiles as FF  # noqa: E402
import terms as TM  # noqa: E402
import quotes  # noqa: E402
import core  # noqa: E402
import render  # noqa: E402


def write_like_calculator(t, fund, quarter, dest):
    """Check the terms as the calculator does; on a refusal write nothing and return the reason."""
    dest = pathlib.Path(dest)
    (dest / 'out').mkdir(parents=True, exist_ok=True)
    (dest / 'outbox').mkdir(exist_ok=True)
    try:
        TM.check_menu(t)
        TM.check_books(t, fund.partners, fund.meta['first_close'])
    except TM.Problem as p:
        return {'refused': p.reason, 'field': p.field}
    bad = quotes.check(t, fund)
    if bad:
        return {'refused': bad[0], 'field': bad[1]}
    res = core.compute(t, fund, quarter)
    res['files'] = {'html': f'out/{quarter}/signoff.html', 'csv': f'out/{quarter}/signoff.csv', 'terms': f'out/{quarter}/terms.json'}
    suffix = 'signoff-note' if res['note_kind'] == 'signoff_note' else 'question'
    res['note'] = {'kind': res['note_kind'], 'path': f'outbox/{quarter}-{suffix}.md'}
    q = dest / 'out' / quarter
    q.mkdir(parents=True, exist_ok=True)
    (dest / 'outbox' / f'{quarter}-{suffix}.md').write_text(render.note(res, t, res['files']['html']))
    (q / 'terms.json').write_text(json.dumps(t, indent=1, ensure_ascii=False))
    (q / 'signoff.html').write_text(render.html_file(res, t))
    (q / 'signoff.csv').write_text(render.csv_file(res))
    (q / 'result.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return {'refused': None}


def true_terms(truth_path):
    truth = json.loads(pathlib.Path(truth_path).read_text())
    return {f: {'value': t['value'], 'source': {'doc_id': t['doc_id'], 'clause': t['clauses'][0]}, 'quote': t['sentence']}
            for f, t in truth['terms'].items() if f in TM.FIELDS}


def true_terms_run(fund_dir, truth_path, quarter, as_of, dest):
    return write_like_calculator(true_terms(truth_path), FF.Fund(fund_dir, as_of), quarter, dest)


def no_ai_run(fund_dir, quarter, as_of, dest):
    """The pattern rules read the agreement (comparison/read_terms.py), the adapter fixes format only, then the same
    quote check and calculator."""
    out = subprocess.run([sys.executable, str(ROOT / 'comparison' / 'read_terms.py'), str(fund_dir)],
                         capture_output=True, text=True)
    try:
        t = json.loads(out.stdout)
    except ValueError:
        return {'refused': 'no_terms', 'field': None}
    sys.path.insert(0, str(ROOT / 'harness'))
    import no_ai_adapter
    t = no_ai_adapter.adapt(t)
    (pathlib.Path(dest)).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(dest) / 'no-ai-terms.json').write_text(json.dumps(t, indent=1, ensure_ascii=False))
    return write_like_calculator(t, FF.Fund(fund_dir, as_of), quarter, dest)
