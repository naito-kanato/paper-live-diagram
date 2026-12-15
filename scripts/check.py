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

訳のほかに、並べるだけの一覧（止めない。数を減らすための物ではなく、意図した直しかを人と AI が見るための物）：
- 直す前後の差：取り出した文（raw.json）と edits.json を当てた文（paper.json）のブロックごとの差・消した本文・set・大きな replace・
  何か所にも当たった replace（全部を W/edits_diff.md に。画面には多い順に少しだけ）。edits.json の doubts（直さなかった疑い）も
- スキャンを AI が書き起こした（manual.json）とき：OCR の文（ocr.json）とブロックごとに突き合わせ、一致の低いブロック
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
import ocr  # noqa: E402
from livelib import TRANSLATE  # noqa: E402
TAGS = ("sub", "sup", "i", "b", "em", "strong")
NUM = re.compile(r"\d+(?:\.\d+)?")


def plain(s):
    return re.sub(r"</?(?:sub|sup|i|b|em|strong|br)>", "", s or "")


# ---- 並べるだけの一覧の線（止めない。どちらも AI が決めた線で、見る所をしぼるためだけの物）
SHOW = 10           # 画面に出す行の数（全部は edits_diff.md に）
OCR_LOW = 0.85      # OCR の文との一致がこれより低いブロックを並べる。教科書の見開き2頁で、AI の書き起こしの本文の段落は
                    # OCR と 88〜100% 一致し、OCR に無い文（AI が足した断り書き）は 18% だった（2026-12）
BODY = ("title", "h2", "h3", "abstract", "p", "caption")


SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")      # 原文の文の切れ目（ピリオドなどのあとの空白、次が大文字・括弧）
SENT_WORDS = 4      # 文とみなす語の数の下限。略語の点で切れた切れ端（"Phys. Rev." の "Rev."・"et al." のあと）を文にしない


def untranslated(src, tr):
    """原文の文のうち、訳にそのまま残っているもの（訳し忘れ）。無ければ ""。
    前は、訳の中のラテン文字の割合（7割を越える）で見ていたので、謝辞のような固有名（機関名・人名は原綴りで残す決まり）の
    多い段落が、訳してあっても当たった（見本の論文の謝辞：ラテン文字 7 割・かなと漢字 245 字）。固有名は原文の文の一部でしかなく、
    原文の文が丸ごと残ることはないので、文の単位で見る（段落の一部だけ訳し忘れた所も当たる）"""
    norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s)).strip()
    t = norm(tr)
    for s in SENT_END.split(norm(src)):
        if len(re.findall(r"[A-Za-z]{2,}", s)) >= SENT_WORDS and s in t:
            return s
    return ""


def changed(a, b):
    """a → b で変わった字の数（置きかえ・足した・消した字。並びの差は数えない）"""
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")


def expand(items, order):
    out = []
    for it in items or []:
        if ".." in it:
            x, y = it.split("..")
            if x in order and y in order:
                out.extend(order[order.index(x):order.index(y) + 1])
        else:
            out.append(it)
    return out


def head(t, n=40):
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] + ("…" if len(t) > n else "")


