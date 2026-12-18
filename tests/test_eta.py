# -*- coding: utf-8 -*-
"""終わりの目安（eta.py）：「〇〇の終わり HH:MM ごろ・渡せる HH:MM ごろ」。
段ごとの時間の比を、同じ親フォルダの下の渡し終えた作業フォルダの直近10個から出し、この作業フォルダで終わった段の実際の時間で合わせる。
取り出しと訳は1ページあたりで持ち、論文のページ数を掛ける。記録は偽の eta_log.jsonl（時刻は PC の時計。5分単位に丸める）。"""
import json
import os
import shutil
import sys
import time

from conftest import ROOT, SCRIPTS, run

sys.path.insert(0, str(SCRIPTS))
import eta  # noqa: E402

# 手元の時計で、この先の日の 10:00（作業フォルダに作る glossary.md の「作った時刻」は今なので、それより後の日にして見分ける）
T0 = time.mktime((2030, 1, 15, 10, 0, 0, 0, 0, -1))
M = 60


def log(work, *rows):
    work.mkdir(parents=True, exist_ok=True)
    with (work / eta.LOG).open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def row(ts, ev, **kw):
    return {"t": "", "ts": ts, "ev": ev, **kw}


def finished(root, name, start, pages=10, extract=2, wait=5, review=10, tr_page=2.0, finish=10, mono=False):
    """渡し終えた作業フォルダ：取り出し → 詳しさの答えを待つ → 見直し → 訳（1ページ tr_page 分）→ 仕上げ → 渡した"""
    t_set = start + (extract + wait) * M
    t_g = t_set + review * M
    t_b = t_g + (0 if mono else tr_page * pages * M)
    log(root / name / "_paper_work",
        row(start, "extract", at="start"), row(start + extract * M, "extract", at="end", pages=pages),
        row(t_set, "settings", mono=mono),
        row(t_b, "build", mono=mono, **({} if mono else {"glossary": t_g})),
        row(t_b + finish * M, "done"))


def now_work(root, pages=10, review_started=0, mono=False):
    """今の論文：取り出しが済み、review_started 分前に設定を書いた（見直しの途中）"""
    w = root / "今の論文" / "_paper_work"
    t_set = T0 - review_started * M
    log(w, row(t_set - 20 * M, "extract", at="start"), row(t_set - 15 * M, "extract", at="end", pages=pages),
        row(t_set, "settings", mono=mono))
    return w


def glossary_at(w, ts):
    (w / "glossary.md").write_text("- pendulum → 振り子\n", encoding="utf-8")
    os.utime(w / "glossary.md", (ts, ts))


def test_ratios_from_recent_folders_scaled_to_this_folder(tmp_path):
    """直近の記録の比（訳 0.2/頁・仕上げ 1.0）を、この作業フォルダの見直しの実際の時間（15分）で合わせる"""
    root = tmp_path / "proj"
    for i in range(3):
        finished(root, "前%d" % i, T0 - (i + 2) * 86400)
    w = now_work(root, pages=10, review_started=15)
    glossary_at(w, T0)       # 今、訳に入った
    s = eta.suffix(w, now=T0)
    # 訳 0.2 × 10頁 × 15分 = 30分 → 10:30。仕上げ 1.0 × 15分 → 10:45
    assert "訳の終わり 10:30 ごろ・渡せる 10:45 ごろ" in s, s
    assert "ユーザーに伝える一言に、この目安をそのまま添える" in s


def test_before_any_stage_ends_uses_the_median_of_recent_folders(tmp_path):
    """設定を書いた直後（見直しの始め）：この回はまだ何も終わっていないので、直近の記録の見直しの中央値（外れた60分に引っぱられない）"""
    root = tmp_path / "proj"
    for i, r in enumerate((8, 10, 60)):
        finished(root, "前%d" % i, T0 - (i + 2) * 86400, review=r)
    w = now_work(root, pages=10)
    s = eta.suffix(w, now=T0)
    # 見直し 10分 → 10:10。訳：記録の比（各記録の 2分/頁 ÷ 見直し の中央値 = 0.2）× 10頁 × 10分 = 20分、仕上げ：(10/r の中央値 1.0) × 10分
    assert "見直しの終わり 10:10 ごろ・渡せる 10:40 ごろ" in s, s


