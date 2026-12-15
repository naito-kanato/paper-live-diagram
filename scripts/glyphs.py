#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数式の字形の化け（APS などの PDF で、数式の記号が別の字として取り出される）を見つけ、安全なものだけを直す。

APS（Physical Review など）の PDF では、数式の記号が次の字で取り出される。
    ¼ → =    þ → +    ð … Þ → ( … )    =（すき間なしで、字と字の間）→ /（分数のスラッシュ）
    ½ � → [ ]（f g → { } のこともある）    pffiffi… → 根号 √    ˆρ → ρ̂    _f → ḟ
論文全体に「 ¼ 」「 þ 」などの型がいくつもあるときだけ、この化けがある論文として扱う（APS 型）。
APS 型の論文では、取り違えのおそれが小さい ¼ þ ð…Þ = を、数式の文脈にあるときだけ直す（fix_html）。
ほか（½ � 根号 アクセント、組にならない ð Þ）は直さず、疑いとして段落ごとに出す（suspects）。

普通の論文（APS 型でない）の ¼（4分の1）や、アイスランド語の名前の þ ð Þ は直さない。
"""
import re

TAG = r"(?:</?(?:sub|sup|i|b)>)"
# 論文が APS 型かを決める型（演算子として前後に空白がある ¼ と þ、組になる ð…Þ）
STRONG = [re.compile(r"(?:^|[\s>])¼\s"), re.compile(r"\s(?:" + TAG + r")*þ(?:" + TAG + r")*\s"),
          re.compile(r"ð[^ðÞ\s]{1,40}Þ(?![a-zß-ÿ])")]
ROOT = re.compile(r"p?f*(?:iffi){2,}f?|pffiffi\w*")
LOWER_WORD = re.compile(r"\s*[a-z]{2,}\b")
URL_BEFORE = re.compile(r"(?:https?://|www\.)\S*\s?$")


def is_aps(blocks):
    """論文全体で、APS の字形の化けの型が2つ以上あるか"""
    n = 0
    for b in blocks:
        h = b.get("html") or ""
        for r in STRONG:
            n += len(r.findall(h))
        if n >= 2:
            return True
    return False


def _letter(c):
    return c.isalpha()


def fix_html(h):
    """APS 型の論文の1ブロックで、安全に直せる化けを直す。（直した文, {"¼→=": 回数, …}）を返す"""
    n = {}

    def cnt(k):
        n[k] = n.get(k, 0) + 1

    # = → /：すき間のない = で、両側が字・数字・タグ・かっこのとき（URL の ?a=b は残す）
    out = []
    for i, c in enumerate(h):
        if c == "=" and 0 < i < len(h) - 1:
            prev, nxt = h[i - 1], h[i + 1]
            okp = prev.isalnum() or prev in ">)]}Þ�"
            okn = nxt.isalnum() or nxt in "<([{ð½−-"
            token_start = max(h.rfind(" ", 0, i), h.rfind("\n", 0, i)) + 1
            tok = h[token_start:h.find(" ", i) if h.find(" ", i) >= 0 else len(h)]
            url = ("://" in tok or "www." in tok or "?" in tok or "&" in tok
                   or bool(URL_BEFORE.search(h[max(0, token_start - 80):token_start])))
            if okp and okn and not url:
                out.append("/")
                cnt("=→/")
                continue
        out.append(c)
    h = "".join(out)

    # ¼ → =（あとに英語の語が続く「¼ of」などは、4分の1かもしれないので残す）
    out = []
    for i, c in enumerate(h):
        if c == "¼" and not LOWER_WORD.match(h, i + 1):
            out.append("=")
            cnt("¼→=")
        else:
            out.append(c)
    h = "".join(out)

    # þ → +（前が字でなく、あとが小文字でないとき。語の中の þ（アイスランド語）は残す）
    out = []
    for i, c in enumerate(h):
        if c == "þ":
            prev = h[i - 1] if i else " "
            nxt = h[i + 1] if i + 1 < len(h) else " "
            if not _letter(prev) and not (nxt.islower()):
                out.append("+")
                cnt("þ→+")
                continue
        out.append(c)
    h = "".join(out)

    # ð … Þ → ( … )：組になるものだけ。Þ のあとに小文字が続く（þór のような語の頭）ものは組にしない
    chars = list(h)
    stack, pairs = [], []
    for i, c in enumerate(chars):
        if c == "ð":
            stack.append(i)
        elif c == "Þ":
            nxt = chars[i + 1] if i + 1 < len(chars) else " "
            if stack and not nxt.islower() and i - stack[-1] <= 120:
                pairs.append((stack.pop(), i))
    for a, b in pairs:
        chars[a], chars[b] = "(", ")"
        cnt("ð Þ→( )")
    h = "".join(chars)
    return h, n


def suspects(h, aps=True):
    """直していない化けの疑い（ラベルの並び）。aps=False（普通の論文）では、根号の化けだけを見る"""
    t = re.sub(TAG, "", h or "")
    out = []
    if ROOT.search(t):
        out.append("根号（pffi…）")
    if not aps:
        return out
    if "¼" in t:
        out.append("¼（= か 1/4）")
    if "þ" in t:
        out.append("þ（+）")
    if "ð" in t or "Þ" in t:
        out.append("ð Þ（かっこ）")
    if "½" in t or "�" in t:
        out.append("½ �（[ ]）")
    if re.search(r"ˆ\S", t):
        out.append("ˆ（ハット）")
    if re.search(r"(?:^|\s)_[A-Za-zα-ω]", t):
        out.append("_（上の点）")
    return out


def apply(blocks, enabled=True):
    """ブロックの並びに当てる。（APS 型か, 直した数 {種類: 回数}, 疑いの残るブロック {id: [ラベル]}）。
    直したブロックには glyph_fixed（直した数）を付ける。enabled=False なら直さず、見つけるだけ"""
    aps = is_aps(blocks)
    total = {}
    for b in blocks:
        b.pop("glyph_fixed", None)
        if aps and enabled:
            h, n = fix_html(b.get("html") or "")
            if n:
                b["html"] = h
                b["glyph_fixed"] = sum(n.values())
                for k, v in n.items():
                    total[k] = total.get(k, 0) + v
    return aps, total, mark(blocks, aps)


def mark(blocks, aps):
    """直しきれない化けの疑いを、ブロックの glyph（ラベルの並び）に付ける。{id: [ラベル]} を返す"""
    left = {}
    for b in blocks:
        b.pop("glyph", None)
        s = suspects(b.get("html") or "", aps)
        if s:
            b["glyph"] = s
            left[b.get("id", "?")] = s
    return left
