"""The no-model steps, one command each. No model, no account, no network.

    python3 signoff.py separate-check <fund> <quarter>   every fee from the raw books and the true terms
    python3 signoff.py compare <run folder>              a recorded run's file against the separate check
    python3 signoff.py calc <fund> <quarter>             the calculator on the terms the model read in that recorded run
    python3 signoff.py true-terms <fund> <quarter>       the calculator given the true terms, scored by the separate check
    python3 signoff.py no-ai <fund> <quarter>            pattern rules read the terms; the same calculator; scored the same way
    python3 signoff.py verify                            every locked file against lock.json
    python3 signoff.py export [--check]                  rebuild the page data from the saved runs (and compare)
"""
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
PY = sys.executable


def as_of(fund, quarter):
    return json.loads((ROOT / 'funds' / fund / 'quarters.json').read_text())['quarters'][quarter]['as_of']


def score(folder, fund, quarter):
    out = subprocess.run([PY, str(ROOT / 'check' / 'check_run.py'), str(folder), str(ROOT / 'funds' / fund),
                          str(ROOT / 'truth' / f'{fund}.json'), quarter, '--as-of', as_of(fund, quarter)], capture_output=True, text=True)
    d = json.loads(out.stdout)
    return {k: d.get(k) for k in ('right_file', 'fee_partners', 'fees_right', 'fee_misses', 'books_line_right', 'terms_setting')}


def main(a):
    if not a:
        print(__doc__)
        return 2
    cmd = a[0]
    sys.path.insert(0, str(ROOT / 'harness'))
    if cmd == 'separate-check':
        return subprocess.call([PY, str(ROOT / 'check' / 'recompute.py'), str(ROOT / 'funds' / a[1]), str(ROOT / 'truth' / f'{a[1]}.json'), a[2]])
    if cmd == 'compare':
        run = ROOT / a[1]
        info = json.loads((run / 'run.json').read_text())
        print(json.dumps(score(run, info['fund'], info['quarter']), indent=1))
        return 0
    if cmd in ('calc', 'true-terms', 'no-ai'):
        import offline
        import fundfiles as FF
        fund, quarter = a[1], a[2]
        with tempfile.TemporaryDirectory() as d:
            if cmd == 'calc':
                t = json.loads((ROOT / 'runs' / fund / f'{quarter}-run-1' / 'out' / quarter / 'terms.json').read_text())
                r = offline.write_like_calculator(t, FF.Fund(ROOT / 'funds' / fund, as_of(fund, quarter)), quarter, d)
            elif cmd == 'true-terms':
                r = offline.true_terms_run(ROOT / 'funds' / fund, ROOT / 'truth' / f'{fund}.json', quarter, as_of(fund, quarter), d)
            else:
                r = offline.no_ai_run(ROOT / 'funds' / fund, quarter, as_of(fund, quarter), d)
            print(json.dumps({'refused': r['refused'], **(score(d, fund, quarter) if not r['refused'] else {})}, indent=1))
        return 0
    if cmd == 'verify':
        return subprocess.call([PY, str(ROOT / 'harness' / 'lock.py'), 'verify'])
    if cmd == 'export':
        return subprocess.call([PY, str(ROOT / 'harness' / 'export.py')] + a[1:])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
