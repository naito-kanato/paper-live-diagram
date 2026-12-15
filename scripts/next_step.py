#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今どこまで済んでいて、次に何をするか：作業フォルダの中のファイルから決める（覚えていなくても戻れるように）。

使い方:
    python next_step.py 作業フォルダ            済んだ手順と、次の1手（読む節つき）
    python next_step.py 作業フォルダ --short    次の1手だけ

始めるとき・迷ったとき・途中で止まったあと・別のエージェントに引き継いだときに走らせる。
判断はしない（ファイルの有無・日時・answers.json とコメントの突き合わせ・ライブのサーバーの応答だけを見る）。
「次」に書いた節を `guide.py` で読んでから進める。印：✔ 済み・□ まだ・⚠ 見る・✘ 直す。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import livelib  # noqa: E402
from lang import is_mono  # noqa: E402

S = "S"      # 出力の中のスキルのフォルダ（SKILL.md の「S」）
SLACK = 1.0  # 日時の比べの遊び（秒）


def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


def find_html(work: Path, doc: str):
    import live_server
    return live_server.find_html(work, doc)


def live_state(work: Path, doc: str):
    """ライブのサーバーが、この作業フォルダの論文で動いていれば番地。動いていなければ None"""
    import live_server
    run = livelib.read_json(work / live_server.RUN_NAME, {}) or {}
    ports = [p for p in (run.get("port"), livelib.default_port(doc)) if isinstance(p, int)]
    for port in dict.fromkeys(ports):
        h = live_server.hello(port)
        if h and h.get("live") and h.get("doc") == doc and Path(h.get("work", "")) == work.resolve():
            return "http://localhost:%d/" % port
    return None


def download_export(doc: str, downloads: Path, after: float):
    """ダウンロードフォルダに、この論文の書き出しで after より新しいものがあれば、そのパス"""
    if not downloads.is_dir():
        return None
    for p in sorted(downloads.glob("*.json"), key=_mtime, reverse=True):
        if ("コメント" in p.name or "comment" in p.name.lower()) and p.stat().st_mtime > after:
            if livelib.valid_export(livelib.read_json(p), doc):
                return p
    return None


def status(work, downloads=None, live=True):
    """作業フォルダの状態（next_step と check_done が使う）"""
    work = Path(work)
    st = {"work": work, "paper": (work / "paper.json").exists()}
    if not st["paper"]:
        return st
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    doc = livelib.doc_id(work)
    unreadable = []          # あるのに読めないファイル（空や 0 件とみなさない。check_done は ✘）
    try:
        answers = livelib.load_json(work / "answers.json", {})
    except livelib.Unreadable:
        answers = None
    if not isinstance(answers, dict):
        unreadable.append(work / "answers.json")
        answers = {}
    st.update(doc=doc, mono=is_mono(data), answers=answers, answers_ok=not unreadable,
              edits=(work / "edits.json").exists(),
              edits_newer=_mtime(work / "edits.json") > _mtime(work / "paper.json") + SLACK,
              ja=(work / "ja.json").exists(),
              ja_parts=sorted(p.name for p in work.glob("ja_*.json")))
    html = find_html(work, doc)
    st["html"] = html
    inputs = [work / "paper.json", work / "answers.json"] + ([] if st["mono"] else [work / "ja.json"])
    st["html_stale"] = bool(html) and max(_mtime(p) for p in inputs) > _mtime(html) + SLACK
    path, exp, bad = livelib.newest_export(work, doc)
    st["unreadable"] = unreadable + bad
    st["export"] = path
    st["comments"] = (exp or {}).get("comments") or []
    st["todo"] = livelib.todo_keys(st["comments"], answers)
    st["download"] = download_export(doc, Path(downloads) if downloads else Path.home() / "Downloads",
                                     _mtime(path) if path else 0.0)
    st["unchecked_js"] = livelib.unchecked_js(answers)
    missing = []
    for k, v in answers.items():
        if isinstance(v, dict):
            for f in (v.get("fig"), v.get("js")):
                if f and not (work / f).exists():
                    missing.append((k, f))
    st["missing_figs"] = missing
    st["live"] = live_state(work, doc) if live else None
    return st