def edits_report(work, data):
    """直す前後の差（raw.json → paper.json）→ (画面の行, ファイルの行)。raw.json が無ければ空"""
    rp = work / "raw.json"
    if not rp.exists():
        return [], []
    raw = json.loads(rp.read_text(encoding="utf-8"))["blocks"]
    ep = work / "edits.json"
    ed = json.loads(ep.read_text(encoding="utf-8")) if ep.exists() else {}
    order = [b["id"] for b in raw]
    rtext = {b["id"]: plain(b["html"]) for b in raw}
    rtype = {b["id"]: b["type"] for b in raw}
    into = {}           # 消えた ID → つないだ先（merge）
    for grp in ed.get("merge") or []:
        g = expand(grp, order)
        for i in g[1:]:
            into[i] = g[0]
    drop = set(expand(ed.get("drop"), order))

    def home(pid):      # paper.json の ID → もとのブロック（split の切れ端 b045a は b045）
        if pid in rtext:
            return pid
        m = re.match(r"^(.*?)([a-z]+)$", pid)
        return m.group(1) if m and m.group(1) in rtext else None

    after = {}
    for b in data["blocks"]:
        h = home(b["id"])
        if h is not None:
            after.setdefault(h, []).append(plain(b["html"]))
    before = {}
    for i in order:
        k = into.get(i, i)
        if k in after:
            before.setdefault(k, []).append(rtext[i])
    rows = []
    for k in order:
        if k in after:
            a, z = "".join(before.get(k, [])), "".join(after[k])
            n = changed(a, z)
            if n:
                rows.append((n, k, len(a), a, z))
    gone = [i for i in order if i not in after and i not in into]
    dropped = [i for i in gone if i in drop]
    lost = [i for i in gone if i not in drop]
    body_drop = [i for i in dropped if rtype[i] in BODY]
    log = data.get("edits_log") or {}
    sets, big, multi = log.get("set") or [], log.get("replace_big") or [], log.get("replace_multi") or []
    nchg = sum(r[0] for r in rows)
    summary = ("文が変わったブロック %d（変わった字 %d）・消した本文のブロック %d（%d 字）・set %d・大きな replace %d・"
               "何か所にも当たった replace %d" % (len(rows), nchg, len(body_drop), sum(len(rtext[i]) for i in body_drop),
                                               len(sets), len(big), len(multi)))
    screen = ["直す前後の差（raw.json → paper.json。並べるだけ：意図した直しかを見る。数を減らす物ではない）："
              "%s。全部は %s" % (summary, (work / "edits_diff.md").name)]
    for n, k, la, a, z in sorted(rows, key=lambda r: (-r[0], r[1]))[:SHOW]:
        screen.append("  ・%s：%d 字 / %d 字が変わった" % (k, n, la))
    for bid, old, cnt in multi:
        screen.append("  ・replace %s「%s」：%d か所に当たった" % (bid, head(old, 20), cnt))
    for bid, old, new in sets:
        screen.append("  ・set %s：「%s」→「%s」" % (bid, head(plain(old), 20), head(plain(new), 20)))
    if lost:
        screen.append("  ・行き先の分からないブロック（edits.json の drop にも merge にも無いのに無い）：%s" % "・".join(lost))
    doubts = ed.get("doubts") if isinstance(ed.get("doubts"), dict) else {}
    if doubts:
        screen.append("直さなかった疑い（edits.json の doubts）%d 件：渡すときに、自信のない所として伝える（全部は %s）"
                      % (len(doubts), (work / "edits_diff.md").name))
    md = ["# 直す前後の差（raw.json → paper.json）", "",
          "check.py が書く。並べるだけの一覧で、止めない。数を減らすための物ではなく、意図した直しかを見るための物。",
          "字はタグ（<i> <sub> など）を除いて数える。split の切れ端（b045a）は、もとのブロック（b045）にまとめて比べる。", "",
          summary]

    def table(title, cols, items):
        md.extend(["", "## " + title, ""])
        if not items:
            md.append("（なし）")
            return
        md.extend(["| %s |" % " | ".join(cols), "|%s" % ("---|" * len(cols))])
        md.extend("| %s |" % " | ".join(str(c).replace("|", "¦") for c in it) for it in items)

    table("文が変わったブロック（変わった字の多い順）", ["ID", "変わった字 / もとの字", "もと", "あと"],
          [(k, "%d / %d" % (n, la), head(a), head(z)) for n, k, la, a, z in sorted(rows, key=lambda r: (-r[0], r[1]))])
    table("消した本文（drop。種類が %s のもの）" % "・".join(BODY), ["ID", "種類", "字", "書き出し"],
          [(i, rtype[i], len(rtext[i]), head(rtext[i])) for i in body_drop])
    table("set（ブロックの文を丸ごと置きかえた）", ["ID", "もと", "あと"], [(b, head(plain(o)), head(plain(n))) for b, o, n in sets])
    table("大きな replace（古い・新しい文字列のどちらかが、extract.py の REPLACE_BIG 字以上）", ["ID", "古い", "新しい"],
          [(b, head(plain(o)), head(plain(n))) for b, o, n in big])
    table("何か所にも当たった replace（当たった所を全部置きかえた）", ["ID", "古い", "当たった数"],
          [(b, head(plain(o)), c) for b, o, c in multi])
    if lost:
        table("行き先の分からないブロック", ["ID"], [(i,) for i in lost])
    table("直さなかった疑い（edits.json の doubts。通し読み・訳の担当の印から画像と見比べて、直さなかった所と理由）",
          ["ID", "疑いと理由"], [(k, str(v)) for k, v in doubts.items()])
    return screen, md


