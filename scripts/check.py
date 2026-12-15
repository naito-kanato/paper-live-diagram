#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""訳（<訳す先>.json。日本語なら ja.json）を、原文（paper.json）と機械的に突き合わせる。訳す先は lang.py が決める。

使い方:
    python check.py 作業フォルダ

- 作業フォルダに <訳す先>_1.json …（分担して訳した部品）があれば、先に <訳す先>.json へまとめる
- ✘ は直すまで HTML を作らない（訳の抜け・タグの閉じ忘れ）
- ⚠ は見て判断する（数字が訳にない・下付き上付きが減った・短すぎる・原文のまま・原文に数式の字形の化けの疑い）
全文訳なので、段落を要約したり飛ばしたりしていないかを、数字と長さで見張るのが目的。
長さの ⚠ は、英語などのラテン文字の論文を日本語に訳すときだけ（字数の比の線は、その組で決めたもの。ほかの組は線を持っていない）。
"""
import argparse
import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lang  # noqa: E402
import glyphs  # noqa: E402
from livelib import TRANSLATE  # noqa: E402
TAGS = ("sub", "sup", "i", "b", "em", "strong")
NUM = re.compile(r"\d+(?:\.\d+)?")


def plain(s):
    return re.sub(r"</?(?:sub|sup|i|b|em|strong|br)>", "", s or "")


def main():
    ap = argparse.ArgumentParser(description="訳と原文を突き合わせる")
    ap.add_argument("work")
    a = ap.parse_args()
    work = Path(a.work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    # 原文に残った数式の字形の化け（APS の ½ � 根号 ˆ など）。extract.py が直しきれなかったもの
    gw = ["%s（p.%s）：原文に字形の化けの疑い（%s）。頁の画像で確かめ、edits.json の replace で直す" % (b["id"], b["page"], "・".join(s))
          for b in data["blocks"] if b["type"] != "eq"
          for s in [glyphs.suspects(b["html"], bool(data.get("glyph_aps")))] if s]
    p = lang.plan(work, data)
    if p["mono"]:
        # 論文と依頼が同じ言語：訳を作らないので、突き合わせる相手がない。本文のタグの閉じ忘れだけを見る
        err = []
        for b in data["blocks"]:
            for t in TAGS:
                if len(re.findall("<%s>" % t, b["html"])) != len(re.findall("</%s>" % t, b["html"])):
                    err.append("%s（p.%s）：<%s> の開きと閉じの数が合わない" % (b["id"], b["page"], t))
        print("論文と依頼が同じ言語（%s）なので訳は作らない（訳の突き合わせは省く）。ブロック %d・✘ %d"
              % (lang.name(p["src"]), len(data["blocks"]), len(err)))
        extra = [n for n in (lang.tr_name(c) for c in lang.NAMES) if (work / n).exists()]
        if extra:
            print("  ⚠ 訳のファイル %s があるが、使わない。論文の言語の取り違えなら edits.json の meta に \"lang\" を書く"
                  % "・".join(extra))
        for e in err:
            print("  ✘ " + e)
        for w in gw:
            print("  ⚠ " + w)
        sys.exit(1 if err else 0)
    ja_path = work / p["tr"]
    ja = json.loads(ja_path.read_text(encoding="utf-8")) if ja_path.exists() else {}
    parts = lang.tr_parts(work, p)
    if parts:
        for part in parts:
            try:
                d = json.loads(part.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                sys.exit("✘ %s が JSON として読めません: %s" % (part.name, e))
            ja.update(d)
        ja_path.write_text(json.dumps(ja, ensure_ascii=False, indent=1), encoding="utf-8")
        # まとめた部品は <訳す先>_parts/ へ片づける（残すと、次の実行で訳の手直しを上書きしてしまう）
        done = work / ("%s_parts" % p["to"])
        done.mkdir(exist_ok=True)
        for part in parts:
            part.replace(done / part.name)
        print("%s_*.json %d 個を %s にまとめました（%d 項目）。部品は %s へ移動。以後の直しは %s に"
              % (p["to"], len(parts), p["tr"], len(ja), done.name + "/", p["tr"]))

    err, warn = [], list(gw)
    need = [b for b in data["blocks"] if b["type"] in TRANSLATE]
    ids = {b["id"] for b in need}
    for k in ja:
        if k != "title" and k not in ids:
            warn.append("%s：原文にない（古い ID か、訳さない種類）" % k)
    if "title" not in ja:
        warn.append("title：題の訳がない（%s の \"title\"）" % p["tr"])
    for b in need:
        bid = b["id"]
        j = ja.get(bid)
        if j is None or not str(j).strip():
            err.append("%s（p.%s %s）：訳がない" % (bid, b["page"], b["type"]))
            continue
        en_p, ja_p = plain(b["html"]), unicodedata.normalize("NFKC", plain(j))
        if re.search(r"[０-９]", j):
            warn.append("%s：全角の数字がある（半角にする）" % bid)
        for t in TAGS:
            if len(re.findall("<%s>" % t, j)) != len(re.findall("</%s>" % t, j)):
                err.append("%s：<%s> の開きと閉じの数が合わない" % (bid, t))
        bad = set(re.findall(r"</?([A-Za-z][A-Za-z0-9]*)[^>]*>", j)) - set(TAGS) - {"br"}
        if bad:
            warn.append("%s：使えないタグ %s（文字として出る）" % (bid, "・".join(sorted(bad))))
        ce, cj = collections.Counter(NUM.findall(en_p)), collections.Counter(NUM.findall(ja_p))
        lost = sorted((ce - cj).elements(), key=lambda x: float(x))
        if lost:
            warn.append("%s：原文の数字が訳にない → %s" % (bid, " ".join(lost[:14]) + (" …" if len(lost) > 14 else "")))
        for t in ("sub", "sup"):
            ne, nj = b["html"].count("<%s>" % t), j.count("<%s>" % t)
            if nj < ne:
                warn.append("%s：<%s> が原文 %d → 訳 %d に減った" % (bid, t, ne, nj))
        if p["to"] == "ja" and p["src"] not in ("zh", "ko") and len(en_p) >= 200:
            r = len(ja_p) / len(en_p)
            if r < 0.28:
                warn.append("%s：訳が短い（原文 %d 字 → 訳 %d 字）。要約や抜けがないか" % (bid, len(en_p), len(ja_p)))
            elif r > 1.2:
                warn.append("%s：訳が長い（原文 %d 字 → 訳 %d 字）。足した説明がないか" % (bid, len(en_p), len(ja_p)))
        if p["to"] == "ja" and len(ja_p) > 40 and b["type"] != "h2" and b["type"] != "h3":
            asc = sum(1 for c in ja_p if c.isascii() and c.isalpha())
            if asc / len(ja_p) > 0.7:
                warn.append("%s：英語のまま" % bid)
        elif p["to"] != "ja" and len(ja_p) > 40 and ja_p == unicodedata.normalize("NFKC", en_p):
            warn.append("%s：原文のまま" % bid)
    done = len(need) - sum(1 for e in err if "訳がない" in e)
    print("訳 %d/%d ブロック・✘ %d・⚠ %d" % (done, len(need), len(err), len(warn)))
    for e in err:
        print("  ✘ " + e)
    for w in warn:
        print("  ⚠ " + w)
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
