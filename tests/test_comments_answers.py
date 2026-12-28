# -*- coding: utf-8 -*-
"""コメントを拾う（comments_read.py）・答えを取りこむ（answers_add.py）・答えの入った HTML"""
import json
import re

from PIL import Image

from conftest import SKILL, export, run, write_json


def first_p(work):
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    return next(b["id"] for b in data["blocks"] if b["type"] == "p")


def comments(work):
    b = first_p(work)
    return [
        {"id": "c1", "n": 1, "block": b, "kind": "text", "lang": "en", "quote": "pendulum", "comment": "これは何？"},
        {"id": "c2", "n": 2, "block": b, "kind": "text", "lang": "ja", "quote": "訳", "comment": "なぜ指数関数で減る？"},
        {"id": "c3", "n": 3, "block": b, "kind": "block", "comment": "この段落の要点は？",
         "replies": [{"id": "r1", "n": 1, "comment": "もう少し詳しく", "of": "#3 の答え"}]},
    ]


def test_comments_read_shows_only_unanswered(copy_built, tmp_path):
    work = copy_built["work"]
    dl = tmp_path / "dl"
    write_json(dl / "x_コメント.json", export(comments(work)))
    write_json(work / "answers.json", {"#1": "振り子のこと。", "#3": "減り方の速さを測った、という話。"})
    r = run("comments_read.py", work, "--downloads", dl)
    assert "まだ答えていないもの 2 件" in r.out
    assert "## #2" in r.out and "## #1　" not in r.out
    assert re.search(r"↳ 追加 #3-1　id=r1　【未回答】", r.out)
    # 書き出しはダウンロードフォルダから作業フォルダへ移る
    assert not list(dl.glob("*.json")) and list((work / "comments").glob("x_コメント_*.json"))
    r = run("comments_read.py", work, "--downloads", dl, "--all")
    assert "## #1" in r.out
    r = run("comments_read.py", work, "--figs")
    assert "これまでの答えの図 0 枚" in r.out


def test_answers_add_flow(copy_built, tmp_path):
    work = copy_built["work"]
    write_json(work / "comments" / "x_コメント_1.json", export(comments(work)))
    add = work / "answers_add.json"

    write_json(add, {"#2": "摩擦の力が、そのときの速さに比例するから。"})
    r = run("answers_add.py", work)
    assert "まだ答えのないコメント 3 件" in r.out
    assert json.loads((work / "answers.json").read_text(encoding="utf-8"))["#2"].startswith("摩擦")

    # 同じキーに別の答え：--replace がなければ止まる
    write_json(add, {"#2": "言い直した答え。"})
    r = run("answers_add.py", work, check=False)
    assert r.returncode == 1 and "前の答えがある" in r.out
    run("answers_add.py", work, "--replace")
    assert json.loads((work / "answers.json").read_text(encoding="utf-8"))["#2"] == "言い直した答え。"

    # あとから図を足す（--fig）：文はそのまま
    (work / "ans").mkdir(exist_ok=True)
    Image.new("RGB", (120, 80), "white").save(work / "ans" / "decay.png")
    r = run("answers_add.py", work, "--fig", "#2", "decay", "--alt", "振れ幅が減っていく略図。")
    v = json.loads((work / "answers.json").read_text(encoding="utf-8"))["#2"]
    assert v == {"text": "言い直した答え。", "fig": "ans/decay.png", "alt": "振れ幅が減っていく略図。"}

    # 動かせる図を確かめる前に --fig：⚠ を出して js だけ付く
    write_json(add, {"#1": "振り子のこと。"})
    run("answers_add.py", work)
    (work / "ans" / "swing.js").write_text("/* 試し */", encoding="utf-8")
    r = run("answers_add.py", work, "--fig", "#1", "swing", "--alt", "動かせる図。")
    assert "⚠" in r.out and "まだ確かめていない動かせる図" in r.out
    v = json.loads((work / "answers.json").read_text(encoding="utf-8"))["#1"]
    assert v["js"] == "ans/swing.js" and "fig" not in v

    # 追加のコメントの番号でも、id でも答えられる。全部答えると、その旨が出る
    write_json(add, {"#3": "要点は、減り方が指数関数だということ。", "r1": "時間がたつほど、減る量も小さくなる。"})
    r = run("answers_add.py", work)
    assert "書き出しのコメントは全部答え済み" in r.out

    # 作り直した HTML に、答えと図が入る
    html = copy_built["html"]
    r = run("build_html.py", work, html)
    page = html.read_text(encoding="utf-8")
    assert "言い直した答え。" in page and "ans/decay.png" in page and "data:image/png;base64," in page
    assert "まだ確かめていません" in r.out          # 確かめていない動かせる図を知らせる
    assert (work / "answers_log.json").exists()


