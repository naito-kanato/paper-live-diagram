# -*- coding: utf-8 -*-
"""言語の方針（論文と依頼の言語 → 訳すか・何語に・名前・表示）と、事前のコメント（穴と根）と、答える順番。"""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

from conftest import ASSETS, SCRIPTS, SHORT, export, fake_precomments, make_en_pdf, make_ja_pdf, run, write_json

sys.path.insert(0, str(SCRIPTS))
import lang  # noqa: E402
import livelib  # noqa: E402

JA = re.compile(r"[぀-ヿ一-鿿]")
# 答えの記法の印（書く側の印。どの言語の表示でも置きかえない）
MARKUP = ["{'要点':'pt','例':'ex','注':'nt','式':'fx'}", "(要点|例|注|式)", "(?:要点|例|注|式)", "・\\s*", "|・|"]


def strip_comments(t):
    """CSS・JS の注釈（/* */）だけを外す。HTML の注釈（<!-- -->）は外さない：骨組みの日本語の注釈は、英語のページの中にそのまま出る"""
    return re.sub(r"/\*.*?\*/", "", t, flags=re.S)


def settings(work, request, level="多少"):
    return run("next_step.py", work, "--start", "--request", request, "--level", level, "--no-live", "--downloads", work)


def paper(tmp_path, kind="en"):
    pdf = (make_en_pdf if kind == "en" else make_ja_pdf)(tmp_path / ("%s.pdf" % kind))
    work = tmp_path / "out" / "_paper_work"
    run("extract.py", pdf, work)
    write_json(work / "edits.json", {"meta": {"short": "x"}})
    run("extract.py", pdf, work, "--no-pages")
    return work


# ---------------------------------------------------------------- 言語の分かれ

@pytest.mark.parametrize("src,req,to,tr,name,ui,lab", [
    ("en", "ja", "ja", "ja.json", "s_原文と日本語訳.html", "ja", ("原文", "日本語訳")),
    ("ja", "ja", None, None, "s_本文.html", "ja", ("原文", "本文")),
    ("en", "en", None, None, "s_text.html", "en", ("Original", "Text")),
    ("ja", "en", "en", "en.json", "s_original_and_English.html", "en", ("Original", "English translation")),
    ("en", "fr", "fr", "fr.json", "s_original_and_French.html", "en", ("Original", "French translation")),
    ("de", "日本語", "ja", "ja.json", "s_原文と日本語訳.html", "ja", ("原文", "日本語訳")),
])
def test_language_plan(tmp_path, src, req, to, tr, name, ui, lab):
    write_json(tmp_path / "settings.json", {"request": req})
    p = lang.plan(tmp_path, {"meta": {"lang": src}, "blocks": []})
    assert (p["to"], p["tr"], p["ui"], p["mono"]) == (to, tr, ui, to is None)
    assert lang.html_name("s", p) == name and lang.labels(p) == lab


def test_language_detect_and_defaults(tmp_path):
    p = lambda text: lang.detect({"blocks": [{"type": "p", "html": text}]})
    assert p("振り子はゆっくりとエネルギーを失う。") == "ja"
    assert p("单摆在空气中慢慢失去能量。") == "zh"
    assert p("진자는 공기 중에서 천천히 에너지를 잃는다.") == "ko"
    assert p("Das Pendel verliert langsam Energie.") == "en"        # ラテン文字は en（meta.lang で直す）
    assert lang.norm("English") == lang.norm("en-US") == lang.norm("英語") == "en" and lang.norm("??") is None
    # settings.json のない作業フォルダは、日本語の依頼（前の版と同じ作り）
    p0 = lang.plan(tmp_path, {"meta": {"lang": "en"}, "blocks": []})
    assert p0["to"] == "ja" and not p0["settings"] and p0["level"] == "多少"


def test_start_writes_settings_and_says_them(tmp_path):
    work = paper(tmp_path)
    r = settings(work, "English", "beginner")
    assert json.loads((work / "settings.json").read_text(encoding="utf-8")) == {"request": "en", "level": "初学者", "delivery": "live"}
    assert "この設定で進めます" in r.out and "訳さない" in r.out and "初学者" in r.out and "x_text.html" in r.out
    r = settings(work, "ja")
    assert "英語 → 日本語 に全文を訳す" in r.out and "x_原文と日本語訳.html" in r.out and "多少" in r.out
    assert "glossary.md" in r.out          # 次の1手も一緒に出る
    assert run("next_step.py", work, "--start", "--request", "??", check=False).returncode != 0
    assert run("next_step.py", work, "--start", "--request", "ja", "--level", "??", check=False).returncode != 0


