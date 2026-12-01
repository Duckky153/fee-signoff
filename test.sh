#!/bin/sh
# Every test: no model, no key, no browser.
set -e
cd "$(dirname "$0")"
python3 -m unittest discover -s tests -q
python3 -m unittest discover -s check/tests -q
python3 signoff.py export --check
python3 signoff.py verify
echo "all tests passed"
