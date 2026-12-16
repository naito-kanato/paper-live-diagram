# -*- coding: utf-8 -*-
"""見本（examples/gw150914）が今のスクリプトで作れること。見本づくりで見つけた不具合の直し：
split の数の上限・APS の字形の化け・見出しのない参考文献と [41] の引用・段の中ほどの節の見出し・答えの式の命令"""
import json
import re
import shutil
import subprocess
import sys

import pytest

from conftest import ASSETS, ROOT, SCRIPTS, fake_ja, run, write_json

EX = ROOT / "examples" / "gw150914"
HTML_NAME = "Abbott2016_GW150914_原文と日本語訳.html"

sys.path.insert(0, str(SCRIPTS))
import glyphs  # noqa: E402


def consts(page):
    """HTML に埋めこんだ定数（ANS・ANST・REFS・SEED）"""
    out = {}
    for name in ("ANS", "ANST", "REFS", "SEED"):
        m = re.search(r"^const %s=(.*);" % name, page, re.M)
        out[name] = json.loads(m.group(1).replace("<\\/", "</"))
    return out


# ---------------------------------------------------------------- 見本

def test_example_builds_with_current_scripts(tmp_path):
    ex = tmp_path / "gw150914"
    shutil.copytree(EX, ex)
    work = ex / "_paper_work"
    log0 = (work / "answers_log.json").read_text(encoding="utf-8")
    r = run("check.py", work)
    assert "訳 63/63 ブロック・✘ 0" in r.out
    out = ex / "new.html"
    r = run("build_html.py", work, out)
    assert "訳 63/63" in r.out and "事前のコメント 18" in r.out and "！" not in r.out
    page = out.read_text(encoding="utf-8")
    c = consts(page)
    # 事前のコメント 18 件（根の問い 3・穴の問い 15）の答えが、全部「今回の回答」（同じ時刻）
    assert sorted(c["ANS"], key=lambda k: int(k[1:])) == ["#%d" % i for i in range(1, 19)]
    assert sorted(c["ANST"]) == sorted(c["ANS"]) and len(set(c["ANST"].values())) == 1
    assert (work / "answers_log.json").read_text(encoding="utf-8") == log0      # 記録は書きかわらない
    # 事前のコメントは HTML に入っている（はじめて開いたときに出る）。根の問いの答えには出典がある
    assert len(c["SEED"]) == 18 and all(x.get("by") == "ai" for x in c["SEED"])
    roots = [x["n"] for x in c["SEED"] if x.get("root")]
    assert len(roots) == 3 and all(c["ANS"]["#%d" % n].get("src") for n in roots)
    assert json.loads((work / "settings.json").read_text(encoding="utf-8"))["level"] == "多少"
    # 参考文献 118 件に番号があり、本文の [41] がつながる
    assert sorted(map(int, c["REFS"])) == list(range(1, 119))
    assert re.search(r'\[<a class="cite" href="#b\d+">41</a>\]', page)
    # リポジトリの HTML は、今のスクリプトで作ったものと同じ（作った時刻と、作業フォルダの場所の印だけが違う）
    same = lambda s: re.sub(r'"work": "[0-9a-f]+"', '"work": ""', re.sub(r'"built": \d+', '"built": 0', s))
    assert same(page) == same((EX / HTML_NAME).read_text(encoding="utf-8")), "見本の HTML を作り直す（examples/README.md）"


def test_example_has_no_local_traces():
    for p in EX.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".md", ".py", ".js"):
            text = p.read_text(encoding="utf-8")
            assert not re.search(r"[A-Za-z]:[\\/]+Users|/home/|OneDrive", text), p
            assert "paper-html" not in text, p
    assert json.loads((EX / "_paper_work" / "paper.json").read_text(encoding="utf-8"))["pdf"] == "Abbott2016_PRL116_061102.pdf"


# ---------------------------------------------------------------- split の数

