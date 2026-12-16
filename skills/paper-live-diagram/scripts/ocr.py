#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""スキャンの PDF（文字の層がない）を OCR で読む部品。extract.py・check.py が使う（単独では走らせない）。

- どの OCR で読むか（engine）：Tesseract があればそれ（PyMuPDF の OCR。extract.py の page_frags）。
  なければ、Windows に最初から入っている OCR（Windows.Media.Ocr。winocr.ps1 を Windows PowerShell 5.1 から呼ぶ）。
  どちらも、同じ画像なら毎回同じ文と座標を返す。Windows 以外で Tesseract も無ければ、理由を言って止まる
- 見開き（横長の頁）は、左右の頁に分けて読む（左右の頁の同じ高さの行が、1行につながらないように）
- Windows の OCR の行を、取り出しの切れ端（extract.py の page_frags と同じ形）にする。そのあとの段組み・段落・図の説明文の
  見分けは、文字の層のある PDF と同じ extract.py の流れ（定義を2つにしない）
- 読んだ結果は W/ocr.json に残す（PDF・言語・解像度が同じなら読み直さない）。check.py が、AI の書き起こし（manual.json）と
  突き合わせる相手にもなる
- 式・記号の疑いの所（suspects）：OCR が読み違えやすい所（式・添字・ギリシャ文字・それに似たかな）。AI は、この印の所だけを
  帯の画像（pages_hi）と見比べて直す
- 帯の画像（W/pages_hi/）：頁（見開きは左右の頁）を縦に3つの帯に分け、決まった解像度で書き出す（AI が印の所を読む用）
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

# ---- 数の線。どれも 2026-12 に、教科書の見開きのスキャン2頁と、tests/ の合成の頁で決めたもの（測った数は CHANGELOG）。
# 変えるときは tests/test_ocr.py と、手元のスキャンでの一致（check.py の OCR の突き合わせ）を見る。
OCR_DPI = 300        # OCR に渡す頁の画像。Tesseract の流れ（page_frags）と同じ値
HI_DPI = 260         # 帯の画像。見開きのスキャンの添字・記号が読める解像度（100 dpi の pages/ では読み違えた）
HI_BANDS = 3         # 頁を縦に分ける数
HI_OVERLAP = 0.04    # 帯の上下の重なり（頁の高さの 4%）。帯の境の行が、どちらかの帯に丸ごと入るように
SPREAD = 1.15        # 幅が高さの 1.15 倍を超える頁は見開き（左右の頁に分ける）。A4・B5 の縦の頁は 0.7 ほど、見開きは 1.4 ほど
WORD_GAP = 1.5       # 1行の中で、語と語の間が字の高さの 1.5 倍より空いたら、別の切れ端にする（段の境・式の番号）
BLOCK_GAP = 0.9      # 行と行の間が字の高さの 0.9 倍以内なら、同じブロック（説明文の見分けと段抜きの見分けに使う）
SIZE_SNAP = 0.08     # 字の大きさが、多い大きさの ±8% 以内なら、その大きさにそろえる（OCR の枠の揺れで本文が「小さい字」に分かれない）。
                     # 教科書の頁で、本文の行の漢字の高さは ±4% に入り、図の説明文（本文の 82% ほど）とは分かれた
SPACE_GAP = 0.2      # ラテン文字・数字の語と語の間が字の高さの 0.2 倍より狭ければ、空白を入れずにつなぐ（「8.」「11」→「8.11」）
KANA_SNAP = 0.75     # 漢字の無い行（「となる．」など）は、かなの高さが本文の 75% 以上なら本文の大きさにそろえる（かなは漢字より低い）
FORMAT = 1           # ocr.json の形の版。変えたら上げる（古い ocr.json を使わずに読み直す）

# 日本語・中国語の字（全角の記号を含む）。extract.py も、行のつなぎ目の空白の扱いにこれを使う
CJK_RE = re.compile(r"[　-ヿ一-鿿＀-￯]")
TO_WINDOWS = {"jpn": "ja", "ja": "ja", "eng": "en-US", "en": "en-US"}
PS1 = Path(__file__).resolve().parent / "winocr.ps1"


class OcrError(Exception):
    """OCR を動かせない（理由は読む人への文）"""


