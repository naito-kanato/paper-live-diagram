#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""論文の言語を決める（日本語の論文は訳を作らない）。build_html.py・check.py・comments_read.py が使う。

- edits.json の meta.lang（"ja" か "en"）があれば、それに従う
- なければ本文の字から決める：段落の文字のうち、かな・漢字が3割以上なら日本語
"""
import re

JA_RE = re.compile(r"[぀-ヿ一-鿿]")
TAG_RE = re.compile(r"</?(?:sub|sup|i|b|em|strong|br)>")


def paper_lang(data):
    lang = str((data.get("meta") or {}).get("lang") or "").strip().lower()
    if lang:
        return "ja" if lang.startswith("ja") else "en"
    text = "".join(TAG_RE.sub("", b.get("html") or "") for b in data.get("blocks") or []
                   if b.get("type") in ("p", "abstract"))
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    return "ja" if sum(1 for c in letters if JA_RE.match(c)) >= 0.3 * len(letters) else "en"


def is_mono(data):
    """訳を作らず、本文だけの HTML にするか（日本語の論文）"""
    return paper_lang(data) == "ja"
