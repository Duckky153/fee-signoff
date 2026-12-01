"""The scored sequence (tests/PROTOCOL.md section 3), unattended.

    python3 harness/scored_run.py fresh-1       the fair test, against lock.json and sealed.sha256
    python3 harness/scored_run.py rehearsal-b   the rehearsal on practice B, against local/lock-candidate.json

Prints only "finished" (or why it stopped) and the record's folder. Everything it measures goes into check.json and
timeline.json; summaries.py turns those into sentences.

Machine faults are a closed list read from machine signals only: the usage-limit text in a run's result event; the
command exiting before its start event; a sleep or power event in the window, from the system's power log. A machine
fault before any calculator result exists abandons the sequence (it restarts later from the load, with a fresh t0, and
the result line says so). Everything else is a failed run that counts 0 right while the clock runs on. A start-event,
marker or stderr breach stops the sequence.
"""
import datetime as dt
import hashlib
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'harness'))
import lock as LK  # noqa: E402
import run_skill as R  # noqa: E402
import offline  # noqa: E402

BACKSTOP_SECONDS = 3600
MAIN_RUNS = 3
REPEATS = 3


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def other_model_runs():
    """Count other `claude -p` processes on this Mac (another build's model run); the sequence waits for none."""
    out = subprocess.run(['pgrep', '-f', 'claude -p'], capture_output=True, text=True).stdout.split()
    return len(out)


def sleep_events(since, until):
    """Sleep or wake lines in the system power log between two epoch times (the watcher's signal)."""
    out = subprocess.run(['pmset', '-g', 'log'], capture_output=True, text=True).stdout.splitlines()
    hits = 0
    for line in out:
        m = re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) ([+-]\d{4})\s+(Sleep|Wake|DarkWake)\s', line)
        if m:
            t = dt.datetime.strptime(m.group(1) + ' ' + m.group(2), '%Y-%m-%d %H:%M:%S %z').timestamp()
            if since <= t <= until:
                hits += 1
    return hits


def write_transcript(raw):
    """check_run.py reads assistant text from transcript.jsonl; the raw stream wraps each line with its time."""
    lines = []
    for s in (raw / 'stream.jsonl').read_text().splitlines():
        rec = json.loads(s)
        if rec['line'].startswith('{'):
            lines.append(rec['line'])
    (raw / 'transcript.jsonl').write_text('\n'.join(lines) + '\n')


def receipt_epoch(raw, meta):
    """The run script's receipt time of the compute_fees result that wrote a file, as an epoch time, or None."""
    start = dt.datetime.fromisoformat(meta['started']).timestamp()
    ids = set()
    for s in (raw / 'stream.jsonl').read_text().splitlines():
        rec = json.loads(s)
        try:
            e = json.loads(rec['line'])
        except ValueError:
            continue
        if e.get('type') == 'assistant':
            for c in e['message'].get('content', []):
                if c.get('type') == 'tool_use' and c['name'] == 'mcp__calc__compute_fees':
                    ids.add(c['id'])
        if e.get('type') == 'user' and isinstance(e['message'].get('content'), list):
            for c in e['message']['content']:
                if c.get('type') == 'tool_result' and c.get('tool_use_id') in ids and not c.get('is_error'):
                    return start + rec['t']
    return None


def score(raw, store, fund, quarter, as_of, missing=False):
    write_transcript(raw) if (raw / 'stream.jsonl').exists() else None
    args = [sys.executable, str(ROOT / 'check' / 'check_run.py'), str(raw), str(store / 'funds' / fund),
            str(store / 'truth' / f'{fund}.json'), quarter, '--as-of', as_of] + (['--missing'] if missing else [])
    out = subprocess.run(args, capture_output=True, text=True)   # never -I: check_run imports recompute beside it
    try:
        return json.loads(out.stdout)
    except ValueError:
        return {'error': 'the check could not read this run', 'right_file': False}


