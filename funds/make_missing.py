"""Make a fund's missing-term copy: the same fund with the one sentence that states one fee-setting term removed.

    python3 funds/make_missing.py <fund-folder> <truth-file> <out-folder> <out-truth-file> --seed N

The term is picked with the seed from the four fee-setting terms (check/RULES.md A11). Its sentence is the one the
true terms give; it is removed from its document with the space before or after it, and every other byte stays.
The copy's quarters.json names the main quarter only, where all four terms set fees; its truth file records what
was removed; its manifest is rewritten last. Runs inside the seal for the fresh funds; nobody reads the result.
"""
import hashlib
import json
import pathlib
import random
import shutil
import sys

TERMS = ['investment_period', 'rate_in_period', 'rate_after_period', 'side_letters']


def make(src, truth_path, out, out_truth, seed):
    src, out = pathlib.Path(src), pathlib.Path(out)
    truth = json.loads(pathlib.Path(truth_path).read_text())
    field = random.Random(seed).choice(TERMS)
    term = truth['terms'][field]
    doc_file = src / f"{term['doc_id']}.md"
    text = doc_file.read_text()
    sent = term['sentence']
    if text.count(sent) != 1:
        raise SystemExit(f'the sentence for {field} appears {text.count(sent)} times in {doc_file.name}; need exactly 1')
    if out.exists():
        raise SystemExit(f'{out} already exists')
    shutil.copytree(src, out)
    for cut in (sent + ' ', ' ' + sent, sent):
        if cut in text:
            new = text.replace(cut, '', 1)
            break
    (out / doc_file.name).write_text(new)
    fund = json.loads((src / 'fund.json').read_text())
    fund['fund_id'] = out.name  # the copy is its own fund, so the check and the run name it as such
    (out / 'fund.json').write_text(json.dumps(fund, indent=1))
    q = json.loads((src / 'quarters.json').read_text())
    main = q.get('main')
    (out / 'quarters.json').write_text(json.dumps({'quarters': {main: q['quarters'][main]}, 'main': main,
                                                   'second': None}, indent=1))
    t2 = dict(truth)
    t2['fund_id'] = out.name
    # Every term stated by the removed sentence goes with it (a rate and its base often share one sentence).
    fields = sorted(f for f, t in truth['terms'].items() if t.get('sentence') == sent and t.get('doc_id') == term['doc_id'])
    t2['removed'] = {'field': field, 'fields': fields, 'doc_id': term['doc_id'], 'clause': term['clauses'][0],
                     'sentence': sent}
    t2['missing_seed'] = seed
    pathlib.Path(out_truth).write_text(json.dumps(t2, indent=1))
    write_manifest(out)
    return field


def write_manifest(folder):
    folder = pathlib.Path(folder)
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(folder.iterdir()) if p.is_file() and p.name != 'manifest.json'}
    (folder / 'manifest.json').write_text(json.dumps({'files': files}, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 6 or a[4] != '--seed':
        print('usage: make_missing.py <fund-folder> <truth-file> <out-folder> <out-truth-file> --seed N', file=sys.stderr)
        sys.exit(2)
    make(a[0], a[1], a[2], a[3], int(a[5]))
    print('made')  # the term removed is never printed: it stays sealed until the run