@pytest.mark.parametrize("request_lang,words", [("ja", ["初学者：", "多少：", "かなり："]), ("English", ["Beginner:", "Some:", "Expert:"])])
def test_start_without_level_asks_one_question(tmp_path, request_lang, words):
    """詳しさ（--level）が無い --start は、最初の【質問】（読む人の詳しさだけ。ボタンで1問・3択、依頼の言語で）と道具の読み替えを出し、
    settings.json は書かない（答えを受けてから --level を付けてもう一度）。paper.json が無くても出る（取り出しと並べられる）。
    ボタンの段の名前は --level で読める"""
    work = tmp_path / "_paper_work"
    r = run("next_step.py", work, "--start", "--request", request_lang)
    assert "最初の【質問】" in r.out and "1問・3択" in r.out and all(w in r.out for w in words)
    assert "Claude Code：【質問】＝AskUserQuestion" in r.out and "Codex：【質問】＝" in r.out
    assert "--level <答えの段>" in r.out and "この設定で進めます" in r.out and not (work / "settings.json").exists()
    for w in words:
        assert lang.norm_level(w.rstrip("：:")) in lang.LEVELS
    work = paper(tmp_path)
    run("next_step.py", work, "--start", "--request", "ja")
    assert not (work / "settings.json").exists()


def test_next_step_asks_for_settings_first(tmp_path):
    work = paper(tmp_path)
    (work / "edits.json").unlink()
    r = run("next_step.py", work, "--no-live", "--downloads", tmp_path)
    assert "1. 設定（settings.json がまだ）" in r.out and "--start --request" in r.out


def test_english_ui_has_no_japanese_left(tmp_path):
    """英語の依頼の英語の論文：訳なし・表示は英語。テンプレートとスクリプトの表示の文に、対訳の漏れがない"""
    work = paper(tmp_path)
    settings(work, "en")
    html = tmp_path / "out" / "x_text.html"
    r = run("build_html.py", work, html)
    assert "訳なし" in r.out
    page = html.read_text(encoding="utf-8")
    assert page.lower().startswith("<!doctype html>\n<html lang=\"en\"") and 'data-mono="1"' in page
    body = strip_comments(page)
    for m in MARKUP:
        body = body.replace(m, "")
    left = sorted(set(m.group(0) for m in re.finditer(r"[^\s'\"<>]*[぀-ヿ一-鿿][^\s'\"<>]*", body)))
    assert not left, "assets/ui_en.json に足りない表示の文：%s" % left[:20]


def test_ui_table_has_no_stale_entries():
    table = json.loads((ASSETS / "ui_en.json").read_text(encoding="utf-8"))
    src = (ASSETS / "template.html").read_text(encoding="utf-8") + (SCRIPTS / "build_html.py").read_text(encoding="utf-8")
    assert [k for k in table if k not in src] == []
    # JS の文字列を壊す引用符がない（置きかえの前と後で、引用符の数の偶奇が同じ）
    assert [k for k, v in table.items() if k.count("'") % 2 != v.count("'") % 2] == []


def test_japanese_paper_translated_for_english_request(tmp_path):
    """日本語の論文・英語の依頼：英語に訳す（en.json）。原文の側は lang=ja、訳の側は lang=en、札は English translation"""
    work = paper(tmp_path, "ja")
    settings(work, "en")
    r = run("next_step.py", work, "--no-live", "--downloads", tmp_path)
    assert "3. 訳す（en.json がまだ。日本語 → 英語）" in r.out
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    need = [b["id"] for b in data["blocks"] if b["type"] in livelib.TRANSLATE]
    write_json(work / "en_1.json", {b: "This is a test translation of 12 s and 5 percent." for b in need[:1]})
    write_json(work / "en_2.json", {b: "This is a test translation of 12 s and 5 percent." for b in need[1:]})
    r = run("check.py", work, check=False)
    assert "en.json にまとめました" in r.out and (work / "en_parts" / "en_1.json").exists()
    html = tmp_path / "out" / "x_original_and_English.html"
    run("build_html.py", work, html)
    page = html.read_text(encoding="utf-8")
    assert 'data-lang="en" aria-checked="false">Original<' in page and ">English translation</button>" in page
    assert re.search(r'class="t en" data-l="en" lang="ja"', page) and re.search(r'class="t ja" data-l="ja" lang="en"', page)


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_page_scripts_parse_in_both_languages(tmp_path, copy_full):
    """日本語・英語の表示のどちらでも、ページの JS が文法の誤りなく読める（対訳の置きかえで壊していない）"""
    work = paper(tmp_path)
    settings(work, "en")
    en = tmp_path / "out" / "x_text.html"
    run("build_html.py", work, en)
    for page in (en, copy_full["html"]):
        t = page.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", t, re.S)
        assert scripts
        for i, s in enumerate(scripts):
            js = tmp_path / ("s%d.js" % i)
            js.write_text(s, encoding="utf-8")
            r = subprocess.run(["node", "--check", str(js)], capture_output=True, timeout=60)
            assert r.returncode == 0, (page.name, r.stderr.decode("utf-8", "replace")[:400])