def main(name):
    rehearsal = name.startswith('rehearsal')
    store = ROOT / 'local' / 'rehearsal' if rehearsal else ROOT
    record = store / 'records' / name if rehearsal else ROOT / 'runs' / name
    fund, missing_fund = name, f'{name}-missing'
    archives = {fund: ROOT / 'sealed' / f'{fund}.tar.gz', missing_fund: ROOT / 'sealed' / f'{missing_fund}.tar.gz'}
    if rehearsal:
        archives = {fund: store / f'{fund}.tar.gz', missing_fund: store / f'{missing_fund}.tar.gz'}
    # 1. The lock, the archives, the caps, the Mac.
    differ, lock = LK.verify(candidate=rehearsal)
    if differ:
        return f'stopped: locked files differ: {", ".join(differ[:5])}'
    for f, arc in archives.items():
        want = (lock.get('rehearsal_hashes') or {}).get(f) if rehearsal else lock['sealed'].get(f'sealed/{f}.tar.gz')
        if not arc.exists() or sha(arc) != want:
            return f'stopped: archive {f} does not match the lock'
    if (record / 'check.json').exists():
        return 'stopped: a scored record for this lock already exists'
    runs, tokens = R.ledger()
    if runs + 11 > R.SET['cap_runs'] + (0 if rehearsal else 0) or tokens + 11 * R.SET['worst_tokens_per_run'] > R.SET['cap_tokens']:
        return 'stopped: the caps do not allow the whole sequence at its worst'
    if other_model_runs():
        return 'stopped: another model run is in progress on this Mac'
    pre = R.preflight('practice-a', '2026-Q1')
    if not pre['start_event_ok']:
        return f'stopped: the no-model preflight found drift: {pre["problems"]}'
    # 2. Load: unpack, check the manifests, run the locked fund check, make read-only. The clock starts.
    for f, arc in archives.items():
        dest = store / 'funds' / f
        if dest.exists():
            return f'stopped: {f} is already unpacked'
        with tarfile.open(arc) as tar:
            tar.extractall(store, filter='data')
    for f in archives:
        folder = store / 'funds' / f
        man = json.loads((folder / 'manifest.json').read_text())['files']
        if any(sha(folder / n) != h for n, h in man.items()):
            return f'stopped: {f} does not match its manifest'
    checks = {fund: [], missing_fund: ['--missing-of', str(store / 'funds' / fund)]}
    for f, extra in checks.items():
        flags = ([] if rehearsal else ['--fresh']) if f == fund else extra
        out = subprocess.run([sys.executable, '-I', str(ROOT / 'funds' / 'check_fund.py'), str(store / 'funds' / f),
                              str(store / 'truth' / f'{f}.json'), '--recompute', str(ROOT / 'check' / 'recompute.py')] + flags,
                             capture_output=True, text=True)
        ok = json.loads(out.stdout)['pass'] if out.stdout.startswith('{') else False
        if not ok:
            return f'stopped: the locked fund check failed on {f}'
    for f in archives:
        folder = store / 'funds' / f
        for p in folder.iterdir():
            p.chmod(0o444)
    t0 = time.time()
    record.mkdir(parents=True, exist_ok=True)
    timeline = {'t0': dt.datetime.fromtimestamp(t0).isoformat(timespec='seconds'), 't0_epoch': t0, 'lock_written': lock['written'],
                'runs': [], 'first_right_file': None, 'minutes': None, 'restart': False}
    q = json.loads((store / 'funds' / fund / 'quarters.json').read_text())
    main_q, second_q = q['main'], q['second']
    as_of = {main_q: q['quarters'][main_q]['as_of'], second_q: q['quarters'][second_q]['as_of']}
    check = {'fund': fund, 'main_quarter': main_q, 'second_quarter': second_q, 'main_runs': [], 'second': None,
             'repeats_main': [], 'repeats_second': [], 'missing': None, 'true_terms': {}, 'no_ai': {}}
    calc_result_seen = False

    def one(fund_name, quarter, step, missing=False):
        nonlocal calc_result_seen
        fund_dir = store / 'funds' / fund_name
        meta = R.run(fund_name, quarter, step, fund_dir)
        raw = ROOT / 'local' / 'runs-raw' / meta['run_id']
        rec = {'run_id': meta['run_id'], 'step': step, 'quarter': quarter, 'outcome': meta['outcome'],
               'start': meta['started'], 'seconds': meta['seconds']}
        machine = meta['usage_limit'] or meta['exited_before_start_event'] or \
            sleep_events(dt.datetime.fromisoformat(meta['started']).timestamp(), time.time()) > 0
        rec['machine_fault'] = bool(machine)
        if meta['outcome'] == 'breach':
            rec['score'] = None
            return rec, 'breach'
        s = score(raw, store, fund_name, quarter, as_of.get(quarter, q['quarters'].get(quarter, {}).get('as_of')), missing)
        rec['score'] = s
        asks = []
        log = raw / 'logs' / 'calc.jsonl'
        if log.exists():
            asks = [json.loads(ln) for ln in log.read_text().splitlines()
                    if '"ask_about_terms"' in ln and '"outcome": "ok"' in ln]
        rec['asked'] = bool(asks)
        rec['asked_clauses'] = asks[0].get('clauses') if asks else None
        rec['asked_field'] = asks[0].get('field') if asks else None
        res_file = raw / 'out' / quarter / 'result.json'
        if res_file.exists():
            res = json.loads(res_file.read_text())
            rec['not_tying'] = [{'partner_id': x['partner_id'], 'name': x['name'], 'booked': x['booked'], 'fee': x['fee']}
                                for x in res['rows'] if not x['ties']]
            rec['ledger_entry'] = res['total'].get('ledger_entry')
        r_epoch = receipt_epoch(raw, meta)
        rec['compute_fees_receipt'] = r_epoch
        if r_epoch:
            calc_result_seen = True
        return rec, 'machine' if machine else 'ok'

    # 3 and 4. The main quarter: up to three runs, the clock running, until the first right file.
    for k in range(1, MAIN_RUNS + 1):
        if time.time() - t0 > BACKSTOP_SECONDS:
            break
        was_seen = calc_result_seen
        rec, kind = one(fund, main_q, 'scored')
        rec['run_number'] = k
        timeline['runs'].append(rec)
        check['main_runs'].append(rec)
        if kind == 'breach':
            json.dump(check, open(record / 'check.json', 'w'), indent=1)
            json.dump(timeline, open(record / 'timeline.json', 'w'), indent=1)
            return 'stopped: a start-event or private-word breach (the run is not published)'
        if kind == 'machine' and not was_seen and not calc_result_seen:
            timeline['abandoned_for_machine_fault'] = rec['run_id']
            json.dump(timeline, open(record / 'timeline-abandoned.json', 'w'), indent=1)
            return 'stopped: a machine fault before any calculator result; restart from the load later'
        if rec['score'].get('right_file'):
            timeline['first_right_file'] = {'run_number': k, 'run_id': rec['run_id'], 'receipt': rec['compute_fees_receipt']}
            timeline['minutes'] = math.ceil((rec['compute_fees_receipt'] - t0) / 60)
            timeline['seconds'] = round(rec['compute_fees_receipt'] - t0, 1)
            break
    # 5. The second quarter, one run, no clock.
    rec, kind = one(fund, second_q, 'scored')
    check['second'] = rec
    if kind == 'breach':
        json.dump(check, open(record / 'check.json', 'w'), indent=1)
        return 'stopped: a breach on the second quarter'
    # 6. Repeats.
    for _ in range(REPEATS):
        check['repeats_main'].append(one(fund, main_q, 'repeat')[0])
    for _ in range(REPEATS):
        check['repeats_second'].append(one(fund, second_q, 'repeat')[0])
    # 7. The missing-term run.
    mq = json.loads((store / 'funds' / missing_fund / 'quarters.json').read_text())
    as_of[mq['main']] = mq['quarters'][mq['main']]['as_of']
    check['missing'] = one(missing_fund, mq['main'], 'scored', missing=True)[0]
    # 8 and 9. The calculator given the true terms; the no-AI comparison.
    for quarter in (main_q, second_q):
        d = record / 'offline' / f'true-terms-{quarter}'
        refused = offline.true_terms_run(store / 'funds' / fund, store / 'truth' / f'{fund}.json', quarter, as_of[quarter], d)
        check['true_terms'][quarter] = {'refused': refused['refused'], 'score': score(d, store, fund, quarter, as_of[quarter])}
        d = record / 'offline' / f'no-ai-{quarter}'
        refused = offline.no_ai_run(store / 'funds' / fund, quarter, as_of[quarter], d)
        check['no_ai'][quarter] = {'refused': refused['refused'], 'field': refused.get('field'),
                                   'score': score(d, store, fund, quarter, as_of[quarter])}
    timeline['finished'] = dt.datetime.now().isoformat(timespec='seconds')
    json.dump(check, open(record / 'check.json', 'w'), indent=1)
    json.dump(timeline, open(record / 'timeline.json', 'w'), indent=1)
    return f'finished: {record.relative_to(ROOT)}'


if __name__ == '__main__':
    print(main(sys.argv[1]))