def test_extraction_time_is_not_used_to_scale(tmp_path):
    """取り出し（スクリプトの時間。OCR だと長い）は、AI の段の合わせに使わない"""
    root = tmp_path / "proj"
    finished(root, "前", T0 - 86400)
    w = root / "今の論文" / "_paper_work"
    log(w, row(T0 - 200 * M, "extract", at="start"), row(T0 - 5 * M, "extract", at="end", pages=10), row(T0, "settings", mono=False))
    assert "見直しの終わり 10:10 ごろ" in eta.suffix(w, now=T0)


def test_no_records_no_clock(tmp_path):
    """記録も、この回の終わった段も無い：時刻は出さず、いつ出るかだけを言う。記録の無い作業フォルダ（前の版・見本）は何も出さない"""
    w = now_work(tmp_path / "proj")
    s = eta.suffix(w, now=T0)
    assert "見直しが終わると、終わりの時刻の目安が出ます" in s and "記録がまだ無い" in s and "ごろ" not in s
    old = tmp_path / "old" / "_paper_work"
    old.mkdir(parents=True)
    assert eta.suffix(old, now=T0) == ""
    eta.note(old, "settings", mono=False)       # 記録の無い作業フォルダには書かない
    assert not (old / eta.LOG).exists()


def test_without_records_this_folder_scales_the_default_ratios(tmp_path):
    """記録が無くても、この回の見直しが終われば、その時間と既定の比で時刻が出る"""
    w = now_work(tmp_path / "proj", pages=10, review_started=15)
    glossary_at(w, T0)
    assert "訳の終わり" in eta.suffix(w, now=T0) and "ごろ" in eta.suffix(w, now=T0)


def test_only_the_ten_most_recent_folders_count(tmp_path):
    root = tmp_path / "proj"
    for i in range(2):      # 古い2つ：仕上げがとても長い
        finished(root, "古い%d" % i, T0 - (30 - i) * 86400, finish=100)
    for i in range(10):
        finished(root, "新しい%d" % i, T0 - (20 - i) * 86400, finish=10)
    hist = eta.history(root / "今の論文" / "_paper_work")
    assert len(hist) == 12
    assert eta.ratios(hist, eta.BASE, eta.DEFAULT_RATIOS)["仕上げ"] == 1.0    # 直近10個（仕上げ 10分／見直し 10分）だけ


def test_waiting_for_the_answer_is_not_counted(tmp_path):
    """取り出しの終わりから設定まで（詳しさの【質問】の答えを待つ時間）は、どの段にも入れない"""
    root = tmp_path / "proj"
    finished(root, "待った", T0, extract=3, wait=300, review=12)
    done, pages, _ = eta.folder_record(root / "待った" / "_paper_work")
    assert round(done["取り出し"]) == 3 and round(done["見直し"]) == 12 and round(done["訳"]) == 20 and pages == 10


def test_paper_that_is_not_translated_skips_the_translation(tmp_path):
    """論文と依頼が同じ言語：訳の段を飛ばす（見直しのあとは仕上げ）。訳さない記録も、見直し・仕上げの比に入る"""
    root = tmp_path / "proj"
    for i in range(3):
        finished(root, "同じ言語%d" % i, T0 - (i + 2) * 86400, mono=True)
    w = now_work(root, pages=10, mono=True)
    pl = eta.plan(w, T0)
    assert [s for s, _ in pl] == ["見直し", "仕上げ"]
    assert "見直しの終わり 10:10 ごろ・渡せる 10:20 ごろ" in eta.suffix(w, now=T0)
    # 訳の記録が無いときの訳の比は既定（訳す論文の目安に使う）
    assert eta.ratios(eta.history(w), eta.BASE, eta.DEFAULT_RATIOS)["訳"] == eta.DEFAULT_RATIOS["訳"]


def test_translation_grows_with_the_pages(tmp_path):
    """訳は1ページあたり：同じ記録で、40ページの論文は10ページの論文より、訳が 0.2 × 30頁 × 10分 = 60分のびる"""
    ends = {}
    for pages in (10, 40):
        root = tmp_path / ("p%d" % pages)
        for i in range(3):
            finished(root, "前%d" % i, T0 - (i + 2) * 86400, pages=8 + 4 * i, tr_page=2.0)   # 記録の論文のページ数はまちまち
        w = now_work(root, pages=pages)
        ends[pages] = dict(eta.plan(w, T0))
    assert round((ends[40]["訳"] - ends[10]["訳"]) / M) == 60
    assert round((ends[40]["仕上げ"] - ends[40]["訳"]) / M) == round((ends[10]["仕上げ"] - ends[10]["訳"]) / M)   # 仕上げは変わらない


