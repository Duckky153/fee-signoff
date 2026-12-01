"""One recorded run of the skill, or the no-model preflight. Private outputs only; export_run.py publishes.

    python3 harness/run_skill.py <fund> <quarter> [--step practice|recording|rehearsal|scored|repeat|reserve] [--fund-dir DIR]
    python3 harness/run_skill.py --preflight <fund> <quarter>

A run: refuse past the caps or with a key set; build a fresh run folder at a neutral path from the locked files; run
the command line with the question on stdin and a minimal environment; stop at the per-run caps; check the start
event and scan the stream and stderr for private words; keep everything in local/runs-raw/<run-id>/; log one line in
cache/model-usage.jsonl; remove the run folder. Prints one JSON line with the run id and its outcome, never a value
from the fund.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
SET = json.loads((ROOT / 'harness' / 'settings.json').read_text())
BUILTINS = json.loads((ROOT / 'harness' / 'allowed-builtins.json').read_text())
LEDGER = ROOT / 'cache' / 'model-usage.jsonl'
RAW = ROOT / 'local' / 'runs-raw'


def ledger():
    rows = [json.loads(ln) for ln in LEDGER.read_text().splitlines()] if LEDGER.exists() else []
    runs = SET['spent_before_harness']['runs'] + sum(1 for r in rows if r.get('step') != 'preflight')
    tokens = SET['spent_before_harness']['tokens_counted'] + sum(r.get('tokens_counted', 0) for r in rows)
    return runs, tokens


def markers():
    """Words that must never appear in a stream or stderr: his details, his paths and the words found only in his own
    instructions. All of them are read at run time from the private list; none is written in this public file."""
    cfg = json.loads((ROOT / 'local' / 'private-words.json').read_text())
    return sorted({w.lower() for w in cfg.get('personal', []) + cfg.get('markers', []) if w})


def scan(text, words):
    low = text.lower()
    return sorted({w for w in words if w in low})


def env_for(config_dir=None):
    for k in SET['refuse_if_set']:
        if os.environ.get(k):
            raise SystemExit(f'refused: {k} is set')
    env = {k: os.environ[k] for k in SET['env_keep'] if k in os.environ}
    env.update(SET['env_set'])
    if config_dir:
        env['CLAUDE_CONFIG_DIR'] = config_dir
    return env


def check_version(env):
    v = subprocess.run([SET['command'], '--version'], capture_output=True, text=True, env=env).stdout.split()[0]
    if v != SET['command_version']:
        raise SystemExit(f'refused: the command line is {v}, the lock says {SET["command_version"]}')


def tree_hash(folder):
    out = {}
    for p in sorted(pathlib.Path(folder).rglob('*')):
        if p.is_file():
            out[str(p.relative_to(folder))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def build_folder(run_dir, fund_dir, as_of):
    run_dir.mkdir(parents=True)
    (run_dir / '.claude' / 'skills' / 'fee-signoff').mkdir(parents=True)
    shutil.copyfile(ROOT / 'harness' / 'run-settings.json', run_dir / '.claude' / 'settings.json')
    shutil.copyfile(ROOT / '.claude' / 'skills' / 'fee-signoff' / 'SKILL.md', run_dir / '.claude' / 'skills' / 'fee-signoff' / 'SKILL.md')
    shutil.copytree(ROOT / 'servers', run_dir / 'servers', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    fid = pathlib.Path(fund_dir).name
    dst = run_dir / 'funds' / fid
    shutil.copytree(fund_dir, dst)
    for p in dst.iterdir():
        p.chmod(0o444)
    dst.chmod(0o555)
    for sub in ('out', 'outbox', 'logs'):
        (run_dir / sub).mkdir()
    common = {'FUND_DIR': f'funds/{fid}', 'AS_OF': as_of}
    mcp = {'mcpServers': {
        'books': {'command': 'python3', 'args': ['-I', 'servers/books/server.py'], 'env': {**common, 'CALL_LOG': 'logs/books.jsonl'}},
        'calc': {'command': 'python3', 'args': ['-I', 'servers/calc/server.py'],
                 'env': {**common, 'OUT_DIR': 'out', 'OUTBOX_DIR': 'outbox', 'CALL_LOG': 'logs/calc.jsonl'}}}}
    (run_dir / 'run-mcp.json').write_text(json.dumps(mcp, indent=1))
    return dst


def command():
    return [SET['command'], '-p', '--model', SET['model'], '--effort', SET['effort'], '--setting-sources', 'project',
            '--settings', '{"autoMemoryEnabled": false}', '--strict-mcp-config', '--mcp-config', 'run-mcp.json',
            '--tools', SET['tools'], '--allowedTools', *SET['allowed_tools'], '--disallowedTools', *SET['disallowed_tools'],
            '--permission-mode', 'dontAsk', '--permission-prompts', 'none', '--no-session-persistence', '--no-chrome',
            '--output-format', 'stream-json', '--verbose']


def start_event_problems(init, run_dir, signed_out=False):
    """Every way the start event differs from what the lock allows. Empty means the run may be kept."""
    p = []
    if not init:
        return ['no start event']
    if init.get('model') != SET['model']:
        p.append('model')
    want = sorted(['Skill'] + SET['mcp_tools'])
    if sorted(init.get('tools') or []) != want:
        p.append('tools')
    if SET['denied_probe'] in (init.get('tools') or []):
        p.append('the denied probe is present (the settings file was not applied)')
    servers = {s.get('name'): s.get('status') for s in init.get('mcp_servers') or []}
    if servers != {'books': 'connected', 'calc': 'connected'} or init.get('mcp_server_errors'):
        p.append('servers')
    allowed = [x for x in BUILTINS['skills'] if not (signed_out and x in BUILTINS.get('signed_out_missing', []))]
    if sorted(init.get('skills') or []) != sorted(allowed + ['fee-signoff']):
        p.append('skills')
    if sorted(x.get('name') for x in init.get('plugins') or []) != sorted(BUILTINS['plugins']):
        p.append('plugins')
    if init.get('memory_paths'):
        p.append('memory paths')
    if run_dir and os.path.realpath(init.get('cwd', '')) != os.path.realpath(run_dir):
        p.append('cwd')
    return p


def preflight(fund, quarter):
    """The no-model check of the start event: an empty, signed-out config folder, the exact command and servers.
    No model is called. Logged as a preflight; it does not count as a run."""
    fund_dir = ROOT / 'funds' / fund
    as_of = json.loads((fund_dir / 'quarters.json').read_text())['quarters'][quarter]['as_of']
    cfg = tempfile.mkdtemp(prefix='fd-preflight-cfg-')
    run_dir = pathlib.Path(tempfile.mkdtemp(prefix='fd-preflight-')) / 'run'
    try:
        env = env_for(cfg)
        build_folder(run_dir, fund_dir, as_of)
        done = subprocess.run(command(), input=SET['question'], capture_output=True, text=True, env=env, cwd=run_dir, timeout=180)
        events = [json.loads(ln) for ln in done.stdout.splitlines() if ln.strip().startswith('{')]
        init = next((e for e in events if e.get('type') == 'system' and e.get('subtype') == 'init'), None)
        result = next((e for e in events if e.get('type') == 'result'), {})
        usage = result.get('usage') or {}
        tokens = sum(usage.get(k, 0) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'))
        probs = start_event_problems(init, run_dir, signed_out=True)
        have = set((init or {}).get('skills') or [])
        want = set(BUILTINS['skills'] + ['fee-signoff'])
        out = {'step': 'preflight', 'time': dt.datetime.now().isoformat(timespec='seconds'), 'fund': fund, 'quarter': quarter,
               'start_event_ok': not probs, 'problems': probs, 'model_tokens': tokens,
               'skills_extra': sorted(have - want), 'skills_missing': sorted(want - have)}
        LEDGER.parent.mkdir(exist_ok=True)
        with LEDGER.open('a') as f:
            f.write(json.dumps({**out, 'tokens_counted': tokens}) + '\n')
        return out
    finally:
        shutil.rmtree(cfg, ignore_errors=True)
        shutil.rmtree(run_dir.parent, ignore_errors=True)


def run(fund, quarter, step='practice', fund_dir=None):
    fund_dir = pathlib.Path(fund_dir) if fund_dir else ROOT / 'funds' / fund
    q = json.loads((fund_dir / 'quarters.json').read_text())
    as_of = q['quarters'][quarter]['as_of']
    env = env_for()
    check_version(env)
    runs, tokens = ledger()
    if runs + 1 > SET['cap_runs'] or tokens + SET['worst_tokens_per_run'] > SET['cap_tokens']:
        raise SystemExit('refused: the build cap would be passed')
    run_id = f'run-{runs + 1:04d}'
    run_dir = pathlib.Path(SET['run_root']) / run_id
    if run_dir.exists():
        raise SystemExit(f'refused: {run_dir} exists')
    words = markers()
    dst = build_folder(run_dir, fund_dir, as_of)
    before = tree_hash(dst)
    t0 = time.time()
    proc = subprocess.Popen(command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=env, cwd=run_dir, start_new_session=True)
    proc.stdin.write(SET['question'])
    proc.stdin.close()
    stream, usage_by_msg, stopped = [], {}, None
    for line in proc.stdout:
        t = round(time.time() - t0, 3)
        stream.append({'t': t, 'line': line.rstrip('\n')})
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'assistant':
            m = e.get('message') or {}
            if m.get('id') and m.get('usage'):
                usage_by_msg[m['id']] = m['usage']
        so_far = sum(sum(u.get(k, 0) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens',
                                                 'output_tokens')) for u in usage_by_msg.values())
        why = ('tokens' if so_far > SET['run_stop_tokens'] else 'requests' if len(usage_by_msg) > SET['run_stop_requests']
               else 'seconds' if time.time() - t0 > SET['run_stop_seconds'] else None)
        if why and not stopped:
            stopped = why
            os.killpg(proc.pid, signal.SIGINT)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
    err = proc.stderr.read()
    proc.wait()
    seconds = round(time.time() - t0, 1)
    after = tree_hash(dst)
    events = []
    for s in stream:
        try:
            events.append(json.loads(s['line']))
        except ValueError:
            pass
    init = next((e for e in events if e.get('type') == 'system' and e.get('subtype') == 'init'), None)
    result = next((e for e in events if e.get('type') == 'result'), None)
    usage = (result or {}).get('usage') or {}
    tok = {k: usage.get(k, 0) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')}
    counted = sum(tok.values()) if result and usage else SET['worst_tokens_per_run']
    problems = start_event_problems(init, run_dir)
    stream_text = '\n'.join(s['line'] for s in stream)
    hits_stream, hits_err = scan(stream_text.replace(str(run_dir), '.'), words), scan(err, words)
    breach = bool(problems or hits_stream or hits_err)
    usage_limit = bool(result and 'usage limit' in json.dumps(result).lower())
    outcome = ('breach' if breach else 'stopped_' + stopped if stopped else 'no_result' if not result
               else 'error' if result.get('is_error') else 'ok')
    raw = RAW / run_id
    raw.mkdir(parents=True)
    (raw / 'stream.jsonl').write_text('\n'.join(json.dumps(s) for s in stream) + '\n')
    (raw / 'stderr.txt').write_text(err)
    for sub in ('out', 'outbox', 'logs'):
        shutil.copytree(run_dir / sub, raw / sub)
    shutil.copyfile(run_dir / 'run-mcp.json', raw / 'run-mcp.json')
    (raw / 'books-hashes.json').write_text(json.dumps({'before': before, 'after': after, 'same': before == after}, indent=1))
    meta = {'run_id': run_id, 'fund': fund, 'quarter': quarter, 'as_of': as_of, 'step': step, 'seconds': seconds,
            'requests': len(usage_by_msg), 'tokens': tok, 'tokens_counted': counted,
            'list_price_usd': (result or {}).get('total_cost_usd'), 'outcome': outcome, 'stopped': stopped,
            'usage_limit': usage_limit, 'exited_before_start_event': init is None,
            'start_event_problems': problems, 'marker_hits': len(hits_stream) + len(hits_err),
            'permission_denials': len((result or {}).get('permission_denials') or []), 'books_unchanged': before == after,
            'run_folder': str(run_dir), 'started': dt.datetime.fromtimestamp(t0).isoformat(timespec='seconds'),
            'command_version': SET['command_version'], 'model': SET['model']}
    (raw / 'meta.json').write_text(json.dumps(meta, indent=1))
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open('a') as f:
        f.write(json.dumps({k: meta[k] for k in ('run_id', 'fund', 'quarter', 'as_of', 'step', 'seconds', 'requests', 'tokens',
                                                 'tokens_counted', 'list_price_usd', 'outcome')} |
                           {'time': meta['started']}) + '\n')
    os.chmod(dst, 0o755)
    for p in dst.iterdir():
        p.chmod(0o644)
    shutil.rmtree(run_dir, ignore_errors=True)
    if not (before == after):
        print(json.dumps({'run_id': run_id, 'outcome': 'books changed'}))
        raise SystemExit('the books changed during a run: the build stops')
    return meta


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--preflight':
        print(json.dumps(preflight(a[1], a[2])))
    else:
        step = a[a.index('--step') + 1] if '--step' in a else 'practice'
        fdir = a[a.index('--fund-dir') + 1] if '--fund-dir' in a else None
        m = run(a[0], a[1], step, fdir)
        print(json.dumps({k: m[k] for k in ('run_id', 'outcome', 'seconds', 'requests', 'tokens_counted', 'start_event_problems',
                                             'marker_hits', 'books_unchanged')}))
