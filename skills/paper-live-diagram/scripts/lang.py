#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""言語の方針の定義（ここ1か所）：論文の言語・依頼の言語・訳すか・ページの表示の言語・ファイルの名前・読む人の詳しさ。
build_html.py・check.py・comments_read.py・show.py・next_step.py・precomments.py が使う。

方針：
  - 論文の言語 ＝ 依頼の言語 なら、訳さない（原文・図・コメントだけ）
  - 違えば、依頼の言語に全文を訳す（原文とボタンで切り替え）
  - 依頼の言語は、依頼文から AI が決め、最初に `next_step.py W --start --request <言語>` で作業フォルダの settings.json に書く
  - 論文の言語は、edits.json の meta.lang があればそれ、なければ本文の字から（かな → ja、ハングル → ko、漢字だけ → zh、ほか → en）。
    ラテン文字の言語（独・仏など）は字から分けられないので en とみなす。違えば meta.lang に書く
  - ページの表示（ボタン・見出し・案内）は日本語と英語の2つ。依頼の言語が日本語なら日本語、ほかは英語。
    表示の文はテンプレートに約100か所あり、英語は assets/ui_en.json の対訳で作り、テストで漏れを見張る。
    言語ごとに対訳を AI に書かせると、毎回の手間と漏れの見張りが要るわりに、短い札の読みやすさはあまり変わらないので、
    日本語・英語以外の依頼は英語の表示にする（訳の札だけは、その言語の名前を入れる：「French translation」）

本文の要素の data-l は「側」の名前で、"en"＝原文の側、"ja"＝訳の側（訳さない論文の本文も "ja" の側）。
前の版の名前のまま残している（コメントの lang・ブラウザの覚えがこの名前を使う）。実際の言語は要素の lang 属性に出す。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SETTINGS = "settings.json"
DEFAULT_REQUEST = "ja"      # settings.json がない作業フォルダ（前の版で作ったもの）は、日本語の依頼として扱う（前と同じ作り）
UI_LANGS = ("ja", "en")
UI_FALLBACK = "en"
SIDE_SRC, SIDE_TR = "en", "ja"     # 本文の要素の data-l（側の名前。上の説明）

# 言語の名前（日本語・英語）。表にない言語も、2〜3字の言語の記号なら使える（名前は記号のまま出す）
NAMES = {
    "ja": ("日本語", "Japanese"), "en": ("英語", "English"), "zh": ("中国語", "Chinese"), "ko": ("韓国語", "Korean"),
    "fr": ("フランス語", "French"), "de": ("ドイツ語", "German"), "es": ("スペイン語", "Spanish"),
    "pt": ("ポルトガル語", "Portuguese"), "it": ("イタリア語", "Italian"), "ru": ("ロシア語", "Russian"),
    "vi": ("ベトナム語", "Vietnamese"), "id": ("インドネシア語", "Indonesian"),
}
ALIASES = {"jp": "ja", "にほんご": "ja", "えいご": "en"}
for _c, (_j, _e) in NAMES.items():
    ALIASES[_j] = ALIASES[_e.lower()] = _c

# 読む人の詳しさ（事前のコメントの穴を決める物差し）。sensei-slides と同じ3段
LEVELS = ("初学者", "多少", "かなり")
LEVEL_DEFAULT = "多少"
LEVEL_ALIASES = {"beginner": "初学者", "novice": "初学者", "some": "多少", "intermediate": "多少",
                 "expert": "かなり", "advanced": "かなり"}
LEVEL_MEANING = {"初学者": "分野もほとんど知らない", "多少": "分野の入門の授業までは知っているが、この論文の小分野は知らない",
                 "かなり": "この分野が専門"}
# 最初の【質問】のボタン（英語の依頼のとき）：段の名前（LEVEL_ALIASES で読める語）と像
LEVEL_EN = {"初学者": ("Beginner", "knows little of the field"),
            "多少": ("Some", "has taken intro courses in the field, but not this subfield"),
            "かなり": ("Expert", "works in this field")}

KANA = re.compile(r"[぀-ヿ]")
KANJI = re.compile(r"[一-鿿]")
HANGUL = re.compile(r"[가-힯]")
TAG_RE = re.compile(r"</?(?:sub|sup|i|b|em|strong|br)>")


def norm(v):
    """「日本語」「English」「ja-JP」「en」→ 言語の記号（ja・en …）。読めなければ None"""
    s = str(v or "").strip()
    if not s:
        return None
    low = s.lower()
    if low in ALIASES:
        return ALIASES[low]
    m = re.fullmatch(r"([a-z]{2,3})(?:[-_][a-z0-9]{2,8})*", low)
    return m.group(1) if m else None