def test_answers_add_rejects_bad(copy_built):
    work = copy_built["work"]
    add = work / "answers_add.json"
    cases = [
        ({"#1": ""}, "答えの文が空"),
        ({"#1": {"text": "図つき", "fig": "ans/none.png", "alt": "x"}}, "図のファイルがない"),
        ({"#1": "式 $x_0 の閉じ忘れ"}, "$ の数が合わない"),
        ({"#1": "[式] \\frac{a}{b"}, "{ } が閉じていない"),
        ({"#1": "[式] \\foo{a}"}, "ページが組めない式の命令"),
    ]
    for obj, msg in cases:
        write_json(add, obj)
        r = run("answers_add.py", work, "--dry", check=False)
        assert r.returncode == 1 and msg in r.out, (obj, r.out)
    assert not (work / "answers.json").exists()


def test_answer_notation_in_guide_passes(copy_built):
    """references/answer-forms.md に「使える」と書いた印と数式は、どれも answers_add.py を ✘・⚠ なしで通る"""
    work = copy_built["work"]
    md = (SKILL / "references" / "answer-forms.md").read_text(encoding="utf-8")
    marks = ["【見出し】", "〈小見出し〉", "[式] v = x", "文の中の $v$。", "・箇条", "　・2段目", "1. 番号", "| A | B |", "| 1 | 2 |",
             "[要点] 要点", "[例] 例", "[注] 注", "**語**：説明"]
    for m in ("`【見出し】`", "`〈小見出し〉`", "`[式] 式`", "`$式$`", "`・文`", "`1. 文`", "`[要点] 文`", "`[例] 文`", "`[注] 文`", "`**語**`", "`src`"):
        assert m in md, m
    maths = md[md.index("## 2. 数式の書き方"):md.index("JSON に書くとき")]
    cmds = sorted(set(re.findall(r"\\([A-Za-z]+)", maths)) - {"left", "right"})
    assert {"frac", "sqrt", "varphi", "mathrm", "text", "hat"} <= set(cmds), cmds
    text = "\n".join(["1文目で答える。", ""] + marks + ["[式] \\%s{a}" % c for c in cmds] + ["[式] \\left( a \\right)"])
    write_json(work / "answers_add.json", {"#1": text, "#2": "長い答え。" * 150})      # 長いだけでは ⚠ を出さない（形は書く人が決める）
    r = run("answers_add.py", work, "--dry", check=False)
    assert r.returncode == 0 and "✘ 0・⚠ 0" in r.out, r.out


def test_answer_rules_kept_short():
    """答え方の決まりは短く保つ。使っていて出た声から来た決まりは、短くしても消さない。質問の種類ごとの型・例は置かない"""
    ref = SKILL / "references"
    ans = (ref / "answers.md").read_text(encoding="utf-8")
    fig = (ref / "figures.md").read_text(encoding="utf-8")
    how = ans[ans.index("### 書き方"):ans.index("### 訳の指摘")]
    for s in ("長さは中身で決める", "つながった文", "組んで出す", "前の答えの言葉と記号をそのまま使う", "毎回書かない", "推し量って書かない"):
        assert s in how, s
    assert "直す前にユーザーに聞く" in ans and "### 事前のコメント" in ans
    assert "短い答えにも付ける" in fig and "400px" in fig and "300px" in fig
    assert "```例" not in (ref / "answer-forms.md").read_text(encoding="utf-8")


def test_answers_add_stops_on_unreadable_answers(copy_built):
    """answers.json があるのに読めない（壊れた・同期の途中）ときは、空とみなして上書きしない（前の答えが消える）"""
    work = copy_built["work"]
    broken = '{"#1": "前の答え", "#2": "もう1つの答え"'          # 閉じていない
    (work / "answers.json").write_text(broken, encoding="utf-8")
    write_json(work / "answers_add.json", {"#3": "新しい答え。"})
    for args in ((), ("--dry",)):
        r = run("answers_add.py", work, *args, check=False)
        assert r.returncode != 0 and "answers.json が読めません" in r.err, r.out + r.err
        assert (work / "answers.json").read_text(encoding="utf-8") == broken
    # {キー: 答え} の形でないものも、上書きしない
    (work / "answers.json").write_text('["#1"]', encoding="utf-8")
    r = run("answers_add.py", work, check=False)
    assert r.returncode != 0 and (work / "answers.json").read_text(encoding="utf-8") == '["#1"]'


def test_answers_add_uses_this_papers_export(copy_built):
    """キーの確かめは、この論文の書き出しだけで（別の論文の新しい書き出しを拾わない）。読めない書き出しは ⚠ で知らせる"""
    work = copy_built["work"]
    write_json(work / "comments" / "a_コメント.json", export(comments(work)))
    other = export([{"id": "x9", "n": 9, "block": "b001", "kind": "block", "comment": "別の論文"}], doc="another_paper")
    write_json(work / "comments" / "b_コメント.json", other)
    (work / "comments" / "c_コメント.json").write_text('{"format": "paper-comments"', encoding="utf-8")
    import os
    import time
    for i, n in enumerate(("a", "b", "c")):           # c がいちばん新しい（読めない）、b は別の論文
        t = time.time() + i
        os.utime(work / "comments" / ("%s_コメント.json" % n), (t, t))
    write_json(work / "answers_add.json", {"#1": "答え。"})
    r = run("answers_add.py", work)
    assert "読めない書き出し：c_コメント.json" in r.out, r.out
    assert "このキーのコメントがない" not in r.out           # a の #1 に当たる（b の #9 ではない）
    assert "まだ答えのないコメント 3 件: #2・#3・#3-1" in r.out, r.out