# 動かせる図の画面の言葉（jsfig.js の words()）。▶ の札と、囲んだときのつまみの値の区切り
JS_WORDS = {"ja": ("動かす・止める", "t=0.300、a=1.0"), "en": ("Play / pause", "t=0.300, a=1.0")}
WAVE_JS = ("PF.reg('wave',{w:4,h:3,params:[{id:'t',label:'t',min:0,max:1,step:0.01,value:0.3,show:false},"
           "{id:'a',label:'a',min:0,max:2,step:0.1,value:1,digits:1}],play:{id:'t',sec:4},"
           "draw(g,p){g.seg(0,1,4*p.t,1+p.a,{col:g.COL.blue,lw:g.LW.thin})}});")


def page_with_jsfig(copy_built, ui):
    """動かせる図の答えが1つある HTML（ui の表示の言語で）"""
    work = copy_built["work"]
    (work / "ans").mkdir(exist_ok=True)
    (work / "ans" / "wave.js").write_text(WAVE_JS, encoding="utf-8")
    write_json(work / "answers.json", {"#1": {"text": "答え。", "js": "ans/wave.js", "alt": "図"}})
    if ui == "en":
        settings(work, "en")
    page = copy_built["out"] / ("x_%s.html" % ui)
    run("build_html.py", work, page)
    return page


def probe_dom(page):
    from test_security import browsers
    for exe in browsers():
        prof = tempfile.mkdtemp(prefix="pld_words_")
        try:
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=" + prof,
                                "--virtual-time-budget=3000", "--dump-dom", page.as_uri()], capture_output=True, timeout=120)
            m = re.search(r'<pre id="probe">(.*?)</pre>', r.stdout.decode("utf-8", "replace"), re.S)
            if m:
                return json.loads(html.unescape(m.group(1)))
        except Exception:
            pass
        finally:
            shutil.rmtree(prof, ignore_errors=True)
    pytest.skip("ブラウザから DOM が返らなかった")


@pytest.mark.parametrize("ui", ["ja", "en"])
def test_jsfig_words_follow_page_language(copy_built, ui):
    """埋めこんだ部品：▶ の札とつまみの値の区切りが、ページの表示の言語になる（英語の表示に日本語の部品の言葉が残らない）"""
    from test_security import browsers
    if not browsers():
        pytest.skip("Edge も Chrome も見つからない")
    page = page_with_jsfig(copy_built, ui)
    probe = ("<script>addEventListener('load',function(){var r;try{var i=PF.build('wave','probe','','jsfig');"
             "document.body.appendChild(i.cv);r={play:i.btn.title,knobs:PF.snap(i.cv,200).knobs}}catch(e){r={err:String(e)}}"
             "var p=document.createElement('pre');p.id='probe';p.textContent=JSON.stringify(r);document.body.appendChild(p)})</script>")
    t = page.read_text(encoding="utf-8")
    page.write_text(t.replace("</body>", probe + "</body>"), encoding="utf-8")
    got = probe_dom(page)
    assert (got.get("play"), got.get("knobs")) == JS_WORDS[ui], got


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_jsfig_words_on_live_load(copy_built, tmp_path):
    """ライブ：部品をあとから読みこむ（/live/jsfig.js）ときも、読んだ直後にページの表示の言語の言葉を渡す"""
    page = page_with_jsfig(copy_built, "en").read_text(encoding="utf-8")
    words = page[page.index("  const JSW="):page.index("  function mountJs(")]
    live = re.search(r"  function liveLib\(\)\{.*", page).group(0)
    js = tmp_path / "live.js"
    js.write_text(
        "const fs=require('fs');global.window=global;const LIVE={};let got=null;"
        "global.document={createElement:()=>({}),head:{appendChild(sc){(0,eval)(fs.readFileSync(process.argv[2],'utf8'));"
        "const w=PF.words;PF.words=o=>{got=o;w(o)};sc.onload()}}};\n"
        + words + live + "\nliveLib().then(()=>console.log(JSON.stringify(got)));", encoding="utf-8")
    r = subprocess.run(["node", str(js), str(ASSETS / "jsfig.js")], capture_output=True, timeout=60)
    got = json.loads(r.stdout.decode("utf-8") or "null")
    assert got and (got["play"], got["sep"]) == ("Play / pause", ", "), r.stderr.decode("utf-8", "replace")[:400]


