#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""事前のコメント：穴探しの担当が書いた穴（holes.json）と、根の担当が書いた根（roots.json）を確かめ、
読む人のコメントと同じ形（「書き出し」の形）にして、ページに入れる。

使い方:
    python precomments.py 作業フォルダ            確かめて入れる（✘ があれば入れない。終了コード 1）
    python precomments.py 作業フォルダ --check    確かめるだけ
    python precomments.py 作業フォルダ --holes    holes.json だけを確かめる（穴探しの担当が、根の担当の前に）
    python precomments.py 作業フォルダ --cap      問いの数の上限と、その出し方を出す（担当への依頼文に書く数）

holes.json（穴探しの担当。guide.py 穴探しの担当）:
    {"level": "多少",
     "holes": [{"key": "H1", "block": "b019", "quote": "本文の語句（読む人が見る側の文から、そのまま）",
                "gap": "読む人が自分で補わないといけない前提", "comment": "読む人の言葉での問い"}]}
    quote を "" にすると、段落全体（図の説明文・式のブロックも可）へのコメントになる。
roots.json（根の担当。guide.py 根の担当）:
    {"roots": [{"key": "R1", "name": "根の名前", "holes": ["H1", "H4"], "core": "芯の一文",
                "ladder": "下 … → 中 … → 上 …", "comment": "根の問い（読む人の言葉で）"}]}
    根の問いは、根が通る穴のうち本文でいちばん前の穴の場所に付く（根の担当は本文を読まないので、場所はここで決める）。

確かめること（止めるのは、目的そのものだけ）:
    ✘ 根の問いが1つもない（根の問いは必須）
    ✘ 場所が当たらない：block が本文にない ／ quote がそのブロックの文（訳の側か原文の側）に見つからない
    ✘ 中身がない：comment・gap（穴）・core・ladder（根）が空 ／ key が重なる ／ 根の holes が無い穴を指す
    ✘ holes.json の level が、設定の詳しさ（settings.json）と違う（担当が別の物差しで穴を決めた）
    ✘ 問いの数（穴と根の問いを合わせて）が上限を越える（--holes では、根の問いの分を1つ残して、穴が上限より少ないか）
    ⚠ 1つの穴しか通らない根（根は、いくつもの穴が同じ像を通る所）
    ⚠ 根の芯に、範囲を限る言い切り（だけ・のみ・必ず・いつも・常に・決して・しか）がある
      （本文を読まない段で規則を作ると、論文に無い主張になる。ただ、語だけでは範囲を限るかが決まらない：
       「雑音だけで偶然そろう」のように範囲を限らない「だけ」でも当たり、✘ で止めると2回とも誤りだった。だから並べて、書いた担当が読み直す）
入れる先: 作業フォルダ/comments/<ID>_ai_precomments.json（いちばん新しい書き出しに足した形。読む人のコメントも残る）。
ライブのコメント（comments/live.json）があれば、そこにも足す（開いているページに出る）。
入れたコメントには "by": "ai"（根の問いは "root": true も）が付き、ページでは「AI の問い」の印が出る。
同じ key の事前のコメントがもうあれば、そのまま残す（答えと食い違わないように）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lang  # noqa: E402
import livelib  # noqa: E402

HOLES, ROOTS = "holes.json", "roots.json"
# 事前のコメント（穴の問い＋根の問い）の数の上限。読む人が読み切れる量なので（目的そのもの）、越えたら ✘。
# 本文の長さで決める。PDF の組み方（字の大きさ・段組み・余白）に左右されないよう、書き起こした本文（paper.json）で数える：
# 図の説明・式・参考文献・小さい字（出版社の注記など。訳さず原文のまま出す物）のブロックを除き、タグと空白を除いた字数を、1行の字数（lang.line_chars：論文の言語で 40 か 80）で割って行にし、
# PER_LINES 行ごとに1件、多くても CAP_MAX 件（2026-12-15 に決めた線。教科書の節 2,860 字 → 72 行 → 5 件、長い論文は 20 件）。
# 上限で、目標ではない（担当の依頼文にもそう書く。数を埋めに行かせない）。下限は置かない。
PER_LINES = 15
CAP_MAX = 20
CAP_MIN = 2      # 根の問いは必須で、根は穴を1つ以上通り、その穴も問いとして入るので、2件より少なくはできない（短い頁だけに効く）
NOT_BODY = ("eq", "caption", "ref", "small")   # 読む人が問いを読む本文ではない物。参考文献は長い論文で本文と同じくらいあり、
                                              # 数えると行が本文の倍ほどになる（見本の論文：本文 27,010 字・参考文献と小さい字 29,556 字）


