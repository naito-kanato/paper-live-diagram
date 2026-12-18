#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渡す前の確認：HTML を渡す（はじめて・答えを足したあと）前に、手順を最後までやったかを、できたファイルから機械的に確かめる。

使い方:
    python check_done.py 作業フォルダ

確かめること（✘ が1つでもあれば終了コード 1。直してから渡す）
  1. 取り出しと設定と見直し：paper.json・settings.json（next_step.py --start）・edits.json があり、edits.json を直したあとに取り出し直している
  1b. 通し読み：訳さない OCR の論文で、edits.json に doubts（通し読みの跡）が無ければ ⚠。跡があるかしか見ず、読んだ中身は
      見られない（✘ にすると、読まずに跡だけ書いて通す）。直さなかった疑いがあれば数を出す
  2. 訳：check.py が ✘ を出さない（訳さない論文なら、タグの閉じ忘れだけ）。⚠ の数も出す（1つずつ見たか）
  3. HTML：出力フォルダ（作業フォルダの1つ上）にこの論文の HTML があり、訳・答え・事前のコメントより新しい
  3b. 事前のコメント：precomments.py の確かめが ✘ 0（根の問いがある・場所が本文に当たる）で、ページに入れてある
  4. 答えの図：answers.json の図（fig・js）のファイルがある。動かせる図は jsfig_check.py で確かめてある（止まった図 fig がある）
  5. コメント：まだ答えていないコメントの数（⚠。ライブで届いたばかりの分・渡したあとで答える事前のコメントもあるので ✘ にはしない）
  6. ライブ：サーバーが動いていれば番地（✔）、動いていなければ ⚠（渡すときに始める。guide.py steps 6）
  answers.json・書き出し（comments/）があるのに読めなければ ✘（答え 0 件・コメント 0 件とはみなさない）
最後に、渡すもの（番地と HTML のパス）を出す。ブラウザでの見た目は確かめない（【ブラウザで見る】は別にする）。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eta  # noqa: E402
import livelib  # noqa: E402
import next_step  # noqa: E402
import precomments  # noqa: E402


def run_check(work: Path):
    """check.py を走らせ、(終了コード, ✘ の行, ⚠ の数)"""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(HERE / "check.py"), str(work)], capture_output=True, env=env, timeout=300)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    errs = [l.strip() for l in out.splitlines() if l.strip().startswith("✘")]
    warns = sum(1 for l in out.splitlines() if l.strip().startswith("⚠"))
    return r.returncode, errs, warns


