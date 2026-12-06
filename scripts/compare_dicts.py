#!/usr/bin/env python3
"""Compare the suggestions of two dictionaries for some typed words, using
'cdict-tool query'.

Usage:
  compare_dicts.py CDICT_TOOL SUBST_FILE OLD.dict NEW.dict WORD...

Dictionaries may be gzip compressed. For each word, prints whether it is
found, then the completions and close matches given by each dictionary, with
their frequency (0 to 15).
"""

import gzip
import os
import re
import subprocess
import sys
import tempfile

LINE_RE = re.compile(r'^(found|prefix|close match): "(.*)"(?: distance=\d+)? freq=(\d+)')


def unescape(s):
    # cdict-tool prints non-ASCII bytes as OCaml escapes ("\195\169").
    return re.sub(rb"\\(\d{3})", lambda m: bytes([int(m.group(1))]),
                  s.encode()).decode("utf-8", "replace")


def query(tool, subst, path, word):
    p = subprocess.run([tool, "query", "-s", subst, path, word],
                       capture_output=True, text=True)
    found, prefix, close = False, [], []
    for line in p.stdout.splitlines():
        m = LINE_RE.match(line)
        if not m:
            continue
        kind, w, f = m.group(1), unescape(m.group(2)), m.group(3)
        if kind == "found":
            found = True
        lst = prefix if kind == "prefix" else close
        item = "%s(%s)" % (w, f)
        if kind != "found" and item not in lst:
            lst.append(item)
    return found, prefix, close


def uncompressed(path, tmpdir):
    with open(path, "rb") as f:
        if f.read(2) != b"\x1f\x8b":
            return path
    out = os.path.join(tmpdir, "%d.dict" % len(os.listdir(tmpdir)))
    with gzip.open(path, "rb") as f, open(out, "wb") as o:
        o.write(f.read())
    return out


def main():
    tool, subst, old, new = sys.argv[1:5]
    with tempfile.TemporaryDirectory() as tmp:
        old, new = uncompressed(old, tmp), uncompressed(new, tmp)
        for word in sys.argv[5:]:
            print("%s:" % word)
            for name, path in (("old", old), ("new", new)):
                found, prefix, close = query(tool, subst, path, word)
                print("  %s %s prefix: %s | close: %s" % (
                    name, "found" if found else "-----",
                    " ".join(prefix[:6]), " ".join(close[:5])))


if __name__ == "__main__":
    main()