def test_split_has_no_limit():
    sys.path.insert(0, str(SCRIPTS))
    import extract
    text = " ".join("[%d] Ref %d." % (i, i) for i in range(1, 31))
    data = {"blocks": [{"id": "b001", "type": "p", "page": 1, "bbox": [0, 0, 1, 1], "html": text},
                       {"id": "b001c", "type": "p", "page": 1, "bbox": [0, 0, 1, 1], "html": "already here"}],
            "figures": []}
    warn = extract.apply_edits(data, {"split": {"b001": ["[%d] " % i for i in range(2, 31)]}})
    assert not warn
    ids = [b["id"] for b in data["blocks"]]
    assert len(ids) == len(set(ids)) == 31
    assert ids[:3] == ["b001", "b001a", "b001b"]               # a〜h は前と同じ
    assert "b001c" in ids and ids.count("b001c") == 1          # 前からある ID とは重ねない
    assert "b001aa" in ids                                     # z のあとは aa
    assert extract.piece_id("b9", 0) == "b9a" and extract.piece_id("b9", 25) == "b9z" and extract.piece_id("b9", 26) == "b9aa"


# ---------------------------------------------------------------- 字形の化け

APS = [{"id": "b1", "type": "p", "html": "the total mass M ¼ m<sub>1</sub> þ m<sub>2</sub> and ρðtÞ is 2GM=c<sup>2</sup>"},
       {"id": "b2", "type": "p", "html": "z ¼ 0.09<sup>þ0.03</sup> with η<sub>c</sub> ¼ 2E<sub>c</sub>=ð1 þ E<sub>n</sub>=E<sub>c</sub>Þ"},
       {"id": "b3", "type": "ref", "html": "[31] Report, 1989, https://tds.example.org/ql/? c=11247."},
       {"id": "b4", "type": "p", "html": "pffiffiffiffiffiffi η<sub>c</sub> and ˆρ<sub>c</sub>"}]


def test_glyphs_fixed_in_aps_paper():
    blocks = json.loads(json.dumps(APS))
    aps, fixed, left = glyphs.apply(blocks)
    h = {b["id"]: b["html"] for b in blocks}
    assert aps
    assert h["b1"] == "the total mass M = m<sub>1</sub> + m<sub>2</sub> and ρ(t) is 2GM/c<sup>2</sup>"
    assert h["b2"] == "z = 0.09<sup>+0.03</sup> with η<sub>c</sub> = 2E<sub>c</sub>/(1 + E<sub>n</sub>/E<sub>c</sub>)"
    assert "c=11247" in h["b3"]                               # URL の = は残す
    assert set(left) == {"b4"} and any("根号" in x for x in left["b4"]) and any("ハット" in x for x in left["b4"])
    assert fixed["¼→="] == 3 and fixed["þ→+"] == 3


def test_glyphs_left_alone_in_other_papers():
    plain = [{"id": "b1", "type": "p", "html": "About ¼ of the samples were cut at x=2 by Guðmundsson and Þórsson."},
             {"id": "b2", "type": "p", "html": "We set a = b and c=d in the code."}]
    blocks = json.loads(json.dumps(plain))
    aps, fixed, left = glyphs.apply(blocks)
    assert not aps and not fixed and not left
    assert [b["html"] for b in blocks] == [b["html"] for b in plain]
    # APS 型の論文でも、4分の1（¼ of）と語の中の þ ð Þ は直さない
    h, n = glyphs.fix_html("about ¼ of them, Þórsson and Guðmundsson")
    assert h == "about ¼ of them, Þórsson and Guðmundsson" and not n


def test_check_reports_glyph_suspects(copy_built):
    work = copy_built["work"]
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    b = next(b for b in data["blocks"] if b["type"] == "p")
    b["html"] += " pffiffiffiffiffiffi x"
    write_json(work / "paper.json", data)
    r = run("check.py", work, check=False)
    assert "字形の化けの疑い" in r.out and b["id"] in r.out


# ---------------------------------------------------------------- 見出しのない参考文献・節の見出し

