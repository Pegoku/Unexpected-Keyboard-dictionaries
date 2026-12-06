#!/usr/bin/env python3
"""Print the text of Wikipedia articles from the parquet shards of the
Hugging Face dataset 'wikimedia/wikipedia', one paragraph per line.

Usage: parquet_to_text.py SHARD.parquet... > wiki.txt

Requires 'pyarrow'.
"""

import sys

import pyarrow.parquet as pq


def main():
    out = sys.stdout
    for path in sys.argv[1:]:
        f = pq.ParquetFile(path)
        for batch in f.iter_batches(columns=["text"], batch_size=1000):
            for text in batch.column(0).to_pylist():
                for line in text.split("\n"):
                    line = line.strip()
                    if line:
                        out.write(line)
                        out.write("\n")


if __name__ == "__main__":
    main()
