# -*- coding: utf-8 -*-
"""スキャンの PDF の OCR（scripts/ocr.py・extract.py --ocr）と、直す前後の差・段落の切れ目の印（check.py・extract.py）。

OCR の並べ方・左右の頁の分け方・空白の扱いは、OCR の出力（ocr.json）を固定した入力で確かめる（どの OS でも動く）。
Windows の OCR を本当に呼ぶテストは、Windows で、その言語の OCR があるときだけ動き、ほかでは飛ぶ。
スキャンの頁は合成（PyMuPDF で描いた頁を画像にする）。実際の本の頁は使わない。
"""
import hashlib
import json
import sys

import fitz
import pytest

from conftest import SCRIPTS, SKILL, run, write_json

sys.path.insert(0, str(SCRIPTS))
import ocr  # noqa: E402
import extract  # noqa: E402

SW, SH = 842, 595        # 見開きの頁（横長）


# ---------------------------------------------------------------- 部品
def test_join_words_drops_spaces_around_japanese():
    """日本語の字のまわりの空白は落とし、ラテン文字・数字どうしは空白でつなぐ（間が空いていれば）"""
    ws = [{"t": "振", "x0": 0, "x1": 9, "y0": 0, "y1": 9}, {"t": "子", "x0": 10, "x1": 19, "y0": 0, "y1": 9},
          {"t": "LED", "x0": 22, "x1": 40, "y0": 0, "y1": 9}, {"t": "を", "x0": 42, "x1": 50, "y0": 1, "y1": 9},
          {"t": "1", "x0": 60, "x1": 64, "y0": 0, "y1": 9}, {"t": "Hz", "x0": 67, "x1": 77, "y0": 0, "y1": 9},
          {"t": "8.", "x0": 90, "x1": 97, "y0": 0, "y1": 9}, {"t": "11", "x0": 97.5, "x1": 105, "y0": 0, "y1": 9}]
    assert ocr.join_words(ws) == "振子LEDを1 Hz 8.11"
    assert ocr.join_words([{"t": "a"}, {"t": "b"}]) == "a b"        # 座標の無い語は、いつも空白


def test_parts_split_spread_only():
    """横長の頁（見開き）だけを左右の頁に分ける。縦の頁はまるごと"""
    assert [s for s, _ in ocr.parts(SW, SH)] == ["L", "R"]
    assert ocr.parts(SW, SH)[1][1][0] == SW / 2
    assert ocr.parts(595, 842) == [("", (0.0, 0.0, 595, 842))]
    names = [n for n, _ in ocr.bands(SW, SH)]
    assert names == ["L_1", "L_2", "L_3", "R_1", "R_2", "R_3"]
    assert ocr.band_of(SW, SH, [500, 500, 600, 520]) == "R_3"
    assert ocr.band_of(595, 842, [0, 0, 0, 0]) is None


def test_lines_from_result_converts_pixels_to_page_points():
    """winocr.ps1 の結果（画像の px）を、頁の pt に直す（右の頁は、頁のまん中からの位置を足す）。
    PowerShell が要素1つの配列を配列でなく書いても読む"""
    res = {"w": 1754, "h": 2479, "lines": {"text": "振 り 子", "words": [
        {"t": "振", "x": 300, "y": 600, "w": 30, "h": 33}, {"t": "り", "x": 335, "y": 600, "w": 30, "h": 33},
        {"t": "子", "x": 370, "y": 601, "w": 30, "h": 32}]}}
    lines = ocr.lines_from_result(res, (421.0, 0.0, 842.0, 595.0), "R")
    assert len(lines) == 1 and lines[0]["text"] == "振り子" and lines[0]["side"] == "R"
    w0 = lines[0]["words"][0]
    assert w0["x0"] == pytest.approx(421 + 300 * 72 / 300) and w0["y1"] == pytest.approx(633 * 72 / 300)


def test_frags_split_wide_gaps_and_group_blocks():
    """1行の中の大きく空いた所（式の番号など）で切れ端を分ける。近い行は同じブロック、離れた行は別のブロック"""
    def line(y, parts_):
        ws = []
        for x, t in parts_:
            for k, ch in enumerate(t):
                ws.append({"t": ch, "x0": x + 9 * k, "x1": x + 9 * k + 8, "y0": y, "y1": y + 8})
        return {"side": "", "text": "", "words": ws}
    fr = ocr.frags([line(100, [(60, "本文の一行目です")]), line(112, [(60, "本文の二行目です")]),
                    line(200, [(150, "式"), (300, "（1）")])])
    assert [f["text"] for f in fr] == ["本文の一行目です", "本文の二行目です", "式", "（1）"]
    assert fr[0]["block"] == fr[1]["block"] != fr[2]["block"]


