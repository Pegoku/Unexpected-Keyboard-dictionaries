# Dictionaries for Unexpected Keyboard: Catalan, Spanish and English

Improved word dictionaries and word context files ("bigrams") for
[Unexpected Keyboard](https://github.com/Julow/Unexpected-Keyboard), for
Catalan (`ca`), Spanish (`es`) and English (`en_US`, `en_GB`).

They are drop-in replacements for the files of the same name built by
[Unexpected-Keyboard-dictionaries](https://github.com/Julow/Unexpected-Keyboard-dictionaries)
("upstream" below), using the same layout and formats.

## Contents

```
v1/<name>.dict            Dictionary (cdict format), gzip compressed
v1/<name>.dict.sha256     sha256sum of the uncompressed dictionary
v1/<name>.bigrams         Word context file (UKBG format), gzip compressed
v1/<name>.bigrams.sha256  sha256sum of the uncompressed word context file
v1/bigrams.txt            Manifest of the word context files
v1/substitutions.json     Copy of the substitutions used to build (upstream's)
wordlists/main_<name>.combined
                          Word lists the dictionaries and word context files
                          are built from (AOSP ".combined" format)
scripts/                  Generators, see below
build.sh                  Rebuilds everything from scratch
```

As upstream, the files in `v1/` are gzip compressed at rest and the keyboard
decompresses them after downloading. The checksums given to the keyboard are
of the uncompressed files and the sizes are of the compressed files.

`v1/bigrams.txt` has one line per word context file:
`NAME SHA256_BASE64 COMPRESSED_SIZE UNCOMPRESSED_SIZE`, with the checksum of
the uncompressed file in base64 as in `dictionaries.xml`.

The entries for the keyboard's `res/values/dictionaries.xml` are printed by
`scripts/gen_dict_list.py v1` (also run at the end of `build.sh`).

## Statistics

| Name | Words | `.dict` (gzip) | `.bigrams` (gzip / uncompressed) | Word pairs | Corpus tokens (weighted) |
|---|---|---|---|---|---|
| `ca` | 114,165 | 0.68 MB | 2.8 MB / 4.8 MB | 697,280 | 315M |
| `es` | 225,890 | 0.86 MB | 9.4 MB / 14.7 MB | 2,618,317 | 745M |
| `en_US` | 108,097 | 0.61 MB | 10.0 MB / 13.7 MB | 2,960,233 | 619M |
| `en_GB` | 124,072 | 0.76 MB | 10.3 MB / 14.3 MB | 3,024,424 | 621M |

The token counts include the weights given to the subtitles and Tatoeba.

## How it differs from upstream

Upstream builds its dictionaries from the word lists of
[aosp-dictionaries](https://codeberg.org/Helium314/aosp-dictionaries), which
come from OpenSubtitles for Catalan and Spanish and contain many misspellings,
foreign words and names, and frequencies that are not comparable between
words. Here:

- **Words and frequencies** come from the "large" lists of
  [wordfreq](https://github.com/rspeer/wordfreq) (Wikipedia, subtitles, news,
  web text, social media), which give real frequencies and cover written
  language.
- **Hunspell spell checkers** filter out misspellings, foreign words and
  noise. A word is kept if one of the language's dictionaries accepts it.
  Words of the old AOSP list that wordfreq doesn't know about are kept with
  the lowest frequency.
- **Capitalization** of proper nouns and acronyms is recovered: wordfreq is
  lowercase, the spell checker tells whether "barcelona" must be written
  "Barcelona", and the mixed case and uppercase forms are taken from the
  dictionaries ("iPhone", "NASA"). For Spanish and English, where the spell
  checkers accept both "french" and "French", the form used in subtitles and
  in Wikipedia is chosen.
- **Misspellings that hide an accented word** are removed. cdict-tool makes
  an alias without diacritics for every word so that "gracies" finds
  "gràcies", but a word spelled without the accent hides the alias. Such
  words are dropped when they are 10 times less frequent than the accented
  word, which is then mostly a misspelling. Common words like "esta" and
  "está", "mas" and "más", "mes" and "més" are both kept: the word context
  files tell them apart.
- **English contractions** keep their apostrophe ("don't", "I'm", the
  keyboard treats it as part of a word) and get an alias without it, so that
  typing "dont" or "im" suggests "don't" or "I'm". "cant" and "wont" are
  replaced by aliases to "can't" and "won't". The typo corrections of the AOSP
  English lists ("wierd", "alot") are kept.
- **Catalan specifics**: words with "l·l" are handled correctly and
  misspellings without the middle dot ("collegi") are dropped; elided forms
  ("l'any") are not stored, the keyboard completes the part after the
  apostrophe.
- **Frequencies keep 16 levels on a log scale.** cdict stores frequencies on 4
  bits. The generator maps Zipf frequencies to 16 fixed levels and
  cdict-tool is patched (`scripts/cdict-linear-freq.patch`, enabled with
  `CDICT_LINEAR_FREQ=1`) to keep them. The unpatched cdict-tool splits words
  into 16 groups of equal size, putting the thousands of most frequent words
  at the same level.
- **Word context files** (`.bigrams`) are new: they rank suggestions according
  to the previous word ("la" → "seva", "I" → "am", "más" vs "mas"). Their
  format is documented in `scripts/gen_bigrams.py`. Each one is built from the
  same word list as the dictionary of the same name, which the keyboard
  requires.
- The English dictionaries include upstream's emoji list (`emoji_en`). There
  are no emoji lists for Catalan and Spanish, as upstream.
- The dictionaries are built with the cdict version vendored by the keyboard
  (`4e29981`), with the patch above. Upstream has since switched cdict to a
  logarithmic partitioning of frequencies, the dictionary format is the same.

## Sources and licenses

The generated files are derived from the following sources. Since the
frequencies come from wordfreq and Wikipedia, the dictionaries and word
context files are distributed under the
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
license. The scripts come from, or are derived from, scripts of the
keyboard's repository, which is licensed under the GPL 3.0.

| Source | Used for | License |
|---|---|---|
| [wordfreq](https://github.com/rspeer/wordfreq) 3.1.1 data, by Robyn Speer | Words and frequencies | CC BY-SA 4.0 |
| [Softcatalà spell checker](https://github.com/Softcatala/catalan-dict-tools) 3.0.9 (central and Valencian) | Catalan filtering and capitalization | GPL 2.0 or LGPL 2.1 |
| [RLA-ES spell checkers](https://github.com/sbosio/rla-es) es_ES, es_MX, es_AR, from [LibreOffice dictionaries](https://github.com/LibreOffice/dictionaries) | Spanish filtering and capitalization | GPL 3, LGPL 3 or MPL 1.1 |
| [SCOWL](http://wordlist.aspell.net/) en_US-large 2020.12.07, by Kevin Atkinson | US English filtering and capitalization | SCOWL license (MIT-like) |
| en_GB spell checker by Marco A. G. Pinto and others, from [LibreOffice dictionaries](https://github.com/LibreOffice/dictionaries) | UK English filtering and capitalization | LGPL |
| [aosp-dictionaries](https://codeberg.org/Helium314/aosp-dictionaries) word lists and emoji lists | Extra words, typo corrections, emoji | Apache 2.0 |
| [Wikipedia](https://huggingface.co/datasets/wikimedia/wikipedia) dump of 2023-11-01 (Hugging Face `wikimedia/wikipedia`) | Word context files, capitalization | CC BY-SA 4.0 (text), GFDL |
| [OpenSubtitles](https://opus.nlpl.eu/OpenSubtitles/corpus/version/OpenSubtitles) v2024 monolingual text from [OPUS](https://opus.nlpl.eu/) | Word context files, capitalization | From opensubtitles.org, see below |
| [Tatoeba](https://tatoeba.org/) monolingual text from OPUS (v2023-04-12) | Word context files | CC BY 2.0 FR |
| [cdict](https://github.com/Julow/cdict) | Building the dictionaries | MIT |

OpenSubtitles: P. Lison and J. Tiedemann, 2016, "OpenSubtitles2016:
Extracting Large Parallel Corpora from Movie and TV Subtitles", LREC 2016.
OPUS: J. Tiedemann, 2012, "Parallel Data, Tools and Interfaces in OPUS",
LREC 2012. The word context files only contain statistics about pairs of
words of the word lists, no text from the corpora.

## Rebuilding

Requirements: bash, curl, unzip, gzip, git, Python 3 (with `venv`),
`hunspell` and Docker (to build cdict-tool, or set `CDICT_TOOL` to a
cdict-tool built with `scripts/cdict-linear-freq.patch`).

```sh
./build.sh
```

It downloads the sources into `work/` (about 7 GB with the intermediate
files: 3 GB of Wikipedia shards, 0.6 GB of subtitles), creates a Python
virtual environment in `work/venv` (wordfreq 3.1.1, numpy, pyarrow), builds
cdict-tool in the `ocaml/opam:debian-12-ocaml-5.2` Docker image, then
regenerates `wordlists/` and `v1/` and prints the `dictionaries.xml` entries.
All sources are pinned to a version or commit in `scripts/fetch_sources.sh`.
Steps whose output exists in `work/` are skipped. Once the sources are downloaded and cdict-tool is built, the rest takes
about 10 minutes on a 16 threads machine.

The steps, which can also be run by hand:

1. `scripts/fetch_sources.sh work`: downloads the AOSP word lists, the
   Hunspell dictionaries, cdict (and applies the patch) and the corpora:
   Wikipedia parquet shards (4 of 4 for Catalan, 4 of 13 for Spanish, 3 of 41
   for English, converted to text by `scripts/parquet_to_text.py`), the first
   25M (Spanish) and 30M (English) lines of OpenSubtitles, all of it for
   Catalan, and Tatoeba.
2. `scripts/count_case.py`: counts how words are capitalized in the
   subtitles and in Wikipedia, for Spanish and English.
3. `scripts/gen_wordlist.py [--case-counts FILE]... NAME HUNSPELL_DIR OLD.combined`:
   generates `wordlists/main_NAME.combined`.
4. `CDICT_LINEAR_FREQ=1 cdict-tool build --subst-file=substitutions.json -o v1/NAME.dict main:wordlists/main_NAME.combined [emoji:emoji_en.combined]`,
   then `sha256sum` and `gzip -9 -n`, as upstream.
5. `scripts/gen_bigrams.py [OPTIONS] wordlists/main_NAME.combined v1/NAME.bigrams CORPUS[:WEIGHT]...`,
   then `sha256sum` and `gzip -9 -n`. The weights and options are in
   `build.sh`.
6. `scripts/gen_dict_list.py v1`: prints the `dictionaries.xml` entries and
   writes `v1/bigrams.txt`.

Other tools:

- `scripts/query_bigrams.py v1/es.bigrams el` lists the most likely words
  after "el"; `scripts/query_bigrams.py v1/es.bigrams que es és` compares the
  cost of some words after "que" (lower is more likely, 4 units is a factor
  of 2).
- `scripts/compare_dicts.py CDICT_TOOL substitutions.json OLD.dict NEW.dict WORD...`
  compares the completions given by two dictionaries.

The Catalan word list is identical to the one generated by the keyboard's
`scripts/gen_catalan_wordlist.py` (branch `better-catalan-dictionary`), which
`scripts/gen_wordlist.py` generalizes.
