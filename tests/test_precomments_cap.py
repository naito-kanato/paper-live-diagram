# -*- coding: utf-8 -*-
"""事前のコメント（AI の問い）の数の上限：書き起こした本文の長さで決まる（precomments.py の PER_LINES・CAP_MAX）。
1行は、日本語・中国語・韓国語で 40 字、ほかで 80 字（lang.line_chars）。図の説明・式・参考文献・小さい字は数えない。越えたら ✘"""
import json
import sys

from conftest import ASSETS, SCRIPTS, run, write_json

sys.path.insert(0, str(SCRIPTS))
import precomments  # noqa: E402


def paper(text, lang_code=None, extra=()):
    blocks = [{"id": "b001", "type": "p", "html": text}] + list(extra)
    return {"blocks": blocks, "meta": {"lang": lang_code} if lang_code else {}}


def test_length_japanese_and_english():
    ja = "振り子" * 953 + "の"                       # 2,860 字（教科書の節の長さ）→ 72 行 → 5 件
    n, per, lines, code = precomments.length(paper(ja))
    assert (n, per, lines, code) == (2860, 40, 72, "ja")
    assert precomments.cap_of(paper(ja)) == 5
    en = "a" * 2860                                   # 同じ字数でも、ラテン文字は 1 行 80 字 → 36 行 → 3 件
    assert precomments.length(paper(en))[1:] == (80, 36, "en")
    assert precomments.cap_of(paper(en)) == 3


def test_length_ignores_tags_spaces_figures_and_equations():
    text = "<i>m</i> <sub>1</sub>\n" + "x " * 100           # タグと空白は数えない → 102 字
    extra = [{"id": "b002", "type": "eq", "html": "y" * 5000}, {"id": "b003", "type": "caption", "html": "z" * 5000},
             {"id": "b004", "type": "ref", "html": "[1] A. Author, Journal 1, 2 (2000)." * 50},
             {"id": "b005", "type": "small", "html": "Published by the publisher." * 50}]
    assert precomments.length(paper(text, "en", extra))[0] == 102          # 参考文献・小さい字（出版社の注記）も数えない


def test_cap_ceiling_and_floor():
    assert precomments.cap_of(paper("a" * 72000)) == precomments.CAP_MAX == 20     # 長い論文は天井
    assert precomments.cap_of(paper("a" * 100)) == precomments.CAP_MIN == 2        # 根の問いと、その根が通る穴の2件は入る


def test_over_cap_is_stopped(copy_full):
    """テストの小さな論文（上限 3 件）：穴 2・根 1 は通る。穴を1つ足すと ✘。--holes では、根の分を残して穴 2 件まで"""
    work = copy_full["work"]
    r = run("precomments.py", work, "--cap")
    assert r.out.startswith("上限 3 件"), r.out
    holes = json.loads((work / "holes.json").read_text(encoding="utf-8"))
    assert run("precomments.py", work, "--check").returncode == 0
    h3 = dict(holes["holes"][0], key="H3", comment="もう1つの問い")
    holes["holes"].append(h3)
    write_json(work / "holes.json", holes)
    r = run("precomments.py", work, "--check", check=False)
    assert r.returncode == 1 and "上限 3 件を越える" in r.out and "穴は 2 件まで" in r.out, r.out
    r = run("precomments.py", work, "--holes", check=False)
    assert r.returncode == 1 and "根の問いの分を1つ残した 2 件を越える" in r.out, r.out
    # 根の問いだけで上限に届くときは、根をまとめるように言う（根の問いは先に数える）
    roots = json.loads((work / "roots.json").read_text(encoding="utf-8"))
    roots["roots"] += [dict(roots["roots"][0], key="R%d" % k) for k in (2, 3)]
    write_json(work / "roots.json", roots)
    r = run("precomments.py", work, "--check", check=False)
    assert "根の問いだけで上限に届くので、根をまとめる" in r.out, r.out


def test_briefs_say_cap_is_not_a_target():
    for name in ("穴探しの担当.md", "根の担当.md"):
        text = (ASSETS / "briefs" / name).read_text(encoding="utf-8")
        assert "--cap" in text and "目標ではない" in text, name
