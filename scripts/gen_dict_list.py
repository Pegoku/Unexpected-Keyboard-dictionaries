#!/usr/bin/env python3
"""Print the entries of the keyboard's 'res/values/dictionaries.xml' for the
dictionaries in a directory, and write the manifest of the '.bigrams' files.

Usage: gen_dict_list.py v1

Files in the directory are gzip compressed. As upstream, the size is the size
of the compressed file (what is downloaded) and the checksum is the SHA-256 of
the uncompressed file, in base64.

The manifest 'bigrams.txt' has one line per '.bigrams' file:
  NAME SHA256_BASE64 COMPRESSED_SIZE UNCOMPRESSED_SIZE
where the checksum is that of the uncompressed file, as for dictionaries.
"""

import base64
import gzip
import hashlib
import os
import sys


def scan(d, ext):
    for name in sorted(os.listdir(d)):
        if name.endswith(ext):
            path = os.path.join(d, name)
            with gzip.open(path, "rb") as f:
                data = f.read()
            digest = base64.b64encode(hashlib.sha256(data).digest()).decode()
            yield name[:-len(ext)], digest, os.path.getsize(path), len(data)


def main():
    d = sys.argv[1]
    dicts = list(scan(d, ".dict"))
    print("Entries for res/values/dictionaries.xml:\n")
    for name, digest, size, raw in dicts:
        print("  %s (%d bytes uncompressed)" % (name, raw))
        print("    dictionaries_locale: <item>%s</item>" % name)
        print("    dictionaries_size:   <item>%d</item>" % size)
        print("    dictionaries_sha256: <item>%s</item>" % digest)
    bigrams = list(scan(d, ".bigrams"))
    manifest = os.path.join(d, "bigrams.txt")
    with open(manifest, "w") as out:
        out.write("# NAME SHA256_BASE64 COMPRESSED_SIZE UNCOMPRESSED_SIZE\n")
        for name, digest, size, raw in bigrams:
            out.write("%s %s %d %d\n" % (name, digest, size, raw))
    print("\nWrote %s:" % manifest)
    with open(manifest) as f:
        print(f.read(), end="")


if __name__ == "__main__":
    main()