def name(code, ui="ja"):
    """言語の記号 → 名前（ui の言語で）"""
    j, e = NAMES.get(code, (code, code))
    return j if ui == "ja" else e


def norm_level(v):
    s = str(v or "").strip()
    if s in LEVELS:
        return s
    return LEVEL_ALIASES.get(s.lower())


def detect(data):
    """本文の字から論文の言語を決める（meta.lang がないとき）"""
    text = "".join(TAG_RE.sub("", b.get("html") or "") for b in data.get("blocks") or []
                   if b.get("type") in ("p", "abstract"))
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    n = len(letters)
    kana = sum(1 for c in letters if KANA.match(c))
    kanji = sum(1 for c in letters if KANJI.match(c))
    if sum(1 for c in letters if HANGUL.match(c)) >= 0.3 * n:
        return "ko"
    if kana + kanji >= 0.3 * n:
        return "ja" if kana >= 0.05 * n else "zh"
    return "en"


WIDE = ("ja", "zh", "ko")     # 1字が全角の幅の言語（行で数えるとき、1行の字数を半分に）


def line_chars(code):
    """長さを行で数えるときの1行の字数：日本語・中国語・韓国語は 40 字、ほか（ラテン文字など）は 80 字"""
    return 40 if code in WIDE else 80


def paper_lang(data):
    """論文の言語（edits.json の meta.lang、なければ本文の字から）"""
    return norm((data.get("meta") or {}).get("lang")) or detect(data)


def lang_source(data):
    """論文の言語をどこから決めたか（設定の一覧に出す）"""
    return "meta.lang" if norm((data.get("meta") or {}).get("lang")) else "本文の字"


def load_settings(work):
    """settings.json の中身（なければ None。あるのに読めなければ ValueError：空とみなして進めない）"""
    p = Path(work) / SETTINGS
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise ValueError("%s が {…} の形ではない" % p)
    return d


def plan(work, data=None):
    """この作業フォルダの言語の作り：
    src（論文の言語）・request（依頼の言語）・to（訳す先。訳さないなら None）・mono（訳さない）・ui（ページの表示の言語）・
    tr（訳のファイル名。訳さないなら None）・level（読む人の詳しさ）・delivery（live か file）・settings（settings.json があるか）"""
    work = Path(work)
    if data is None:
        data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    st = load_settings(work)
    request = norm((st or {}).get("request")) or DEFAULT_REQUEST
    src = paper_lang(data)
    to = None if src == request else request
    return {"src": src, "request": request, "to": to, "mono": to is None,
            "ui": request if request in UI_LANGS else UI_FALLBACK,
            "tr": tr_name(to) if to else None, "level": norm_level((st or {}).get("level")) or LEVEL_DEFAULT,
            "delivery": "file" if (st or {}).get("delivery") == "file" else "live", "settings": st is not None}


def tr_name(to):
    """訳のファイル名（作業フォルダの中）。分けて訳す部品は <to>_1.json …、まとめたあとの部品は <to>_parts/"""
    return "%s.json" % to


def tr_load(work, p):
    """訳（{ブロックの ID: 訳}）。訳さない・まだないときは {}"""
    if not p["tr"] or not (Path(work) / p["tr"]).exists():
        return {}
    return json.loads((Path(work) / p["tr"]).read_text(encoding="utf-8"))


def tr_parts(work, p):
    """分けて訳した部品（まだ check.py でまとめていないもの）"""
    if not p["tr"]:
        return []
    return sorted(Path(work).glob("%s_[0-9]*.json" % p["to"]))


def labels(p):
    """原文と訳の切り替えの札（ページの表示の言語で）"""
    if p["ui"] == "ja":
        return ("原文", "%s訳" % name(p["to"], "ja") if p["to"] else "本文")
    return ("Original", "%s translation" % name(p["to"], "en") if p["to"] else "Text")


def html_name(short, p):
    """出力の HTML の名前（ページの表示の言語で）"""
    if p["ui"] == "ja":
        return "%s_原文と%s訳.html" % (short, name(p["to"], "ja")) if p["to"] else "%s_本文.html" % short
    return "%s_original_and_%s.html" % (short, name(p["to"], "en")) if p["to"] else "%s_text.html" % short


def link_lang(code):
    """本文の「図2」「Fig. 2」を図につなぐときの型（日本語の文は「図」「表」も、ほかは Fig.・Table だけ）"""
    return "ja" if code == "ja" else "en"
