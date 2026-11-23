# -*- coding: utf-8 -*-
"""Text normalisation and tokens for keyword search in English, Hebrew and Arabic.
- Hebrew: niqqud and cantillation removed, gershayim inside words removed (צה"ל -> צהל), prefix-stripped variants
  added (ו ה ב כ ל מ ש, keeping at least 3 letters), since there is no maintained free Hebrew stemmer.
- Arabic: harakat and tatweel removed, alef/ya/ta-marbuta forms unified, a light stemmer (Larkey-style prefixes and
  suffixes); light stemming beats root stemming for search.
- English: case folding and a conservative suffix stripper."""
import re
import unicodedata

_HE_MARKS = re.compile('[\u0591-\u05C7]')
_AR_MARKS = re.compile('[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]')
_IN_WORD_QUOTE = re.compile('(?<=\\w)[\u05F3\u05F4"\'\u2019](?=\\w)')
_TOKEN = re.compile(r'\w+', re.U)
_HE = re.compile('[\u05D0-\u05EA]')
_AR = re.compile('[\u0621-\u064A]')
_HE_PREFIX = set('והבכלמש')
_AR_PREFIX = ('وال', 'بال', 'كال', 'فال', 'لل', 'ال', 'و', 'ف', 'ب', 'ك', 'ل')
_AR_SUFFIX = ('ها', 'ان', 'ات', 'ون', 'ين', 'يه', 'يه', 'ه', 'ي')

STOP = set('''a an the is are was were be been am of in on at to for from by with and or not no it its this that these those
which who whom what where when why how there here i me my we our us you your he she they them his her their do does did
can could would should will shall may might about into over than then so if any all some please find show tell give
file files document doc docs'''.split()) | set('של את על עם זה זו זאת מה איפה איזה יש אני הוא היא הם הן או גם כי אם אל לי לנו שלי שלנו תמצא'.split()) \
    | set('في من على الى عن هذا هذه ذلك ما ماذا وين اين هل التي الذي اللي او ان كان لي'.split())


def normalize(text):
    t = unicodedata.normalize('NFKC', text)
    t = _HE_MARKS.sub('', t)
    t = _AR_MARKS.sub('', t).replace('\u0640', '')
    t = re.sub('[\u0623\u0625\u0622\u0671]', '\u0627', t)      # أ إ آ ٱ -> ا
    t = t.replace('\u0649', '\u064A').replace('\u0629', '\u0647')   # ى -> ي, ة -> ه
    t = _IN_WORD_QUOTE.sub('', t)
    return t.casefold()


def _ar_stem(w):
    for p in _AR_PREFIX:
        if w.startswith(p) and len(w) - len(p) >= 3:
            w = w[len(p):]
            break
    for s in _AR_SUFFIX:
        if w.endswith(s) and len(w) - len(s) >= 3:
            return w[:-len(s)]
    return w


def _en_stem(w):
    if len(w) <= 3 or not w.isascii() or not w.isalpha():
        return w
    for suf, rep in (('ies', 'y'), ('sses', 'ss'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)] + rep
    return w


def tokens(text):
    out = []
    for w in _TOKEN.findall(normalize(text)):
        if w in STOP or len(w) < 2:
            continue
        out.append(w)
        if _HE.match(w):
            v = w
            for _ in range(3):
                if len(v) > 3 and v[0] in _HE_PREFIX:
                    v = v[1:]
                    out.append(v)
                else:
                    break
        elif _AR.match(w):
            s = _ar_stem(w)
            if s != w:
                out.append(s)
        else:
            s = _en_stem(w)
            if s != w:
                out.append(s)
    return out


def path_words(path):
    """'PRJ-2052 Haifa Warehouse Fit-Out\\Drawings\\E-301 Public Address...pdf' -> the words a person would type."""
    p = re.sub(r'([a-z])([A-Z])', r'\1 \2', path)
    return re.sub(r'[\\/_.\-]+', ' ', p)