def ocr_report(work, data):
    """manual.json（AI の書き起こし）と OCR の文の突き合わせ → (画面の行, ファイルの行)"""
    if not (work / "manual.json").exists():
        return [], []
    op = work / "ocr.json"
    if not op.exists():
        return (["OCR の文との突き合わせ：ocr.json が無いので、していない（Tesseract か Windows の OCR があれば、"
                 "extract.py --ocr で作れる。guide.py scan）"], [])
    d = json.loads(op.read_text(encoding="utf-8"))
    rows = ocr.compare(data["blocks"], ocr.ocr_texts(d))
    if not rows:
        return ["OCR の文との突き合わせ：突き合わせるブロックが無い"], []
    tot, err = sum(r[2] for r in rows), sum(r[3] for r in rows)
    low = sorted((r for r in rows if r[3] > (1 - OCR_LOW) * r[2]), key=lambda r: (r[3] / r[2], r[0]), reverse=True)
    line = ("OCR の文との突き合わせ（manual.json の書き起こし。ブロックごとに頁の中のどこにでも当てるので、並べ方のずれは数えない。"
            "並べるだけ）：全体の一致 %.1f%%（%d 字）・%d%% 未満のブロック %d" % (100 - 100 * err / tot, tot, round(OCR_LOW * 100), len(low)))
    screen = [line] + ["  ・%s（p.%s）：一致 %.0f%%（%d 字）。頁の画像で、抜け・足した文・読み違いがないか見る"
                       % (r[0], r[1], 100 - 100 * r[3] / r[2], r[2]) for r in low[:SHOW]]
    md = ["", "# OCR の文との突き合わせ（manual.json）", "", line, "", "| ID | 頁 | 字 | 一致 |", "|---|---|---|---|"]
    md += ["| %s | %s | %d | %.0f%% |" % (r[0], r[1], r[2], 100 - 100 * r[3] / r[2]) for r in low]
    return screen, md


def reports(work, data):
    """並べるだけの一覧を出し、W/edits_diff.md に書く"""
    s1, m1 = edits_report(work, data)
    s2, m2 = ocr_report(work, data)
    if m1 or m2:
        (work / "edits_diff.md").write_text("\n".join(m1 + m2) + "\n", encoding="utf-8")
    for line in s1 + s2:
        print(line)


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
        reports(work, data)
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
        if p["to"] == "ja" and b["type"] != "h2" and b["type"] != "h3":
            left = untranslated(en_p, ja_p)
            if left:
                warn.append("%s：英語のまま（原文の文が訳にそのまま残っている：「%s」）" % (bid, head(left, 50)))
        elif p["to"] != "ja" and len(ja_p) > 40 and ja_p == unicodedata.normalize("NFKC", en_p):
            warn.append("%s：原文のまま" % bid)
    done = len(need) - sum(1 for e in err if "訳がない" in e)
    print("訳 %d/%d ブロック・✘ %d・⚠ %d" % (done, len(need), len(err), len(warn)))
    for e in err:
        print("  ✘ " + e)
    for w in warn:
        print("  ⚠ " + w)
    reports(work, data)
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
