"""The publish scan: refuses a public file that holds a private word, a dash, or wording the build's rules forbid.

    python3 tests/publish_scan.py <folder> <private list>

Run by publish.sh on the public copy before any push, and by the tests on the build's public files. The private
list is never published, and every string that names the company is read from it at scan time, never written here.
"""
import json
import pathlib
import re
import sys

SKIP_SUFFIXES = {".png", ".jpg", ".woff2", ".woff", ".ttf", ".ico", ".pdf", ".gz"}
PROSE = (".md",)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27bf\U0001F000-\U0001F2FF]")


def boundary(word, cs):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", 0 if cs else re.I)


def allowed_for(rel, allow):
    out = []
    for key, words in allow.items():
        if rel == key or (key.endswith("/") and rel.startswith(key)) or rel.endswith("/" + key):
            out += words
    return out


def is_prose(rel, checks):
    return rel.endswith(PROSE) or rel.startswith("site/") or rel in (checks or {}).get("visible_files", [])


def field_hits(text, checks, exempt_ok=0):
    """Public-list words (advice, tax, legal, blame, field norms) in a text, after removing the exceptions and up to
    exempt_ok copies of the one exempt sentence. Returns a list of the words found."""
    t = text
    for _ in range(exempt_ok):
        t = t.replace(checks["exempt_sentence"], " ", 1)
    for ex in checks.get("exceptions", []):
        t = re.sub(re.escape(ex), " ", t, flags=re.I)
    hits = []
    for group, words in checks["field"].items():
        cs = group.endswith("_cs")
        for w in words:
            if boundary(w, cs).search(t):
                hits.append(w)
    return hits


def scan_text(rel, text, cfg, checks=None):
    """Every problem in one public file, as strings."""
    bad = []
    ok = allowed_for(rel, cfg.get("allow", {}))
    is_code = rel.endswith(".py") or rel.startswith("tests/")
    code_ok = set(cfg.get("code_ok", [])) if is_code else set()
    low = text.lower()
    for w in cfg.get("words", []):
        if w.lower() in low and w not in ok and w not in code_ok:
            bad.append(f"{rel}: {w}")
    for w in cfg.get("code_ok", []):
        if not is_code and w.lower() in low and w not in ok:
            bad.append(f"{rel}: {w}")
    for w in cfg.get("whole", []):
        if boundary(w, False).search(text) and w not in ok:
            bad.append(f"{rel}: {w} (whole word)")
    for w in cfg.get("whole_cs", []):
        if boundary(w, True).search(text) and w not in ok:
            bad.append(f"{rel}: {w} (whole word)")
    for w in cfg.get("personal", []):
        if w and w.lower() in low:
            bad.append(f"{rel}: a personal detail")
    for w, cap in cfg.get("max_count", {}).get(rel, {}).items():
        n = len(boundary(w, False).findall(text))
        if n > cap:
            bad.append(f"{rel}: {w} appears {n} times (at most {cap})")
    pat = cfg.get("phone_pattern")
    if pat:
        for m in re.finditer(pat, text):
            if not m.group(0).replace(".", "-").replace(" ", "-").startswith(cfg.get("phone_ok_prefix", "555-01")):
                bad.append(f"{rel}: a phone number")
                break
    transcript = rel.startswith("runs/") and rel.endswith("transcript.jsonl")   # published as recorded, never edited
    if ("\u2014" in text or "\u2013" in text) and not transcript:
        bad.append(f"{rel}: a long dash")
    if EMOJI.search(text):
        bad.append(f"{rel}: an emoji")
    if checks and not rel.startswith(("funds/", "truth/")):   # the sample funds are checked another way (plan 13.5)
        bad += general_checks(rel, text, checks, [w for w in cfg.get("prose_fail", []) if w not in ok])
    return bad


def general_checks(rel, text, checks, extra=()):
    """The general wording checks (plan 13.2), on prose and visible files (never the font license or style sheets)."""
    bad = []
    if not is_prose(rel, checks) or rel.endswith((".css", "OFL.txt", ".js", ".woff2")):
        return bad
    if rel.endswith("SKILL.md") and text.startswith("---"):
        text = text.split("---", 2)[-1]   # the frontmatter names tools, not prose
    if rel == "site/data/page.json":
        # Only the page's own sentences: the run records and sample documents are checked by the export's scan.
        try:
            d = json.loads(text)
            text = json.dumps({"summary": d.get("summary"), "procedure": d.get("procedure")})
        except ValueError:
            pass
    if rel.endswith(".json"):
        # Check each string value on its own, so separate sentences are never run together.
        try:
            vals = []
            def walk(v):
                if isinstance(v, str):
                    vals.append(v)
                elif isinstance(v, dict):
                    for x in v.values():
                        walk(x)
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
            walk(json.loads(text))
            text = "\n\n".join(vals)
        except ValueError:
            pass
    for w in list(checks.get("hard_fail", [])) + list(extra):
        if boundary(w, False).search(text):
            bad.append(f"{rel}: {w} (wording)")
    for w in checks.get("hard_fail_cs", []):
        if boundary(w, True).search(text):
            bad.append(f"{rel}: {w} (wording)")
    for w in checks.get("british", []):
        if boundary(w, False).search(text):
            bad.append(f"{rel}: {w} (British spelling)")
    if re.search(r"\S \- \S", re.sub(r"```.*?```", " ", text, flags=re.S)):
        bad.append(f"{rel}: a spaced hyphen used as a dash")
    if re.search(r"(?<![A-Za-z])live(?![A-Za-z])", text, re.I):
        bad.append(f"{rel}: live (wording; say online)")
    if any(rel.startswith(p) for p in checks.get("no_mcp_in", [])) and boundary("MCP", True).search(text):
        bad.append(f"{rel}: MCP on the page")
    for sentence in re.split(r"(?<=[.!?])\s+|\n\n", text):
        s = sentence.lower()
        if re.search(r"\b(reviewer|reader|checker)s?\b", s) and not re.search(r"\bai\b", s):
            bad.append(f"{rel}: reviewer, reader or checker without AI: {sentence[:60]}")
        if re.search(r"\bclaude\b", s) and re.search(r"\b(built|made|written|wrote|coded|generated|powered)\b", s):
            bad.append(f"{rel}: Claude beside a build verb: {sentence[:60]}")
    return bad


def scan_folder(root, cfg, checks=None):
    root = pathlib.Path(root)
    bad = []
    for f in sorted(root.rglob("*")):
        if not f.is_file() or ".git" in f.parts or f.suffix in SKIP_SUFFIXES:
            continue
        bad += scan_text(str(f.relative_to(root)), f.read_text(errors="ignore"), cfg, checks)
    return bad


def main(argv):
    root, private = argv[1], argv[2]
    cfg = json.loads(pathlib.Path(private).read_text())
    checks_path = pathlib.Path(root) / "checks.json"
    checks = json.loads(checks_path.read_text()) if checks_path.exists() else None
    bad = scan_folder(root, cfg, checks)
    if bad:
        print("Refusing: private words or banned wording in the public files:", *bad[:200], sep="\n  ")
        return 1
    print("publish scan: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