def test_snap_sizes_keeps_small_captions_apart():
    """本文の大きさの揺れ（±8% 以内）はそろえ、それより小さい図の説明文は分けたまま"""
    mk = lambda size, text: {"size": size, "text": text, "spans": [{"size": size}]}  # noqa: E731
    fr = [mk(7.9, "本文" * 20), mk(7.7, "本文" * 20), mk(8.2, "本文" * 20), mk(6.5, "図の説明" * 5), mk(6.7, "となる。")]
    ocr.snap_sizes(fr)
    assert [f["size"] for f in fr] == [7.9, 7.9, 7.9, 6.5, 7.9]


def test_suspects_marks_math_and_kana_lookalikes():
    """式・添字・ギリシャ文字・式の字に似たかな（ν→レ・−→ー）を印にする。タグで直した所・ふつうの語は印にしない"""
    s = ocr.suspects("振れ幅a0が10ー3 mより小さく，周波数レの値はLED照明で決まる．")
    assert "a0" in s and any("10ー3" in x for x in s) and any("レ" in x for x in s)
    assert "LED" not in s
    assert ocr.suspects("振れ幅 <i>a</i><sub>0</sub> が 10<sup>−3</sup> m より小さい．") == []
    assert ocr.suspects("The amplitude falls as a pendulum swings.") == []
    assert "x2" in ocr.suspects("The value of x2 is small.")


def test_ps1_is_ascii():
    """winocr.ps1 は ASCII だけ（PowerShell 5.1 は BOM の無いファイルを、その PC の文字コードで読む）"""
    (SCRIPTS / "winocr.ps1").read_bytes().decode("ascii")


# ---------------------------------------------------------------- 取り出しの流れ（ocr.json を固定した入力）
LEFT = [("空気の中でゆれる振り子は，摩擦で少しずつエネルギーを失う．この報告では振れ幅", 60),
        ("が減る速さを測り，簡単なモデルと比べる．振れ幅はおよそ十二秒で半分になり，モ", 60),
        ("デルとの差は小さかった．", 60)]
RIGHT = [("振り子の糸は細い木綿で，長さは一メートルである．おもりを約十度の角度から放し，", 460),
         ("その動きを毎秒六十こまの動画で記録した．おもりの後ろに置いたものさしで，画面", 460),
         ("の大きさを決めた．", 460)]


def cjk_line(side, x, y, text, h=8.0):
    ws = [{"t": ch, "x0": round(x + 8.5 * k, 2), "x1": round(x + 8.5 * k + h, 2), "y0": y, "y1": y + h}
          for k, ch in enumerate(text)]
    return {"side": side, "text": " ".join(text), "words": ws}


def latin_line(side, x, y, words, h=8.0):
    ws, cx = [], x
    for w in words:
        ws.append({"t": w, "x0": cx, "x1": cx + 5 * len(w), "y0": y, "y1": y + h})
        cx += 5 * len(w) + 4
    return {"side": side, "text": " ".join(words), "words": ws}


def make_scan(path):
    """文字の層のない見開きの頁（白い画像だけ）"""
    doc = fitz.open()
    page = doc.new_page(width=SW, height=SH)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 84, 60), False)
    pix.set_rect(pix.irect, (250, 250, 245))
    page.insert_image(page.rect, pixmap=pix)
    doc.save(str(path))
    return path


def fake_ocr(work, pdf, shuffle=True):
    """Windows の OCR が読んだのと同じ形の ocr.json（左右の頁の同じ高さに行がある。行の順は OCR の返す順のように混ぜる）"""
    lines = []
    for k, (t, x) in enumerate(LEFT):
        lines.append(cjk_line("L", x, 100 + 16 * k, t))
    lines.append(latin_line("L", 160, 170, ["a", "=", "a0exp(-t/T)"]))
    lines.append(latin_line("L", 340, 170, ["(8.9)"]))
    lines.append(cjk_line("L", 60, 190, "となる．ここでa0は放したときの振れ幅である．"))
    for k, (t, x) in enumerate(RIGHT):
        lines.append(cjk_line("R", x, 100 + 16 * k, t))
    if shuffle:
        lines = lines[::-1]
    write_json(work / "ocr.json", {"format": ocr.FORMAT, "engine": "windows", "lang": "jpn", "dpi": ocr.OCR_DPI,
                                   "pdf": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                                   "pages": [{"page": 1, "w": SW, "h": SH, "lines": lines}]})


