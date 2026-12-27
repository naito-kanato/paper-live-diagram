# -*- coding: utf-8 -*-
"""論文の PDF を探す順番（find_pdf.py）：開いているフォルダの直下が先・無いときだけダウンロード・下の階層は掘らない。"""
import os

import pytest
from conftest import run


def pdf(path, title="", text="First line of the paper", age=0):
    import fitz
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    doc.set_metadata({"title": title})
    doc.save(str(path))
    os.utime(path, (1_700_000_000 - age * 86400,) * 2)


@pytest.fixture
def places(tmp_path):
    """(開いているフォルダ, ダウンロードフォルダ, 走らせる関数)"""
    here, dl = tmp_path / "here", tmp_path / "dl"
    here.mkdir()
    dl.mkdir()
    return here, dl, lambda *a: run("find_pdf.py", *a, cwd=here, env={"LIVE_DOWNLOADS": str(dl)}).out


def test_open_folder_comes_first(places):
    here, dl, find = places
    pdf(here / "paper.pdf", title="A Simple Model")
    pdf(dl / "other.pdf")
    out = find()
    assert "paper.pdf" in out and "1頁・A Simple Model" in out and "2023-11-1" in out
    assert "other.pdf" not in out and "次：この PDF を使う" in out
    pdf(here / "second.PDF")                           # 2つ以上は、使う前に確かめる
    out = find()
    assert "second.PDF" in out and "First line of the paper" in out and "【質問】" in out


def test_downloads_only_when_open_folder_has_none(places):
    here, dl, find = places
    pdf(here / "sub" / "deep.pdf")                     # 下の階層は掘らない
    pdf(dl / "sub" / "deep2.pdf")
    (dl / "note.txt").write_text("x", encoding="utf-8")
    for i in range(7):
        pdf(dl / ("p%d.pdf" % i), age=i)
    out = find()
    assert "deep" not in out and "note.txt" not in out and "ダウンロードフォルダ：7個" in out
    names = [ln.split("｜")[0][-6:] for ln in out.splitlines() if ln.startswith("- ")]
    assert names == ["p%d.pdf" % i for i in range(5)]  # 新しい順に5つまで
    assert "【質問】" in out
    assert "【質問】" in find("p6")                     # 1つに決まっても、ダウンロードの物は確かめる


def test_filter_by_name(places):
    here, dl, find = places
    pdf(here / "unrelated.pdf")
    pdf(dl / "Smith_2024-Pendulum.pdf")
    pdf(dl / "another.pdf")
    for name in ("smith 2024", "ＳＭＩＴＨ", "Smith 2024 pendulum.pdf"):
        out = find(name)                               # 直下に合う物が無いので、ダウンロードから
        assert "Smith_2024-Pendulum.pdf" in out and "unrelated" not in out and "another" not in out


def test_unreadable_pdf_does_not_stop(places):
    here, _, find = places
    (here / "broken.pdf").write_bytes(b"not a pdf")
    out = find()
    assert "broken.pdf" in out and "読めません" in out and "次：この PDF を使う" not in out
    pdf(here / "good.pdf")
    out = find()
    assert "読めません" in out and "1頁・First line" in out


def test_nothing_found(places):
    here, dl, find = places
    assert "次：PDF の場所をユーザーに聞く" in find()
    pdf(here / "a.pdf")
    out = find("zzz")
    assert "「zzz」" in out and "次：PDF の場所をユーザーに聞く" in out and "a.pdf" not in out
    dl.rmdir()                                         # ダウンロードフォルダが無くても止まらない
    assert "次：PDF の場所をユーザーに聞く" in find("zzz")