# ---------------------------------------------------------------- 事前のコメント

def test_precomments_put_in_like_user_comments(copy_full):
    work = copy_full["work"]
    d = json.loads((work / "comments" / ("%s_ai_precomments.json" % SHORT)).read_text(encoding="utf-8"))
    assert livelib.valid_export(d, SHORT)
    ai = [c for c in d["comments"] if livelib.is_ai(c)]
    # 番号は本文の順（根の問いでも先にしない。ページの一覧は本文の順に並ぶ。答える順は livelib が根の印で決める）
    assert [c["id"] for c in ai] == ["ai-H1", "ai-R1", "ai-H2"] and [c["n"] for c in ai] == [1, 2, 3]
    h1, r1, h2 = ai
    assert r1["root"] and r1["block"] == h1["block"] and r1["core"] and r1["holes"] == ["H1", "H2"]
    assert h1["kind"] == "text" and h1["lang"] == "ja" and h1["quote"] == "試しの訳"      # 訳の側の語句
    assert h2["kind"] == "block"
    page = copy_full["html"].read_text(encoding="utf-8")
    seed = json.loads(re.search(r"^const SEED=(.*);", page, re.M).group(1).replace("<\\/", "</"))
    assert [c["id"] for c in seed] == ["ai-H1", "ai-R1", "ai-H2"]             # ファイルで開いても出る
    assert "aiTag(c)" in page and "AI の問い（土台）" in page


@pytest.mark.parametrize("change,msg", [
    (lambda h, r: r.update(roots=[]), "根の問いがない"),
    (lambda h, r: h["holes"][0].update(quote="どこにもない語句"), "に見つからない"),
    (lambda h, r: h["holes"][0].update(block="b999"), "block b999 が本文にない"),
    (lambda h, r: h.update(level="かなり"), "設定の詳しさ「多少」と違う"),
    (lambda h, r: r["roots"][0].update(holes=["H9"]), "無い穴を指す"),
    (lambda h, r: h["holes"][1].update(comment=""), "H2：comment が空"),
])
def test_precomments_stop(copy_built, change, msg):
    work = copy_built["work"]
    fake_precomments(work)
    h = json.loads((work / "holes.json").read_text(encoding="utf-8"))
    r = json.loads((work / "roots.json").read_text(encoding="utf-8"))
    change(h, r)
    write_json(work / "holes.json", h)
    write_json(work / "roots.json", r)
    out = run("precomments.py", work, check=False)
    assert out.returncode == 1 and msg in out.out, out.out
    assert not (work / "comments" / ("%s_ai_precomments.json" % SHORT)).exists()


def test_limiting_words_in_core_are_listed_not_stopped(copy_built):
    """根の芯の「だけ・必ず…」は ⚠ で並べるだけ（語だけでは範囲を限るかが決まらない。「雑音だけで偶然そろう」でも当たり、
    ✘ で止めると2回とも誤りだった）。事前のコメントは入る"""
    work = copy_built["work"]
    fake_precomments(work)
    r = json.loads((work / "roots.json").read_text(encoding="utf-8"))
    r["roots"][0]["core"] = "雑音だけで偶然そろう見込みが小さいので、信号とみなせる"
    write_json(work / "roots.json", r)
    out = run("precomments.py", work)
    assert "⚠ R1：芯に「だけ」がある" in out.out and "✘ 0" in out.out, out.out
    assert (work / "comments" / ("%s_ai_precomments.json" % SHORT)).exists()


def test_precomments_keep_user_comments_and_numbers(copy_built):
    """前からある読む人のコメントは残し、番号は前のコメントと答えのどれよりも大きく"""
    work = copy_built["work"]
    b = json.loads((work / "paper.json").read_text(encoding="utf-8"))["blocks"][3]["id"]
    write_json(work / "comments" / "u_コメント.json", export([{"id": "c7", "n": 7, "block": b, "kind": "block", "comment": "なぜ？"}]))
    write_json(work / "answers.json", {"#9": "前の答え"})
    fake_precomments(work)
    run("precomments.py", work)
    d = json.loads((work / "comments" / ("%s_ai_precomments.json" % SHORT)).read_text(encoding="utf-8"))
    assert [(c["id"], c["n"]) for c in d["comments"]] == [("c7", 7), ("ai-H1", 10), ("ai-R1", 11), ("ai-H2", 12)]
    assert "そのまま" in run("precomments.py", work).out           # 2回目は足さない