# ---------------------------------------------------------------- 頁を読む単位
def parts(w, h):
    """頁を読む単位に分ける → [(印, (x0, y0, x1, y1))]（pt）。見開きは左右の頁（印 L・R）、ほかは頁まるごと（印 ""）。
    限界：見開きの境は頁のまん中とみなす（綴じ目が大きく片寄ったスキャンは、境の近くの字が反対の頁に入りうる）"""
    if w > SPREAD * h:
        return [("L", (0.0, 0.0, w / 2, h)), ("R", (w / 2, 0.0, w, h))]
    return [("", (0.0, 0.0, w, h))]


def bands(w, h):
    """帯の画像の範囲 → [(名前の後ろ, (x0, y0, x1, y1))]。名前は「L_2」「_1」のように、頁の印と帯の番号"""
    out = []
    for side, (x0, y0, x1, y1) in parts(w, h):
        step = (y1 - y0) / HI_BANDS
        ov = HI_OVERLAP * (y1 - y0)
        for k in range(HI_BANDS):
            out.append(("%s_%d" % (side, k + 1), (x0, max(y0, y0 + k * step - ov), x1, min(y1, y0 + (k + 1) * step + ov))))
    return out


def band_of(w, h, bbox):
    """ブロックの範囲（pt）の中心が入る帯の名前の後ろ。範囲の無いブロックは None"""
    if not bbox or bbox[2] <= bbox[0]:
        return None
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    for side, (x0, y0, x1, y1) in parts(w, h):
        if x0 <= cx <= x1:
            k = min(HI_BANDS - 1, max(0, int((cy - y0) / ((y1 - y0) / HI_BANDS))))
            return "%s_%d" % (side, k + 1)
    return None


def write_bands(doc, folder):
    """W/pages_hi/ に帯の画像を書く（あれば作り直さない）→ [(ファイル名, 頁, 範囲)]"""
    import fitz
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for pno, page in enumerate(doc, 1):
        W, H = page.rect.width, page.rect.height
        for tail, r in bands(W, H):
            name = "p%02d%s.png" % (pno, tail)
            p = folder / name
            if not p.exists():
                page.get_pixmap(dpi=HI_DPI, clip=fitz.Rect(*r), alpha=False).save(str(p))
            rows.append((name, pno, [round(v, 1) for v in r]))
    return rows


# ---------------------------------------------------------------- 行の文字
def join_words(words):
    """語をつなぐ（左から右の順に並んだ語）。日本語の字のまわりには空白を入れない（Windows の OCR は日本語の字ごとに
    空白を入れて返す）。ラテン文字・数字どうしの間は、間が空いていれば空白1つ（座標の無い語は、いつも空白）"""
    out = ""
    prev = None
    h = _size(words) if all("x0" in w for w in words if w.get("t")) and words else 0
    for w in words:
        t = w["t"]
        if not t:
            continue
        if out and not (CJK_RE.match(out[-1]) or CJK_RE.match(t[0])):
            if not (h and prev is not None and w["x0"] - prev["x1"] < SPACE_GAP * h):
                out += " "
        out += t
        prev = w
    return out


KANJI_RE = re.compile(r"[一-鿿]")


