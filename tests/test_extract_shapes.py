# -*- coding: utf-8 -*-
"""取り出し（extract.py）を、論文の組み方の形ごとに確かめる：1段組み・2段組み（片方の段の図）・式の多い頁・APS の字形の化け。

PDF は PyMuPDF で小さく作る（実際の論文は、再配布できる物だけを置く。今は見本 examples/gw150914 の取り出し済みの物だけ）。
見るのは、ブロックの順番と、図の切り抜きの範囲。
"""
import json

import fitz
from PIL import Image

from conftest import run, write_json

W, H = 595, 842
MID = W / 2
LOREM = ("The amplitude of the pendulum decreases with time because of friction in the air and at the pivot. "
         "We measured the amplitude for many swings and compared it with a simple model of damping. ")


def blocks_of(work):
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    return data, [b for b in data["blocks"]]


def texts(blocks):
    return [b["html"] for b in blocks]


def idx(blocks, s):
    hit = [i for i, b in enumerate(blocks) if s in b["html"]]
    assert hit, "「%s」が見つからない: %s" % (s, texts(blocks))
    return hit[0]


def test_one_column_equation_stays_before_following_line(tmp_path):
    """1段組みで、まん中よりほんの少し右に置かれた式：その下の短い行（where …）より前に、式だけのブロックで出る。
    （前は、頁を左右の段に分けていたので、式が右の段に回り、短い行が先に出て、式は次の段落にくっついた）"""
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)

    def para(t, y):
        return y + 400 - page.insert_textbox(fitz.Rect(72, y, 523, y + 400), t, fontsize=10, fontname="helv")
    y = para("Newton's second law relates the force on a body to its acceleration. For a body of constant mass the "
             "relation takes a particularly simple form, which we write as follows for later use in this note.", 100) + 6
    w = fitz.get_text_length("F = m a", fontname="helv", fontsize=10)
    page.insert_text((MID - w / 2 + 1, y + 10), "F = m a", fontsize=10, fontname="helv")
    y += 22
    page.insert_text((72, y), "where m is the mass.", fontsize=10, fontname="helv")
    para("The same relation holds in every inertial frame, and it is the starting point for the rest of this note. "
         "We now apply it to a pendulum and to a falling ball, and compare the two cases in detail below.", y + 30)
    doc.save(str(tmp_path / "one.pdf"))
    run("extract.py", tmp_path / "one.pdf", tmp_path / "w", "--no-pages")
    _, bs = blocks_of(tmp_path / "w")
    eq, where, nxt = idx(bs, "F = m a"), idx(bs, "where m is the mass"), idx(bs, "The same relation")
    assert eq < where < nxt, texts(bs)
    assert "The same relation" not in bs[eq]["html"]


def make_two_column(path):
    """2段組み：左の段に見出しと段落2つ、右の段に段落・図（線画と目盛りの字）・図の説明・段落"""
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    L, R = (50, 287), (308, 545)

    def box(col, y, t, size=10, font="helv", h=400):
        return y + h - page.insert_textbox(fitz.Rect(col[0], y, col[1], y + h), t, fontsize=size, fontname=font)
    y = box(L, 60, "Introduction", size=12, font="hebo") + 4
    y = box(L, y, "LEFT-ONE " + LOREM * 3) + 6
    box(L, y, "LEFT-TWO " + LOREM * 4)
    y = box(R, 60, "RIGHT-ONE " + LOREM * 2) + 10
    fig = fitz.Rect(320, y, 535, y + 150)
    page.draw_rect(fig, color=(0, 0, 0), width=1)
    page.draw_line(fitz.Point(330, y + 130), fitz.Point(525, y + 20), color=(0, 0, 1), width=2)
    for i, lab in enumerate(("0", "5", "10")):
        page.insert_text((322 + 90 * i, fig.y1 - 3), lab, fontsize=7, fontname="helv")
    y = fig.y1 + 8
    y = box(R, y, "FIG. 1. Amplitude of the pendulum versus time. The line is the fit.", size=8, font="helv") + 10
    box(R, y, "RIGHT-TWO " + LOREM * 2)
    doc.save(str(path))
    return fig