def make_prl_like_pdf(path):
    """2段組み。左の段の中ほどに太字でない節の見出し「I. INTRODUCTION」、本文に [1]・[2,3]・[1–3] の引用、
    2頁目に「References」の見出しのない参考文献 [1]〜[4]（小さい字）"""
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    L, R = (60, 290), (305, 535)

    def box(col, y, text, size=10, h=300):
        rc = page.insert_textbox(fitz.Rect(col[0], y, col[1], y + h), text, fontsize=size, fontname="helv")
        return y + h - rc

    y = box(L, 60, "This short note tests how references without a heading are found in a two column page. "
                   "The layout follows the style of a letter journal.") + 14
    page.insert_text((L[0] + 75, y + 8), "I. INTRODUCTION", fontsize=10, fontname="helv")
    y += 22
    y = box(L, y, "Waves were predicted long ago [1] and searched for with many detectors [2,3]. The first direct "
                  "detection was reported only recently [1-3], after decades of work on the instruments.") + 8
    box(R, 60, "The rest of the note describes the analysis in more detail. Each step uses only public data and the "
               "methods described in the cited papers [4]. We thank the readers for their patience.")
    page = doc.new_page(width=595, height=842)
    y = 60
    for i, t in enumerate(["A. Author, J. Test Phys. 1, 10 (1916).", "B. Author and C. Author, Test Lett. 2, 20 (1960).",
                           "D. Author, Rev. Test. 3, 30 (2000).", "E. Author et al., arXiv:1602.03837."], 1):
        y = box(L, y, "[%d] %s" % (i, t), size=8, h=60) + 3
    doc.save(str(path))
    return path