def _size(words):
    """字の高さ（pt）：漢字があれば漢字の高さのまん中の値（漢字の枠は高さがそろう。かなは字ごとに低い）、
    なければ日本語の字の高さのいちばん大きい値、どちらも無ければ行の高さ"""
    ws = [w for w in words if w.get("t")]
    kan = sorted(w["y1"] - w["y0"] for w in ws if KANJI_RE.match(w["t"][:1]))
    if kan:
        return kan[len(kan) // 2]
    cjk = [w["y1"] - w["y0"] for w in ws if CJK_RE.match(w["t"][:1])]
    if cjk:
        return max(cjk)
    return max(w["y1"] for w in ws) - min(w["y0"] for w in ws)


def _pieces(words):
    """1行の語を、大きく空いた所で切る（左右の段の行が1行につながったとき・式と式の番号）"""
    words = sorted(words, key=lambda w: w["x0"])
    h = _size(words)
    out = [[words[0]]]
    for w in words[1:]:
        if w["x0"] - out[-1][-1]["x1"] > WORD_GAP * h:
            out.append([w])
        else:
            out[-1].append(w)
    return out


def frags(lines):
    """ocr.json の1頁の行 → extract.py の切れ端（page_frags と同じ形）。字の大きさは snap_sizes でそろえる前の値。
    書式（太字・斜体・上付き）は OCR から分からないので付けない。ブロックの番号は assign_blocks で付ける"""
    out = []
    for ln in lines:
        ws = [w for w in ln["words"] if w["t"].strip()]
        if not ws:
            continue
        for piece in _pieces(ws):
            text = join_words(piece)
            x0, y0 = min(w["x0"] for w in piece), min(w["y0"] for w in piece)
            x1, y1 = max(w["x1"] for w in piece), max(w["y1"] for w in piece)
            size = round(_size(piece), 1)
            span = {"t": text, "size": size, "font": "", "bold": False, "ital": False, "sup": False,
                    "x0": x0, "x1": x1, "y0": y0, "y1": y1, "by": y1}
            out.append({"spans": [span], "text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                        "size": size, "by": y1, "rot": False, "side": ln.get("side", ""),
                        "bx0": x0, "bx1": x1, "by0": y0, "by1": y1, "block": 0})
    assign_blocks(out)
    return out


def assign_blocks(fr):
    """近い行をブロックにまとめる（同じ頁の側・上下の間が字の高さの BLOCK_GAP 倍以内・横が重なる・字の大きさが近い）。
    extract.py は、ブロックの範囲で段抜きを、ブロックの先頭の行かどうかで図の説明文の始まりを見分ける"""
    blocks = []
    for f in sorted(fr, key=lambda f: (f["side"], f["y0"], f["x0"])):
        hit = None
        for b in reversed(blocks[-8:]):
            if b["side"] != f["side"] or abs(b["size"] - f["size"]) > 0.15 * max(b["size"], f["size"]):
                continue
            same_line = min(f["y1"], b["ly1"]) - max(f["y0"], b["ly0"]) > 0.5 * min(f["y1"] - f["y0"], b["ly1"] - b["ly0"])
            if same_line:
                if f["x0"] - b["x1"] <= WORD_GAP * f["size"] and b["x0"] - f["x1"] <= WORD_GAP * f["size"]:
                    hit = b
                    break
                continue
            if 0 <= f["y0"] - b["y1"] + 0.3 * f["size"] and f["y0"] - b["y1"] <= BLOCK_GAP * f["size"] \
                    and min(f["x1"], b["x1"]) - max(f["x0"], b["x0"]) > 0:
                hit = b
                break
        if hit is None:
            hit = {"side": f["side"], "size": f["size"], "x0": f["x0"], "x1": f["x1"], "y0": f["y0"], "y1": f["y1"],
                   "members": []}
            blocks.append(hit)
        hit["members"].append(f)
        hit["x0"], hit["x1"] = min(hit["x0"], f["x0"]), max(hit["x1"], f["x1"])
        hit["y0"], hit["y1"] = min(hit["y0"], f["y0"]), max(hit["y1"], f["y1"])
        hit["ly0"], hit["ly1"] = f["y0"], f["y1"]
    for n, b in enumerate(blocks):
        for f in b["members"]:
            f["block"] = n
            f["bx0"], f["bx1"], f["by0"], f["by1"] = b["x0"], b["x1"], b["y0"], b["y1"]


def snap_sizes(all_frags):
    """字の大きさを、いちばん多い大きさ（字数で数える）の ±SIZE_SNAP 以内ならそろえる（漢字の無い日本語の行は KANA_SNAP から上）。
    太字は OCR から分からないので、見出しは AI が outline.md で見て type で直す"""
    if not all_frags:
        return
    by = {}
    for f in all_frags:
        by[f["size"]] = by.get(f["size"], 0) + len(f["text"].strip())
    best = max(by, key=lambda c: sum(v for k, v in by.items() if abs(k - c) <= SIZE_SNAP * c))
    for f in all_frags:
        kana = CJK_RE.search(f["text"]) and not KANJI_RE.search(f["text"])
        if abs(f["size"] - best) <= SIZE_SNAP * best or (kana and KANA_SNAP * best <= f["size"] <= best):
            f["size"] = best
            for s in f["spans"]:
                s["size"] = best


# ---------------------------------------------------------------- どの OCR で読むか
def tesseract_ok():
    if not (os.environ.get("TESSDATA_PREFIX") or shutil.which("tesseract")):
        return False        # PyMuPDF に探させると、見つからないときに読めない出力の例外を出すことがある
    try:
        import fitz
        fitz.get_tessdata()
        return True
    except Exception:       # 見つからないときの例外の型は、PyMuPDF の版で違う
        return False


def powershell():
    """Windows PowerShell 5.1（WinRT の型を読めるのはこちら。pwsh 7 では読めない）"""
    if sys.platform != "win32":
        return None
    return shutil.which("powershell.exe") or shutil.which("powershell")


def windows_lang(lang):
    first = (lang or "jpn").split("+")[0]
    return TO_WINDOWS.get(first, first)


def windows_ok(lang):
    """(使えるか, 理由)。Windows の OCR の、その言語の読み手を作れるか"""
    ps = powershell()
    if not ps:
        return False, "Windows ではない（Windows の OCR は Windows だけ）"
    try:
        r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PS1),
                            "-Check", "-Lang", windows_lang(lang)], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, "PowerShell を動かせない: %s" % e
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:300]
    return True, ""