def blocks(work):
    return json.loads((work / "paper.json").read_text(encoding="utf-8"))["blocks"]


def test_extract_from_ocr_orders_spread_left_then_right(tmp_path):
    """見開き：左の頁の行を上から全部読んでから右の頁。日本語の字の間の空白は落とす。式は式のブロックで、印が付く"""
    pdf = make_scan(tmp_path / "scan.pdf")
    work = tmp_path / "w"
    work.mkdir()
    fake_ocr(work, pdf)
    r = run("extract.py", pdf, work, "--ocr", "jpn", "--ocr-engine", "windows")
    assert "Windows の OCR" in r.out, r.out
    bs = blocks(work)
    text = "".join(b["html"] for b in bs)
    assert "空気の中でゆれる振り子" in text and " " not in bs[0]["html"]
    i_left, i_right = text.index("差は小さかった"), text.index("振り子の糸は細い木綿")
    assert i_left < i_right
    assert "振れ幅が減る速さ" in text           # 左の頁の行の順（OCR の返す順でなく、上から）
    eq = [b for b in bs if b["type"] == "eq"]
    assert eq and eq[0].get("ocr") == ["式の読み"]
    tail = next(b for b in bs if "放したとき" in b["html"])
    assert "a0" in tail.get("ocr", [])
    out = (work / "outline.md").read_text(encoding="utf-8")
    assert "⚠OCR（帯 p01L_" in out and "## 帯の画像" in out
    assert sorted(p.name for p in (work / "pages_hi").glob("*.png")) == [
        "p01L_1.png", "p01L_2.png", "p01L_3.png", "p01R_1.png", "p01R_2.png", "p01R_3.png"]
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    assert data["ocr"]["engine"] == "windows" and data.get("scan")
    # 同じ入力なら、何度走らせても同じ（OCR の結果は ocr.json から読む）
    first = (work / "paper.json").read_bytes()
    run("extract.py", pdf, work, "--ocr", "jpn", "--ocr-engine", "windows")
    assert (work / "paper.json").read_bytes() == first


def test_ocr_marks_clear_when_fixed_with_tags(tmp_path):
    """印の所をタグで直すと印は消える。式の読みを set で書くと「式の読み」の印も消える"""
    pdf = make_scan(tmp_path / "scan.pdf")
    work = tmp_path / "w"
    work.mkdir()
    fake_ocr(work, pdf, shuffle=False)
    run("extract.py", pdf, work, "--ocr", "jpn", "--ocr-engine", "windows", "--no-pages")
    bs = blocks(work)
    tail = next(b for b in bs if "放したとき" in b["html"])
    eq = next(b for b in bs if b["type"] == "eq")
    write_json(work / "edits.json", {"replace": {tail["id"]: [["a0", "<i>a</i><sub>0</sub>"]]},
                                     "set": {eq["id"]: "a = a_0 exp(-t/T)  (8.9)"}})
    run("extract.py", pdf, work, "--ocr", "jpn", "--ocr-engine", "windows", "--no-pages")
    bs = {b["id"]: b for b in blocks(work)}
    assert "a0" not in bs[tail["id"]].get("ocr", []) and not bs[eq["id"]].get("ocr")


