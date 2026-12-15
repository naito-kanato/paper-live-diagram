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