def choose(engine, lang):
    """engine：auto・tesseract・windows → 使う方の名前。使えなければ OcrError"""
    if engine in ("auto", "tesseract") and tesseract_ok():
        return "tesseract"
    if engine == "tesseract":
        raise OcrError("Tesseract が見つかりません（入れるか、--ocr-engine auto で Windows の OCR を使う）")
    ok, why = windows_ok(lang)
    if ok:
        return "windows"
    raise OcrError("Tesseract が見つからず、Windows の OCR も使えません（%s）" % why)


# ---------------------------------------------------------------- Windows の OCR で読む・ocr.json
def pdf_hash(pdf):
    return hashlib.sha256(Path(pdf).read_bytes()).hexdigest()


def cached(work, pdf, engine, lang):
    """W/ocr.json が、同じ PDF・OCR・言語・解像度・形で読んだものなら、その中身"""
    p = Path(work) / "ocr.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    want = {"format": FORMAT, "engine": engine, "lang": lang, "dpi": OCR_DPI, "pdf": pdf_hash(pdf)}
    if all(d.get(k) == v for k, v in want.items()):
        return d
    return None


def save(work, pdf, engine, lang, pages):
    d = {"format": FORMAT, "engine": engine, "lang": lang, "dpi": OCR_DPI, "pdf": pdf_hash(pdf), "pages": pages}
    (Path(work) / "ocr.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def lines_from_result(res, clip, side, dpi=OCR_DPI):
    """winocr.ps1 の1枚の結果（画像の px）→ 頁の行（pt）。PowerShell は要素1つの配列を配列でなく書くことがあるので、両方を受ける"""
    k = 72.0 / dpi
    out = []
    lines = res.get("lines") or []
    if isinstance(lines, dict):
        lines = [lines]
    for ln in lines:
        ws = ln.get("words") or []
        if isinstance(ws, dict):
            ws = [ws]
        words = [{"t": w["t"], "x0": round(clip[0] + w["x"] * k, 2), "y0": round(clip[1] + w["y"] * k, 2),
                  "x1": round(clip[0] + (w["x"] + w["w"]) * k, 2), "y1": round(clip[1] + (w["y"] + w["h"]) * k, 2)}
                 for w in ws if str(w.get("t", "")).strip()]
        if words:
            out.append({"side": side, "text": join_words(sorted(words, key=lambda w: w["x0"])), "words": words})
    return out


def read_windows(doc, pdf, lang, work):
    """全部の頁を Windows の OCR で読む → ocr.json の中身。頁の画像は作業フォルダの一時のフォルダに書き、読んだら消す"""
    import fitz
    tmp = Path(work) / "_ocr_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    clips = {}
    try:
        for pno, page in enumerate(doc, 1):
            W, H = page.rect.width, page.rect.height
            for side, r in parts(W, H):
                name = "p%03d%s" % (pno, side or "_")
                page.get_pixmap(dpi=OCR_DPI, clip=fitz.Rect(*r), alpha=False).save(str(tmp / (name + ".png")))
                clips[name] = (pno, side, r)
        ps = powershell()
        try:
            r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PS1),
                                "-ImgDir", str(tmp), "-OutDir", str(tmp), "-Lang", windows_lang(lang)],
                               capture_output=True, timeout=120 + 30 * len(clips))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise OcrError("Windows の OCR が終わりませんでした: %s" % e)
        if r.returncode != 0:
            raise OcrError("Windows の OCR が止まりました: %s" % (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:300])
        pages = [{"page": pno, "w": round(p.rect.width, 2), "h": round(p.rect.height, 2), "lines": []}
                 for pno, p in enumerate(doc, 1)]
        for name in sorted(clips):
            pno, side, clip = clips[name]
            jp = tmp / (name + ".json")
            if not jp.exists():
                raise OcrError("Windows の OCR の結果がありません: %s" % jp.name)
            res = json.loads(jp.read_text(encoding="utf-8-sig"))
            pages[pno - 1]["lines"].extend(lines_from_result(res, clip, side))
        return pages
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def read(doc, pdf, lang, work, engine="auto"):
    """--ocr の入口 → (使った OCR の名前, ocr.json の中身か None)。Tesseract のときは None（extract.py の page_frags が読む）。
    ocr.json が同じ条件で読んだものなら、OCR を動かさずにそれを使う（Windows 以外でも、同じ結果を作り直せる）"""
    if engine in ("auto", "windows"):
        d = cached(work, pdf, "windows", lang)
        if d is not None and not (engine == "auto" and tesseract_ok()):
            return "windows", d
    name = choose(engine, lang)
    if name == "tesseract":
        return "tesseract", None
    return "windows", save(work, pdf, "windows", lang, read_windows(doc, pdf, lang, work))


