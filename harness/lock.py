"""Fingerprints of every deciding file (plan 9.5).

    python3 harness/lock.py write [--candidate]   write lock.json (or local/lock-candidate.json for the rehearsal)
    python3 harness/lock.py verify [--candidate]  every fingerprint against the files; prints ok or the files that differ

A change after the lock is logged under changed_after_run with its fingerprint before and after, never in place.
"""
import datetime as dt
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    '.claude/skills/fee-signoff/SKILL.md',
    'servers/mcp_stdio.py', 'servers/fundfiles.py', 'servers/books/server.py', 'servers/calc/server.py',
    'servers/calc/terms.py', 'servers/calc/quotes.py', 'servers/calc/fees.py', 'servers/calc/change.py',
    'servers/calc/core.py', 'servers/calc/render.py', 'servers/calc/signoff_template.html',
    'servers/calc/note_sentences.json', 'servers/calc/value_words.json', 'servers/calc/textrules.py',
    'harness/run_skill.py', 'harness/scored_run.py', 'harness/export_run.py', 'harness/offline.py',
    'harness/no_ai_adapter.py', 'harness/settings.json', 'harness/run-settings.json', 'harness/allowed-builtins.json',
    'harness/summaries.py', 'harness/summary_sentences.json', 'harness/export.py', 'harness/publish_record.py',
    'check/RULES.md', 'check/recompute.py', 'check/check_run.py', 'comparison/read_terms.py',
    'funds/WRITING-RULES.md', 'funds/check_fund.py', 'funds/to_csv.py', 'funds/make_missing.py',
    'tests/PROTOCOL.md', 'tests/BARS.json', 'checks.json',
]
DATA = ['funds/practice-a', 'funds/practice-b', 'truth/practice-a.json', 'truth/practice-b.json']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fingerprints():
    out = {}
    for f in FILES:
        p = ROOT / f
        out[f] = sha(p) if p.exists() else None
    for d in DATA:
        p = ROOT / d
        for q in sorted([p] if p.is_file() else p.rglob('*')):
            if q.is_file():
                out[str(q.relative_to(ROOT))] = sha(q)
    priv = ROOT / 'local' / 'private-words.json'
    if priv.exists():   # the private list never leaves the build folder; a public copy checks everything else
        out['private list (hash only)'] = sha(priv)
    return out


def write(candidate=False):
    settings = json.loads((ROOT / 'harness' / 'settings.json').read_text())
    sealed = {}
    s = ROOT / 'sealed.sha256'
    if s.exists():
        for line in s.read_text().splitlines():
            h, name = line.split()
            sealed[name] = h
    rehearsal = ROOT / 'local' / 'rehearsal' / 'archive.sha256'
    hashes = {}
    if candidate and rehearsal.exists():
        for line in rehearsal.read_text().splitlines():
            h, name = line.split()
            hashes[name] = h
    lock = {'written': dt.datetime.now().isoformat(timespec='seconds'), 'command_version': settings['command_version'],
            'model': settings['model'], 'files': fingerprints(), 'sealed': sealed, 'rehearsal_hashes': hashes,
            'changed_after_run': []}
    missing = [f for f, h in lock['files'].items() if h is None]
    if missing:
        raise SystemExit(f'refused: missing deciding files: {missing}')
    path = ROOT / ('local/lock-candidate.json' if candidate else 'lock.json')
    path.write_text(json.dumps(lock, indent=1) + '\n')
    return path


def verify(candidate=False):
    path = ROOT / ('local/lock-candidate.json' if candidate else 'lock.json')
    lock = json.loads(path.read_text())
    now = fingerprints()
    want = dict(lock['files'])
    for c in lock.get('changed_after_run', []):   # a logged change after the run: its new fingerprint is the one to match
        want[c['file']] = c['after']
    differ = [f for f, h in want.items() if now.get(f) != h and not (f.startswith('private list') and f not in now)]
    return differ, lock


def log_change(f, what, why):
    """Log a change to a locked file made after the run, with its fingerprint before and after; never in place."""
    path = ROOT / 'lock.json'
    lock = json.loads(path.read_text())
    before = lock['files'].get(f)
    for c in lock['changed_after_run']:
        if c['file'] == f:
            before = c['after']
    after = sha(ROOT / f)
    lock['changed_after_run'].append({'file': f, 'before': before, 'after': after,
                                      'when': dt.datetime.now().isoformat(timespec='seconds'), 'what': what, 'why': why,
                                      'moves_a_number': False})
    path.write_text(json.dumps(lock, indent=1) + '\n')


if __name__ == '__main__':
    cand = '--candidate' in sys.argv
    if sys.argv[1] == 'log':
        log_change(sys.argv[2], sys.argv[3], sys.argv[4])
        print('logged')
    elif sys.argv[1] == 'write':
        print(write(cand))
    else:
        d, _ = verify(cand)
        print('ok' if not d else 'differs: ' + ', '.join(d))
        sys.exit(1 if d else 0)
