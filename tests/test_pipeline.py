# -*- coding: utf-8 -*-
"""取り出し → edits.json → 訳 → 突き合わせ → HTML の流れ（英文）と、日本語の論文（訳なし）"""
import json
import sys

from conftest import SCRIPTS, SHORT, make_ja_pdf, run, write_json


def test_extract_finds_blocks_figure_and_equation(built):
    work = built["work"]
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    types = [b["type"] for b in data["blocks"]]
    assert "h2" in types and "p" in types and "caption" in types
    eqs = [b for b in data["blocks"] if b["type"] == "eq"]
    assert len(eqs) == 1 and (work / eqs[0]["file"]).exists()
    assert [f["id"] for f in data["figures"]] == ["fig1"]
    assert (work / data["figures"][0]["file"]).exists()
    assert (work / "pages" / "p01.png").exists() and (work / "pages" / "p02.png").exists()
    assert (work / "outline.md").exists()


def test_edits_applied(built):
    data = json.loads((built["work"] / "paper.json").read_text(encoding="utf-8"))
    assert data["meta"]["short"] == SHORT
    # drop した題と著者のブロックは残らない
    assert not any(b["id"] in ("b001", "b002") for b in data["blocks"])


def test_html_built(built):
    html = built["html"].read_text(encoding="utf-8")
    assert '"id": "%s"' % SHORT in html
    assert "data:image/webp;base64," in html            # 図と式の画像は埋め込み
    assert 'class="figref"' in html                     # 本文の Figure 1 が図につながる
    assert "これは試しの訳である。" in html
    assert "CC BY 4.0" in html
    assert "%%" not in html.split("<script>")[0]        # 差しこみ忘れがない


def test_show(built):
    r = run("show.py", built["work"], "--need", "--ja")
    assert "訳: これは試しの訳である。" in r.out


def test_show_range_ends_need_not_be_shown(tmp_path):
    """範囲の端が本文に無い ID（drop した・merge で消えた）でも、範囲の境として扱う（前は「端がありません」で止まった）"""
    import sys
    sys.path.insert(0, str(SCRIPTS))
    import show
    order = ["b005", "b007", "b008", "b045", "b045a", "b045z", "b045aa", "b046", "b120"]
    assert show.span(order, "b006", "b045a") == ["b007", "b008", "b045", "b045a"]
    assert show.span(order, "b045", "b100") == ["b045", "b045a", "b045z", "b045aa", "b046"]
    assert show.span(order, "b001", "b004") == []
    assert show.span(order, "b046", "b008") is None and show.span(order, "x1", "b008") is None
    moved = ["b005", "b021", "b011", "b012"]            # move で動かしたブロック（両端があれば本文の順）
    assert show.span(moved, "b005", "b011") == ["b005", "b021", "b011"]


def test_show_range_with_dropped_end(built):
    work = built["work"]
    r = run("show.py", work, "--need", "b001..b200")       # b001・b002 は drop してある
    assert r.returncode == 0 and "[b0" in r.out
    r = run("show.py", work, "b200..b001", check=False)
    assert r.returncode != 0 and "範囲 b200..b001 を読めません" in r.err


def test_check_untranslated_sentences_not_proper_names(copy_built):
    """「英語のまま」は、原文の文が訳に丸ごと残っている所（段落の一部の訳し忘れも）。固有名（機関名など、原綴りで残す決まり）が
    多くてラテン文字の割合が高い訳は当たらない（前はラテン文字の割合で見ていて、謝辞の段落が当たった）"""
    work = copy_built["work"]
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    ps = [b for b in data["blocks"] if b["type"] == "p"]
    ja = json.loads((work / "ja.json").read_text(encoding="utf-8"))
    ja[ps[0]["id"]] = ps[0]["html"]                                                     # 丸ごと訳し忘れ
    last = ps[1]["html"].rstrip().split(". ")[-1]                                       # 段落の最後の文だけ訳し忘れ
    ja[ps[1]["id"]] = ja[ps[1]["id"]] + " " + last
    ja[ps[2]["id"]] = ("著者らは、Natural Sciences and Engineering Research Council of Canada、Science and Technology Facilities "
                       "Council of the United Kingdom、Max Planck Society for the Advancement of Science、"
                       "Australian Research Council の支援に感謝する。" + ja[ps[2]["id"]])     # 固有名の多い訳
    write_json(work / "ja.json", ja)
    r = run("check.py", work, check=False)
    assert "%s：英語のまま（原文の文が訳にそのまま残っている" % ps[0]["id"] in r.out, r.out
    assert "%s：英語のまま" % ps[1]["id"] in r.out and last[:30] in r.out, r.out
    assert "%s：英語のまま" % ps[2]["id"] not in r.out, r.out


def test_check_reports_missing_translation(copy_built):
    work = copy_built["work"]
    ja = json.loads((work / "ja.json").read_text(encoding="utf-8"))
    gone = next(k for k in ja if k != "title")
    del ja[gone]
    write_json(work / "ja.json", ja)
    r = run("check.py", work, check=False)
    assert r.returncode == 1
    assert "✘" in r.out and gone in r.out


def test_check_merges_parts(copy_built):
    work = copy_built["work"]
    ja = json.loads((work / "ja.json").read_text(encoding="utf-8"))
    (work / "ja.json").unlink()
    keys = list(ja)
    write_json(work / "ja_1.json", {k: ja[k] for k in keys[: len(keys) // 2]})
    write_json(work / "ja_2.json", {k: ja[k] for k in keys[len(keys) // 2:]})
    run("check.py", work)
    assert json.loads((work / "ja.json").read_text(encoding="utf-8")) == ja
    assert not list(work.glob("ja_*.json")) and (work / "ja_parts" / "ja_1.json").exists()


def test_japanese_paper_has_no_translation(tmp_path):
    pdf = make_ja_pdf(tmp_path / "ja.pdf")
    work = tmp_path / "out" / "_paper_work"
    run("extract.py", pdf, work)
    r = run("check.py", work)
    assert "訳は作らない" in r.out
    html = tmp_path / "out" / "x_本文.html"
    r = run("build_html.py", work, html)
    assert "訳なし" in r.out
    page = html.read_text(encoding="utf-8")
    assert 'data-mono="1"' in page and '"mono": true' in page
    # lang.py：本文の字から日本語と決める。meta.lang があれば、それに従う
    sys.path.insert(0, str(SCRIPTS))
    import lang
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    assert lang.paper_lang(data) == "ja" and lang.plan(work, data)["mono"]
    data["meta"] = {"lang": "en"}
    assert lang.paper_lang(data) == "en"
    assert lang.paper_lang({"blocks": [{"type": "p", "html": "An English sentence."}]}) == "en"
