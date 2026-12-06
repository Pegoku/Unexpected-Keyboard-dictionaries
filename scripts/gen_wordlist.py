#!/usr/bin/env python3
"""Generate a word list in the AOSP ".combined" format for Catalan, Spanish or
English, to be compiled with cdict-tool:

  CDICT_LINEAR_FREQ=1 cdict-tool build --subst-file=substitutions.json \\
    -o ca.dict main:main_ca.combined

CDICT_LINEAR_FREQ requires cdict-tool to be patched with
'cdict-linear-freq.patch'. Without it, cdict-tool splits the words into 16
frequency levels of equal size, putting the ~7000 most frequent words at the
same level, which makes the frequencies computed here useless.

Sources:
- Word frequencies from the 'wordfreq' Python package ("large" lists, built
  from Wikipedia, subtitles, news, web crawls and social media). Unlike the
  OpenSubtitles-only lists from aosp-dictionaries, they cover written
  language, handle "l·l" correctly and give real (log-scale) frequencies.
- Hunspell dictionaries, to drop misspellings, foreign words and noise, and to
  recover the capitalization of proper nouns (Barcelona, Madrid, London...)
  and acronyms (NASA). A word is kept if any of the language's dictionaries
  accepts it.
- Optionally, the previous aosp-dictionaries word list, to keep valid words
  that wordfreq doesn't know about.

Usage:
  gen_wordlist.py [--case-counts FILE]... LANG HUNSPELL_DIR [OLD_main.combined] \\
    > main_LANG.combined

LANG is one of: ca, es, en_US, en_GB. HUNSPELL_DIR must contain:
- ca/catalan.{dic,aff} and ca/catalan-valencia.{dic,aff}
  (from https://github.com/Softcatala/catalan-dict-tools/releases)
- es/es_ES, es/es_MX, es/es_AR and en/en_GB (.dic and .aff)
  (from https://github.com/LibreOffice/dictionaries)
- en/en_US-large.{dic,aff} (SCOWL, from http://wordlist.aspell.net)

Words are lowercase in wordfreq. The lowercase form is used if the spell
checker accepts it, otherwise the capitalized form, then for Spanish and
English the mixed case or uppercase forms found in the dictionaries.
With '--case-counts' (used for Spanish and English, see count_case.py), the
form that is most frequent in a corpus is used instead, which is needed for
words like "French" or "Henry" that are also valid in lowercase. Counts from
both subtitles and Wikipedia are given and must agree: in Wikipedia,
"College", "Street" or "University" are mostly capitalized because they are
part of names, and subtitles contain credits ("Visiontext Media").

The 'date' field of the header is taken from the SOURCE_DATE_EPOCH environment
variable when it is set, to make the output reproducible.

Requires the 'hunspell' command and the 'wordfreq' Python package.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata

import wordfreq

# Per-language settings:
# - wordfreq: language code for wordfreq.
# - hunspell: dictionaries, relative to HUNSPELL_DIR.
# - valid: letters allowed in a word.
# - whitelist: frequent words rejected by the spell checker that are still
#   useful to type, mapped to the form that is stored.
# - blacklist: words accepted by the spell checker that are unwanted.
# - elision: words matching this are skipped.
# - acronyms: whether to use the mixed case and uppercase forms found in the
#   dictionaries ("nasa" -> "NASA", "ipad" -> "iPad").
# - single_letters: words of one letter to keep. Others are skipped.
# - two_letters: if set, the lowercase words of two letters to keep. The
#   spell checkers accept many abbreviations ("sq", "yr"). Acronyms of two
#   letters ("TV", "UK") are kept if frequent enough.
# - min_zipf_possessive: minimum frequency of the English possessive forms
#   ("John's"). There are many and they are rarely typed.
# - contraction_aliases: whether to add aliases without the apostrophe to
#   contractions ("dont" -> "don't"), see add_contraction_aliases.
LANGS = {
    "ca": dict(
        wordfreq="ca",
        hunspell=["ca/catalan", "ca/catalan-valencia"],
        description="Catalan wordlist from wordfreq filtered with"
                    " Softcatalà's spell checker",
        # Catalan letters and the "l·l" middle dot. Words with an apostrophe
        # are enclitic forms like "porta'm" or "se'n".
        valid=r"^[a-zàèéíïòóúüç]+(·[a-zàèéíïòóúüç]+)*('[a-z]+)?$",
        # Enclitic pronouns are separated by a hyphen ("fer-lo", "anar-se'n")
        # and the keyboard treats the hyphen as a word separator.
        whitelist=[
            "lo", "los", "ne", "nos", "vos",
            "ok", "okay", "youtube", "iphone", "instagram", "tiktok",
            "whatsapp", "email", "online", "pdf", "tv", "dvd", "cd", "sms",
            "wifi", "app", "http", "https", "sisplau", "xat",
        ],
        blacklist={"college"},
        # Elided articles and prepositions. Words like "l'any" are not stored,
        # the keyboard completes the part after the apostrophe.
        elision=r"^[ldsmnt]'",
        acronyms=False,
        geminate=True,
        single_letters=set(),
    ),
    "es": dict(
        wordfreq="es",
        hunspell=["es/es_ES", "es/es_MX", "es/es_AR"],
        description="Spanish wordlist from wordfreq filtered with the RLA-ES"
                    " spell checker",
        valid=r"^[a-záéíóúüñ]+$",
        whitelist=[
            "ok", "okay", "email", "online", "wifi", "app", "apps", "pdf",
            "sms", "http", "https", "selfie", "influencer", "streaming",
            "youtuber", "whatsapp:WhatsApp", "youtube:YouTube",
            "instagram:Instagram", "tiktok:TikTok", "iphone:iPhone",
            "facebook:Facebook", "twitter:Twitter", "google:Google",
            "netflix:Netflix", "jaja", "jajaja", "porfa", "finde", "vale",
        ],
        blacklist=set(),
        elision=None,
        acronyms=True,
        geminate=False,
        single_letters={"a", "e", "o", "u", "y"},
        two_letters=set("""ah al ay cm da de di dé do eh el en es ex fe ha he id
            ir ja ji kg km la le lo me mg mi ml mí ni no oh ok os oí re se si
            so su sé sí te ti tu té tú uf un va ve vi ya yo él""".split()),
    ),
    "en_US": dict(
        wordfreq="en",
        hunspell=["en/en_US-large"],
        description="English (US) wordlist from wordfreq filtered with the"
                    " SCOWL spell checker",
        valid=r"^[a-zàáâäçèéêëíîïñóôöúûü]+('[a-z]+)?$",
        whitelist=[
            "ok", "okay", "email", "emails", "online", "wifi", "app", "apps",
            "pdf", "sms", "http", "https", "selfie", "lol", "omg", "btw",
            "gonna", "wanna", "gotta", "yeah", "hey", "hi", "bye", "c'mon",
            "mcdonald's:McDonald's",
            "whatsapp:WhatsApp", "youtube:YouTube", "instagram:Instagram",
            "tiktok:TikTok", "iphone:iPhone", "ipad:iPad", "facebook:Facebook",
            "twitter:Twitter", "google:Google", "netflix:Netflix",
        ],
        # Accepted by the spell checker but mostly typos or abbreviations.
        blacklist={"th", "nd", "rd", "ur", "eu", "le", "na"},
        elision=None,
        acronyms=True,
        geminate=False,
        single_letters={"a", "i"},
        two_letters=set("""ad ah am an as at aw be by cm do eh ex go ha he hi hm
            ho id if in is it kg km lo ma me mg ml mm my no of oh ok on or ow
            ox pa so to uh um up us we ya ye yo""".split()),
        min_zipf_possessive=3.0,
        contraction_aliases=True,
    ),
}
LANGS["en_GB"] = dict(
    LANGS["en_US"], hunspell=["en/en_GB"],
    description="English (UK) wordlist from wordfreq filtered with Marco"
                " Pinto's spell checker")


def hunspell_rejects(words, dic_paths):
    """Return the subset of [words] rejected by every given dictionary."""
    rejected = list(words)
    for dic in dic_paths:
        if not rejected:
            break
        # Print the correct words. Hunspell splits some words at the
        # apostrophe ("a'court") and prints the parts, a word is accepted
        # only if it is printed whole.
        p = subprocess.run(["hunspell", "-d", dic, "-G"],
                           input="\n".join(rejected) + "\n",
                           capture_output=True, text=True, check=True)
        accepted = set(p.stdout.split())
        rejected = [w for w in rejected if w not in accepted]
    return set(rejected)


def with_apostrophe_wordchar(dic_paths, tmpdir):
    """Hunspell splits words at the apostrophe ("don't") unless it is listed
    in WORDCHARS. Return the paths to dictionaries where it is, making copies
    of the affix files in [tmpdir] if needed."""
    r = []
    for i, dic in enumerate(dic_paths):
        with open(dic + ".aff", encoding="utf-8") as f:
            aff = f.read()
        m = re.search(r"^WORDCHARS (\S*)", aff, re.MULTILINE)
        if m and "'" in m.group(1):
            r.append(dic)
            continue
        if m:
            aff = aff[:m.end()] + "'" + aff[m.end():]
        else:
            aff += "\nWORDCHARS '\n"
        copy = os.path.join(tmpdir, "%d_%s" % (i, os.path.basename(dic)))
        with open(copy + ".aff", "w", encoding="utf-8") as f:
            f.write(aff)
        os.symlink(os.path.abspath(dic + ".dic"), copy + ".dic")
        r.append(copy)
    return r


# cdict stores frequencies on 4 bits: it groups the input frequencies into 16
# clusters. Emitting exactly 16 distinct values makes the clusters predictable
# and gives more precision to frequent words than an even split would. Zipf
# ranges from ~1 (once per 100M words) to ~7.5 ("de", "la", "the").
ZIPF_LEVELS = [1.5, 2.0, 2.4, 2.8, 3.1, 3.4, 3.7, 4.0, 4.3, 4.6, 4.9, 5.2,
               5.5, 5.9, 6.3]


def zipf_to_aosp_freq(zipf):
    level = sum(1 for t in ZIPF_LEVELS if zipf >= t)
    return level * 16 + 8  # AOSP frequencies range from 0 to 255


def misspelled_geminate(w, zipf, candidates):
    """Whether [w] is a misspelling of a more frequent word written with "l·l",
    like "collegi" for "col·legi". The spell checker accepts some of these."""
    i = w.find("ll")
    while i >= 0:
        alt = w[:i] + "l·l" + w[i + 2:]
        if candidates.get(alt, 0) > zipf:
            return True
        i = w.find("ll", i + 1)
    return False


def strip_diacritics(w):
    return "".join(c for c in unicodedata.normalize("NFD", w)
                   if not unicodedata.combining(c)).lower()


def drop_shadowing_misspellings(result):
    """cdict-tool adds an alias without diacritics for every word ("gracies"
    for "gràcies") so that they can be typed without accents. A real word with
    the same spelling shadows the alias. Remove such words when they are 10
    times less frequent than the accented word, as they are then mostly
    misspellings ("esta" for "està"). Very common words like "mes" (and "més")
    are kept."""
    best = {}
    for w, zipf in result.items():
        k = strip_diacritics(w)
        if zipf > best.get(k, (0, None))[0]:
            best[k] = (zipf, w)
    for w, zipf in list(result.items()):
        k = strip_diacritics(w)
        if (w.lower() == k and best[k][1] != w and zipf < 5.0
                and best[k][0] - zipf >= 1.0):
            del result[w]


def read_aosp_wordlist(path):
    words = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^ word=([^,]+),", line)
            if m:
                words.append(m.group(1))
    return words


def read_aosp_typos(path):
    """Shortcuts of the words marked 'not_a_word' in an AOSP word list. These
    are common typos and their correction ("wierd" -> "weird")."""
    typos = {}
    word = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^ word=([^,]+),(.*)", line)
            if m:
                word = m.group(1) if "not_a_word=true" in m.group(2) else None
                continue
            m = re.match(r"^  shortcut=([^,]+),", line)
            if m and word is not None:
                typos.setdefault(word, m.group(1))
    return typos


# Contractions of "is" or "has". Other words ending in "'s" are possessives,
# which don't get an alias.
S_CONTRACTIONS = {
    "it's", "he's", "she's", "that's", "what's", "there's", "here's", "who's",
    "where's", "how's", "when's", "why's", "let's", "everything's",
    "nothing's", "something's", "everyone's", "everybody's", "somebody's",
    "someone's", "nobody's", "one's",
}


def add_contraction_aliases(result, aliases):
    """The keyboard treats the apostrophe as part of a word and cdict-tool
    doesn't make aliases without it. Add an alias for contractions typed
    without the apostrophe ("dont" -> "don't", "im" -> "I'm"). A word that is
    10 times less frequent than the contraction and is not frequent is
    replaced by the alias, as it is then mostly a misspelling ("cant" for
    "can't"). Others are kept ("ill", "well", "its")."""
    by_lower = {}
    for w in result:
        by_lower.setdefault(w.lower(), []).append(w)
    contractions = sorted(
        (w for w in result if "'" in w and result[w] >= 3.0
         and (not w.endswith("'s") or w.lower() in S_CONTRACTIONS)),
        key=lambda w: result[w])
    for c in contractions:  # Least frequent first, the last one is kept
        plain = c.replace("'", "").lower()
        existing = by_lower.get(plain, [])
        if not existing:
            aliases[plain] = c
        elif (existing == [plain] and result[plain] < 4.5
              and result[c] - result[plain] >= 1.0):
            del result[plain]
            del by_lower[plain]
            aliases[plain] = c


def parse_whitelist(entries):
    """Entries are "word" or "word:Stored form"."""
    r = {}
    for e in entries:
        w, _, out = e.partition(":")
        r[w] = out or w
    return r


def read_dic_forms(dic_paths):
    """Words that are not lowercase in the dictionaries, by lowercase form
    ("ipad" -> ["iPad"], "nasa" -> ["NASA"])."""
    forms = {}
    for dic in dic_paths:
        with open(dic + ".dic", encoding="utf-8", errors="replace") as f:
            next(f)  # Number of words
            for line in f:
                w = line.split("/")[0].split("\t")[0].strip()
                k = w.lower()
                if w and w != k and w != k[0].upper() + k[1:]:
                    forms.setdefault(k, set()).add(w)
    return {k: sorted(v) for k, v in forms.items()}


def read_case_counts(path):
    counts = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            w, _, n = line.rstrip("\n").partition("\t")
            counts[w] = int(n)
    return counts


def choose_case(forms, case_counts):
    """Choose between "may", "May" and "MAY". A form is preferred over the
    previous ones if it appears 3 times as often in the middle of phrases, in
    every corpus."""
    best = forms[0]
    if case_counts is None:
        return best
    for f in forms[1:]:
        if all(c.get(f, 0) > 3 * c.get(best, 0) for c in case_counts):
            best = f
    return best


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lang", choices=list(LANGS))
    ap.add_argument("hunspell_dir")
    ap.add_argument("old_wordlist", nargs="?")
    ap.add_argument("--case-counts", metavar="FILE", action="append",
                    help="Output of count_case.py. Choose the capitalization"
                    " of words accepted in several forms by the spell checker"
                    " from how they appear in a corpus. Can be repeated, the"
                    " corpora must then agree.")
    args = ap.parse_args()
    lang = args.lang
    conf = LANGS[lang]
    hun_dir = args.hunspell_dir
    old_wordlist = args.old_wordlist
    dics = [os.path.join(hun_dir, d) for d in conf["hunspell"]]
    wf_lang = conf["wordfreq"]
    valid_re = re.compile(conf["valid"])
    elision_re = re.compile(conf["elision"], re.IGNORECASE) \
        if conf["elision"] else None
    whitelist = parse_whitelist(conf["whitelist"])
    blacklist = conf["blacklist"]
    min_zipf_possessive = conf.get("min_zipf_possessive")

    freqs = wordfreq.get_frequency_dict(wf_lang, wordlist="large")
    candidates = {}  # lowercase word -> zipf
    for w, p in freqs.items():
        w = w.replace("’", "'")
        if (len(w) < 2 and w not in conf["single_letters"]) \
                or not valid_re.match(w):
            continue
        if elision_re and elision_re.match(w):
            continue
        zipf = wordfreq.zipf_frequency(w, wf_lang, wordlist="large")
        if (min_zipf_possessive is not None and w.endswith("'s")
                and zipf < min_zipf_possessive):
            continue
        candidates[w] = max(candidates.get(w, 0), zipf)

    # Valid words from the old list that wordfreq doesn't know get the lowest
    # frequency. Capitalized words are skipped, as wordfreq is lowercase.
    if old_wordlist:
        for w in read_aosp_wordlist(old_wordlist):
            if len(w) >= 2 and valid_re.match(w) and w not in candidates \
                    and not (min_zipf_possessive is not None
                             and w.endswith("'s")):
                candidates[w] = 1.0

    tmpdir = tempfile.TemporaryDirectory()
    dics = with_apostrophe_wordchar(dics, tmpdir.name)
    lower = list(candidates)
    rej_lower = hunspell_rejects(lower, dics)
    case_counts = [read_case_counts(f) for f in args.case_counts] \
        if args.case_counts else None
    # Without case counts, the capitalized form is only tried when the
    # lowercase form is rejected. Hunspell accepts the capitalized and
    # uppercase forms of every accepted word.
    to_capitalize = lower if case_counts is not None else rej_lower
    capitalized = {w: w[0].upper() + w[1:] for w in to_capitalize}
    rej_cap = hunspell_rejects(capitalized.values(), dics)
    # Mixed case and uppercase words are taken from the dictionaries, as
    # Hunspell also accepts the uppercase form of every word.
    dic_forms = read_dic_forms(dics) if conf["acronyms"] else {}

    result = {}
    for w, zipf in candidates.items():
        if w in blacklist:
            continue
        if conf["geminate"] and misspelled_geminate(w, zipf, candidates):
            continue
        if w in whitelist:
            out = whitelist[w]
        else:
            # Accepted forms, by order of preference.
            forms = []
            if w not in rej_lower:
                forms.append(w)
            if w in capitalized and capitalized[w] not in rej_cap:
                forms.append(capitalized[w])
            for f in dic_forms.get(w, ()):
                if f not in forms:
                    forms.append(f)
            if not forms:
                continue
            out = choose_case(forms, case_counts)
        if len(out) == 2 and conf.get("two_letters") is not None \
                and out not in whitelist.values() \
                and (out not in conf["two_letters"] if out.islower()
                     else zipf < 4.3):
            continue
        result[out] = max(result.get(out, 0), zipf)

    drop_shadowing_misspellings(result)

    # Aliases: word typed -> word suggested
    aliases = {}
    if conf.get("contraction_aliases"):
        add_contraction_aliases(result, aliases)
    # Keep the typo corrections of the old list, unless the typo is a word.
    if old_wordlist:
        lower_words = {w.lower() for w in result}
        for typo, fix in read_aosp_typos(old_wordlist).items():
            if typo.lower() not in lower_words and typo not in aliases \
                    and (fix in result or " " in fix):
                aliases[typo] = fix

    date = int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())
    locale = lang
    out = sys.stdout
    out.write("dictionary=main:%s,locale=%s,description=%s,date=%d,"
              "version=1\n" % (lang.lower(), locale, conf["description"], date))
    # Least frequent words first: when several words share the same alias
    # ("gracies" for "gràcies" and "graciés"), cdict-tool keeps the alias of
    # the word that appears last in the file.
    # Aliases get the frequency of the word they stand for.
    entries = [(zipf, w, None) for w, zipf in result.items()]
    entries += [(result.get(fix, 1.0), typo, fix)
                for typo, fix in aliases.items()]
    for zipf, w, fix in sorted(entries, key=lambda x: (x[0], x[1])):
        if fix is None:
            out.write(" word=%s, f=%d\n" % (w, zipf_to_aosp_freq(zipf)))
        else:
            out.write(" word=%s, f=%d, not_a_word=true\n  shortcut=%s,"
                      "f=whitelist\n" % (w, zipf_to_aosp_freq(zipf), fix))
    print("%s: %d words, %d aliases" % (lang, len(result), len(aliases)),
          file=sys.stderr)


if __name__ == "__main__":
    main()