def widen_eqs(blocks, w, h, page, keep=()):
    """OCR で読んだ頁の式（eq）の切り抜きの範囲を、段の幅いっぱいに広げ、上下を字の高さの 0.3 倍ずつ広げる。
    OCR は式の一部（式の番号だけなど）しか読めないことが多く、読めた字の範囲で切り抜くと式が欠けるため。
    keep：edits.json の image で範囲を書いたブロック（広げない）"""
    for b in blocks:
        if b["page"] != page or b["type"] != "eq" or b.get("tex") or b["id"] in keep or not b.get("bbox"):
            continue
        cx = (b["bbox"][0] + b["bbox"][2]) / 2
        part = next((r for _, r in parts(w, h) if r[0] <= cx <= r[2]), None)
        if part is None:
            continue
        body = [o["bbox"] for o in blocks if o["page"] == page and o["type"] == "p" and o.get("bbox")
                and part[0] <= (o["bbox"][0] + o["bbox"][2]) / 2 <= part[2]]
        x0 = min([bb[0] for bb in body] + [b["bbox"][0]])
        x1 = max([bb[2] for bb in body] + [b["bbox"][2]])
        pad = 0.3 * max(1.0, b.get("size") or 0)
        b["bbox"] = [round(x0, 1), round(max(part[1], b["bbox"][1] - pad), 1), round(x1, 1), round(min(part[3], b["bbox"][3] + pad), 1)]


# ---------------------------------------------------------------- 読む順の文（突き合わせ用）
def norm(s):
    """突き合わせ用：タグ・空白を落とし、全角と半角をそろえる"""
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def page_text(page):
    """ocr.json の1頁 → 読む順の文（頁の側ごとに、上から下・同じ高さは左から右）"""
    out = []
    for side in sorted({ln.get("side", "") for ln in page["lines"]}):
        L = []
        for ln in page["lines"]:
            if ln.get("side", "") != side:
                continue
            ws = ln["words"]
            y0, y1 = min(w["y0"] for w in ws), max(w["y1"] for w in ws)
            L.append(((y0 + y1) / 2, min(w["x0"] for w in ws), y1 - y0, join_words(sorted(ws, key=lambda w: w["x0"]))))
        L.sort()
        rows = []
        for item in L:
            if rows and abs(item[0] - rows[-1][0][0]) < 0.5 * max(item[2], rows[-1][0][2]):
                rows[-1].append(item)
            else:
                rows.append([item])
        out.append("".join(x[3] for r in rows for x in sorted(r, key=lambda z: z[1])))
    return norm("".join(out))


def semiglobal(p, t):
    """p を t のどこかに当てたときの、いちばん小さい編集距離（p の外の t は数えない。並べ方のずれを除くため、ブロックごとに当てる）"""
    import numpy as np
    if not p:
        return 0
    n = len(t)
    T = np.frombuffer(t.encode("utf-32-le"), dtype=np.uint32) if t else np.zeros(0, dtype=np.uint32)
    prev = np.zeros(n + 1, dtype=np.int64)
    idx = np.arange(n + 1, dtype=np.int64)
    for i, ch in enumerate(p, 1):
        c = (T != ord(ch)).astype(np.int64)
        E = np.empty(n + 1, dtype=np.int64)
        E[0] = i
        E[1:] = np.minimum(prev[:-1] + c, prev[1:] + 1)
        prev = np.minimum.accumulate(E - idx) + idx
    return int(prev.min())


