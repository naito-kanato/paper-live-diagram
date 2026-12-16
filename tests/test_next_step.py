# -*- coding: utf-8 -*-
"""次の1手（next_step.py）と渡す前の確認（check_done.py）：作業フォルダのファイルから、どこまで済んだかを決める。"""
import json
import os
import signal
import socket
import time

from conftest import export, run, write_json


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def newer(path, sec=5):
    """ファイルの日時を、今より少し後にする（作り直しの前後を確かめる）"""
    t = time.time() + sec
    os.utime(path, (t, t))


def first_p(work):
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    return next(b["id"] for b in data["blocks"] if b["type"] == "p")


def test_empty_work_folder_says_extract(tmp_path):
    r = run("next_step.py", tmp_path / "_paper_work", "--no-live", "--downloads", tmp_path)
    assert "次：取り出す" in r.out and "guide.py steps 1" in r.out


def test_order_of_steps(copy_full, tmp_path):
    work = copy_full["work"]
    args = ("--no-live", "--downloads", tmp_path)
    # できあがった作業フォルダ：渡す
    r = run("next_step.py", work, *args)
    assert "✔ 3. 訳す（ja.json）" in r.out and "✔ 5. HTML" in r.out
    assert "次：渡す" in r.out and "guide.py steps 6" in r.out
    assert run("next_step.py", work, "--short", *args).out.startswith("次：渡す")
    # 訳を直した：作り直す
    newer(work / "ja.json")
    r = run("next_step.py", work, *args)
    assert "5. HTML（" in r.out and "古い" in r.out and "build_html.py" in r.out
    # 分けた訳がまだまとまっていない：check.py
    write_json(work / "ja_1.json", {})
    assert "check.py" in run("next_step.py", work, "--short", *args).out
    (work / "ja_1.json").unlink()
    # edits.json を直した：取り出し直す
    newer(work / "edits.json", 10)
    r = run("next_step.py", work, *args)
    assert "--no-pages" in r.out and "edits.json が paper.json より新しい" in r.out
    (work / "edits.json").unlink()
    assert "edits.json を書き" in run("next_step.py", work, *args).out


def test_comments_and_check_done(copy_full, tmp_path):
    work = copy_full["work"]
    dl = tmp_path / "dl"
    dl.mkdir()
    args = ("--no-live", "--downloads", dl)
    r = run("check_done.py", work, *args)
    assert r.returncode == 0 and "渡す前の確認：渡してよい" in r.out and "✔ 訳：check.py ✘ 0" in r.out
    assert "⚠ ライブ：動いていない" in r.out and "渡すもの：HTML のファイル" in r.out
    # ダウンロードに書き出し：拾う
    b = first_p(work)
    write_json(dl / "x_コメント.json", export([{"id": "c1", "n": 1, "block": b, "kind": "block", "comment": "要点は？"}]))
    assert "comments_read.py" in run("next_step.py", work, "--short", *args).out
    run("comments_read.py", work, "--downloads", dl)
    r = run("next_step.py", work, *args)
    assert "読む人のコメントで、まだ答えていないもの 1 件（#1）" in r.out and "guide.py answers" in r.out
    r = run("check_done.py", work, *args)          # 未回答は ⚠（✘ にはしない）
    assert r.returncode == 0 and "⚠ コメント：まだ答えていない読む人のコメント 1 件" in r.out
    # 答えたが、HTML を作り直していない：✘
    write_json(work / "answers.json", {"#1": "振り子の減り方を測った、という話。"})
    newer(work / "answers.json")
    r = run("check_done.py", work, *args, check=False)
    assert r.returncode == 1 and "✘ HTML" in r.out and "直してから渡す" in r.out
    run("build_html.py", work, copy_full["html"])
    newer(copy_full["html"], 10)
    r = run("check_done.py", work, *args)
    assert "✔ コメント：1 件・まだ答えていないもの 0 件" in r.out
    # 確かめていない動かせる図・ない図：✘
    (work / "ans").mkdir(exist_ok=True)
    (work / "ans" / "wave.js").write_text("PF.reg('wave',{});", encoding="utf-8")
    write_json(work / "answers.json", {"#1": {"text": "動かせる図。", "js": "ans/wave.js", "alt": "動かせる図。波"},
                                       "#2": {"text": "図。", "fig": "ans/none.png", "alt": "図"}})
    run("build_html.py", work, copy_full["html"], check=False)
    newer(copy_full["html"], 15)
    r = run("check_done.py", work, *args, check=False)
    assert r.returncode == 1 and "#1 の動かせる図 ans/wave.js を確かめていない" in r.out and "#2 の ans/none.png がない" in r.out
    assert "guide.py figures" in run("next_step.py", work, *args).out