def test_readthrough_trace_for_untranslated_ocr(tmp_path):
    """訳さない OCR の論文：通し読みの跡（edits.json の doubts）が無いと next_step・check_done が ⚠（✘ にはしない）。
    doubts があれば ✔ と数、check.py が edits_diff.md に並べる。show.py は印の無いブロックにも帯の画像の名前を出す。訳すなら ⚠ は出ない"""
    pdf = make_scan(tmp_path / "scan.pdf")
    work = tmp_path / "w"
    work.mkdir()
    fake_ocr(work, pdf, shuffle=False)
    ocr_args = ("--ocr", "jpn", "--ocr-engine", "windows", "--no-pages")
    run("extract.py", pdf, work, *ocr_args)
    run("next_step.py", work, "--start", "--request", "ja", "--level", "多少", "--no-live", "--downloads", tmp_path)
    write_json(work / "edits.json", {"meta": {"short": "Scan2026_test", "title": "振り子"}})
    run("extract.py", pdf, work, *ocr_args)
    args = ("--no-live", "--downloads", tmp_path)
    assert "⚠ 2b. 通し読みの跡が無い" in run("next_step.py", work, *args).out
    r = run("check_done.py", work, *args, check=False)
    assert "⚠ 通し読み：跡が無い" in r.out and "✘ 通し読み" not in r.out, r.out
    plain = next(b for b in blocks(work) if b["type"] == "p" and not b.get("ocr"))
    out = run("show.py", work, plain["id"]).out
    assert "帯 p01L_" in out or "帯 p01R_" in out, out
    # 通し読みをした：直さなかった疑いを理由つきで
    write_json(work / "edits.json", {"meta": {"short": "Scan2026_test", "title": "振り子"},
                                     "doubts": {plain["id"]: "「こま」：画像でもそう読める。分野の言い方か"}})
    run("extract.py", pdf, work, *ocr_args)
    assert "通し読み" not in run("next_step.py", work, *args).out
    r = run("check_done.py", work, *args, check=False)
    assert "✔ 通し読み：直さなかった疑い 1 件" in r.out and "⚠ 通し読み" not in r.out, r.out
    r = run("check.py", work)
    assert "直さなかった疑い（edits.json の doubts）1 件" in r.out, r.out
    md = (work / "edits_diff.md").read_text(encoding="utf-8")
    assert "画像でもそう読める" in md.split("## 直さなかった疑い")[1]
    # 疑いが無くても {} が跡になる
    write_json(work / "edits.json", {"meta": {"short": "Scan2026_test", "title": "振り子"}, "doubts": {}})
    run("extract.py", pdf, work, *ocr_args)
    assert "通し読み：跡が無い" not in run("check_done.py", work, *args, check=False).out
    # 訳すとき（英語の依頼）：通し読みはしない（訳の担当の印から直す）ので、跡が無くても ⚠ を出さない
    write_json(work / "edits.json", {"meta": {"short": "Scan2026_test", "title": "振り子"}})
    run("extract.py", pdf, work, *ocr_args)
    run("next_step.py", work, "--start", "--request", "en", "--level", "多少", *args)
    assert "通し読み" not in run("check_done.py", work, *args, check=False).out


def test_manual_transcription_compared_with_ocr(tmp_path):
    """AI が頁を読んで書いた manual.json も、OCR の文と突き合わせ、一致の低いブロック（OCR に無い文）を並べる。止めない"""
    pdf = make_scan(tmp_path / "scan.pdf")
    work = tmp_path / "w"
    work.mkdir()
    fake_ocr(work, pdf)
    write_json(work / "manual.json", [
        {"type": "p", "page": 1, "html": "".join(t for t, _ in LEFT)},
        {"type": "p", "page": 1, "html": "この段落は頁のどこにも無い、書き起こしで足された文である．"},
        {"type": "p", "page": 1, "html": "".join(t for t, _ in RIGHT)}])
    run("extract.py", pdf, work, "--ocr", "jpn", "--ocr-engine", "windows", "--no-pages")
    r = run("check.py", work)
    assert "OCR の文との突き合わせ" in r.out and "b002（p.1）" in r.out, r.out
    assert "b001（p.1）" not in r.out and "b003（p.1）" not in r.out
    assert "OCR の文との突き合わせ" in (work / "edits_diff.md").read_text(encoding="utf-8")


def windows_ocr(lang):
    ok, _ = ocr.windows_ok(lang) if sys.platform == "win32" else (False, "")
    return ok


@pytest.mark.skipif(not windows_ocr("eng"), reason="Windows の OCR（英語）が無い")
def test_real_windows_ocr_is_deterministic(tmp_path):
    """Windows で：文字を描いた頁を画像だけの PDF にして、本当に OCR で読む。2回読んで、同じ結果になる"""
    src = fitz.open()
    page = src.new_page(width=595, height=842)
    page.insert_textbox(fitz.Rect(72, 100, 523, 400), "A pendulum swinging in air slowly loses energy to friction. "
                        "We measure how fast the amplitude decreases and compare the result with a simple model.",
                        fontsize=12, fontname="helv")
    pix = page.get_pixmap(dpi=200)
    doc = fitz.open()
    p2 = doc.new_page(width=595, height=842)
    p2.insert_image(p2.rect, pixmap=pix)
    doc.save(str(tmp_path / "scan.pdf"))
    outs = []
    for k in (1, 2):
        work = tmp_path / ("w%d" % k)
        run("extract.py", tmp_path / "scan.pdf", work, "--ocr", "eng", "--ocr-engine", "windows", "--no-pages")
        outs.append(((work / "paper.json").read_bytes(), (work / "ocr.json").read_bytes()))
    assert outs[0] == outs[1]
    text = " ".join(b["html"] for b in json.loads(outs[0][0].decode("utf-8"))["blocks"])
    assert "pendulum" in text and "amplitude" in text, text