def ocr_texts(d):
    """ocr.json の中身 → {頁: 読む順の文}。取り出しの流れで並べたブロック（"blocks"。extract.py が書く）があればその順、
    なければ頁ごとに上から下へ並べた行（page_text）"""
    if d.get("blocks"):
        out = {}
        for b in d["blocks"]:
            out[b["page"]] = out.get(b["page"], "") + norm(b.get("html", ""))
        return out
    return {p["page"]: page_text(p) for p in d.get("pages") or []}


def compare(blocks, texts, types=("title", "h2", "h3", "abstract", "p", "caption", "small")):
    """ブロックごとに、その頁と次の頁の OCR の文（ocr_texts）に当てた一致 → [(ID, 頁, 字数, 編集距離)]（式・参考文献は除く）。
    ブロックごとに頁の中のどこにでも当てるので、ブロックの並べ方のずれは数えない"""
    out = []
    for b in blocks:
        if b.get("type") not in types:
            continue
        s = norm(b.get("html", ""))
        if not s:
            continue
        t = texts.get(b.get("page"), "") + texts.get(b.get("page", 0) + 1, "")
        if not t:
            continue
        out.append((b["id"], b.get("page"), len(s), semiglobal(s, t)))
    return out


# ---------------------------------------------------------------- 式・記号の疑い（AI が頁の画像と見比べる所）
KANA_RE = re.compile(r"[ぁ-ゖァ-ヺ]")
TAGGED_RE = re.compile(r"<(sub|sup|i|b)>.*?</\1>", re.S)
# 字の並び（日本語の字・空白以外。全角の演算の記号は含める）
RUN_RE = re.compile(r"(?:[^\s\x00　-ヿ一-鿿＀-￯]|[＝＋－／＜＞])+")
OPS_RE = re.compile(r"[=+/^<>±×·∂∫√∑∏∞∝≃≈≒≡≤≥＝＋／＜＞]|[−–][0-9A-Za-z]|[A-Za-z0-9][−–-][0-9]")
GREEK_RE = re.compile(r"[Ͱ-Ͽ]")
LETTER_DIGIT_RE = re.compile(r"[A-Za-z][0-9]|[0-9][A-Za-z]")
LONE_LETTER_RE = re.compile(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])")
# 式の文字に似たかな：前後にカタカナの無い、1字だけのカタカナ（ν→レ・η→ク など）、カタカナの後ろでない「ー」（−の読み違い）、
# 数字・ラテン文字に挟まれた「一」（−の読み違い）
KANA_LIKE_RE = re.compile(r"(?<![ァ-ヺー])[ァ-ヵヷ-ヺ](?![ァ-ヺー])|(?<![ァ-ヺ])ー|(?<=[0-9A-Za-z)])一|一(?=[0-9])")


def suspects(html):
    """式・記号の読み違いの疑いの所の一覧（そのブロックの文の切れ端）。タグ（<i> <sub> <sup> <b>）で直した所は数えない。
    日本語の文（かなを含む）では、ラテン文字の1字・大文字1字＋小文字1字（Tc・Is など。添字が落ちた変数）も疑う
    （数のすぐ後ろの1字は単位とみなして疑わない）。
    印は確かめる所の目印で、全部を直す義務ではない（正しく読めていれば、そのままでよい）"""
    text = TAGGED_RE.sub("\x00", html or "")
    ja = bool(KANA_RE.search(text))
    out = []
    for m in RUN_RE.finditer(text):
        run = m.group(0).strip(".,;:()[]'\"")
        if not run or run.isdigit():
            continue
        hit = OPS_RE.search(run) or GREEK_RE.search(run) or LETTER_DIGIT_RE.search(run)
        unit = re.search(r"[0-9\x00]\s*$", text[:m.start()])      # 数のすぐ後ろの1字（W・K・s）は単位
        if not hit and not unit:
            if ja:
                hit = LONE_LETTER_RE.search(run) or re.fullmatch(r"[A-Z][a-z]", run)
            else:
                hit = re.fullmatch(r"(?![aAI]$)[A-Za-z]", run)
        if hit and run not in out:
            out.append(run)
    if ja:
        plain = text.replace("\x00", "")
        for m in KANA_LIKE_RE.finditer(plain):
            ctx = plain[max(0, m.start() - 2):m.end() + 2]
            if ctx not in out:
                out.append(ctx)
    return out
