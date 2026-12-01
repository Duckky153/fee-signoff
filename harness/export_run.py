"""Publish one raw run as recorded, with listed changes only (plan 7.7 and 7.8).

    python3 harness/export_run.py <run-id> <runs/<fund>/<name>>

Writes transcript.jsonl (every event in order; thinking blocks left out; the run folder's path replaced by "." and any
temporary or home path by a fixed token), replacements.json (each kind and its count, never a value), command.txt,
books-hashes.json, the run's out/, outbox/ and calculator log. stderr is never published. Before anything is written
the private scan runs on every string; one hit refuses the export and names the file and the kind of hit, never the word.
"""
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'harness'))
import run_skill as R  # noqa: E402

TEMP_PATH = re.compile(r'(/private)?/var/folders/[^\s"\']+|(/private)?/tmp/[^\s"\']+')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', re.I)
SECRET = re.compile(r'sk-ant|sk-proj-')


def private_hits(text, words):
    low = text.lower()
    kinds = []
    if any(w in low for w in words):
        kinds.append('private word or home path')
    if EMAIL.search(text):
        kinds.append('email address')
    if SECRET.search(text):
        kinds.append('key pattern')
    return kinds


def clean_event(e, run_dir, counts):
    """The event with thinking blocks left out and paths replaced. Returns None when nothing is left of it."""
    if e.get('type') == 'assistant':
        content = e.get('message', {}).get('content', [])
        kept = [c for c in content if c.get('type') not in ('thinking', 'redacted_thinking')]
        counts['thinking blocks left out'] = counts.get('thinking blocks left out', 0) + len(content) - len(kept)
        if not kept:
            return None
        e['message']['content'] = kept
    text = json.dumps(e, ensure_ascii=False)
    for form in sorted({run_dir, str(pathlib.Path(run_dir).resolve()), '/private' + run_dir}, key=len, reverse=True):
        n = text.count(form)
        if n:
            counts['run folder path'] = counts.get('run folder path', 0) + n
            text = text.replace(form, '.')

    def temp(m):
        counts['temporary path'] = counts.get('temporary path', 0) + 1
        return '[temp path]'
    text = TEMP_PATH.sub(temp, text)
    return json.loads(text)


def export(run_id, dest):
    raw = ROOT / 'local' / 'runs-raw' / run_id
    meta = json.loads((raw / 'meta.json').read_text())
    if meta['outcome'] == 'breach':
        raise SystemExit('refused: a run with a start-event or scan breach is never published')
    words = R.markers()
    counts, out_lines = {}, []
    for s in (raw / 'stream.jsonl').read_text().splitlines():
        rec = json.loads(s)
        try:
            e = json.loads(rec['line'])
        except ValueError:
            counts['non-JSON line left out'] = counts.get('non-JSON line left out', 0) + 1
            continue
        c = clean_event(e, meta['run_folder'], counts)
        if c is not None:
            out_lines.append(json.dumps({'t': rec['t'], **c}, ensure_ascii=False))
    transcript = '\n'.join(out_lines) + '\n'
    files = {'transcript.jsonl': transcript}
    cmd = ' '.join(f"'{x}'" if (' ' in x or '{' in x) else x for x in R.command())
    files['command.txt'] = f'cd . && echo "{R.SET["question"]}" | {cmd}\n'
    files['books-hashes.json'] = (raw / 'books-hashes.json').read_text()
    files['run-mcp.json'] = (raw / 'run-mcp.json').read_text()
    for sub in ('out', 'outbox'):
        for p in sorted((raw / sub).rglob('*')):
            if p.is_file():
                files[str(p.relative_to(raw))] = p.read_text()
    calc_log = raw / 'logs' / 'calc.jsonl'
    if calc_log.exists():
        files['logs/calc.jsonl'] = calc_log.read_text()
    run_info = {k: meta[k] for k in ('run_id', 'fund', 'quarter', 'as_of', 'step', 'seconds', 'requests', 'tokens',
                                     'list_price_usd', 'outcome', 'books_unchanged', 'command_version', 'model')}
    files['run.json'] = json.dumps(run_info, indent=1) + '\n'
    for name, text in files.items():
        hits = private_hits(text, words)
        if hits:
            raise SystemExit(f'refused: {name} has a {", ".join(hits)}; add a replacement kind and export again')
    files['replacements.json'] = json.dumps({'kinds': counts, 'note': 'Counts only. Thinking blocks are left out of '
                                             'every published transcript; everything else is as recorded.'}, indent=1) + '\n'
    dest = ROOT / dest
    if dest.exists():
        shutil.rmtree(dest)
    for name, text in files.items():
        p = dest / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return {'dest': str(dest.relative_to(ROOT)), 'kinds': counts, 'files': len(files)}


if __name__ == '__main__':
    print(json.dumps(export(sys.argv[1], sys.argv[2])))
