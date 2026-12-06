#!/usr/bin/env bash
# Rebuild everything from scratch: word lists, dictionaries, word context
# files and the manifests. See README.md.
#
# Requirements: bash, curl, unzip, gzip, python3 (with venv), hunspell and
# docker (to build cdict-tool, unless CDICT_TOOL points to a patched build).
#
# Downloads and intermediate files go to work/ (about 10 GB). Steps whose
# output already exists in work/ are skipped, delete it to redo them.
set -euo pipefail
cd "$(dirname "$0")"

WORK=work
OUT=v1
PY="$WORK/venv/bin/python"
JOBS=$(nproc)
# Fixed date in the header of the word lists, for reproducible outputs.
export SOURCE_DATE_EPOCH=1767225600

# Dictionaries to build: NAME, language of the corpus.
declare -A CORPUS_LANG=([ca]=ca [es]=es [en_US]=en [en_GB]=en)
NAMES=(ca es en_US en_GB)

# Corpora for the word context files, with weights. Subtitles and Tatoeba are
# weighted up so that informal and conversational phrases are well covered.
# --min-count is set so that a pair seen only once in the subtitles is not
# kept. Catalan has few subtitles (8M words for 300M of Wikipedia).
C="$WORK/corpus"
declare -A CORPORA=(
  [ca]="$C/wiki-ca.txt $C/subs-ca.txt.gz:10 $C/tatoeba-ca.txt.gz:10"
  [es]="$C/wiki-es.txt $C/subs-es.txt.gz:3 $C/tatoeba-es.txt.gz:3"
  [en]="$C/wiki-en.txt $C/subs-en.txt.gz:2 $C/tatoeba-en.txt.gz:2"
)
# Other options of gen_bigrams.py, also to keep each file under about 15 MB.
declare -A BIGRAMS_OPTS=(
  [ca]="--min-count 12"
  [es]="--min-count 4"
  [en]="--min-count 3"
)

# 1. Sources
scripts/fetch_sources.sh "$WORK"

# 2. cdict-tool
if [[ -z ${CDICT_TOOL:-} ]]; then
  CDICT_TOOL="$WORK/cdict-build/cdict-tool"
  if [[ ! -x $CDICT_TOOL ]]; then
    rm -rf "$WORK/cdict-build"
    mkdir -p "$WORK/cdict-build"
    cp -r "$WORK/cdict" "$WORK/cdict-build/cdict"
    rm -rf "$WORK/cdict-build/cdict/.git"
    docker run --rm -v "$PWD/$WORK/cdict-build:/w" -w /w/cdict \
      ocaml/opam:debian-12-ocaml-5.2 bash -c '
        sudo chown -R opam /w &&
        opam install -y dune cmdliner menhir astring bytesrw jsont re &&
        eval $(opam env) &&
        dune build -p dfa,cdict,cdict-tool &&
        cp _build/install/default/bin/cdict-tool /w/;
        sudo chown -R '"$(id -u):$(id -g)"' /w'
  fi
fi
if ! grep -aq CDICT_LINEAR_FREQ "$CDICT_TOOL"; then
  echo "$CDICT_TOOL is not patched with scripts/cdict-linear-freq.patch" >&2
  exit 1
fi

# 3. Capitalization statistics (Spanish and English)
for lang in es en; do
  for src in "subs-$lang.txt.gz" "wiki-$lang.txt"; do
    f="$WORK/out/case-${src%%.*}.tsv"
    if [[ ! -s $f ]]; then
      mkdir -p "$WORK/out"
      "$PY" -I scripts/count_case.py --max-lines 20000000 "$WORK/corpus/$src" > "$f.part"
      mv "$f.part" "$f"
    fi
  done
done

# 4. Word lists. They are also stored in wordlists/ for reference.
mkdir -p wordlists "$OUT"
for name in "${NAMES[@]}"; do
  lang=${CORPUS_LANG[$name]}
  args=()
  if [[ $lang != ca ]]; then
    args+=(--case-counts "$WORK/out/case-subs-$lang.tsv" --case-counts "$WORK/out/case-wiki-$lang.tsv")
  fi
  "$PY" -I scripts/gen_wordlist.py "${args[@]}" "$name" "$WORK/hunspell" \
    "$WORK/aosp/main_$name.combined" > "wordlists/main_$name.combined"
done

# 5. Dictionaries. Like upstream, they are stored gzip compressed and the
# checksum is of the uncompressed file.
for name in "${NAMES[@]}"; do
  out="$OUT/$name.dict"
  extra=()
  if [[ $name = en_* ]]; then extra+=("emoji:$WORK/aosp/emoji_en.combined"); fi
  CDICT_LINEAR_FREQ=1 "$CDICT_TOOL" build --subst-file=substitutions.json \
    -o "$out" "main:wordlists/main_$name.combined" "${extra[@]}"
  sha256sum "$out" > "$out.sha256"
  gzip -9 -n -f "$out"
  mv "$out.gz" "$out"
done

# 6. Word context files, same convention.
for name in "${NAMES[@]}"; do
  lang=${CORPUS_LANG[$name]}
  out="$OUT/$name.bigrams"
  # shellcheck disable=SC2086
  "$PY" -I scripts/gen_bigrams.py -j "$JOBS" ${BIGRAMS_OPTS[$lang]} \
    "wordlists/main_$name.combined" "$out" ${CORPORA[$lang]}
  sha256sum "$out" > "$out.sha256"
  gzip -9 -n -f "$out"
  mv "$out.gz" "$out"
done

# 7. Manifests
"$PY" -I scripts/gen_dict_list.py "$OUT"
cp substitutions.json "$OUT/substitutions.json"
