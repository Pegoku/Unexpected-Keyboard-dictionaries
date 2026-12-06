#!/usr/bin/env bash
# Download the sources into work/: AOSP word lists, Hunspell dictionaries,
# cdict and the text corpora. Files that already exist are not downloaded
# again.
#
# Usage: scripts/fetch_sources.sh [WORK_DIR]
set -euo pipefail

WORK=${1:-work}
SCRIPTS=$(cd "$(dirname "$0")" && pwd)
PY="$WORK/venv/bin/python"

# Pinned versions
AOSP_COMMIT=55e6d1c64ad72481d5615113b1c94f0716617016   # Helium314/aosp-dictionaries
CDICT_COMMIT=4e29981795f6d143337511108f4e030269f3fab2  # Julow/cdict, as vendored by the keyboard
LO_COMMIT=79195b017e6d70151337856c59e7d13d311d6630     # LibreOffice/dictionaries
SOFTCATALA_VERSION=3.0.9                               # Softcatala/catalan-dict-tools
SCOWL_VERSION=2020.12.07                               # SCOWL hunspell en_US-large
WIKI_DUMP=20231101                                     # wikimedia/wikipedia on Hugging Face
SUBS_VERSION=v2024                                     # OPUS OpenSubtitles
TATOEBA_VERSION=v2023-04-12                            # OPUS Tatoeba

# Number of Wikipedia parquet shards and OpenSubtitles lines per language.
declare -A WIKI_SHARDS=([ca]=4 [es]=4 [en]=3)
declare -A WIKI_TOTAL=([ca]=4 [es]=13 [en]=41)
declare -A SUBS_LINES=([ca]=0 [es]=25000000 [en]=30000000)  # 0: all

mkdir -p "$WORK"

fetch () { # URL OUT
  if [[ ! -s $2 ]]; then
    mkdir -p "$(dirname "$2")"
    curl -sfL --retry 3 -o "$2.part" "$1"
    mv "$2.part" "$2"
  fi
}

# Python environment
if [[ ! -x $PY ]]; then
  python3 -m venv "$WORK/venv"
  "$WORK/venv/bin/pip" install -q wordfreq==3.1.1 numpy pyarrow
fi

# AOSP word lists, used by upstream. Ours keep the words they contain that
# wordfreq doesn't know about, and reuse the emoji lists.
for f in main_ca main_es main_en_US main_en_GB emoji_en; do
  fetch "https://codeberg.org/Helium314/aosp-dictionaries/raw/commit/$AOSP_COMMIT/wordlists/$f.combined" \
    "$WORK/aosp/$f.combined"
done

# Hunspell dictionaries
H="$WORK/hunspell"
for v in ca ca-valencia; do
  z="$H/$v.$SOFTCATALA_VERSION-hunspell.zip"
  fetch "https://github.com/Softcatala/catalan-dict-tools/releases/download/v$SOFTCATALA_VERSION/$v.$SOFTCATALA_VERSION-hunspell.zip" "$z"
  unzip -o -q "$z" -d "$H/ca"
done
z="$H/hunspell-en_US-large-$SCOWL_VERSION.zip"
fetch "https://downloads.sourceforge.net/project/wordlist/speller/$SCOWL_VERSION/hunspell-en_US-large-$SCOWL_VERSION.zip" "$z"
unzip -o -q "$z" -d "$H/en"
for p in es/es_ES es/es_MX es/es_AR en/en_GB; do
  for ext in dic aff; do
    fetch "https://raw.githubusercontent.com/LibreOffice/dictionaries/$LO_COMMIT/$p.$ext" "$H/$p.$ext"
  done
done
for p in es/README_hunspell_es.txt es/LICENSE.md en/README_en_GB.txt; do
  fetch "https://raw.githubusercontent.com/LibreOffice/dictionaries/$LO_COMMIT/$p" "$H/$p"
done

# cdict, patched to keep the frequency levels computed by gen_wordlist.py
if [[ ! -d $WORK/cdict ]]; then
  git clone -q https://github.com/Julow/cdict "$WORK/cdict"
  git -C "$WORK/cdict" checkout -q "$CDICT_COMMIT"
  patch -d "$WORK/cdict" -p1 < "$SCRIPTS/cdict-linear-freq.patch"
fi

# Corpora, one language at a time in parallel
C="$WORK/corpus"
mkdir -p "$C"
fetch_corpus () { # LANG
  local lang=$1 n=${WIKI_SHARDS[$1]} t=${WIKI_TOTAL[$1]} i shard
  for ((i = 0; i < n; i++)); do
    shard=$(printf "train-%05d-of-%05d.parquet" "$i" "$t")
    fetch "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/$WIKI_DUMP.$lang/$shard" \
      "$C/wiki-$lang/$shard"
  done
  if [[ ! -s $C/wiki-$lang.txt ]]; then
    "$PY" -I "$SCRIPTS/parquet_to_text.py" "$C/wiki-$lang"/*.parquet > "$C/wiki-$lang.txt.part"
    mv "$C/wiki-$lang.txt.part" "$C/wiki-$lang.txt"
  fi
  local out="$C/subs-$lang.txt.gz"
  local url="https://object.pouta.csc.fi/OPUS-OpenSubtitles/$SUBS_VERSION/mono/$lang.txt.gz"
  local lines=${SUBS_LINES[$lang]}
  if [[ ! -s $out ]]; then
    if [[ $lines = 0 ]]; then
      fetch "$url" "$out"
    else
      # Stream and keep the first lines only. 'head' closes the pipe early.
      (set +o pipefail; curl -sfL "$url" | gzip -dc | head -n "$lines" | gzip -1 > "$out.part")
      mv "$out.part" "$out"
    fi
  fi
  fetch "https://object.pouta.csc.fi/OPUS-Tatoeba/$TATOEBA_VERSION/mono/$lang.txt.gz" \
    "$C/tatoeba-$lang.txt.gz"
}
pids=()
for lang in ca es en; do
  fetch_corpus "$lang" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait "$p"; done
