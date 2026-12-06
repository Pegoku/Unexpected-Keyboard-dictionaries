#!/usr/bin/env python3
"""Count how words are capitalized in a text corpus, to choose between
"french" and "French" or "may" and "May" in gen_wordlist.py. The first word
of each phrase is not counted, as it is capitalized anyway.

Usage: count_case.py [--max-lines N] CORPUS... > case_counts.tsv

CORPUS files are plain text or gzip compressed text. The output contains one
word per line, as it appears in the text, and its number of occurrences,
separated by a tab. Words seen fewer than 2 times are omitted.
"""

import argparse
import gzip
import itertools
import re
import sys
from collections import Counter
from multiprocessing import Pool

# Same tokenization as gen_bigrams.py.
WORD_RE = re.compile(r"[^\W\d_]+(?:[·'][^\W\d_]+)*")
BREAK_RE = re.compile(r"[.!?;:,()\[\]{}\"«»“”…—–/|¿¡]")


def count_chunk(lines):
    c = Counter()
    for line in lines:
        line = line.replace("’", "'")
        for phrase in BREAK_RE.split(line):
            words = WORD_RE.findall(phrase)
            c.update(words[1:])
    return c


def read_chunks(path, max_lines, size=20000):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:
        lines = itertools.islice(f, max_lines) if max_lines else f
        while chunk := list(itertools.islice(lines, size)):
            yield chunk


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("corpus", nargs="+")
    ap.add_argument("--max-lines", type=int, default=None,
                    help="Read at most N lines from each corpus.")
    args = ap.parse_args()
    total = Counter()
    with Pool() as pool:
        for path in args.corpus:
            for c in pool.imap_unordered(count_chunk,
                                         read_chunks(path, args.max_lines)):
                total.update(c)
    out = sys.stdout
    for w, n in total.most_common():
        if n < 2:
            break
        out.write("%s\t%d\n" % (w, n))


if __name__ == "__main__":
    main()