# ---------------------------------------------------------------- 直す前後の差・set と replace
def test_edit_report_lists_changes_without_stopping(copy_built):
    """check.py は、直す前後の差（変わった字・消した本文・set・何か所にも当たった replace）を並べるだけで、止めない"""
    work, pdf = copy_built["work"], copy_built["pdf"]
    ed = json.loads((work / "edits.json").read_text(encoding="utf-8"))
    ps = [b for b in blocks(work) if b["type"] == "p"]
    ed["replace"] = {ps[0]["id"]: [["the", "THE"]]}
    ed["set"] = {ps[1]["id"]: "A short sentence that replaces the whole paragraph."}
    ed["drop"] = ed.get("drop", []) + [ps[2]["id"]]
    write_json(work / "edits.json", ed)
    r = run("extract.py", pdf, work, "--no-pages")
    assert "か所に当たり、全部を置きかえました" in r.out, r.out
    r = run("check.py", work, check=False)
    assert "直す前後の差" in r.out and "set 1" in r.out and "何か所にも当たった replace 1" in r.out, r.out
    assert "消した本文のブロック 3" in r.out          # 取り出した題・著者の行（built の drop）と、いま消した段落
    md = (work / "edits_diff.md").read_text(encoding="utf-8")
    dropped = md.split("## 消した本文")[1].split("## ")[0]
    assert "| %s | p |" % ps[2]["id"] in dropped
    assert ps[1]["id"] in md.split("## set")[1].split("## ")[0]


def test_replace_all_mark_silences_the_notice(copy_built):
    """[古い, 新しい, "all"] は、何か所にも当たるのを承知の置きかえ：「！」で知らせず、差の一覧の「何か所にも当たった」にも出さない。
    手順の「！がなくなるまで」と合うように（意図した置きかえで ！ が残らない）"""
    work, pdf = copy_built["work"], copy_built["pdf"]
    ed = json.loads((work / "edits.json").read_text(encoding="utf-8"))
    p = next(b for b in blocks(work) if b["type"] == "p" and b["html"].count("the") > 1)
    ed["replace"] = {p["id"]: [["the", "THE", "all"]]}
    write_json(work / "edits.json", ed)
    r = run("extract.py", pdf, work, "--no-pages")
    assert "か所に当たり" not in r.out and "の3つ目" not in r.out, r.out
    assert "THE" in next(b for b in blocks(work) if b["id"] == p["id"])["html"]
    assert "何か所にも当たった replace 0" in run("check.py", work, check=False).out
    ed["replace"] = {p["id"]: [["the", "THE", "every"]]}         # 印は "all" だけ
    write_json(work / "edits.json", ed)
    r = run("extract.py", pdf, work, "--no-pages")
    assert "の3つ目は \"all\" だけ" in r.out and "か所に当たり" in r.out, r.out


def test_edits_md_documents_every_key():
    """apply_edits が受け付けるキーは、どれも edits.md の表にある（set も。書いていないキーを AI が使わないように）"""
    import re
    src = (SCRIPTS / "extract.py").read_text(encoding="utf-8")
    keys = set(re.findall(r'ed\.get\("(\w+)"\)', src)) | {"meta"}
    doc = (SKILL / "references" / "edits.md").read_text(encoding="utf-8")
    missing = [k for k in sorted(keys) if "| `%s` |" % k not in doc]
    assert not missing, missing
    assert "set" in keys


# ---------------------------------------------------------------- 段落の切れ目の候補
def test_breaks_marks_candidates():
    """文の途中で終わる・小文字（日本語は続きの字）で始まる・とても長い段落に印。式をはさむ続きは数えない"""
    def b(i, t, html):
        return {"id": i, "type": t, "html": html}
    bs = [b("b001", "p", "The pendulum loses energy to the"), b("b002", "p", "air around it, as shown below."),
          b("b003", "p", "The damping follows"), b("b004", "eq", "a = b"), b("b005", "p", "where a is the amplitude."),
          b("b006", "p", "長い段落．" * 400), b("b007", "p", "を利用する．")]
    cut = extract.breaks(bs)
    assert cut["b001"] == ["文の途中で終わる"] and cut["b002"] == ["小文字で始まる"]
    assert "b003" not in cut and "b005" not in cut
    assert any("長い" in w for w in cut["b006"]) and cut["b007"] == ["続きの字で始まる"]
