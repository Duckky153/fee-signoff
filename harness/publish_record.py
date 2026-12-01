"""After the scored sequence: export every scored run, name the runs the page shows, fill the summaries, build the
page data (plan step 14). Prints only "finished".

    python3 harness/publish_record.py fresh-1
    python3 harness/publish_record.py rehearsal-b      (into local/rehearsal/published, to test the path)
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'harness'))
import export_run  # noqa: E402
import summaries  # noqa: E402
import export  # noqa: E402


def main(name):
    rehearsal = name.startswith('rehearsal')
    record = ROOT / 'local' / 'rehearsal' / 'records' / name if rehearsal else ROOT / 'runs' / name
    out = ROOT / 'local' / 'rehearsal' / 'published' if rehearsal else ROOT / 'runs'
    fund_store = ROOT / 'local' / 'rehearsal' / 'funds' if rehearsal else ROOT / 'funds'
    ck = json.loads((record / 'check.json').read_text())
    mq, sq = ck['main_quarter'], ck['second_quarter']
    published = {}
    for k, r in enumerate(ck['main_runs'], 1):
        folder = f'{name}/{mq}-run-{k}'
        export_run.export(r['run_id'], str((out / folder).relative_to(ROOT)))
        if k == 1:
            published['main'] = {'folder': folder, 'fund': name, 'label': 'Test fund, run 1', 'fund_dir': str((fund_store / name).relative_to(ROOT))}
        elif r['score'].get('right_file') and 'first_right' not in published:
            published['first_right'] = {'folder': folder, 'fund': name, 'label': f'Test fund, run {k}, the first right file',
                                        'fund_dir': str((fund_store / name).relative_to(ROOT))}
    folder = f'{name}/{sq}-run-1'
    export_run.export(ck['second']['run_id'], str((out / folder).relative_to(ROOT)))
    published['second'] = {'folder': folder, 'fund': name, 'label': 'Test fund, the final close quarter',
                           'fund_dir': str((fund_store / name).relative_to(ROOT))}
    for tag, runs, q in (('main', ck['repeats_main'], mq), ('second', ck['repeats_second'], sq)):
        for k, r in enumerate(runs, 1):
            export_run.export(r['run_id'], str((out / f'{name}/{q}-repeat-{k}').relative_to(ROOT)))
    export_run.export(ck['missing']['run_id'], str((out / f'{name}-missing/{ck["missing"]["quarter"]}-run-1').relative_to(ROOT)))
    practice = ROOT / 'runs' / 'practice-a' / '2026-Q1-run-1'
    if practice.exists():
        published['practice'] = {'folder': 'practice-a/2026-Q1-run-1', 'fund': 'practice-a',
                                 'label': 'Practice fund (the skill was built on it)', 'base': 'runs'}
    (record / 'published.json').write_text(json.dumps(published, indent=1) + '\n')
    summaries.summarize(record)
    if not rehearsal:
        export.build(record=record, base=out)
    return published


if __name__ == '__main__':
    main(sys.argv[1])
    print('finished')
