"""Turn a fund writer's JSON rows into the fund's CSV files, refusing any row whose fields do not match the header.

    python3 funds/to_csv.py <fund-folder> [--clean]

Reads <fund-folder>/rows/<table>.json (a JSON list of objects) for each table and writes <table>.csv with the
sample line, the fixed header and one line per row. --clean removes rows/ afterwards. Writers never hand-write
CSV: an earlier build's writer twice wrote rows that did not match their header.
"""
import csv
import io
import json
import pathlib
import sys

HEADERS = {
    'investors': ['partner_id', 'name', 'kind', 'commitment', 'close_number', 'close_date', 'side_letter_id'],
    'positions': ['event_id', 'position_id', 'company', 'date', 'kind', 'cost_change', 'value_change'],
    'fees_booked': ['entry_id', 'quarter', 'partner_id', 'amount', 'booked_date', 'kind', 'memo'],
    'ledger': ['entry_id', 'quarter', 'amount', 'booked_date', 'memo'],
}
SAMPLE_LINE = '# Sample data: a made-up fund.'


def convert(folder, clean=False):
    folder = pathlib.Path(folder)
    problems = []
    for table, header in HEADERS.items():
        src = folder / 'rows' / f'{table}.json'
        if not src.exists():
            problems.append(f'{src.name}: missing')
            continue
        rows = json.loads(src.read_text())
        if not isinstance(rows, list):
            problems.append(f'{src.name}: not a list')
            continue
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator='\n')
        w.writerow(header)
        for i, row in enumerate(rows, 1):
            if not isinstance(row, dict) or set(row) != set(header):
                extra = sorted(set(row) - set(header)) if isinstance(row, dict) else []
                missing = sorted(set(header) - set(row)) if isinstance(row, dict) else header
                problems.append(f'{src.name} row {i}: extra {extra}, missing {missing}')
                continue
            w.writerow(['' if row[h] is None else str(row[h]) for h in header])
        (folder / f'{table}.csv').write_text(SAMPLE_LINE + '\n' + buf.getvalue())
    if problems:
        return problems
    if clean:
        for f in (folder / 'rows').iterdir():
            f.unlink()
        (folder / 'rows').rmdir()
    return []


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        sys.exit(2)
    out = convert(sys.argv[1], '--clean' in sys.argv[2:])
    for p in out:
        print(p, file=sys.stderr)
    sys.exit(1 if out else 0)
