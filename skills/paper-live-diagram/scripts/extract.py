#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""論文 PDF から、原文の段落・図・頁の画像を取り出す（文字起こしは機械的に行い、AI は打ち直さない）。

使い方:
    python extract.py 論文.pdf 作業フォルダ
    python extract.py 論文.pdf 作業フォルダ --ocr jpn     文字の層がないスキャン（英語は eng）。references/scan.md

作業フォルダにできるもの:
    pages/pNN.png   各頁の画像（100 dpi。1 px = 0.72 pt）。段組みや図の範囲を目で確かめる用
    figs/*.webp     図と式の切り抜き
    paper.json      段落（ブロック）と図の一覧。build_html.py と check.py が読む
    outline.md      ブロックの一覧（ID・種類・頁・範囲・書き出し・直す所の印）。直す所を探す用
    raw.json        edits.json を当てる前のブロック（check.py が、直す前後の差を出すのに使う）
    スキャンのとき：pages_hi/（帯の画像。印の所・通し読みの疑いの所を読む用。ブロックの帯の名前は paper.json の band）・ocr.json（OCR の結果。ocr.py）

作業フォルダに edits.json があれば、取り出した結果に当ててから paper.json を書く。
ブロックの ID は edits.json を当てる前の順で決まるので、何度やり直しても変わらない。
edits.json の書き方は references/edits.md。
"""
import argparse
import atexit
import collections
import io
import json
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eta  # noqa: E402
import glyphs  # noqa: E402
import ocr as ocrmod  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BOLD_RE = re.compile(r"Bold|Semi-?bold|Black|Heavy|Demi", re.I)
ITAL_RE = re.compile(r"Ital|Oblique", re.I)
MATH_RE = re.compile(r"Math|CMMI|CMSY|CMEX|MSAM|MSBM|Symbol|MTSY|MTEX|rsfs", re.I)
CAP_RE = re.compile(
    r"^\s*((?:Extended\s+Data\s+|Supplementary\s+|Supplemental\s+)?(?:Fig(?:ure)?\.?|Table|Scheme|図|表))\s*(S?\d+(?:\.\d+)?)\s*([|:.．]?)",
    re.I)
CJK_RE = ocrmod.CJK_RE      # 日本語・中国語の字（定義は ocr.py。OCR の語のつなぎ方と同じ物）
REF_HEAD_RE = re.compile(r"^(references?( and notes)?|bibliography|参考文献|文献)$", re.I)
REF_START_RE = re.compile(r"^\s*\[?(\d{1,3})[\].]?\s+\S")
REF_BR_RE = re.compile(r"^\s*\[(\d{1,3})\]\s*\S")          # [12] の形の参考文献（PRL など）
# 段の中ほどに置かれた節の見出し（APS の「I. INTRODUCTION」「A. Generic transient search」「ACKNOWLEDGMENTS」）。
# 太字でないので、そのままでは式（eq）と取り違える
SECT_RE = re.compile(r"^(?:(?P<roman>[IVX]{1,6})\.\s+[A-Z][A-Z0-9 ,:;&()’'\-–]{2,}"
                     r"|(?P<letter>[A-Z])\.\s+[A-Z][a-z]+(?:\s+[A-Za-z][\w\-–]*){1,8}"
                     r"|(?P<caps>[A-Z][A-Z\-]{5,}(?:\s+[A-Z][A-Z\-]+){0,3}))$")
SENT_END_RE = re.compile(r"[.!?。．][\"'”’)\]]?\s*$")
EQNO_RE = re.compile(r"^\(\s*[A-Za-z]?\d+(?:\.\d+)?[a-z]?\s*\)$")     # 式の番号「(1)」「(2.3)」「(A1)」

# ---- 数の線。B は本文の字の大きさ（pt）、W・H は頁の幅・高さ。
# どの値も、取り出しを作ったときに決めたもので、根拠の測りは記録にない（見本の論文と tests/ の合成の論文で通ることだけを確かめてある）。
# 変えるときは、テスト全体と見本の作り直し（examples/README.md）で、ほかの論文の形が崩れないかを見る。
PAGE_DPI = 100        # 頁の画像（pages/）。1 px = 0.72 pt で、範囲を pt で読み取りやすい。目で確かめる用なので軽く
FIG_DPI = 220         # 図の切り抜き。ページの幅いっぱいでも、高い解像度の画面で文字がつぶれない程度（幅は FIG_MAX_W で頭打ち）
FIG_MAX_W = 2000      # 切り抜きの幅の上限（px）。HTML に埋めこむので、大きな図で重くしない
EQ_DPI = 260          # 式の切り抜きと、TeX から描き直す式（render_tex）。同じ値で描くので、2つが同じ大きさで並ぶ
HF_TOP = 0.075        # 頁の上の端の帯（高さの 7.5%）。ここで多くの頁に同じ文が出れば、ヘッダー（本文から外す）
HF_BOTTOM = 0.925     # 頁の下の端の帯。フッター・頁番号
HEAD_MIN = 0.04       # ヘッダーが見つからないときの、本文の上の端（図の上の端の下限）
FOOT_MAX = 0.96       # フッターが見つからないときの、本文の下の端（表の下の端の上限）
SMALL = 0.93          # 本文より小さい字（所属・脚注・図の中の字）：B の 93% 未満。同じ字の大きさの揺れは本文に残す
LARGE = 1.12          # 本文より大きい字（要旨など）：B の 112% より大きい
PARA_GAP = 1.55       # 行の間が、ふだんの行の送りの 1.55 倍より空いたら、新しい段落
COL_GUTTER = 20       # 頁のまん中から左右 20 pt をまたぐブロックは、段抜き（段をまたぐ見出し・図・式）
PARA_LONG = 1500      # これより長い段落は、段落がくっついていないか見る候補（outline.md の「？切れ目」）。references/steps.md の 2 の目安と同じ
REPLACE_BIG = 40      # edits.json の replace で、古い・新しい文字列のどちらかがこの字数以上なら「大きな replace」（check.py が一覧に出す）。
                      # edits.md の「直す所だけを短く書く」から AI が決めた線（測った根拠はない）
SCAN_CHARS = 200      # 1頁あたりの字数がこれより少なければ、文字の層がない（スキャン）とみなす


class ExtractError(Exception):
    """取り出しを続けられない（理由は、読む人への文。main がそのまま出して止まる）"""


# ---------------------------------------------------------------- 頁から文字の切れ端（frag）を集める
def page_frags(page, ocr=None):
    if ocr:
        try:
            tp = page.get_textpage_ocr(flags=fitz.TEXT_PRESERVE_WHITESPACE, language=ocr, dpi=300, full=True)
        except Exception as e:      # Tesseract が無い・言語データが無いときの例外は、PyMuPDF の版で型が違うので広く受ける
            raise ExtractError("OCR を動かせません（Tesseract が入っていないか、言語データがありません）: %s ／ "
                     "Tesseract を入れるか、references/scan.md の手順（頁の画像を読んで manual.json を書く。guide.py scan）で進める" % e)
        d = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE, textpage=tp)
    else:
        d = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    frags = []
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            spans = []
            for s in l["spans"]:
                if not s["text"]:
                    continue
                spans.append({
                    "t": s["text"], "size": s["size"], "font": s["font"],
                    "bold": bool(s["flags"] & 16) or bool(BOLD_RE.search(s["font"])),
                    "ital": bool(s["flags"] & 2) or bool(ITAL_RE.search(s["font"])),
                    "sup": bool(s["flags"] & 1),
                    "x0": s["bbox"][0], "x1": s["bbox"][2], "y0": s["bbox"][1], "y1": s["bbox"][3],
                    "by": s["origin"][1],
                })
            text = "".join(s["t"] for s in spans)
            if not text.strip():
                continue
            big = max(spans, key=lambda s: (len(s["t"].strip()) > 0, s["size"]))
            n = collections.Counter()
            for s in spans:
                n[round(s["size"], 1)] += len(s["t"].strip())
            frags.append({
                "spans": spans, "text": text,
                "x0": l["bbox"][0], "y0": l["bbox"][1], "x1": l["bbox"][2], "y1": l["bbox"][3],
                "size": n.most_common(1)[0][0], "by": big["by"],
                "rot": abs(l["dir"][1]) > 0.1,
                "bx0": b["bbox"][0], "bx1": b["bbox"][2], "by0": b["bbox"][1], "by1": b["bbox"][3],
                "block": b["number"],
            })
    return frags


def body_size(all_frags):
    """本文の文字の大きさ（字数がいちばん多い大きさの近く）"""
    n = collections.Counter()
    for f in all_frags:
        for s in f["spans"]:
            if not s["bold"]:
                n[round(s["size"], 1)] += len(s["t"].strip())
    if not n:
        return 10.0
    best = max(n, key=lambda c: sum(v for k, v in n.items() if abs(k - c) <= 0.35))
    return best


def norm_hf(text):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", text.strip()))


def overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


# ---------------------------------------------------------------- 切れ端を見た目の行にまとめる
def visual_lines(frags):
    """上付き・下付きだけの切れ端も、同じ行にまとめる"""
    lines = []
    for f in sorted(frags, key=lambda f: (f["y0"], f["x0"])):
        best, score = None, 0.0
        for ln in lines[-6:]:
            h = min(f["y1"] - f["y0"], ln["y1"] - ln["y0"])
            ov = overlap(f["y0"], f["y1"], ln["y0"], ln["y1"]) / h if h > 0 else 0
            near = abs(f["by"] - ln["by"]) <= 0.6 * max(f["size"], ln["size"])
            if ov >= 0.6 and near and ov > score:
                best, score = ln, ov
        if best is None:
            lines.append({"frags": [f], "y0": f["y0"], "y1": f["y1"], "x0": f["x0"], "x1": f["x1"],
                          "size": f["size"], "by": f["by"]})
        else:
            best["frags"].append(f)
            best["x0"] = min(best["x0"], f["x0"]); best["x1"] = max(best["x1"], f["x1"])
            if f["size"] > best["size"] + 0.3 or (abs(f["size"] - best["size"]) <= 0.3 and len(f["text"]) > 12
                                                 and f["y1"] - f["y0"] >= best["y1"] - best["y0"]):
                best["size"], best["by"] = max(best["size"], f["size"]), f["by"]
                best["y0"], best["y1"] = f["y0"], f["y1"]
    for ln in lines:
        spans = []
        for f in sorted(ln["frags"], key=lambda f: f["x0"]):
            if spans and f["spans"]:
                gap = f["spans"][0]["x0"] - spans[-1]["x1"]
                if gap > 0.22 * ln["size"] and not spans[-1]["t"].endswith(" ") and not f["spans"][0]["t"].startswith(" "):
                    spans.append({**f["spans"][0], "t": " ", "bold": False, "ital": False, "size": ln["size"],
                                  "by": ln["by"], "sup": False})
            spans.extend(f["spans"])
        n = collections.Counter()
        nb = tot = nm = 0
        for s in spans:
            k = len(s["t"].strip())
            n[round(s["size"], 1)] += k
            tot += k
            nb += k if s["bold"] else 0
            nm += k if MATH_RE.search(s["font"]) else 0
        ln["spans"] = spans
        ln["size"] = n.most_common(1)[0][0]
        mains = [s for s in spans if abs(s["size"] - ln["size"]) <= 0.3 and s["t"].strip()]
        if mains:
            ln["by"] = max(mains, key=lambda s: len(s["t"]))["by"]
        ln["text"] = re.sub(r"\s+", " ", "".join(s["t"] for s in spans)).strip()
        ln["boldfrac"] = nb / tot if tot else 0
        ln["mathfrac"] = nm / tot if tot else 0
        ln["bold0"] = next((s["bold"] for s in spans if s["t"].strip()), False)
        del ln["frags"]
    return [ln for ln in lines if ln["text"]]


def line_runs(ln, plain_bold):
    """行を（文字, 書式）の並びにする。書式は sub / sup / i / b の組"""
    runs = []
    main = ln["size"]
    for s in ln["spans"]:
        st = []
        if s["size"] < 0.82 * main and s["t"].strip():
            dy = s["by"] - ln["by"]
            if dy < -0.15 * main or (s["sup"] and dy <= 0.08 * main):
                st.append("sup")
            elif dy > 0.08 * main:
                st.append("sub")
        if s["ital"]:
            st.append("i")
        if s["bold"] and not plain_bold:
            st.append("b")
        key = tuple(st)
        if runs and (runs[-1][1] == key or not s["t"].strip()):
            runs[-1][0] += s["t"]
        else:
            runs.append([s["t"], key])
    return runs


def stacked(ln):
    """上付きと下付きが同じ横位置に重なる（本文の中の分数など）。取り出した文は崩れていることが多い"""
    main = ln["size"]
    small = [s for s in ln["spans"] if s["size"] < 0.82 * main and s["t"].strip()]
    ups = [s for s in small if s["by"] - ln["by"] < -0.15 * main]
    dns = [s for s in small if s["by"] - ln["by"] > 0.08 * main]
    for u in ups:
        for d in dns:
            w = min(u["x1"] - u["x0"], d["x1"] - d["x0"])
            if w > 0 and overlap(u["x0"], u["x1"], d["x0"], d["x1"]) > 0.5 * w:
                return True
    return False


def runs_text(runs):
    return "".join(r[0] for r in runs)


def runs_html(runs):
    out = []
    for t, st in runs:
        t = re.sub(r"\s+", " ", t)
        lead = " " if t.startswith(" ") and st else ""
        trail = " " if t.endswith(" ") and st and len(t) > 1 else ""
        core = t.strip() if st else t
        if not core:
            out.append(" ")
            continue
        out.append(lead + "".join("<%s>" % s for s in st) + core + "".join("</%s>" % s for s in reversed(st)) + trail)
    s = re.sub(r"\s+", " ", "".join(out)).strip()
    # 同じ書式が切れ切れになったものをつなぐ
    for tag in ("sub", "sup", "i", "b"):
        s = s.replace("</%s><%s>" % (tag, tag), "")
    return s


def strip_tags(s):
    return re.sub(r"</?(?:sub|sup|i|b)>", "", s)


def join_lines(lines_runs, vocab, vocab_h):
    """行をつなぐ。行末のハイフンは、つないだ語が論文のどこかにあれば外す"""
    acc = []
    for runs in lines_runs:
        runs = [[t, st] for t, st in runs]
        if not acc:
            acc = runs
            continue
        prev = runs_text(acc).rstrip()
        nxt = runs_text(runs).lstrip()
        m1 = re.search(r"([A-Za-z]+)-$", prev)
        m2 = re.match(r"([a-z]+)", nxt)
        # 行末の空白を落とす
        while acc and not acc[-1][0].strip():
            acc.pop()
        if acc:
            acc[-1][0] = acc[-1][0].rstrip()
        if m1 and m2 and acc and acc[-1][0].endswith("-"):
            w1, w2 = m1.group(1), m2.group(1)
            joined, hyph = (w1 + w2).lower(), (w1 + "-" + w2).lower()
            if joined in vocab or hyph not in vocab_h:
                acc[-1][0] = acc[-1][0][:-1]
        elif prev.endswith(("–", "—", "/")) or (m1 is None and prev.endswith("-")):
            pass
        elif (prev and CJK_RE.match(prev[-1])) or (nxt and CJK_RE.match(nxt[0])):
            pass        # 日本語の文は、行の切れ目に空白を入れない
        else:
            acc.append([" ", ()])
        if runs:
            runs[0][0] = runs[0][0].lstrip()
        acc.extend(runs)
    return acc


# ---------------------------------------------------------------- 図の範囲
def graphics_rects(page, warn=None):
    """頁の画像と線画の範囲。読めない頁は、黙って飛ばさず warn（文の一覧）に足す（その頁の図の範囲が欠けうる）。
    PyMuPDF は壊れた頁の中身で、版によって型の違う例外を出すので、Exception で受けて、何が起きたかを残す"""
    rs = []
    W, H = page.rect.width, page.rect.height
    for what, get in (("画像", lambda: [tuple(im["bbox"]) for im in page.get_image_info()]),
                      ("線画", lambda: [tuple(dr["rect"]) for dr in page.get_cdrawings() if dr.get("rect")])):
        try:
            rs.extend(get())
        except Exception as e:
            if warn is not None:
                warn.append("%d 頁の%sの範囲を読めませんでした（この頁の図の範囲が欠けうる。pages/ の画像で確かめ、"
                            "欠けていたら edits.json の figures で範囲を書く）: %s" % (page.number + 1, what, str(e)[:80]))
    out = []
    for x0, y0, x1, y1 in rs:
        if (x1 - x0) * (y1 - y0) > 0.7 * W * H:
            continue
        if (y1 - y0) < 2 and (x1 - x0) > 0.6 * W:      # 段抜きの細い罫線は図ではない
            continue
        if x1 < 0 or y1 < 0 or x0 > W or y0 > H:
            continue
        out.append((max(0, x0), max(0, y0), min(W, x1), min(H, y1)))
    return out


def two_cols(frags, mid):
    """頁が2段組みか：まん中の左にある行と、まん中より右だけにある行が、同じ高さに並んでいるか。
    式の番号「(1)」だけが右に並ぶのは、段とみなさない（1段組みの頁の、番号つきの式）"""
    left = [f for f in frags if (f["x0"] + f["x1"]) / 2 < mid]
    right = [f for f in frags if f["x0"] >= mid and not EQNO_RE.match(f["text"].strip())]
    for b in right:
        for a in left:
            h = min(a["y1"] - a["y0"], b["y1"] - b["y0"])
            if h > 0 and overlap(a["y0"], a["y1"], b["y0"], b["y1"]) > 0.5 * h:
                return True
    return False


def fig_id(prefix, num):
    p = prefix.lower()
    kind = "table" if ("table" in p or "表" in p) else "scheme" if "scheme" in p else "fig"
    pre = "ed" if "extended" in p else "s" if "suppl" in p else ""
    return pre + kind + num.lower().replace(".", "_")     # 「図 3.4」は fig3_4


def fig_label(prefix, num):
    p = re.sub(r"\s+", " ", prefix.strip())
    return p + " " + num


# ---------------------------------------------------------------- 取り出しの本体
def extract(pdf, ocr=None, warn=None, ocr_pages=None):
    """warn：止めるほどではないが、読む人が知るべきこと（文の一覧に足す。main が「！」で出す）。
    ocr：Tesseract で読む言語（page_frags）。ocr_pages：Windows の OCR で読んだ頁（ocr.json の pages。ocr.py が切れ端にする）"""
    doc = fitz.open(pdf)
    pages = []
    all_frags = []
    for pno, page in enumerate(doc):
        fr = ocrmod.frags(ocr_pages[pno]["lines"]) if ocr_pages is not None else page_frags(page, ocr)
        pages.append(fr)
        all_frags.extend(fr)
    if ocr_pages is not None:
        ocrmod.snap_sizes(all_frags)
    nchar = sum(len(f["text"]) for f in all_frags)
    scan = nchar < SCAN_CHARS * len(doc) and not ocr and ocr_pages is None
    if scan:
        print("  ！文字の層がほとんどありません（%d 頁で %d 字）。スキャンの PDF のようです。" % (len(doc), nchar))
        print("    → --ocr jpn（英語は eng）で OCR する（Tesseract か、Windows に入っている OCR を使う）。guide.py scan")
    B = body_size(all_frags)

    # ヘッダー・フッター（多くの頁の上下の端に、同じ文で出るもの）
    seen = collections.Counter()
    for pno, fr in enumerate(pages):
        H = doc[pno].rect.height
        for key in {norm_hf(f["text"]) for f in fr if f["y1"] < HF_TOP * H or f["y0"] > HF_BOTTOM * H}:
            seen[key] += 1
    need = max(2, len(doc) // 3)
    hf = {k for k, v in seen.items() if v >= need}

    # 語のあつまり（行末のハイフンを外すかどうかの判断に使う）
    vocab, vocab_h = set(), set()
    for f in all_frags:
        t = f["text"]
        vocab.update(w.lower() for w in re.findall(r"[A-Za-z]{3,}", t[:-1] if t.rstrip().endswith("-") else t))
        vocab_h.update(w.lower() for w in re.findall(r"[A-Za-z]+-[A-Za-z]+", t))

    figures = []
    flow = []   # 読む順に並べた行
    captions = []
    for pno, fr in enumerate(pages):
        page = doc[pno]
        W, H = page.rect.width, page.rect.height
        mid = W / 2
        head_bottom = HEAD_MIN * H
        keep = []
        for f in fr:
            edge = f["y1"] < HF_TOP * H or f["y0"] > HF_BOTTOM * H
            if edge and norm_hf(f["text"]) in hf:
                if f["y1"] < HF_TOP * H:
                    head_bottom = max(head_bottom, f["y1"] + 2)
                continue
            keep.append(f)
        fr = keep
        foot_top = min([f["y0"] for f in pages[pno] if f["y0"] > HF_BOTTOM * H and norm_hf(f["text"]) in hf] + [FOOT_MAX * H]) - 2

        def is_body(f):
            return (not f["rot"]) and f["size"] >= SMALL * B and (f["x1"] - f["x0"]) > 110

        # --- 図の説明文の始まり
        caps = []
        for f in fr:
            if f["rot"]:
                continue
            m = CAP_RE.match(f["text"])
            if not m:
                continue
            first_bold = next((s["bold"] for s in f["spans"] if s["t"].strip()), False)
            if not (m.group(3) or first_bold or f["size"] < 0.95 * B):
                continue
            if f["y0"] > f["by0"] + 2:      # ブロックの先頭の行だけ
                continue
            caps.append((f, m))
        gr = graphics_rects(page, warn)
        fig_boxes = []
        cap_frags = set()
        capinfo = []
        for f, m in caps:
            csize = f["size"]
            cb = [f["bx0"], f["by0"], f["bx1"], f["by1"]]
            mine = [g for g in fr if g["block"] == f["block"]]
            if abs(csize - B) > 0.4:
                # 本文と文字の大きさが違う説明文は、すぐ下に続く同じ大きさの行も説明文に入れる
                bottom = max(g["y1"] for g in mine)
                grew = True
                while grew:
                    grew = False
                    have = {id(g) for g in mine}
                    for g in fr:
                        if id(g) in have or g["rot"] or abs(g["size"] - csize) > 0.35 or CAP_RE.match(g["text"]):
                            continue
                        if -1.2 * csize <= g["y0"] - bottom < 0.9 * csize and overlap(g["x0"], g["x1"], f["bx0"], f["bx1"]) > 20:
                            mine.append(g)
                            bottom = max(bottom, g["y1"])
                            grew = True
                cb = [min(g["x0"] for g in mine), cb[1], max(g["x1"] for g in mine), bottom]
            # 隣の段に続く説明文（同じ高さで始まる、同じ大きさの文字のブロック）
            sib = collections.defaultdict(list)
            for g in fr:
                if g["block"] != f["block"] and abs(g["size"] - csize) <= 0.35 and not g["rot"]:
                    sib[g["block"]].append(g)
            cont = []
            for bno, gs in sib.items():
                g0 = min(gs, key=lambda g: g["y0"])
                if abs(g0["by0"] - f["by0"]) <= 4 and g0["bx0"] > f["bx1"] - 5 and not CAP_RE.match(g0["text"]) \
                        and len(gs) >= 1 and (g0["bx1"] - g0["bx0"]) > 80:
                    cont.append((g0["bx0"], gs))
                    cb = [min(cb[0], g0["bx0"]), min(cb[1], g0["by0"]), max(cb[2], g0["bx1"]), max(cb[3], g0["by1"])]
            cap_parts = [mine] + [gs for _, gs in sorted(cont, key=lambda c: c[0])]
            for part in cap_parts:
                for g in part:
                    cap_frags.add(id(g))
            # 説明文の範囲の中に残った同じ大きさ（か、もっと小さい）文字も説明文に入れる
            for g in fr:
                if id(g) in cap_frags or g["rot"] or g["size"] > csize + 0.35:
                    continue
                cx, cy = (g["x0"] + g["x1"]) / 2, (g["y0"] + g["y1"]) / 2
                if cb[0] - 2 <= cx <= cb[2] + 2 and cb[1] - 2 <= cy <= cb[3] + 2:
                    part = max(cap_parts, key=lambda p: overlap(g["x0"], g["x1"], min(q["x0"] for q in p), max(q["x1"] for q in p)))
                    part.append(g)
                    cap_frags.add(id(g))
            capinfo.append((f, m, cb, cap_parts))
        for f, m, cb, cap_parts in capinfo:
            # 図の上の端：説明文の上にある本文の行（か、別の図の説明文）の下
            top = head_bottom
            for _, _, ob, _ in capinfo:
                if ob is not cb and ob[3] <= cb[1] + 1 and overlap(ob[0], ob[2], cb[0], cb[2]) > 20:
                    top = max(top, ob[3])
            for g in fr:
                if id(g) in cap_frags or not is_body(g):
                    continue
                if g["y1"] <= cb[1] + 1 and overlap(g["x0"], g["x1"], cb[0], cb[2]) > 20:
                    top = max(top, g["y1"])
            band = (top + 0.5, cb[1] - 0.5)
            inside = [r for r in gr if r[1] >= band[0] - 2 and r[3] <= band[1] + 2 and r[3] - r[1] + r[2] - r[0] > 2]
            # 見開きのスキャン（OCR の切れ端の side が L・R）では、図は説明文と同じ側の頁の中だけ（反対の頁の短い行を図に入れない）
            labels = [g for g in fr if id(g) not in cap_frags and not is_body(g) and g["y0"] >= band[0] - 2 and g["y1"] <= band[1] + 2
                      and g.get("side", "") == f.get("side", "")]
            # 図の横に本文が並ぶとき（片方の段だけの図）は、本文の段にあるものを図に入れない
            side = [g for g in fr if id(g) not in cap_frags and is_body(g) and band[0] <= (g["y0"] + g["y1"]) / 2 <= band[1]]
            if side:
                sx0, sx1 = min(g["x0"] for g in side) - 2, max(g["x1"] for g in side) + 2
                inside = [r for r in inside if not sx0 <= (r[0] + r[2]) / 2 <= sx1]
                labels = [g for g in labels if not sx0 <= (g["x0"] + g["x1"]) / 2 <= sx1]
            box = None
            if inside or len(labels) >= 3:
                xs0 = [r[0] for r in inside] + [g["x0"] for g in labels]
                xs1 = [r[2] for r in inside] + [g["x1"] for g in labels]
                ys0 = [r[1] for r in inside] + [g["y0"] for g in labels]
                ys1 = [r[3] for r in inside] + [g["y1"] for g in labels]
                box = [max(0, min(xs0) - 4), max(band[0], min(ys0) - 4), min(W, max(xs1) + 4), min(band[1], max(ys1) + 4)]
            else:
                # 表など：説明文の下にある
                bot = foot_top
                for _, _, ob, _ in capinfo:
                    if ob is not cb and ob[1] >= cb[3] - 1 and overlap(ob[0], ob[2], cb[0], cb[2]) > 20:
                        bot = min(bot, ob[1])
                for g in fr:
                    if id(g) in cap_frags or not is_body(g):
                        continue
                    if g["y0"] >= cb[3] - 1 and overlap(g["x0"], g["x1"], cb[0], cb[2]) > 20:
                        bot = min(bot, g["y0"])
                band2 = (cb[3] + 0.5, bot - 0.5)
                inside = [r for r in gr if r[1] >= band2[0] - 2 and r[3] <= band2[1] + 2]
                labels = [g for g in fr if id(g) not in cap_frags and not is_body(g) and g["y0"] >= band2[0] - 2
                          and g["y1"] <= band2[1] + 2 and g.get("side", "") == f.get("side", "")]
                if inside or len(labels) >= 3:
                    xs0 = [r[0] for r in inside] + [g["x0"] for g in labels]
                    xs1 = [r[2] for r in inside] + [g["x1"] for g in labels]
                    ys0 = [r[1] for r in inside] + [g["y0"] for g in labels]
                    ys1 = [r[3] for r in inside] + [g["y1"] for g in labels]
                    box = [max(0, min(xs0) - 4), max(band2[0], min(ys0) - 4), min(W, max(xs1) + 4), min(band2[1], max(ys1) + 4)]
            if box and (box[2] - box[0] < 20 or box[3] - box[1] < 20):
                box = None
            fid = fig_id(m.group(1), m.group(2))
            prev = next((x for x in figures if x["id"] == fid), None)
            if prev is not None and box is None and prev.get("bbox"):
                # 図は前の頁、説明文はこの頁（"See next page for caption"）：前の頁の短い説明文を外す
                for it in flow:
                    if it.get("caption") == fid:
                        it["skip"] = True
            else:
                if prev is not None:
                    fid += "_p%d" % (pno + 1)
                figures.append({"id": fid, "label": fig_label(m.group(1), m.group(2)), "page": pno + 1,
                                "bbox": [round(v, 1) for v in box] if box else None})
            if box:
                fig_boxes.append(box)
            captions.append({"fig": fid, "page": pno + 1, "parts": cap_parts, "bbox": cb, "y": cb[1]})

        # --- 図の中の文字と説明文を、本文の流れから外す
        rest = []
        for f in fr:
            if id(f) in cap_frags or f["rot"]:
                continue
            cx, cy = (f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2
            if any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in fig_boxes):
                continue
            rest.append(f)

        # --- 段組み：頁のまん中をまたぐブロックは段抜き。段抜きを境に帯に分け、帯の中は左の段→右の段。
        # 2段組みとみなすのは、まん中の左右に、同じ高さで並んだ文字がある頁だけ（two_cols）。1段組みの頁で左右に分けると、
        # まん中より少し右に置かれた式が、その下の短い行（「where m is …」）より後ろに回ってしまう。
        # 限界：段は最大2つ。3段組み以上や、段の境が頁のまん中から大きくずれた組み方は、読む順が崩れうる（outline.md で確かめ、edits.json の move で直す）
        def full(f):
            return f["bx0"] < mid - COL_GUTTER and f["bx1"] > mid + COL_GUTTER
        two = two_cols([f for f in rest if not full(f)], mid)
        fulls = sorted({(round(f["by0"], 1), f["block"]) for f in rest if full(f)})
        full_idx = {bno: i for i, (_, bno) in enumerate(fulls)}
        groups = collections.defaultdict(list)
        for f in rest:
            if full(f):
                key = (2 * full_idx[f["block"]] + 1, 0)
            else:
                cy = (f["y0"] + f["y1"]) / 2
                k = sum(1 for y, _ in fulls if y < cy)
                key = (2 * k, 0 if not two or (f["x0"] + f["x1"]) / 2 < mid else 1)
            groups[key].append(f)
        for key in sorted(groups):
            lines = sorted(visual_lines(groups[key]), key=lambda l: (l["y0"], l["x0"]))
            # 段の左の端（字下げを見るため）
            lefts = collections.Counter(round(l["x0"]) for l in lines if len(l["text"]) >= 30)
            left = min(lefts) if lefts else (min(l["x0"] for l in lines) if lines else 0)
            if lefts:
                common = [x for x, c in lefts.items() if c >= max(2, 0.15 * sum(lefts.values()))]
                left = min(common) if common else left
            for l in lines:
                l["page"] = pno + 1
                l["group"] = (pno, key)
                l["dx"] = l["x0"] - left
                flow.append(l)
        # 説明文は、頁の中の高さの順に、その頁の流れの後ろへ（置く場所は build_html が決める）
        for c in [c for c in captions if c["page"] == pno + 1 and "done" not in c]:
            c["done"] = True
            runs_all = []
            for part in c["parts"]:
                for l in sorted(visual_lines(part), key=lambda l: (l["y0"], l["x0"])):
                    runs_all.append(line_runs(l, False))
            runs = join_lines(runs_all, vocab, vocab_h)
            flow.append({"caption": c["fig"], "page": pno + 1, "runs": runs,
                         "bbox": [round(v, 1) for v in c["bbox"]], "group": (pno, "cap")})

    # ---------------------------------------------------------------- 行を段落にまとめる
    def cls_of(l):
        s = l["size"]
        if l["mathfrac"] <= 0.5 and l["dx"] > 30 and len(l["text"]) < 60 and l["boldfrac"] < 0.8:
            m = SECT_RE.match(l["text"].strip())
            if m and abs(s - B) <= 0.15 * B:
                l["sect"] = "h3" if m.group("letter") else "h2"     # 段の中ほどの、太字でない節の見出し
                return "head"
        if l["mathfrac"] > 0.5 or (l["dx"] > 30 and len(l["text"]) < 60 and l["boldfrac"] < 0.8):
            return "eq"
        if l["boldfrac"] >= 0.8 and s >= 0.98 * B and len(l["text"]) < 140:
            return "head"
        if s < SMALL * B:
            return "small"
        if s > LARGE * B:
            return "large"
        return "body"

    body_lines = [l for l in flow if "caption" not in l and cls_of(l) == "body"]
    n_ind = sum(1 for l in body_lines if 4 < l["dx"] <= 30)
    uses_indent = len(body_lines) > 0 and n_ind >= max(3, 0.01 * len(body_lines))
    pitches = []
    for a, b in zip(body_lines, body_lines[1:]):
        if a["group"] == b["group"] and 0 < b["by"] - a["by"] < 3 * B:
            pitches.append(b["by"] - a["by"])
    pitch = sorted(pitches)[len(pitches) // 2] if pitches else 1.3 * B

    # 「References」の見出しのない論文（PRL など）：[1] で始まる行のあとに [2] [3] で始まる行が続けば、そこからが参考文献
    ref_starts = set()
    marks = [(i, int(m.group(1))) for i, l in enumerate(flow)
             if "caption" not in l and (m := REF_BR_RE.match(l.get("text", "")))]
    for k, (i, n) in enumerate(marks):
        if n != 1:
            continue
        nxt = [nn for j, nn in marks[k + 1:k + 8] if j - i <= 60]
        if 2 in nxt and 3 in nxt and nxt.index(2) < nxt.index(3):
            ref_starts.add(id(flow[i]))

    blocks = []
    cur = None
    in_refs = False
    ref_style = None        # "bracket"（[12] の形）か "num"（12. の形）。参考文献の最初の行で決める

    def close():
        nonlocal cur
        if cur is None:
            return
        runs = join_lines(cur["lines"], vocab, vocab_h)
        h = runs_html(runs)
        blk = {"type": cur["type"], "page": cur["page"], "bbox": [round(v, 1) for v in cur["bbox"]],
               "html": h, "size": cur["size"]}
        if cur.get("warn") and cur["type"] != "eq":
            blk["warn"] = "式"
        if cur["cls"] == "body":
            blk["_cur"] = cur       # 頁をまたいで続くときに開き直すため
        if cur.get("at") is not None:
            blocks.insert(cur["at"], blk)
        else:
            blocks.append(blk)
        cur = None

    def start(l, typ, cls):
        nonlocal cur
        close()
        cur = {"type": typ, "cls": cls, "page": l["page"], "bbox": [l["x0"], l["y0"], l["x1"], l["y1"]],
               "lines": [line_runs(l, cls == "head")], "size": l["size"], "group": l["group"],
               "last": l, "bboxpage": l["page"], "warn": stacked(l)}

    def add(l):
        cur["lines"].append(line_runs(l, cur["cls"] == "head"))
        if l["page"] == cur["bboxpage"] and l["group"] == cur["group"]:  # 範囲は書き出しの段の分だけ
            b = cur["bbox"]
            cur["bbox"] = [min(b[0], l["x0"]), min(b[1], l["y0"]), max(b[2], l["x1"]), max(b[3], l["y1"])]
        cur["last"] = l
        cur["warn"] = cur["warn"] or stacked(l)

    def ends_sentence(c=None):
        c = c or cur
        t = "".join(strip_tags(re.sub(r"<sup>.*?</sup>", "", runs_html(r))) for r in c["lines"][-1:])
        return bool(SENT_END_RE.search(t))

    def resume(l):
        """段や頁の頭の、字下げのない本文の行：間に説明文・脚注だけをはさんで、前の段落の続きなら開き直す"""
        nonlocal cur
        close()
        j = len(blocks) - 1
        while j >= 0 and blocks[j]["type"] in ("small", "caption"):
            j -= 1
        if j < 0 or "_cur" not in blocks[j] or l["dx"] > 4:
            return False
        c = blocks[j]["_cur"]
        if c["group"] == l["group"] or c["last"]["group"] == l["group"]:
            return False
        if not (uses_indent or not ends_sentence(c)):
            return False
        del blocks[j]
        cur = c
        cur["at"] = j
        add(l)
        return True

    for l in flow:
        if l.get("skip"):
            continue
        if "caption" in l:
            close()
            blocks.append({"type": "caption", "fig": l["caption"], "page": l["page"], "bbox": l["bbox"],
                           "html": runs_html(l["runs"]), "size": 0})
            continue
        cls = cls_of(l)
        if cls == "head":
            in_refs = bool(REF_HEAD_RE.match(l["text"].strip().rstrip(".:")))
            ref_style = None
            if cur and cur["cls"] == "head" and cur["group"] == l["group"] and abs(cur["size"] - l["size"]) <= 0.3 \
                    and l["by"] - cur["last"]["by"] < 1.6 * l["size"]:
                add(l)
            else:
                first_page_title = l["page"] == 1 and l["size"] >= 1.6 * B
                typ = "title" if first_page_title else (l.get("sect") or ("h2" if l["size"] >= 1.15 * B else "h3"))
                start(l, typ, "head")
            continue
        if not in_refs and id(l) in ref_starts:
            in_refs, ref_style = True, None
        if in_refs and cls != "eq":
            if ref_style is None:
                ref_style = "bracket" if l["text"].lstrip().startswith("[") else "num"
            m = (REF_BR_RE if ref_style == "bracket" else REF_START_RE).match(l["text"])
            same_size = cur is not None and abs(l["size"] - cur["size"]) <= 0.6
            if m and (ref_style == "bracket" or cur is None or cur["type"] != "ref" or l["dx"] < 6 or l["group"] != cur["group"]):
                start(l, "ref", "ref")
                cur["n"] = int(m.group(1))
            elif cur and cur["type"] == "ref" and same_size and (
                    # 段や頁をまたぐ続き（[12] の形では、続きの行は字下げされている。所属の一覧などを取りこまない）
                    (l["group"] != cur["group"] and (ref_style != "bracket" or l["dx"] > 3))
                    or (l["group"] == cur["group"] and l["by"] - cur["last"]["by"] < 1.9 * l["size"])):
                add(l)
            else:
                in_refs = False
        if in_refs and cls != "eq":
            continue
        if cls == "eq":
            if cur and cur["cls"] == "eq" and cur["group"] == l["group"] and l["y0"] - cur["bbox"][3] < 5:
                add(l)
            else:
                start(l, "eq", "eq")
            continue
        typ = {"body": "p", "small": "small", "large": "abstract" if l["page"] == 1 else "p"}[cls]
        if cur is None or cur["cls"] != cls:
            if not (cls == "body" and resume(l)):
                start(l, typ, cls)
        elif l["group"] != cur["group"]:
            if cls == "body" and l["dx"] <= 4 and (uses_indent or not ends_sentence()):
                add(l)      # 段や頁をまたいで続く段落
            else:
                start(l, typ, cls)
        elif 4 < l["dx"] <= 30 and cur["last"]["dx"] <= 4 and len(cur["lines"]) >= 1:
            start(l, typ, cls)          # 字下げ＝新しい段落
        elif l["by"] - cur["last"]["by"] > PARA_GAP * pitch * (l["size"] / B) and not (
                (stacked(l) or stacked(cur["last"])) and l["by"] - cur["last"]["by"] < 2.6 * pitch):
            start(l, typ, cls)          # 行間が空いている（分数のある行は行間が広がるので別扱い）
        elif abs(l["size"] - cur["size"]) > 0.6:
            start(l, typ, cls)
        else:
            add(l)
    close()
    # 参考文献の番号を持たせ直す（close では落ちるので、文の頭から読む）
    for b in blocks:
        if b["type"] == "ref":
            m = REF_START_RE.match(strip_tags(b["html"]))
            if m:
                b["n"] = int(m.group(1))
    for i, b in enumerate(blocks, 1):
        b["id"] = "b%03d" % i
        b.pop("_cur", None)
    meta = {k: v for k, v in (doc.metadata or {}).items() if v and k in ("title", "author", "subject")}
    out = {"body_size": B, "meta_pdf": meta, "blocks": blocks, "figures": figures}
    if scan or ocr or ocr_pages is not None:
        out["scan"] = True
    if ocr:     # Tesseract で読んだ行（ocr.json に残し、check.py が AI の書き起こしと突き合わせる）
        out["_ocr_pages"] = [{"page": pno + 1, "w": round(doc[pno].rect.width, 2), "h": round(doc[pno].rect.height, 2),
                              "lines": [{"side": "", "text": f["text"],
                                         "words": [{"t": f["text"], "x0": round(f["x0"], 2), "y0": round(f["y0"], 2),
                                                    "x1": round(f["x1"], 2), "y1": round(f["y1"], 2)}]} for f in fr]}
                             for pno, fr in enumerate(pages)]
    return doc, out


# ---------------------------------------------------------------- edits.json を当てる
def piece_id(bid, n):
    """split で分けた n 番目（0 から）の後ろの切れ端の ID。a〜z のあとは aa, ab, …（表計算の列の名前と同じ数え方）"""
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(97 + r) + s
    return bid + s


def expand_ids(items, order):
    out = []
    for it in items:
        if ".." in it:
            a, b = it.split("..")
            if a in order and b in order:
                i, j = order.index(a), order.index(b)
                out.extend(order[i:j + 1])
            else:
                print("  ！範囲 %s の端が見つかりません" % it)
        else:
            out.append(it)
    return out


def apply_edits(data, ed):
    blocks = data["blocks"]
    warn = []

    def find(i):
        for k, b in enumerate(blocks):
            if b["id"] == i:
                return k
        warn.append("ブロック %s がありません" % i)
        return None

    for bid, marker in (ed.get("split") or {}).items():
        k = find(bid)
        if k is None:
            continue
        markers = marker if isinstance(marker, list) else [marker]
        b = blocks[k]
        pieces, rest = [], b["html"]
        for mk in markers:
            p = rest.find(mk, 1)
            if p < 0:
                warn.append("split: %s に「%s」がありません" % (bid, mk))
                continue
            pieces.append(rest[:p].rstrip())
            rest = rest[p:]
        pieces.append(rest)
        b["html"] = pieces[0]
        taken = {x["id"] for x in blocks}
        m = 0
        for n, piece in enumerate(pieces[1:]):
            while piece_id(bid, m) in taken:     # 前の split でできた ID とは重ねない
                m += 1
            nid = piece_id(bid, m)
            taken.add(nid)
            m += 1
            blocks.insert(k + 1 + n, {**b, "id": nid, "html": piece})
    for grp in ed.get("merge") or []:
        grp = expand_ids(grp, [b["id"] for b in blocks])
        ks = [find(i) for i in grp]
        if None in ks or not ks:
            continue
        first = blocks[ks[0]]
        for k in ks[1:]:
            a, c = first["html"], blocks[k]["html"]
            m1, m2 = re.search(r"([A-Za-z]+)-$", a), re.match(r"[a-z]", c)
            first["html"] = (a[:-1] + c) if (m1 and m2) else (a + " " + c)
        for k in sorted(ks[1:], reverse=True):
            del blocks[k]
    log = {"replace_multi": [], "replace_big": [], "set": []}     # check.py が「直す前後の差」に並べる
    for bid, pairs in (ed.get("replace") or {}).items():
        k = find(bid)
        if k is None:
            continue
        for pair in pairs:
            old, new = pair[0], pair[1]
            every = pair[2:] == ["all"]      # [古い, 新しい, "all"]：何か所にも当たるのを承知で、全部を置きかえる（知らせない）
            if len(pair) > 2 and not every:
                warn.append("replace: %s の「%s」の3つ目は \"all\" だけ書ける（全部に当てる印）：%s" % (bid, old, pair[2:]))
            n = blocks[k]["html"].count(old) if old else 0
            if n == 0:
                warn.append("replace: %s に「%s」がありません" % (bid, old))
            elif n > 1 and not every:
                # 置きかえは、そのブロックの中で当たった所を全部。1か所のつもりなら、前後の字を足して1か所にしぼる
                warn.append("replace: %s の「%s」は %d か所に当たり、全部を置きかえました（1か所だけなら、前後の字を足してしぼる。"
                            "全部のつもりなら [古い, 新しい, \"all\"]）" % (bid, old, n))
                log["replace_multi"].append([bid, old, n])
            if max(len(strip_tags(old)), len(strip_tags(new))) >= REPLACE_BIG:
                log["replace_big"].append([bid, old, new])
            blocks[k]["html"] = blocks[k]["html"].replace(old, new)
    for bid, text in (ed.get("set") or {}).items():
        k = find(bid)
        if k is not None:
            log["set"].append([bid, blocks[k]["html"], text])
            blocks[k]["html"] = text
    data["edits_log"] = log
    for bid, typ in (ed.get("type") or {}).items():
        for i in expand_ids([bid], [b["id"] for b in blocks]):
            k = find(i)
            if k is not None:
                blocks[k]["type"] = typ
    for bid, box in (ed.get("image") or {}).items():
        k = find(bid)
        if k is None:
            continue
        blocks[k]["type"] = "eq"
        if isinstance(box, dict):
            blocks[k]["page"] = box.get("page", blocks[k]["page"])
            blocks[k]["bbox"] = box["bbox"]
        elif isinstance(box, list):
            blocks[k]["bbox"] = box
    for bid, tex in (ed.get("tex") or {}).items():      # 式を切り抜かず、TeX から描き直す
        k = find(bid)
        if k is not None:
            blocks[k]["type"], blocks[k]["tex"] = "eq", tex
    for bid, after in (ed.get("move") or {}).items():
        k = find(bid)
        if k is None:
            continue
        b = blocks.pop(k)
        j = find(after)
        blocks.insert(len(blocks) if j is None else j + 1, b)
    drop = set(expand_ids(ed.get("drop") or [], [b["id"] for b in blocks]))
    for i in drop:
        find(i)
    data["blocks"] = [b for b in blocks if b["id"] not in drop]
    figs = {f["id"]: f for f in data["figures"]}
    for fid, spec in (ed.get("figures") or {}).items():
        if spec is None or spec is False:
            figs.pop(fid, None)
            continue
        f = figs.setdefault(fid, {"id": fid, "label": spec.get("label", fid), "page": spec.get("page", 1), "bbox": None})
        for key in ("page", "bbox", "label", "after", "caption", "src"):
            if key in spec:
                f[key] = spec[key]
    data["figures"] = list(figs.values())
    # 説明文のブロックを図につなぐ
    for f in data["figures"]:
        cap = f.get("caption")
        if cap:
            for b in data["blocks"]:
                if b["id"] == cap:
                    b["type"], b["fig"] = "caption", f["id"]
    alive = {f["id"] for f in data["figures"]}
    for b in data["blocks"]:
        if b["type"] == "caption" and b.get("fig") not in alive:
            warn.append("説明文 %s の図 %s がありません" % (b["id"], b.get("fig")))
    data["meta"] = ed.get("meta") or {}
    return warn


# ---------------------------------------------------------------- 画像
def crop(doc, page_no, bbox, path, dpi=FIG_DPI, max_w=FIG_MAX_W, trim=True):
    """頁の範囲を切り抜いて WebP にする → (幅, 高さ)。範囲が頁の外・小さすぎる（3 pt 未満）なら None（呼ぶ側が知らせる）"""
    from PIL import Image
    page = doc[page_no - 1]
    r = fitz.Rect(bbox) & page.rect
    if r.is_empty or r.width < 3 or r.height < 3:
        return None
    z = dpi / 72.0
    if r.width * z > max_w:
        z = max_w / r.width
    pix = page.get_pixmap(matrix=fitz.Matrix(z, z), clip=r, alpha=False)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    if trim:    # まわりの白い余白を落とす
        from PIL import ImageChops
        diff = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).convert("L")
        bb = diff.point(lambda v: 255 if v > 14 else 0).getbbox()
        if bb:
            pad = 10
            im = im.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(im.width, bb[2] + pad), min(im.height, bb[3] + pad)))
    im.save(path, "WEBP", quality=90, method=4)
    return im.size


def use_image(src, path, max_w=FIG_MAX_W):
    """描き直した図（PNG など）を、切り抜きの代わりに使う"""
    from PIL import Image
    if not Path(src).exists():
        return None
    im = Image.open(src).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    im.save(path, "WEBP", quality=92, method=4)
    return im.size


def render_tex(tex, path, dpi=EQ_DPI, size=9.5):
    """式を TeX（matplotlib の mathtext）から描く。切り抜きの式と同じ大きさで出るよう、EQ_DPI・本文の字の大きさで描く。
    描けなければ None（理由はここで出す）"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    with matplotlib.rc_context({"mathtext.fontset": "cm"}):
        f = plt.figure(figsize=(0.1, 0.1))
        f.text(0, 0, "$%s$" % tex, fontsize=size, color="#111111")
        buf = io.BytesIO()
        try:
            f.savefig(buf, dpi=dpi, bbox_inches="tight", pad_inches=0.05, facecolor="white", format="png")
        except Exception as e:
            plt.close(f)
            print("  ！式を描けませんでした（TeX の書き方を見直す）: %s … %s" % (tex[:40], str(e)[:80]))
            return None
        plt.close(f)
    im = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    im.save(path, "WEBP", quality=95, method=4)
    return im.size


TEXT_TYPES = ("p", "abstract")        # 段落の切れ目の候補を見る種類
LOWER_START_RE = re.compile(r"^(?:[a-z]|[をがにへはの、，。．）)])")   # 小文字（日本語は助詞・句読点）で始まる＝前の段落の続きの候補


def breaks(blocks):
    """段落の切れ目の候補 → {ID: [理由]}。式（eq）をはさむ続き（式の前で切れ、式の後ろが「where」「となる」で始まる）は数えない。
    候補は見る所の印で、直す義務ではない（式の後ろの続き・箇条書きなど、そのままでよいものもある）"""
    out = {}
    for i, b in enumerate(blocks):
        if b["type"] not in TEXT_TYPES:
            continue
        t = strip_tags(re.sub(r"<sup>.*?</sup>", "", b["html"])).strip()
        if not t:
            continue
        prev = blocks[i - 1] if i > 0 else None
        nxt = blocks[i + 1] if i + 1 < len(blocks) else None
        why = []
        if not SENT_END_RE.search(t) and nxt is not None and nxt["type"] in TEXT_TYPES:
            why.append("文の途中で終わる")
        if LOWER_START_RE.match(t) and prev is not None and prev["type"] in TEXT_TYPES:
            why.append("小文字で始まる" if re.match(r"[a-z]", t) else "続きの字で始まる")
        if len(t) > PARA_LONG:
            why.append("%d 字と長い" % len(t))
        if why:
            out[b["id"]] = why
    return out


def write_outline(data, path, bands=None):
    cut = breaks(data["blocks"])
    rows = ["# ブロックの一覧（%d 個。本文の文字 %.1f pt）" % (len(data["blocks"]), data["body_size"]), "",
            "種類: title 題 / h2・h3 見出し / abstract 要旨 / p 段落 / caption 図の説明 / eq 式（画像にする） / "
            "ref 参考文献 / small 小さい字（所属・注など。訳さない）",
            "⚠式 ＝ 本文の中に分数などの積み重なった式があり、文字の順が崩れていることが多い（頁の画像と見比べて replace で直す）",
            "⚠字形 ＝ 数式の記号の字形の化けの疑い（APS の PDF の ½ � ＝[ ]、pffi… ＝根号、ˆρ ＝ρ̂、_f ＝ḟ など）。頁の画像で確かめて replace で直す",
            "？切れ目 ＝ 段落の切れ目の候補（文の途中で終わる・小文字や続きの字で始まる・%d 字より長い）。頁の画像で確かめ、"
            "merge・split で直す（そのままでよいものもある）" % PARA_LONG]
    if data.get("ocr"):
        rows.append("⚠OCR ＝ OCR の読み違いの疑い（式・添字・ギリシャ文字・それに似たかな）。（ ）の所だけを、帯の画像（pages_hi/。"
                    "下の表）と見比べ、違っていれば replace で直す（添字は <sub>、変数は <i>）。式（eq）は読みを set で書くか tex で描き直す")
    rows += ["", "| ID | 種類 | 頁 | 字数 | 範囲 (pt) | 書き出し … 終わり |", "|---|---|---|---|---|---|"]
    for b in data["blocks"]:
        t = strip_tags(b["html"]).replace("|", "¦")
        head = t[:46] + (" … " + t[-22:] if len(t) > 76 else t[46:])
        typ = b["type"] + ("→" + b["fig"] if b.get("fig") else "") + (" ⚠式" if b.get("warn") else "") \
            + (" ⚠字形（%s）" % "・".join(b["glyph"]) if b.get("glyph") else "")
        if b.get("ocr"):
            marks = [m.replace("|", "¦") for m in b["ocr"]]
            typ += " ⚠OCR（%s%s%s）" % ("帯 %s：" % b["band"] if b.get("band") else "", "・".join(marks[:8]),
                                        " ほか %d" % (len(marks) - 8) if len(marks) > 8 else "")
        if b["id"] in cut:
            typ += " ？切れ目（%s）" % "・".join(cut[b["id"]])
        rows.append("| %s | %s | %d | %d | %s | %s |" % (
            b["id"], typ, b["page"], len(t), ",".join(str(int(v)) for v in b["bbox"]), head))
    rows += ["", "## 図", "", "| ID | 名前 | 頁 | 範囲 (pt) | ファイル |", "|---|---|---|---|---|"]
    for f in data["figures"]:
        rows.append("| %s | %s | %d | %s | %s |" % (
            f["id"], f["label"], f["page"], ",".join(str(int(v)) for v in f["bbox"]) if f.get("bbox") else "（範囲なし）",
            f.get("file") or "—"))
    if bands:
        rows += ["", "## 帯の画像（pages_hi/。%d dpi：帯の px × %.4f ＋ 帯の左上 ＝ 頁の pt）" % (ocrmod.HI_DPI, 72 / ocrmod.HI_DPI), "",
                 "| ファイル | 頁 | 範囲 (pt) |", "|---|---|---|"]
        for name, pno, r in bands:
            rows.append("| %s | %d | %s |" % (name, pno, ",".join(str(int(v)) for v in r)))
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="論文 PDF から段落・図・頁の画像を取り出す")
    ap.add_argument("pdf")
    ap.add_argument("work", help="作業フォルダ")
    ap.add_argument("--no-pages", action="store_true", help="頁の画像を作り直さない")
    ap.add_argument("--ocr", metavar="LANG", help="文字の層がないスキャンの PDF を OCR で読む（jpn・eng など。Tesseract か、"
                    "Windows に入っている OCR を使う）")
    ap.add_argument("--ocr-engine", choices=("auto", "tesseract", "windows"), default="auto",
                    help="どの OCR で読むか（auto：Tesseract があればそれ、なければ Windows の OCR）")
    a = ap.parse_args()
    work = Path(a.work)
    (work / "pages").mkdir(parents=True, exist_ok=True)
    (work / "figs").mkdir(parents=True, exist_ok=True)
    run = {}
    if not a.no_pages:   # 終わりの目安の記録（eta.py）：頁の画像を作る実行が取り出しの段。止まっても終わりの行は書く
        eta.note(work, "extract", create=True, at="start")
        atexit.register(lambda: eta.note(work, "extract", at="end", **run))

    ed_path = work / "edits.json"
    ed = None
    if ed_path.exists():
        try:
            ed = json.loads(ed_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            sys.exit("edits.json が JSON として読めません: %s" % e)

    early = []         # 取り出しの途中で見つけたこと（最後に「！」で出す）
    engine, ocr_doc = None, None
    if a.ocr:
        try:
            with fitz.open(a.pdf) as d0:
                engine, ocr_doc = ocrmod.read(d0, a.pdf, a.ocr, work, a.ocr_engine)
        except ocrmod.OcrError as e:
            sys.exit("OCR を動かせません：%s ／ Tesseract を入れるか、Windows で走らせるか、references/scan.md の"
                     "「OCR が使えないとき」（頁の画像を読んで manual.json を書く。guide.py scan）で進める" % e)
    try:
        doc, data = extract(a.pdf, a.ocr if engine == "tesseract" else None, early,
                            ocr_doc["pages"] if ocr_doc else None)
    except ExtractError as e:
        sys.exit(str(e))
    tess_pages = data.pop("_ocr_pages", None)
    if tess_pages is not None:
        ocrmod.save(work, a.pdf, "tesseract", a.ocr, tess_pages)
    if engine:
        data["ocr"] = {"engine": engine, "lang": a.ocr}
        # OCR で読んだブロックの文を、取り出しの流れの順で ocr.json に残す（check.py が manual.json の書き起こしと突き合わせる）
        od = json.loads((work / "ocr.json").read_text(encoding="utf-8"))
        od["blocks"] = [{"id": b["id"], "page": b["page"], "type": b["type"], "html": b["html"]} for b in data["blocks"]]
        (work / "ocr.json").write_text(json.dumps(od, ensure_ascii=False, indent=1), encoding="utf-8")
    man = work / "manual.json"
    if man.exists():
        # スキャンの PDF で、頁の画像を読んで手で書いたブロック（references/scan.md）
        mb = json.loads(man.read_text(encoding="utf-8"))
        data["blocks"] = []
        for i, b in enumerate(mb, 1):
            data["blocks"].append({"id": b.get("id") or "b%03d" % i, "type": b.get("type", "p"), "page": b.get("page", 1),
                                   "bbox": b.get("bbox") or [0, 0, 0, 0], "html": b.get("html", ""), "size": 0,
                                   **({"fig": b["fig"]} if b.get("fig") else {}), **({"n": b["n"]} if b.get("n") else {}),
                                   **({"tex": b["tex"]} if b.get("tex") else {})})
        data["figures"] = []
        data["scan"] = True
        data.pop("ocr", None)       # 本文は OCR ではなく、AI の書き起こし（ocr.json があれば check.py が突き合わせる）
        print("manual.json のブロック %d 個を使います（PDF からの文字の取り出しは使わない）" % len(mb))
    data["pdf"] = Path(a.pdf).name          # 名前だけ（手元の場所は残さない。使うのは名前の幹だけ）
    data["pages"] = len(doc)
    run["pages"] = len(doc)
    # 数式の字形の化け（APS 型）：安全に直せるものは、edits.json を当てる前に直す（show.py や outline.md に出る文が、
    # replace を書く相手の文になる）。止めるなら edits.json に "glyph_fix": false
    glyph_on = not (ed is not None and ed.get("glyph_fix") is False)
    aps, fixed, _ = glyphs.apply(data["blocks"], glyph_on and not man.exists())
    data["glyph_aps"] = aps
    (work / "raw.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    warn = list(early)
    if ed is not None:
        warn += apply_edits(data, ed)
    else:
        data["meta"] = {}
    left = glyphs.mark(data["blocks"], aps)       # 直しきれない化けの疑い（edits.json を当てたあとの文で）
    for b in data["blocks"]:
        if b.get("glyph") and b["type"] != "eq":
            b["warn"] = "式"
    if data.get("ocr"):
        for i, page in enumerate(doc, 1):
            ocrmod.widen_eqs(data["blocks"], page.rect.width, page.rect.height, i, set((ed or {}).get("image") or {}))
    if data.get("ocr"):
        # OCR の式・記号の疑い（edits.json を当てたあとの文で。タグで直した所は数えない）。式（eq）は、読みの文が OCR のままか
        fixed_eq = set((ed or {}).get("set") or {}) | set((ed or {}).get("tex") or {})
        for b in data["blocks"]:
            if b["type"] == "eq":
                if b["id"] not in fixed_eq and not b.get("tex"):
                    b["ocr"] = ["式の読み"]
            elif b["type"] != "ref":
                s = ocrmod.suspects(b["html"])
                if s:
                    b["ocr"] = s

    if not a.no_pages:
        for i, page in enumerate(doc, 1):
            p = work / "pages" / ("p%02d.png" % i)
            if not p.exists():
                page.get_pixmap(dpi=PAGE_DPI).save(p)
    bands = None
    if data.get("scan"):     # 帯の画像（スキャンの字を読む用。--no-pages でも、無い帯だけは作る）
        bands = ocrmod.write_bands(doc, work / "pages_hi")
        for b in data["blocks"]:     # ブロックの帯の名前（outline.md の ⚠OCR と show.py が出す。通し読みで、印の無い所も画像と見比べる）
            if not 1 <= b["page"] <= len(doc):
                continue
            pg = doc[b["page"] - 1].rect
            tail = ocrmod.band_of(pg.width, pg.height, b["bbox"])
            if tail:
                b["band"] = "p%02d%s" % (b["page"], tail)

    for old in (work / "figs").glob("*.webp"):
        old.unlink()
    for f in data["figures"]:
        name = "figs/%s.webp" % f["id"]
        size = None
        if f.get("src"):        # 描き直した図（作業フォルダからの場所）
            size = use_image(work / f["src"], work / name)
            if not size:
                print("  ！図 %s の src がありません: %s" % (f["id"], work / f["src"]))
        elif f.get("bbox"):
            size = crop(doc, f["page"], f["bbox"], work / name)
            if not size:
                warn.append("図 %s を切り抜けませんでした（範囲 %s が頁の外か、小さすぎる）" % (f["id"], f["bbox"]))
        if size:
            f["file"], f["w"], f["h"] = name, size[0], size[1]
    for b in data["blocks"]:
        if b["type"] == "eq":
            name = "figs/eq-%s.webp" % b["id"]
            if b.get("tex"):    # 描き直す式
                size = render_tex(b["tex"], work / name)
            else:
                x0, y0, x1, y1 = b["bbox"]
                size = crop(doc, b["page"], [x0 - 3, y0 - 3, x1 + 3, y1 + 3], work / name, dpi=EQ_DPI)
                if not size:
                    warn.append("式 %s を切り抜けませんでした（範囲 %s が頁の外か、小さすぎる）。HTML では式の文のまま出る。"
                                "edits.json の image で範囲を書くか、tex で描き直す" % (b["id"], b["bbox"]))
            if size:
                b["file"], b["w"], b["h"] = name, size[0], size[1]

    (work / "paper.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    write_outline(data, work / "outline.md", bands)

    n = collections.Counter(b["type"] for b in data["blocks"])
    print("頁 %d・ブロック %d（%s）・図 %d" % (
        len(doc), len(data["blocks"]), "、".join("%s %d" % kv for kv in sorted(n.items())), len(data["figures"])))
    nofile = [f["id"] for f in data["figures"] if not f.get("file")]
    if nofile:
        print("  ！範囲を決められなかった図: %s（pages/ の画像を見て edits.json の figures で範囲を書く）" % ", ".join(nofile))
    for w in warn:
        print("  ！" + w)
    if aps and fixed:
        print("数式の字形の化け（APS 型）を直しました：%s（止めるなら edits.json に \"glyph_fix\": false）" % "・".join(
            "%s %d" % kv for kv in sorted(fixed.items())))
    elif aps and not glyph_on:
        print("数式の字形の化け（APS 型）があります。edits.json の \"glyph_fix\": false で、直さずにいます")
    if left:
        print("  ！字形の化けの疑い %d ブロック（頁の画像で確かめ、edits.json の replace で直す。outline.md の ⚠字形）：" % len(left))
        for bid, labels in left.items():
            print("    %s：%s" % (bid, "・".join(labels)))
    if data.get("ocr"):
        n_ocr = sum(1 for b in data["blocks"] if b.get("ocr"))
        print("OCR（%s）で読みました。式・記号の疑いの印（outline.md の ⚠OCR）のあるブロック %d 個：印の所だけを、"
              "書いてある帯の画像（pages_hi/）と見比べて直す（guide.py scan）" % (
                  {"windows": "Windows の OCR", "tesseract": "Tesseract"}[data["ocr"]["engine"]], n_ocr))
    print("一覧: %s" % (work / "outline.md"))


if __name__ == "__main__":
    main()
