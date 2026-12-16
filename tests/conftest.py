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

ROOT = Path(__file__).resolve().parent.parent                 # リポジトリ
SKILL = ROOT / "skills" / "paper-live-diagram"                # スキル（入れる人に配るのは、このフォルダだけ）
SCRIPTS = SKILL / "scripts"
ASSETS = SKILL / "assets"
SHORT = "Example2024_pendulum"


@pytest.fixture(autouse=True)
def no_real_downloads(tmp_path_factory, monkeypatch):
    """ライブが立たないときの窓口（ダウンロードの専用フォルダ）を、一時フォルダに向ける。手元のダウンロードに作らない・読まない"""
    monkeypatch.setenv("LIVE_DOWNLOADS", str(tmp_path_factory.mktemp("downloads")))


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

    # 3頁目：方法の節（事前のコメントの上限が 3 件になる長さにする。上限は本文の長さで決まる：precomments.py）
    page = doc.new_page(width=595, height=842)
    y = para("Methods", 72, size=12, font="hebo") + 4
    y = para("The pendulum was a steel bob of 50 g hanging from a thin cotton string of length 1.0 m. The string was "
             "fixed to a rigid bar with a small clamp, so that the pivot did not move during the swing. We released the "
             "bob from an angle of about 10 degrees and recorded the motion with a phone camera at 60 frames per second. "
             "The camera was placed 2 m in front of the pendulum, level with the lowest point of the swing, and a ruler "
             "behind the bob gave the scale of the picture.", y) + 8
    y = para("From each video we read the position of the bob at the turning points of every swing. The amplitude of a "
             "swing is half the distance between two turning points that follow each other. We repeated the "
             "measurement five times on different days and took the mean of the five runs for each swing. The spread "
             "of the five runs was about 2 percent of the amplitude, which we use as the error of each point.", y) + 8
    para("To fit the model we took the logarithm of the amplitude and fitted a straight line to it as a function of "
         "time. The slope of the line gives the inverse of the time constant. We checked that the result does not "
         "change when the first two swings are left out, because the release can disturb the first swings a little. "
         "The air in the room was still, and the temperature stayed between 20 and 22 degrees during all runs.", y) + 8
    para("We also tried a lighter bob of 20 g made of wood. Its amplitude fell faster, and the time constant was about "
         "half of the value for the steel bob. This agrees with the picture in which the same air drag removes a larger "
         "share of the energy from a lighter bob in each swing. A longer string gave a slightly longer period but did "
         "not change the time constant within the errors, which shows that the loss at the pivot is small compared "
         "with the loss to the air in our setup. In a later study we plan to put the pendulum in a box with less air, "
         "to see how the time constant grows when the drag becomes weaker, and to compare it with the model. "
         "We will also measure the shape of the bob, because a flat bob may feel more drag than a round one.", y)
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


def fake_precomments(work, level="多少"):
    """穴探しの担当と根の担当の代わり：最初の2つの段落に穴、その2つを通る根を1つ（訳の側の語句を引く）"""
    data = json.loads((Path(work) / "paper.json").read_text(encoding="utf-8"))
    ps = [b["id"] for b in data["blocks"] if b["type"] == "p"][:2]
    write_json(Path(work) / "holes.json", {"level": level, "holes": [
        {"key": "H1", "block": ps[0], "quote": "試しの訳", "gap": "減衰の速さが何で決まるか", "comment": "減り方は何で決まる？"},
        {"key": "H2", "block": ps[1], "quote": "", "gap": "指数で減るとはどういうことか", "comment": "指数で減るとは？"}]})
    write_json(Path(work) / "roots.json", {"roots": [
        {"key": "R1", "name": "減衰の仕組み", "holes": ["H1", "H2"], "core": "毎回同じ割合ずつ失うので、量は指数で減る",
         "ladder": "下 減り方 → 中 毎回の割合 → 上 割合が一定なら指数", "comment": "そもそも、なぜ同じ割合ずつ減るの？"}]})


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
    run("next_step.py", work, "--start", "--request", "ja", "--level", "多少", "--no-live", "--downloads", base)
    write_json(work / "ja.json", fake_ja(work))
    run("check.py", work)
    html = out / ("%s_原文と日本語訳.html" % SHORT)
    run("build_html.py", work, html)
    fake_precomments(work)
    run("precomments.py", work)
    run("build_html.py", work, html)
    return {"base": base, "pdf": pdf, "out": out, "work": work, "html": html}


@pytest.fixture
def copy_full(built, tmp_path):
    """built の出力フォルダ（事前のコメントまで入った、渡せる形）を、このテストの一時フォルダに写す"""
    out = tmp_path / "out"
    shutil.copytree(built["out"], out)
    return {"pdf": built["pdf"], "out": out, "work": out / "_paper_work", "html": out / built["html"].name}


@pytest.fixture
def copy_built(copy_full):
    """copy_full から、事前のコメント（AI の問い）を外したもの。コメントと答えの仕組みを、読む人のコメントだけで試す"""
    work = copy_full["work"]
    for name in ("holes.json", "roots.json", "comments/%s_ai_precomments.json" % SHORT):
        (work / name).unlink()
    return copy_full