def plan(st):
    """[(印, 文)] と 次の1手（文, 読む節）"""
    w = st["work"]
    rows = []
    if not st["paper"]:
        return rows, ("取り出す：python %s/scripts/extract.py 論文.pdf %s" % (S, w), "guide.py steps 1")
    rows.append(("✔", "1. 取り出す（paper.json）"))
    if st["unreadable"]:
        rows += [("✘", "読めないファイル：%s" % p.name) for p in st["unreadable"]]
        return rows, ("読めないファイルを直す（同期の途中なら終わってからもう一度。壊れていれば前の版に戻す）。"
                      "直すまで答えを取りこまない・作り直さない", "guide.py answers 5")
    if not st["edits"]:
        rows.append(("□", "2. 見直す（edits.json がまだ）"))
        return rows, ("outline.md と頁の画像を見て edits.json を書き、extract.py %s --no-pages で取り出し直す" % w,
                      "guide.py steps 2（書き方は guide.py edits）")
    if st["edits_newer"]:
        rows.append(("□", "2. 見直す（edits.json が paper.json より新しい）"))
        return rows, ("取り出し直す：python %s/scripts/extract.py 論文.pdf %s --no-pages（警告！がなくなるまで）" % (S, w),
                      "guide.py steps 2")
    rows.append(("✔", "2. 見直す（edits.json）"))
    if st["mono"]:
        rows.append(("✔", "3. 訳す：日本語の本文なので訳さない"))
    elif st["ja_parts"]:
        rows.append(("□", "3. 訳す（分けた訳 %s がまだまとまっていない）" % "・".join(st["ja_parts"])))
        return rows, ("python %s/scripts/check.py %s（ja_*.json をまとめて突き合わせる）" % (S, w), "guide.py steps 4")
    elif not st["ja"]:
        rows.append(("□", "3. 訳す（ja.json がまだ）"))
        return rows, ("glossary.md を作ってから訳す（長ければ分けて【並行して頼む】）", "guide.py steps 3")
    else:
        rows.append(("✔", "3. 訳す（ja.json）"))
    if not st["html"]:
        rows.append(("□", "5. HTML（まだ）"))
        return rows, ("python %s/scripts/check.py %s → build_html.py で作り、【ブラウザで見る】" % (S, w), "guide.py steps 4 5")
    if st["html_stale"]:
        rows.append(("□", "5. HTML（%s は、訳か答えより古い）" % st["html"].name))
        return rows, ("python %s/scripts/check.py %s → build_html.py %s \"%s\"（同じ名前に作り直す）"
                      % (S, w, w, st["html"]), "guide.py steps 4 5")
    rows.append(("✔", "5. HTML（%s）" % st["html"].name))
    bad = [("✘", "答え %s の図 %s がない" % kv) for kv in st["missing_figs"]]
    bad += [("✘", "答え %s の動かせる図 %s を、まだ確かめていない（jsfig_check.py）" % kv) for kv in st["unchecked_js"]]
    rows += bad
    if st["live"]:
        rows.append(("✔", "ライブ：動いている %s" % st["live"]))
    else:
        rows.append(("□", "ライブ：動いていない"))
    if bad:
        return rows, ("答えの図を直して answers_add.py で取りこみ直す", "guide.py figures")
    if st["download"]:
        rows.append(("⚠", "ダウンロードに新しい書き出し：%s" % st["download"].name))
        return rows, ("python %s/scripts/comments_read.py %s で拾って答える" % (S, w), "guide.py answers")
    if st["todo"]:
        rows.append(("⚠", "まだ答えていないコメント %d 件（%s）" % (len(st["todo"]), "・".join(st["todo"][:12]))))
        how = "live_wait.py %s で拾って答える" % w if st["live"] else "comments_read.py %s で拾って答える" % w
        return rows, (how, "guide.py answers" + ("（ライブは guide.py live コメントが来るたび）" if st["live"] else ""))
    rows.append(("✔", "コメント %d 件・まだ答えていないもの 0 件" % len(st["comments"])))
    if st["live"]:
        return rows, ("渡す・待つ：番地 %s と HTML のパスを伝え、live_wait.py %s で待つ" % (st["live"], w),
                      "guide.py steps 6")
    return rows, ("渡す：python %s/scripts/check_done.py %s → ライブのサーバーを始めて、番地と HTML のパスを伝える" % (S, w),
                  "guide.py steps 6")


def main(argv=None):
    ap = argparse.ArgumentParser(description="作業フォルダの、済んだ手順と次の1手")
    ap.add_argument("work")
    ap.add_argument("--short", action="store_true", help="次の1手だけ")
    ap.add_argument("--downloads", help="書き出しを探すダウンロードフォルダ（既定はホームの Downloads）")
    ap.add_argument("--no-live", action="store_true", help="ライブのサーバーに問い合わせない")
    a = ap.parse_args(argv)
    st = status(a.work, a.downloads, live=not a.no_live)
    rows, (todo, read) = plan(st)
    if not a.short:
        print("作業フォルダ：%s" % Path(a.work))
        for mark, text in rows:
            print("  %s %s" % (mark, text))
    print("次：%s（読む：python %s/scripts/%s）" % (todo, S, read))
    return 0


if __name__ == "__main__":
    sys.exit(main())