def test_holes_only_check(copy_built):
    work = copy_built["work"]
    fake_precomments(work)
    (work / "roots.json").unlink()
    assert run("precomments.py", work, "--holes").returncode == 0
    assert "roots.json がない" in run("precomments.py", work, check=False).out


# ---------------------------------------------------------------- 手順の順と、答える順番

def test_steps_order_with_precomments(copy_built, tmp_path):
    """HTML → 穴探し → 根 → precomments → 作り直す → 渡す（事前のコメントは渡したあとで答える）"""
    work = copy_built["work"]
    args = ("--no-live", "--downloads", tmp_path)
    nxt = lambda: run("next_step.py", work, *args).out
    assert "穴探しの担当" in nxt() and "guide.py steps 5b" in nxt()
    r = run("check_done.py", work, *args, check=False)
    assert r.returncode == 1 and "✘ 事前のコメント：まだ入れていない" in r.out
    fake_precomments(work)
    (work / "roots.json").unlink()
    assert "根の担当" in nxt()
    fake_precomments(work)
    assert "precomments.py" in nxt()
    run("precomments.py", work)
    out = nxt()
    assert "✔ 5b. 事前のコメント（3 件・根の問い 1）" in out and "build_html.py" in out
    run("build_html.py", work, copy_built["html"])
    out = nxt()
    assert "次：渡す" in out and "完成品ができました" in out and "事前のコメント 3 件：渡したあとで答える" in out
    r = run("check_done.py", work, *args)
    assert "✔ 事前のコメント：3 件・根の問い 1" in r.out and "まだ答えていない事前のコメント 3 件" in r.out


def test_user_comments_first_then_ai_one_by_one():
    cs = [{"id": "ai-H1", "n": 1, "by": "ai"}, {"id": "ai-R1", "n": 2, "by": "ai", "root": True},
          {"id": "c3", "n": 3, "replies": [{"id": "r1", "n": 1}]}]
    assert livelib.todo_split(cs, {}) == (["#3", "#3-1"], ["#2", "#1"])       # 根の問いが先
    assert livelib.pick(cs, {}) == ["#3", "#3-1"]                              # 読む人のコメントが先
    assert livelib.pick(cs, {"#3": "a", "#3-1": "b"}) == ["#2"]                # なければ事前のコメントを1件
    assert livelib.pick(cs, {"#3": "a", "#3-1": "b", "#2": "c"}) == ["#1"]
    # 事前のコメントへの追加のコメントは、読む人の物
    cs[0]["replies"] = [{"id": "r2", "n": 1}]
    assert livelib.pick(cs, {"#3": "a", "#3-1": "b"}) == ["#1-1"]


def test_comments_read_follows_the_order(copy_full, tmp_path):
    work = copy_full["work"]
    r = run("comments_read.py", work, "--downloads", tmp_path)
    # 番号は本文の順で、根の問いは #2。答える順は根が先（番号の順ではない）
    assert "今回出すのは #2" in r.out and "根の問い" in r.out and "芯:" in r.out
    assert "## #1" not in r.out and "## #3" not in r.out
    write_json(work / "answers.json", {"#2": {"text": "根の答え。", "src": ["文献1"]}})
    r = run("comments_read.py", work, "--downloads", tmp_path)
    assert "今回出すのは #1" in r.out and "穴のメモ" in r.out


def test_root_answers_need_sources(copy_full):
    work = copy_full["work"]
    write_json(work / "answers_add.json", {"#2": "根の答え（出典なし）。"})
    r = run("answers_add.py", work, "--dry", check=False)
    assert r.returncode == 1 and "根の問いへの答えに出典（src）がない" in r.out
    write_json(work / "answers_add.json", {"#2": {"text": "根の答え。", "src": "文献1"}})
    assert "src は文字列の一覧にする" in run("answers_add.py", work, "--dry", check=False).out
    write_json(work / "answers_add.json", {"#2": {"text": "根の答え。", "src": ["文献1", "https://example.org/a"]},
                                           "#1": "穴の答え（出典なしでよい）。"})
    assert run("answers_add.py", work, "--dry").returncode == 0


def test_sources_are_one_closed_fold():
    """出典の出し方は ansSrc の1か所：閉じた details（open を付けない）。答えの本文の下に、どの答えでも同じに"""
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    assert t.count("function ansSrc(") == 1 and t.count("+ansSrc(a)") == 1
    m = re.search(r"function ansSrc\(a\)\{.*?\n.*?\}", t)
    assert '<details class="src">' in m.group(0) and " open" not in m.group(0)
    assert "+ansSrc(a)};" in t       # ansBody（一覧の答えの箱の中身）の終わりに付く
