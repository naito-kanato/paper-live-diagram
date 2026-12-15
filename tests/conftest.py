# -*- coding: utf-8 -*-
"""テストの共通の部品：小さな論文の PDF を作る・スクリプトを走らせる・取り出しから HTML までを1回通す。

テストで作るファイルは、どれも pytest の一時フォルダ（tmp_path）の中に置く。ネットワークは localhost だけ。
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
ASSETS = ROOT / "assets"
SHORT = "Example2024_pendulum"


def run(script, *args, check=True, timeout=180, env=None, cwd=None):
    """scripts/ のスクリプト（または、そのパス）を走らせ、出力を UTF-8 の文字列で返す"""
    path = Path(script) if Path(script).is_absolute() else SCRIPTS / script
    e = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    if env:
        e.update(env)
    r = subprocess.run([sys.executable, str(path)] + [str(a) for a in args], capture_output=True,
                       timeout=timeout, env=e, cwd=cwd)
    r.out = r.stdout.decode("utf-8", "replace")
    r.err = r.stderr.decode("utf-8", "replace")
    if check and r.returncode != 0:
        raise AssertionError("%s が止まった（%d）\n--- stdout\n%s\n--- stderr\n%s" % (path.name, r.returncode, r.out, r.err))
    return r


def make_en_pdf(path):
    """英文の小さな論文：題・見出し・段落・式1つ（Symbol の字）・図1つ（2頁目の上）"""
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)

    def para(text, y, size=10, font="helv"):
        rc = page.insert_textbox(fitz.Rect(72, y, 523, y + 400), text, fontsize=size, fontname=font)
        return y + 400 - rc

    y = para("A Simple Model of Pendulum Damping", 72, size=18, font="hebo") + 10
    y = para("Alice Example and Bob Sample", y, size=11) + 14
    y = para("Introduction", y, size=12, font="hebo") + 4
    y = para("A pendulum swinging in air slowly loses energy to friction. In this note we measure how fast the "
             "amplitude decreases and compare the result with a simple model. We find that the amplitude falls by "
             "half in about 12 s, which agrees with the model within 5 percent. The rest of this note describes the "
             "setup and the analysis.", y) + 8
    y = para("The motion of the pendulum is described by a damped oscillator. The amplitude decays exponentially "
             "with time, and the decay rate is set by the friction coefficient and the mass of the bob, as shown "
             "below.", y) + 8
    page.insert_text((250, y + 10), "a(t) = a exp(-t/t)", fontsize=10, fontname="symb")     # 式（数式の字）
    page.insert_text((480, y + 10), "(1)", fontsize=10, fontname="helv")
    y += 30
    y = para("Results", y, size=12, font="hebo") + 4
    para("Figure 1 shows the measured amplitude as a function of time. The points follow a straight line on a "
         "logarithmic scale, so the decay is exponential. From the slope we obtain T = 17 s for the time constant.", y)

    page = doc.new_page(width=595, height=842)
    y = 72
    page.draw_rect(fitz.Rect(150, y, 445, y + 150), color=(0, 0, 0), width=1)
    page.draw_line(fitz.Point(160, y + 20), fitz.Point(430, y + 130), color=(0, 0, 1), width=2)
    for i in range(6):
        page.draw_circle(fitz.Point(170 + 45 * i, y + 25 + 18 * i), 3, color=(1, 0, 0), fill=(1, 0, 0))
    y += 160
    y = para("Fig. 1 | Amplitude of the pendulum versus time. The line is the fit with Eq. (1).", y, size=9, font="hebo") + 14
    y = para("Discussion", y, size=12, font="hebo") + 4
    para("The time constant agrees with the value expected from air drag on the bob. A heavier bob would swing for "
         "longer, because the same drag removes a smaller fraction of its energy in each swing. This simple "
         "experiment can be done in a classroom with a string, a weight and a phone camera.", y)
    doc.save(str(path))
    return path


def make_ja_pdf(path):
    """日本語の小さな論文（訳を作らない作りになる）"""
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)

    def box(text, y, size=10.5, h=120):
        page.insert_textbox(fitz.Rect(72, y, 523, y + h), text, fontsize=size, fontname="japan")

    body = ("空気の中でゆれる振り子は、摩擦で少しずつエネルギーを失う。この報告では、振れ幅が減る速さを測り、"
            "簡単なモデルと比べる。振れ幅はおよそ12秒で半分になり、モデルとの差は5パーセント以内だった。"
            "以下では、装置と解析の方法を述べる。")
    box("振り子の減衰の簡単なモデル", 72, size=18, h=40)
    box("はじめに", 130, size=12, h=30)
    box(body, 160)
    box(body.replace("この報告", "この節"), 260)
    doc.save(str(path))
    return path


def fake_ja(work):
    """訳の代わりの最小の ja.json（訳すブロック全部に、数字とタグを保った日本語の文を入れる）"""
    data = json.loads((Path(work) / "paper.json").read_text(encoding="utf-8"))
    ja = {"title": "振り子の減衰の簡単なモデル"}
    for b in data["blocks"]:
        if b["type"] in ("h2", "h3", "p", "abstract", "caption"):
            nums = " ".join(re.findall(r"\d+(?:\.\d+)?", b["html"]))
            ja[b["id"]] = ("図1｜" if b["type"] == "caption" else "") + "これは試しの訳である。" + nums
    return ja


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def export(comments, doc=SHORT):
    """HTML の「書き出し」と同じ形のコメント"""
    return {"format": "paper-comments", "doc": doc, "title": "A Simple Model of Pendulum Damping",
            "exported": "2024-01-01T00:00:00Z", "comments": comments}


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """取り出し → edits.json → 取り出し直し → ja.json → check → HTML を1回通した出力フォルダ。
    書きかえるテストは、copy_built で写してから使う"""
    base = tmp_path_factory.mktemp("built")
    pdf = make_en_pdf(base / "paper.pdf")
    out = base / "out"
    work = out / "_paper_work"
    run("extract.py", pdf, work)
    write_json(work / "edits.json", {"meta": {"short": SHORT, "title": "A Simple Model of Pendulum Damping",
                                              "authors": "Alice Example, Bob Sample", "year": 2024,
                                              "license": "CC BY 4.0", "nav_title": "振り子の減衰"},
                                     "drop": ["b001", "b002"]})
    run("extract.py", pdf, work, "--no-pages")
    write_json(work / "ja.json", fake_ja(work))
    run("check.py", work)
    html = out / ("%s_原文と日本語訳.html" % SHORT)
    run("build_html.py", work, html)
    return {"base": base, "pdf": pdf, "out": out, "work": work, "html": html}


@pytest.fixture
def copy_built(built, tmp_path):
    """built の出力フォルダを、このテストの一時フォルダに写す"""
    out = tmp_path / "out"
    shutil.copytree(built["out"], out)
    return {"pdf": built["pdf"], "out": out, "work": out / "_paper_work", "html": out / built["html"].name}