def test_references_without_heading_and_section_heads(tmp_path):
    pdf = make_prl_like_pdf(tmp_path / "letter.pdf")
    work = tmp_path / "out" / "_paper_work"
    run("extract.py", pdf, work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    refs = [b for b in data["blocks"] if b["type"] == "ref"]
    assert [b.get("n") for b in refs] == [1, 2, 3, 4]
    heads = [(b["type"], b["html"]) for b in data["blocks"] if b["type"] in ("h2", "h3")]
    assert ("h2", "I. INTRODUCTION") in heads
    write_json(work / "ja.json", fake_ja(work))
    html = tmp_path / "out" / "x.html"
    run("build_html.py", work, html)
    page = html.read_text(encoding="utf-8")
    ids = {b["n"]: b["id"] for b in refs}
    assert '[<a class="cite" href="#%s">1</a>]' % ids[1] in page
    assert '[<a class="cite" href="#%s">2,3</a>]' % ids[2] in page
    assert '[<a class="cite" href="#%s">1-3</a>]' % ids[1] in page
    assert not re.search(r'class="blk ref"[^>]*>.*?<a class="cite"', page)     # 文献の頭の [1] はリンクにしない
    assert "a.cite" in page


# ---------------------------------------------------------------- 答えの式

MATH = ("$\\hat{\\rho}_c$ と $\\dot{f}$、$\\mathcal{M} \\approx 30\\,M_\\odot$、"
        "$\\bar{x}$ $\\tilde{h}$ $\\ddot{x}$ $\\vec{v}$")


def test_answer_math_accents_and_symbols(copy_built):
    work = copy_built["work"]
    write_json(work / "answers_add.json", {"#1": MATH})
    r = run("answers_add.py", work, "--dry", check=False)
    assert "✘ 0" in r.out and not re.search(r"^✘", r.out, re.M), r.out


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_template_typesets_accents_and_symbols(tmp_path):
    js = tmp_path / "m.js"
    js.write_text(
        "const fs=require('fs');const t=fs.readFileSync(process.argv[2],'utf8');"
        "const a=t.indexOf('  const MSYM='),b=t.indexOf('  const ansTxt=');"
        "const esc=s=>String(s).replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]));"
        "const f=new Function('esc',t.slice(a,b)+'\\nreturn ansMath;')(esc);"
        "console.log(JSON.stringify(process.argv.slice(3).map(x=>f(x,false))));", encoding="utf-8")
    cases = ["\\mathcal{M}", "M_\\odot", "\\hat{\\rho}", "\\dot{f}", "\\ddot{x}", "\\tilde{h}", "\\bar{x}", "\\vec{v}"]
    r = subprocess.run(["node", str(js), str(ASSETS / "template.html")] + cases, capture_output=True, timeout=60)
    out = json.loads(r.stdout.decode("utf-8"))
    assert "<mi>ℳ</mi>" in out[0]
    assert "<mo>⊙</mo>" in out[1]
    for o, mark in zip(out[2:], "ˆ˙¨˜¯→"):
        assert '<mover accent="true">' in o and mark in o, o
    assert not any("<mtext>\\" in o for o in out), out


def test_math_commands_match_template():
    """取りこむときに許す式の命令（answers_add.py の MATH_CMD）と、ページが組める命令（template.html の ansMath）は同じ一覧。
    片方だけに足すと、取りこめるのに組めない（\\foo のまま出る）か、組めるのに取りこめない"""
    sys.path.insert(0, str(SCRIPTS))
    import answers_add
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    t = t[t.index("  const MSYM="):t.index("  const ansTxt=")]

    def keys(name):
        return set(re.findall(r"([A-Za-z]+):'", re.search(r"const %s=\{(.*?)\};" % name, t, re.S).group(1)))
    page = keys("MSYM") | keys("MOP") | keys("MACC")
    page |= set(re.findall(r"'([a-z]+)'", re.search(r"const MFN=new Set\(\[(.*?)\]\)", t).group(1)))
    page |= set(re.findall(r"v==='([A-Za-z]+)'", t))                                       # frac sqrt overline left quad …
    page |= set(re.search(r"\\\\\((text\|mathrm[^)]*)\)", t).group(1).split("|"))        # text mathrm mathit …
    page |= set(re.search(r"\\\\\(\?:(mathcal\|mathscr)\)", t).group(1).split("|"))
    assert page == answers_add.MATH_CMD, (sorted(page - answers_add.MATH_CMD), sorted(answers_add.MATH_CMD - page))


def test_try_sample_opens_a_copy_and_leaves_the_example_unchanged():
    """tools/try_sample.py：見本を一時のフォルダに写してライブで出し、アドレスと止め方を出す。リポジトリの見本は書き換えない
    （前は examples/README.md の命令が、見本の HTML を書き換え comments/live.json を増やし、クローンが変更ありになった）"""
    import os
    import time
    import urllib.request
    from pathlib import Path
    before = {p.relative_to(EX): (p.stat().st_size, p.stat().st_mtime_ns) for p in EX.rglob("*") if p.is_file()}
    p = subprocess.Popen([sys.executable, str(ROOT / "tools" / "try_sample.py"), "--no-open"], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    lines, work = [], None
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < 60:
            ln = p.stdout.readline().decode("utf-8", "replace")
            if not ln:
                break
            lines.append(ln)
            if ln.strip().startswith("写し"):
                break
        out = "".join(lines)
        assert "Ctrl+C" in out, out
        url = re.search(r"http://localhost:\d+/", out).group(0).replace("localhost", "127.0.0.1")
        work = re.search(r"写し: (.+?)（", out).group(1).strip()
        assert EX.resolve() not in Path(work).resolve().parents     # 写しは見本の外
        with urllib.request.urlopen(url, timeout=10) as r:
            assert b"/live/state" in r.read()
    finally:
        if work:
            subprocess.run([sys.executable, str(SCRIPTS / "live_server.py"), str(Path(work) / "_paper_work"),
                            "--stop"], capture_output=True, timeout=30)
        if p.poll() is None:
            p.kill()
        p.wait(15)
    after = {q.relative_to(EX): (q.stat().st_size, q.stat().st_mtime_ns) for q in EX.rglob("*") if q.is_file()}
    assert after == before
    if work:
        shutil.rmtree(Path(work).parent, ignore_errors=True)