def test_folder_counts_as_soon_as_it_is_handed_over(tmp_path):
    """渡す前の確認が ✘ 0 で付ける「渡した」の行で、その作業フォルダが次の見積もりに入る。2回目の確認では動かない"""
    root = tmp_path / "proj"
    w = root / "回" / "_paper_work"
    log(w, row(T0, "extract", at="start"), row(T0 + M, "extract", at="end", pages=6), row(T0 + 2 * M, "settings", mono=True),
        row(T0 + 12 * M, "build", mono=True))
    assert eta.history(root / "次" / "_paper_work") == []
    eta.note(w, "done", ts=T0 + 20 * M)
    eta.note(w, "done", ts=T0 + 90 * M)
    assert sum(r.get("ev") == "done" for r in eta.read_rows(w / eta.LOG)) == 1
    assert len(eta.history(root / "次" / "_paper_work")) == 1
    assert eta.suffix(w) == ""        # 渡したあと（コメントへの答え）は見積もらない


def test_folders_in_a_materials_folder_count(tmp_path):
    """出力フォルダが資料のフォルダの中（<親>/<資料>/<論文>/W）にあっても、同じ親フォルダの記録に入る"""
    root = tmp_path / "proj"
    finished(root / "ゼミ", "前", T0 - 86400)
    assert len(eta.history(root / "今の論文" / "_paper_work")) == 1


def test_translated_folder_without_glossary_is_not_used(tmp_path):
    """訳す論文で訳の始め（glossary.md）が分からない作業フォルダは、見直しに訳が混ざるので記録に使わない"""
    root = tmp_path / "proj"
    w = root / "用語集なし" / "_paper_work"
    log(w, row(T0, "extract", at="start"), row(T0 + M, "extract", at="end", pages=6), row(T0 + 2 * M, "settings", mono=False),
        row(T0 + 50 * M, "build", mono=False), row(T0 + 60 * M, "done"))
    assert eta.folder_record(w) is None


def test_extraction_after_the_settings_belongs_to_the_review(tmp_path):
    """設定のあとの取り出し直し（OCR で読み直すなど）は見直しの中（取り出しを2回数えない・見直しを切らない）"""
    root = tmp_path / "proj"
    w = root / "回" / "_paper_work"
    log(w, row(T0, "extract", at="start"), row(T0 + 2 * M, "extract", at="end", pages=6), row(T0 + 5 * M, "settings", mono=True),
        row(T0 + 8 * M, "extract", at="start"), row(T0 + 14 * M, "extract", at="end", pages=6),
        row(T0 + 25 * M, "build", mono=True), row(T0 + 35 * M, "done"))
    done, _, _ = eta.folder_record(w)
    assert round(done["取り出し"]) == 2 and round(done["見直し"]) == 20 and round(done["仕上げ"]) == 10


# ---------------------------------------------------------------- スクリプトがつける記録と、「次：」の行

def test_scripts_write_the_record_and_next_line_carries_the_estimate(copy_full, tmp_path):
    """extract.py（頁の画像を作る実行）が記録を作り、設定・最初の HTML で段の区切りを足す。
    作る段のあいだは「次：」の行の終わりに目安、渡す前の確認が ✘ 0 になったら記録に入り、目安は出さない"""
    work = copy_full["work"]
    evs = [(r["ev"], r.get("at")) for r in eta.read_rows(work / eta.LOG)]
    assert evs[:3] == [("extract", "start"), ("extract", "end"), ("settings", None)]   # --no-pages の取り出し直しは数えない
    assert evs.count(("build", None)) == 1                                              # 作り直しは最初の1回だけ
    args = ("--no-live", "--downloads", tmp_path)
    r = run("next_step.py", work, "--short", *args)
    assert r.out.startswith("次：渡す") and "目安：HTML と AI の問いの終わり＝渡せる" in r.out, r.out
    run("check_done.py", work, *args)
    assert eta.read_rows(work / eta.LOG)[-1]["ev"] == "done"
    assert "目安" not in run("next_step.py", work, "--short", *args).out


def test_example_folder_gets_no_record(tmp_path):
    """記録の無い作業フォルダ（見本・前の版）では、目安を出さず、記録も作らない"""
    ex = tmp_path / "gw150914"
    shutil.copytree(ROOT / "examples" / "gw150914", ex)
    work = ex / "_paper_work"
    r = run("next_step.py", work, "--no-live", "--downloads", tmp_path)
    assert "目安" not in r.out and not (work / eta.LOG).exists()