def length(data):
    """→ (字数, 1行の字数, 行数, 論文の言語)。字数は、図の説明・式・参考文献・小さい字を除く本文の、タグと空白を除いた字数"""
    code = lang.paper_lang(data)
    n = sum(len(re.sub(r"\s", "", re.sub(r"<[^>]+>", "", b.get("html") or "")))
            for b in data.get("blocks") or [] if b.get("type") not in NOT_BODY)
    per = lang.line_chars(code)
    return n, per, -(-n // per), code


def cap_of(data):
    """事前のコメントの数の上限（穴と根の問いを合わせて）"""
    lines = length(data)[2]
    return min(CAP_MAX, max(CAP_MIN, -(-lines // PER_LINES)))
LIMIT = re.compile(r"だけ|のみ|必ず|いつも|常に|決して|しか")      # 根の芯で気をつける言い切り（芯は日本語で書く。⚠ で並べるだけ）


def plain(s):
    """ページの要素の文（textContent）と同じ文：許したタグを外しただけ（build_html.py の clean・plain と同じ）"""
    return re.sub(r"</?(?:sub|sup|i|b|em|strong|br)>", "", s or "")


def load(path, what):
    try:
        d = livelib.load_json(path)
    except livelib.Unreadable as e:
        return None, "%s が JSON として読めない（%s）" % (path.name, e)
    if d is None:
        return None, "%s がない（%s）" % (path.name, what)
    if not isinstance(d, dict):
        return None, "%s が {…} の形ではない" % path.name
    return d, None


def locate(item, blocks, order, tr, p):
    """穴の場所 → (コメントの場所の項目, ✘ の文)。場所の項目は kind・block・lang・start・end・quote・page"""
    bid = str(item.get("block") or "")
    b = blocks.get(bid)
    if not b:
        return None, "block %s が本文にない" % (bid or "（空）")
    q = str(item.get("quote") or "")
    side_tr = lang.SIDE_TR
    if not q:
        return {"kind": "block", "block": bid, "lang": side_tr if (p["mono"] or bid in tr) else lang.SIDE_SRC,
                "page": b.get("page"), "_pos": (order[bid], 0)}, None
    cands = []
    if p["mono"]:
        cands.append((lang.SIDE_TR, plain(b.get("html"))))
    else:
        if tr.get(bid):
            cands.append((lang.SIDE_TR, plain(tr[bid])))
        cands.append((lang.SIDE_SRC, plain(b.get("html"))))
    for side, text in cands:
        i = text.find(q)
        if i >= 0:
            return {"kind": "text", "block": bid, "lang": side, "start": i, "end": i + len(q), "quote": q,
                    "page": b.get("page"), "_pos": (order[bid], i)}, None
    return None, "quote「%s」が %s の文に見つからない（読む人が見る側の文から、そのまま写す）" % (q[:40], bid)


def build(work, holes_only=False):
    """→ (事前のコメントの一覧, ✘, ⚠)。holes_only なら holes.json だけを確かめる"""
    work = Path(work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    p = lang.plan(work, data)
    tr = lang.tr_load(work, p)
    blocks = {b["id"]: b for b in data["blocks"]}
    order = {b["id"]: i for i, b in enumerate(data["blocks"])}
    err, warn = [], []
    hd, e1 = load(work / HOLES, "穴探しの担当が書く")
    rd, e2 = ({"roots": []}, None) if holes_only else load(work / ROOTS, "根の担当が書く")
    err += [e for e in (e1, e2) if e]
    if err:
        return [], err, warn
    if lang.norm_level(hd.get("level")) != p["level"]:
        err.append("holes.json の level「%s」が、設定の詳しさ「%s」と違う（設定の詳しさで穴を決め直す）" % (hd.get("level"), p["level"]))
    holes, roots = hd.get("holes"), rd.get("roots")
    if not isinstance(holes, list) or not isinstance(roots, list):
        return [], err + ["holes.json の holes・roots.json の roots が一覧（[…]）ではない"], warn
    out, where, keys = [], {}, set()
    for h in holes:
        k = str(h.get("key") or "")
        if not k or k in keys:
            err.append("穴の key「%s」が空か、重なっている" % k)
            continue
        keys.add(k)
        for f in ("comment", "gap"):
            if not str(h.get(f) or "").strip():
                err.append("%s：%s が空" % (k, f))
        loc, e = locate(h, blocks, order, tr, p)
        if e:
            err.append("%s：%s" % (k, e))
            continue
        where[k] = loc
        out.append(dict(loc, id="ai-" + k, comment=str(h.get("comment", "")).strip(), gap=str(h.get("gap", "")).strip()))
    if not roots and not holes_only:
        err.append("根の問いがない（roots.json に根を1つ以上。根の問いは必須：guide.py 根の担当）")
    cap = cap_of(data)
    if holes_only and len(holes) > cap - 1:
        err.append("穴が %d 件で、上限 %d 件（根の問いと合わせて）から根の問いの分を1つ残した %d 件を越える"
                   "（上限で、目標ではない。読む人がいちばん止まる穴から残し、ほかを外す）" % (len(holes), cap, cap - 1))
    elif not holes_only and len(holes) + len(roots) > cap:
        nr = len(roots)
        err.append("問いが %d 件（穴 %d・根の問い %d）で、上限 %d 件を越える。根の問いを先に数え、穴は %d 件まで"
                   "（%s）" % (len(holes) + nr, len(holes), nr, cap, max(0, cap - nr),
                              "根の問いだけで上限に届くので、根をまとめる" if nr >= cap
                              else "穴を減らすのは穴探しの担当に戻す。根の通らない穴から外す"))
    rkeys = set()
    for r in roots:
        k = str(r.get("key") or "")
        if not k or k in keys or k in rkeys:
            err.append("根の key「%s」が空か、重なっている" % k)
            continue
        rkeys.add(k)
        for f in ("name", "comment", "core", "ladder"):
            if not str(r.get(f) or "").strip():
                err.append("%s：%s が空" % (k, f))
        if LIMIT.search(str(r.get("core") or "")):
            warn.append("%s：芯に「%s」がある。範囲を限る言い切り（規則）になっていたら、像の言い方に直す（範囲を限らない言い方なら、そのまま）"
                        % (k, LIMIT.search(r["core"]).group(0)))
        hs = r.get("holes") or []
        unknown = [x for x in hs if x not in keys]
        if not hs or unknown:
            err.append("%s：holes が%s" % (k, "空" if not hs else "無い穴を指す（%s）" % "・".join(map(str, unknown))))
            continue
        if len(hs) < 2:
            warn.append("%s：1つの穴（%s）しか通らない根。根は、いくつもの穴が同じ像を通る所" % (k, hs[0]))
        locs = [where[x] for x in hs if x in where]
        if not locs:
            continue        # 穴の場所の ✘ が先に出ている
        loc = min(locs, key=lambda x: x["_pos"])
        out.append(dict(loc, id="ai-" + k, comment=str(r.get("comment", "")).strip(), root=True,
                        name=str(r.get("name", "")).strip(), core=str(r.get("core", "")).strip(),
                        holes=[str(x) for x in hs]))
    return out, err, warn


def merge(base, ai, answers):
    """base（書き出しの形）に、まだない事前のコメントを足す。番号は、いまのコメントと答えの記録のどれよりも大きく。
    番号は本文の順（ページの一覧も本文の順に並ぶので、根の問いから振ると、前の段落の問いが小さい番号より上に出る）。
    根を先に答える順は livelib の答える順が根の印で決める（番号には持たせない）"""
    cs = [dict(c) for c in (base or {}).get("comments") or []]
    have = {c.get("id") for c in cs}
    top = max([int(c.get("n") or 0) for c in cs] + [int(m.group(1)) for k in answers
                                                    for m in [re.match(r"#(\d+)", k)] if m] + [0])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    added, kept = [], []
    for c in sorted(ai, key=lambda c: c["_pos"]):
        if c["id"] in have:
            kept.append(c["id"])
            continue
        top += 1
        item = {k: v for k, v in c.items() if not k.startswith("_")}
        item.update(n=top, created=now, by="ai")
        cs.append(item)
        added.append(item)
    return cs, added, kept


def main(argv=None):
    ap = argparse.ArgumentParser(description="事前のコメントを確かめてページに入れる")
    ap.add_argument("work")
    ap.add_argument("--check", action="store_true", help="確かめるだけ（入れない）")
    ap.add_argument("--holes", action="store_true", help="holes.json だけを確かめる（入れない）")
    ap.add_argument("--cap", action="store_true", help="問いの数の上限と、その出し方を出す")
    a = ap.parse_args(argv)
    work = Path(a.work)
    if a.cap:
        data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
        n, per, lines, code = length(data)
        print("上限 %d 件（穴と根の問いを合わせて。上限で、目標ではない）：本文 %d 字（図の説明・式・参考文献・小さい字を除く。論文の言語 %s で1行 %d 字）"
              "→ %d 行 → %d 行ごとに1件・多くても %d 件" % (cap_of(data), n, code, per, lines, PER_LINES, CAP_MAX))
        return 0
    ai, err, warn = build(work, holes_only=a.holes)
    nroot = sum(1 for c in ai if c.get("root"))
    print("事前のコメント：穴 %d・根の問い %d（上限 %d）・✘ %d・⚠ %d" % (
        len(ai) - nroot, nroot, cap_of(json.loads((work / "paper.json").read_text(encoding="utf-8"))), len(err), len(warn)))
    for e in err:
        print("  ✘ " + e)
    for w in warn:
        print("  ⚠ " + w)
    if err:
        print("直してから、もう一度（holes.json は穴探しの担当、roots.json は根の担当の物。直すのは ✘ の行だけ）")
        return 1
    if a.check or a.holes:
        return 0
    doc = livelib.doc_id(work)
    try:
        answers = livelib.load_json(work / "answers.json", {}) or {}
    except livelib.Unreadable as e:
        print("✘ answers.json が読めない（%s）。番号を決められないので入れない" % e)
        return 1
    path, base, bad = livelib.newest_export(work, doc)
    for b in bad:
        print("  ！読めない書き出し: %s（足す元にしていない）" % b.name)
    cs, added, kept = merge(base, ai, answers)
    out = {"format": "paper-comments", "version": 1, "doc": doc,
           "title": (base or {}).get("title") or (json.loads((work / "paper.json").read_text(encoding="utf-8")).get("meta") or {}).get("title", doc),
           "exported": (base or {}).get("exported") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "comments": cs}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    dst = livelib.ai_export_path(work, doc)
    livelib.write_atomic(dst, text)
    lp = livelib.live_path(work)
    if lp.exists():
        livelib.write_atomic(lp, text)      # ライブのページは、これを読みこんで出す（exported は元のまま：ページにだけある新しいコメントを残す）
    print("入れた：%d 件（%s）→ %s%s" % (len(added), "・".join("#%s" % c["n"] for c in added) or "なし", dst.name,
                                    "・%s" % lp.name if lp.exists() else ""))
    if kept:
        print("  前に入れた事前のコメントは、そのまま：%s" % "・".join(kept))
    return 0


if __name__ == "__main__":
    sys.exit(main())