def test_two_columns_order_and_figure_crop(tmp_path):
    fig = make_two_column(tmp_path / "two.pdf")
    run("extract.py", tmp_path / "two.pdf", tmp_path / "w", "--no-pages")
    data, bs = blocks_of(tmp_path / "w")
    # 読む順：左の段（上から）→ 右の段（上から）。図の説明は図につながる
    order = [idx(bs, s) for s in ("Introduction", "LEFT-ONE", "LEFT-TWO", "RIGHT-ONE", "RIGHT-TWO")]
    assert order == sorted(order), texts(bs)
    cap = [b for b in bs if b["type"] == "caption"]
    assert len(cap) == 1 and cap[0]["fig"] == "fig1" and "Amplitude of the pendulum" in cap[0]["html"]
    # 図の目盛りの字は、本文に入らない
    assert not any(b["html"].strip() in ("0", "5", "10", "0 5 10") for b in bs), texts(bs)
    # 図の範囲：描いた枠を含み、左の段（本文）にはみ出さず、説明文を含まない
    f = data["figures"][0]
    x0, y0, x1, y1 = f["bbox"]
    assert x0 <= fig.x0 + 1 and y0 <= fig.y0 + 1 and x1 >= fig.x1 - 1 and y1 >= fig.y1 - 1, f["bbox"]
    assert x0 > MID, f["bbox"]
    assert y1 < cap[0]["bbox"][1], (f["bbox"], cap[0]["bbox"])
    # 切り抜き：ファイルがあり、縦横の比が描いた枠に近い（まわりの白は落とす）
    im = Image.open(tmp_path / "w" / f["file"])
    assert (im.width, im.height) == (f["w"], f["h"])
    assert abs(im.width / im.height - fig.width / fig.height) < 0.15, (im.size, fig)


def test_equations_heavy_page(tmp_path):
    """式の多い頁：式の字（Symbol）の行は式のブロックになり、番号「(1)」は同じ式に入り、どれも切り抜きができる"""
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    y = 80
    for k in range(1, 5):
        y = y + 400 - page.insert_textbox(fitz.Rect(72, y, 523, y + 400), "PARA-%d " % k + LOREM, fontsize=10, fontname="helv")
        page.insert_text((240, y + 16), "a(t) = a exp(-t/t) + b sin(w t)", fontsize=10, fontname="symb")
        page.insert_text((490, y + 16), "(%d)" % k, fontsize=10, fontname="helv")
        y += 34
    doc.save(str(tmp_path / "eq.pdf"))
    run("extract.py", tmp_path / "eq.pdf", tmp_path / "w", "--no-pages")
    _, bs = blocks_of(tmp_path / "w")
    eqs = [b for b in bs if b["type"] == "eq"]
    assert len(eqs) == 4, texts(bs)
    for k, b in enumerate(eqs, 1):
        assert "(%d)" % k in b["html"], b["html"]
        assert (tmp_path / "w" / b["file"]).exists()
    # 段落と式が交互に、上からの順で並ぶ
    order = [idx(bs, "PARA-%d" % k) for k in range(1, 5)]
    assert order == sorted(order) and all(bs[i + 1]["type"] == "eq" for i in order)


def test_aps_glyphs_fixed_from_pdf(tmp_path):
    """APS 型の字形の化け（数式の = が ¼、+ が þ で取り出される）を、PDF から取り出す所で直す"""
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    page.insert_textbox(fitz.Rect(72, 80, 523, 400),
                        "The total mass is M ¼ m1 þ m2 and the ratio is q ¼ m2/m1. " + LOREM
                        + "The energy is E ¼ mc2 þ K for the moving body. " + LOREM, fontsize=10, fontname="helv")
    doc.save(str(tmp_path / "aps.pdf"))
    r = run("extract.py", tmp_path / "aps.pdf", tmp_path / "w", "--no-pages")
    assert "字形の化け（APS 型）を直しました" in r.out, r.out
    data, bs = blocks_of(tmp_path / "w")
    h = " ".join(texts(bs))
    assert data["glyph_aps"] and "M = m1 + m2" in h and "¼" not in h and "þ" not in h, h


def test_equation_crop_failure_is_reported(tmp_path):
    """式の範囲が頁の外で切り抜けないときは、黙って文のまま出さず「！」で言う"""
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    page.insert_textbox(fitz.Rect(72, 80, 523, 400), LOREM * 2, fontsize=10, fontname="helv")
    doc.save(str(tmp_path / "p.pdf"))
    work = tmp_path / "w"
    write_json(work / "edits.json", {"image": {"b001": [9000, 9000, 9010, 9010]}})
    r = run("extract.py", tmp_path / "p.pdf", work, "--no-pages")
    assert "！式 b001 を切り抜けませんでした" in r.out, r.out


def test_ocr_failure_stops_with_reason(tmp_path):
    """OCR が動かないときは、理由を言って止まる（言語データの無い言語を指定する。Tesseract が無い PC でも同じ）"""
    doc = fitz.open()
    doc.new_page(width=W, height=H)
    doc.save(str(tmp_path / "scan.pdf"))
    r = run("extract.py", tmp_path / "scan.pdf", tmp_path / "w", "--no-pages", "--ocr", "zzz_no_such_lang", check=False)
    assert r.returncode != 0 and "OCR を動かせません" in r.err + r.out, r.out + r.err