def test_first_rebuild_after_live_answers_marks_all_as_this_time(copy_built):
    """はじめての作業フォルダで、ライブのように1件ずつ取りこんでから最初に作り直すと、取りこんだ答えが全部「今回の回答」。
    前は answers_log.json が無いと、answers_add.json に残った最後の1件だけを今回にし、残りを時刻なしにしていた"""
    work, html = copy_built["work"], copy_built["html"]
    assert not (work / "answers_log.json").exists()      # 答えの入った作り直しは、まだ無い
    write_json(work / "comments" / "x_コメント_1.json", export(comments(work)))
    for key, text in (("#1", "振り子のこと。"), ("#2", "摩擦の力が速さに比例するから。"), ("#3", "減り方が指数関数だということ。")):
        write_json(work / "answers_add.json", {key: text})
        run("answers_add.py", work)
    run("build_html.py", work, html)
    page = html.read_text(encoding="utf-8")
    anst = json.loads(re.search(r"^const ANST=(.*);", page, re.M).group(1))
    assert sorted(anst) == ["#1", "#2", "#3"] and len(set(anst.values())) == 1 and all(anst.values()), anst
    # 次の作り直しで足した答えだけが、新しい「今回」になる
    log0 = json.loads((work / "answers_log.json").read_text(encoding="utf-8"))
    import time
    time.sleep(1.1)
    write_json(work / "answers_add.json", {"r1": "時間がたつほど、減る量も小さくなる。"})
    run("answers_add.py", work)
    run("build_html.py", work, html)
    anst = json.loads(re.search(r"^const ANST=(.*);", html.read_text(encoding="utf-8"), re.M).group(1))
    newest = max(anst.values())
    assert [k for k, t in anst.items() if t == newest] == ["r1"], anst
    assert all(anst[k] == log0[k]["t"] for k in ("#1", "#2", "#3"))


def test_answers_add_in_live_clears_answered_keys_and_input(copy_built):
    """ライブで取りこむ：答えたキーを「いま答えている」控え（live_working.json）から外し（残すと、まだ答えていない事前の問いまで
    「回答中」と出る）、取りこんだ answers_add.json は消す（中身は answers.json に入った。残すと、次の答えに前の答えが混ざる）。
    全部に答えても、ライブの最中なら「作り直す」とは言わない（ページにはもう出ている。作り直しは区切りで頼んだ側が）"""
    import sys
    import time
    sys.path.insert(0, str(SKILL / "scripts"))
    import livelib
    work = copy_built["work"]
    write_json(work / "comments" / "x_コメント_1.json", export(comments(work)))
    livelib.write_working(work, ["#1", "#2"])
    add = work / "answers_add.json"
    write_json(add, {"#2": "摩擦の力が、そのときの速さに比例するから。"})
    r = run("answers_add.py", work)
    assert livelib.read_working(work) == ["#1"] and time.time() - livelib.working_time(work) < 60
    assert not add.exists() and "消しました" in r.out
    write_json(add, {"#1": "振り子のこと。", "#3": "要点。", "r1": "続き。"})
    r = run("answers_add.py", work)
    assert "全部答え済み" in r.out and "check.py → build_html.py" not in r.out and "ライブのページには、もう出ている" in r.out
    # --dry と ✘ のときは消さない
    write_json(add, {"#1": "別の答え。"})
    assert run("answers_add.py", work, check=False).returncode == 1 and add.exists()


def test_answer_marks_are_japanese_in_any_language(copy_built):
    """行の頭の印（[注]・[式] …）は、英語の答えでも日本語の形。英語の印（[Note]）は印として読まれず、そのまま出るので ✘"""
    work = copy_built["work"]
    write_json(work / "comments" / "x_コメント_1.json", export(comments(work)))
    write_json(work / "answers_add.json", {"#1": "It is the pendulum.\n[Note] A rough sketch."})
    r = run("answers_add.py", work, check=False)
    assert r.returncode == 1 and "[Note] → [注]" in r.out
    write_json(work / "answers_add.json", {"#1": "It is the pendulum.\n[注] A rough sketch."})
    run("answers_add.py", work)


def test_comments_read_says_which_side_was_selected(copy_built):
    """文を選んだコメントの見出しは「訳の文を選んだ」（「訳」だけだと、訳への苦情と取り違えうる）"""
    work = copy_built["work"]
    write_json(work / "comments" / "x_コメント_1.json", export(comments(work)))
    r = run("comments_read.py", work)
    assert "原文の文を選んだ" in r.out and "訳の文を選んだ" in r.out and "　訳　" not in r.out
