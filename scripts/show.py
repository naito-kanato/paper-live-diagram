#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ブロックの原文（と、あれば訳）を ID で出す。paper.json を丸ごと読まずに済ませるための道具。

使い方:
    python show.py 作業フォルダ b025 b029..b031      指定したブロック
    python show.py 作業フォルダ --need               訳すブロックを全部（h2 h3 abstract p caption）
    python show.py 作業フォルダ --need b040..b090    訳すブロックのうち、この範囲（端は本文に無い ID でもよい：その間を出す）
    python show.py 作業フォルダ b025 --ja            訳も並べる
スキャンの PDF では、ブロックごとに帯の画像の名前（帯 p03L_2 → W/pages_hi/p03L_2.png）も出す（印の所・通し読みの疑いの所を見比べる用）。
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lang  # noqa: E402
from livelib import TRANSLATE  # noqa: E402


def id_key(bid):
    """ブロックの ID（b045・split の切れ端 b045a）→ 並べるための (番号, 切れ端)。ID の形でなければ None"""
    m = re.fullmatch(r"b(\d+)([a-z]*)", bid or "")
    return (int(m.group(1)), len(m.group(2)), m.group(2)) if m else None


def span(order, x, y):
    """範囲 x..y のブロック（本文の順）。端は範囲の境として扱い、本文に無い ID（drop・merge で消えた・--need で出ない種類）でもよい：
    x はその ID から後ろ、y はその ID までの、本文にあるブロック。読めない ID・左が右より後ろなら None"""
    kx, ky = id_key(x), id_key(y)
    if kx is None or ky is None or kx > ky:
        return None
    if x in order and y in order:          # 両端が本文にあれば、本文の順で切る（move で動かしたブロックも、その場所で）
        i, j = order.index(x), order.index(y)
        return order[i:j + 1] if i <= j else None
    return [b for b in order if id_key(b) is not None and kx <= id_key(b) <= ky]


def main():
    ap = argparse.ArgumentParser(description="ブロックの原文を ID で出す")
    ap.add_argument("work")
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--need", action="store_true", help="訳すブロックだけ")
    ap.add_argument("--ja", action="store_true", help="訳も並べる（訳す先がどの言語でも --ja）")
    a = ap.parse_args()
    work = Path(a.work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    ja = lang.tr_load(work, lang.plan(work, data)) if a.ja else {}      # 訳（訳す先の言語。訳さない論文は {}）
    blocks = data["blocks"]
    order = [b["id"] for b in blocks]
    want = []
    for it in a.ids:
        if ".." in it:
            x, y = it.split("..")
            rng = span(order, x, y)
            if rng is None:
                sys.exit("範囲 %s を読めません（b010..b045 の形。左の ID が右より前）" % it)
            want.extend(rng)
        else:
            want.append(it)
    if not want:
        want = order
    seen = set(want)
    for b in blocks:
        if b["id"] not in seen or (a.need and b["type"] not in TRANSLATE):
            continue
        tag = b["type"] + ("→" + b["fig"] if b.get("fig") else "") + (" ⚠式" if b.get("warn") else "")
        if b.get("ocr"):        # OCR の読み違いの疑いの所（extract.py。帯の画像と見比べる）
            tag += " ⚠OCR（%s）" % "・".join(b["ocr"])
        print("[%s] %s p.%s%s" % (b["id"], tag, b["page"], "・帯 %s" % b["band"] if b.get("band") else ""))   # 帯：W/pages_hi/<帯>.png（スキャン）
        print(b["html"])
        if a.ja:
            print("  訳: " + (ja.get(b["id"]) or "（なし）"))
        print()


if __name__ == "__main__":
    main()