def results(work, downloads=None, live=True):
    """[(印, 項目, 文)]"""
    work = Path(work)
    st = next_step.status(work, downloads, live=live)
    res = []
    if not st["paper"]:
        return st, [("✘", "取り出し", "paper.json がない（extract.py から。guide.py steps 1）")]
    res.append(("✔", "取り出し", "paper.json"))
    p = st["plan"]
    if not p["settings"]:
        res.append(("✘", "設定", "settings.json がない（next_step.py W --start --request <依頼の言語>。guide.py steps 設定）"))
    else:
        res.append(("✔", "設定", next_step.lang_row(p)))
    if not st["edits"]:
        res.append(("✘", "見直し", "edits.json がない（書誌・ライセンス・drop を書く。guide.py steps 2）"))
    elif st["edits_newer"]:
        res.append(("✘", "見直し", "edits.json を直したあとに取り出し直していない（extract.py … --no-pages）"))
    else:
        res.append(("✔", "見直し", "edits.json"))
    if st.get("need_read"):
        res.append(("⚠", "通し読み", "跡が無い（edits.json に doubts が無い）。訳さない OCR の論文は、印の付かない読み違い"
                                     "（濁点・字の落ち）を誰も読んでいない（guide.py steps 2b）"))
    elif st.get("doubts"):
        res.append(("✔", "通し読み", "直さなかった疑い %d 件（edits_diff.md。渡すときに自信のない所として伝える）" % len(st["doubts"])))
    if not st["mono"] and not st["tr"] and not st["tr_parts"]:
        res.append(("✘", "訳", "%s がない（guide.py steps 3）" % p["tr"]))
    else:
        code, errs, warns = run_check(work)
        if code:
            res.append(("✘", "訳", "check.py の ✘ %d 件：%s" % (len(errs), "／".join(e.lstrip("✘ ")[:60] for e in errs[:3]))))
        else:
            res.append(("✔", "訳", "check.py ✘ 0" + ("・⚠ %d（1つずつ見たか）" % warns if warns else "")
                        + ("（論文と依頼が同じ言語：訳なし）" if st["mono"] else "")))
    if not st["html"]:
        res.append(("✘", "HTML", "出力フォルダにこの論文の HTML がない（build_html.py。guide.py steps 5）"))
    elif st["html_stale"]:
        res.append(("✘", "HTML", "%s が訳か答えか事前のコメントより古い（同じ名前に build_html.py で作り直す）" % st["html"].name))
    else:
        res.append(("✔", "HTML", str(st["html"])))
    _ai, errs, _w = precomments.build(work) if (st["holes"] or st["roots"]) else ([], [], [])
    if not st["ai"]:
        res.append(("✘", "事前のコメント", "まだ入れていない（穴探しの担当 → 根の担当 → precomments.py。guide.py steps 5b）"))
    elif errs:
        res.append(("✘", "事前のコメント", "precomments.py の ✘ %d 件：%s" % (len(errs), "／".join(e[:60] for e in errs[:3]))))
    elif st["ai_stale"]:
        res.append(("✘", "事前のコメント", "holes.json か roots.json を直したあと、precomments.py で入れ直していない"))
    else:
        ai = [c for c in st["comments"] if livelib.is_ai(c)]
        res.append(("✔", "事前のコメント", "%d 件・根の問い %d" % (len(ai), sum(1 for c in ai if c.get("root")))))
    for f in st["unreadable"]:
        res.append(("✘", "読めない", "%s（壊れた・同期の途中。直すまで答えを取りこまない・作り直さない）" % f.name))
    for k, f in st["missing_figs"]:
        res.append(("✘", "答えの図", "%s の %s がない" % (k, f)))
    for k, f in st["unchecked_js"]:
        res.append(("✘", "答えの図", "%s の動かせる図 %s を確かめていない（jsfig_check.py → answers_add.py --fig）" % (k, f)))
    nfig = sum(1 for v in st["answers"].values() if isinstance(v, dict) and v.get("fig"))
    if st["answers_ok"] and not st["missing_figs"] and not st["unchecked_js"]:
        res.append(("✔", "答えの図", "答え %d 件・図 %d 枚" % (len(st["answers"]), nfig)))
    if st["download"]:
        res.append(("⚠", "コメント", "ダウンロードに拾っていない書き出しがある：%s（comments_read.py）" % st["download"].name))
    if not st["answers_ok"]:
        pass                 # 答えが読めないので、未回答の数は出さない（上の ✘）
    elif st["todo"]:
        if st["todo_user"]:
            res.append(("⚠", "コメント", "まだ答えていない読む人のコメント %d 件（%s）"
                        % (len(st["todo_user"]), "・".join(st["todo_user"][:12]))))
        if st["todo_ai"]:
            res.append(("⚠", "コメント", "まだ答えていない事前のコメント %d 件（%s。渡したあとで答える）"
                        % (len(st["todo_ai"]), "・".join(st["todo_ai"][:12]))))
    elif not st["download"] and not st["unreadable"]:
        res.append(("✔", "コメント", "%d 件・まだ答えていないもの 0 件" % len(st["comments"])))
    if st["live"]:
        res.append(("✔", "ライブ", "動いている %s" % st["live"]))
    else:
        res.append(("⚠", "ライブ", "動いていない（渡すときに始める：guide.py steps 6。立たなければ live_server.py --no-live でファイルで書ける形）"))
    return st, res


def main(argv=None):
    ap = argparse.ArgumentParser(description="渡す前の確認")
    ap.add_argument("work")
    ap.add_argument("--downloads", help="書き出しを探すダウンロードフォルダ（既定はホームの Downloads）")
    ap.add_argument("--no-live", action="store_true", help="ライブのサーバーに問い合わせない")
    a = ap.parse_args(argv)
    st, res = results(a.work, a.downloads, live=not a.no_live)
    print("渡す前の確認：%s" % Path(a.work))
    for mark, item, text in res:
        print("  %s %s：%s" % (mark, item, text))
    bad = sum(1 for m, _, _ in res if m == "✘")
    if bad:
        print("渡す前の確認：直してから渡す（✘ %d）" % bad)
        return 1
    print("渡す前の確認：渡してよい")
    eta.note(a.work, "done")     # 終わりの目安の記録：渡した（最初の1回だけ）。この作業フォルダが次の見積もりの記録に入る
    if st.get("html"):
        print("渡すもの：%sHTML のファイル %s" % ("番地 %s ・" % st["live"] if st.get("live") else "", st["html"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