def test_check_done_finds_translation_errors(copy_full, tmp_path):
    work = copy_full["work"]
    ja = json.loads((work / "ja.json").read_text(encoding="utf-8"))
    ja.pop(first_p(work))                   # 訳の抜け
    write_json(work / "ja.json", ja)
    r = run("check_done.py", work, "--no-live", "--downloads", tmp_path, check=False)
    assert r.returncode == 1 and "✘ 訳：check.py の ✘" in r.out


def test_live_is_reported(copy_full, tmp_path):
    """ライブのサーバーが動いていれば、番地を渡すものに出す（--detach の記録からポートを読む）"""
    work = copy_full["work"]
    port = free_port()
    r = run("live_server.py", work, "--port", port, "--detach", timeout=90)
    pid = json.loads((work / "live_server.json").read_text(encoding="utf-8")).get("pid") if (work / "live_server.json").exists() else 0
    try:
        assert "ライブを始めました" in r.out, r.out + r.err
        url = "http://localhost:%d/" % port
        r = run("check_done.py", work, "--downloads", tmp_path)
        assert "✔ ライブ：動いている %s" % url in r.out and "渡すもの：番地 %s" % url in r.out
        r = run("next_step.py", work, "--downloads", tmp_path)
        assert "✔ ライブ：動いている" in r.out and "live_wait.py" in r.out
        assert "止めました" in run("live_server.py", work, "--stop", timeout=60).out
        pid = 0
    finally:
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass


def test_unreadable_files_are_not_zero(copy_full, tmp_path):
    """answers.json・書き出しがあるのに読めないときは、「答え 0 件」「コメント 0 件 ✔」にせず ✘ で知らせる"""
    work = copy_full["work"]
    args = ("--no-live", "--downloads", tmp_path)
    write_json(work / "comments" / "a_コメント.json",
               export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "要点は？"}]))
    write_json(work / "answers.json", {"#1": "答え。"})
    run("build_html.py", work, copy_full["html"])
    newer(copy_full["html"], 10)
    r = run("check_done.py", work, *args)
    assert "✔ コメント：1 件・まだ答えていないもの 0 件" in r.out, r.out
    # 書き出しの、いちばん新しいものが読めない：✔ にしない
    (work / "comments" / "b_コメント.json").write_text('{"format": "paper-comments", "comments": [', encoding="utf-8")
    r = run("check_done.py", work, *args, check=False)
    assert r.returncode == 1 and "✘ 読めない：b_コメント.json" in r.out, r.out
    assert "✔ コメント" not in r.out
    (work / "comments" / "b_コメント.json").unlink()
    # answers.json が読めない：答え 0 件・未回答 1 件とは言わない
    (work / "answers.json").write_text('{"#1": "答え。"', encoding="utf-8")
    r = run("check_done.py", work, *args, check=False)
    assert r.returncode == 1 and "✘ 読めない：answers.json" in r.out, r.out
    assert "✔ 答えの図" not in r.out and "まだ答えていないコメント" not in r.out
    r = run("next_step.py", work, *args)
    assert "✘ 読めないファイル：answers.json" in r.out and "次：読めないファイルを直す" in r.out, r.out


def test_next_step_places_the_figure_script(copy_full):
    """答えの図のスクリプト W/ans_figs.py が無ければ、next_step.py がひな形を写して置く（前は手順書の1行だけで、読まずに答え始めた
    担当には無く、略図を描けなかった）。あれば触らない（描いた図の関数が入っている）"""
    from conftest import SKILL
    work = copy_full["work"]
    (work / "ans_figs.py").unlink(missing_ok=True)
    r = run("next_step.py", work, "--no-live", "--short")
    start = (SKILL / "assets" / "ans_figs_start.py").read_bytes()
    assert (work / "ans_figs.py").read_bytes() == start and "ans_figs.py" in r.out
    (work / "ans_figs.py").write_text("# 描いた図\n", encoding="utf-8")
    run("next_step.py", work, "--no-live", "--short")
    assert (work / "ans_figs.py").read_text(encoding="utf-8") == "# 描いた図\n"
