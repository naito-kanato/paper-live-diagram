#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作業フォルダ（paper.json・訳・figs/）から、1ファイルで完結する HTML を作る。

使い方:
    python build_html.py 作業フォルダ 出力.html

- 原文と訳を段落ごとに対にして埋め込み、左上のボタンで切り替える（訳すか・何語か・ページの表示の言語は lang.py。
  論文と依頼が同じ言語なら、本文だけ）
- ページの表示が英語のときは、テンプレートとこのスクリプトの表示の文を assets/ui_en.json の対訳に置きかえる
- コメントを HTML に入れておく：ライブで書いたコメント（comments/live.json）があればそれを、無ければ事前のコメント
  （comments/<ID>_ai_precomments.json）。ファイルで開いたページ（読むだけ）は、これを出す（ライブのページは作業フォルダから読む）
- 図は HTML に埋め込む（オフラインで開ける）。本文の「Fig. 2a」「図2a」を押すと図が開く
- コメントを書くのはライブのページ（live_server.py）。書いたコメントは作業フォルダの comments/live.json に保存される
- answers.json（{コメントのID: 答え}）があれば、コメントの下に「AI の答え」として出す
- ライブ（live_server.py で開いたまま答えを足す流れ）で足した答えと図も、answers.json と ans/ にあるので、そのまま全部入る
- --comments 書き出し.json：そのコメントを HTML に入れておく（見本用。開いたブラウザにこの論文のコメントがまだないときだけ出る）
"""
import argparse
import base64
import html
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eta  # noqa: E402
import lang  # noqa: E402
import livelib  # noqa: E402
from livelib import TRANSLATE  # noqa: E402

ALLOWED = "sub|sup|i|b|em|strong|br"
# 図の番号は「2」「S3」のほか、教科書の「3.4」（章.番号）も受ける。図の ID では点を _ にする（fig3_4）
FIG_EN = re.compile(r"((?:Extended\s+Data\s+|Supplementary\s+|Supplemental\s+)?(?:Figs?\.?|Figures?|Tables?))(\s*)(S?\d+(?:\.\d+)?)((?:[a-z](?:[,–-][a-z])*)?(?![A-Za-z]))", re.I)
FIG_JA = re.compile(r"((?:拡張データ|Extended\s+Data\s*|補足|補助)?(?:図|表))(\s*)(S?\d+(?:\.\d+)?)((?:[a-z](?:[,–-][a-z])*)?(?![A-Za-z]))")
REF_HEAD = re.compile(r"^(references?( and notes)?|bibliography|参考文献|文献)$", re.I)
CITE = re.compile(r"<sup>(\d[\d,\s–-]*)</sup>")
BR_CITE = re.compile(r"\[(\d{1,3}(?:\s*[,–-]\s*\d{1,3})*)\]")      # [41]・[39,46]・[1–3]（PRL などの角かっこの引用）


UI_EN = Path(__file__).resolve().parent.parent / "assets" / "ui_en.json"


def ui_table(ui):
    """ページの表示の対訳（日本語の文 → その言語の文）。日本語の表示なら空"""
    if ui == "ja":
        return {}
    return json.loads(UI_EN.read_text(encoding="utf-8"))


def apply_ui(text, table):
    """テンプレートの表示の文を対訳で置きかえる（長いものから。短い語が長い文の中を先に崩さないように）"""
    for k in sorted(table, key=len, reverse=True):
        text = text.replace(k, table[k])
    return text


def clean(s):
    """許したタグ（sub sup i b em strong br）だけを残して、ほかは文字として出す"""
    s = html.escape(s or "", quote=False)
    return re.sub(r"&lt;(/?)(%s)&gt;" % ALLOWED, r"<\1\2>", s)


def plain(s):
    return re.sub(r"</?(?:%s)>" % ALLOWED, "", s or "")


def fig_key(prefix):
    p = prefix.lower()
    kind = "table" if ("table" in p or "表" in p) else "fig"
    pre = "ed" if ("extended" in p or "拡張" in p) else "s" if ("suppl" in p or "補" in p) else ""
    return pre + kind


def linkify(s, fig_ids, own=None, lang="en"):
    def fig(m):
        fid = fig_key(m.group(1)) + m.group(3).lower().replace(".", "_")
        if fid not in fig_ids or fid == own:
            return m.group(0)
        return '<a class="figref" data-fig="%s" href="#%s">%s</a>' % (fid, fig_ids[fid], m.group(0))
    # 訳の中に Fig. 2a のまま残した所も図につなぐ。英語の型を先に当てる
    # （後に当てると、先に作ったリンクの data-fig="fig3" の中にも当たってしまう）
    s = FIG_EN.sub(fig, s)
    if lang == "ja":
        s = FIG_JA.sub(fig, s)
    return s


def cites(s, refs, lang):
    """引用番号の上付き（指数ではないもの）に印を付ける"""
    if not refs:
        return s
    top = max(refs)

    def rep(m):
        before = s[max(0, m.start() - 12):m.start()]
        before = re.sub(r"</?\w+>", "", before)
        ns = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if not ns or max(ns) > top:
            return m.group(0)
        ok = bool(re.search(r"(?:[A-Za-z]{3,}|[.,;:)\]”’\"'%])\s?$", before))
        if lang == "ja" and re.search(r"[^\x00-\x7f]\s?$", before):
            ok = True
        return '<sup class="cite">%s</sup>' % m.group(1) if ok else m.group(0)
    return CITE.sub(rep, s)


def br_cites(s, refs, ref_ids):
    """角かっこの引用番号（[41]・[39,46]・[1–3]）を、参考文献へのリンクにする。押すと文献が小さなウィンドウに出る"""
    if not refs:
        return s
    top = max(refs)

    def rep(m):
        ns = []
        for part in re.split(r"\s*,\s*", m.group(1)):
            r = re.match(r"^(\d+)\s*[–-]\s*(\d+)$", part)
            ns += list(range(int(r.group(1)), int(r.group(2)) + 1)) if r else [int(part)]
        if not ns or min(ns) < 1 or max(ns) > top or ns[0] not in ref_ids:
            return m.group(0)
        return '[<a class="cite" href="#%s">%s</a>]' % (ref_ids[ns[0]], m.group(1))
    return BR_CITE.sub(rep, s)


def data_uri(path):
    b = Path(path).read_bytes()
    ext = Path(path).suffix.lower().lstrip(".")
    mime = {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "gif": "image/gif"}.get(ext, "image/webp")       # gif は、答えに付ける動く図（アニメーション）
    return "data:%s;base64,%s" % (mime, base64.b64encode(b).decode("ascii"))


def png_size(path):
    """PNG の幅と高さ（ファイルの頭から読む。PNG でなければ None）"""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            return [int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")]
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return [int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")]
    except OSError:
        pass
    return None


def answer_figs(work, answers, say=print):
    """答えの図：埋めこむ図（{名前: data URL}）・図の大きさ（{名前: [幅, 高さ]}）・動かせる図の <script> の並び。
    build_html.py（作り直し）と put_copy（取りこむたびの写し）が使う（同じ HTML の欄を、同じ作り方で埋める）"""
    # 答えに付ける図（answers.json の {"text": …, "fig": "ans/xxx.png"}）。同じ図を複数の答えで使っても、埋め込むのは1回
    # 図の大きさ（幅・高さ）も渡す：画像が読みこまれる前から場所を取っておけるので、一覧の位置がずれない
    ans_figs, ans_wh = {}, {}
    for key, val in answers.items():
        name = val.get("fig") if isinstance(val, dict) else None
        if not name or name in ans_figs:
            continue
        f = livelib.ans_file(work, name)      # ans/ の外を指す図は埋めこまない（作業フォルダの外のファイルが HTML に入る）
        if f is None:
            say("  ！答え %s の図は ans/ の外を指すので入れません: %s" % (key, name))
        elif f.exists():
            ans_figs[name] = data_uri(f)
            wh = png_size(f)
            if wh:
                ans_wh[name] = wh
        else:
            say("  ！答え %s の図がありません: %s" % (key, work / name))

    # 動かせる図（answers.json の "js": "ans/名前.js"）。部品（assets/jsfig.js）と、使っている図のスクリプトを入れる。
    # 図ごとに別の <script> にする：1つに文法の誤りがあっても、ほかの図と本体は動く（その図は、止まった図 fig のまま出る）
    js_files = []
    for key, val in answers.items():
        name = val.get("js") if isinstance(val, dict) else None
        if not name or name in js_files:
            continue
        if livelib.ans_file(work, name) is None:
            say("  ！答え %s の動かせる図は ans/ の外を指すので入れません: %s" % (key, name))
        elif (work / name).exists():
            js_files.append(name)
            if not val.get("fig"):      # ライブで、確かめる前に出した図。HTML には出すが、確かめを促す
                say("  ！答え %s の動かせる図は、まだ確かめていません: %s（jsfig_check.py で確かめ、answers_add.py --fig で止まった図を付ける）" % (key, name))
        else:
            say("  ！答え %s の動かせる図がありません: %s（止まった図を出す）" % (key, work / name))
    js_html = ""
    if js_files:
        sc = lambda s: "<script>\n" + s.replace("</", "<\\/") + "\n</script>"
        lib = Path(__file__).resolve().parent.parent / "assets" / "jsfig.js"
        js_html = "\n".join([sc(lib.read_text(encoding="utf-8"))] + [sc((work / n).read_text(encoding="utf-8")) for n in js_files])
    return ans_figs, ans_wh, js_files, js_html


def answer_times(answers, log, fresh_t):
    """答えごとの時刻（ページの ANST。いちばん新しい時刻の答えが「今回の回答」）：答えの記録（answers_log.json）の指紋が
    今の答えと同じなら、その記録の時刻。違う・無い（前の作り直しのあとで足した・直した）なら fresh_t"""
    out = {}
    for k, v in answers.items():
        r = log.get(k) if isinstance(log, dict) else None
        out[k] = r["t"] if isinstance(r, dict) and r.get("t") and r.get("fp") == livelib.ans_fp(v) else fresh_t
    return out


JS_HEAD, JS_TAIL = "<!--jsfig-->", "<!--/jsfig-->"     # 動かせる図の <script> の欄（template.html。put_copy が書きかえる）
JS = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


def _put_const(t, name, obj):
    """HTML の「const 名前=…;」の値を obj にする。欄が無ければ None"""
    i = t.find("\nconst %s=" % name)
    if i < 0:
        return None
    i += len("\nconst %s=" % name)
    try:
        _, j = json.JSONDecoder().raw_decode(t, i)
    except ValueError:
        return None
    return t[:i] + JS(obj) + t[j:]


def put_copy(html, work, doc):
    """HTML の写し（ファイルで開いたページが出すもの）を、正本（作業フォルダ）に合わせる：答え（ANS・FIGS・ANST・FIGWH と
    動かせる図の <script>）と、ライブのコメント（comments/live.json があれば SEED に）。1回の書き換えにまとめる（HTML は図を
    埋めこんだ数 MB のファイルで、同期は書き換えのたびに丸ごと送り直す）。原子的。答えの記録（answers_log.json）は書かない
    （記録は作り直しの区切り。記録より後の答えは、answers.json の時刻で「今回の回答」になる）。
    answers_add.py（ライブのサーバーが動いていないとき：すぐ）と live_server.py（コメントと同じく、少し間を置いて・止めるとき）が呼ぶ。
    前は答えが作り直したときにしか入らず、ファイルで開いたページ（読むだけ・Firefox・Safari のファイルで書ける形）には出なかった。
    戻り値：(書いたか, 前の版の HTML か)。前の版（答えの欄の無い HTML）は、コメントだけ合わせる（答えは作り直すと入る）。
    HTML が読めなければ None。
    answers.json・live.json があるのに読めなければ livelib.Unreadable（書かない）"""
    work = Path(work)
    try:
        t0 = Path(html).read_text(encoding="utf-8")
    except OSError:
        return None
    t = t0
    lv = livelib.load_json(livelib.live_path(work), None)
    if livelib.valid_export(lv, doc):
        seed = [{k: v for k, v in c.items() if k not in ("page", "lost")} for c in lv.get("comments") or [] if isinstance(c, dict) and c.get("id")]
        t = _put_const(t, "SEED", seed) or t
    a, b = t.find(JS_HEAD), t.find(JS_TAIL)
    old = a < 0 or b < a
    if not old:
        ap = work / "answers.json"
        answers = livelib.load_json(ap, {})
        answers = answers if isinstance(answers, dict) else {}
        log = livelib.read_json(work / "answers_log.json", {}) or {}
        logged = [r.get("t") for r in log.values() if isinstance(r, dict) and r.get("t")] if isinstance(log, dict) else []
        fresh_t = max([time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ap.stat().st_mtime))] + logged) if ap.exists() else ""
        figs, wh, _, js_html = answer_figs(work, answers, say=lambda *_: None)
        t = t[:a + len(JS_HEAD)] + js_html + t[b:]
        for name, obj in (("ANS", answers), ("FIGS", figs), ("ANST", answer_times(answers, log, fresh_t)), ("FIGWH", wh)):
            t = _put_const(t, name, obj) or t
    if t != t0:
        livelib.write_atomic(html, t)
    return t != t0, old


def main():
    ap = argparse.ArgumentParser(description="原文・訳・図・コメント機能つきの HTML を作る")
    ap.add_argument("work", help="作業フォルダ（paper.json がある所）")
    ap.add_argument("out", help="出力する HTML")
    ap.add_argument("--refs-in-place", action="store_true",
                    help="参考文献を PDF と同じ場所に置く（既定は、本文と方法の間などに割りこませず、ページの最後に1つにまとめる）")
    ap.add_argument("--comments", metavar="JSON",
                    help="書き出したコメントを HTML に入れておく（見本などで、開いてすぐコメントと答えが見えるように。ブラウザに保存がないときだけ使う）")
    ap.add_argument("--mode", choices=["live", "file"],
                    help="HTML の形：live＝ライブで書き、ファイルで開くと読むだけ（既定）。file＝ファイルで開いても書ける"
                         "（ライブが立たないとき。ふつうは live_server.py --no-live が切り替える）。省略時は前の HTML の形のまま")
    a = ap.parse_args()
    work = Path(a.work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    answers = json.loads((work / "answers.json").read_text(encoding="utf-8")) if (work / "answers.json").exists() else {}
    meta = data.get("meta") or {}
    blocks = data["blocks"]
    figs = {f["id"]: f for f in data["figures"]}
    lp = lang.plan(work, data)
    mono = lp["mono"]     # 論文と依頼が同じ言語：訳を作らず、本文だけを出す（切り替えのボタンも出さない）
    ja = lang.tr_load(work, lp)      # 訳（名前は前の版のまま ja。中身は訳す先の言語）
    src_l, to_l = lp["src"], lp["to"] or lp["src"]
    table = ui_table(lp["ui"])
    T = lambda s: table.get(s, s)        # このスクリプトが出す表示の文
    title = meta.get("title") or next((plain(b["html"]) for b in blocks if b["type"] == "title"), "") or Path(data.get("pdf", "paper")).stem
    doc_id = livelib.doc_id(work)
    cap_of = {b["fig"]: b for b in blocks if b["type"] == "caption" and b.get("fig") in figs}
    # 図の要素の ID は説明文のブロックの ID（コメントはブロックの ID に付く）
    fig_el = {fid: (cap_of[fid]["id"] if fid in cap_of else "f-" + fid) for fid in figs}
    refs, ref_ids = {}, {}
    for b in blocks:
        if b["type"] == "ref" and b.get("n"):
            refs[int(b["n"])] = clean(b["html"])
            ref_ids.setdefault(int(b["n"]), b["id"])
    # 参考文献が [12] の形なら、本文の [12]・[3,5]・[1–3] を文献につなぐ（上付きの引用の論文では、角かっこの数字に触らない）
    bracket = sum(1 for b in blocks if b["type"] == "ref" and plain(b["html"]).lstrip().startswith("[")) > len(refs) / 2 if refs else False

    # 図を置く場所：本文の図・表は、最初に出てくる段落のあと。拡張データなどは、説明文があった場所
    after = {}
    at_caption = set()
    for fid, f in figs.items():
        spot = f.get("after")
        if not spot and re.match(r"^(fig|table|scheme)\d", fid):
            num = re.sub(r"^\D+", "", fid).replace("_", ".")
            word = r"Tables?|表" if fid.startswith("table") else r"Figs?\.?|Figures?|図"
            pat = re.compile(r"(?<!Data )(?<!Supplementary )(?:%s)\s*%s(?![\d.]\d)(?!\d)" % (word, re.escape(num)), re.I)
            for b in blocks:
                if b["type"] in ("p", "abstract") and pat.search(plain(b["html"])):
                    spot = b["id"]
                    break
        if spot and any(b["id"] == spot for b in blocks):
            after.setdefault(spot, []).append(fid)
        else:
            at_caption.add(fid)
    for fid in list(at_caption):
        if fid not in cap_of:           # 説明文のない図は最後へ
            after.setdefault(blocks[-1]["id"], []).append(fid)

    missing = []

    def link(s, b, lang, own):
        s = cites(linkify(s, fig_el, own, lang), refs, lang)
        return br_cites(s, refs, ref_ids) if bracket and b["type"] != "ref" else s

    def pair(b, tag="p", own=None):
        """原文と訳の2つの要素。訳さない種類は原文だけ。訳さない論文は、本文の1つだけ。
        data-l は側の名前（en＝原文の側・ja＝訳の側）、lang は実際の言語（lang.py の説明）"""
        if mono:
            body = link(clean(b["html"]), b, lang.link_lang(src_l), own)
            return '<%s class="t" data-l="ja" lang="%s">%s</%s>' % (tag, src_l, body, tag)
        en = link(clean(b["html"]), b, lang.link_lang(src_l), own)
        if b["type"] not in TRANSLATE:
            return '<%s class="t" data-l="en" lang="%s">%s</%s>' % (tag, src_l, en, tag)
        j = ja.get(b["id"])
        if j is None or not str(j).strip():
            missing.append(b["id"])
            jj = '<%s class="t ja untranslated" data-l="ja" lang="%s">%s</%s>' % (tag, src_l, en, tag)
        else:
            jh = link(clean(j), b, lang.link_lang(to_l), own)
            jj = '<%s class="t ja" data-l="ja" lang="%s">%s</%s>' % (tag, to_l, jh, tag)
        return '<%s class="t en" data-l="en" lang="%s">%s</%s>%s' % (tag, src_l, en, tag, jj)

    TOOLS2 = ('<div class="tools"><button type="button" data-a="peek" title="%s" aria-label="%s">⇄</button>'
              '<button type="button" data-a="add" title="%s" aria-label="%s">＋</button></div>'
              % (T("この段落だけ、原文と訳を並べて見る"), T("原文と訳を並べる"), T("この段落にコメント"), T("この段落にコメント")))
    TOOLS1 = '<div class="tools"><button type="button" data-a="add" title="%s" aria-label="%s">＋</button></div>' % (
        T("ここにコメント"), T("ここにコメント"))
    if mono:
        TOOLS2 = TOOLS1     # 並べて見る相手（訳）がない

    def figure_html(fid):
        f = figs[fid]
        cap = cap_of.get(fid)
        img = ""
        if f.get("file") and (work / f["file"]).exists():
            narrow = " narrow" if f.get("w") and f.get("h") and f["w"] < 1.15 * f["h"] and f["w"] < 900 else ""
            img = '<img src="%s" width="%s" height="%s" alt="%s" loading="lazy">' % (
                data_uri(work / f["file"]), f.get("w", ""), f.get("h", ""), html.escape(f.get("label", fid)))
        else:
            narrow = ""
        body = pair(cap, "p", own=fid) if cap else '<p class="t" data-l="%s" lang="%s">%s</p>' % (
            "ja" if mono else "en", src_l, html.escape(f.get("label", fid)))
        return ('<figure class="blk fig%s" id="%s" data-fig="%s" data-page="%s" data-label="%s">%s<figcaption>%s</figcaption>%s</figure>'
                % (narrow, fig_el[fid], fid, f.get("page", ""), html.escape(f.get("label", fid)), img, body, TOOLS2 if cap else TOOLS1))

    out = []
    toc = []
    ref_blocks = []
    ed_head = False

    def auto_head(hid, en, jp):
        """PDF にはない見出し（まとめた参考文献・拡張データの図の前）。その側の言語で（日本語のほかは英語の名前）"""
        nm = lambda code: jp if code == "ja" else en
        if mono:
            out.append('<h2 class="blk" id="%s"><span class="t" data-l="ja" lang="%s">%s</span></h2>' % (hid, src_l, nm(src_l)))
            toc.append('    <a href="#%s" class="l2">%s</a>' % (hid, nm(src_l)))
            return
        out.append('<h2 class="blk" id="%s"><span class="t en" data-l="en" lang="%s">%s</span><span class="t ja" data-l="ja" lang="%s">%s</span></h2>'
                   % (hid, src_l, nm(src_l), to_l, nm(to_l)))
        toc.append('    <a href="#%s" class="l2"><span class="en" lang="%s">%s</span><span class="ja" lang="%s">%s</span></a>'
                   % (hid, src_l, nm(src_l), to_l, nm(to_l)))

    for b in blocks:
        t = b["type"]
        bid = b["id"]
        if not a.refs_in_place:
            if t == "ref":
                ref_blocks.append(b)
                continue
            if t in ("h2", "h3") and REF_HEAD.match(plain(b["html"]).strip().rstrip(".:")):
                continue
        if t == "caption" and b.get("fig") in at_caption and not ed_head and re.match(r"^(ed|s)", b["fig"]):
            ed_head = True
            if b["fig"].startswith("ed"):
                auto_head("sec-ed", "Extended Data", "拡張データ")
            else:
                auto_head("sec-si", "Supplementary Information", "補足情報")
        attrs = 'id="%s" data-page="%s"' % (bid, b.get("page", ""))
        if t == "title":
            pass
        elif t in ("h2", "h3"):
            out.append('<%s class="blk" %s>%s%s</%s>' % (t, attrs, pair(b, "span"), TOOLS2, t))
            j = ja.get(bid)
            if mono:
                toc.append('    <a href="#%s" class="l%s">%s</a>' % (bid, t[1], html.escape(plain(b["html"]))))
            else:
                toc.append('    <a href="#%s" class="l%s"><span class="en" lang="%s">%s</span><span class="ja" lang="%s">%s</span></a>' % (
                    bid, t[1], src_l, html.escape(plain(b["html"])), to_l if j else src_l,
                    html.escape(plain(j)) if j else html.escape(plain(b["html"]))))
        elif t == "caption":
            if b.get("fig") in at_caption:
                out.append(figure_html(b["fig"]))
        elif t == "eq":
            if b.get("file") and (work / b["file"]).exists():
                out.append('<div class="blk eq" %s><img src="%s" width="%s" height="%s" alt="%s" style="width:%dpx">%s</div>' % (
                    attrs, data_uri(work / b["file"]), b.get("w", ""), b.get("h", ""), html.escape(plain(b["html"])),
                    round(b.get("w", 600) / 260 * 72 * 1.9), TOOLS1))
            else:
                out.append('<div class="blk eq" %s><p class="t" data-l="%s" lang="%s">%s</p>%s</div>' % (
                    attrs, "ja" if mono else "en", src_l, clean(b["html"]), TOOLS1))
        elif t in ("ref", "small"):
            out.append('<div class="blk %s" %s>%s%s</div>' % (t, attrs, pair(b), TOOLS1))
        else:
            cls = "abstract" if t == "abstract" else "p"
            out.append('<div class="blk %s" %s>%s%s</div>' % (cls, attrs, pair(b), TOOLS2))
        for fid in after.get(bid, []):
            out.append(figure_html(fid))
    if ref_blocks:
        auto_head("sec-refs", "References", "参考文献")
        for b in sorted(ref_blocks, key=lambda b: b.get("n") or 10 ** 6):   # 番号順（番号なしは元の順で後ろ）
            out.append('<div class="blk ref" id="%s" data-page="%s">%s%s</div>' % (b["id"], b.get("page", ""), pair(b), TOOLS1))

    # 頭（題・著者・出典）と末尾（出典と断り書き）
    tja = ja.get("title")
    authors = meta.get("authors", "")
    src = " ".join(str(x) for x in [meta.get("journal", ""), meta.get("volume", ""), meta.get("pages", "")] if x).strip()
    if meta.get("year"):
        src = (src + " (%s)" % meta["year"]).strip()
    doi = meta.get("doi", "")
    doi_html = '<a href="https://doi.org/%s" target="_blank" rel="noopener">doi:%s</a>' % (html.escape(doi), html.escape(doi)) if doi else ""
    head = ['<header class="top">', '<p class="eyebrow">%s</p>' % html.escape(src or T("論文"))]
    if tja:
        head.append('<h1><span class="ja" lang="%s">%s</span><span class="en" lang="%s">%s</span></h1>' % (to_l, clean(tja), src_l, clean(title)))
        head.append('<p class="sub"><span class="ja" lang="%s">%s</span><span class="en" lang="%s">%s</span></p>' % (src_l, clean(title), to_l, clean(tja)))
    else:
        head.append('<h1 lang="%s">%s</h1>' % (src_l, clean(title)))
    if authors:
        head.append('<p class="authors">%s</p>' % html.escape(authors))
    head.append('<p class="src">%s</p>' % "　".join(x for x in [html.escape(src), doi_html] if x))
    head.append("</header>")

    lic = meta.get("license", "")
    foot = ['<footer class="end">',
            "<p>%s%s %s</p>" % (T("原文："), html.escape("%s. %s. %s" % (authors, title, src) if authors else "%s. %s" % (title, src)), doi_html)]
    scanned = (work / "manual.json").exists()
    trn = lang.labels(lp)[1]       # 「日本語訳」「French translation」
    if mono:
        if lic:
            foot.append("<p>%s</p>" % (T("原文のライセンス：%s。このページは、原文の文字と図を取り出して並べ直したもの。") % html.escape(lic)))
        else:
            foot.append("<p>%s</p>" % T("このページは、原文の文字と図を取り出して並べ直した、自分の学習のための写し。配布・公開はしない。"))
    elif lic:
        foot.append("<p>%s</p>" % (T("原文のライセンス：%s。このページは、原文の文字と図を取り出して並べ直し、%s（AI による翻訳。著者・出版社の確認は受けていない）を加えたもの。")
                                   % (html.escape(lic), trn)))
    else:
        foot.append("<p>%s</p>" % (T("このページは、原文の文字と図を取り出して並べ直し、%s（AI による翻訳）を加えた、自分の学習のための写し。配布・公開はしない。") % trn))
    if scanned:
        foot.append("<p>%s</p>" % T("本文は、スキャンした頁の画像を AI が読んで起こしたもの。読み違いが残りうるので、数字・記号・式は元の頁で確かめる。"))
    elif data.get("ocr"):
        foot.append("<p>%s</p>" % T("本文は、スキャンした頁を OCR で読んだもの（式・記号の疑いの所は、頁の画像と見比べて直した）。読み違いが残りうるので、数字・記号・式は元の頁で確かめる。"))
    if not mono:
        foot.append("<p>%s</p>" % T("訳に疑問がある所は原文に切り替えて確かめる（段落の右の ⇄ で、その段落だけ並べて見られる）。"))
    foot.append("</footer>")

    ans_figs, ans_wh, js_files, js_html = answer_figs(work, answers)

    # 答えの記録（answers_log.json。答えの時刻の正本はここだけ）：答えごとに、どの作り直しで入ったか（fp＝その時の答えの指紋、
    # t＝その作り直しの時刻）。前の作り直しのあとで増えた・文が変わった答えに、今の時刻を付ける。
    # HTML の「今回の回答」はいちばん新しい時刻の答え、ライブ（live_server.py）は fp が今の答えと違う答えを「今回」にする。
    # 記録が無いのは、答えの入った作り直しがまだ一度も無いとき（答えがあれば、作り直しは必ず記録を書く）なので、
    # いまある答えは全部、前の作り直しのあとに足したもの＝今回の回答。
    # （前は、記録が無いと answers_add.json に残った最後の1回の分だけを今回とし、ライブで1件ずつ取りこんだ残りを
    #   「前からあるもの」にしていた。下書きは取りこむたびに書きかわるので、時刻の元にしない）
    log_path = work / "answers_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    ans_t = answer_times(answers, log, time.strftime("%Y-%m-%dT%H:%M:%S"))
    new_log = {k: {"fp": livelib.ans_fp(v), "t": ans_t[k]} for k, v in answers.items()}
    if new_log != log and answers:
        log_path.write_text(json.dumps(new_log, ensure_ascii=False, indent=1), encoding="utf-8")

    seed = []
    seed_path = Path(a.comments) if a.comments else livelib.ai_export_path(work, doc_id)
    if not a.comments:      # ライブで書いたコメント（まだ答えていない分も）を先に。読めなければ言って、事前のコメントだけを入れる
        try:
            lv = livelib.load_json(livelib.live_path(work))
            if livelib.valid_export(lv, doc_id):
                seed_path = livelib.live_path(work)
        except livelib.Unreadable as e:
            print("  ！ライブのコメントが読めない：%s。HTML には事前のコメントだけを入れた（直したら作り直す）" % e)
    if a.comments or seed_path.exists():
        d = json.loads(seed_path.read_text(encoding="utf-8"))
        if d.get("doc") and d["doc"] != doc_id:
            print("  ！--comments の書き出しは別の論文のもの（%s）。入れません" % d["doc"])
        else:
            seed = [{k: v for k, v in c.items() if k != "page"} for c in d.get("comments") or [] if c.get("id")]
    tpl = apply_ui((Path(__file__).resolve().parent.parent / "assets" / "template.html").read_text(encoding="utf-8"), table)
    outp0 = Path(a.out)
    mode = {"live": "", "file": livelib.FILE_MODE}[a.mode] if a.mode else livelib.page_mode(outp0)
    try:
        store_rel = Path(os.path.relpath(work.resolve(), outp0.resolve().parent)).as_posix()
    except ValueError:      # 別のドライブ
        store_rel = work.name
    lab = lang.labels(lp)
    page_title = (plain(tja) + " — " if tja else "") + plain(title)
    js = JS
    rep = {
        "%%TITLE%%": html.escape(page_title),
        "%%SHORT%%": html.escape(meta.get("nav_title") or (plain(tja) if tja else plain(title))),
        "%%SOURCE_SHORT%%": html.escape(src),
        "%%TOC%%": "\n".join(toc),
        "%%BODY%%": "\n".join(head + out + foot),
        "%%ROOTATTR%%": ' data-mono="1"' if mono else "",
        "%%UILANG%%": lp["ui"],
        "%%LAB_SRC%%": html.escape(lab[0]),
        "%%LAB_TR%%": html.escape(lab[1]),
        # built：ライブで、これより新しい図だけを読みに行く。key：ブラウザのコメントの保存の鍵（言語ごと）。work：作業フォルダの印
        # （ライブのサーバーが、自分のページかを照らす。livelib.page_key・work_id）
        # store：作業フォルダの場所（HTML からの相対。ファイルで書ける形が、選ぶフォルダとして示す）。mode：HTML の形（livelib.page_mode）
        "%%DOC%%": js({"id": doc_id, "title": plain(title), "mono": mono, "lab": list(lab), "built": int(time.time()),
                       "key": livelib.page_key(work), "work": livelib.work_id(work), "store": store_rel, "mode": mode,
                       "dl": livelib.make_dl_base(doc_id, livelib.work_id(work))}),
        "%%ANSWERS%%": js(answers),
        "%%FIGS%%": js(ans_figs),
        "%%ANST%%": js(ans_t),
        "%%FIGWH%%": js(ans_wh),
        "%%JSFIG%%": js_html,
        "%%REFS%%": js({str(k): v for k, v in refs.items()}),
        "%%SEED%%": js(seed),
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    outp = Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(tpl, encoding="utf-8")
    eta.mark_build(work, mono)     # 終わりの目安の記録：最初の1回が、訳（訳さなければ見直し）の終わり
    nai = sum(1 for c in seed if livelib.is_ai(c))
    if mono:
        print("書き出し: %s（%.1f MB・ブロック %d・図 %d・論文と依頼が同じ言語なので訳なし%s%s）" % (
            outp, outp.stat().st_size / 1e6, len(blocks), len(figs), "・動かせる図 %d" % len(js_files) if js_files else "",
            "・事前のコメント %d" % nai if nai else ""))
        return
    need = [b["id"] for b in blocks if b["type"] in TRANSLATE]
    print("書き出し: %s（%.1f MB・ブロック %d・図 %d・訳 %d/%d%s）" % (
        outp, outp.stat().st_size / 1e6, len(blocks), len(figs), len(need) - len(missing), len(need),
        "・事前のコメント %d" % nai if nai else ""))
    if missing:
        print("  ！訳がないブロック %d 個（原文のまま出している）: %s%s" % (
            len(missing), ", ".join(missing[:12]), " …" if len(missing) > 12 else ""))


if __name__ == "__main__":
    main()
